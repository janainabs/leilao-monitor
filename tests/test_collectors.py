import tempfile
import unittest
from pathlib import Path

from leilao_monitor.collectors.base import detect_automatic, has_airbag_damage
from leilao_monitor.collectors.freitas import _parse_brand_model, _parse_year
from leilao_monitor.db import AuctionDB
from leilao_monitor.geo import estimate_distance_from_guaianases, estimate_towing_cost
from leilao_monitor.models import LotInput


class TestCollectorsAndGeo(unittest.TestCase):
    def test_detect_automatic(self):
        self.assertEqual(detect_automatic("HONDA FIT LX CVT 2010"), (True, "automatico"))
        self.assertEqual(detect_automatic("FIAT PUNTO 1.6 DUALOGIC"), (True, "automatizado_risco"))
        self.assertEqual(detect_automatic("VW GOL 1.0 MANUAL"), (False, "manual"))
        self.assertEqual(detect_automatic("HONDA/FIT LX FLEX, 10/11")[0], True)
        self.assertEqual(detect_automatic("Ford Fiesta Sedan Flex - 2008"), (False, "indefinido"))
        self.assertEqual(detect_automatic("CHEVROLET CELTA 2P SPIRIT, 2007/2008"), (False, "indefinido"))
        self.assertEqual(detect_automatic("Peugeot 2008 Allure AT 2017"), (True, "automatico"))
        self.assertFalse(has_airbag_damage("podendo apresentar avarias decorrentes de sinistro, airbags acionados ou ausentes, falhas eletricas."))
        self.assertTrue(has_airbag_damage("SISTEMA DE AIR BAGS AVARIADO / PARA BRISA DANIFICADO"))

    def test_freitas_parsers(self):
        self.assertEqual(_parse_brand_model("JEEP/RENEGADE LNGTD AT, 15/16"), ("Jeep", "Renegade", "LNGTD AT"))
        self.assertEqual(_parse_brand_model("I/NISSAN SENTRA 20S FLEX, 12/13"), ("Nissan", "Sentra", "20S FLEX"))
        self.assertEqual(_parse_year("HONDA/FIT LX FLEX, 10/11, PLACA E__-___3"), 2011)

    def test_geo_distance_and_towing(self):
        d_itaq = estimate_distance_from_guaianases("Itaquaquecetuba - SP")
        d_sbo = estimate_distance_from_guaianases("Santa Bárbara d'Oeste - SP")
        self.assertLess(d_itaq, d_sbo)
        self.assertLess(estimate_towing_cost(d_itaq), estimate_towing_cost(d_sbo))

    def test_upsert_deduplication_and_alert_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = AuctionDB(Path(tmp) / "dedup.db")
            lot = LotInput(
                titulo="Honda Fit LX CVT 2008",
                leiloeiro="Freitas Leiloeiro",
                patio_id="freitas_utinga",
                url="https://www.freitasleiloeiro.com.br/Leiloes/LoteDetalhes?leilaoId=1&loteNumero=1",
                marca="Honda",
                modelo="Fit",
                versao="LX CVT",
                ano_mod=2008,
                fipe=33500.0,
                lance_atual=12000.0,
            )
            lot_id, _, ch1 = db.upsert_scraped_lot(
                lot, "freitas:1:1", "freitas", "Santo André", 28.0, "", "Honda Fit 2008"
            )
            self.assertEqual(ch1, "new")
            self.assertEqual(len(db.get_unnotified_candidates()), 1)

            db.mark_notified(lot_id, 12000.0)
            self.assertEqual(len(db.get_unnotified_candidates()), 0)

            # Same bid should NOT re-notify
            _, _, ch2 = db.upsert_scraped_lot(
                lot, "freitas:1:1", "freitas", "Santo André", 28.0, "", "Honda Fit 2008"
            )
            self.assertEqual(ch2, "unchanged")
            self.assertEqual(len(db.get_unnotified_candidates()), 0)

            # Meaningful price drop SHOULD re-notify
            lot_drop = LotInput(**{**lot.__dict__, "lance_atual": 11500.0})
            _, _, ch3 = db.upsert_scraped_lot(
                lot_drop, "freitas:1:1", "freitas", "Santo André", 28.0, "", "Honda Fit 2008"
            )
            self.assertEqual(ch3, "price_drop")
            self.assertEqual(len(db.get_unnotified_candidates()), 1)


if __name__ == "__main__":
    unittest.main()
