import os
import uuid
from datetime import datetime
from typing import List, Optional

from fastapi import FastAPI, Depends, HTTPException, Header
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import Column, String, func
from sqlalchemy.orm import Session

from config_database import Base, engine, get_db
from inventory_models import Medicine, Sale, SaleItem


class AppSetting(Base):
    __tablename__ = "app_settings"
    key = Column(String(60), primary_key=True)
    value = Column(String(120), nullable=False)


Base.metadata.create_all(bind=engine)

app = FastAPI(title="Kush Pharmacy POS", version="6.1.0")

DEFAULT_ADMIN_PIN = os.getenv("PHARMACY_ADMIN_PIN", "1221")
DEFAULT_STAFF_PIN = os.getenv("PHARMACY_STAFF_PIN", "4321")


def get_pins(db: Session):
    admin_row = db.query(AppSetting).filter(AppSetting.key == "admin_pin").first()
    staff_row = db.query(AppSetting).filter(AppSetting.key == "staff_pin").first()
    return (
        admin_row.value if admin_row else DEFAULT_ADMIN_PIN,
        staff_row.value if staff_row else DEFAULT_STAFF_PIN,
    )


def verify_admin(x_admin_pin: str = Header(default=""), db: Session = Depends(get_db)):
    admin_pin, _ = get_pins(db)
    if x_admin_pin != admin_pin:
        raise HTTPException(status_code=401, detail="Invalid Admin PIN.")


def verify_staff(x_staff_pin: str = Header(default=""), db: Session = Depends(get_db)):
    admin_pin, staff_pin = get_pins(db)
    if x_staff_pin not in (staff_pin, admin_pin):
        raise HTTPException(status_code=401, detail="Invalid Assistant PIN.")


class MedicineCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    category: str = Field(default="General", max_length=60)
    batch_number: str = Field(default="", max_length=60)
    expiry_date: str = Field(default="", max_length=20)
    price: float = Field(..., gt=0)
    stock: int = Field(..., ge=0)
    low_stock_threshold: int = Field(default=10, ge=0)


class MedicineUpdate(BaseModel):
    price: Optional[float] = Field(None, gt=0)
    stock_delta: Optional[int] = None
    expiry_date: Optional[str] = None
    batch_number: Optional[str] = None


class MedicineOut(BaseModel):
    id: int
    name: str
    category: str
    batch_number: str
    expiry_date: str
    price: float
    stock: int
    low_stock_threshold: int

    class Config:
        from_attributes = True


class CartItemIn(BaseModel):
    medicine_id: int
    quantity: int = Field(..., gt=0)


class CheckoutRequest(BaseModel):
    items: List[CartItemIn] = Field(..., min_length=1)
    payment_method: str = Field(default="Cash")
    assistant_name: str = Field(default="Assistant Pharmacist")
    amount_tendered: float = Field(..., gt=0)
    transaction_ref: str = Field(default="", max_length=80)


class PinCheckRequest(BaseModel):
    pin: str


class ChangePinsRequest(BaseModel):
    new_admin_pin: Optional[str] = Field(default=None, min_length=4, max_length=20)
    new_staff_pin: Optional[str] = Field(default=None, min_length=4, max_length=20)


@app.get("/", include_in_schema=False)
def root_redirect():
    return RedirectResponse(url="/assistant")


@app.get("/manifest.json", include_in_schema=False)
def pwa_manifest():
    return JSONResponse({
        "name": "Kush Pharmacy POS",
        "short_name": "Kush POS",
        "start_url": "/assistant",
        "display": "standalone",
        "background_color": "#0f172a",
        "theme_color": "#0d9488",
        "icons": [
            {
                "src": "data:image/svg+xml,%3Csvg xmlns='http://w3.org' viewBox='0 0 192 192'%3E%3Crect width='192' height='192' rx='36' fill='%230d9488'/%3E%3Cpath d='M80 44h32v36h36v32h-36v36H80v-36H44V80h36z' fill='%23fff'/%3E%3C/svg%3E",
                "sizes": "192x192",
                "type": "image/svg+xml"
            }
        ]
    })


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    js = """
    self.addEventListener('install', (e) => self.skipWaiting());
    self.addEventListener('activate', (e) => self.clients.claim());
    self.addEventListener('fetch', (e) => {
        if (e.request.method !== 'GET') return;
        e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
    });
    """
    return Response(content=js, media_type="application/javascript")


@app.get("/assistant", response_class=HTMLResponse)
def serve_assistant_page():
    with open("assistant_pos.html", "r", encoding="utf-8") as f:
        return f.read()


@app.get("/admin", response_class=HTMLResponse)
def serve_admin_page():
    with open("admin_dashboard.html", "r", encoding="utf-8") as f:
        return f.read()


@app.post("/api/staff/verify-pin")
def check_staff_pin(payload: PinCheckRequest, db: Session = Depends(get_db)):
    admin_pin, staff_pin = get_pins(db)
    if payload.pin not in (staff_pin, admin_pin):
        raise HTTPException(status_code=401, detail="Incorrect Assistant PIN")
    return {"status": "ok", "role": "admin" if payload.pin == admin_pin else "staff"}


@app.post("/api/admin/verify-pin")
def check_admin_pin(payload: PinCheckRequest, db: Session = Depends(get_db)):
    admin_pin, _ = get_pins(db)
    if payload.pin != admin_pin:
        raise HTTPException(status_code=401, detail="Incorrect Admin PIN")
    return {"status": "ok"}


@app.post("/api/admin/change-pins", dependencies=[Depends(verify_admin)])
def change_pins(payload: ChangePinsRequest, db: Session = Depends(get_db)):
    if payload.new_admin_pin and payload.new_admin_pin.strip():
        val = payload.new_admin_pin.strip()
        row = db.query(AppSetting).filter(AppSetting.key == "admin_pin").first()
        if row:
            row.value = val
        else:
            db.add(AppSetting(key="admin_pin", value=val))
    if payload.new_staff_pin and payload.new_staff_pin.strip():
        val = payload.new_staff_pin.strip()
        row = db.query(AppSetting).filter(AppSetting.key == "staff_pin").first()
        if row:
            row.value = val
        else:
            db.add(AppSetting(key="staff_pin", value=val))
    db.commit()
    return {"status": "updated"}


@app.get("/api/medicines", response_model=List[MedicineOut], dependencies=[Depends(verify_staff)])
def list_medicines(q: str = "", db: Session = Depends(get_db)):
    query = db.query(Medicine)
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            (Medicine.name.ilike(term)) |
            (Medicine.category.ilike(term)) |
            (Medicine.batch_number.ilike(term))
        )
    return query.order_by(Medicine.name.asc()).all()


@app.post("/api/admin/medicines", response_model=MedicineOut, dependencies=[Depends(verify_admin)])
def add_or_restock_medicine(payload: MedicineCreate, db: Session = Depends(get_db)):
    clean_name = payload.name.strip()
    existing = db.query(Medicine).filter(Medicine.name.ilike(clean_name)).first()
    if existing:
        existing.stock += payload.stock
        existing.price = round(payload.price, 2)
        if payload.category:
            existing.category = payload.category.strip()
        if payload.batch_number:
            existing.batch_number = payload.batch_number.strip()
        if payload.expiry_date:
            existing.expiry_date = payload.expiry_date.strip()
        existing.low_stock_threshold = payload.low_stock_threshold
        db.commit()
        db.refresh(existing)
        return existing

    med = Medicine(
        name=clean_name,
        category=payload.category.strip() or "General",
        batch_number=payload.batch_number.strip(),
        expiry_date=payload.expiry_date.strip(),
        price=round(payload.price, 2),
        stock=payload.stock,
        low_stock_threshold=payload.low_stock_threshold,
    )
    db.add(med)
    db.commit()
    db.refresh(med)
    return med


@app.patch("/api/admin/medicines/{medicine_id}", response_model=MedicineOut, dependencies=[Depends(verify_admin)])
def update_medicine(medicine_id: int, payload: MedicineUpdate, db: Session = Depends(get_db)):
    med = db.query(Medicine).filter(Medicine.id == medicine_id).first()
    if not med:
        raise HTTPException(status_code=404, detail="Medicine not found")
    if payload.price is not None:
        med.price = round(payload.price, 2)
    if payload.stock_delta is not None:
        new_stock = med.stock + payload.stock_delta
        if new_stock < 0:
            raise HTTPException(status_code=400, detail="Stock cannot go below zero")
        med.stock = new_stock
    if payload.expiry_date is not None:
        med.expiry_date = payload.expiry_date.strip()
    if payload.batch_number is not None:
        med.batch_number = payload.batch_number.strip()
    db.commit()
    db.refresh(med)
    return med


@app.delete("/api/admin/medicines/{medicine_id}", dependencies=[Depends(verify_admin)])
def remove_medicine(medicine_id: int, db: Session = Depends(get_db)):
    med = db.query(Medicine).filter(Medicine.id == medicine_id).first()
    if not med:
        raise HTTPException(status_code=404, detail="Medicine not found")
    db.delete(med)
    db.commit()
    return {"status": "deleted", "id": medicine_id}


@app.post("/api/transactions", dependencies=[Depends(verify_staff)])
def record_transaction(payload: CheckoutRequest, db: Session = Depends(get_db)):
    clean_ref = payload.transaction_ref.strip()
    if clean_ref:
        dup = db.query(Sale).filter(Sale.transaction_ref == clean_ref).first()
        if dup:
            raise HTTPException(
                status_code=400,
                detail=f"Transaction Reference '{clean_ref}' was already used on receipt {dup.receipt_number}.",
            )

    total = 0.0
    sale_items = []

    for item in payload.items:
        med = db.query(Medicine).filter(Medicine.id == item.medicine_id).first()
        if not med:
