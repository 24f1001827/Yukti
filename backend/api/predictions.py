import json
from typing import Any, Dict, Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from agents.chat_agent import create_chat_agent
from core.database import get_db
from core.database_models import ABTest, BusinessCalendar, Prediction, Product, TrainingJob, User
from core.dependencies import get_current_user, get_user_role, get_workspace_id, is_employee, require_roles
from core.logger import get_logger
from models.schemas import ChatRequest

router = APIRouter()
logger = get_logger(__name__)


class ConfirmProposalRequest(BaseModel):
    action_type: Literal["apply_price", "create_ab_test", "add_calendar_event"]
    params: Dict[str, Any]


def _prediction_payload(prediction: Prediction, hide_financials: bool = False) -> dict:
    """Keep the list and job-specific prediction responses consistent."""
    product_results = prediction.product_results or []
    if hide_financials:
        product_results = [
            {k: v for k, v in pr.items() if k not in ("cost", "expected_profit", "profit", "margin_pct")}
            for pr in product_results
        ]
    return {
        "training_job_id": prediction.training_job_id,
        "optimal_price": prediction.optimal_price,
        "predicted_demand": prediction.predicted_demand,
        "expected_revenue": prediction.expected_revenue,
        "price_demand_curve": prediction.price_demand_curve,
        "product_results": product_results,
        "demand_forecast": prediction.demand_forecast or {},
        "inventory_recommendations": prediction.inventory_recommendations or [],
        "model_summary": prediction.model_summary or {},
        "optimization_objective": prediction.optimization_objective or "revenue",
        "created_at": prediction.created_at,
    }


@router.get("/latest")
def get_latest_predictions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ws_id = get_workspace_id(current_user)
    prediction = (
        db.query(Prediction)
        .filter(Prediction.user_id == ws_id)
        .order_by(Prediction.created_at.desc())
        .first()
    )
    if not prediction:
        raise HTTPException(status_code=404, detail="No predictions found. Train a model first.")
    return _prediction_payload(prediction, hide_financials=is_employee(current_user))


@router.get("/{training_job_id}")
def get_predictions(
    training_job_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ws_id = get_workspace_id(current_user)
    prediction = (
        db.query(Prediction)
        .filter(
            Prediction.training_job_id == training_job_id,
            Prediction.user_id == ws_id,
        )
        .first()
    )
    if not prediction:
        raise HTTPException(status_code=404, detail="Predictions not found")
    return _prediction_payload(prediction, hide_financials=is_employee(current_user))


@router.post("/chat/confirm-action")
def confirm_chat_action(
    payload: ConfirmProposalRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles("owner", "admin")),
):
    ws_id = get_workspace_id(current_user)
    params = payload.params
    if payload.action_type == "apply_price":
        product_id = params.get("product_id")
        price = float(params.get("price", 0))
        if not product_id or price <= 0:
            raise HTTPException(status_code=400, detail="product_id and positive price are required")
        product = (
            db.query(Product)
            .filter(Product.user_id == ws_id, Product.product_id == product_id)
            .first()
        )
        if not product:
            raise HTTPException(status_code=404, detail="Product not found")
        if product.min_price is not None and price < product.min_price:
            raise HTTPException(status_code=400, detail="Price is below min_price guardrail")
        if product.max_price is not None and price > product.max_price:
            raise HTTPException(status_code=400, detail="Price exceeds max_price guardrail")
        product.base_price = round(price, 2)
        db.commit()
        from core.observability import telemetry

        telemetry.record_ai_proposal_confirmed()
        return {"status": "applied", "message": f"Updated {product_id} base price to ${product.base_price}"}

    if payload.action_type == "create_ab_test":
        from api.ab_tests import ABTestCreate, create_ab_test
        from core.observability import telemetry

        req = ABTestCreate(**params)
        created = create_ab_test(req, db=db, current_user=current_user)
        telemetry.record_ai_proposal_confirmed()
        return {"status": "created", "message": f"Started A/B test '{created['name']}'", "ab_test": created}

    if payload.action_type == "add_calendar_event":
        from core.observability import telemetry
        date_str = str(params.get("date", "")).strip()
        if not date_str:
            raise HTTPException(status_code=400, detail="date is required")
        existing = (
            db.query(BusinessCalendar)
            .filter(BusinessCalendar.user_id == ws_id, BusinessCalendar.date == date_str)
            .first()
        )
        if existing:
            existing.is_closed = bool(params.get("is_closed", existing.is_closed))
            existing.is_holiday = bool(params.get("is_holiday", existing.is_holiday))
            existing.is_festival = bool(params.get("is_festival", existing.is_festival))
            existing.note = params.get("note", existing.note)
        else:
            db.add(
                BusinessCalendar(
                    user_id=ws_id,
                    date=date_str,
                    is_closed=bool(params.get("is_closed", False)),
                    is_holiday=bool(params.get("is_holiday", False)),
                    is_festival=bool(params.get("is_festival", False)),
                    note=params.get("note"),
                )
            )
        db.commit()
        telemetry.record_ai_proposal_confirmed()
        return {"status": "saved", "message": f"Saved calendar event for {date_str}"}

    raise HTTPException(status_code=400, detail="Unsupported action")


@router.post("/chat/{training_job_id}")
def chat(
    training_job_id: str,
    request: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ws_id = get_workspace_id(current_user)
    prediction = (
        db.query(Prediction)
        .filter(
            Prediction.training_job_id == training_job_id,
            Prediction.user_id == ws_id,
        )
        .first()
    )
    if not prediction:
        raise HTTPException(status_code=404, detail="Predictions not found")

    model_summary = prediction.model_summary or {}
    feature_importance = model_summary.get("feature_importance", {})
    model_metrics = model_summary.get("metrics", {})

    if not model_metrics or not feature_importance:
        job = db.query(TrainingJob).filter(TrainingJob.unique_id == training_job_id).first()
        if job and job.metrics:
            model_metrics = job.metrics
        elif job and job.mlflow_run_id:
            try:
                import mlflow
                from core.config import MLFLOW_TRACKING_URI

                if MLFLOW_TRACKING_URI:
                    mlflow.set_tracking_uri(MLFLOW_TRACKING_URI)
                    client = mlflow.tracking.MlflowClient()
                    local_path = client.download_artifacts(job.mlflow_run_id, "feature_importance.json")
                    with open(local_path) as f:
                        feature_importance = json.load(f)
                    model_metrics = client.get_run(job.mlflow_run_id).data.metrics
            except Exception as e:
                logger.warning(f"Failed to load MLflow metadata for chat: {e}")

    chat_fn = create_chat_agent(
        predictions={
            "optimal_price": prediction.optimal_price,
            "predicted_demand": prediction.predicted_demand,
            "expected_revenue": prediction.expected_revenue,
            "optimization_objective": prediction.optimization_objective,
            "product_results": prediction.product_results or [],
            "inventory_recommendations": prediction.inventory_recommendations or [],
            "strategy_explanation": model_summary.get("strategy_explanation", ""),
            "model_name": model_summary.get("model_name", ""),
        },
        feature_importance=feature_importance,
        model_metrics=model_metrics,
        column_mapping={
            "pricing_column": "price",
            "demand_column": "units_sold",
            "date_column": "date",
        },
        price_demand_curve=prediction.price_demand_curve or [],
        user_id=ws_id,
        db=db,
        user_role=get_user_role(current_user),
    )

    history = [msg.model_dump() for msg in request.history]
    result = chat_fn(request.message, history)
    if isinstance(result, dict):
        return result
    return {"response": result, "proposals": [], "charts": []}
