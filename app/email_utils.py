import logging
import os
import smtplib
from email.message import EmailMessage
import httpx

logger = logging.getLogger(__name__)


async def send_email(subject: str, html_body: str, to_email: str | None = None) -> dict:
    """
    Send an email using Resend or SMTP, auto-selecting based on env vars.
    Priority: RESEND_API_KEY -> SMTP_HOST/SMTP_USER/SMTP_PASSWORD -> log fallback.
    """
    recipient = (to_email or os.getenv("ADMIN_EMAIL", "")).strip()
    if not recipient:
        logger.warning("ADMIN_EMAIL is not configured; skipping email: %s", subject)
        return {"sent": False, "provider": "none", "reason": "ADMIN_EMAIL not set"}

    resend_key = os.getenv("RESEND_API_KEY", "").strip()
    if resend_key:
        sender = os.getenv("RESEND_FROM", "SoulScript <onboarding@resend.dev>").strip()
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    "https://api.resend.com/emails",
                    headers={"Authorization": f"Bearer {resend_key}"},
                    json={
                        "from": sender,
                        "to": [recipient],
                        "subject": subject,
                        "html": html_body,
                    },
                )
                resp.raise_for_status()
            return {"sent": True, "provider": "resend"}
        except Exception as exc:
            logger.error("Resend email failed: %s", exc)
            return {"sent": False, "provider": "resend", "reason": str(exc)}

    smtp_host = os.getenv("SMTP_HOST", "").strip()
    smtp_user = os.getenv("SMTP_USER", "").strip()
    smtp_password = os.getenv("SMTP_PASSWORD", "").strip()
    if smtp_host and smtp_user and smtp_password:
        smtp_port = int(os.getenv("SMTP_PORT", "587"))
        smtp_from = os.getenv("SMTP_FROM", smtp_user).strip()
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = smtp_from
        msg["To"] = recipient
        msg.set_content("Please view this email in an HTML-compatible client.")
        msg.add_alternative(html_body, subtype="html")
        try:
            if smtp_port == 465:
                with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=10) as server:
                    server.login(smtp_user, smtp_password)
                    server.send_message(msg)
            else:
                with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
                    server.starttls()
                    server.login(smtp_user, smtp_password)
                    server.send_message(msg)
            return {"sent": True, "provider": "smtp"}
        except Exception as exc:
            logger.error("SMTP email failed: %s", exc)
            return {"sent": False, "provider": "smtp", "reason": str(exc)}

    logger.warning("No email provider configured (RESEND_API_KEY or SMTP_*); skipped: %s", subject)
    return {"sent": False, "provider": "none", "reason": "No email provider configured"}


async def notify_admin_company_application(
    user_name: str,
    username: str,
    email: str,
    company_name: str,
    website_url: str | None,
    note: str | None,
) -> dict:
    subject = f"[SoulScript v2.0] Organization 3/day blog application: {company_name or username}"
    html_body = f"""
    <h2>New Organization Quota Application (3 blogs/day)</h2>
    <p><strong>Company / Org:</strong> {company_name or 'N/A'}</p>
    <p><strong>Applicant:</strong> {user_name} (@{username})</p>
    <p><strong>Email:</strong> {email}</p>
    <p><strong>Website:</strong> {website_url or 'N/A'}</p>
    <p><strong>Note:</strong> {note or 'No additional note provided.'}</p>
    <p>Review and approve or reject this request in the SoulScript Admin dashboard.</p>
    """
    return await send_email(subject, html_body)
