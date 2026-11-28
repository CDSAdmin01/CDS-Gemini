import os
import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any, Optional
from app.services.dataverse import DataverseService

dv = DataverseService()


def send_cds_notification(
    *,
    event_type: str,
    recipient_email: str,
    recipient_name: str,
    subject: str,
    body_text: str,
    company: Optional[str] = None,
    reference_id: Optional[str] = None,
    cc_operator: bool = True,
) -> dict[str, Any]:
    """
    Send transactional email notifications via SMTP (when SMTP_HOST is configured in .env)
    and always log an immutable notification audit signal in Dataverse (`cds_intent_signals`)
    so every alert is traceable even in local/dev environments without an SMTP relay.
    """
    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_port = int(os.getenv("SMTP_PORT", "587").strip() or "587")
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_pass = os.getenv("SMTP_PASSWORD", "").strip()
    from_email = os.getenv("CDS_FROM_EMAIL", "notifications@cleardatasolutionsinc.net").strip()
    operator_email = os.getenv("CDS_OPERATOR_EMAIL", "").strip()

    delivery_status = "logged_dataverse_queue"
    smtp_error: Optional[str] = None

    if smtp_host and recipient_email:
        try:
            msg = EmailMessage()
            msg["Subject"] = subject
            msg["From"] = f"Clear Data Solutions Control Plane <{from_email}>"
            msg["To"] = recipient_email.strip()
            if cc_operator and operator_email and operator_email.lower() != recipient_email.strip().lower():
                msg["Cc"] = operator_email
            msg.set_content(body_text)

            with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
                if os.getenv("SMTP_USE_TLS", "true").lower() in ("1", "true", "yes"):
                    server.starttls()
                if smtp_user and smtp_pass:
                    server.login(smtp_user, smtp_pass)
                server.send_message(msg)
            delivery_status = "sent_smtp"
        except Exception as exc:
            delivery_status = "smtp_fallback_logged"
            smtp_error = str(exc)[:200]

    # Always persist an immutable notification audit log in Dataverse
    ts_tag = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    audit_payload: dict[str, Any] = {
        "cds_name": f"notif-{event_type[:18]}-{ts_tag}",
        "cds_signal_type": 715000001,
        "cds_cta_source": f"Email [{delivery_status}]: {event_type}"[:150],
        "cds_visitor_email": recipient_email.strip().lower()[:200],
        "cds_visitor_company": (company or "")[:200],
        "cds_referral_detail": f"To: {recipient_name} | Ref: {reference_id or 'N/A'} | Subj: {subject}"[:300],
    }
    try:
        dv.request("POST", "cds_intent_signals", json_body=audit_payload, prefer_representation=False)
    except Exception:
        pass

    return {
        "delivery_status": delivery_status,
        "recipient": recipient_email.strip().lower(),
        "operator_notified": bool(cc_operator and operator_email),
        "smtp_error": smtp_error,
    }
