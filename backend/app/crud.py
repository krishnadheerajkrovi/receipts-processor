from sqlalchemy.orm import Session
from . import models
from typing import Dict, Any, List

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
    query = db.query(models.Receipt)
    if filters:
        if "vendor" in filters:
            query = query.filter(models.Receipt.vendor.ilike(f"%{filters['vendor']}%"))
        if "category" in filters:
            query = query.filter(models.Receipt.categories.contains([filters["category"]]))
        if "payment" in filters:
            query = query.filter(models.Receipt.payment.ilike(f"%{filters['payment']}%"))
    return query.order_by(models.Receipt.created_at.desc()).offset(skip).limit(limit).all()
