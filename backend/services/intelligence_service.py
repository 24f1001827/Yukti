from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from core.database_models import Order, OrderLineItem, Prediction, Product
from services.analytics import compare_periods, detect_anomalies, get_data_context, get_sales


def _interpolate_curve_demand(curve: list[dict[str, Any]], target_price: float, fallback_elasticity: float = -1.35) -> float:
    """Piecewise-linear demand lookup along a SKU's trained price-demand curve with smooth boundary extrapolation."""
    pts = sorted(
        (
            (float(p["price"]), max(0.0, float(p.get("predicted_demand") or 0.0)))
            for p in curve
            if p.get("price") is not None
        ),
        key=lambda x: x[0],
    )
    if not pts:
        return 0.0
    if len(pts) == 1:
        base_p, base_q = pts[0]
        if base_p <= 0 or target_price <= 0:
            return base_q
        return max(0.05, base_q * ((target_price / base_p) ** fallback_elasticity))

    if target_price <= pts[0][0]:
        base_p, base_q = pts[0]
        if base_p > 0 and target_price > 0:
            return max(0.05, base_q * ((target_price / base_p) ** fallback_elasticity))
        return base_q

    if target_price >= pts[-1][0]:
        base_p, base_q = pts[-1]
        if base_p > 0 and target_price > 0:
            return max(0.05, base_q * ((target_price / base_p) ** fallback_elasticity))
        return base_q

    for i in range(len(pts) - 1):
        p0, q0 = pts[i]
        p1, q1 = pts[i + 1]
        if p0 <= target_price <= p1:
            if abs(p1 - p0) < 1e-9:
                return q0
            ratio = (target_price - p0) / (p1 - p0)
            return max(0.0, q0 + ratio * (q1 - q0))
    return pts[-1][1]


def compute_customer_retention(
    db: Session,
    ws_id: int,
    hide_financials: bool = False,
) -> dict[str, Any]:
    """Compute repeat purchase rate, average reorder cycle, top buyers, and overdue at-risk repeat customers."""
    orders = (
        db.query(Order)
        .filter(Order.user_id == ws_id)
        .order_by(Order.date.asc(), Order.order_time.asc())
        .all()
    )
    if not orders:
        return {
            "reference_date": None,
            "total_identified_customers": 0,
            "repeat_customers_count": 0,
            "repeat_rate_pct": 0.0,
            "at_risk_count": 0,
            "at_risk_historical_revenue": 0.0,
            "top_customers": [],
            "at_risk_customers": [],
        }

    latest_date_str = max(o.date for o in orders if o.date)
    ref_dt = datetime.strptime(latest_date_str, "%Y-%m-%d")

    by_customer: dict[str, dict[str, Any]] = {}
    for o in orders:
        phone = (getattr(o, "customer_phone", None) or "").strip()
        email = (o.customer_email or "").strip()
        name = (o.customer_name or "").strip()
        key = phone.lower() if phone else (email.lower() if email else name.lower())
        if not key or key in {"guest", "walk-in", "walk in", "unknown", "anonymous"}:
            continue

        rec = by_customer.get(key)
        if not rec:
            rec = {
                "customer_key": key,
                "customer_name": name or phone or (email.split("@")[0] if email else "Customer"),
                "customer_phone": phone or None,
                "customer_email": email or None,
                "orders_count": 0,
                "total_spent": 0.0,
                "total_profit": 0.0,
                "dates": [],
            }
            by_customer[key] = rec
        else:
            if name and rec["customer_name"] in {rec["customer_phone"], (rec["customer_email"] or "").split("@")[0], "Customer"}:
                rec["customer_name"] = name
            if phone and not rec["customer_phone"]:
                rec["customer_phone"] = phone
            if email and not rec["customer_email"]:
                rec["customer_email"] = email

        rec["orders_count"] += 1
        rec["total_spent"] += float(o.total_revenue or 0.0)
        rec["total_profit"] += float(o.total_profit or 0.0)
        if o.date:
            rec["dates"].append(o.date)

    customers_list: list[dict[str, Any]] = []
    at_risk_list: list[dict[str, Any]] = []
    repeat_count = 0

    for rec in by_customer.values():
        orders_cnt = rec["orders_count"]
        if orders_cnt >= 2:
            repeat_count += 1

        distinct_dates = sorted(set(rec["dates"]))
        first_date = distinct_dates[0] if distinct_dates else latest_date_str
        last_date = distinct_dates[-1] if distinct_dates else latest_date_str
        last_dt = datetime.strptime(last_date, "%Y-%m-%d")
        days_since = max(0, (ref_dt - last_dt).days)

        avg_cycle_days: Optional[float] = None
        if len(distinct_dates) >= 2:
            first_dt = datetime.strptime(first_date, "%Y-%m-%d")
            span = max(1, (last_dt - first_dt).days)
            avg_cycle_days = round(span / (len(distinct_dates) - 1), 1)
        elif orders_cnt >= 2:
            avg_cycle_days = 7.0

        status = "new"
        overdue_ratio: Optional[float] = None
        if orders_cnt >= 2 and avg_cycle_days is not None:
            threshold = max(avg_cycle_days * 1.8, avg_cycle_days + 5.0)
            overdue_ratio = round(days_since / max(avg_cycle_days, 1.0), 2)
            if days_since >= threshold:
                status = "at_risk"
            else:
                status = "loyal"

        item: dict[str, Any] = {
            "customer_name": rec["customer_name"],
            "customer_phone": rec["customer_phone"],
            "customer_email": rec["customer_email"],
            "orders_count": orders_cnt,
            "total_spent": round(rec["total_spent"], 2),
            "avg_order_value": round(rec["total_spent"] / max(1, orders_cnt), 2),
            "first_order": first_date,
            "last_order": last_date,
            "avg_cycle_days": avg_cycle_days,
            "days_since_last_order": days_since,
            "overdue_ratio": overdue_ratio,
            "status": status,
        }
        if not hide_financials:
            item["total_profit"] = round(rec["total_profit"], 2)

        customers_list.append(item)
        if status == "at_risk":
            at_risk_list.append(item)

    customers_list.sort(key=lambda c: c["total_spent"], reverse=True)
    at_risk_list.sort(key=lambda c: c["total_spent"], reverse=True)

    total_identified = len(customers_list)
    repeat_rate = round((repeat_count / total_identified) * 100.0, 1) if total_identified > 0 else 0.0
    at_risk_rev = round(sum(c["total_spent"] for c in at_risk_list), 2)

    return {
        "reference_date": latest_date_str,
        "total_identified_customers": total_identified,
        "repeat_customers_count": repeat_count,
        "repeat_rate_pct": repeat_rate,
        "at_risk_count": len(at_risk_list),
        "at_risk_historical_revenue": at_risk_rev,
        "top_customers": customers_list[:25],
        "at_risk_customers": at_risk_list[:25],
    }


def _recent_sku_velocity(db: Session, ws_id: int, window_days: int = 30) -> tuple[dict[str, dict[str, float]], Optional[str]]:
    latest_date = db.query(func.max(Order.date)).filter(Order.user_id == ws_id).scalar()
    if not latest_date:
        return {}, None

    end_dt = datetime.strptime(latest_date, "%Y-%m-%d")
    start_str = (end_dt - timedelta(days=window_days - 1)).strftime("%Y-%m-%d")

    rows = (
        db.query(
            OrderLineItem.product_id,
            func.coalesce(func.sum(OrderLineItem.quantity), 0).label("units"),
            func.coalesce(func.sum(OrderLineItem.quantity * OrderLineItem.unit_price), 0.0).label("revenue"),
            func.min(Order.date).label("first_d"),
            func.max(Order.date).label("last_d"),
        )
        .join(Order, Order.order_id == OrderLineItem.order_id)
        .filter(OrderLineItem.user_id == ws_id, Order.date >= start_str, Order.date <= latest_date)
        .group_by(OrderLineItem.product_id)
        .all()
    )

    first_any = db.query(func.min(Order.date)).filter(Order.user_id == ws_id, Order.date >= start_str).scalar()
    active_span = window_days
    if first_any:
        span_calc = (end_dt - datetime.strptime(first_any, "%Y-%m-%d")).days + 1
        active_span = max(1, min(window_days, span_calc))

    vel: dict[str, dict[str, float]] = {}
    for r in rows:
        units = float(r.units or 0.0)
        rev = float(r.revenue or 0.0)
        vel[r.product_id] = {
            "daily_units": units / active_span,
            "avg_price": (rev / units) if units > 0 else 0.0,
            "period_units": units,
            "period_revenue": rev,
        }
    return vel, latest_date


def simulate_business_scenario(
    db: Session,
    ws_id: int,
    price_change_pct: float = 0.0,
    cost_change_pct: float = 0.0,
    promo_demand_lift_pct: float = 0.0,
    horizon_days: int = 30,
    category: Optional[str] = None,
    hide_financials: bool = False,
) -> dict[str, Any]:
    """Simulate multi-variable price, cost, and demand shifts across the catalog over horizon_days."""
    horizon = max(7, min(int(horizon_days or 30), 90))
    all_products = db.query(Product).filter(Product.user_id == ws_id).order_by(Product.product_id.asc()).all()
    categories = sorted({p.category for p in all_products if p.category})

    products = [
        p for p in all_products
        if not category or category == "all" or (p.category or "").lower() == category.strip().lower()
    ]

    latest_pred = (
        db.query(Prediction)
        .filter(Prediction.user_id == ws_id)
        .order_by(Prediction.created_at.desc())
        .first()
    )
    pred_by_sku: dict[str, dict[str, Any]] = {}
    if latest_pred and latest_pred.product_results:
        for pr in latest_pred.product_results:
            if pr.get("product"):
                pred_by_sku[str(pr["product"])] = pr

    vel_map, latest_order_date = _recent_sku_velocity(db, ws_id, window_days=30)

    if hide_financials:
        cost_change_pct = 0.0

    base_total_rev = 0.0
    base_total_cost = 0.0
    base_total_units = 0.0

    scen_total_rev = 0.0
    scen_total_cost = 0.0
    scen_total_units = 0.0

    sku_rows: list[dict[str, Any]] = []
    collisions: list[dict[str, Any]] = []

    demand_mult = max(0.05, 1.0 + (promo_demand_lift_pct / 100.0))

    for p in products:
        pid = p.product_id
        pr = pred_by_sku.get(pid)
        vel = vel_map.get(pid, {})

        base_price = float(
            p.base_price
            if (p.base_price is not None and p.base_price > 0)
            else (vel.get("avg_price") or (pr.get("optimal_price") if pr else 0.0) or 0.0)
        )
        if base_price <= 0:
            continue

        base_cost = float(p.cost) if (p.cost is not None and p.cost >= 0) else round(base_price * 0.58, 2)

        curve = pr.get("curve") if pr else None
        if curve:
            base_daily_u = _interpolate_curve_demand(curve, base_price)
        elif vel.get("daily_units", 0.0) > 0:
            base_daily_u = float(vel["daily_units"])
        elif pr and pr.get("predicted_demand"):
            base_daily_u = float(pr["predicted_demand"])
        else:
            base_daily_u = 1.0

        sim_price = round(max(0.01, base_price * (1.0 + price_change_pct / 100.0)), 2)
        sim_cost = round(max(0.0, base_cost * (1.0 + cost_change_pct / 100.0)), 2)

        limit_warning = None
        if p.min_price is not None and sim_price < p.min_price:
            limit_warning = f"Below min limit (${p.min_price})"
        elif p.max_price is not None and sim_price > p.max_price:
            limit_warning = f"Above max limit (${p.max_price})"

        if curve:
            sim_daily_u = _interpolate_curve_demand(curve, sim_price) * demand_mult
        else:
            price_ratio = sim_price / base_price if base_price > 0 else 1.0
            sim_daily_u = base_daily_u * (price_ratio ** (-1.35)) * demand_mult

        sim_daily_u = max(0.0, sim_daily_u)

        b_units = round(base_daily_u * horizon, 1)
        s_units = round(sim_daily_u * horizon, 1)

        b_rev = round(b_units * base_price, 2)
        s_rev = round(s_units * sim_price, 2)

        b_cost_tot = round(b_units * base_cost, 2)
        s_cost_tot = round(s_units * sim_cost, 2)

        base_total_units += b_units
        base_total_rev += b_rev
        base_total_cost += b_cost_tot

        scen_total_units += s_units
        scen_total_rev += s_rev
        scen_total_cost += s_cost_tot

        stock = int(p.stock_on_hand or 0)
        lead_days = int(p.lead_time_days or 7)
        days_until_stockout = round(stock / sim_daily_u, 1) if sim_daily_u > 0.01 else 999.0

        if sim_daily_u > 0.05 and (days_until_stockout <= lead_days or days_until_stockout < min(horizon, 14)):
            needed_for_horizon = max(0, int(round(s_units - stock)))
            needed_for_lead = max(0, int(round(sim_daily_u * lead_days * 1.5 - stock)))
            shortfall = max(needed_for_horizon, needed_for_lead, 1)
            lost_days = max(0.0, min(float(horizon), float(lead_days)) - days_until_stockout)
            rev_at_risk = round(max(lost_days, 1.0) * sim_daily_u * sim_price, 2)
            collisions.append({
                "product_id": pid,
                "product_name": p.product_name,
                "stock_on_hand": stock,
                "lead_time_days": lead_days,
                "simulated_daily_units": round(sim_daily_u, 2),
                "days_until_stockout": days_until_stockout,
                "collides_before_replenishment": days_until_stockout <= lead_days,
                "recommended_order_qty": shortfall,
                "revenue_at_risk": rev_at_risk,
            })

        sku_item: dict[str, Any] = {
            "product_id": pid,
            "product_name": p.product_name,
            "category": p.category or "Uncategorized",
            "baseline_price": round(base_price, 2),
            "simulated_price": sim_price,
            "baseline_units": b_units,
            "scenario_units": s_units,
            "baseline_revenue": b_rev,
            "scenario_revenue": s_rev,
            "revenue_delta": round(s_rev - b_rev, 2),
            "stock_on_hand": stock,
            "days_until_stockout": days_until_stockout if days_until_stockout < 999 else None,
            "limit_warning": limit_warning,
            "used_trained_curve": bool(curve),
        }
        if not hide_financials:
            b_prof = round(b_rev - b_cost_tot, 2)
            s_prof = round(s_rev - s_cost_tot, 2)
            sku_item["baseline_profit"] = b_prof
            sku_item["scenario_profit"] = s_prof
            sku_item["profit_delta"] = round(s_prof - b_prof, 2)
        sku_rows.append(sku_item)

    sku_rows.sort(key=lambda r: abs(r["revenue_delta"]), reverse=True)
    collisions.sort(key=lambda c: c["days_until_stockout"])

    base_profit = round(base_total_rev - base_total_cost, 2)
    scen_profit = round(scen_total_rev - scen_total_cost, 2)
    base_margin = round((base_profit / base_total_rev) * 100.0, 1) if base_total_rev > 0 else 0.0
    scen_margin = round((scen_profit / scen_total_rev) * 100.0, 1) if scen_total_rev > 0 else 0.0

    def _pct(a: float, b: float) -> float:
        if abs(a) < 1e-6:
            return 100.0 if b > 0 else 0.0
        return round(((b - a) / abs(a)) * 100.0, 1)

    baseline_summary: dict[str, Any] = {
        "revenue": round(base_total_rev, 2),
        "units": round(base_total_units, 1),
    }
    scenario_summary: dict[str, Any] = {
        "revenue": round(scen_total_rev, 2),
        "units": round(scen_total_units, 1),
    }
    deltas_summary: dict[str, Any] = {
        "revenue_delta": round(scen_total_rev - base_total_rev, 2),
        "revenue_pct": _pct(base_total_rev, scen_total_rev),
        "units_delta": round(scen_total_units - base_total_units, 1),
        "units_pct": _pct(base_total_units, scen_total_units),
    }

    if not hide_financials:
        baseline_summary["profit"] = base_profit
        baseline_summary["margin_pct"] = base_margin
        scenario_summary["profit"] = scen_profit
        scenario_summary["margin_pct"] = scen_margin
        deltas_summary["profit_delta"] = round(scen_profit - base_profit, 2)
        deltas_summary["profit_pct"] = _pct(base_profit, scen_profit)
        deltas_summary["margin_pts_delta"] = round(scen_margin - base_margin, 1)

    return {
        "horizon_days": horizon,
        "inputs": {
            "price_change_pct": price_change_pct,
            "cost_change_pct": None if hide_financials else cost_change_pct,
            "promo_demand_lift_pct": promo_demand_lift_pct,
            "category": category or "all",
        },
        "has_trained_forecast": bool(latest_pred),
        "latest_order_date": latest_order_date,
        "categories": categories,
        "skus_evaluated": len(sku_rows),
        "baseline": baseline_summary,
        "scenario": scenario_summary,
        "deltas": deltas_summary,
        "stockout_collisions": collisions[:15],
        "sku_breakdown": sku_rows[:30],
    }


def build_intelligence_feed(
    db: Session,
    ws_id: int,
    hide_financials: bool = False,
) -> dict[str, Any]:
    """Assemble proactive, deterministic root-cause intelligence cards with evidence provenance."""
    ctx = get_data_context(db, ws_id)
    cards: list[dict[str, Any]] = []

    latest_pred = (
        db.query(Prediction)
        .filter(Prediction.user_id == ws_id)
        .order_by(Prediction.created_at.desc())
        .first()
    )

    # 1. Period-over-Period Root-Cause Decomposition Card
    if ctx["data_range"] and ctx["total_orders"] >= 2:
        start_dt = datetime.strptime(ctx["data_range"]["start"], "%Y-%m-%d")
        end_dt = datetime.strptime(ctx["data_range"]["end"], "%Y-%m-%d")
        total_span = max(1, (end_dt - start_dt).days + 1)

        if total_span >= 4:
            win = 7 if total_span >= 14 else max(2, total_span // 2)
            b_start = (end_dt - timedelta(days=win - 1)).strftime("%Y-%m-%d")
            b_end = end_dt.strftime("%Y-%m-%d")
            a_end_dt = end_dt - timedelta(days=win)
            a_start = (a_end_dt - timedelta(days=win - 1)).strftime("%Y-%m-%d")
            a_end = a_end_dt.strftime("%Y-%m-%d")

            comp = compare_periods(db, ws_id, a_start=a_start, a_end=a_end, b_start=b_start, b_end=b_end)
            rev_a = comp["period_a"]["revenue"]
            rev_b = comp["period_b"]["revenue"]

            if rev_a > 0 or rev_b > 0:
                pct = comp["deltas"]["revenue"]["pct_change"]
                delta_val = comp["deltas"]["revenue"]["delta"]
                decomp = comp.get("revenue_decomposition") or {}
                p_eff = float(decomp.get("price_effect") or 0.0)
                v_eff = float(decomp.get("volume_effect") or 0.0)
                m_eff = float(decomp.get("mix_effect") or 0.0)
                abs_sum = abs(p_eff) + abs(v_eff) + abs(m_eff) or 1.0

                drivers = [
                    {
                        "label": "Order Volume Shift",
                        "impact": round(v_eff, 2),
                        "share_pct": round((abs(v_eff) / abs_sum) * 100),
                        "direction": "up" if v_eff >= 0 else "down",
                    },
                    {
                        "label": "Selling Price Realization",
                        "impact": round(p_eff, 2),
                        "share_pct": round((abs(p_eff) / abs_sum) * 100),
                        "direction": "up" if p_eff >= 0 else "down",
                    },
                    {
                        "label": "Catalog Mix Shift",
                        "impact": round(m_eff, 2),
                        "share_pct": round((abs(m_eff) / abs_sum) * 100),
                        "direction": "up" if m_eff >= 0 else "down",
                    },
                ]
                drivers.sort(key=lambda d: abs(d["impact"]), reverse=True)
                top_sku = (decomp.get("top_sku_drivers") or [None])[0]

                direction_word = "grew" if delta_val >= 0 else "declined"
                severity = "positive" if pct >= 4 else ("critical" if pct <= -10 else ("warning" if pct < 0 else "info"))
                primary = drivers[0]
                sku_clause = (
                    f" {top_sku['label']} ({top_sku['product_id']}) led the shift (${abs(top_sku['revenue_delta']):,.0f})."
                    if top_sku and abs(top_sku.get("revenue_delta", 0)) > 0
                    else ""
                )

                cards.append({
                    "id": "root-cause-period",
                    "category": "root_cause",
                    "category_label": "Revenue Root Cause",
                    "severity": severity,
                    "headline": f"Revenue {direction_word} {abs(pct):.1f}% over the latest {win}-day window",
                    "metric_badge": f"{'+' if delta_val >= 0 else '-'}${abs(delta_val):,.0f}",
                    "summary": (
                        f"Comparing {b_start}→{b_end} (${rev_b:,.0f}) against {a_start}→{a_end} (${rev_a:,.0f}): "
                        f"{primary['label'].lower()} accounted for {primary['share_pct']}% of the movement.{sku_clause}"
                    ),
                    "drivers": drivers,
                    "evidence": f"{comp['period_b']['orders']} orders vs {comp['period_a']['orders']} prior orders · {win}-day window",
                    "primary_action": {"label": "Simulate Counter-Move", "route": "/decision-lab"},
                    "ask_prompt": f"Explain why our revenue changed between {a_start}..{a_end} and {b_start}..{b_end} and what we should do next.",
                })

    # 2. Stockout Runway & Replenishment Risk Card
    vel_map, _ = _recent_sku_velocity(db, ws_id, window_days=30)
    products = db.query(Product).filter(Product.user_id == ws_id).all()
    urgent_stock: list[dict[str, Any]] = []
    for p in products:
        stock = int(p.stock_on_hand or 0)
        lead = int(p.lead_time_days or 7)
        daily_u = float(vel_map.get(p.product_id, {}).get("daily_units") or 0.0)
        if daily_u <= 0 and latest_pred and latest_pred.inventory_recommendations:
            rec = next((r for r in latest_pred.inventory_recommendations if r.get("product_id") == p.product_id), None)
            if rec and rec.get("avg_daily_demand"):
                daily_u = float(rec["avg_daily_demand"])
        if daily_u <= 0.05:
            continue
        cover_days = round(stock / daily_u, 1)
        if cover_days <= lead * 1.25:
            price_est = float(p.base_price or vel_map.get(p.product_id, {}).get("avg_price") or 0.0)
            urgent_stock.append({
                "product_id": p.product_id,
                "product_name": p.product_name,
                "stock_on_hand": stock,
                "lead_time_days": lead,
                "cover_days": cover_days,
                "daily_revenue_at_risk": round(daily_u * price_est, 2),
            })

    if urgent_stock:
        urgent_stock.sort(key=lambda x: x["cover_days"])
        worst = urgent_stock[0]
        total_daily_risk = sum(x["daily_revenue_at_risk"] for x in urgent_stock)
        is_crit = worst["cover_days"] <= worst["lead_time_days"]
        cards.append({
            "id": "stock-runway-watch",
            "category": "inventory",
            "category_label": "Stock Runway Watch",
            "severity": "critical" if is_crit else "warning",
            "headline": (
                f"{worst['product_name']} has {worst['cover_days']} days of stock left vs {worst['lead_time_days']}-day supplier lead time"
                if len(urgent_stock) == 1
                else f"{len(urgent_stock)} products risk stocking out before supplier replenishment arrives"
            ),
            "metric_badge": f"${total_daily_risk:,.0f}/day at risk" if total_daily_risk > 0 else f"{worst['stock_on_hand']} units left",
            "summary": (
                f"Lowest runway: {worst['product_name']} ({worst['product_id']}) with {worst['stock_on_hand']} units on hand "
                f"({worst['cover_days']} days cover). Place a purchase order or nudge price slightly upward to pace demand."
            ),
            "drivers": [
                {
                    "label": f"{u['product_name']} ({u['product_id']})",
                    "impact": u["cover_days"],
                    "unit": "days left",
                    "share_pct": max(8, min(100, round((u["cover_days"] / max(1, u["lead_time_days"] * 2)) * 100))),
                    "direction": "down" if u["cover_days"] <= u["lead_time_days"] else "neutral",
                }
                for u in urgent_stock[:3]
            ],
            "evidence": f"Live catalog stock vs 30-day unit velocity across {len(products)} SKUs",
            "primary_action": {"label": "Review Stock Health", "route": "/inventory"},
            "ask_prompt": f"Which products are at risk of stocking out soon, especially {worst['product_id']}, and what restock or pricing move should we make?",
        })

    # 3. Unusual Sales Spike / Drop Investigation Card
    anomalies = detect_anomalies(db, ws_id)
    if anomalies:
        # Pick the most recent notable anomaly among the top 5
        recent_top = sorted(anomalies[:5], key=lambda a: a["date"], reverse=True)[0]
        is_spike = recent_top["direction"] == "spike"
        base_mean = max(1.0, float(recent_top["baseline_mean_revenue"]))
        mult_pct = round(((recent_top["revenue"] - base_mean) / base_mean) * 100)

        causes = []
        if recent_top.get("had_promotion"):
            causes.append("an active promotional discount")
        if recent_top.get("calendar_context"):
            causes.append(f"calendar event ({recent_top['calendar_context']})")
        cause_text = (
            f"Coincided with {' and '.join(causes)}."
            if causes
            else "No promotion or calendar holiday was logged on this date — worth checking channel traffic or bulk orders."
        )

        cards.append({
            "id": f"anomaly-{recent_top['date']}",
            "category": "anomaly",
            "category_label": "Unusual Activity",
            "severity": "positive" if is_spike else "warning",
            "headline": f"Unusual daily revenue {'surge' if is_spike else 'dip'} on {recent_top['date']} ({'+' if mult_pct >= 0 else ''}{mult_pct}% vs normal)",
            "metric_badge": f"${recent_top['revenue']:,.0f}",
            "summary": (
                f"Daily sales reached ${recent_top['revenue']:,.0f} ({recent_top['units']} units) compared to your typical "
                f"${base_mean:,.0f}/day baseline. {cause_text}"
            ),
            "drivers": [],
            "evidence": f"Cross-checked against promotions & business calendar · {len(anomalies)} unusual day(s) found",
            "primary_action": {"label": "Inspect Orders", "route": "/orders"},
            "ask_prompt": f"Investigate what caused the unusual revenue {recent_top['direction']} on {recent_top['date']} and which products drove it.",
        })

    # 4. Repeat Customer Churn Watch Card
    retention = compute_customer_retention(db, ws_id, hide_financials=hide_financials)
    if retention["at_risk_count"] > 0:
        top_risk = retention["at_risk_customers"][0]
        cards.append({
            "id": "retention-watch",
            "category": "retention",
            "category_label": "Customer Retention",
            "severity": "warning",
            "headline": f"{retention['at_risk_count']} repeat buyer(s) are overdue past their usual reorder cycle",
            "metric_badge": f"${retention['at_risk_historical_revenue']:,.0f} LTV",
            "summary": (
                f"Top overdue account: {top_risk['customer_name']} ({top_risk['orders_count']} past orders, "
                f"${top_risk['total_spent']:,.0f} spent) typically reorders every {top_risk['avg_cycle_days']} days "
                f"but has been inactive for {top_risk['days_since_last_order']} days."
            ),
            "drivers": [],
            "evidence": f"{retention['repeat_rate_pct']}% repeat buyer rate across {retention['total_identified_customers']} identified customers",
            "primary_action": {"label": "View Retention Watch", "route": "/decision-lab"},
            "ask_prompt": "Show me our repeat customer retention health and which overdue buyers we should follow up with.",
        })

    # 5. Pricing Opportunity Card (when trained forecast exists)
    if latest_pred and latest_pred.product_results and not hide_financials:
        prod_price_map = {p.product_id: p for p in products}
        best_opp = None
        best_gap = 0.0
        for pr in latest_pred.product_results:
            pid = pr.get("product")
            cat_p = prod_price_map.get(pid)
            if not cat_p or not cat_p.base_price:
                continue
            rec_p = float(pr.get("inventory_adjusted_price") or pr.get("optimal_price") or 0.0)
            if rec_p <= 0:
                continue
            pct_diff = abs(rec_p - cat_p.base_price) / cat_p.base_price * 100.0
            if pct_diff >= 3.0 and pct_diff > best_gap:
                best_gap = pct_diff
                best_opp = (cat_p, pr, rec_p)

        if best_opp:
            cat_p, pr, rec_p = best_opp
            move_dir = "raise" if rec_p > cat_p.base_price else "adjust"
            cards.append({
                "id": f"pricing-opp-{cat_p.product_id}",
                "category": "pricing",
                "category_label": "Pricing Opportunity",
                "severity": "info",
                "headline": f"Opportunity to {move_dir} {cat_p.product_name} from ${cat_p.base_price:.2f} to ${rec_p:.2f}",
                "metric_badge": f"${float(pr.get('expected_revenue') or 0):,.0f}/day est.",
                "summary": (
                    f"Demand sensitivity and live inventory cover point to ${rec_p:.2f} as the sweet-spot price "
                    f"(currently ${cat_p.base_price:.2f}), projecting ~{pr.get('predicted_demand')} units/day within your catalog price limits."
                ),
                "drivers": [],
                "evidence": f"Forecast run #{latest_pred.training_job_id[:8]} · Goal: Maximize {(latest_pred.optimization_objective or 'revenue').title()}",
                "primary_action": {"label": "Open Price Simulator", "route": f"/predictions/{latest_pred.training_job_id}"},
                "ask_prompt": f"Explain why ${rec_p:.2f} is recommended for {cat_p.product_name} ({cat_p.product_id}) and propose applying it if appropriate.",
            })

    return {
        "as_of": ctx["as_of"],
        "data_range": ctx["data_range"],
        "total_orders": ctx["total_orders"],
        "total_products": ctx["total_products"],
        "has_forecast": bool(latest_pred),
        "latest_job_id": latest_pred.training_job_id if latest_pred else None,
        "items": cards,
    }
