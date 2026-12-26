from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from agents.chat_agent import create_chat_agent_bundle
from core.database import get_db
from core.database_models import Prediction, TrainingJob, User
from core.dependencies import get_current_user, get_user_role, get_workspace_id, is_employee
from models.schemas import ChatRequest
from services.intelligence_service import (
    build_intelligence_feed,
    compute_customer_retention,
    simulate_business_scenario,
)

router = APIRouter()


class ScenarioRequest(BaseModel):
    price_change_pct: float = Field(default=0.0, ge=-50.0, le=100.0)
    cost_change_pct: float = Field(default=0.0, ge=-50.0, le=100.0)
    promo_demand_lift_pct: float = Field(default=0.0, ge=-50.0, le=150.0)
    horizon_days: int = Field(default=30, ge=7, le=90)
    category: Optional[str] = None


class UniversalChatRequest(ChatRequest):
    training_job_id: Optional[str] = None


def _resolve_workspace_chat_bundle(
    db: Session,
    ws_id: int,
    user_role: str,
    training_job_id: Optional[str] = None,
):
    q = db.query(Prediction).filter(Prediction.user_id == ws_id)
    if training_job_id:
        prediction = q.filter(Prediction.training_job_id == training_job_id).first()
    else:
        prediction = q.order_by(Prediction.created_at.desc()).first()

    if not prediction:
        return create_chat_agent_bundle(
            predictions={},
            feature_importance={},
            model_metrics={},
            column_mapping={},
            price_demand_curve=[],
            user_id=ws_id,
            db=db,
            user_role=user_role,
        )

    model_summary = prediction.model_summary or {}
    feature_importance = model_summary.get("feature_importance", {})
    model_metrics = model_summary.get("metrics", {})
    if not model_metrics:
        job = db.query(TrainingJob).filter(TrainingJob.unique_id == prediction.training_job_id).first()
        if job and job.metrics:
            model_metrics = job.metrics

    return create_chat_agent_bundle(
        predictions={
            "optimal_price": prediction.optimal_price,
            "predicted_demand": prediction.predicted_demand,
            "expected_revenue": prediction.expected_revenue,
            "optimization_objective": prediction.optimization_objective,
            "product_results": prediction.product_results or [],
            "demand_forecast": prediction.demand_forecast or {},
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
        user_role=user_role,
    )


@router.get("/feed")
def get_intelligence_feed(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ws_id = get_workspace_id(current_user)
    return build_intelligence_feed(db, ws_id, hide_financials=is_employee(current_user))


@router.get("/customers")
def get_customer_retention_insights(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ws_id = get_workspace_id(current_user)
    return compute_customer_retention(db, ws_id, hide_financials=is_employee(current_user))


@router.post("/simulate-scenario")
def run_scenario_simulation(
    payload: ScenarioRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ws_id = get_workspace_id(current_user)
    return simulate_business_scenario(
        db=db,
        ws_id=ws_id,
        price_change_pct=payload.price_change_pct,
        cost_change_pct=payload.cost_change_pct,
        promo_demand_lift_pct=payload.promo_demand_lift_pct,
        horizon_days=payload.horizon_days,
        category=payload.category,
        hide_financials=is_employee(current_user),
    )


@router.post("/chat")
def universal_chat(
    request: UniversalChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ws_id = get_workspace_id(current_user)
    chat_fn, _ = _resolve_workspace_chat_bundle(
        db=db,
        ws_id=ws_id,
        user_role=get_user_role(current_user),
        training_job_id=request.training_job_id,
    )
    history = [msg.model_dump() for msg in request.history]
    return chat_fn(request.message, history)


@router.post("/chat/stream")
def universal_chat_stream(
    request: UniversalChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ws_id = get_workspace_id(current_user)
    _, stream_fn = _resolve_workspace_chat_bundle(
        db=db,
        ws_id=ws_id,
        user_role=get_user_role(current_user),
        training_job_id=request.training_job_id,
    )
    history = [msg.model_dump() for msg in request.history]

    def _sse_generator():
        for packet in stream_fn(request.message, history):
            ev = packet.get("event", "message")
            data_str = json.dumps(packet.get("data", {}))
            yield f"event: {ev}\ndata: {data_str}\n\n"

    return StreamingResponse(
        _sse_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
