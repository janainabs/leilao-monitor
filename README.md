# Monitor Automático de Leilão de Carros (SP / Guaianases)

Sistema completo em **Python 3.12 (zero dependências externas)** que busca automaticamente carros **automáticos** em leilões públicos de SP, cruza com a **Tabela FIPE v2**, calcula **taxas reais + guincho até Guaianases + doc + revisão**, ranqueia com **Score 0–100**, envia **alertas com link direto no Telegram** e gera um **site/app mobile (PWA)** gratuito.

---

## Fontes Reais (status transparente)

| Fonte | Status | Detalhes |
|---|---|---|
| **Freitas Leiloeiro (SP)** | ✅ **Automático ativo** | Lê HTML público + página de detalhes com **despesas operacionais, logística, comissão e resumo do edital exatos**. |
| **Superbid Marketplace (SP)** | ✅ **Automático ativo** | Lê API JSON pública com ofertas abertas + **coordenadas GPS** para distância real de Guaianases. |
| **Tabela FIPE v2 (Parallelum)** | ✅ **Automático ativo** | Matching fuzzy automático de marca/modelo/ano com cache local (`data/fipe_cache.json`). |
| Copart (Itaquá), Sodré (Guarulhos), Loop (Mogi), Milan, Guariglia | ⚠️ **Protegidos por anti-bot** | Não contornamos bloqueios/CAPTCHAs. Use alertas nativos por e-mail nesses sites ou cole o link manualmente. |

---

## Como deixar rodando 24/7 no seu celular (GRÁTIS — fora do Antigravity)

### Passo 1 — Criar o Bot no Telegram (2 min)
1. Abra o Telegram e procure `@BotFather`.
2. Envie `/newbot`, escolha um nome e um `@usuario_bot`.
3. Copie o **token** gerado (`123456:ABC...`).
4. Mande um `/start` para o seu novo bot. Depois descubra seu `CHAT_ID` (ex.: pelo `@userinfobot`).

### Passo 2 — Subir para um repositório GitHub (3 min)
1. Crie um repositório no GitHub (público ou privado — *para GitHub Pages gratuito, prefira público ou use GitHub Pro*).
2. Envie o conteúdo desta pasta `leilao-monitor/`.
3. Em **Settings → Secrets and variables → Actions → New repository secret**, adicione:
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`
4. Em **Settings → Pages → Source**, escolha **Deploy from a branch**, branch `main` e pasta `/docs`.
   - O GitHub vai te dar um link HTTPS (ex.: `https://SEU_USUARIO.github.io/leilao-monitor/`).
   - Opcional: adicione esse link em **Variables → `SITE_URL`** para virar botão nos alertas do Telegram!
5. Abra o link no celular e toque em **"Adicionar à tela inicial"** — vira app (PWA)!

Pronto! O workflow [monitor.yml](.github/workflows/monitor.yml) roda automaticamente **a cada 2 horas (08h–22h BRT)**, atualiza o site mobile e manda alerta no Telegram **só quando surge lote novo bom ou queda relevante de preço** (sem spam!).

---

## Uso local ou com Docker (bot interativo no Telegram)

Se quiser mandar comandos pelo celular (`/top`, `/scan`, `/calc`, `/stats`, `/fontes`):

```bash
cp .env.example .env   # preencha token e chat_id
docker compose up -d --build
```

Ou direto no Python:

```bash
# Busca ao vivo + FIPE + prévia de alertas (sem precisar de token ainda)
python3 cli.py scan --dry-run

# Ver lotes ranqueados no terminal
python3 cli.py list --only-valid

# Ver fontes ativas e protegidas
python3 cli.py sources

# Regerar site mobile PWA em docs/
python3 cli.py build-site

# Subir bot interativo (precisa das vars TELEGRAM_BOT_TOKEN e TELEGRAM_CHAT_ID)
python3 cli.py bot

# Rodar testes
python3 -m unittest discover -s tests -v
```
