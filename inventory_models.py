from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from config_database import Base


class Medicine(Base):
    __tablename__ = "medicines"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), unique=True, nullable=False, index=True)
    category = Column(String(60), default="General")
    batch_number = Column(String(60), default="")
    expiry_date = Column(String(20), default="")
    price = Column(Float, nullable=False)
    stock = Column(Integer, default=0)
    low_stock_threshold = Column(Integer, default=10)


class Sale(Base):
    __tablename__ = "sales"

    id = Column(Integer, primary_key=True, index=True)
    receipt_number = Column(String(40), unique=True, nullable=False, index=True)
    sale_date = Column(String(12), nullable=False, index=True)
    assistant_name = Column(String(80), default="Assistant Pharmacist")
    total_amount = Column(Float, nullable=False)
    amount_tendered = Column(Float, nullable=False)
    change_due = Column(Float, default=0.0)
    payment_method = Column(String(40), default="Cash")
    transaction_ref = Column(String(80), default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    items = relationship("SaleItem", back_populates="sale", cascade="all, delete-orphan")


class SaleItem(Base):
    __tablename__ = "sale_items"

    id = Column(Integer, primary_key=True, index=True)
    sale_id = Column(Integer, ForeignKey("sales.id"), nullable=False)
    medicine_id = Column(Integer, nullable=False)
    medicine_name = Column(String(120), nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    subtotal = Column(Float, nullable=False)

    sale = relationship("Sale", back_populates="items")
