import json
import re
import time
from typing import Any, Iterator, Optional

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from sqlalchemy.orm import Session

from core.database_models import ABTest, BusinessCalendar, Notification, Product
from core.logger import get_logger
from core.observability import get_request_id, telemetry
from ml.strategist import _has_configured_llm_key
from services.analytics import (
    compare_periods,
    detect_anomalies,
    find_product,
    get_data_context,
    get_forecast_accuracy,
    get_sales,
    make_envelope,
)
from services.intelligence_service import compute_customer_retention

logger = get_logger(__name__)


_FINANCIAL_KEYS = frozenset({
    "cost",
    "profit",
    "margin_pct",
    "total_profit",
    "avg_daily_profit",
    "expected_profit",
    "holding_cost_per_unit",
    "reorder_cost",
})

_TOOL_STATUS_LABELS: dict[str, str] = {
    "find_product": "Looking up catalog items…",
    "get_sales": "Analyzing sales & revenue figures…",
    "compare_periods": "Breaking down period-over-period drivers…",
    "detect_anomalies": "Scanning for unusual sales spikes or drops…",
    "forecast_demand": "Checking demand outlook…",
    "forecast_accuracy": "Reviewing recent forecast match rate…",
    "simulate_price_change": "Simulating price change impact…",
    "explain_recommendation": "Inspecting price recommendation factors…",
    "inventory_planner": "Evaluating stock runway & reorder points…",
    "customer_retention": "Checking repeat buyer reorder cycles…",
    "get_business_calendar_events": "Checking holiday & store closure calendar…",
    "get_ab_tests_summary": "Checking price experiment results…",
    "propose_action": "Preparing 1-click action proposal…",
    "make_chart": "Rendering inline chart…",
}


def _strip_financials(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _strip_financials(v) for k, v in obj.items() if k not in _FINANCIAL_KEYS}
    if isinstance(obj, list):
        return [_strip_financials(item) for item in obj]
    return obj


def _chunk_text_tokens(text: str) -> Iterator[str]:
    """Yield smooth word-sized chunks when streaming pre-assembled text."""
    if not text:
        return
    parts = re.findall(r"\S+\s*|\n+", text)
    step = 2
    for i in range(0, len(parts), step):
        yield "".join(parts[i : i + step])


def _extract_chunk_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        pieces = []
        for block in content:
            if isinstance(block, str):
                pieces.append(block)
            elif isinstance(block, dict) and block.get("type") == "text":
                pieces.append(str(block.get("text") or ""))
        return "".join(pieces)
    return ""


def create_chat_agent_bundle(
    predictions: Optional[dict] = None,
    feature_importance: Optional[dict] = None,
    model_metrics: Optional[dict] = None,
    column_mapping: Optional[dict] = None,
    price_demand_curve: Optional[list] = None,
    user_id: Optional[int] = None,
    db: Optional[Session] = None,
    user_role: str = "owner",
):
    predictions = predictions or {}
    feature_importance = feature_importance or {}
    model_metrics = model_metrics or {}
    column_mapping = column_mapping or {}
    price_demand_curve = price_demand_curve or []

    is_restricted = user_role == "employee"
    has_forecast = bool(predictions.get("optimal_price") is not None or predictions.get("product_results"))
    product_results = predictions.get("product_results") or []
    inventory_recs = predictions.get("inventory_recommendations") or []
    demand_forecast = predictions.get("demand_forecast") or {}

    data_ctx = (
        get_data_context(db, user_id)
        if db is not None and user_id is not None
        else {"as_of": "unknown", "data_range": None, "total_orders": 0, "total_products": 0, "last_upload_at": None}
    )

    compact_products = [
        {
            "product": p.get("product"),
            "product_name": p.get("product_name"),
            "optimal_price": p.get("optimal_price"),
            "inventory_adjusted_price": p.get("inventory_adjusted_price"),
            "predicted_demand": p.get("predicted_demand"),
            "expected_revenue": p.get("expected_revenue"),
            "stock_status": p.get("stock_status"),
        }
        for p in product_results[:20]
    ]

    forecast_section = (
        f"""PORTFOLIO FORECAST SUMMARY:
- Optimization goal: Maximize {predictions.get('optimization_objective', 'revenue')}
- Recommended average price: ₹{predictions.get('optimal_price')}
- Projected daily volume: {predictions.get('predicted_demand')} units
- Projected daily revenue: ₹{predictions.get('expected_revenue')}
- Per-product recommendations:
{json.dumps(compact_products, indent=2)}"""
        if has_forecast
        else """PORTFOLIO FORECAST SUMMARY:
- No price forecast has been trained yet in this workspace. Answer sales, root-cause, inventory, catalog, and customer retention questions using live database tools, and suggest clicking 'Refresh Price Forecast' on Overview if the user asks for optimal price curves."""
    )

    context = f"""
You are Yukti, an executive pricing, sales root-cause, customer retention, and inventory intelligence advisor.
Always use the provided tools to look up exact workspace numbers—never invent or guess figures.

WORKSPACE DATA CONTEXT:
- Today's date (as_of): {data_ctx['as_of']}
- Historical order date range: {json.dumps(data_ctx['data_range'])}
- Total orders in DB: {data_ctx['total_orders']} | Total catalog products: {data_ctx['total_products']}
- Last upload timestamp: {data_ctx['last_upload_at']}

{forecast_section}

Communication & Tool Guidelines:
- Speak in clear, executive business English. NEVER use technical ML or statistics jargon such as z-score, p-value, R2, RMSE, MAE, EOQ, TimeSeriesSplit, AutoML, or KS-test; translate metrics into plain business terms like "fit score", "typical daily margin", "unusual sales surge", "recommended order size", and "stock runway".
- Always format all monetary amounts in Indian Rupees using `₹` (INR), never `$`.
- Format responses cleanly in GitHub-Flavored Markdown so they are effortless to scan:
  * Start with a concise 1-2 sentence direct answer (use a `> **Key Takeaway:** ...` callout when summarizing an important business insight).
  * Bold key currency, percentage, and unit figures (e.g. **₹1,12,876**, **+18.4%**, **18 units**) and wrap SKU codes in inline backticks (e.g. `COF-MLB-1K`).
  * Use compact Markdown tables when comparing 3 or more products, customers, or time periods, and short bullet lists for recommended next steps—avoid long walls of unformatted text.
- If the user refers to a product by name (e.g. "Espresso Beans"), call `find_product` first to resolve its `product_id`.
- For sales totals, trends, or top/bottom products, use `get_sales`.
- For period comparisons, why revenue shifted, price-vs-volume-vs-mix decomposition, or promo impact, use `compare_periods`.
- For repeat purchase rates, top buyers, or overdue customers at risk of churning, use `customer_retention`.
- For actions (apply price, create price experiment, add calendar event), call `propose_action`—never claim an action is already applied until the user clicks Approve in the UI.
- Use `make_chart` when a clean bar or line chart adds clarity to trends or comparisons.
{'''- ROLE RESTRICTION (EMPLOYEE): Unit costs, profit, and margin figures are confidential and stripped from your tools. Never estimate or reveal cost, profit, or margin. You also cannot propose price changes, price experiments, or calendar edits; politely tell the user to ask a Business Owner if they request those.''' if is_restricted else ''}
"""

    collected_proposals: list[dict[str, Any]] = []
    collected_charts: list[dict[str, Any]] = []

    def _wrap(data: Any, filters: Optional[dict] = None, range_has_data: Optional[bool] = None) -> str:
        safe_data = _strip_financials(data) if is_restricted else data
        if db is not None and user_id is not None:
            return json.dumps(make_envelope(safe_data, db, user_id, filters=filters, range_has_data=range_has_data))
        return json.dumps({"as_of": data_ctx["as_of"], "filters": filters or {}, "data": safe_data})

    @tool
    def find_product_tool(query: str = "") -> str:
        """Resolve a product name, SKU, or category to exact product_id and catalog details (price, cost, margin, stock, price limits)."""
        if db is None or user_id is None:
            return _wrap([])
        rows = find_product(db, user_id, query=query)
        return _wrap(rows, filters={"query": query}, range_has_data=bool(rows))

    @tool
    def get_sales_tool(
        start_date: str = "",
        end_date: str = "",
        group_by: str = "summary",
        product_id: str = "",
        channel: str = "",
        limit: int = 25,
    ) -> str:
        """Query SQL-aggregated sales, revenue, profit, units, and orders. group_by: 'summary', 'day', 'week', 'month', 'product', 'category', or 'channel'."""
        if db is None or user_id is None:
            return _wrap({})
        res = get_sales(
            db,
            user_id,
            start_date=start_date or None,
            end_date=end_date or None,
            group_by=group_by,
            product_id=product_id or None,
            channel=channel or None,
            limit=limit,
        )
        has_data = bool(res.get("orders", 0) > 0 or res.get("rows"))
        return _wrap(
            res,
            filters={"start_date": start_date, "end_date": end_date, "group_by": group_by, "product_id": product_id, "channel": channel},
            range_has_data=has_data,
        )

    @tool
    def compare_periods_tool(
        a_start: str,
        a_end: str,
        b_start: str,
        b_end: str,
        product_id: str = "",
        include_decomposition: bool = True,
        include_promo_breakdown: bool = True,
    ) -> str:
        """Compare Period A vs Period B for revenue/profit/units/orders deltas, price-vs-volume-vs-mix decomposition, and promo vs regular breakdown."""
        if db is None or user_id is None:
            return _wrap({})
        res = compare_periods(
            db,
            user_id,
            a_start=a_start,
            a_end=a_end,
            b_start=b_start,
            b_end=b_end,
            product_id=product_id or None,
            include_decomposition=include_decomposition,
            include_promo_breakdown=include_promo_breakdown,
        )
        has_data = (res["period_a"]["orders"] + res["period_b"]["orders"]) > 0
        return _wrap(res, filters={"a": [a_start, a_end], "b": [b_start, b_end], "product_id": product_id}, range_has_data=has_data)

    @tool
    def detect_anomalies_tool(start_date: str = "", end_date: str = "", product_id: str = "") -> str:
        """Detect unusual daily revenue spikes or drops and cross-check them against calendar events and promotions."""
        if db is None or user_id is None:
            return _wrap([])
        rows = detect_anomalies(db, user_id, start_date=start_date or None, end_date=end_date or None, product_id=product_id or None)
        return _wrap(rows, filters={"start_date": start_date, "end_date": end_date, "product_id": product_id}, range_has_data=bool(rows))

    @tool
    def customer_retention_tool() -> str:
        """Analyze repeat customer rate, top buyers by spend, average reorder cycle in days, and overdue repeat customers at risk of churning."""
        if db is None or user_id is None:
            return _wrap({})
        res = compute_customer_retention(db, user_id, hide_financials=is_restricted)
        return _wrap(res, range_has_data=res.get("total_identified_customers", 0) > 0)

    @tool
    def forecast_demand_tool(product_id: str = "", horizon: str = "all") -> str:
        """Return trained demand forecasts (day1, day7, day30) for a specific product_id or the whole portfolio."""
        if not has_forecast:
            return _wrap({"note": "No forecast run yet. Click Refresh Price Forecast on Overview to generate demand projections."}, range_has_data=False)
        if product_id:
            fc = demand_forecast.get(product_id)
            if not fc:
                match = next((p for p in product_results if p.get("product") == product_id), None)
                fc = match.get("forecast") if match else None
            if not fc:
                return _wrap({"error": f"No forecast found for {product_id}"}, filters={"product_id": product_id}, range_has_data=False)
            data = fc if horizon == "all" else {horizon: fc.get(horizon)}
            return _wrap({"product_id": product_id, "forecast": data}, filters={"product_id": product_id, "horizon": horizon}, range_has_data=True)
        return _wrap(demand_forecast, filters={"horizon": horizon}, range_has_data=bool(demand_forecast))

    @tool
    def forecast_accuracy_tool(days: int = 30) -> str:
        """Return historical predicted-vs-actual forecast match accuracy over recent days."""
        if db is None or user_id is None:
            return _wrap({})
        res = get_forecast_accuracy(db, user_id, days=days)
        return _wrap(res, filters={"days": days}, range_has_data=res["evaluated_days"] > 0)

    @tool
    def simulate_price_change_tool(price: Optional[float] = None, product_id: str = "", price_changes_json: str = "") -> str:
        """Simulate single or multi-product price changes respecting min/max catalog limits and current stock. Pass either (price, product_id) or price_changes_json like '{"P001": 28}'."""
        changes: dict[str, float] = {}
        if price_changes_json:
            try:
                parsed = json.loads(price_changes_json)
                if isinstance(parsed, dict):
                    changes = {str(k): float(v) for k, v in parsed.items()}
            except Exception:
                return _wrap({"error": "Invalid price_changes_json format"})
        elif price is not None:
            changes[product_id or "portfolio"] = float(price)
        else:
            return _wrap({"error": "Provide price or price_changes_json"})

        live_products = {}
        if db is not None and user_id is not None:
            live_products = {p.product_id: p for p in db.query(Product).filter(Product.user_id == user_id).all()}

        simulations = []
        total_rev = 0.0
        total_demand = 0.0
        for pid, req_price in changes.items():
            curve = price_demand_curve
            target_opt = predictions.get("optimal_price")
            target_rev = predictions.get("expected_revenue")
            if pid != "portfolio":
                match = next((p for p in product_results if p.get("product") == pid), None)
                if match and match.get("curve"):
                    curve = match["curve"]
                    target_opt = match.get("optimal_price")
                    target_rev = match.get("expected_revenue")

            prod = live_products.get(pid)
            clamped_price = req_price
            limit_note = None
            if prod:
                if prod.min_price is not None and clamped_price < prod.min_price:
                    clamped_price = prod.min_price
                    limit_note = f"Clamped to minimum price limit ₹{prod.min_price}"
                if prod.max_price is not None and clamped_price > prod.max_price:
                    clamped_price = prod.max_price
                    limit_note = f"Clamped to maximum price limit ₹{prod.max_price}"

            if not curve:
                if prod and prod.base_price and prod.base_price > 0:
                    est_daily = max(0.2, 2.0 * ((clamped_price / prod.base_price) ** (-1.35)))
                    est_rev = round(clamped_price * est_daily, 2)
                    simulations.append({
                        "product_id": pid,
                        "requested_price": req_price,
                        "evaluated_price": round(clamped_price, 2),
                        "price_limit_note": limit_note,
                        "predicted_daily_demand": round(est_daily, 2),
                        "stock_on_hand": prod.stock_on_hand,
                        "expected_daily_revenue": est_rev,
                        "note": "Estimated via baseline price sensitivity (run Refresh Price Forecast for full trained curve)",
                    })
                    total_rev += est_rev
                    total_demand += est_daily
                else:
                    simulations.append({"product_id": pid, "error": "Price curve unavailable — run Refresh Price Forecast first"})
                continue

            closest = min(curve, key=lambda x: abs(x["price"] - clamped_price))
            stock = prod.stock_on_hand if prod and prod.stock_on_hand is not None else None
            effective_demand = min(closest["predicted_demand"], float(stock)) if stock is not None else closest["predicted_demand"]
            effective_rev = round(closest["price"] * effective_demand, 2)
            total_rev += effective_rev
            total_demand += effective_demand

            simulations.append({
                "product_id": pid,
                "requested_price": req_price,
                "evaluated_price": closest["price"],
                "price_limit_note": limit_note,
                "predicted_daily_demand": closest["predicted_demand"],
                "stock_on_hand": stock,
                "stock_capped_daily_demand": round(effective_demand, 2),
                "expected_daily_revenue": effective_rev,
                "outside_observed_range": clamped_price < curve[0]["price"] or clamped_price > curve[-1]["price"],
                "vs_optimal_price_diff": round(closest["price"] - (target_opt or 0), 2),
                "vs_optimal_revenue_diff": round(effective_rev - (target_rev or 0), 2),
            })

        return _wrap(
            {
                "simulations": simulations,
                "total_expected_daily_demand": round(total_demand, 2),
                "total_expected_daily_revenue": round(total_rev, 2),
            },
            filters={"changes": changes},
            range_has_data=bool(simulations),
        )

    @tool
    def explain_recommendation_tool(product_id: str = "") -> str:
        """Explain why a price was recommended (demand drivers, fit quality, price limits, and stock cover adjustments)."""
        sorted_features = sorted(feature_importance.items(), key=lambda x: x[1], reverse=True)
        top_drivers = [{"driver": f, "influence_pct": round(v * 100, 1)} for f, v in sorted_features[:8]]

        prod_rec = next((p for p in product_results if p.get("product") == product_id), None) if product_id else None
        inv_rec = next((r for r in inventory_recs if r.get("product_id") == product_id), None) if product_id else None
        prod_info = find_product(db, user_id, query=product_id, limit=1)[0] if (db and user_id and product_id and find_product(db, user_id, query=product_id, limit=1)) else None

        fit_pct = round(max(0.0, float(model_metrics["r2"])) * 100) if model_metrics.get("r2") is not None else None
        return _wrap(
            {
                "strategy_explanation": predictions.get("strategy_explanation"),
                "fit_score_pct": fit_pct,
                "top_demand_drivers": top_drivers,
                "product_recommendation": prod_rec,
                "inventory_adjustment": inv_rec,
                "catalog_limits": prod_info,
            },
            filters={"product_id": product_id},
            range_has_data=bool(prod_rec or prod_info),
        )

    @tool
    def inventory_planner_tool(product_id: str = "", status_filter: str = "") -> str:
        """Unified inventory planner: live stock, days of stock remaining, reorder threshold, revenue tier, and unread stock alerts."""
        live_products: dict[str, Product] = {}
        unread_alerts = 0
        rev_by_sku: dict[str, float] = {}
        units_by_sku: dict[str, int] = {}
        if db is not None and user_id is not None:
            for p in db.query(Product).filter(Product.user_id == user_id).all():
                live_products[p.product_id] = p
            unread_alerts = (
                db.query(Notification)
                .filter(
                    Notification.user_id == user_id,
                    Notification.is_read == False,
                    Notification.type.in_(["stockout_risk", "reorder_now"]),
                )
                .count()
            )
            for row in get_sales(db, user_id, group_by="product", limit=50).get("rows", []):
                rev_by_sku[row["key"]] = row["revenue"]
                units_by_sku[row["key"]] = row["units"]

        total_rev = sum(rev_by_sku.values()) or 1.0
        sorted_skus = sorted(rev_by_sku.items(), key=lambda x: x[1], reverse=True)
        abc_map: dict[str, str] = {}
        cum = 0.0
        for sku, rev in sorted_skus:
            cum += rev / total_rev
            abc_map[sku] = "A" if cum <= 0.80 else ("B" if cum <= 0.95 else "C")

        items = []
        if inventory_recs:
            for rec in inventory_recs:
                pid = rec.get("product_id")
                if product_id and pid != product_id:
                    continue
                prod = live_products.get(pid)
                stock = prod.stock_on_hand if prod and prod.stock_on_hand is not None else rec.get("stock_on_hand", 0)
                avg_daily = float(rec.get("avg_daily_demand") or 0.0)
                lead = prod.lead_time_days if prod else rec.get("lead_time_days", 7)
                rop = rec.get("reorder_point")
                doc = round(stock / avg_daily, 1) if avg_daily > 0 else None

                if rop is not None and avg_daily > 0:
                    if stock <= 0 or (doc is not None and doc < lead):
                        status = "stockout_risk"
                    elif stock <= rop:
                        status = "reorder_now"
                    elif doc is not None and doc > max(60.0, lead * 6.0):
                        status = "overstock"
                    else:
                        status = "healthy"
                else:
                    status = rec.get("stock_status", "unforecasted")

                if status_filter and status != status_filter:
                    continue

                item = {
                    "product_id": pid,
                    "product_name": prod.product_name if prod else rec.get("product_name", pid),
                    "live_stock_on_hand": stock,
                    "avg_daily_demand": round(avg_daily, 2),
                    "days_of_cover": doc,
                    "lead_time_days": lead,
                    "reorder_point": rop,
                    "recommended_order_qty": rec.get("economic_order_qty") or rec.get("recommended_order_qty"),
                    "stock_status": status,
                    "revenue_tier": abc_map.get(pid, "C"),
                }
                items.append(item)
        else:
            # Pre-forecast live catalog stock cover fallback
            span_days = 30.0
            if data_ctx.get("data_range"):
                from datetime import datetime as _dt
                d0 = _dt.strptime(data_ctx["data_range"]["start"], "%Y-%m-%d")
                d1 = _dt.strptime(data_ctx["data_range"]["end"], "%Y-%m-%d")
                span_days = float(max(1, min(30, (d1 - d0).days + 1)))

            for pid, prod in live_products.items():
                if product_id and pid != product_id:
                    continue
                stock = int(prod.stock_on_hand or 0)
                lead = int(prod.lead_time_days or 7)
                avg_daily = round(units_by_sku.get(pid, 0) / span_days, 2)
                doc = round(stock / avg_daily, 1) if avg_daily > 0 else None
                if stock <= 0 or (doc is not None and doc <= lead):
                    status = "stockout_risk"
                elif doc is not None and doc <= lead * 1.4:
                    status = "reorder_now"
                else:
                    status = "healthy"
                if status_filter and status != status_filter:
                    continue
                items.append({
                    "product_id": pid,
                    "product_name": prod.product_name,
                    "live_stock_on_hand": stock,
                    "avg_daily_demand": avg_daily,
                    "days_of_cover": doc,
                    "lead_time_days": lead,
                    "stock_status": status,
                    "revenue_tier": abc_map.get(pid, "C"),
                })

        return _wrap(
            {"unread_inventory_alerts": unread_alerts, "items": items[:25]},
            filters={"product_id": product_id, "status_filter": status_filter},
            range_has_data=bool(items),
        )

    @tool
    def get_business_calendar_events_tool(start_date: str = "", end_date: str = "") -> str:
        """Return marked business calendar events (closed days, holidays, festivals, notes)."""
        if db is None or user_id is None:
            return _wrap([])
        q = db.query(BusinessCalendar).filter(BusinessCalendar.user_id == user_id)
        if start_date:
            q = q.filter(BusinessCalendar.date >= start_date)
        if end_date:
            q = q.filter(BusinessCalendar.date <= end_date)
        events = [
            {"date": e.date, "is_closed": e.is_closed, "is_holiday": e.is_holiday, "is_festival": e.is_festival, "note": e.note}
            for e in q.order_by(BusinessCalendar.date.asc()).limit(50).all()
        ]
        return _wrap(events, filters={"start_date": start_date, "end_date": end_date}, range_has_data=bool(events))

    @tool
    def get_ab_tests_summary_tool() -> str:
        """Return active and completed price experiments comparing Option A vs Option B."""
        if db is None or user_id is None:
            return _wrap([])
        from api.ab_tests import compute_ab_test_metrics

        tests = db.query(ABTest).filter(ABTest.user_id == user_id).order_by(ABTest.created_at.desc()).limit(15).all()
        summaries = [
            {
                "id": m["id"],
                "name": m["name"],
                "product_id": m["product_id"],
                "status": m["status"],
                "active_variant": m["active_variant"],
                "variant_a": m["variant_a"],
                "variant_b": m["variant_b"],
                "lift_pct": m["lift_pct"],
                "confident_winner": m["is_significant"],
                "winner": m["winner"] or m["recommended_winner"],
            }
            for m in (compute_ab_test_metrics(t, user_id, db) for t in tests)
        ]
        return _wrap(summaries, range_has_data=bool(summaries))

    @tool
    def propose_action_tool(action_type: str, params_json: str) -> str:
        """Propose a concrete workspace action for user confirmation. action_type: 'apply_price', 'create_ab_test', or 'add_calendar_event'. params_json: JSON object of parameters."""
        if action_type not in ("apply_price", "create_ab_test", "add_calendar_event"):
            return json.dumps({"error": "Unsupported action_type. Use apply_price, create_ab_test, or add_calendar_event."})
        try:
            params = json.loads(params_json)
        except Exception:
            return json.dumps({"error": "params_json must be valid JSON"})

        if action_type == "apply_price":
            summary = f"Set base price of {params.get('product_id')} to ₹{params.get('price')}"
        elif action_type == "create_ab_test":
            summary = (
                f"Start price experiment '{params.get('name')}' on {params.get('product_id')}: "
                f"Option A ₹{params.get('variant_a_price')} vs Option B ₹{params.get('variant_b_price')}"
            )
        else:
            summary = f"Add calendar event on {params.get('date')}: {params.get('note') or 'Special day'}"

        proposal = {
            "proposal_id": f"{action_type}_{len(collected_proposals) + 1}",
            "action_type": action_type,
            "summary": summary,
            "params": params,
        }
        collected_proposals.append(proposal)
        return json.dumps({"status": "proposed_awaiting_user_confirmation", "proposal": proposal})

    @tool
    def make_chart_tool(chart_type: str, title: str, labels_json: str, datasets_json: str) -> str:
        """Create an inline chart for the UI. chart_type: 'bar' or 'line'. labels_json: JSON array of strings. datasets_json: JSON array of {label, data} objects."""
        if chart_type not in ("bar", "line"):
            return json.dumps({"error": "chart_type must be 'bar' or 'line'"})
        try:
            labels = json.loads(labels_json)
            datasets = json.loads(datasets_json)
        except Exception:
            return json.dumps({"error": "labels_json and datasets_json must be valid JSON arrays"})

        spec = {"chart_type": chart_type, "title": title, "labels": labels, "datasets": datasets}
        collected_charts.append(spec)
        return json.dumps({"status": "chart_attached", "title": title})

    # Clean tool names
    find_product_tool.name = "find_product"
    get_sales_tool.name = "get_sales"
    compare_periods_tool.name = "compare_periods"
    detect_anomalies_tool.name = "detect_anomalies"
    customer_retention_tool.name = "customer_retention"
    forecast_demand_tool.name = "forecast_demand"
    forecast_accuracy_tool.name = "forecast_accuracy"
    simulate_price_change_tool.name = "simulate_price_change"
    explain_recommendation_tool.name = "explain_recommendation"
    inventory_planner_tool.name = "inventory_planner"
    get_business_calendar_events_tool.name = "get_business_calendar_events"
    get_ab_tests_summary_tool.name = "get_ab_tests_summary"
    propose_action_tool.name = "propose_action"
    make_chart_tool.name = "make_chart"

    tools = [
        find_product_tool,
        get_sales_tool,
        compare_periods_tool,
        detect_anomalies_tool,
        customer_retention_tool,
        forecast_demand_tool,
        forecast_accuracy_tool,
        inventory_planner_tool,
        get_business_calendar_events_tool,
        get_ab_tests_summary_tool,
        make_chart_tool,
    ]
    if not is_restricted:
        tools.extend([
            simulate_price_change_tool,
            explain_recommendation_tool,
            propose_action_tool,
        ])

    def _fallback_answer(message: str) -> dict[str, Any]:
        q = message.lower()
        if is_restricted and any(k in q for k in ("profit", "cost", "margin")):
            return {
                "response": "Cost, profit, and margin metrics are restricted to Business Owners and Administrators.",
                "proposals": [],
                "charts": [],
            }
        if any(k in q for k in ("customer", "repeat", "churn", "overdue", "retention", "buyer")):
            ret_env = json.loads(customer_retention_tool.invoke({}))
            r = ret_env.get("data", {})
            text = (
                f"Customer retention summary: {r.get('total_identified_customers', 0)} identified buyers with a "
                f"{r.get('repeat_rate_pct', 0)}% repeat purchase rate ({r.get('repeat_customers_count', 0)} repeat buyers). "
                f"{r.get('at_risk_count', 0)} repeat buyer(s) are currently overdue past their usual reorder cycle."
            )
            return {"response": text, "proposals": [], "charts": []}
        if any(k in q for k in ("stock", "inventory", "reorder", "alert", "runway")):
            inv_env = json.loads(inventory_planner_tool.invoke({}))
            items = inv_env.get("data", {}).get("items", [])
            urgent = [f"{i['product_name']} ({i.get('days_of_cover') or '—'}d left)" for i in items if i.get("stock_status") in ("stockout_risk", "reorder_now")]
            text = (
                f"Checked {len(items)} catalog item(s). "
                + (f"Items needing replenishment soon: {', '.join(urgent[:5])}." if urgent else "All tracked products currently have healthy stock cover.")
            )
            return {"response": text, "proposals": [], "charts": []}
        if any(k in q for k in ("a/b", "ab test", "experiment", "variant")):
            ab_env = json.loads(get_ab_tests_summary_tool.invoke({}))
            tests = ab_env.get("data", [])
            return {
                "response": f"You currently have {len(tests)} price experiment(s) recorded in Yukti." if tests else "No price experiments have been started yet.",
                "proposals": [],
                "charts": [],
            }
        if any(k in q for k in ("sales", "revenue", "orders", "how much", "profit", "total", "why", "trend", "top")):
            summary_env = json.loads(get_sales_tool.invoke({"group_by": "summary"}))
            top_env = json.loads(get_sales_tool.invoke({"group_by": "product", "limit": 3}))
            s = summary_env.get("data", {})
            top_rows = top_env.get("data", {}).get("rows", [])
            top_str = ", ".join(f"{t['label']} (₹{t['revenue']:,.2f})" for t in top_rows) if top_rows else "none recorded yet"
            profit_part = "" if is_restricted else f"₹{s.get('profit', 0):,.2f} net profit ({s.get('margin_pct', 0)}% margin), "
            text = (
                f"Across {s.get('orders', 0)} orders ({s.get('units_sold', 0)} units sold), "
                f"total revenue is ₹{s.get('revenue', 0):,.2f}, {profit_part}"
                f"with an average order value of ₹{s.get('avg_order_value', 0):,.2f}. "
                f"Top products by revenue: {top_str}."
            )
            return {"response": text, "proposals": [], "charts": []}

        if has_forecast:
            top_driver = next(iter(feature_importance), "price") if feature_importance else "price"
            return {
                "response": (
                    f"Direct workspace summary: expected daily revenue is ₹{predictions.get('expected_revenue')} "
                    f"across {predictions.get('predicted_demand')} projected daily units at a recommended average price of "
                    f"₹{predictions.get('optimal_price')}, with '{top_driver}' as the strongest demand factor."
                ),
                "proposals": [],
                "charts": [],
            }

        summary_env = json.loads(get_sales_tool.invoke({"group_by": "summary"}))
        s = summary_env.get("data", {})
        return {
            "response": (
                f"Workspace overview: {data_ctx['total_products']} catalog products and {s.get('orders', 0)} recorded orders "
                f"totaling ₹{s.get('revenue', 0):,.2f} in revenue. Ask me about top products, stock runway, or repeat buyers!"
            ),
            "proposals": [],
            "charts": [],
        }

    def _build_messages(message: str, history: list) -> list[Any]:
        messages: list[Any] = [SystemMessage(content=context)]
        for msg in history:
            if msg.get("role") == "user":
                messages.append(HumanMessage(content=str(msg.get("content") or "")))
            else:
                messages.append(AIMessage(content=str(msg.get("content") or "")))
        messages.append(HumanMessage(content=message))
        return messages

    def chat(message: str, history: list) -> dict[str, Any]:
        collected_proposals.clear()
        collected_charts.clear()
        t0 = time.perf_counter()

        if not _has_configured_llm_key():
            ans = _fallback_answer(message)
            telemetry.record_ai_chat(
                used_llm=False,
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                tool_calls=0,
                proposals=len(ans.get("proposals", [])),
            )
            return ans

        from core.llm import get_active_model_name, get_llm, invalidate_llm_cache

        def _is_recoverable_model_err(exc: Exception) -> bool:
            msg = str(exc).lower()
            return any(
                token in msg
                for token in (
                    "model_not_found",
                    "decommissioned",
                    "does not exist or you do not have access",
                    "not supported",
                )
            )

        tool_calls_executed = 0
        run_cfg = {
            "run_name": "yukti_business_advisor",
            "tags": ["yukti-advisor", f"role:{user_role}"],
            "metadata": {
                "workspace_id": user_id,
                "role": user_role,
                "request_id": get_request_id(),
            },
        }

        for attempt in range(3):
            try:
                llm = get_llm()
                llm_with_tools = llm.bind_tools(tools)
                messages = _build_messages(message, history)
                tool_map = {t.name: t for t in tools}
                response = llm_with_tools.invoke(messages, config=run_cfg)

                for _ in range(4):
                    tool_calls = getattr(response, "tool_calls", None)
                    if not tool_calls:
                        break
                    messages.append(response)
                    for tool_call in tool_calls:
                        tool_calls_executed += 1
                        tool_name = tool_call["name"]
                        tool_args = tool_call.get("args", {})
                        target_tool = tool_map.get(tool_name)
                        tool_result = target_tool.invoke(tool_args) if target_tool else f"Unknown tool: {tool_name}"
                        logger.info(
                            f"Chat tool call | user={user_id} | tool={tool_name} | args={json.dumps(tool_args)} | result_preview={str(tool_result)[:240]}"
                        )
                        messages.append(ToolMessage(content=str(tool_result), tool_call_id=tool_call["id"]))
                    response = llm_with_tools.invoke(messages, config=run_cfg)

                if getattr(response, "tool_calls", None):
                    messages.append(
                        SystemMessage(content="Tool call limit reached. Provide your best final answer using only the tool results already gathered.")
                    )
                    response = llm.invoke(messages, config=run_cfg)

                result = {
                    "response": _extract_chunk_text(response.content) or str(response.content or ""),
                    "proposals": list(collected_proposals),
                    "charts": list(collected_charts),
                }
                telemetry.record_ai_chat(
                    used_llm=True,
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                    tool_calls=tool_calls_executed,
                    proposals=len(collected_proposals),
                )
                return result
            except Exception as exc:
                if attempt < 2 and _is_recoverable_model_err(exc):
                    invalidate_llm_cache(get_active_model_name())
                    collected_proposals.clear()
                    collected_charts.clear()
                    continue
                logger.error(f"Chat LLM error, falling back to live SQL summary: {exc}")
                telemetry.record_ai_chat(
                    used_llm=True,
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                    tool_calls=tool_calls_executed,
                    proposals=len(collected_proposals),
                    errored=True,
                )
                return _fallback_answer(message)

    def stream_chat(message: str, history: list) -> Iterator[dict[str, Any]]:
        """Stream live tool status steps, token chunks, and inline proposals/charts over SSE."""
        collected_proposals.clear()
        collected_charts.clear()
        t0 = time.perf_counter()

        yield {"event": "status", "data": {"step": "Inspecting workspace context…"}}

        if not _has_configured_llm_key():
            ans = _fallback_answer(message)
            for tok in _chunk_text_tokens(ans.get("response", "")):
                yield {"event": "token", "data": {"text": tok}}
            yield {
                "event": "artifacts",
                "data": {
                    "proposals": ans.get("proposals", []),
                    "charts": ans.get("charts", []),
                },
            }
            telemetry.record_ai_chat(
                used_llm=False,
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                tool_calls=0,
                proposals=len(ans.get("proposals", [])),
            )
            yield {"event": "done", "data": {}}
            return

        from core.llm import get_active_model_name, get_llm, invalidate_llm_cache

        def _is_recoverable_model_err(exc: Exception) -> bool:
            msg = str(exc).lower()
            return any(
                token in msg
                for token in (
                    "model_not_found",
                    "decommissioned",
                    "does not exist or you do not have access",
                    "not supported",
                )
            )

        tool_calls_executed = 0
        run_cfg = {
            "run_name": "yukti_business_advisor_stream",
            "tags": ["yukti-advisor", "stream", f"role:{user_role}"],
            "metadata": {
                "workspace_id": user_id,
                "role": user_role,
                "request_id": get_request_id(),
            },
        }

        emitted_tokens = False
        for attempt in range(3):
            try:
                llm = get_llm()
                llm_with_tools = llm.bind_tools(tools)
                messages = _build_messages(message, history)
                tool_map = {t.name: t for t in tools}

                final_message = None

                for _ in range(4):
                    accumulated = None
                    turn_emitted = False
                    for chunk in llm_with_tools.stream(messages, config=run_cfg):
                        accumulated = chunk if accumulated is None else accumulated + chunk
                        has_tool_chunks = bool(
                            getattr(chunk, "tool_call_chunks", None)
                            or getattr(accumulated, "tool_calls", None)
                        )
                        txt = _extract_chunk_text(chunk.content)
                        if txt and not has_tool_chunks:
                            turn_emitted = True
                            emitted_tokens = True
                            yield {"event": "token", "data": {"text": txt}}

                    final_message = accumulated
                    tool_calls = getattr(final_message, "tool_calls", None) if final_message is not None else None
                    if not tool_calls:
                        if final_message is not None and not turn_emitted:
                            full_txt = _extract_chunk_text(final_message.content)
                            for tok in _chunk_text_tokens(full_txt):
                                emitted_tokens = True
                                yield {"event": "token", "data": {"text": tok}}
                        break

                    messages.append(final_message)
                    for tool_call in tool_calls:
                        tool_calls_executed += 1
                        tool_name = tool_call["name"]
                        tool_args = tool_call.get("args", {})
                        yield {
                            "event": "status",
                            "data": {"step": _TOOL_STATUS_LABELS.get(tool_name, f"Running {tool_name}…")},
                        }
                        target_tool = tool_map.get(tool_name)
                        tool_result = target_tool.invoke(tool_args) if target_tool else f"Unknown tool: {tool_name}"
                        logger.info(
                            f"Chat stream tool call | user={user_id} | tool={tool_name} | args={json.dumps(tool_args)}"
                        )
                        messages.append(ToolMessage(content=str(tool_result), tool_call_id=tool_call["id"]))

                # If still requesting tools after 4 rounds, stream a final tool-free synthesis
                if final_message is not None and getattr(final_message, "tool_calls", None):
                    yield {"event": "status", "data": {"step": "Synthesizing recommendation…"}}
                    messages.append(
                        SystemMessage(content="Tool call limit reached. Provide your best final answer using only the tool results already gathered.")
                    )
                    for chunk in llm.stream(messages, config=run_cfg):
                        txt = _extract_chunk_text(chunk.content)
                        if txt:
                            emitted_tokens = True
                            yield {"event": "token", "data": {"text": txt}}

                if not emitted_tokens:
                    fallback_txt = _extract_chunk_text(final_message.content) if final_message is not None else ""
                    for tok in _chunk_text_tokens(fallback_txt or "Done reviewing your workspace data."):
                        yield {"event": "token", "data": {"text": tok}}

                yield {
                    "event": "artifacts",
                    "data": {
                        "proposals": list(collected_proposals),
                        "charts": list(collected_charts),
                    },
                }
                telemetry.record_ai_chat(
                    used_llm=True,
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                    tool_calls=tool_calls_executed,
                    proposals=len(collected_proposals),
                )
                yield {"event": "done", "data": {}}
                return
            except Exception as exc:
                if not emitted_tokens and attempt < 2 and _is_recoverable_model_err(exc):
                    invalidate_llm_cache(get_active_model_name())
                    collected_proposals.clear()
                    collected_charts.clear()
                    yield {"event": "status", "data": {"step": "Switching to active AI model…"}}
                    continue

                telemetry.record_ai_chat(
                    used_llm=True,
                    duration_ms=(time.perf_counter() - t0) * 1000.0,
                    tool_calls=tool_calls_executed,
                    proposals=len(collected_proposals),
                    errored=True,
                )
                logger.error(f"Streaming chat error: {exc}")
                if not emitted_tokens:
                    ans = _fallback_answer(message)
                    for tok in _chunk_text_tokens(ans.get("response", "")):
                        yield {"event": "token", "data": {"text": tok}}
                yield {"event": "done", "data": {}}
                return

    return chat, stream_chat


def create_chat_agent(
    predictions: dict,
    feature_importance: dict,
    model_metrics: dict,
    column_mapping: dict,
    price_demand_curve: list,
    user_id: Optional[int] = None,
    db: Optional[Session] = None,
    user_role: str = "owner",
):
    chat_fn, _ = create_chat_agent_bundle(
        predictions=predictions,
        feature_importance=feature_importance,
        model_metrics=model_metrics,
        column_mapping=column_mapping,
        price_demand_curve=price_demand_curve,
        user_id=user_id,
        db=db,
        user_role=user_role,
    )
    return chat_fn
