from collections import defaultdict
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
import numpy as np
from pydantic import BaseModel, Field, model_validator
from scipy.stats import ttest_ind
from sqlalchemy.orm import Session

from core.database import get_db
from core.database_models import ABTest, Order, OrderLineItem, Product, User
from core.dependencies import get_current_user, get_workspace_id, is_employee, require_roles
from core.logger import get_logger
from core.notifications import create_notification

router = APIRouter()
logger = get_logger(__name__)


class ABTestCreate(BaseModel):
    product_id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    variant_a_price: float = Field(gt=0)
    variant_b_price: float = Field(gt=0)
    active_variant: Literal["A", "B"] = "A"
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    target_metric: Literal["revenue", "profit", "units"] = "revenue"
    notes: Optional[str] = None
    apply_active_price: bool = False

    @model_validator(mode="after")
    def validate_prices(self):
        if round(self.variant_a_price, 2) == round(self.variant_b_price, 2):
            raise ValueError("Variant A and Variant B prices must be different")
        return self


class ABTestCompleteRequest(BaseModel):
    winner: Optional[Literal["A", "B", "inconclusive"]] = None
    apply_winner_price: bool = False


class ABTestSwitchRequest(BaseModel):
    active_variant: Literal["A", "B"]
    apply_price_to_product: bool = True


def compute_ab_test_metrics(test: ABTest, user_id: int, db: Session) -> dict:
    """Evaluate orders for the test's product within [start_date, end_date] and split into Variant A vs B."""
    product = (
        db.query(Product)
        .filter(Product.user_id == user_id, Product.product_id == test.product_id)
        .first()
    )
    fallback_cost = float(product.cost) if product and product.cost is not None else 0.0

    query = (
        db.query(OrderLineItem, Order.date)
        .join(Order, Order.order_id == OrderLineItem.order_id)
        .filter(
            OrderLineItem.user_id == user_id,
            OrderLineItem.product_id == test.product_id,
            Order.date >= test.start_date,
        )
    )
    if test.end_date:
        query = query.filter(Order.date <= test.end_date)

    rows = query.all()

    variant_stats = {
        "A": {"orders": 0, "units": 0, "revenue": 0.0, "profit": 0.0, "daily": defaultdict(lambda: {"units": 0, "revenue": 0.0, "profit": 0.0})},
        "B": {"orders": 0, "units": 0, "revenue": 0.0, "profit": 0.0, "daily": defaultdict(lambda: {"units": 0, "revenue": 0.0, "profit": 0.0})},
    }

    for item, order_date in rows:
        dist_a = abs(float(item.unit_price) - float(test.variant_a_price))
        dist_b = abs(float(item.unit_price) - float(test.variant_b_price))
        variant = "A" if dist_a <= dist_b else "B"

        qty = int(item.quantity or 0)
        rev = float(item.unit_price) * qty
        unit_cost = float(item.unit_cost) if item.unit_cost is not None else fallback_cost
        prof = (float(item.unit_price) - unit_cost) * qty

        bucket = variant_stats[variant]
        bucket["orders"] += 1
        bucket["units"] += qty
        bucket["revenue"] += rev
        bucket["profit"] += prof
        bucket["daily"][order_date]["units"] += qty
        bucket["daily"][order_date]["revenue"] += rev
        bucket["daily"][order_date]["profit"] += prof

    def _summarize(variant_key: str) -> dict:
        b = variant_stats[variant_key]
        days = len(b["daily"])
        return {
            "price": round(test.variant_a_price if variant_key == "A" else test.variant_b_price, 2),
            "orders": b["orders"],
            "days_observed": days,
            "units_sold": b["units"],
            "total_revenue": round(b["revenue"], 2),
            "total_profit": round(b["profit"], 2),
            "avg_daily_units": round(b["units"] / days, 2) if days else 0.0,
            "avg_daily_revenue": round(b["revenue"] / days, 2) if days else 0.0,
            "avg_daily_profit": round(b["profit"] / days, 2) if days else 0.0,
        }

    summary_a = _summarize("A")
    summary_b = _summarize("B")

    metric_key = test.target_metric if test.target_metric in ("revenue", "profit", "units") else "revenue"
    daily_a = [d[metric_key] for d in variant_stats["A"]["daily"].values()]
    daily_b = [d[metric_key] for d in variant_stats["B"]["daily"].values()]

    p_value = None
    is_significant = False
    if len(daily_a) >= 2 and len(daily_b) >= 2:
        try:
            _, raw_p = ttest_ind(daily_a, daily_b, equal_var=False)
            if not np.isnan(raw_p):
                p_value = round(float(raw_p), 4)
                is_significant = bool(p_value < 0.05 and len(daily_a) >= 3 and len(daily_b) >= 3)
        except Exception:
            p_value = None

    avg_metric_key = f"avg_daily_{metric_key}"
    val_a = summary_a[avg_metric_key]
    val_b = summary_b[avg_metric_key]
    lift_pct = round(((val_b - val_a) / val_a) * 100, 2) if val_a > 0 else (100.0 if val_b > 0 else 0.0)

    if len(daily_a) == 0 or len(daily_b) == 0:
        recommended_winner = "insufficient_data"
    elif val_b > val_a:
        recommended_winner = "B"
    elif val_a > val_b:
        recommended_winner = "A"
    else:
        recommended_winner = "inconclusive"

    all_dates = sorted(set(variant_stats["A"]["daily"].keys()) | set(variant_stats["B"]["daily"].keys()))
    daily_series = [
        {
            "date": d,
            "variant_a": round(variant_stats["A"]["daily"][d][metric_key], 2) if d in variant_stats["A"]["daily"] else None,
            "variant_b": round(variant_stats["B"]["daily"][d][metric_key], 2) if d in variant_stats["B"]["daily"] else None,
        }
        for d in all_dates
    ]

    return {
        "id": test.id,
        "product_id": test.product_id,
        "product_name": product.product_name if product else test.product_id,
        "name": test.name,
        "variant_a_price": test.variant_a_price,
        "variant_b_price": test.variant_b_price,
        "active_variant": test.active_variant,
        "status": test.status,
        "start_date": test.start_date,
        "end_date": test.end_date,
        "target_metric": test.target_metric,
        "winner": test.winner,
        "notes": test.notes,
        "created_at": test.created_at,
        "variant_a": summary_a,
        "variant_b": summary_b,
        "lift_pct": lift_pct,
        "p_value": p_value,
        "is_significant": is_significant,
        "recommended_winner": recommended_winner,
        "daily_series": daily_series,
    }


def _redact_ab_profit(data: dict) -> dict:
    for key in ("variant_a", "variant_b"):
        if isinstance(data.get(key), dict):
            data[key].pop("total_profit", None)
            data[key].pop("avg_daily_profit", None)
    if isinstance(data.get("daily_series"), list):
        for row in data["daily_series"]:
            row.pop("profit", None)
    return data


@router.get("", include_in_schema=False)
@router.get("/")
def list_ab_tests(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    ws_id = get_workspace_id(current_user)
    hide = is_employee(current_user)
    tests = (
        db.query(ABTest)
        .filter(ABTest.user_id == ws_id)
        .order_by(ABTest.created_at.desc())
        .all()
    )
    results = [compute_ab_test_metrics(t, ws_id, db) for t in tests]
    return [_redact_ab_profit(r) if hide else r for r in results]


@router.post("", include_in_schema=False)
@router.post("/")
def create_ab_test(
    payload: ABTestCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin")),
):
    ws_id = get_workspace_id(current_user)
    product = (
        db.query(Product)
        .filter(Product.user_id == ws_id, Product.product_id == payload.product_id)
        .first()
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    for price_val in (payload.variant_a_price, payload.variant_b_price):
        if product.min_price is not None and price_val < product.min_price:
            raise HTTPException(status_code=400, detail=f"Price ${price_val} is below product min_price (${product.min_price})")
        if product.max_price is not None and price_val > product.max_price:
            raise HTTPException(status_code=400, detail=f"Price ${price_val} exceeds product max_price (${product.max_price})")

    test = ABTest(
        user_id=ws_id,
        product_id=payload.product_id,
        name=payload.name.strip(),
        variant_a_price=round(payload.variant_a_price, 2),
        variant_b_price=round(payload.variant_b_price, 2),
        active_variant=payload.active_variant,
        status="running",
        start_date=payload.start_date or datetime.utcnow().strftime("%Y-%m-%d"),
        end_date=payload.end_date,
        target_metric=payload.target_metric,
        notes=payload.notes,
    )
    db.add(test)
    if payload.apply_active_price:
        product.base_price = test.variant_a_price if payload.active_variant == "A" else test.variant_b_price
    db.commit()
    db.refresh(test)
    return compute_ab_test_metrics(test, ws_id, db)


@router.get("/{test_id}")
def get_ab_test(
    test_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ws_id = get_workspace_id(current_user)
    test = db.query(ABTest).filter(ABTest.id == test_id, ABTest.user_id == ws_id).first()
    if not test:
        raise HTTPException(status_code=404, detail="A/B test not found")
    res = compute_ab_test_metrics(test, ws_id, db)
    return _redact_ab_profit(res) if is_employee(current_user) else res


@router.post("/{test_id}/switch-variant")
def switch_active_variant(
    test_id: int,
    payload: ABTestSwitchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin")),
):
    ws_id = get_workspace_id(current_user)
    test = db.query(ABTest).filter(ABTest.id == test_id, ABTest.user_id == ws_id).first()
    if not test:
        raise HTTPException(status_code=404, detail="A/B test not found")
    if test.status != "running":
        raise HTTPException(status_code=400, detail="Can only switch variant on a running test")

    test.active_variant = payload.active_variant
    if payload.apply_price_to_product:
        product = (
            db.query(Product)
            .filter(Product.user_id == ws_id, Product.product_id == test.product_id)
            .first()
        )
        if product:
            product.base_price = test.variant_a_price if payload.active_variant == "A" else test.variant_b_price

    db.commit()
    db.refresh(test)
    return compute_ab_test_metrics(test, ws_id, db)


@router.post("/{test_id}/complete")
def complete_ab_test(
    test_id: int,
    payload: ABTestCompleteRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin")),
):
    ws_id = get_workspace_id(current_user)
    test = db.query(ABTest).filter(ABTest.id == test_id, ABTest.user_id == ws_id).first()
    if not test:
        raise HTTPException(status_code=404, detail="A/B test not found")

    metrics = compute_ab_test_metrics(test, ws_id, db)
    winner = payload.winner
    if not winner:
        rec = metrics["recommended_winner"]
        winner = rec if rec in ("A", "B") else "inconclusive"

    test.status = "completed"
    test.winner = winner
    if not test.end_date:
        test.end_date = datetime.utcnow().strftime("%Y-%m-%d")

    if payload.apply_winner_price and winner in ("A", "B"):
        product = (
            db.query(Product)
            .filter(Product.user_id == ws_id, Product.product_id == test.product_id)
            .first()
        )
        if product:
            winning_price = test.variant_a_price if winner == "A" else test.variant_b_price
            product.base_price = winning_price

    owner = db.query(User).filter(User.id == ws_id).first() or current_user
    create_notification(
        db=db,
        user=owner,
        notif_type="ab_test_winner",
        title=f"A/B Test Completed: {test.name}",
        message=f"Winner: Variant {winner} (Lift: {metrics['lift_pct']}%, p={metrics['p_value']}).",
        severity="info",
        product_id=test.product_id,
        dedup_hours=0,
        send_email=False,
    )

    db.commit()
    db.refresh(test)
    return compute_ab_test_metrics(test, ws_id, db)


@router.delete("/{test_id}")
def delete_ab_test(
    test_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin")),
):
    ws_id = get_workspace_id(current_user)
    test = db.query(ABTest).filter(ABTest.id == test_id, ABTest.user_id == ws_id).first()
    if not test:
        raise HTTPException(status_code=404, detail="A/B test not found")
    db.delete(test)
    db.commit()
    return {"deleted": True}
