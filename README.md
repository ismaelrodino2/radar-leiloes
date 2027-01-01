# radar-leiloes

[Versão em português](README.pt-BR.md)

A personal radar for Brazilian foreclosure and direct-sale properties from **Caixa Econômica Federal**, plus Santander's auction lots published by **Mega Leilões**. It downloads the official list, filters it with plain deterministic rules, and only then uses AI on the few properties that survive. It can run entirely on your own machine, or keep itself up to date in the cloud on free tiers, with the computer off.

> Study and triage tool, not legal or financial advice. Nothing here replaces reading the auction notice, getting an up-to-date registry certificate, and talking to a professional.

This is a study and portfolio project. Code, comments and docs are written in Portuguese, because the domain (Brazilian real-estate law, Caixa's data) is Brazilian; this README is the English entry point.

## The problem

Someone who invests in auction properties spends hours every day opening the same site and redoing the same math: how much cash is needed up front (down payment, taxes, registry fees, auctioneer commission, debts that stay with the buyer), and whether the property hides a trap such as occupancy, liens or an undivided share. Most of the list would never fit that person's budget, and the time goes into sifting through it. The radar does that triage automatically and shows only what fits and passed the risk rules the user chose.

## How it works

A two-stage funnel, with AI only at the end:

1. **Stage 1, over the whole list.** The radar downloads Caixa's CSV, keeps every version and each property's price history, and applies rules that are ordinary code: price, city, property type, sale modality and the "cash needed" calculation. Anything that doesn't fit is left out, with the reason stored. Auction lots from Mega Leilões (optional, `RADAR_FONTE_MEGA`) go through the same funnel: the radar reads the public list once a day, opens only the new lots that could fit, and takes price target, occupancy, debts and financing from the page text, without AI.
2. **Stage 2, only for the survivors.** With one click on the Chrome extension's play button, the radar visits each survivor's page in the user's own browser, reads the text and applies risk rules (occupancy, financing, debts). It then downloads the registry (matrícula) and the auction notice, and an LLM reads the registry (liens, cancellations, undivided share, certificate date), always citing the passage each fact came from.

What the user gets:

- **A daily cycle** that ends in the **daily e-mail**: what changed, with a link per property. If a state couldn't be updated by 10h, the e-mail still goes and names it. It runs in one of two ways:
  - **In the cloud** (`.github/workflows/ciclo.yml`): GitHub Actions reads a [public daily copy of the list](https://github.com/xnetinho/caixa-imoveis) and writes to a hosted Postgres, three times a day. The radar warns you when the list stops changing for three working days.
  - **On your machine** (`radar ciclo`, scheduled with `scripts/agendar_ciclo.ps1`): straight from Caixa, one state per run, every two hours overnight, so Caixa isn't asked for everything at once.
- **A read-only MCP server**, local or hosted behind a login, so an AI assistant can answer "which properties fit my cash?" or "which prices dropped this week?".
- **The Radar page**, opened from the extension: a home with the best opportunities and what's new, a list by state with a **table / map** toggle, a "Quase passou" tab (failed by a single reason, with how much cash is missing when that reason is cash), an "Order by" selector (relevance, newest first, lowest cash, biggest discount) and a "new only" switch, a detail view with the cash breakdown, red flags, the checked rules, price history, and the user's own notes, and a settings screen with profiles (conservative, balanced, aggressive) and a switch per rule.
- **A location score** built only from public maps (OpenStreetMap, the 2022 Brazilian census, the May 2024 flood extent): nearby shops, area income against the city's, distance to informal settlements, whether it flooded, and so on. No AI and no hand-made "bad neighbourhood" list; each signal shows the measured number and what it added or removed. The score is still marked **provisional** because it hasn't been calibrated against reference places yet, and the UI says so.
- **A map** (Leaflet + OpenStreetMap, no Google, no API key): one dot per property with a measured address, grouped when they share a spot. Properties without a measured address are listed beside the map, never given an invented position.

There's no screenshot in the repository on purpose: the real page would show actual listings and personal search settings, and this repository is public.

## Architecture

```
┌──────────────────── Cloud (optional, free tiers) ───────────────────┐
│ GitHub Actions: daily cycle (list → history → location → e-mail)    │
│ Hosted MCP server: read-only, behind a login                        │
│ Neon: Postgres + PostGIS, shared with the user's machine            │
└─────────────────────────────────────────────────────────────────────┘
                                  ▲
                                  │ TLS, verified certificate
┌─────────────── Server (Python, on the user's machine) ──────────────┐
│ funnel · visit queue · local HTTP API (FastAPI)                     │
│ registry + notice download · OCR + LLM (LangGraph) · backup         │
│ can also run the whole cycle alone, with Postgres in Docker         │
└─────────────────────────────────────────────────────────────────────┘
                                  ▲
                                  │ HTTP on localhost, token-protected
┌─────────────── Chrome extension (Manifest V3, React) ───────────────┐
│ popup: play, progress, "open the Radar"                             │
│ Radar page: home, list/map, detail, settings, notes                 │
│ worker: takes the queue, opens background tabs, returns the text    │
└─────────────────────────────────────────────────────────────────────┘
```

The backend (`backend/`) is layered:

- `core`: pure domain and rules (cash needed, funnel rules, states, confidence score, evaluation metrics). It imports no framework, database, HTTP or AI.
- `adapters`: everything that touches the world (CSV and Caixa pages, database, PDF, Tesseract OCR via Docker, e-mail, LLMs, map data).
- `servicos`: use cases wiring `core` and `adapters`.
- `api`: HTTP (FastAPI).
- `cli`: day-to-day commands (`python -m radar ...`).
- `mcp`: the **read-only** MCP server. `mcp/hospedado.py` is the entry point of the hosted version.

The extension is thin: it only carries page text to the server. What counts as a red flag is decided in `core` and tested in Python.

**The AI rule:** it runs only at the end of the funnel, on properties that passed stage 1, never on the whole list. LangChain and LangGraph live only in `adapters/ia/`, behind a `DocumentAnalyzer` interface; no other module imports them.

## Technical decisions

- **A Chrome extension with a play button instead of a headless browser.** Caixa's site has bot protection. Rather than disguise automation, the radar uses the user's own Chrome, one background tab at a time and a human click to start. If the site asks to confirm the visitor is human, the property stays "unverified" and the radar does not try to get past it.
- **A computed queue and computed states.** Who needs a visit, and each property's state, are derived at read time from what is already known, with no task table to drift out of sync. Changing a rule recomputes everything without a new download.
- **Guarding against hallucination.** The model must quote the registry passage behind every lien; the code checks the quote exists in the text, that a cancellation points at the right entry, and that the type word appears. Whatever doesn't check out shows as "unverified".
- **Confidence computed by code, never by the model.** A pure function scores each reading and loses points for liens that don't match the text, an undivided share without a matching quote, poor OCR and a doubtful certificate date.
- **Local first, a paid API only when confidence is low.** Reading starts on a local model (Ollama, CPU only: slow, free, text never leaves the machine). If the score is below a threshold and the user opted in, a LangGraph flow calls a stronger model once and keeps the better analysis.
- **Anonymisation before anything leaves the machine.** External models are opt-in and receive anonymised text (CPF, CNPJ, RG, names after known markers and long digit runs are replaced by labels), with an independent last check that blocks the call if something still looks like a CPF or CNPJ. LangSmith tracing is refused; only an anonymised evaluation dataset can be sent, on request.
- **Maps in PostGIS, conversion in a container.** Distance and point-in-polygon queries run in the database and GDAL runs in a container, so no geometry library with its own DLLs is needed on Windows. The IPEA's public copies of the census data are a fallback when IBGE's servers are down. Maps are stored per state, and each property's point comes from Nominatim (OpenStreetMap's geocoder), at most one request per second and each address looked up once, instead of IBGE's address file, which would have grown the database from 1 GB to about 9 GB.
- **A cloud run that never contacts Caixa.** Caixa refuses GitHub's servers (HTTP 403), and the radar doesn't try to get around it: the cloud reads the public copy, and whatever needs Caixa itself (registries, or the list if the copy stops) stays on the user's machine.
- **One writer at a time.** The machine and GitHub Actions write to the same database, so a session-level Postgres advisory lock makes the second one leave without touching anything.
- **Least privilege for the hosted MCP.** It connects as a database user that can only read the tables it needs, and the hosting login keeps everyone else out.
- **Public logs, private data.** GitHub Actions logs are public here, so the cloud run prints only states, results and counts.
- **TDD.** Test first, watched failing. Tests never call a model or Tesseract for real and use hand-written synthetic texts.
- **CI and pre-commit.** GitHub Actions workflows for the backend (ruff, format, mypy, pytest with a Postgres service) and the extension, and a ruff pre-commit hook.

## Stack

- **Backend:** Python 3.13+, FastAPI, SQLAlchemy, Alembic, PostgreSQL + PostGIS, httpx, LangChain / LangGraph, Ollama, Tesseract OCR, an MCP server; managed with `uv`; tested with pytest, ruff and mypy.
- **Cloud (optional):** GitHub Actions, Neon (Postgres), FastMCP Gateway (MCP hosting).
- **Extension:** TypeScript, React 19, Vite, Tailwind CSS v4, shadcn/ui, Leaflet; tested with Vitest, Testing Library and Playwright.

## What it will never do

- Place bids, register for an auction, pay, accept terms or log in on the user's behalf.
- Disguise automation to get past an anti-bot check, or solve a "confirm you are human" challenge.
- Show property data that didn't come from the source, or guess a field the source didn't give.
- Run AI over the whole list.

## Status and limits

- Works end to end for Caixa, for the states and cities you pick. Location maps are loaded per state (`radar mapas`); the author runs it for RS, SC, SP and MG. Flood data exists only for Rio Grande do Sul, and a property in a state without maps gets no point.
- The location score is provisional (not calibrated), and the AI evaluation (`ia avaliar`) hasn't been run yet: it depends on registries labelled by hand, which can't be committed. No numbers are invented: the results table in [`README.pt-BR.md`](README.pt-BR.md) is empty until it is, and the how-to is in [`docs/avaliacao-ia.md`](docs/avaliacao-ia.md).
- It's for one person: no multi-user mode. The API behind the Radar page, the registry downloads and the AI still run on the user's machine; only the daily cycle, the database and the MCP server can live in the cloud. In a fork, the cloud run stays off until you configure it.

## Running it

- Server, database, commands and AI: [`backend/README.md`](backend/README.md).
- Chrome extension and the Radar page: [`extension/README.md`](extension/README.md).
- Environment variables: [`.env.example`](.env.example).
- Product decisions and business rules: [`docs/contexto-projeto.md`](docs/contexto-projeto.md), and the specs and plans under `docs/superpowers/`.

Collected data (CSV, HTML, registries, notices) is kept in `dados/`, which git ignores. No course material and no real property or personal data are in this repository.

## License

[MIT](LICENSE).
