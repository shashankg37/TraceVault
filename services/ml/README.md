# TraceVault ML service

Stateless FastAPI extraction endpoints for OCR, speech transcription, and chunk-level NLP enrichment.

## Run

From `services/ml`, create and activate a Python 3.11 virtual environment, install the base dependencies, install the desired model runtimes, then run:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:INTERNAL_SECRET = "replace-with-a-long-random-secret"
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

PaddleOCR, spaCy, GLiNER, and faster-whisper are heavyweight optional packages and are installed according to the target CPU/GPU environment. Load the spaCy English transformer model with `python -m spacy download en_core_web_trf`. PyMuPDF handles PDFs; `langid` improves Latin-script language detection. Set `SARVAM_API_KEY` for Sarvam OCR/STT/translation and `LLM_API_KEY` (or `GROQ_API_KEY`) for Groq. The default LLM model is `qwen/qwen3.8-27b`. Audio requests default to Saaras v4, can translate segments to English, and fall back to local faster-whisper when configured. The OCR fallback is attempted for Devanagari or any PaddleOCR line below 0.6 confidence.

All extraction endpoints accept multipart bytes; the service does not access the database or storage. Supply `X-Internal-Secret` when `INTERNAL_SECRET` is set.

## Endpoints

- `POST /ocr` — multipart `file`; returns text lines with image-coordinate polygons and confidence.
- `POST /transcribe` — multipart `file`; form fields `provider=sarvam|local`, `mode=transcribe|translate`, `diarize`, `allow_fallback`, and optional `translate_to_english`.
- `POST /parse/whatsapp` — multipart `.txt` or `.zip`; parses multiline Android/iOS exports, date order, media placeholders, and ZIP media as linked child-evidence payloads.
- `POST /parse/screenshot-chat` — multipart image; OCR plus bubble grouping, side-based sender heuristic, header guess, optional Groq/Qwen structuring fallback, and raw OCR retention.
- `POST /parse/pdf` — multipart PDF; extracts text by page with 300-DPI OCR for pages with fewer than 50 text characters.
- `POST /parse/eml` — multipart EML; headers, plain-text body, and recursive attachment payloads.
- `POST /metadata` — multipart file; EXIF/GPS, PDF metadata, EML headers, size, MIME, and upload time.
- `POST /parse/telegram`, `/parse/instagram`, `/parse/takeout` — multipart JSON exports normalized to message chunks and locators.
- `POST /lang/detect` and `/lang/translate` — script/language detection and Sarvam Mayura translation to an English working copy.
- `POST /nlp/enrich` — JSON `{chunks:[{id,text,textEn?,refTime?,locale?}], timezone?}`. Mentions always carry offsets into their source chunk; translated working-copy offsets are intentionally excluded.
- `POST /incident/classify` — JSON `{textEn, threshold?}`; returns multi-label scores for harassment, financial fraud, scams, and UPI/bank fraud. `other` is the abstention/fallback primary label.
- `POST /agents/run` — JSON `{caseCtx, agents?}`; runs selected LangGraph agents synchronously and returns JSON for the Node caller to persist.
- `POST /agents/investigate` — JSON `{caseCtx, objective}`; creates a plan, selects applicable agents, runs them synchronously, and returns plan plus results.
- `POST /agents/rag` — JSON `{caseCtx, question}`; cited retrieval answer or explicit abstention.
- `GET /health` — process and model configuration status.

NLP follows PRD §10.4–10.5: deterministic validators first (Indian E.164 phone normalization, email, URL, UPI, IFSC/account, INR amounts, handles and vehicle numbers), then spaCy and GLiNER with overlap priority regex > GLiNER > spaCy. Date parsing uses each chunk's reference time, locale date order, past preference, and the requested case timezone.

LLM settings: `LLM_PROVIDER=groq`, `LLM_MODEL=qwen/qwen3.8-27b`, `LLM_BASE_URL=https://api.groq.com/openai/v1`, `LLM_API_KEY` (or `GROQ_API_KEY`), and `LLM_TIMEOUT_SECONDS`. The shared OpenAI-compatible client is in `app/llm/client.py`; agents should call it rather than embedding provider-specific requests.

Incident taxonomy follows the implementation update: `harassment`, `financial_fraud`, `scams`, and `upi_bank_fraud` are independently scored so multiple labels may apply. Low-confidence and unavailable-model results fall back to `other` and request Owner review. Laya probabilities are treated as uncalibrated by default; set `LAYA_CALIBRATION_VALIDATED=true` only after fitting and evaluating calibration on a held-out, case-level dataset. The classifier consumes `textEn`, not source-language text.

## LangGraph agents

Agents are grouped by purpose under `app/agents/`: `extraction.py` (OCR and metadata), `investigation.py` (financial, evidence gaps, RAG retrieval), `graph_analysis.py` (graph construction, relationship analysis, chronological replay), `reporting.py` (report and Sarvam statement extraction), and `orchestration.py` (objective planning and dynamic selection). Each graph has a `sync_*` entry point backed by `graph.invoke(...)`; the shared module provides `async_invoke(...)` backed by `graph.ainvoke(...)`. All graph inputs require `caseCtx.caseId` and `caseCtx.scopeFiltered=true`; agents only inspect that supplied snapshot. They have no DB, filesystem, or mutating tools. Results are JSON; Node persists them.

The orchestrator selects known agents from the objective, evidence kinds, and incident labels. Graph analysis can link explicitly supplied cross-modal chunk matches and builds replay items from timed events. Support and contradiction scores are reported only when present in `caseCtx`; report sentences are never marked supported without a support score, and missing checks remain flagged. This keeps the layer evidence-backed without fabricating NLI or multimodal model outputs.

Available agents: OCR intelligence, metadata analysis, financial investigation, evidence gap, RAG retrieval, knowledge graph construction, relationship mapping, and report generation. Financial statement extraction has an optional Sarvam Extract adapter in `app/agents/reporting.py`; it uses the asynchronous Document AI job API and requires Sarvam credentials. Sarvam Extract returns schema-guided structured data, so transaction-row extraction is appropriate when available; keep source files and row citations in the caller's snapshot.

## Provider note

Sarvam STT follows the `/speech-to-text` multipart API. Sarvam Vision uses the Document AI asynchronous Parse job flow (`SARVAM_DOC_AI_URL`); its page-level text is retained without inventing per-line geometry, while PaddleOCR supplies normalized line boxes. Provider failures are returned as warnings.

Ingestion coverage: I1, I2, I4–I8, I9 and I10 have parser/endpoint implementations. Screenshot parsing (I3) uses geometry heuristics and an optional Groq JSON fallback. WhatsApp ZIP and EML endpoints return child attachment bytes as base64 so Node can persist each child as linked evidence. These endpoints are not yet connected to an upload/job runner in this repository.
