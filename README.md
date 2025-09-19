Receipt Processor — How to Use
Overview
This app lets you upload receipt images, extract text with OCR, optionally enhance parsing with an LLM, and view/manage results in a dashboard.

Frontend: Streamlit (
streamlit/app.py
)
Backend: FastAPI (
backend/app/main.py
)
OCR: Tesseract
Optional LLM: via Ollama (default model: mistral)
Database: Postgres
Quick Start (Docker Compose)
Prerequisites:

Docker and Docker Compose installed.
Build and start the stack:
bash
docker compose up --build -d
Pull an LLM model (one-time):
bash
docker compose exec ollama ollama pull mistral
You can change the model by setting OLLAMA_MODEL for the backend and pulling that model name instead.

Open the app:
Streamlit UI: http://localhost:8501
Backend API (FastAPI): http://localhost:8000/docs
Using the App
Open the Streamlit UI at http://localhost:8501.
In the sidebar, upload a receipt image (.png, .jpg, .jpeg, .tiff).
Toggle “Use Smart Mode (OCR + LLM)” if you want the backend to use the LLM for structured extraction.
Click “Process Receipt”.
View the parsed JSON and see results in the dashboard.
Use “Filters” to refine the table view, or review “Recent Receipts”.
Notes:

If Smart Mode is off, the backend uses OCR + heuristic parsing.
If Smart Mode is on, the backend uses OCR + LLM (vendor/date/total/payment/items) and still computes category summaries for the dashboard.
Enabling LLM by Default (optional)
The Streamlit toggle controls use_llm per request. To make the backend default to LLM even when the toggle is off, set:

yaml
# docker-compose.yml (backend service)
environment:
  USE_LLM: "true"
  OLLAMA_URL: http://ollama:11434
  OLLAMA_MODEL: mistral
Then rebuild/restart:

bash
docker compose up -d --build
docker compose exec ollama ollama pull mistral
Environment Variables
Backend:
DATABASE_URL: Postgres connection string (configured by Compose).
CATEGORIES_PATH: Path to categories file (mounted by Compose).
USE_LLM: "true"/"false" to enable LLM by default (overridden by per-request use_llm).
OLLAMA_URL: Base URL for Ollama (default http://ollama:11434 in Compose).
OLLAMA_MODEL: Model name to use (default mistral).
Streamlit:
BACKEND_URL: URL to the backend (default http://backend:8000 in Compose; http://localhost:8000 if running locally outside Compose).
API Endpoints (Backend)
POST /upload
Multipart form fields:
file
: uploaded image file
use_llm: optional string ("true"/"false") to override default behavior
Returns: JSON with parsed fields and stored receipt info.
GET /receipts
Query params: limit, vendor, category, payment
Returns: list of receipts.
GET /receipts/{receipt_id}
Returns: a single receipt.
Interactive docs: http://localhost:8000/docs

Local Development (without Docker)
Run backend:

bash
cd backend
pip install -r app/requirements.txt
export DATABASE_URL="postgresql+psycopg2://receipts:receipts@localhost:5432/receiptsdb"
export CATEGORIES_PATH="$(pwd)/../data/categories.csv"
export USE_LLM="false"  # or "true"
export OLLAMA_URL="http://localhost:11434"
export OLLAMA_MODEL="mistral"
uvicorn app.main:app --reload
Run Streamlit:

bash
cd streamlit
pip install -r requirements.txt
export BACKEND_URL="http://localhost:8000"
streamlit run app.py
Ollama:

Install Ollama locally: https://ollama.com
Pull the model:
bash
ollama pull mistral
Start Ollama (if not auto-started): ollama serve
Troubleshooting
LLM responses failing:
Ensure ollama service is running and healthy: docker compose ps
Pull the model: docker compose exec ollama ollama pull mistral
Check backend logs: docker compose logs backend -f
OCR quality is poor:
Try a clearer image, crop to receipt area, or higher resolution.
Database not reachable:
Ensure db is healthy: docker compose ps
Verify DATABASE_URL in backend environment.