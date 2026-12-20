import json
import time
from typing import Any, Optional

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


def _strip_financials(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _strip_financials(v) for k, v in obj.items() if k not in _FINANCIAL_KEYS}
    if isinstance(obj, list):
        return [_strip_financials(item) for item in obj]
    return obj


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
    is_restricted = user_role == "employee"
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

    context = f"""
You are a pricing, sales analytics, and inventory intelligence assistant for a business owner.
Always use the provided tools to look up numbers—never invent or manually calculate totals.

WORKSPACE DATA CONTEXT:
- Today's date (as_of): {data_ctx['as_of']}
- Historical order date range: {json.dumps(data_ctx['data_range'])}
- Total orders in DB: {data_ctx['total_orders']} | Total products: {data_ctx['total_products']}
- Last upload timestamp: {data_ctx['last_upload_at']}

PORTFOLIO MODEL SUMMARY:
- Optimization objective: {predictions.get('optimization_objective', 'revenue')}
- Winning model: {predictions.get('model_name') or 'AutoML ensemble'}
- Strategy: {predictions.get('strategy_explanation') or 'Chronological cross-validated demand forecasting'}
- Headline optimal/avg price: ${predictions.get('optimal_price')}
- Predicted daily demand: {predictions.get('predicted_demand')} units
- Expected daily revenue: ${predictions.get('expected_revenue')}
- Model metrics: R2={model_metrics.get('r2')}, RMSE={model_metrics.get('rmse')}, MAE={model_metrics.get('mae')}

PER-PRODUCT RECOMMENDATIONS:
{json.dumps(compact_products, indent=2)}

Guidelines:
- If the user refers to a product by name (e.g. "Espresso Beans"), call `find_product` first to resolve its `product_id`.
- For sales totals, trends, or top/bottom products, use `get_sales`.
- For period comparisons, price/volume/mix drivers, or promo lift, use `compare_periods`.
- For actions (apply price, create A/B test, add calendar event), call `propose_action`—never claim an action is already committed until the user confirms it in the UI.
- Use `make_chart` when a visual bar or line chart adds clarity to trends or comparisons.
{'''- ROLE RESTRICTION (EMPLOYEE): Unit costs, profit, and margin figures are confidential and stripped from your tools. Never estimate or reveal cost, profit, or margin. You also cannot propose price changes, A/B tests, or calendar edits; politely tell the user to ask a Business Owner if they request those.''' if is_restricted else ''}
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
        """Resolve a product name, SKU, or category to exact product_id and catalog details (price, cost, margin, stock, guardrails)."""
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
    def forecast_demand_tool(product_id: str = "", horizon: str = "all") -> str:
        """Return trained model demand forecasts (day1, day7, day30) for a specific product_id or the whole portfolio."""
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
        """Return historical predicted-vs-actual forecast accuracy (MAPE, MAE, bias) from DailyEvaluation."""
        if db is None or user_id is None:
            return _wrap({})
        res = get_forecast_accuracy(db, user_id, days=days)
        return _wrap(res, filters={"days": days}, range_has_data=res["evaluated_days"] > 0)

    @tool
    def simulate_price_change_tool(price: Optional[float] = None, product_id: str = "", price_changes_json: str = "") -> str:
        """Simulate single or multi-product price changes respecting min/max guardrails and current stock. Pass either (price, product_id) or price_changes_json like '{"P001": 28}'."""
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

            if not curve:
                simulations.append({"product_id": pid, "error": "Price curve unavailable"})
                continue

            prod = live_products.get(pid)
            clamped_price = req_price
            guardrail_note = None
            if prod:
                if prod.min_price is not None and clamped_price < prod.min_price:
                    clamped_price = prod.min_price
                    guardrail_note = f"Clamped to min_price ${prod.min_price}"
                if prod.max_price is not None and clamped_price > prod.max_price:
                    clamped_price = prod.max_price
                    guardrail_note = f"Clamped to max_price ${prod.max_price}"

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
                "guardrail_note": guardrail_note,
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
        """Explain why a price was recommended (feature drivers, model metrics, guardrails, and inventory adjustments)."""
        sorted_features = sorted(feature_importance.items(), key=lambda x: x[1], reverse=True)
        top_drivers = [{"feature": f, "importance_pct": round(v * 100, 1)} for f, v in sorted_features[:8]]

        prod_rec = next((p for p in product_results if p.get("product") == product_id), None) if product_id else None
        inv_rec = next((r for r in inventory_recs if r.get("product_id") == product_id), None) if product_id else None
        prod_info = find_product(db, user_id, query=product_id, limit=1)[0] if (db and user_id and product_id and find_product(db, user_id, query=product_id, limit=1)) else None

        return _wrap(
            {
                "model_name": predictions.get("model_name"),
                "strategy_explanation": predictions.get("strategy_explanation"),
                "model_metrics": model_metrics,
                "top_demand_drivers": top_drivers,
                "product_recommendation": prod_rec,
                "inventory_adjustment": inv_rec,
                "catalog_guardrails": prod_info,
            },
            filters={"product_id": product_id},
            range_has_data=True,
        )

    @tool
    def inventory_planner_tool(product_id: str = "", status_filter: str = "") -> str:
        """Unified inventory planner: live stock, days of cover, safety stock, reorder point, EOQ, ABC revenue class, and unread alerts."""
        live_products = {}
        unread_alerts = 0
        rev_by_sku: dict[str, float] = {}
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

        total_rev = sum(rev_by_sku.values()) or 1.0
        sorted_skus = sorted(rev_by_sku.items(), key=lambda x: x[1], reverse=True)
        abc_map: dict[str, str] = {}
        cum = 0.0
        for sku, rev in sorted_skus:
            cum += rev / total_rev
            abc_map[sku] = "A" if cum <= 0.80 else ("B" if cum <= 0.95 else "C")

        items = []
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

            item = dict(rec)
            item["live_stock_on_hand"] = stock
            item["days_of_cover"] = doc
            item["stock_status"] = status
            item["abc_class"] = abc_map.get(pid, "C")
            item["slow_or_dead_stock"] = bool(avg_daily < 0.2 and stock > 20)
            items.append(item)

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
        """Return active and completed A/B price tests with Variant A vs B performance and statistical significance."""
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
                "p_value": m["p_value"],
                "is_significant": m["is_significant"],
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
            summary = f"Set base price of {params.get('product_id')} to ${params.get('price')}"
        elif action_type == "create_ab_test":
            summary = (
                f"Start A/B test '{params.get('name')}' on {params.get('product_id')}: "
                f"Variant A ${params.get('variant_a_price')} vs Variant B ${params.get('variant_b_price')}"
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

    # Assign clean tool names matching the consolidated spec
    find_product_tool.name = "find_product"
    get_sales_tool.name = "get_sales"
    compare_periods_tool.name = "compare_periods"
    detect_anomalies_tool.name = "detect_anomalies"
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
        if any(k in q for k in ("sales", "revenue", "orders", "how much", "profit", "total")):
            summary_env = json.loads(get_sales_tool.invoke({"group_by": "summary"}))
            top_env = json.loads(get_sales_tool.invoke({"group_by": "product", "limit": 3}))
            s = summary_env.get("data", {})
            top_rows = top_env.get("data", {}).get("rows", [])
            top_str = ", ".join(f"{t['key']} (${t['revenue']})" for t in top_rows) if top_rows else "N/A"
            profit_part = "" if is_restricted else f"${s.get('profit', 0)} profit (margin {s.get('margin_pct', 0)}%, "
            closing = f"avg order value ${s.get('avg_order_value', 0)}." if is_restricted else f"avg order value ${s.get('avg_order_value', 0)})."
            text = (
                f"Sales summary across {s.get('orders', 0)} orders: "
                f"{s.get('units_sold', 0)} units sold, "
                f"${s.get('revenue', 0)} total revenue, "
                f"{profit_part}{closing} "
                f"Top products by revenue: {top_str}."
            )
            return {"response": text, "proposals": [], "charts": []}
        if any(k in q for k in ("a/b", "ab test", "experiment", "variant")):
            return {"response": f"A/B price tests summary: {get_ab_tests_summary_tool.invoke({})}", "proposals": [], "charts": []}
        if any(k in q for k in ("stock", "inventory", "reorder", "alert")):
            return {"response": f"Live inventory planner: {inventory_planner_tool.invoke({})}", "proposals": [], "charts": []}
        if any(k in q for k in ("accuracy", "track record", "mape", "backtest")):
            return {"response": f"Forecast accuracy: {forecast_accuracy_tool.invoke({})}", "proposals": [], "charts": []}
        if any(k in q for k in ("trend", "recent", "week", "day")):
            return {"response": f"Recent daily sales trend: {get_sales_tool.invoke({'group_by': 'day', 'limit': 14})}", "proposals": [], "charts": []}

        top_driver = next(iter(feature_importance), "price") if feature_importance else "price"
        at_risk = [r["product_id"] for r in inventory_recs if r.get("stock_status") in ("stockout_risk", "reorder_now")]
        risk_note = f" Products needing attention/reorder: {', '.join(at_risk)}." if at_risk else ""
        return {
            "response": (
                f"LLM chat key is not configured, so here is a direct model summary: "
                f"Using {predictions.get('model_name') or 'AutoML'}, headline expected daily revenue is "
                f"${predictions.get('expected_revenue')} across {predictions.get('predicted_demand')} predicted units, "
                f"with '{top_driver}' as the top demand driver.{risk_note}"
            ),
            "proposals": [],
            "charts": [],
        }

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

        from core.llm import get_llm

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

        try:
            llm = get_llm()
            llm_with_tools = llm.bind_tools(tools)

            messages: list[Any] = [SystemMessage(content=context)]
            for msg in history:
                if msg["role"] == "user":
                    messages.append(HumanMessage(content=msg["content"]))
                else:
                    messages.append(AIMessage(content=msg["content"]))
            messages.append(HumanMessage(content=message))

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

            # If model still requested tools on the 4th iteration, force a final answer without tools
            if getattr(response, "tool_calls", None):
                messages.append(
                    SystemMessage(content="Tool call limit reached. Provide your best final answer using only the tool results already gathered.")
                )
                response = llm.invoke(messages, config=run_cfg)

            result = {
                "response": response.content,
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
        except Exception:
            telemetry.record_ai_chat(
                used_llm=True,
                duration_ms=(time.perf_counter() - t0) * 1000.0,
                tool_calls=tool_calls_executed,
                proposals=len(collected_proposals),
                errored=True,
            )
            raise

    return chat
