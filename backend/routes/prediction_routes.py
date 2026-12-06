from datetime import datetime, timezone
from collections import defaultdict
import json
import logging
from typing import Any, Dict, Optional
import uuid
from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, Query, UploadFile
from ai import ml_engine
from database.db import fetch_all, fetch_one, get_db
from models.db_models import utc_now
from services.file_service import parse_cohort_upload

logger = logging.getLogger("student_compass")
prediction_router = APIRouter(tags=["Predictions & Model Insights"])


def _iso(value):
    return value.isoformat() if value is not None and hasattr(value, "isoformat") else value


def serialize_record(record: dict) -> dict:
    try:
        contributions = json.loads(record["driver_contributions"]) if record.get("driver_contributions") else []
    except Exception:
        contributions = []
    support_assigned = bool(record["support_assigned"])
    return {
        "id": record["id"],
        "batch_id": record["batch_id"],
        "student_identifier": record["student_identifier"],
        "student_email": record.get("student_email"),
        "prediction_mode": record["prediction_mode"],
        "predicted_outcome": record["predicted_outcome"],
        "dropout_probability": record["dropout_probability"],
        "risk": int(round(record["dropout_probability"] * 100)),
        "risk_tier": record["risk_tier"],
        "top_driver": record["top_driver"],
        "driver_details": record["driver_details"],
        "driver_contributions": contributions,
        "suggested_route": record["suggested_route"],
        "assigned_route": record["assigned_route"],
        "intervention_status": record["intervention_status"] or ("Assigned" if support_assigned else "Unassigned"),
        "verified_circumstances": record["verified_circumstances"],
        "advisor_note": record["advisor_note"],
        "urgency_level": record["urgency_level"],
        "priority_score": record["priority_score"],
        "support_assigned": support_assigned,
        "advisor_alert_sent": bool(record["advisor_alert_sent"]),
        "student_outreach_sent": bool(record["student_outreach_sent"]),
        "demographic_group": record["demographic_group"],
        "created_at": _iso(record["created_at"]),
        "assigned_at": _iso(record["assigned_at"]),
        "outreach_at": _iso(record["outreach_at"]),
        "last_outreach_at": _iso(record.get("last_outreach_at")),
    }


def insert_prediction_record(connection, result: dict, batch_id=None, student_email=None) -> int:
    columns = (
        "batch_id", "student_identifier", "prediction_mode", "predicted_outcome",
        "dropout_probability", "risk_tier", "top_driver", "driver_details",
        "driver_contributions", "suggested_route", "assigned_route", "intervention_status",
        "verified_circumstances", "advisor_note", "urgency_level", "priority_score",
        "support_assigned", "advisor_alert_sent", "student_outreach_sent", "demographic_group", "created_at",
        "attendance", "scholarship_holder", "input_features", "student_email",
    )
    values = (
        batch_id, result["student_identifier"], result["prediction_mode"], result["predicted_outcome"],
        result["dropout_probability"], result["risk_tier"], result["top_driver"], result["driver_details"],
        json.dumps(result["driver_contributions"]), result["suggested_route"], None, "Unassigned",
        None, None, result["urgency_level"], result["priority_score"], 0, 0, 0,
        result["demographic_group"], utc_now(),
        result.get("input_features", {}).get("daytime_evening_attendance"),
        result.get("input_features", {}).get("scholarship_holder"),
        json.dumps(result.get("input_features", {}), separators=(",", ":")),
        student_email.strip()[:255] if isinstance(student_email, str) and student_email.strip() else None,
    )
    sql = f"INSERT INTO prediction_records ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})"
    cursor = connection.execute(sql, values)
    record_id = cursor.lastrowid
    cursor.close()
    return record_id


def _trained_model_available() -> bool:
    return ml_engine.MODEL_VERIFIED


def _model_artifact_metadata(mode: str) -> dict:
    if not ml_engine.MODEL_VERIFIED:
        return {
            "artifact_found": bool(ml_engine.MODEL_PATH and ml_engine.MODEL_PATH.is_file()),
            "verified": False,
            "model_name": "Trained model unavailable",
            "validation_metrics": None,
            "feature_importances": [],
            "verification_message": f"Could not load {ml_engine.MODEL_PATH or 'student_dropout_model.pkl'}: {ml_engine.MODEL_LOAD_ERROR or 'file not found'}",
        }
    metadata = ml_engine.MODEL_METADATA
    metrics = metadata.get("metrics_by_horizon", {}).get(mode, {})
    raw_importances = metadata.get("feature_importances", [])
    feature_importances = [{
        "name": str(item["name"]).strip(),
        "importance": float(item["importance"]),
        "bar_pct": round(float(item["importance"]) / max((float(x["importance"]) for x in raw_importances), default=1.0) * 100, 1),
        "available": not ("1st sem" in str(item["name"]) and mode == "enrol") and not ("2nd sem" in str(item["name"]) and mode != "sem2"),
    } for item in raw_importances[:8]]
    return {
        "artifact_found": True,
        "verified": True,
        "model_name": f"{metadata['model_class']} · {metadata['n_estimators']} trees",
        "validation_metrics": {
            "accuracy": metrics.get("accuracy"),
            "macro_f1": metrics.get("macro_f1"),
            "weighted_f1": metrics.get("weighted_f1"),
            "n_test": metrics.get("n_test"),
        },
        "feature_importances": feature_importances,
        "verification_message": f"Loaded trained model from {ml_engine.MODEL_PATH}.",
    }


def _cohort_insights(records: list[dict]) -> dict:
    risk_students = [record for record in records if record.get("risk_tier") in {"High", "Medium"}]
    driver_students: dict[str, set[int]] = defaultdict(set)
    tier_rows = {
        "High": {"tier": "High", "outcome": "Dropout", "student_count": 0, "probability_sum": 0.0},
        "Medium": {"tier": "Medium", "outcome": "Enrolled", "student_count": 0, "probability_sum": 0.0},
        "Low": {"tier": "Low", "outcome": "Graduate", "student_count": 0, "probability_sum": 0.0},
    }
    subgroup_counts: dict[tuple[str, str], dict] = {}

    for record in records:
        probability = float(record.get("dropout_probability") or 0.0)
        tier = record.get("risk_tier") if record.get("risk_tier") in tier_rows else "Low"
        tier_rows[tier]["student_count"] += 1
        tier_rows[tier]["probability_sum"] += probability
        try:
            contributions = json.loads(record.get("driver_contributions") or "[]")
        except (TypeError, ValueError):
            contributions = []
        risk_features = {
            str(item.get("feature") or item.get("label") or "").strip()
            for item in contributions
            if isinstance(item, dict) and item.get("direction") == "risk"
        }
        risk_features.discard("")
        if not risk_features and record.get("top_driver"):
            risk_features.add(str(record["top_driver"]))
        if tier in {"High", "Medium"}:
            for feature in risk_features:
                driver_students[feature].add(int(record.get("id") or id(record)))

        demographics = {}
        for part in str(record.get("demographic_group") or "").split("|"):
            if ":" in part:
                key, value = part.split(":", 1)
                demographics[key.strip()] = value.strip()
        if record.get("attendance") in (0, 1):
            demographics["Attendance"] = "Daytime" if int(record["attendance"]) == 1 else "Evening"
        elif "Attendance" not in demographics:
            attendance = next((str(item.get("value", "")) for item in contributions if isinstance(item, dict) and item.get("feature") == "Attendance mode"), "")
            demographics["Attendance"] = "Evening" if "Evening" in attendance else "Unknown (not stored)"
        if record.get("scholarship_holder") in (0, 1):
            demographics["Scholarship"] = "Yes" if int(record["scholarship_holder"]) == 1 else "No"
        for dimension in ("Attendance", "Scholarship"):
            subgroup = demographics.get(dimension, "Unknown (not stored)")
            bucket = subgroup_counts.setdefault((dimension, subgroup), {
                "dimension": dimension, "subgroup": subgroup, "total": 0,
                "high_count": 0, "medium_count": 0, "low_count": 0,
                "probability_sum": 0.0,
            })
            bucket["total"] += 1
            bucket[f"{tier.lower()}_count"] += 1
            bucket["probability_sum"] += probability

    risk_driver_total = len(risk_students)
    drivers = [{
        "name": name,
        "student_count": len(ids),
        "share_pct": round(len(ids) / risk_driver_total * 100, 1) if risk_driver_total else 0.0,
    } for name, ids in driver_students.items()]
    drivers.sort(key=lambda item: (-item["student_count"], item["name"]))
    total = len(records)
    tiers = []
    for key in ("High", "Medium", "Low"):
        row = tier_rows[key]
        count = row["student_count"]
        tiers.append({
            "tier": row["tier"], "outcome": row["outcome"],
            "student_count": count,
            "share_pct": round(count / total * 100, 1) if total else 0.0,
            "average_dropout_probability": round(row["probability_sum"] / count, 4) if count else 0.0,
        })
    subgroups = []
    for bucket in subgroup_counts.values():
        count = bucket["total"]
        subgroups.append({
            key: value for key, value in bucket.items() if key != "probability_sum"
        } | {
            "high_rate_pct": round(bucket["high_count"] / count * 100, 1) if count else 0.0,
            "average_dropout_probability": round(bucket["probability_sum"] / count, 4) if count else 0.0,
        })
    return {
        "cohort": {
            "total_students": total,
            "high_medium_students": risk_driver_total,
            "average_dropout_probability": round(sum(float(r.get("dropout_probability") or 0.0) for r in records) / total, 4) if total else 0.0,
        },
        "risk_drivers": drivers[:10],
        "risk_tiers": tiers,
        "subgroups": sorted(subgroups, key=lambda item: (item["dimension"], item["subgroup"])),
    }


@prediction_router.get("/api/model-insights")
def model_insights(
    prediction_mode: Optional[str] = Query(default=None),
    horizon: Optional[str] = Query(default=None),
    conn=Depends(get_db),
):
    mode = ml_engine.normalize_prediction_mode(prediction_mode or horizon or "enrol")
    records = fetch_all(conn, """
        SELECT id, prediction_mode, predicted_outcome, dropout_probability,
               risk_tier, top_driver, driver_contributions, demographic_group,
               attendance, scholarship_holder, input_features
        FROM prediction_records WHERE prediction_mode = ?
    """, (mode,))
    model = _model_artifact_metadata(mode)
    trained_model_available = _trained_model_available()
    return {
        "prediction_mode": mode,
        "verified": model["verified"],
        "artifact_found": model["artifact_found"],
        "trained_model_available": trained_model_available,
        "model_name": model["model_name"],
        "verification_message": model["verification_message"],
        "validation_metrics": model["validation_metrics"],
        "model_configuration": {
            "algorithm": ml_engine.MODEL_METADATA.get("model_class", "RandomForestClassifier") if ml_engine.MODEL_VERIFIED else None,
            "n_estimators": int(ml_engine.MODEL_ARTIFACT["model"].n_estimators) if ml_engine.MODEL_VERIFIED else None,
            "criterion": ml_engine.MODEL_ARTIFACT["model"].criterion if ml_engine.MODEL_VERIFIED else None,
            "max_features": ml_engine.MODEL_ARTIFACT["model"].max_features if ml_engine.MODEL_VERIFIED else None,
            "framework_version": ml_engine.MODEL_METADATA.get("scikit_learn_version") if ml_engine.MODEL_VERIFIED else None,
            "input_feature_count": len(ml_engine.MODEL_FEATURE_COLUMNS) if ml_engine.MODEL_VERIFIED else 0,
            "target_classes": ml_engine.MODEL_METADATA.get("classes", []) if ml_engine.MODEL_VERIFIED else [],
            "validation_benchmark": {
                key: ml_engine.MODEL_METADATA.get("metrics_by_horizon", {}).get("sem2", {}).get(key)
                for key in ("accuracy", "macro_f1", "weighted_f1")
            },
        },
        "feature_importances": model["feature_importances"],
        "rule_weights": [],
        "active_rule_weights": [],
        "notice": "Descriptive model signals and subgroup rates are not causal effects or fairness certification. Treat outputs as decision support; verify circumstances with students.",
        **_cohort_insights(records),
    }


@prediction_router.get("/model/metrics")
def model_metrics(prediction_mode: str = Query(default="enrol")):
    return ml_engine.get_model_metrics(prediction_mode=prediction_mode)


@prediction_router.get("/api/v1/model/evaluation")
def model_evaluation(prediction_mode: str = Query(default="enrol")):
    try:
        metrics = ml_engine.get_model_metrics(prediction_mode=prediction_mode)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    return {
        "verified": True,
        "verificationStatus": "verified",
        "verificationMessage": f"Loaded the trained 300-tree model from {ml_engine.MODEL_PATH}.",
        "modelName": metrics["model_name"],
        "dataset": {"name": metrics["dataset_name"], "nTest": metrics["n_test"]},
        "evaluatedAt": ml_engine.MODEL_ARTIFACT.get("created_at"),
        "metrics": {
            "dropout": {"precision": metrics["dropout_precision"], "recall": metrics["dropout_recall"], "f1": metrics["dropout_f1"]},
            "macroF1": metrics["macro_f1"],
            "weightedF1": metrics["weighted_f1"],
            "accuracy": metrics["accuracy"],
        },
        "confusionMatrix": {"labels": metrics["confusion_matrix"]["labels"], "matrix": metrics["confusion_matrix"]["matrix"]},
        "featureImportances": metrics["feature_importances"],
    }


@prediction_router.get("/model/schema")
def model_input_schema():
    return {
        "verified_for_saved_model": ml_engine.MODEL_VERIFIED,
        "engine": "RandomForestClassifier" if ml_engine.MODEL_VERIFIED else "unavailable",
        "prediction_modes": ["enrol", "sem1", "sem2"],
        "fields": ml_engine.MODEL_FEATURE_COLUMNS,
        "note": f"Feature order is loaded from {ml_engine.MODEL_PATH}.",
    }


@prediction_router.post("/predict")
def predict_single(raw: Dict[str, Any] = Body(...), connection=Depends(get_db)):
    if not _trained_model_available():
        raise HTTPException(
            status_code=503,
            detail=f"Prediction unavailable: trained model could not be loaded ({ml_engine.MODEL_LOAD_ERROR or 'artifact not found'}).",
        )
    if not isinstance(raw, dict):
        raise HTTPException(status_code=400, detail="Request JSON body is required.")

    mode = ml_engine.normalize_prediction_mode(raw.get("prediction_mode", "enrol"))
    features = ml_engine.normalize_row_features(raw, default_student_id="STU-1042", prediction_mode=mode)
    result = ml_engine.predict_student(features, prediction_mode=mode)
    result["input_features"] = features
    try:
        record_id = insert_prediction_record(connection, result, student_email=raw.get("student_email"))
        connection.commit()
        saved = fetch_one(connection, "SELECT * FROM prediction_records WHERE id = ?", (record_id,))
    except Exception as exc:
        connection.rollback()
        logger.error("Failed to persist prediction record: %s", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Database persistence error.")
    return serialize_record(saved)


@prediction_router.post("/predict/batch")
async def predict_batch(
    file: UploadFile = File(...),
    prediction_mode: str = Form(default="enrol"),
    connection=Depends(get_db),
):
    if not _trained_model_available():
        raise HTTPException(
            status_code=503,
            detail=f"Prediction unavailable: trained model could not be loaded ({ml_engine.MODEL_LOAD_ERROR or 'artifact not found'}).",
        )
    mode = ml_engine.normalize_prediction_mode(prediction_mode)
    try:
        raw_bytes = await file.read()
        rows = parse_cohort_upload(file.filename or "", raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    batch_id = f"BATCH-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"
    high_count = med_count = low_count = 0
    record_ids = []
    try:
        for index, row in enumerate(rows, start=1):
            row_mode = ml_engine.normalize_prediction_mode(row.get("prediction_mode") or mode)
            features = ml_engine.normalize_row_features(row, default_student_id=f"STU-{1000 + index}", prediction_mode=row_mode)
            result = ml_engine.predict_student(features, prediction_mode=row_mode)
            result["input_features"] = features
            high_count += result["risk_tier"] == "High"
            med_count += result["risk_tier"] == "Medium"
            low_count += result["risk_tier"] == "Low"
            email = row.get("student_email") or row.get("Student email") or row.get("Email")
            record_ids.append(insert_prediction_record(connection, result, batch_id=batch_id, student_email=email))
        connection.commit()
        placeholders = ", ".join("?" for _ in record_ids)
        saved_rows = fetch_all(connection, f"SELECT * FROM prediction_records WHERE id IN ({placeholders}) ORDER BY id", tuple(record_ids))
    except Exception as exc:
        connection.rollback()
        logger.error("Failed to commit SQL batch: %s", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Database batch insert failure.")

    results = [serialize_record(record) for record in saved_rows]
    results.sort(key=lambda item: (item["dropout_probability"], item["urgency_level"], item["priority_score"]), reverse=True)
    return {
        "batch_id": batch_id,
        "total_processed": len(results),
        "high_risk_count": high_count,
        "medium_risk_count": med_count,
        "low_risk_count": low_count,
        "results": results,
    }