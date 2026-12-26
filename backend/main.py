from contextlib import asynccontextmanager
import hmac

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from api.ab_tests import router as ab_tests_router
from api.admin import router as admin_router
from api.auth import bootstrap_admin, router as auth_router
from api.intelligence import router as intelligence_router
from api.notifications import router as notifications_router
from api.orders import router as orders_router
from api.predictions import router as predictions_router
from api.products import router as products_router
from api.reports import router as reports_router
from api.team import router as team_router
from api.training import recover_stale_jobs, router as training_router
from core.config import ALLOWED_ORIGINS, METRICS_TOKEN, RUN_SCHEDULER, validate_runtime_config
from core.database import ensure_schema, get_db
from core.dependencies import get_current_user, get_user_role, security
from core.observability import ObservabilityMiddleware, init_sentry, telemetry
from core.scheduler import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(_app: FastAPI):
    validate_runtime_config()
    init_sentry()
    ensure_schema()
    bootstrap_admin()
    recover_stale_jobs()
    if RUN_SCHEDULER:
        start_scheduler()
    try:
        yield
    finally:
        if RUN_SCHEDULER:
            stop_scheduler()


app = FastAPI(title="Yukti Platform", version="2.3.0", lifespan=lifespan)

app.add_middleware(ObservabilityMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID", "X-Response-Time-Ms"],
)

app.include_router(predictions_router, prefix="/predictions", tags=["predictions"])
app.include_router(training_router, prefix="/training", tags=["training"])
app.include_router(auth_router, prefix="/auth", tags=["auth"])
app.include_router(products_router, prefix="/products", tags=["products"])
app.include_router(orders_router, prefix="/orders", tags=["orders"])
app.include_router(notifications_router, prefix="/notifications", tags=["notifications"])
app.include_router(ab_tests_router, prefix="/ab-tests", tags=["ab-tests"])
app.include_router(reports_router, prefix="/reports", tags=["reports"])
app.include_router(team_router, prefix="/team", tags=["team"])
app.include_router(admin_router, prefix="/admin", tags=["admin"])
app.include_router(intelligence_router, prefix="/intelligence", tags=["intelligence"])


@app.api_route("/ping", methods=["GET", "HEAD"], status_code=204)
def keep_alive_ping():
    """Zero-byte, DB-free liveness ping so Render stays warm without burning Neon DB compute hours."""
    return Response(status_code=204)


@app.api_route("/health", methods=["GET", "HEAD"])
def health_check(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}")
    return {"status": "ok", "database": "ok"}


@app.get("/metrics")
def prometheus_metrics(
    request: Request,
    credentials=Depends(security),
    db: Session = Depends(get_db),
):
    """Prometheus text exposition endpoint authorized by METRICS_TOKEN or Admin session."""
    token_ok = False
    if METRICS_TOKEN and credentials and credentials.credentials:
        token_ok = hmac.compare_digest(credentials.credentials.strip(), METRICS_TOKEN)

    if not token_ok:
        user = get_current_user(request=request, credentials=credentials, db=db)
        if get_user_role(user) != "admin":
            raise HTTPException(status_code=403, detail="Platform Admin or valid METRICS_TOKEN required")

    return Response(
        content=telemetry.render_prometheus(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
