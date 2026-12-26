import tempfile
import unittest
from pathlib import Path

from leilao_monitor.calculator import evaluate_lot
from leilao_monitor.db import AuctionDB
from leilao_monitor.models import LotInput


class TestAuctionCalculator(unittest.TestCase):
    def test_reverse_max_bid_math(self):
        lot = LotInput(
            titulo="Honda Fit LX 2008",
            leiloeiro="Copart",
            patio_id="copart_itaqua",
            marca="Honda",
            modelo="Fit",
            ano_mod=2008,
            cambio_desc="CVT",
            origem="financeira",
            monta="sem_sinistro",
            fipe=33500.0,
            lance_atual=12200.0,
            taxa_adm=1650.0,
            frete=320.0,
            doc_debitos=850.0,
            reserva_revisao=2200.0,
        )
        ev = evaluate_lot(lot)
        # extras = 1650 + 320 + 850 + 2200 = 5020
        self.assertAlmostEqual(ev.custo_fixo_extra, 5020.0)
        self.assertAlmostEqual(ev.custo_total_atual, 12200 * 1.05 + 5020.0)
        self.assertAlmostEqual(ev.lance_max_teto, round((20000 - 5020) / 1.05, 2))
        self.assertAlmostEqual(ev.lance_max_esticado, round((22000 - 5020) / 1.05, 2))
        self.assertEqual(ev.cambio_tier, "verde")
        self.assertEqual(ev.veredicto, "VISITAR / CANDIDATO")

    def test_blacklist_transmission_rejected(self):
        lot = LotInput(
            titulo="Fiat Punto Dualogic",
            leiloeiro="Freitas",
            patio_id="freitas_utinga",
            marca="Fiat",
            modelo="Punto",
            versao="1.6 Dualogic",
            ano_mod=2011,
            cambio_desc="Dualogic",
            fipe=29500.0,
            lance_atual=10000.0,
        )
        ev = evaluate_lot(lot)
        self.assertEqual(ev.cambio_tier, "vermelho")
        self.assertEqual(ev.veredicto, "DESCARTAR")
        self.assertLessEqual(ev.score, 28)

    def test_flood_rejected(self):
        lot = LotInput(
            titulo="Honda Civic Alagamento",
            leiloeiro="Copart",
            patio_id="copart_itaqua",
            marca="Honda",
            modelo="Civic",
            ano_mod=2006,
            cambio_desc="AT",
            fipe=34000.0,
            lance_atual=9000.0,
            enchente=True,
        )
        ev = evaluate_lot(lot)
        self.assertEqual(ev.veredicto, "DESCARTAR")
        self.assertTrue(any("Enchente" in r for r in ev.red_flags))

    def test_stretch_budget_verdict(self):
        lot = LotInput(
            titulo="Nissan Sentra CVT 2012",
            leiloeiro="Freitas",
            patio_id="freitas_utinga",
            marca="Nissan",
            modelo="Sentra",
            ano_mod=2012,
            cambio_desc="CVT",
            origem="financeira",
            monta="sem_sinistro",
            fipe=36200.0,
            lance_atual=15800.0,
            taxa_adm=1550.0,
            frete=480.0,
            doc_debitos=850.0,
            reserva_revisao=2300.0,
        )
        ev = evaluate_lot(lot)
        self.assertGreater(ev.custo_total_atual, 20000.0)
        self.assertLessEqual(ev.custo_total_atual, 22000.0)
        self.assertEqual(ev.veredicto, "ESTICAR SE IMPECAVEL")

    def test_camera_re_gives_bonus_not_hard_filter(self):
        base = LotInput(
            titulo="Nissan Tiida AT",
            leiloeiro="Sodré Santoro",
            patio_id="sodre_guarulhos",
            marca="Nissan",
            modelo="Tiida",
            ano_mod=2010,
            cambio_desc="AT",
            fipe=26000.0,
            lance_atual=12500.0,
            tem_camera_re=False,
        )
        with_cam = LotInput(**{**base.__dict__, "tem_camera_re": True})
        ev_base = evaluate_lot(base)
        ev_cam = evaluate_lot(with_cam)
        self.assertLessEqual(ev_base.score, 95)
        self.assertEqual(ev_cam.score - ev_base.score, 5)

    def test_db_roundtrip_and_sale_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = AuctionDB(Path(tmp) / "test.db")
            lot = LotInput(
                titulo="Kia Picanto AT 2010",
                leiloeiro="Loop Leilões",
                patio_id="loop_mogi",
                marca="Kia",
                modelo="Picanto",
                ano_mod=2010,
                cambio_desc="AT",
                fipe=28500.0,
                lance_atual=12000.0,
            )
            lot_id, _ = db.add_lot(lot)
            rows = db.list_lots()
            self.assertEqual(len(rows), 1)
            db.record_sale(
                lot_id=lot_id,
                lance_final=13100.0,
                data_venda="2027-01-20",
                observacoes="Fechou acima do inicial",
            )
            stats = db.get_stats()
            self.assertEqual(stats["historico_arremates"]["total_vendas"], 1)


if __name__ == "__main__":
    unittest.main()
