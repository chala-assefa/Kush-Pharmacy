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

app = FastAPI(title="Kush Pharmacy POS", version="6.3.0")

DEFAULT_ADMIN_PIN = os.getenv("PHARMACY_ADMIN_PIN", "1234")
DEFAULT_STAFF_PIN = os.getenv("PHARMACY_STAFF_PIN", "0000")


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
                "src": "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 192 192'%3E%3Crect width='192' height='192' rx='36' fill='%230d9488'/%3E%3Cpath d='M80 44h32v36h36v32h-36v36H80v-36H44V80h36z' fill='%23fff'/%3E%3C/svg%3E",
                "sizes": "192x192",
                "type": "image/svg+xml",
            }
        ],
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
    if payload.pin.strip() not in (staff_pin, admin_pin):
        raise HTTPException(status_code=401, detail="Incorrect Assistant PIN")
    return {"status": "ok", "role": "admin" if payload.pin.strip() == admin_pin else "staff"}


@app.post("/api/admin/verify-pin")
def check_admin_pin(payload: PinCheckRequest, db: Session = Depends(get_db)):
    admin_pin, _ = get_pins(db)
    if payload.pin.strip() != admin_pin:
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
            (Medicine.name.ilike(term))
            | (Medicine.category.ilike(term))
            | (Medicine.batch_number.ilike(term))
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
            raise HTTPException(status_code=404, detail=f"Medicine ID {item.medicine_id} not found")
        if med.stock < item.quantity:
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient stock for {med.name} (available: {med.stock})",
            )
        med.stock -= item.quantity
        subtotal = round(med.price * item.quantity, 2)
        total = round(total + subtotal, 2)
        sale_items.append(
            SaleItem(
                medicine_id=med.id,
                medicine_name=med.name,
                quantity=item.quantity,
                unit_price=med.price,
                subtotal=subtotal,
            )
        )

    tendered = round(payload.amount_tendered, 2)
    if tendered < total:
        raise HTTPException(
            status_code=400,
            detail=f"Amount paid ({tendered:.2f} ETB) is less than total due ({total:.2f} ETB).",
        )

    change_due = round(tendered - total, 2)
    now_local = datetime.now()
    today_str = now_local.strftime("%Y-%m-%d")
    receipt_no = f"KP-{now_local.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"

    sale = Sale(
        receipt_number=receipt_no,
        sale_date=today_str,
        assistant_name=(payload.assistant_name.strip() or "Assistant Pharmacist"),
        total_amount=total,
        amount_tendered=tendered,
        change_due=change_due,
        payment_method=payload.payment_method,
        transaction_ref=clean_ref,
        items=sale_items,
    )
    db.add(sale)
    db.commit()
    db.refresh(sale)

    return {
        "receipt_number": sale.receipt_number,
        "sale_date": sale.sale_date,
        "assistant_name": sale.assistant_name,
        "created_at": sale.created_at.isoformat(),
        "payment_method": sale.payment_method,
        "transaction_ref": sale.transaction_ref,
        "total_amount": sale.total_amount,
        "amount_tendered": sale.amount_tendered,
        "change_due": sale.change_due,
        "items": [
            {
                "medicine_name": i.medicine_name,
                "quantity": i.quantity,
                "unit_price": i.unit_price,
                "subtotal": i.subtotal,
            }
            for i in sale.items
        ],
    }


@app.get("/api/daily-summary", dependencies=[Depends(verify_staff)])
def get_daily_summary(db: Session = Depends(get_db)):
    rows = (
        db.query(
            Sale.sale_date,
            func.count(Sale.id).label("transaction_count"),
            func.sum(Sale.total_amount).label("total_sold"),
        )
        .group_by(Sale.sale_date)
        .order_by(Sale.sale_date.desc())
        .all()
    )
    today_str = datetime.now().strftime("%Y-%m-%d")
    days = [
        {
            "sale_date": r.sale_date,
            "transaction_count": r.transaction_count,
            "total_sold": round(float(r.total_sold or 0.0), 2),
        }
        for r in rows
    ]
    today_total = next((d["total_sold"] for d in days if d["sale_date"] == today_str), 0.0)
    today_count = next((d["transaction_count"] for d in days if d["sale_date"] == today_str), 0)
    return {
        "today_date": today_str,
        "today_total_etb": today_total,
        "today_transactions": today_count,
        "daily_breakdown": days,
    }


@app.get("/api/transactions", dependencies=[Depends(verify_staff)])
def list_transactions(date: str = "", limit: int = 50, db: Session = Depends(get_db)):
    query = db.query(Sale)
    if date.strip():
        query = query.filter(Sale.sale_date == date.strip())
    sales = query.order_by(Sale.id.desc()).limit(limit).all()
    return [
        {
            "id": s.id,
            "receipt_number": s.receipt_number,
            "sale_date": s.sale_date,
            "assistant_name": s.assistant_name,
            "total_amount": s.total_amount,
            "amount_tendered": s.amount_tendered,
            "change_due": s.change_due,
            "payment_method": s.payment_method,
            "transaction_ref": s.transaction_ref,
            "created_at": s.created_at.isoformat(),
            "items": [
                {
                    "medicine_name": i.medicine_name,
                    "quantity": i.quantity,
                    "unit_price": i.unit_price,
                    "subtotal": i.subtotal,
                }
                for i in s.items
            ],
        }
        for s in sales
    ]
