from datetime import datetime, timedelta
from email.message import EmailMessage
import smtplib
from typing import Optional

from sqlalchemy.orm import Session

from core.config import (
    EMAIL_NOTIFICATIONS_ENABLED,
    SMTP_FROM_EMAIL,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_USE_TLS,
    SMTP_USER,
)
from core.database_models import Notification, Prediction, Product, User
from core.logger import get_logger

logger = get_logger(__name__)


def send_email_notification(to_email: str, subject: str, body: str) -> bool:
    """Send an email alert via Brevo HTTPS API, Resend HTTPS API, or SMTP when configured. Never raises on failure."""
    from core.mailer import is_email_configured, send_email_message

    if not EMAIL_NOTIFICATIONS_ENABLED or not is_email_configured() or not to_email:
        return False

    try:
        send_email_message(
            recipients=[to_email],
            subject=subject,
            text_body=body,
        )
        return True
    except Exception as exc:
        logger.warning(f"Failed to send alert email to {to_email}: {exc}")
        return False


def create_notification(
    db: Session,
    user: User,
    notif_type: str,
    title: str,
    message: str,
    severity: str = "info",
    product_id: Optional[str] = None,
    extra_data: Optional[dict] = None,
    dedup_hours: int = 24,
    send_email: bool = True,
) -> Optional[Notification]:
    """Create an in-app notification (with deduplication for unread recent alerts) and optionally email the user."""
    if dedup_hours > 0:
        cutoff = datetime.utcnow() - timedelta(hours=dedup_hours)
        query = db.query(Notification).filter(
            Notification.user_id == user.id,
            Notification.type == notif_type,
            Notification.is_read == False,
            Notification.created_at >= cutoff,
        )
        if product_id is not None:
            query = query.filter(Notification.product_id == product_id)
        else:
            query = query.filter(Notification.product_id.is_(None))
        existing = query.first()
        if existing:
            return None

    email_sent = False
    if send_email and severity in ("critical", "warning"):
        email_sent = send_email_notification(
            to_email=user.email,
            subject=f"[Yukti] {title}",
            body=f"{message}\n\nLog in to your Yukti workspace to review inventory and pricing actions.",
        )

    notif = Notification(
        user_id=user.id,
        product_id=product_id,
        type=notif_type,
        severity=severity,
        title=title,
        message=message,
        extra_data=extra_data or {},
        is_read=False,
        email_sent=email_sent,
    )
    db.add(notif)
    return notif


def evaluate_inventory_notifications(user_id: int, db: Session) -> list[Notification]:
    """Scan products against latest forecast reorder points and notify on reorder_now / stockout_risk."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return []

    latest_pred = (
        db.query(Prediction)
        .filter(Prediction.user_id == user_id)
        .order_by(Prediction.created_at.desc())
        .first()
    )
    if not latest_pred or not latest_pred.inventory_recommendations:
        return []

    rec_map = {r["product_id"]: r for r in latest_pred.inventory_recommendations if r.get("product_id")}
    products = db.query(Product).filter(Product.user_id == user_id).all()
    created: list[Notification] = []

    for p in products:
        rec = rec_map.get(p.product_id)
        if not rec:
            continue
        avg_daily = float(rec.get("avg_daily_demand") or 0.0)
        rop = rec.get("reorder_point")
        if rop is None or avg_daily <= 0:
            continue

        stock = p.stock_on_hand if p.stock_on_hand is not None else 0
        lead = p.lead_time_days or 7
        days_of_cover = round(stock / avg_daily, 1)

        if stock <= 0 or days_of_cover < lead:
            status = "stockout_risk"
        elif stock <= rop:
            status = "reorder_now"
        else:
            continue

        eoq = rec.get("eoq") or 0
        rec_qty = max(int(eoq), int(rop) - int(stock) + int(round(avg_daily * lead)))
        severity = "critical" if status == "stockout_risk" else "warning"
        label = "Stockout Risk" if status == "stockout_risk" else "Reorder Point Reached"
        title = f"{label}: {p.product_name} ({p.product_id})"
        message = (
            f"{p.product_name} ({p.product_id}) has {stock} units on hand "
            f"(~{days_of_cover} days of cover, reorder point {rop}, lead time {lead}d). "
            f"Suggested restock quantity: {rec_qty} units."
        )

        notif = create_notification(
            db=db,
            user=user,
            notif_type=status,
            title=title,
            message=message,
            severity=severity,
            product_id=p.product_id,
            extra_data={
                "stock_on_hand": stock,
                "reorder_point": rop,
                "days_of_cover": days_of_cover,
                "lead_time_days": lead,
                "recommended_order_qty": rec_qty,
            },
            dedup_hours=24,
            send_email=True,
        )
        if notif is not None:
            created.append(notif)

    if created:
        db.commit()
        for n in created:
            db.refresh(n)
    return created
