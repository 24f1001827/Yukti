"""
Jinja2 HTML renderer & outbound email sender for scheduled/ad-hoc reports.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from jinja2 import Environment, FileSystemLoader, select_autoescape

from core.config import EMAIL_NOTIFICATIONS_ENABLED
from core.logger import get_logger
from core.mailer import is_email_configured, send_email_message

logger = get_logger(__name__)

_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
_jinja_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATES_DIR)),
    autoescape=select_autoescape(["html", "xml"]),
)


def render_html(
    report_data: dict[str, Any],
    period_label: str,
    unsubscribe_url: Optional[str] = None,
) -> str:
    """Render the table-based inline-CSS HTML report email."""
    template = _jinja_env.get_template("report_email.html")
    return template.render(
        report=report_data,
        period_label=period_label,
        unsubscribe_url=unsubscribe_url,
    )


def send_report_email(
    recipients: list[str],
    subject: str,
    html_body: str,
    pdf_bytes: Optional[bytes] = None,
    pdf_filename: str = "yukti_report.pdf",
) -> None:
    """
    Send an HTML report email (with optional PDF attachment) via Brevo HTTPS API, Resend HTTPS API, or SMTP.
    Raises RuntimeError if outbound email is not configured or delivery fails so callers
    can record the error in ReportRun.
    """
    if not recipients:
        raise ValueError("At least one recipient email is required")
    if not EMAIL_NOTIFICATIONS_ENABLED or not is_email_configured():
        raise RuntimeError(
            "Outbound email is not configured (set BREVO_API_KEY, RESEND_API_KEY, or SMTP_HOST and EMAIL_NOTIFICATIONS_ENABLED=true)"
        )

    send_email_message(
        recipients=recipients,
        subject=subject,
        text_body="Your email client does not support HTML. Please view the attached Yukti PDF report or open the workspace.",
        html_body=html_body,
        pdf_bytes=pdf_bytes,
        pdf_filename=pdf_filename,
    )
    logger.info(f"Sent report email '{subject}' to {len(recipients)} recipient(s)")
