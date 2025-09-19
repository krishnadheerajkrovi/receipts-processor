# Receipt Processor

A small system to upload and parse receipts. Uses Tesseract OCR, with optional LLM-assisted parsing via Ollama, and a Streamlit dashboard.

- Frontend: `streamlit/app.py` (Streamlit)
- Backend: `backend/app/main.py` (FastAPI)
- OCR: Tesseract
- Optional LLM: Ollama (default model: `mistral`)
- Database: Postgres

## Quick Start (Docker Compose)

Prerequisites:
- Docker + Docker Compose

Build and start the stack:

```bash
docker compose up --build -d
```

Pull an LLM model for Ollama (one-time):

```bash
docker compose exec ollama ollama pull mistral
```

Open the app:
- Streamlit UI: http://localhost:8501
- Backend API docs: http://localhost:8000/docs

## Using the App

1. Open Streamlit at http://localhost:8501.
2. Upload a receipt file: image (`.png`, `.jpg`, `.jpeg`, `.tiff`) or PDF (`.pdf`).
3. Toggle “Use Smart Mode (OCR + LLM)” to enable LLM-assisted parsing.
4. Click “Process Receipt”.
5. Review the parsed JSON and use the dashboard (filters/recent receipts).

Notes:
- If Smart Mode is off, the backend uses OCR + heuristics.
- If Smart Mode is on, the backend uses OCR + LLM for fields and still computes category summaries for the dashboard.
- PDFs are supported; the backend renders and OCRs all pages, then concatenates the text. Streamlit doesn’t show a PDF thumbnail preview before processing.

## Enable LLM by Default (optional)

Set this under the `backend` service in `docker-compose.yml`:

```yaml
environment:
  USE_LLM: "true"
  OLLAMA_URL: http://ollama:11434
  OLLAMA_MODEL: mistral
```

Then rebuild/restart and make sure the model is pulled:

```bash
docker compose up -d --build
docker compose exec ollama ollama pull mistral
```

## Environment Variables

- Backend
  - `DATABASE_URL`: Postgres connection string (pre-configured by Compose)
  - `CATEGORIES_PATH`: Path to categories CSV (mounted by Compose)
  - `USE_LLM`: `true`/`false` (overridden per request by `use_llm` form field)
  - `OLLAMA_URL`: Ollama base URL (default `http://ollama:11434` in Compose)
  - `OLLAMA_MODEL`: Model name (default `mistral`)
- Streamlit
  - `BACKEND_URL`: Backend base URL (default `http://backend:8000` in Compose; `http://localhost:8000` locally)

## API Endpoints (Backend)

- `POST /upload`
  - Multipart form fields:
    - `file`: image or PDF
    - `use_llm`: optional (`"true"`/`"false"`) to override default behavior
  - Returns: JSON with parsed fields and stored receipt info
- `GET /receipts`
  - Query params: `limit`, `vendor`, `category`, `payment`
  - Returns: list of receipts
- `GET /receipts/{receipt_id}`
  - Returns: a single receipt

Interactive docs: http://localhost:8000/docs

## Local Development (without Docker)

Backend:

```bash
cd backend
pip install -r app/requirements.txt
export DATABASE_URL="postgresql+psycopg2://receipts:receipts@localhost:5432/receiptsdb"
export CATEGORIES_PATH="$(pwd)/../data/categories.csv"
export USE_LLM="false"  # or "true"
export OLLAMA_URL="http://localhost:11434"
export OLLAMA_MODEL="mistral"
uvicorn app.main:app --reload
```

Streamlit:

```bash
cd streamlit
pip install -r requirements.txt
export BACKEND_URL="http://localhost:8000"
streamlit run app.py
```

Ollama (local): https://ollama.com

```bash
ollama pull mistral
# if needed
ollama serve
```

## Troubleshooting

- LLM errors
  - Ensure `ollama` is running: `docker compose ps`
  - Pull model: `docker compose exec ollama ollama pull mistral`
  - Backend logs: `docker compose logs backend -f`
- OCR quality is poor
  - Try a clearer image, crop to receipt area, or higher resolution
- Database not reachable
  - Ensure `db` is healthy: `docker compose ps`
  - Verify `DATABASE_URL` in backend environment