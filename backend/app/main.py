import os
from fastapi import FastAPI, UploadFile, File, HTTPException, Depends, Query, Form
from fastapi.responses import JSONResponse
from ocr_utils import read_image_bytes_to_pil, perform_ocr, extract_total, extract_date, extract_vendor, extract_payment_method, pdf_bytes_to_images
from categorizer import Categorizer
from database import Base, engine, get_db
import crud, models
from sqlalchemy.orm import Session
from typing import List, Optional
import shutil
import uuid
from llm_utils import extract_with_llm

USE_LLM = os.getenv("USE_LLM", "false").lower() == "true"

# create DB tables
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Receipt OCR Processor")

# instantiate categorizer
CATEGORIES_PATH = os.getenv("CATEGORIES_PATH", "/data/categories.csv")
categorizer = Categorizer(CATEGORIES_PATH)

UPLOAD_DIR = "/app/uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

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

    if use_llm_flag:
        parsed = extract_with_llm(text)
        vendor = parsed.get("vendor")
        date = parsed.get("date")
        total = parsed.get("total")
        payment = parsed.get("payment")
        categories = parsed.get("categories")
        items = parsed.get("items")
    else:
        vendor = extract_vendor(text)
        date = extract_date(text)
        total = extract_total(text)
        payment = extract_payment_method(text)
        categories = categorizer.categorize_text(text)
        items = None

    # naive split into lines for item-level categorization
    lines = [l.strip() for l in text.splitlines() if l.strip()]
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
        "categories": categories_summary,
        "raw_text": text
    })
    return JSONResponse({
        "id": rec.id,
        "filename": rec.filename,
        "vendor": rec.vendor,
        "date": rec.date,
        "total": rec.total,
        "payment": rec.payment,
        "categories": rec.categories,
        "raw_text": rec.raw_text,
    })

@app.get("/receipts", summary="List receipts")
def list_receipts(skip: int = 0, limit: int = 100, vendor: Optional[str] = None,
                  category: Optional[str] = None, payment: Optional[str] = None,
                  db: Session = Depends(get_db)):
    filters = {}
    if vendor:
        filters['vendor'] = vendor
    if category:
        filters['category'] = category
    if payment:
        filters['payment'] = payment
    rows = crud.list_receipts(db, skip=skip, limit=limit, filters=filters)
    results = []
    for r in rows:
        results.append({
            "id": r.id,
            "filename": r.filename,
            "vendor": r.vendor,
            "date": r.date,
            "total": r.total,
            "payment": r.payment,
            "categories": r.categories,
            "raw_text": r.raw_text,
            "created_at": r.created_at.isoformat() if r.created_at else None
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
        "created_at": row.created_at.isoformat() if row.created_at else None
    }
