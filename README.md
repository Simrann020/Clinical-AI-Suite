# Clinical AI Suite

Local **FastAPI** app with a **React** UI (no separate frontend build: React 18 + Babel from CDN). It combines:

1. **Clinical trial matching** — search [ClinicalTrials.gov](https://clinicaltrials.gov/), eligibility (rules + optional LLM), ranking (heuristic or trained **XGBoost**), PubMed **RAG** evidence, and a synthesized report — with **async jobs** and **SSE** progress in the UI.
2. **AI medical scribe** — encounter text → draft **SOAP-style** sections, **ICD-10-CM** suggestions, and short clinical reasoning, via **Anthropic** and/or **OpenAI** (configurable). Supports **paste**, **.txt / .pdf / .docx** upload (server-side text extraction), **browser dictation**, and bundled **example inputs**.

Run the API from the **`clinical-trial-agent/`** directory (so `import api` resolves):

```bash
cd clinical-trial-agent
pip install -r requirements.txt
cp .env.example .env   # then fill keys; never commit .env
uvicorn api.main:app --reload --port 8000
```

Open `http://localhost:8000` (or your chosen port). Interactive API docs: `http://localhost:8000/docs`.

---

## Environment variables

| Variable | Purpose |
|----------|---------|
| `ANTHROPIC_API_KEY` | Claude for **LLM eligibility** (when available) and/or **scribe** |
| `OPENAI_API_KEY` | GPT models for **scribe** when selected |
| `OPENAI_SCRIBE_MODEL` | OpenAI model id for scribe (default `gpt-4o-mini`) |
| `SCRIBE_LLM_PROVIDER` | `auto` \| `anthropic` \| `openai` — which LLM runs the scribe |
| `NCBI_API_KEY` | Optional; higher PubMed rate limits |
| `CORS_ORIGINS` | Comma-separated origins (default `*`) |
| `DATABASE_URL` | Optional override for SQLite URL |

**Dotenv loading** (`env_bootstrap.py`): loads `clinical-trial-agent/.env` first (override), then the **parent** directory’s `.env` for any missing keys. Values are trimmed and optional surrounding quotes stripped (`clean_env_value`) so pasted secrets behave reliably.

---

## HTTP API (summary)

| Method | Path | Role |
|--------|------|------|
| `GET` | `/` | Serves `web/index.html` |
| `GET` | `/health` | Liveness |
| `GET` | `/static/...` | CSS, JSX, scribe example files |
| `POST` | `/jobs` | Start async match; body = `PatientProfile` JSON |
| `GET` | `/jobs/{job_id}/stream` | **SSE** stream of pipeline stages; final event has `stage: "complete"` and `report` |
| `GET` | `/sessions` | List stored match sessions |
| `GET` | `/sessions/{session_id}` | One session (patient + report JSON) |
| `DELETE` | `/sessions/{session_id}` | Remove session |
| `POST` | `/feedback` | Thumbs up/down per trial (evaluation) |
| `GET` | `/feedback` | Aggregate feedback |
| `GET` | `/eval/metrics` | Dashboard metrics |
| `POST` | `/eval/retrain` | Trigger ranker retrain (training scripts) |
| `GET` | `/pdf/{session_id}` | PDF export for a session |
| `GET` | `/scribe/status` | Which keys / SDK / provider the server sees |
| `POST` | `/scribe/extract` | Multipart `file` → plain text from `.txt` / `.pdf` / `.docx` |
| `POST` | `/scribe/note` | JSON body `ScribeRequest` → structured note + ICD-10 suggestions |

Rate limits use **slowapi** (`api/limiter.py`) on several routes.

**CLI:** `python client_cli.py --api-base http://localhost:8000 --patient-json data/sample_patients/demo_patient.json` posts to `/jobs` and reads the SSE stream until the report is complete.

---

## Frontend (`web/`)

| File | Role |
|------|------|
| `index.html` | Shell: loads Leaflet (trial map), React 18, ReactDOM, Babel standalone, `/static/styles.css`, `/static/app.jsx` |
| `static/app.jsx` | Single-page UI: tabs **Match**, **Scribe**, **History**, **Evaluation**; match flow uses `POST /jobs` + `EventSource`; scribe supports samples, file upload (txt/pdf/docx → extract when needed), Web Speech dictation |
| `static/styles.css` | Layout, cards, tables, scribe/disclaimer blocks, `.linkish` text buttons for example links |
| `static/scribe_examples/` | Demo inputs: `01_visit_dialog.txt`, `02_chart_summary.txt`, `03_patient_summary.docx`, `04_clinic_note.pdf`, `README.txt` — URLs like `/static/scribe_examples/01_visit_dialog.txt` |

---

## Backend layout (by area)

### Entry & config

| File | Role |
|------|------|
| `api/main.py` | FastAPI app: `load_dotenv_files()` before imports, CORS, `slowapi`, routers, `/static` mount, request logging (`structlog`), startup DB migration hook, `/` → `index.html` |
| `env_bootstrap.py` | Multi-path `.env` loading + `clean_env_value` |
| `models.py` | Shared Pydantic models: `PatientProfile`, trial/eligibility/rank/evidence types, `MatchReport`, scribe `ScribeRequest` / `ScribeResponse` / `ScribeExtractResponse` |
| `requirements.txt` | Python dependencies (FastAPI, LangGraph/LangChain, sklearn, xgboost, shap, SQLModel, Anthropic/OpenAI clients, `pypdf`, `python-docx`, etc.) |

### API routes (`api/routes/`)

| File | Role |
|------|------|
| `jobs.py` | In-memory job queues; runs `ClinicalTrialPipeline.run_streaming`; persists completed `SessionRecord` |
| `sessions.py` | CRUD-style access to SQLite sessions |
| `feedback.py` | Stores per-trial feedback for evaluation |
| `eval.py` | Metrics + retrain hook for ranker |
| `pdf.py` | Session → PDF via `services/pdf_export.py` |
| `scribe.py` | Lazy `ScribeAgent`, `/status`, `/extract`, `/note` |

### Matching pipeline

| File | Role |
|------|------|
| `graph/pipeline.py` | `ClinicalTrialPipeline`: sync `run()` for tests/CLI-style use; async `run_streaming()` yielding SSE stages (search → eligibility → ranking → evidence → report → complete) |
| `agents/search_agent.py` | ClinicalTrials.gov search from patient profile |
| `agents/eligibility_agent.py` | Rule/heuristic eligibility from criteria text |
| `agents/llm_eligibility_agent.py` | Optional Claude eligibility when API key present |
| `agents/ranker_agent.py` | Ranks candidates; uses **XGBoost** + feature JSON under `artifacts/` when present, else heuristics + explanations |
| `agents/report_agent.py` | Builds `MatchReport` summary and top trials presentation |
| `agents/abstract_agent.py` | Enriches evidence snippets |
| `rag/retriever.py` | PubMed-oriented RAG retrieval |
| `nlp/extractor.py` | Lightweight clinical entity / text signals for eligibility |
| `services/embeddings.py` | Patient/trial text + semantic score used in ranking display |
| `services/pdf_export.py` | ReportLab PDF generation |

### Medical scribe

| File | Role |
|------|------|
| `agents/scribe_agent.py` | Provider selection (`auto` / forced), Anthropic + OpenAI JSON-mode calls, SOAP string assembly, coercion when model returns `plan` as JSON array |
| `services/document_extract.py` | `extract_text_from_bytes` for `.txt`, `.pdf` (pypdf), `.docx` (python-docx) |

### Persistence

| File | Role |
|------|------|
| `db/session.py` | SQLModel engine, `create_db_and_tables()` |
| `db/models.py` | `SessionRecord`, `FeedbackRecord` tables |

### Training & quality

| File | Role |
|------|------|
| `training/generate_dataset.py` | Synthetic data for ranker |
| `training/train_ranker.py` | Trains XGBoost; writes `artifacts/ranker_model.json`, `artifacts/ranker_features.json` |
| `tests/test_pipeline.py` | Pipeline unit/integration checks |
| `tests/eval_pipeline.py` | Retrieval/latency/evidence quality evaluation script |
| `explainability/shap_report.py` | SHAP-style explanation helpers used with ranking |

### Other

| File | Role |
|------|------|
| `data/sample_patients/demo_patient.json` | Example `PatientProfile` for Match tab / CLI |
| `client_cli.py` | Command-line match via `/jobs` + SSE |

---

## Medical scribe: example inputs

Under `web/static/scribe_examples/` (served at `/static/scribe_examples/...`):

- **01** — short doctor–patient dialog.  
- **02** — unstructured chart-style narrative.  
- **03** — same clinical story as a **Word** document (upload or use the “03 Word” quick-load in the UI).  
- **04** — same story as a **PDF** (upload or “04 PDF” quick-load).

PDFs that are **image-only scans** will not extract text without OCR.

---

## Train / evaluate the ranker

1. `python training/generate_dataset.py`  
2. `python training/train_ranker.py`  
3. Artifacts in `artifacts/`; `RankerAgent` picks them up automatically.  
4. `python tests/eval_pipeline.py` for benchmark-style metrics.

---

## Troubleshooting

| Issue | What to check |
|-------|----------------|
| `ModuleNotFoundError: api` | Run `uvicorn` from **`clinical-trial-agent/`**, not the repo root. |
| Scribe **503** / “no key” | Keys in `.env`, parent `.env`, quoted values, `pip install openai` if using OpenAI; `GET /scribe/status`. Restart uvicorn after editing `.env`. |
| `POST /jobs` **422** | Body must be full JSON matching `PatientProfile` (see `/docs` or `demo_patient.json`). |
| PDF/DOCX extract errors | `pip install pypdf python-docx`; file must be text-based (not scanned bitmap-only PDF). |

---

## Security note

Do **not** commit real API keys. Use `.env` locally (gitignored). `.env.example` contains **empty** placeholders only.

---

## Relationship to the blueprint

The original product intent (multi-agent trial search, eligibility, ranking, evidence, clinician-facing report) is implemented in the pipeline and agents above. The **scribe** and **document extract** paths extend the same app for encounter documentation demos. Resume-oriented angles you can emphasize: async job + SSE UX, persisted sessions, feedback/eval loop, dual-LLM scribe, and file ingestion without a separate frontend build step.
