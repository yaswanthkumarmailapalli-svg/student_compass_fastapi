import re
from typing import Dict, List
from fastapi import APIRouter, Depends, Query
from ai import ml_engine
from database.db import fetch_all, get_db

governance_router = APIRouter(tags=["Governance & Fairness"])


@governance_router.get("/governance/audit")
def governance_audit(prediction_mode: str = Query(default="enrol"), conn=Depends(get_db)):
    mode = ml_engine.normalize_prediction_mode(prediction_mode)
    records = fetch_all(conn, "SELECT * FROM prediction_records WHERE prediction_mode = ?", (mode,))
    total = len(records)
    masked_count = sum(1 for r in records if re.fullmatch(r"STU-[A-Z0-9-]{2,20}", (r["student_identifier"] or "").upper()))
    masked_pct = round(masked_count / total * 100.0, 1) if total else 100.0
    assigned_count = sum(1 for r in records if r["support_assigned"] and r["assigned_at"] is not None)
    outreach_count = sum(1 for r in records if (r["advisor_alert_sent"] or r["student_outreach_sent"]) and r["outreach_at"] is not None)

    buckets: Dict[tuple, Dict[str, int]] = {}
    for record in records:
        parts = [part.strip() for part in (record["demographic_group"] or "").split("|") if ":" in part]
        for part in parts:
            dimension, value = part.split(":", 1)
            key = (dimension, value)
            bucket = buckets.setdefault(key, {"total": 0, "high": 0, "medium": 0, "low": 0})
            bucket["total"] += 1
            bucket["high" if record["risk_tier"] == "High" else "medium" if record["risk_tier"] == "Medium" else "low"] += 1

    subgroup_rows = []
    high_rates_by_dim: Dict[str, List[float]] = {}
    for (dimension, subgroup), counts in sorted(buckets.items()):
        count = counts["total"]
        rate = round(counts["high"] / count * 100.0, 1) if count else 0.0
        subgroup_rows.append({
            "dimension": dimension,
            "subgroup": subgroup,
            "total": count,
            "high_count": counts["high"],
            "medium_count": counts["medium"],
            "low_count": counts["low"],
            "high_rate_pct": rate,
        })
        if count:
            high_rates_by_dim.setdefault(dimension, []).append(rate)

    disparity = max((round(max(rates) - min(rates), 1) for rates in high_rates_by_dim.values() if len(rates) >= 2), default=0.0)
    excluded = ["Status / Target"]
    if mode != "sem2":
        excluded.append("2nd-semester grades & approvals")
    if mode == "enrol":
        excluded.append("1st-semester academic units & grades (Enrol mode)")

    return {
        "total_records": total,
        "pii_masking_enforced": True,
        "masked_identifiers_pct": masked_pct,
        "leakage_guardrail_enforced": True,
        "prediction_mode": mode,
        "excluded_fields": excluded,
        "assigned_audit_count": assigned_count,
        "outreach_audit_count": outreach_count,
        "fairness_disparity_pct": disparity,
        "fairness_status": "Monitoring only — not a fairness certification",
        "subgroup_metrics": subgroup_rows,
    }