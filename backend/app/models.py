from sqlalchemy import Column, Integer, String, DateTime, Float, JSON, Text
from sqlalchemy.sql import func
from .database import Base

class Receipt(Base):
    __tablename__ = "receipts"
    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String, nullable=False)
    vendor = Column(String, nullable=True)
    date = Column(String, nullable=True)
    total = Column(Float, nullable=True)
    payment = Column(String, nullable=True)
    categories = Column(JSON, nullable=True)  # list of item categories
    raw_text = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
