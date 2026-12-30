from collections import defaultdict
import csv
from datetime import datetime
from io import BytesIO, StringIO
from typing import List, Literal, Optional
import json
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
import pandas as pd
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from core.database import get_db
from core.database_models import BusinessCalendar, Order, OrderLineItem, Product, User
from core.dependencies import get_current_user, get_workspace_id, is_employee, require_roles
from core.logger import get_logger
from models.schemas import normalize_phone_number

router = APIRouter()
logger = get_logger(__name__)


def _parse_promotion(value) -> bool:
    """Parse CSV booleans explicitly; bool('0') is True in Python."""
    if pd.isna(value):
        return False
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


class LineItemInput(BaseModel):
    product_id: str = Field(min_length=1)
    quantity: int = Field(default=1, gt=0, le=1000000)
    unit_price: float = Field(ge=0)
    unit_cost: Optional[float] = Field(default=None, ge=0)
    inventory_level: Optional[int] = Field(default=None, ge=0)


class OrderCreate(BaseModel):
    customer_name: Optional[str] = None
    customer_phone: Optional[str] = None
    customer_email: Optional[str] = None
    order_time: Optional[str] = None
    channel: Optional[str] = None
    is_promotion: Optional[bool] = False
    notes: Optional[str] = None
    line_items: List[LineItemInput]

    @field_validator("customer_phone")
    @classmethod
    def validate_customer_phone(cls, value: Optional[str]) -> Optional[str]:
        return normalize_phone_number(value)


@router.post("", include_in_schema=False)
@router.post("/")
def create_order(
    order: OrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not order.line_items:
        raise HTTPException(status_code=400, detail="Order must have at least one item")

    ws_id = get_workspace_id(current_user)
    product_map = {
        p.product_id: p
        for p in db.query(Product).filter(Product.user_id == ws_id).all()
    }

    for item in order.line_items:
        if item.product_id not in product_map:
            raise HTTPException(status_code=400, detail=f"Product '{item.product_id}' not found")

    try:
        order_time = (
            datetime.fromisoformat(order.order_time.replace("Z", "+00:00")).replace(tzinfo=None)
            if order.order_time
            else datetime.utcnow()
        )
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid order_time ISO format")

    order_id = str(uuid.uuid4())
    total_revenue = sum(i.quantity * i.unit_price for i in order.line_items)
    total_cost = sum(
        i.quantity * (i.unit_cost if i.unit_cost is not None else (product_map[i.product_id].cost or 0.0))
        for i in order.line_items
    )
    total_profit = total_revenue - total_cost

    db_order = Order(
        user_id=ws_id,
        order_id=order_id,
        customer_name=order.customer_name,
        customer_phone=order.customer_phone,
        customer_email=order.customer_email,
        order_time=order_time,
        date=order_time.strftime("%Y-%m-%d"),
        channel=order.channel,
        is_promotion=order.is_promotion or False,
        notes=order.notes,
        total_revenue=round(total_revenue, 2),
        total_cost=round(total_cost, 2),
        total_profit=round(total_profit, 2),
    )
    db.add(db_order)

    for item in order.line_items:
        product = product_map[item.product_id]
        unit_cost = item.unit_cost if item.unit_cost is not None else product.cost
        if item.inventory_level is not None:
            product.stock_on_hand = item.inventory_level
        elif product.stock_on_hand is not None and product.stock_on_hand > 0:
            product.stock_on_hand = max(0, product.stock_on_hand - item.quantity)

        db.add(
            OrderLineItem(
                order_id=order_id,
                user_id=ws_id,
                product_id=item.product_id,
                quantity=item.quantity,
                unit_price=item.unit_price,
                unit_cost=unit_cost,
                inventory_level=item.inventory_level if item.inventory_level is not None else product.stock_on_hand,
            )
        )

    db.commit()
    db.refresh(db_order)
    from core.notifications import evaluate_inventory_notifications

    evaluate_inventory_notifications(ws_id, db)
    logger.info(f"Order {order_id} created for workspace {ws_id}")
    return {
        "order_id": order_id,
        "total_revenue": round(total_revenue, 2),
        "total_profit": None if is_employee(current_user) else round(total_profit, 2),
    }


@router.get("", include_in_schema=False)
@router.get("/")
def get_orders(
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ws_id = get_workspace_id(current_user)
    hide = is_employee(current_user)
    orders = (
        db.query(Order)
        .filter(Order.user_id == ws_id)
        .order_by(Order.order_time.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    if not orders:
        return []

    order_ids = [o.order_id for o in orders]
    all_items = (
        db.query(OrderLineItem)
        .filter(OrderLineItem.user_id == ws_id, OrderLineItem.order_id.in_(order_ids))
        .all()
    )
    items_by_order: dict[str, list] = defaultdict(list)
    for item in all_items:
        items_by_order[item.order_id].append({
            "product_id": item.product_id,
            "quantity": item.quantity,
            "unit_price": item.unit_price,
        })

    return [
        {
            "order_id": o.order_id,
            "customer_name": o.customer_name,
            "customer_phone": getattr(o, "customer_phone", None),
            "customer_email": o.customer_email,
            "order_time": o.order_time,
            "date": o.date,
            "channel": o.channel,
            "is_promotion": o.is_promotion,
            "total_revenue": o.total_revenue,
            "total_cost": None if hide else o.total_cost,
            "total_profit": None if hide else o.total_profit,
            "items": items_by_order.get(o.order_id, []),
        }
        for o in orders
    ]


@router.get("/summary")
def get_summary(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ws_id = get_workspace_id(current_user)
    hide = is_employee(current_user)
    cust_ident_expr = func.coalesce(
        func.nullif(Order.customer_phone, ""),
        func.nullif(Order.customer_email, ""),
        func.nullif(Order.customer_name, ""),
    )
    agg = (
        db.query(
            func.count(Order.id),
            func.coalesce(func.sum(Order.total_revenue), 0.0),
            func.coalesce(func.sum(Order.total_profit), 0.0),
            func.count(func.distinct(cust_ident_expr)),
            func.min(Order.date),
            func.max(Order.date),
        )
        .filter(Order.user_id == ws_id)
        .one()
    )
    total_orders, total_revenue, total_profit, unique_customers, start_date, end_date = agg
    line_item_count = (
        db.query(func.count(OrderLineItem.id))
        .filter(OrderLineItem.user_id == ws_id)
        .scalar()
        or 0
    )
    product_rows = (
        db.query(Product.product_id)
        .filter(Product.user_id == ws_id)
        .all()
    )
    products = [r[0] for r in product_rows]

    if not total_orders:
        return {
            "total_orders": 0,
            "total_line_items": 0,
            "total_revenue": 0.0,
            "total_profit": None if hide else 0.0,
            "unique_customers": 0,
            "date_range": None,
            "products": products,
        }

    return {
        "total_orders": int(total_orders),
        "total_line_items": int(line_item_count),
        "total_revenue": round(float(total_revenue), 2),
        "total_profit": None if hide else round(float(total_profit), 2),
        "unique_customers": int(unique_customers or 0),
        "date_range": {"start": start_date, "end": end_date},
        "products": products,
    }


@router.get("/aggregated")
def get_aggregated(
    granularity: Literal["daily", "weekly", "monthly"] = "daily",
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ws_id = get_workspace_id(current_user)
    hide = is_employee(current_user)
    daily_rows = (
        db.query(
            Order.date.label("date"),
            func.count(Order.id).label("orders"),
            func.coalesce(func.sum(Order.total_revenue), 0.0).label("revenue"),
            func.coalesce(func.sum(Order.total_profit), 0.0).label("profit"),
        )
        .filter(Order.user_id == ws_id)
        .group_by(Order.date)
        .order_by(Order.date.asc())
        .all()
    )
    if not daily_rows:
        return []

    if granularity == "daily":
        return [
            {
                "period": r.date,
                "orders": int(r.orders),
                "revenue": round(float(r.revenue), 2),
                "profit": None if hide else round(float(r.profit), 2),
            }
            for r in daily_rows
        ]

    df = pd.DataFrame([
        {
            "date": r.date,
            "orders": int(r.orders),
            "revenue": float(r.revenue),
            "profit": float(r.profit),
        }
        for r in daily_rows
    ])
    df["dt"] = pd.to_datetime(df["date"])
    df["period"] = (
        df["dt"].dt.to_period("W").astype(str)
        if granularity == "weekly"
        else df["dt"].dt.to_period("M").astype(str)
    )
    grouped = (
        df.groupby("period", sort=True)
        .agg(orders=("orders", "sum"), revenue=("revenue", "sum"), profit=("profit", "sum"))
        .reset_index()
    )
    return [
        {
            "period": row["period"],
            "orders": int(row["orders"]),
            "revenue": round(float(row["revenue"]), 2),
            "profit": None if hide else round(float(row["profit"]), 2),
        }
        for row in grouped.to_dict("records")
    ]


@router.get("/by-product")
def get_by_product(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ws_id = get_workspace_id(current_user)
    hide = is_employee(current_user)
    rows = (
        db.query(
            OrderLineItem.product_id,
            func.coalesce(func.sum(OrderLineItem.quantity), 0).label("total_quantity"),
            func.coalesce(func.sum(OrderLineItem.quantity * OrderLineItem.unit_price), 0.0).label("total_revenue"),
            func.coalesce(
                func.sum(OrderLineItem.quantity * (OrderLineItem.unit_price - func.coalesce(OrderLineItem.unit_cost, 0.0))),
                0.0,
            ).label("total_profit"),
            func.coalesce(func.avg(OrderLineItem.unit_price), 0.0).label("avg_price"),
            func.count(OrderLineItem.id).label("orders"),
        )
        .filter(OrderLineItem.user_id == ws_id)
        .group_by(OrderLineItem.product_id)
        .all()
    )
    return [
        {
            "product_id": r.product_id,
            "total_quantity": int(r.total_quantity),
            "total_revenue": round(float(r.total_revenue), 2),
            "total_profit": None if hide else round(float(r.total_profit), 2),
            "avg_price": round(float(r.avg_price), 2),
            "orders": int(r.orders),
        }
        for r in rows
    ]


@router.get("/customers")
def get_customers(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ws_id = get_workspace_id(current_user)
    hide = is_employee(current_user)
    ident_expr = func.coalesce(
        func.nullif(Order.customer_phone, ""),
        func.nullif(Order.customer_email, ""),
        func.nullif(Order.customer_name, ""),
    )
    rows = (
        db.query(
            ident_expr.label("customer_key"),
            func.max(Order.customer_name).label("customer_name"),
            func.max(Order.customer_phone).label("customer_phone"),
            func.max(Order.customer_email).label("customer_email"),
            func.count(Order.id).label("total_orders"),
            func.coalesce(func.sum(Order.total_revenue), 0.0).label("total_spent"),
            func.coalesce(func.sum(Order.total_profit), 0.0).label("total_profit"),
            func.min(Order.date).label("first_order"),
            func.max(Order.date).label("last_order"),
        )
        .filter(Order.user_id == ws_id, ident_expr.isnot(None))
        .group_by(ident_expr)
        .order_by(func.sum(Order.total_revenue).desc())
        .all()
    )
    return [
        {
            "customer_key": r.customer_key,
            "customer_name": r.customer_name,
            "customer_phone": r.customer_phone,
            "customer_email": r.customer_email,
            "total_orders": int(r.total_orders),
            "total_spent": round(float(r.total_spent), 2),
            "total_profit": None if hide else round(float(r.total_profit), 2),
            "first_order": r.first_order,
            "last_order": r.last_order,
        }
        for r in rows
    ]


@router.get("/template")
def download_template(current_user: User = Depends(get_current_user)):
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "customer_name", "customer_phone", "customer_email", "order_time", "channel",
        "is_promotion", "product_id", "quantity", "unit_price", "unit_cost", "inventory_level",
    ])
    writer.writerow(["Aarav Sharma", "9876543210", "", "2025-01-15 10:30:00", "in-store", "0", "P001", "2", "29.99", "15.00", "200"])
    writer.writerow(["Aarav Sharma", "9876543210", "", "2025-01-15 10:30:00", "in-store", "0", "P002", "1", "49.99", "25.00", "150"])
    writer.writerow(["Priya Nair", "9123456789", "priya@example.com", "2025-01-15 14:00:00", "online", "1", "P001", "3", "24.99", "15.00", "197"])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=orders_template.csv"},
    )


@router.post("/import")
async def import_orders(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only CSV files accepted")

    contents = await file.read()
    try:
        df = pd.read_csv(BytesIO(contents))
    except Exception:
        raise HTTPException(status_code=400, detail="Could not read CSV")

    required = {"product_id", "quantity", "unit_price"}
    missing = required - set(df.columns)
    if missing:
        raise HTTPException(status_code=400, detail=f"Missing columns: {sorted(missing)}")

    ws_id = get_workspace_id(current_user)
    product_map = {
        p.product_id: p
        for p in db.query(Product).filter(Product.user_id == ws_id).all()
    }

    ident_col = (
        "customer_phone"
        if "customer_phone" in df.columns
        else ("customer_email" if "customer_email" in df.columns else None)
    )
    if "order_time" in df.columns and ident_col:
        df["_order_key"] = df[ident_col].fillna("guest").astype(str) + "|" + df["order_time"].astype(str)
    else:
        df["_order_key"] = df.index.astype(str)

    errors = []
    orders_created = 0

    for order_key, group in df.groupby("_order_key"):
        order_time_str = group["order_time"].iloc[0] if "order_time" in group.columns else None
        try:
            order_time = (
                datetime.fromisoformat(str(order_time_str))
                if order_time_str and pd.notna(order_time_str)
                else datetime.utcnow()
            )
        except ValueError:
            errors.append(f"Invalid order_time for order group '{order_key}'")
            continue

        order_id = str(uuid.uuid4())
        raw_phone = (
            str(group["customer_phone"].iloc[0]).strip()
            if "customer_phone" in group.columns and pd.notna(group["customer_phone"].iloc[0])
            else None
        )
        if raw_phone and raw_phone.endswith(".0"):
            raw_phone = raw_phone[:-2]
        try:
            customer_phone = normalize_phone_number(raw_phone) if raw_phone else None
        except ValueError:
            customer_phone = raw_phone

        customer_email = (
            str(group["customer_email"].iloc[0]).strip()
            if "customer_email" in group.columns and pd.notna(group["customer_email"].iloc[0])
            else None
        )
        customer_name = (
            str(group["customer_name"].iloc[0]).strip()
            if "customer_name" in group.columns and pd.notna(group["customer_name"].iloc[0])
            else None
        )
        channel = (
            group["channel"].iloc[0]
            if "channel" in group.columns and pd.notna(group["channel"].iloc[0])
            else None
        )
        is_promotion = _parse_promotion(group["is_promotion"].iloc[0]) if "is_promotion" in group.columns else False

        line_items = []
        total_revenue = 0.0
        total_cost = 0.0

        for _, row in group.iterrows():
            pid = str(row["product_id"])
            if pid not in product_map:
                errors.append(f"Product '{pid}' not found")
                continue
            product = product_map[pid]
            try:
                qty = int(row["quantity"])
                price = float(row["unit_price"])
                cost = float(row["unit_cost"]) if "unit_cost" in row and pd.notna(row.get("unit_cost")) else (product.cost or 0.0)
                inventory_level = (
                    int(row["inventory_level"])
                    if "inventory_level" in row and pd.notna(row.get("inventory_level"))
                    else None
                )
            except (TypeError, ValueError):
                errors.append(f"Invalid quantity, price, cost, or inventory for product '{pid}'")
                continue
            if qty <= 0 or price < 0 or cost < 0 or (inventory_level is not None and inventory_level < 0):
                errors.append(f"Quantity, price, cost, and inventory must be valid non-negative values for product '{pid}'")
                continue

            if inventory_level is not None:
                product.stock_on_hand = inventory_level

            total_revenue += qty * price
            total_cost += qty * cost
            line_items.append(
                OrderLineItem(
                    order_id=order_id,
                    user_id=ws_id,
                    product_id=pid,
                    quantity=qty,
                    unit_price=price,
                    unit_cost=cost,
                    inventory_level=inventory_level,
                )
            )

        if not line_items:
            continue

        db.add(
            Order(
                user_id=ws_id,
                order_id=order_id,
                customer_name=customer_name,
                customer_phone=customer_phone,
                customer_email=customer_email,
                order_time=order_time,
                date=order_time.strftime("%Y-%m-%d"),
                channel=channel,
                is_promotion=is_promotion,
                total_revenue=round(total_revenue, 2),
                total_cost=round(total_cost, 2),
                total_profit=round(total_revenue - total_cost, 2),
            )
        )
        db.add_all(line_items)
        orders_created += 1

    db.commit()
    from core.notifications import evaluate_inventory_notifications

    evaluate_inventory_notifications(ws_id, db)
    return {"orders_created": orders_created, "errors": errors or None}


@router.post("/smart-import/preview")
async def smart_import_preview_endpoint(
    file: UploadFile = File(...),
    mapping_json: Optional[str] = Form(default=None),
    sheet_name: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not file.filename or not file.filename.lower().endswith((".csv", ".tsv", ".txt", ".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Upload a .csv, .tsv, or .xlsx/.xls spreadsheet")

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    mapping_override = None
    if mapping_json:
        try:
            parsed = json.loads(mapping_json)
            if isinstance(parsed, dict):
                mapping_override = parsed
        except Exception:
            raise HTTPException(status_code=400, detail="Invalid mapping_json payload")

    from services.smart_import import preview_smart_import

    ws_id = get_workspace_id(current_user)
    hide = is_employee(current_user)
    try:
        return preview_smart_import(
            db=db,
            ws_id=ws_id,
            filename=file.filename,
            contents=contents,
            mapping_override=mapping_override,
            sheet_name=sheet_name or None,
            hide_financials=hide,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error(f"Smart import preview failed: {exc}")
        raise HTTPException(status_code=400, detail=f"Could not inspect spreadsheet: {exc}")


@router.post("/smart-import/commit")
async def smart_import_commit_endpoint(
    file: UploadFile = File(...),
    mapping_json: str = Form(...),
    sheet_name: Optional[str] = Form(default=None),
    auto_create_products: bool = Form(default=True),
    save_profile: bool = Form(default=True),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not file.filename or not file.filename.lower().endswith((".csv", ".tsv", ".txt", ".xlsx", ".xls")):
        raise HTTPException(status_code=400, detail="Upload a .csv, .tsv, or .xlsx/.xls spreadsheet")

    contents = await file.read()
    if not contents:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    try:
        mapping = json.loads(mapping_json)
        if not isinstance(mapping, dict):
            raise ValueError("Mapping must be a JSON object")
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid mapping_json payload")

    # Employees cannot auto-create catalog products if restricted? Wait: Staff can log orders, and auto-creating products without cost exposure is helpful, or hide unit_cost if employee
    if is_employee(current_user):
        mapping = dict(mapping)
        mapping["unit_cost"] = None

    from services.smart_import import commit_smart_import

    ws_id = get_workspace_id(current_user)
    try:
        result = commit_smart_import(
            db=db,
            ws_id=ws_id,
            filename=file.filename,
            contents=contents,
            mapping=mapping,
            sheet_name=sheet_name or None,
            auto_create_products=auto_create_products,
            save_profile=save_profile,
        )
        return result
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.error(f"Smart import commit failed: {exc}")
        raise HTTPException(status_code=400, detail=f"Import failed: {exc}")


class CalendarEntry(BaseModel):
    date: str
    is_closed: Optional[bool] = False
    is_holiday: Optional[bool] = False
    is_festival: Optional[bool] = False
    note: Optional[str] = None


@router.post("/calendar")
def set_calendar(
    entry: CalendarEntry,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin")),
):
    ws_id = get_workspace_id(current_user)
    existing = (
        db.query(BusinessCalendar)
        .filter(BusinessCalendar.user_id == ws_id, BusinessCalendar.date == entry.date)
        .first()
    )
    if existing:
        for k, v in entry.model_dump(exclude_none=True).items():
            setattr(existing, k, v)
        db.commit()
        db.refresh(existing)
        return existing
    cal = BusinessCalendar(user_id=ws_id, **entry.model_dump())
    db.add(cal)
    db.commit()
    db.refresh(cal)
    return cal


@router.get("/calendar")
def get_calendar(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    ws_id = get_workspace_id(current_user)
    return (
        db.query(BusinessCalendar)
        .filter(BusinessCalendar.user_id == ws_id)
        .order_by(BusinessCalendar.date.desc())
        .all()
    )


@router.delete("/calendar/{entry_id}")
def delete_calendar_entry(
    entry_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin")),
):
    ws_id = get_workspace_id(current_user)
    row = (
        db.query(BusinessCalendar)
        .filter(BusinessCalendar.id == entry_id, BusinessCalendar.user_id == ws_id)
        .first()
    )
    if not row:
        raise HTTPException(status_code=404, detail="Calendar entry not found")
    db.delete(row)
    db.commit()
    return {"message": "Calendar entry deleted"}


@router.delete("/{order_id}")
def delete_order(
    order_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin")),
):
    ws_id = get_workspace_id(current_user)
    order = (
        db.query(Order)
        .filter(Order.order_id == order_id, Order.user_id == ws_id)
        .first()
    )
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    db.query(OrderLineItem).filter(OrderLineItem.order_id == order_id).delete()
    db.delete(order)
    db.commit()
    return {"message": "Order deleted"}
