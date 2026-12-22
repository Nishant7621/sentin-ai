# SentinAI • Market report copilot

SentinAI answers questions over six synthetic, page-tagged research reports. Try the same question in two sample workspaces to see how licenses change which sources can support an answer.

## Run the demo

From the repository root in PowerShell, use an isolated environment.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r backend/requirements.txt
$env:DEMO_MODE = "true"
.\.venv\Scripts\python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Open [the portal](http://127.0.0.1:8000/). It serves the same view as the optional PHP portal. The local default database is SQLite. The Compose demo uses MySQL and an Apache/PHP entry point on port 8080. Use only sample data in the demo.

## Try these checks

| Question or action | Expected behavior |
| --- | --- |
| C-01 asks for the 2024 global smart water meter market size | Two figures with distinct turnkey and hardware-only scopes and source links |
| What percentage of smart water meter revenue came from Asia-Pacific in 2024? | 38% from R-101 page 8 |
| What will the APAC smart water meter market be worth in 2030? | USD 3.02 billion using six years from the 2024 base. USD 2.72 billion is a five-year sensitivity case |
| What is the 2024 electric bicycle market size in Brazil? | Insufficient evidence, without citations |
| Switch to C-02 and open Forecasts | Chat, activity, pending responses and PDF previews reset. Only R-102 and R-103 are available |
| Request R-101 as C-02 | Access denied, including on the source endpoint |

## How it works

- The router handles unsafe requests, catalog queries and forecast escalation before cache lookup. Cache entries are bounded and keyed by client, current license set, index revision and a normalized prompt.
- Database purchases and public excerpts determine eligible report IDs. C-01 purchases R-101 and R-103. C-02 purchases R-103. Both can read the public R-102 excerpt.
- Structured answers parse values, periods and percentages from authorized Markdown pages using rules tailored to the sample report format. The calculator compounds the unrounded base. R-102 ends in 2029. A directly published forecast may differ from a calculated scenario.
- Prose requests use lexical retrieval, vector similarity and term matching. Local hashed features are the default. If enabled with `LLM_PROVIDER=ollama`, a local model can select among supported excerpts. An unavailable model falls back to the highest-ranked eligible excerpt. No general-purpose cloud LLM is required.
- Citation buttons produce sanitized PDF excerpts from the underlying Markdown. The project does not include original publisher PDFs. The displayed source counts describe evidence and carry no probability of correctness.
- The browser renders a limited Markdown subset using text nodes. Activity is per browser workspace session. Feedback is stored by the API.

## Configuration and boundaries

**Public demo** — `DEMO_MODE=true` allows anyone to choose either synthetic workspace. The selector is a demonstration of entitlement rules. Never connect it to private customer data. The supplied Render blueprint enables this mode for the demo. For an existing Render service configure the variable explicitly, replace the old exposed `ATLAS_API_KEY` with a newly generated private value, install `backend/requirements.txt` and redeploy. Use `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT` as the start command.

**Private API** — Leave demo mode off. Configure `TENANT_KEYS` as a JSON object mapping client IDs to distinct secret values and send the matching `X-API-Key` from a trusted service. The demo UI is disabled. Provision your own clients, access rules, pages and database URLs. Use a separate read-only database user for `READONLY_DATABASE_URL`. The separate management key guards ingest and escalation listings. The catalog count endpoint answers aggregate questions across the public catalog. Protect the service with identity, rate limits, TLS and secret management before any production use.

**Optional remote processing** — External embeddings are disabled by default. Set `EXTERNAL_EMBEDDINGS=true` and configure a provider only if sending prompts and eligible chunks to that provider is acceptable.

## Verification

```powershell
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python tests/generate_eval_report.py
```

Pytest uses a disposable database. The evaluation script seeds and writes to the configured sample database. Use local demo settings. See [the evaluation report](EVALUATION_REPORT.md). The 25 reference cases are a regression benchmark, not a general accuracy or security guarantee.

Known limitations include template-specific metric parsing, conservative handling of unfamiliar vocabulary, process-local caches and one region per question. Restart all workers after changing reports. Test the deployment with its actual database and access policies before using real data.
