from sqlalchemy.orm import Session
from sqlalchemy import cast, Text
import models
from typing import Dict, Any
from datetime import datetime, timedelta

def create_receipt(db: Session, data: Dict[str, Any]):
    rec = models.Receipt(
        filename=data.get("filename"),
        vendor=data.get("vendor"),
        date=data.get("date"),
        total=data.get("total"),
        payment=data.get("payment"),
        categories=data.get("categories"),
        raw_text=data.get("raw_text"),
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec

def list_receipts(db: Session, skip: int = 0, limit: int = 100, filters: Dict = None):
    query = db.query(models.Receipt).filter(models.Receipt.deleted_at.is_(None))
    if filters:
        if "vendor" in filters and filters["vendor"]:
            query = query.filter(models.Receipt.vendor.ilike(f"%{filters['vendor']}%"))
        if "category" in filters and filters["category"]:
            # Prefer native JSONB key lookup on Postgres; fallback to text search elsewhere.
            cat = filters["category"]
            if getattr(db.bind, "dialect", None) and db.bind.dialect.name == "postgresql":
                # SQLAlchemy's has_key maps to Postgres ? operator on JSONB
                query = query.filter(models.Receipt.categories.has_key(cat))  # type: ignore[attr-defined]
            else:
                query = query.filter(cast(models.Receipt.categories, Text).ilike(f'%"{cat}"%'))
        if "payment" in filters and filters["payment"]:
            query = query.filter(models.Receipt.payment.ilike(f"%{filters['payment']}%"))
        if not filters.get("include_archived"):
            query = query.filter(models.Receipt.archived_at.is_(None))
    return query.order_by(models.Receipt.created_at.desc()).offset(skip).limit(limit).all()

def get_receipt(db: Session, receipt_id: int):
    return db.query(models.Receipt).filter(models.Receipt.id == receipt_id).first()

def set_archived(db: Session, receipt_id: int, archived: bool) -> models.Receipt | None:
    rec = get_receipt(db, receipt_id)
    if not rec or rec.deleted_at is not None:
        return None
    rec.archived_at = datetime.utcnow() if archived else None
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec

def soft_delete(db: Session, receipt_id: int) -> models.Receipt | None:
    rec = get_receipt(db, receipt_id)
    if not rec or rec.deleted_at is not None:
        return None
    rec.deleted_at = datetime.utcnow()
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec

def purge_deleted(db: Session, older_than_days: int = 10) -> int:
    cutoff = datetime.utcnow() - timedelta(days=older_than_days)
    rows = db.query(models.Receipt).filter(models.Receipt.deleted_at.is_not(None), models.Receipt.deleted_at < cutoff).all()
    count = 0
    for r in rows:
        db.delete(r)
        count += 1
    if count:
        db.commit()
    return count
