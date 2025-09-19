import os
import logging
from dotenv import load_dotenv
from logging.handlers import RotatingFileHandler
from fastapi import FastAPI, UploadFile, File, HTTPException, Depends, Form, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from ocr_utils import read_image_bytes_to_pil, perform_ocr, extract_total, extract_date, extract_vendor, extract_payment_method, pdf_bytes_to_images
from categorizer import Categorizer
from database import Base, engine, get_db
import crud, models
from sqlalchemy.orm import Session
from typing import Optional
import uuid
from llm_utils import extract_with_llm
import json
import re

USE_LLM = os.getenv("USE_LLM", "false").lower() == "true"

load_dotenv()

ADMIN_PASSCODE = os.getenv("BACKEND_ADMIN_PASSCODE", "")

# create DB tables
Base.metadata.create_all(bind=engine)

# Ensure DB indexes (Postgres) for performance
try:
    if engine.dialect.name == "postgresql":
        from sqlalchemy import text as _sql_text
        with engine.begin() as conn:
            conn.execute(_sql_text(
                "CREATE INDEX IF NOT EXISTS idx_receipts_categories_gin ON receipts USING GIN (categories);"
            ))
            conn.execute(_sql_text(
                "CREATE INDEX IF NOT EXISTS idx_receipts_vendor ON receipts (vendor);"
            ))
            conn.execute(_sql_text(
                "CREATE INDEX IF NOT EXISTS idx_receipts_payment ON receipts (payment);"
            ))
            conn.execute(_sql_text(
                "CREATE INDEX IF NOT EXISTS idx_receipts_created_at ON receipts (created_at DESC);"
            ))
except Exception:
    # Best-effort; do not fail app startup on index creation issues
    pass

app = FastAPI(title="Receipt OCR Processor")

# Logging setup (console + rotating file)
LOG_DIR = "/app/logs"
os.makedirs(LOG_DIR, exist_ok=True)
logger = logging.getLogger()
if not logger.handlers:
    logger.setLevel(logging.INFO)
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    fh = RotatingFileHandler(os.path.join(LOG_DIR, "backend.log"), maxBytes=5*1024*1024, backupCount=3)
    fh.setLevel(logging.INFO)
    fmt = logging.Formatter('%(asctime)s %(levelname)s %(name)s %(message)s')
    ch.setFormatter(fmt)
    fh.setFormatter(fmt)
    logger.addHandler(ch)
    logger.addHandler(fh)

# instantiate categorizer
CATEGORIES_PATH = os.getenv("CATEGORIES_PATH", "/data/categories.csv")
categorizer = Categorizer(CATEGORIES_PATH)

UPLOAD_DIR = "/app/uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Serve uploaded files for preview
app.mount("/files", StaticFiles(directory=UPLOAD_DIR), name="files")

@app.post("/upload", summary="Upload receipt image and parse")
async def upload_receipt(
    file: UploadFile = File(...),
    use_llm: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    contents = await file.read()
    # Determine if file is a PDF; if so, OCR all pages; otherwise treat as image
    text = None
    content_type = getattr(file, "content_type", None)
    if (content_type and content_type.lower() == "application/pdf") or (file.filename and file.filename.lower().endswith(".pdf")):
        try:
            images = pdf_bytes_to_images(contents)
            page_texts = [perform_ocr(img) for img in images]
            text = "\n\n".join(page_texts)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Failed to process PDF: {e}")
    else:
        try:
            pil = read_image_bytes_to_pil(contents)
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid image: {e}")
        text = perform_ocr(pil)
    
    # Determine whether to use LLM: override env flag if form field provided
    use_llm_flag = USE_LLM
    if use_llm is not None:
        try:
            use_llm_flag = str(use_llm).lower() in ("true", "1", "yes", "y", "on")
        except Exception:
            use_llm_flag = USE_LLM

    llm_error = None
    if use_llm_flag:
        parsed = extract_with_llm(text)
        if isinstance(parsed, dict) and parsed.get("error"):
            # Graceful fallback to heuristics if LLM fails
            llm_error = parsed
            vendor = extract_vendor(text)
            date = extract_date(text)
            total = extract_total(text)
            payment = extract_payment_method(text)
            categories = categorizer.categorize_text(text)
            # 'items' is not currently used downstream; omit to keep output minimal
        else:
            vendor = parsed.get("vendor")
            date = parsed.get("date")
            total = parsed.get("total")
            payment = parsed.get("payment")
            categories = parsed.get("categories")
            # items = parsed.get("items")  # currently not used
    else:
        vendor = extract_vendor(text)
        date = extract_date(text)
        total = extract_total(text)
        payment = extract_payment_method(text)
        categories = categorizer.categorize_text(text)
        # items = None

    # Normalize fields
    def _to_float(val):
        if val is None:
            return None
        if isinstance(val, (int, float)):
            return float(val)
        s = str(val)
        s = s.replace(",", "")
        m = re.search(r"-?\d+(?:\.\d+)?", s.replace("$", ""))
        return float(m.group(0)) if m else None

    def _normalize_payment(p):
        if p is None:
            return None
        if isinstance(p, str):
            return p
        if isinstance(p, dict):
            # prefer 'method' if present; else JSON string
            method = p.get("method") if isinstance(p.get("method"), str) else None
            tx = p.get("transaction_id") if isinstance(p.get("transaction_id"), str) else None
            if method and tx:
                return f"{method} ({tx})"
            if method:
                return method
            try:
                return json.dumps(p)
            except Exception:
                return str(p)
        return str(p)

    total = _to_float(total)
    payment = _normalize_payment(payment)
    if not isinstance(categories, dict) or categories is None:
        # fall back to categorizing the text below
        categories = None

    # naive split into lines for item-level categorization
    lines = [line_text.strip() for line_text in text.splitlines() if line_text.strip()]
    line_categories = categorizer.categorize_line_items(lines)
    categories_summary = {}
    for cat in set(line_categories.values()):
        categories_summary[cat] = sum(1 for v in line_categories.values() if v == cat)

    # save file
    filename = f"{uuid.uuid4().hex}_{file.filename}"
    path = os.path.join(UPLOAD_DIR, filename)
    with open(path, "wb") as f:
        f.write(contents)

    rec = crud.create_receipt(db, {
        "filename": filename,
        "vendor": vendor,
        "date": date,
        "total": total,
        "payment": payment,
        "categories": categories_summary if categories is None else categories,
        "raw_text": text
    })
    resp_payload = {
        "id": rec.id,
        "filename": rec.filename,
        "vendor": rec.vendor,
        "date": rec.date,
        "total": rec.total,
        "payment": rec.payment,
        "categories": rec.categories,
        "raw_text": rec.raw_text,
    }
    if llm_error:
        resp_payload["llm_error"] = llm_error
    return JSONResponse(resp_payload)

@app.get("/receipts", summary="List receipts")
def list_receipts(request: Request, skip: int = 0, limit: int = 100, vendor: Optional[str] = None,
                  category: Optional[str] = None, payment: Optional[str] = None,
                  include_archived: bool = False, db: Session = Depends(get_db)):
    filters = {}
    if vendor:
        filters['vendor'] = vendor
    if category:
        filters['category'] = category
    if payment:
        filters['payment'] = payment
    if include_archived:
        filters['include_archived'] = True
    rows = crud.list_receipts(db, skip=skip, limit=limit, filters=filters)
    results = []
    for r in rows:
        file_url = str(request.base_url) + f"files/{r.filename}"
        results.append({
            "id": r.id,
            "filename": r.filename,
            "vendor": r.vendor,
            "date": r.date,
            "total": r.total,
            "payment": r.payment,
            "categories": r.categories,
            "raw_text": r.raw_text,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "archived_at": r.archived_at.isoformat() if r.archived_at else None,
            "deleted_at": r.deleted_at.isoformat() if r.deleted_at else None,
            "file_url": file_url
        })
    return results

@app.get("/receipts/{receipt_id}")
def get_receipt(receipt_id: int, db: Session = Depends(get_db)):
    row = db.query(models.Receipt).get(receipt_id)
    if not row:
        raise HTTPException(status_code=404, detail="Receipt not found")
    return {
        "id": row.id,
        "filename": row.filename,
        "vendor": row.vendor,
        "date": row.date,
        "total": row.total,
        "payment": row.payment,
        "categories": row.categories,
        "raw_text": row.raw_text,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "archived_at": row.archived_at.isoformat() if row.archived_at else None,
        "deleted_at": row.deleted_at.isoformat() if row.deleted_at else None,
    }

@app.post("/receipts/{receipt_id}/archive", summary="Archive a receipt (no passcode)")
def archive_receipt(receipt_id: int, db: Session = Depends(get_db)):
    rec = crud.set_archived(db, receipt_id, archived=True)
    if not rec:
        raise HTTPException(status_code=404, detail="Receipt not found or deleted")
    return {"status": "ok", "id": rec.id, "archived_at": rec.archived_at}

@app.post("/receipts/{receipt_id}/unarchive", summary="Unarchive a receipt (no passcode)")
def unarchive_receipt(receipt_id: int, db: Session = Depends(get_db)):
    rec = crud.set_archived(db, receipt_id, archived=False)
    if not rec:
        raise HTTPException(status_code=404, detail="Receipt not found or deleted")
    return {"status": "ok", "id": rec.id, "archived_at": rec.archived_at}

@app.post("/receipts/{receipt_id}/delete", summary="Soft delete a receipt (requires passcode)")
def delete_receipt(receipt_id: int, passcode: str = Form(...), db: Session = Depends(get_db)):
    if ADMIN_PASSCODE and passcode != ADMIN_PASSCODE:
        raise HTTPException(status_code=403, detail="Invalid passcode")
    rec = crud.soft_delete(db, receipt_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Receipt not found or already deleted")
    return {"status": "ok", "id": rec.id, "deleted_at": rec.deleted_at}

@app.post("/admin/purge", summary="Purge soft-deleted receipts older than 10 days")
def purge_deleted(db: Session = Depends(get_db)):
    count = crud.purge_deleted(db, older_than_days=10)
    return {"purged": count}
