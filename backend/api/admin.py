from datetime import datetime, timedelta
from email.message import EmailMessage
import random
import smtplib
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from api.auth import (
    _user_payload,
    is_registration_enabled,
    password_context,
    set_registration_enabled,
)
from api.training import recover_stale_jobs
from core.config import (
    ANTHROPIC_API_KEY,
    DATABASE_URL,
    EMAIL_NOTIFICATIONS_ENABLED,
    GOOGLE_API_KEY,
    GROQ_API_KEY,
    INITIAL_ADMIN_EMAIL,
    JOB_QUEUE_BACKEND,
    LLM_PROVIDER,
    OPENAI_API_KEY,
    REDIS_URL,
    RUN_SCHEDULER,
    SCHEDULER_TIMEZONE,
    SMTP_FROM_EMAIL,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_USE_TLS,
    SMTP_USER,
)
from core.database import engine, get_db
from core.database_models import (
    ABTest,
    BusinessCalendar,
    DailyEvaluation,
    Notification,
    Order,
    OrderLineItem,
    Prediction,
    Product,
    ReportRun,
    ReportSchedule,
    TrainingJob,
    User,
    WorkspaceHealth,
)
from core.dependencies import require_roles
from core.mailer import email_provider_display, is_email_configured, send_email_message
from core.scheduler import scheduler
from models.schemas import (
    AdminProvisionWorkspaceRequest,
    AdminSettingsUpdateRequest,
    AdminTestEmailRequest,
    AdminUpdateUserRequest,
    StaffPasswordResetRequest,
)

router = APIRouter()


def _llm_key_present() -> bool:
    provider = (LLM_PROVIDER or "groq").lower()
    mapping = {
        "groq": bool(GROQ_API_KEY),
        "google": bool(GOOGLE_API_KEY),
        "gemini": bool(GOOGLE_API_KEY),
        "openai": bool(OPENAI_API_KEY),
        "anthropic": bool(ANTHROPIC_API_KEY),
    }
    return mapping.get(provider, any(mapping.values()))


def _seed_demo_workspace(db: Session, owner_id: int) -> dict:
    """Seed a realistic pilot catalog and 36 days of historical orders for live demos."""
    rng = random.Random(42 + owner_id)
    demo_products = [
        {
            "product_id": "COF-ESP-1K",
            "product_name": "Malabar Gold Espresso 1kg",
            "category": "Whole Bean",
            "base_price": 32.0,
            "cost": 16.5,
            "min_price": 26.0,
            "max_price": 42.0,
            "stock_on_hand": 18,
            "lead_time_days": 7,
        },
        {
            "product_id": "COF-FLT-500",
            "product_name": "Chikmagalur Filter Roast 500g",
            "category": "Ground Coffee",
            "base_price": 19.0,
            "cost": 9.0,
            "min_price": 15.0,
            "max_price": 26.0,
            "stock_on_hand": 94,
            "lead_time_days": 5,
        },
        {
            "product_id": "COF-CLD-250",
            "product_name": "Coorg Cold Brew Concentrate",
            "category": "Ready to Brew",
            "base_price": 24.0,
            "cost": 11.0,
            "min_price": 19.0,
            "max_price": 31.0,
            "stock_on_hand": 52,
            "lead_time_days": 6,
        },
        {
            "product_id": "ACC-DRP-V60",
            "product_name": "Ceramic Pour-Over Dripper",
            "category": "Equipment",
            "base_price": 38.0,
            "cost": 18.0,
            "min_price": 30.0,
            "max_price": 48.0,
            "stock_on_hand": 140,
            "lead_time_days": 10,
        },
    ]

    for spec in demo_products:
        db.add(Product(user_id=owner_id, service_level=0.95, **spec))
    db.flush()

    today = datetime.utcnow().date()
    channels = ["online", "in-store", "wholesale"]
    buyers = [
        ("Aarav Mehta", "aarav@roastclub.in"),
        ("Neha Nair", "neha@cafeamber.in"),
        ("Rohan Kapoor", "rohan@brewcraft.in"),
        ("Divya Iyer", "divya@morningcup.in"),
        ("Kabir Rao", "kabir@beanery.in"),
    ]

    orders_created = 0
    for day_offset in range(36, 0, -1):
        day = today - timedelta(days=day_offset)
        date_str = day.strftime("%Y-%m-%d")
        is_weekend = day.weekday() >= 5
        daily_orders = rng.randint(2, 3) if is_weekend else rng.randint(1, 2)

        for n in range(daily_orders):
            order_uid = str(uuid.uuid4())
            buyer_name, buyer_email = rng.choice(buyers)
            chosen_specs = rng.sample(demo_products, k=rng.randint(1, 3))
            is_promo = rng.random() < 0.18

            total_rev = 0.0
            total_cost = 0.0
            line_rows = []
            for sp in chosen_specs:
                factor = rng.choice([0.88, 0.94, 1.0, 1.06, 1.12])
                if is_promo:
                    factor *= 0.92
                unit_price = round(max(sp["min_price"], min(sp["max_price"], sp["base_price"] * factor)), 2)
                # Higher price -> lower demand with realistic noise
                price_ratio = sp["base_price"] / max(unit_price, 1.0)
                base_qty = 4.2 * (price_ratio ** 1.45) * (1.22 if is_weekend else 1.0)
                qty = max(1, int(round(base_qty + rng.uniform(-0.8, 0.9))))

                total_rev += unit_price * qty
                total_cost += sp["cost"] * qty
                line_rows.append(
                    OrderLineItem(
                        order_id=order_uid,
                        user_id=owner_id,
                        product_id=sp["product_id"],
                        quantity=qty,
                        unit_price=unit_price,
                        unit_cost=sp["cost"],
                        inventory_level=sp["stock_on_hand"],
                    )
                )

            order_dt = datetime(day.year, day.month, day.day, 10 + n * 3, rng.randint(0, 55))
            db.add(
                Order(
                    user_id=owner_id,
                    order_id=order_uid,
                    customer_name=buyer_name,
                    customer_email=buyer_email,
                    order_time=order_dt,
                    date=date_str,
                    channel=rng.choice(channels),
                    is_promotion=is_promo,
                    total_revenue=round(total_rev, 2),
                    total_cost=round(total_cost, 2),
                    total_profit=round(total_rev - total_cost, 2),
                )
            )
            for lr in line_rows:
                db.add(lr)
            orders_created += 1

    db.commit()
    return {"products_seeded": len(demo_products), "orders_seeded": orders_created}


@router.get("/overview")
def admin_overview(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    users = db.query(User).all()
    workspaces = [u for u in users if (u.role or ("admin" if u.is_admin else "owner")) in ("owner", "admin")]
    active_workspaces = [u for u in workspaces if getattr(u, "is_active", True)]
    employees = [u for u in users if u.role == "employee"]

    total_skus = db.query(func.count(Product.id)).scalar() or 0
    total_orders = db.query(func.count(Order.id)).scalar() or 0
    total_gmv = db.query(func.coalesce(func.sum(Order.total_revenue), 0.0)).scalar() or 0.0

    cutoff_24h = datetime.utcnow() - timedelta(hours=24)
    recent_jobs = db.query(TrainingJob).filter(TrainingJob.created_at >= cutoff_24h).all()
    jobs_completed_24h = sum(1 for j in recent_jobs if j.status == "completed")
    jobs_failed_24h = sum(1 for j in recent_jobs if j.status == "failed")
    jobs_running = db.query(func.count(TrainingJob.id)).filter(TrainingJob.status.in_(["pending", "training"])).scalar() or 0

    runs_sent = db.query(func.count(ReportRun.id)).filter(ReportRun.status == "sent").scalar() or 0
    runs_failed = db.query(func.count(ReportRun.id)).filter(ReportRun.status == "failed").scalar() or 0

    db_ok = True
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_ok = False

    sched_jobs = []
    if scheduler.running:
        for sj in scheduler.get_jobs():
            sched_jobs.append(
                {
                    "id": sj.id,
                    "next_run_time": sj.next_run_time.isoformat() if sj.next_run_time else None,
                }
            )

    return {
        "kpis": {
            "total_workspaces": len(workspaces),
            "active_workspaces": len(active_workspaces),
            "total_staff": len(employees),
            "total_skus": int(total_skus),
            "total_orders": int(total_orders),
            "platform_gmv": round(float(total_gmv), 2),
            "jobs_completed_24h": jobs_completed_24h,
            "jobs_failed_24h": jobs_failed_24h,
            "jobs_running": int(jobs_running),
            "emails_sent": int(runs_sent),
            "emails_failed": int(runs_failed),
        },
        "system": {
            "database_ok": db_ok,
            "database_dialect": engine.dialect.name,
            "database_is_postgres": DATABASE_URL.startswith("postgres") if DATABASE_URL else False,
            "registration_enabled": is_registration_enabled(),
            "initial_admin_email": INITIAL_ADMIN_EMAIL or None,
            "scheduler_enabled": RUN_SCHEDULER,
            "scheduler_running": bool(scheduler.running),
            "scheduler_timezone": SCHEDULER_TIMEZONE,
            "scheduler_jobs": sched_jobs,
            "job_queue_backend": JOB_QUEUE_BACKEND,
            "redis_configured": bool(REDIS_URL),
            "smtp_configured": is_email_configured(),
            "smtp_host": email_provider_display(),
            "smtp_from": SMTP_FROM_EMAIL if is_email_configured() else None,
            "email_notifications_enabled": EMAIL_NOTIFICATIONS_ENABLED,
            "llm_provider": LLM_PROVIDER or "groq",
            "llm_key_configured": _llm_key_present(),
        },
    }


@router.put("/settings")
def update_platform_settings(
    payload: AdminSettingsUpdateRequest,
    _admin: User = Depends(require_roles("admin")),
):
    enabled = set_registration_enabled(payload.registration_enabled)
    return {"registration_enabled": enabled}


@router.get("/workspaces")
def list_workspaces(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    users = db.query(User).order_by(User.id.asc()).all()
    owners = [u for u in users if (u.role or ("admin" if u.is_admin else "owner")) in ("owner", "admin")]
    staff_by_owner: dict[int, list[dict]] = {}
    for u in users:
        if u.role == "employee" and u.workspace_owner_id:
            staff_by_owner.setdefault(int(u.workspace_owner_id), []).append(_user_payload(u))

    sku_counts = dict(db.query(Product.user_id, func.count(Product.id)).group_by(Product.user_id).all())
    order_stats = {
        uid: {"orders": int(cnt or 0), "revenue": round(float(rev or 0.0), 2)}
        for uid, cnt, rev in db.query(
            Order.user_id,
            func.count(Order.id),
            func.coalesce(func.sum(Order.total_revenue), 0.0),
        )
        .group_by(Order.user_id)
        .all()
    }

    latest_jobs: dict[int, TrainingJob] = {}
    for j in db.query(TrainingJob).order_by(TrainingJob.created_at.desc()).all():
        if j.user_id not in latest_jobs:
            latest_jobs[j.user_id] = j

    items = []
    for owner in owners:
        role = owner.role or ("admin" if owner.is_admin else "owner")
        ostats = order_stats.get(owner.id, {"orders": 0, "revenue": 0.0})
        ljob = latest_jobs.get(owner.id)
        staff_list = staff_by_owner.get(owner.id, [])
        items.append(
            {
                "id": owner.id,
                "name": owner.name,
                "email": owner.email,
                "phone": getattr(owner, "phone", None),
                "role": role,
                "is_active": getattr(owner, "is_active", True),
                "optimization_objective": owner.optimization_objective or "revenue",
                "created_at": owner.created_at.isoformat() if owner.created_at else None,
                "staff_count": len(staff_list),
                "staff": staff_list,
                "sku_count": int(sku_counts.get(owner.id, 0)),
                "order_count": ostats["orders"],
                "gross_revenue": ostats["revenue"],
                "last_forecast_status": ljob.status if ljob else None,
                "last_forecast_at": ljob.created_at.isoformat() if (ljob and ljob.created_at) else None,
            }
        )

    return {"workspaces": items}


@router.post("/workspaces", status_code=status.HTTP_201_CREATED)
def provision_workspace(
    payload: AdminProvisionWorkspaceRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    email = str(payload.email).lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="An account already exists for this email address.")

    user = User(
        email=email,
        name=payload.name.strip(),
        phone=payload.phone,
        hashed_password=password_context.hash(payload.password),
        auth_provider="local",
        is_admin=(payload.role == "admin"),
        is_active=True,
        role=payload.role,
        workspace_owner_id=None,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    seeded = None
    if payload.seed_demo:
        seeded = _seed_demo_workspace(db, user.id)

    result = _user_payload(user)
    result["seeded"] = seeded
    return result


@router.patch("/users/{user_id}")
def admin_update_user(
    user_id: int,
    payload: AdminUpdateUserRequest,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_roles("admin")),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    if target.id == current_admin.id:
        if payload.is_active is False:
            raise HTTPException(status_code=400, detail="You cannot suspend your own admin account.")
        if payload.role and payload.role != "admin":
            raise HTTPException(status_code=400, detail="You cannot demote your own admin account.")

    if payload.role is not None:
        if target.role == "employee":
            raise HTTPException(status_code=400, detail="Staff accounts are managed within their workspace.")
        if (target.role == "admin" or target.is_admin) and payload.role != "admin":
            admin_count = db.query(User).filter((User.role == "admin") | (User.is_admin == True)).count()
            if admin_count <= 1:
                raise HTTPException(status_code=400, detail="Cannot demote the last remaining Platform Admin.")
        target.role = payload.role
        target.is_admin = payload.role == "admin"

    if payload.is_active is not None:
        target.is_active = bool(payload.is_active)

    db.commit()
    db.refresh(target)
    return _user_payload(target)


@router.put("/users/{user_id}/password")
def admin_reset_user_password(
    user_id: int,
    payload: StaffPasswordResetRequest,
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    target.hashed_password = password_context.hash(payload.new_password)
    db.commit()
    return {"updated": True, "id": target.id, "email": target.email}


@router.delete("/workspaces/{workspace_id}")
def admin_delete_workspace(
    workspace_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(require_roles("admin")),
):
    if workspace_id == current_admin.id:
        raise HTTPException(status_code=400, detail="You cannot delete your own active admin workspace.")

    owner = db.query(User).filter(User.id == workspace_id).first()
    if not owner:
        raise HTTPException(status_code=404, detail="Workspace not found")
    if owner.role == "employee":
        raise HTTPException(status_code=400, detail="Target user is a staff member, not a workspace owner.")

    # Cascade clean all workspace data safely across SQLite and Postgres
    order_ids = [r[0] for r in db.query(Order.order_id).filter(Order.user_id == workspace_id).all()]
    if order_ids:
        db.query(OrderLineItem).filter(OrderLineItem.order_id.in_(order_ids)).delete(synchronize_session=False)
    db.query(OrderLineItem).filter(OrderLineItem.user_id == workspace_id).delete(synchronize_session=False)
    db.query(Order).filter(Order.user_id == workspace_id).delete(synchronize_session=False)
    db.query(Product).filter(Product.user_id == workspace_id).delete(synchronize_session=False)
    db.query(BusinessCalendar).filter(BusinessCalendar.user_id == workspace_id).delete(synchronize_session=False)
    db.query(Prediction).filter(Prediction.user_id == workspace_id).delete(synchronize_session=False)
    db.query(DailyEvaluation).filter(DailyEvaluation.user_id == workspace_id).delete(synchronize_session=False)
    db.query(TrainingJob).filter(TrainingJob.user_id == workspace_id).delete(synchronize_session=False)
    db.query(WorkspaceHealth).filter(WorkspaceHealth.user_id == workspace_id).delete(synchronize_session=False)
    db.query(Notification).filter(Notification.user_id == workspace_id).delete(synchronize_session=False)
    db.query(ABTest).filter(ABTest.user_id == workspace_id).delete(synchronize_session=False)
    db.query(ReportRun).filter(ReportRun.user_id == workspace_id).delete(synchronize_session=False)
    db.query(ReportSchedule).filter(ReportSchedule.user_id == workspace_id).delete(synchronize_session=False)
    db.query(User).filter(User.workspace_owner_id == workspace_id).delete(synchronize_session=False)
    db.delete(owner)
    db.commit()
    return {"deleted": True, "id": workspace_id}


@router.get("/jobs")
def admin_list_jobs(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    user_map = {u.id: u for u in db.query(User).all()}
    jobs = db.query(TrainingJob).order_by(TrainingJob.created_at.desc()).limit(60).all()
    rows = []
    for j in jobs:
        owner = user_map.get(j.user_id)
        r2 = (j.metrics or {}).get("r2") if isinstance(j.metrics, dict) else None
        mae = (j.metrics or {}).get("mae") if isinstance(j.metrics, dict) else None
        duration_sec = None
        if j.created_at and j.updated_at and j.updated_at >= j.created_at:
            duration_sec = round((j.updated_at - j.created_at).total_seconds(), 1)
        rows.append(
            {
                "unique_id": j.unique_id,
                "user_id": j.user_id,
                "workspace_name": owner.name if owner else f"Workspace #{j.user_id}",
                "workspace_email": owner.email if owner else "—",
                "status": j.status,
                "trigger": j.trigger or "manual",
                "records": j.training_record_count,
                "fit_score": max(0, round(float(r2) * 100)) if r2 is not None else None,
                "mae": mae,
                "error_message": j.error_message,
                "duration_sec": duration_sec,
                "created_at": j.created_at.isoformat() if j.created_at else None,
            }
        )
    return {"jobs": rows}


@router.post("/jobs/recover-stale")
def admin_recover_stale(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    recovered = recover_stale_jobs(db)
    return {"recovered": recovered}


@router.get("/email-runs")
def admin_email_runs(
    db: Session = Depends(get_db),
    _admin: User = Depends(require_roles("admin")),
):
    user_map = {u.id: u for u in db.query(User).all()}
    runs = db.query(ReportRun).order_by(ReportRun.created_at.desc()).limit(50).all()
    items = []
    for r in runs:
        owner = user_map.get(r.user_id)
        items.append(
            {
                "id": r.id,
                "workspace_name": owner.name if owner else f"Workspace #{r.user_id}",
                "workspace_email": owner.email if owner else "—",
                "period_start": r.period_start,
                "period_end": r.period_end,
                "trigger": r.trigger,
                "status": r.status,
                "recipients": r.recipients or [],
                "error": r.error,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
        )
    return {"runs": items}


@router.post("/test-email")
def admin_send_test_email(
    payload: AdminTestEmailRequest,
    current_admin: User = Depends(require_roles("admin")),
):
    if not is_email_configured():
        raise HTTPException(
            status_code=400,
            detail="Outbound email is not configured (set BREVO_API_KEY, RESEND_API_KEY, or SMTP_HOST in environment variables).",
        )

    provider_label = email_provider_display() or "configured provider"
    try:
        used = send_email_message(
            recipients=[payload.to_email],
            subject="[Yukti Admin] Outbound Email Test Successful",
            text_body=(
                f"Hello,\n\n"
                f"This is a live diagnostic email triggered from the Yukti Admin Console by {current_admin.email}.\n"
                f"Outbound email delivery via {provider_label} is working properly.\n\n"
                f"— Yukti Platform Control Plane"
            ),
        )
        return {"sent": True, "to_email": payload.to_email, "provider": used}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=str(exc))


@router.get("/observability")
def admin_observability_snapshot(
    _admin: User = Depends(require_roles("admin")),
):
    from core.observability import telemetry

    return telemetry.snapshot()

