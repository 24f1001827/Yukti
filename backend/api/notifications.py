from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from core.config import EMAIL_NOTIFICATIONS_ENABLED
from core.mailer import is_email_configured
from core.database import get_db
from core.database_models import Notification, User
from core.dependencies import get_current_user, get_workspace_id
from core.notifications import evaluate_inventory_notifications

router = APIRouter()


@router.get("", include_in_schema=False)
@router.get("/")
def list_notifications(
    unread_only: bool = Query(default=False),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    ws_id = get_workspace_id(current_user)
    query = db.query(Notification).filter(Notification.user_id == ws_id)
    if unread_only:
        query = query.filter(Notification.is_read == False)
    items = query.order_by(Notification.created_at.desc()).limit(limit).all()
    unread_count = (
        db.query(Notification)
        .filter(Notification.user_id == ws_id, Notification.is_read == False)
        .count()
    )
    return {
        "unread_count": unread_count,
        "email_enabled": bool(EMAIL_NOTIFICATIONS_ENABLED and is_email_configured()),
        "items": [
            {
                "id": n.id,
                "product_id": n.product_id,
                "type": n.type,
                "severity": n.severity,
                "title": n.title,
                "message": n.message,
                "extra_data": n.extra_data or {},
                "is_read": n.is_read,
                "email_sent": n.email_sent,
                "created_at": n.created_at,
            }
            for n in items
        ],
    }


@router.post("/check-inventory")
def trigger_inventory_notification_check(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    created = evaluate_inventory_notifications(get_workspace_id(current_user), db)
    return {"new_notifications": len(created)}


@router.post("/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    notif = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == get_workspace_id(current_user))
        .first()
    )
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    notif.is_read = True
    db.commit()
    return {"id": notif.id, "is_read": True}


@router.post("/read-all")
def mark_all_read(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    updated = (
        db.query(Notification)
        .filter(Notification.user_id == get_workspace_id(current_user), Notification.is_read == False)
        .update({"is_read": True})
    )
    db.commit()
    return {"marked_read": updated}


@router.delete("/{notification_id}")
def delete_notification(
    notification_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    notif = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == get_workspace_id(current_user))
        .first()
    )
    if not notif:
        raise HTTPException(status_code=404, detail="Notification not found")
    db.delete(notif)
    db.commit()
    return {"deleted": True}
