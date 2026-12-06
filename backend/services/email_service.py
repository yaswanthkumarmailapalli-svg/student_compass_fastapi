"""Email delivery (Brevo HTTPS API or SMTP) and SQL audit logging for email outreach."""
from email.message import EmailMessage
from email.utils import make_msgid
import json
import os
import re
import smtplib
import ssl
import urllib.error
import urllib.request

from config import Config
from models.db_models import utc_now


class _CaptureSMTPReply:
    def data(self, message):
        self.last_data_response = super().data(message)
        return self.last_data_response


class _SMTPWithReply(_CaptureSMTPReply, smtplib.SMTP):
    pass


class _SMTPSSLWithReply(_CaptureSMTPReply, smtplib.SMTP_SSL):
    pass


def _send_via_brevo_api(api_key, sender, recipient, subject, body):
    """Send transactional email via Brevo HTTPS API (port 443, unblocked on Render)."""
    payload = json.dumps({
        "sender": {"name": "Student Compass", "email": sender},
        "to": [{"email": recipient}],
        "subject": subject,
        "textContent": body,
    }).encode("utf-8")
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=payload,
        headers={
            "accept": "application/json",
            "api-key": api_key,
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8") or "{}")
            return data.get("messageId")
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="ignore")
        raise RuntimeError(f"Brevo API error ({exc.code}): {err_body}") from exc


def send_email(*, connection, student_id, recipient, subject, body, channel, sent_by_role):
    """Send through Brevo HTTPS API (if BREVO_API_KEY is set) or configured SMTP."""
    msg = EmailMessage()
    msg["Subject"] = subject
    sender = Config.SMTP_FROM or Config.SMTP_USER
    if Config.SMTP_HOST.lower() != "smtp.ethereal.email" and str(sender).lower().endswith("@ethereal.email"):
        sender = Config.SMTP_USER
    msg["From"] = sender
    msg["To"] = recipient
    msg["Message-ID"] = make_msgid(domain="ethereal.email" if Config.SMTP_PROVIDER == "ethereal" else None)
    msg.set_content(body)
    preview_url = None
    now = utc_now()
    status = "Failed"
    error = None
    brevo_api_key = os.getenv("BREVO_API_KEY", "").strip()
    message_id = str(msg["Message-ID"])

    try:
        if not Config.ENABLE_LIVE_EMAIL:
            raise RuntimeError("Email delivery is disabled. Set ENABLE_LIVE_EMAIL=true after configuring email.")
        if brevo_api_key:
            if not sender:
                raise RuntimeError("SMTP_FROM or SMTP_USER must be set as the verified Brevo sender email.")
            api_msg_id = _send_via_brevo_api(brevo_api_key, sender, recipient, subject, body)
            if api_msg_id:
                message_id = str(api_msg_id)
            status = "Sent"
        else:
            if not Config.SMTP_PASSWORD or "replace_with" in Config.SMTP_PASSWORD.strip().lower():
                raise RuntimeError("SMTP_PASSWORD is still a placeholder. Replace it before sending email.")
            if not all((Config.SMTP_HOST, Config.SMTP_PORT, Config.SMTP_USER, Config.SMTP_PASSWORD, msg["From"])):
                raise RuntimeError("SMTP configuration is incomplete.")
            context = ssl.create_default_context()
            server_type = _SMTPSSLWithReply if Config.SMTP_SECURITY == "ssl" or Config.SMTP_PORT == 465 else _SMTPWithReply
            if server_type is _SMTPSSLWithReply:
                with server_type(Config.SMTP_HOST, Config.SMTP_PORT, context=context, timeout=20) as server:
                    server.login(Config.SMTP_USER, Config.SMTP_PASSWORD)
                    server.send_message(msg)
            else:
                with server_type(Config.SMTP_HOST, Config.SMTP_PORT, timeout=20) as server:
                    server.ehlo()
                    server.starttls(context=context)
                    server.ehlo()
                    server.login(Config.SMTP_USER, Config.SMTP_PASSWORD)
                    server.send_message(msg)
            status = "Captured" if Config.SMTP_PROVIDER == "ethereal" else "Sent"
            if Config.SMTP_PROVIDER == "ethereal":
                response = getattr(server, "last_data_response", (None, b""))[1]
                match = re.search(rb"\bMSGID=([^\s\]]+)", response or b"")
                if match:
                    preview_url = f"https://ethereal.email/message/{match.group(1).decode('ascii', errors='ignore')}"
    except Exception as exc:
        error = exc

    try:
        cursor = connection.execute("""
            INSERT INTO outreach_logs
              (student_id, recipient_email, channel, subject, message_body,
               preview_url, sent_by_role, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (str(student_id)[:64], recipient[:255], channel[:32], subject[:512], body,
              preview_url, str(sent_by_role or "unknown")[:32], status, now))
        cursor.close()
        connection.commit()
    except Exception:
        connection.rollback()
        if error is None:
            raise

    if error is not None:
        if isinstance(error, RuntimeError):
            raise RuntimeError(str(error)) from error
        raise RuntimeError(f"Email delivery failed ({type(error).__name__}).") from error

    return {
        "status": status,
        "preview_url": preview_url,
        "message_id": message_id,
        "created_at": now.isoformat(),
        "message": "Email captured by Ethereal test SMTP." if status == "Captured" else "Email sent via Brevo API." if brevo_api_key else "Email accepted by SMTP server.",
    }


def send_scholarship_email(*, connection, student_id, recipient, subject, body, sent_by_role="advisor"):
    return send_email(connection=connection, student_id=student_id, recipient=recipient,
                      subject=subject, body=body, channel="scholarship", sent_by_role=sent_by_role)