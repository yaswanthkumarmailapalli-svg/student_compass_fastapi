import logging
import re
from typing import Any, Dict
from fastapi import APIRouter, Body, Depends, HTTPException, Query
from database.db import fetch_all, fetch_one, get_db
from models.db_models import utc_now
from services.email_service import send_scholarship_email

logger = logging.getLogger("student_compass")
scholarship_router = APIRouter(tags=["Colleges & Scholarships"])


def _iso(value):
    return value.isoformat() if value is not None and hasattr(value, "isoformat") else value


def _college_out(college: dict) -> dict:
    return {
        "id": college["id"],
        "college_code": college["college_code"],
        "college_name": college["college_name"],
        "coordinator_name": college["coordinator_name"],
        "coordinator_email": college["coordinator_email"],
        "created_at": _iso(college["created_at"]),
    }


def _application_out(application: dict) -> dict:
    return {
        "id": application["id"],
        "student_identifier": application["student_identifier"],
        "college_id": application["college_id"],
        "college_name": application["college_name"],
        "coordinator_email": application["coordinator_email"],
        "scholarship_scheme": application["scholarship_scheme"],
        "eligibility_status": application["eligibility_status"],
        "application_status": application["application_status"],
        "verification_status": application["verification_status"],
        "email_status": application["email_status"],
        "email_sent_at": _iso(application["email_sent_at"]),
        "created_at": _iso(application["created_at"]),
        "updated_at": _iso(application["updated_at"]),
    }


def _application_with_college(conn, application_id):
    return fetch_one(conn, """
        SELECT a.*, c.college_name, c.coordinator_email
        FROM scholarship_applications AS a
        JOIN colleges AS c ON c.id = a.college_id
        WHERE a.id = ?
    """, (application_id,))


def _build_scholarship_preview(application: dict) -> dict:
    subject = "Scholarship Application Verification - " + application["student_identifier"]
    body = f"""
Dear {application['coordinator_name']},

We are contacting you regarding the scholarship application of student
{application['student_identifier']} from {application['college_name']}.

Scholarship Scheme: {application['scholarship_scheme']}
Eligibility Status: {application['eligibility_status']}
Application Status: {application['application_status']}
Verification Status: {application['verification_status']}

Kindly review the application and update us regarding the
verification and processing status.

Thank you,
Student Compass Support Team
""".strip()
    return {
        "application_id": application["id"],
        "recipient": application["coordinator_email"],
        "subject": subject,
        "body": body,
    }


@scholarship_router.post("/colleges", status_code=201)
def create_college(payload: Dict[str, Any] = Body(default={}), conn=Depends(get_db)):
    code = str(payload.get("college_code", "")).strip()
    name = str(payload.get("college_name", "")).strip()
    coordinator_name = str(payload.get("coordinator_name", "")).strip()
    coordinator_email = str(payload.get("coordinator_email", "")).strip()
    if not all([code, name, coordinator_name, coordinator_email]):
        raise HTTPException(status_code=400, detail="All college fields are required.")

    if fetch_one(conn, "SELECT id FROM colleges WHERE college_code = ?", (code,)):
        raise HTTPException(status_code=400, detail="College code already exists.")
    try:
        cursor = conn.execute(
            "INSERT INTO colleges (college_code, college_name, coordinator_name, coordinator_email) VALUES (?, ?, ?, ?)",
            (code[:30], name[:150], coordinator_name[:120], coordinator_email[:200]),
        )
        college_id = cursor.lastrowid
        cursor.close()
        conn.commit()
        college = fetch_one(conn, "SELECT * FROM colleges WHERE id = ?", (college_id,))
    except Exception:
        conn.rollback()
        raise HTTPException(status_code=500, detail="Could not create college.")
    return _college_out(college)


@scholarship_router.patch("/colleges/{college_id}")
def update_college(college_id: int, payload: Dict[str, Any] = Body(default={}), conn=Depends(get_db)):
    college = fetch_one(conn, "SELECT * FROM colleges WHERE id = ?", (college_id,))
    if not college:
        raise HTTPException(status_code=404, detail="College not found.")
    name = str(payload["coordinator_name"]).strip()[:120] if payload.get("coordinator_name") else college["coordinator_name"]
    email = str(payload["coordinator_email"]).strip()[:200] if payload.get("coordinator_email") else college["coordinator_email"]
    try:
        cursor = conn.execute("UPDATE colleges SET coordinator_name = ?, coordinator_email = ? WHERE id = ?", (name, email, college_id))
        cursor.close()
        conn.commit()
        college = fetch_one(conn, "SELECT * FROM colleges WHERE id = ?", (college_id,))
    except Exception:
        conn.rollback()
        raise HTTPException(status_code=500, detail="Could not update college.")
    return _college_out(college)


@scholarship_router.get("/colleges")
def get_colleges(conn=Depends(get_db)):
    return [_college_out(row) for row in fetch_all(conn, "SELECT * FROM colleges ORDER BY id")]


@scholarship_router.post("/scholarship-applications", status_code=201)
def create_scholarship_application(payload: Dict[str, Any] = Body(default={}), conn=Depends(get_db)):
    student_id = str(payload.get("student_identifier", "")).strip()
    scheme = str(payload.get("scholarship_scheme", "")).strip()
    college_id = payload.get("college_id")
    if not student_id or not scheme or college_id is None:
        raise HTTPException(status_code=400, detail="student_identifier, college_id, and scholarship_scheme are required.")
    try:
        college_id = int(college_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="college_id must be an integer.")

    if not fetch_one(conn, "SELECT id FROM colleges WHERE id = ?", (college_id,)):
        raise HTTPException(status_code=404, detail="College not found.")
    try:
        cursor = conn.execute("""
            INSERT INTO scholarship_applications (
              student_identifier, college_id, scholarship_scheme, eligibility_status,
              application_status, verification_status
            ) VALUES (?, ?, ?, ?, ?, ?)
        """, (
            student_id[:100], college_id, scheme[:150],
            str(payload.get("eligibility_status", "Not Verified")),
            str(payload.get("application_status", "Pending")),
            str(payload.get("verification_status", "Pending")),
        ))
        application_id = cursor.lastrowid
        cursor.close()
        conn.commit()
        application = _application_with_college(conn, application_id)
    except Exception:
        conn.rollback()
        raise HTTPException(status_code=500, detail="Could not create scholarship application.")
    return _application_out(application)


@scholarship_router.get("/scholarship-applications")
def get_scholarship_applications(application_status: str = Query(default=""), conn=Depends(get_db)):
    status = application_status.strip()
    where = " WHERE a.application_status = ?" if status and status.lower() != "all" else ""
    params = (status,) if where else ()
    rows = fetch_all(conn, f"""
        SELECT a.*, c.college_name, c.coordinator_email
        FROM scholarship_applications AS a
        JOIN colleges AS c ON c.id = a.college_id
        {where}
        ORDER BY a.id DESC
    """, params)
    return [_application_out(row) for row in rows]


@scholarship_router.patch("/scholarship-applications/{application_id}")
def update_scholarship_application(application_id: int, payload: Dict[str, Any] = Body(default={}), conn=Depends(get_db)):
    application = fetch_one(conn, "SELECT id FROM scholarship_applications WHERE id = ?", (application_id,))
    if not application:
        raise HTTPException(status_code=404, detail="Scholarship application not found.")
    allowed = ("eligibility_status", "application_status", "verification_status")
    updates = [(field, str(payload[field])) for field in allowed if field in payload and payload[field] is not None]
    try:
        if updates:
            assignments = ", ".join(f"{field} = ?" for field, _ in updates)
            cursor = conn.execute(
                f"UPDATE scholarship_applications SET {assignments}, updated_at = ? WHERE id = ?",
                tuple(value for _, value in updates) + (utc_now(), application_id),
            )
        else:
            cursor = conn.execute("UPDATE scholarship_applications SET updated_at = ? WHERE id = ?", (utc_now(), application_id))
        cursor.close()
        conn.commit()
        application = _application_with_college(conn, application_id)
    except Exception:
        conn.rollback()
        raise HTTPException(status_code=500, detail="Could not update scholarship application.")
    return _application_out(application)


@scholarship_router.get("/scholarship-applications/{application_id}/email-preview")
def scholarship_email_preview(application_id: int, conn=Depends(get_db)):
    application = fetch_one(conn, """
        SELECT a.*, c.college_name, c.coordinator_name, c.coordinator_email
        FROM scholarship_applications AS a JOIN colleges AS c ON c.id = a.college_id
        WHERE a.id = ?
    """, (application_id,))
    if not application:
        raise HTTPException(status_code=404, detail="Scholarship application not found.")
    preview = _build_scholarship_preview(application)
    recipient = str(preview["recipient"] or "").strip()
    if len(recipient) > 255 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", recipient):
        raise HTTPException(status_code=400, detail="The college administrator email is missing or invalid. Update the coordinator_email in the colleges table.")
    return preview


@scholarship_router.post("/scholarship-applications/{application_id}/send-email")
def send_scholarship_notification(application_id: int, conn=Depends(get_db)):
    application = fetch_one(conn, """
        SELECT a.*, c.college_name, c.coordinator_name, c.coordinator_email
        FROM scholarship_applications AS a JOIN colleges AS c ON c.id = a.college_id
        WHERE a.id = ?
    """, (application_id,))
    if not application:
        raise HTTPException(status_code=404, detail="Scholarship application not found.")
    if application["email_status"] in {"Sent", "Captured"}:
        raise HTTPException(status_code=400, detail="Email has already been sent for this application.")
    preview = _build_scholarship_preview(application)
    recipient = str(preview["recipient"] or "").strip()
    if len(recipient) > 255 or not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", recipient):
        raise HTTPException(status_code=400, detail="The college administrator email is missing or invalid. Update the coordinator_email in the colleges table.")
    try:
        delivery = send_scholarship_email(
            connection=conn,
            student_id=application["student_identifier"],
            recipient=recipient,
            subject=preview["subject"],
            body=preview["body"],
            sent_by_role="advisor",
        )
    except Exception as exc:
        try:
            cursor = conn.execute("UPDATE scholarship_applications SET email_status = 'Failed' WHERE id = ?", (application_id,))
            cursor.close()
            conn.commit()
        except Exception:
            conn.rollback()
        logger.error("Scholarship email sending failed: %s", type(exc).__name__)
        raise HTTPException(status_code=502, detail=str(exc))

    sent_at = utc_now()
    try:
        cursor = conn.execute("UPDATE scholarship_applications SET email_status = ?, email_sent_at = ?, updated_at = ? WHERE id = ?", (delivery["status"], sent_at, sent_at, application_id))
        cursor.close()
        conn.commit()
    except Exception:
        conn.rollback()
        raise HTTPException(status_code=500, detail="Email was sent, but its database status could not be saved.")
    return {
        "application_id": application_id,
        "email_status": delivery["status"],
        "recipient": recipient,
        "preview_url": delivery["preview_url"],
        "message": delivery["message"],
        "email_sent_at": sent_at.isoformat(),
    }