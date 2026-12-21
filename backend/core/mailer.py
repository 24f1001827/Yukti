"""Unified outbound email dispatcher supporting HTTPS REST APIs (Brevo & Resend on port 443)
as well as traditional SMTP.

Render's Free Tier blocks outbound TCP ports 25, 465, and 587, causing `[Errno 101] Network is unreachable`
on standard SMTP. Configuring BREVO_API_KEY (or RESEND_API_KEY) routes all emails over HTTPS (port 443).
"""
from __future__ import annotations

import base64
from email.message import EmailMessage
import smtplib
from typing import Optional

import httpx

from core.config import (
    BREVO_API_KEY,
    EMAIL_FROM_NAME,
    RESEND_API_KEY,
    SMTP_FROM_EMAIL,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_USE_TLS,
    SMTP_USER,
)
from core.logger import get_logger

logger = get_logger(__name__)


def active_email_provider() -> Optional[str]:
    """Return 'brevo', 'resend', 'smtp', or None."""
    if BREVO_API_KEY:
        return "brevo"
    if RESEND_API_KEY:
        return "resend"
    if SMTP_HOST:
        return "smtp"
    return None


def is_email_configured() -> bool:
    return active_email_provider() is not None


def email_provider_display() -> Optional[str]:
    provider = active_email_provider()
    if provider == "brevo":
        return "Brevo HTTPS API (api.brevo.com:443)"
    if provider == "resend":
        return "Resend HTTPS API (api.resend.com:443)"
    if provider == "smtp":
        return f"{SMTP_HOST}:{SMTP_PORT}"
    return None


def send_email_message(
    *,
    recipients: list[str],
    subject: str,
    text_body: str,
    html_body: Optional[str] = None,
    pdf_bytes: Optional[bytes] = None,
    pdf_filename: str = "yukti_report.pdf",
) -> str:
    """Send an email via Brevo HTTPS API, Resend HTTPS API, or SMTP.

    Returns the provider label used, or raises RuntimeError on configuration/delivery failure.
    """
    clean_recipients = [r.strip() for r in recipients if r and r.strip()]
    if not clean_recipients:
        raise ValueError("At least one recipient email is required")

    provider = active_email_provider()
    if not provider:
        raise RuntimeError(
            "Outbound email is not configured (set BREVO_API_KEY, RESEND_API_KEY, or SMTP_HOST)."
        )

    if provider == "brevo":
        payload: dict = {
            "sender": {"name": EMAIL_FROM_NAME, "email": SMTP_FROM_EMAIL},
            "to": [{"email": addr} for addr in clean_recipients],
            "subject": subject,
            "textContent": text_body,
        }
        if html_body:
            payload["htmlContent"] = html_body
        if pdf_bytes:
            payload["attachment"] = [
                {
                    "name": pdf_filename,
                    "content": base64.b64encode(pdf_bytes).decode("ascii"),
                }
            ]
        resp = httpx.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={
                "api-key": BREVO_API_KEY,
                "accept": "application/json",
                "content-type": "application/json",
            },
            json=payload,
            timeout=15.0,
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"Brevo API error ({resp.status_code}): {resp.text[:300]}")
        logger.info("Sent email via Brevo HTTPS API to %s: %s", ", ".join(clean_recipients), subject)
        return "Brevo HTTPS API"

    if provider == "resend":
        from_header = f"{EMAIL_FROM_NAME} <{SMTP_FROM_EMAIL}>"
        payload = {
            "from": from_header,
            "to": clean_recipients,
            "subject": subject,
            "text": text_body,
        }
        if html_body:
            payload["html"] = html_body
        if pdf_bytes:
            payload["attachments"] = [
                {
                    "filename": pdf_filename,
                    "content": base64.b64encode(pdf_bytes).decode("ascii"),
                }
            ]
        resp = httpx.post(
            "https://api.resend.com/emails",
            headers={
                "Authorization": f"Bearer {RESEND_API_KEY}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=15.0,
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"Resend API error ({resp.status_code}): {resp.text[:300]}")
        logger.info("Sent email via Resend HTTPS API to %s: %s", ", ".join(clean_recipients), subject)
        return "Resend HTTPS API"

    # Fallback: traditional SMTP (local dev, Docker VPS, or paid Render)
    msg = EmailMessage()
    msg["From"] = f"{EMAIL_FROM_NAME} <{SMTP_FROM_EMAIL}>"
    msg["To"] = ", ".join(clean_recipients)
    msg["Subject"] = subject
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    if pdf_bytes:
        msg.add_attachment(
            pdf_bytes,
            maintype="application",
            subtype="pdf",
            filename=pdf_filename,
        )

    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
            if SMTP_USE_TLS:
                server.starttls()
            if SMTP_USER and SMTP_PASSWORD:
                server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)
        logger.info("Sent email via SMTP (%s) to %s: %s", SMTP_HOST, ", ".join(clean_recipients), subject)
        return f"SMTP ({SMTP_HOST})"
    except OSError as exc:
        raise RuntimeError(
            f"SMTP connection failed ({exc}). Note: Render Free blocks outbound SMTP ports 25/465/587 — set BREVO_API_KEY to send over HTTPS port 443."
        ) from exc
    except Exception as exc:
        raise RuntimeError(f"SMTP delivery failed: {exc}") from exc
