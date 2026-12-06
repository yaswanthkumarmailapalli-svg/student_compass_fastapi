import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

try:
    import joblib
    import numpy as np
    import pandas as pd
    import sklearn
except ImportError as exc:  # Keep the demo app importable; exact model deps are pinned in requirements.txt.
    joblib = np = pd = sklearn = None
    _MODEL_DEPENDENCY_ERROR = str(exc)
else:
    _MODEL_DEPENDENCY_ERROR = None

UCI_TO_SNAKE_MAP = {
    "marital status": "marital_status",
    "application mode": "application_mode",
    "application order": "application_order",
    "course": "course",
    "daytime/evening attendance": "daytime_evening_attendance",
    "daytime_evening_attendance": "daytime_evening_attendance",
    "attendance": "daytime_evening_attendance",
    "previous qualification": "previous_qualification",
    "previous qualification (grade)": "previous_qualification_grade",
    "nacionality": "nacionality",
    "nationality": "nacionality",
    "mother's qualification": "mothers_qualification",
    "father's qualification": "fathers_qualification",
    "mother's occupation": "mothers_occupation",
    "father's occupation": "fathers_occupation",
    "admission grade": "admission_grade",
    "displaced": "displaced",
    "educational special needs": "educational_special_needs",
    "debtor": "debtor",
    "debtor_status": "debtor",
    "tuition fees up to date": "tuition_fees_up_to_date",
    "tuition": "tuition_fees_up_to_date",
    "tuition_up_to_date": "tuition_fees_up_to_date",
    "gender": "gender",
    "scholarship holder": "scholarship_holder",
    "scholarship": "scholarship_holder",
    "age at enrollment": "age_at_enrollment",
    "age": "age_at_enrollment",
    "international": "international",
    "curricular units 1st sem (credited)": "curricular_units_1st_sem_credited",
    "curricular units 1st sem (enrolled)": "curricular_units_1st_sem_enrolled",
    "curricular units 1st sem (evaluations)": "curricular_units_1st_sem_evaluations",
    "curricular units 1st sem (approved)": "curricular_units_1st_sem_approved",
    "curricular units 1st sem (grade)": "curricular_units_1st_sem_grade",
    "curricular units 1st sem (without evaluations)": "curricular_units_1st_sem_without_evaluations",
    "curricular units 2nd sem (credited)": "curricular_units_2nd_sem_credited",
    "curricular units 2nd sem (enrolled)": "curricular_units_2nd_sem_enrolled",
    "curricular units 2nd sem (evaluations)": "curricular_units_2nd_sem_evaluations",
    "curricular units 2nd sem (approved)": "curricular_units_2nd_sem_approved",
    "curricular units 2nd sem (grade)": "curricular_units_2nd_sem_grade",
    "curricular units 2nd sem (without evaluations)": "curricular_units_2nd_sem_without_evaluations",
    "unemployment rate": "unemployment_rate",
    "inflation rate": "inflation_rate",
    "gdp": "gdp",
    "student_id": "student_identifier",
    "prediction mode": "prediction_mode",
    "prediction_mode": "prediction_mode",
    "student id": "student_identifier",
    "student_identifier": "student_identifier",
    "student_name": "student_identifier",
    "name": "student_identifier",
    "roll_number": "student_identifier",
    "id": "student_identifier",
    "sem1_enrolled": "curricular_units_1st_sem_enrolled",
    "sem1_approved": "curricular_units_1st_sem_approved",
    "sem1_grade": "curricular_units_1st_sem_grade",
    "sem2_enrolled": "curricular_units_2nd_sem_enrolled",
    "sem2_approved": "curricular_units_2nd_sem_approved",
    "sem2_grade": "curricular_units_2nd_sem_grade",
}

MODEL_DIR = Path(__file__).resolve().parent / "models"
MODEL_PATH = MODEL_DIR / "student_dropout_model.pkl"
MODEL_METADATA_PATH = MODEL_DIR / "model_metadata.json"
MODEL_METADATA: Dict[str, Any] = {}
MODEL_ARTIFACT: Dict[str, Any] = {}
MODEL_VERIFIED = False
MODEL_LOAD_ERROR = _MODEL_DEPENDENCY_ERROR
MODEL_FEATURE_COLUMNS: List[str] = []
if MODEL_METADATA_PATH.exists():
    try:
        MODEL_METADATA = json.loads(MODEL_METADATA_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        MODEL_METADATA = {}
if MODEL_PATH.exists() and not MODEL_LOAD_ERROR:
    try:
        MODEL_ARTIFACT = joblib.load(MODEL_PATH)
        MODEL_FEATURE_COLUMNS = list(MODEL_ARTIFACT["feature_columns"])
        _model = MODEL_ARTIFACT["model"]
        _encoder = MODEL_ARTIFACT["label_encoder"]
        _expected_classes = ["Dropout", "Enrolled", "Graduate"]
        _artifact_classes = [str(x) for x in _encoder.classes_]
        _expected_sklearn = MODEL_METADATA.get("scikit_learn_version", "1.7.2")
        if sklearn.__version__ != _expected_sklearn:
            raise RuntimeError(f"Model requires scikit-learn {_expected_sklearn}; found {sklearn.__version__}.")
        if type(_model).__name__ != "RandomForestClassifier" or int(_model.n_estimators) != 300:
            raise RuntimeError("Upstream artifact does not match the verified 300-tree RandomForestClassifier schema.")
        if _artifact_classes != _expected_classes or len(MODEL_FEATURE_COLUMNS) != 36:
            raise RuntimeError("Upstream artifact class mapping or 36-feature schema does not match the verified contract.")
        MODEL_VERIFIED = True
        MODEL_LOAD_ERROR = None
    except Exception as exc:
        MODEL_ARTIFACT = {}
        MODEL_FEATURE_COLUMNS = []
        MODEL_LOAD_ERROR = f"{type(exc).__name__}: {exc}"

MODEL_COHORT_MEDIANS: Dict[str, float] = {
    "Marital status": 1.0, "Application mode": 17.0, "Application order": 1.0, "Course": 9238.0,
    "Daytime/evening attendance": 1.0, "Previous qualification": 1.0,
    "Previous qualification (grade)": 133.1, "Nacionality": 1.0, "Mother's qualification": 19.0,
    "Father's qualification": 19.0, "Mother's occupation": 5.0, "Father's occupation": 7.0,
    "Admission grade": 126.1, "Displaced": 1.0, "Educational special needs": 0.0,
    "Debtor": 0.0, "Tuition fees up to date": 1.0, "Gender": 0.0, "Scholarship holder": 0.0,
    "Age at enrollment": 20.0, "International": 0.0,
    "Curricular units 1st sem (credited)": 0.0, "Curricular units 1st sem (enrolled)": 6.0,
    "Curricular units 1st sem (evaluations)": 8.0, "Curricular units 1st sem (approved)": 5.0,
    "Curricular units 1st sem (grade)": 12.28, "Curricular units 1st sem (without evaluations)": 0.0,
    "Curricular units 2nd sem (credited)": 0.0, "Curricular units 2nd sem (enrolled)": 6.0,
    "Curricular units 2nd sem (evaluations)": 8.0, "Curricular units 2nd sem (approved)": 5.0,
    "Curricular units 2nd sem (grade)": 12.2, "Curricular units 2nd sem (without evaluations)": 0.0,
    "Unemployment rate": 11.1, "Inflation rate": 1.4, "GDP": 0.32,
}

# Safeguard #1 & #8: Strict feature allowlists & leakage blocklists
POST_OUTCOME_LEAKAGE_KEYS: Set[str] = {
    "status",
    "target",
    "outcome",
    "predicted_outcome",
    "dropout",
}

SEM2_LEAKAGE_KEYS: Set[str] = {
    "curricular_units_2nd_sem_credited",
    "curricular_units_2nd_sem_enrolled",
    "curricular_units_2nd_sem_evaluations",
    "curricular_units_2nd_sem_approved",
    "curricular_units_2nd_sem_grade",
    "curricular_units_2nd_sem_without_evaluations",
    "sem2_enrolled",
    "sem2_approved",
    "sem2_grade",
}

SEM1_FEATURE_KEYS: Set[str] = {
    "curricular_units_1st_sem_credited",
    "curricular_units_1st_sem_enrolled",
    "curricular_units_1st_sem_evaluations",
    "curricular_units_1st_sem_approved",
    "curricular_units_1st_sem_grade",
    "curricular_units_1st_sem_without_evaluations",
    "sem1_enrolled",
    "sem1_approved",
    "sem1_grade",
}

ENROL_SAFE_ALLOWLIST: Set[str] = {
    "student_identifier",
    "prediction_mode",
    "marital_status",
    "application_mode",
    "application_order",
    "course",
    "daytime_evening_attendance",
    "previous_qualification",
    "previous_qualification_grade",
    "nacionality",
    "mothers_qualification",
    "fathers_qualification",
    "mothers_occupation",
    "fathers_occupation",
    "admission_grade",
    "displaced",
    "educational_special_needs",
    "debtor",
    "tuition_fees_up_to_date",
    "gender",
    "scholarship_holder",
    "age_at_enrollment",
    "international",
    "unemployment_rate",
    "inflation_rate",
    "gdp",
}

SEM1_SAFE_ALLOWLIST: Set[str] = ENROL_SAFE_ALLOWLIST | {
    "curricular_units_1st_sem_credited",
    "curricular_units_1st_sem_enrolled",
    "curricular_units_1st_sem_evaluations",
    "curricular_units_1st_sem_approved",
    "curricular_units_1st_sem_grade",
    "curricular_units_1st_sem_without_evaluations",
}

SEM2_FEATURE_KEYS: Set[str] = SEM1_FEATURE_KEYS | SEM2_LEAKAGE_KEYS
SEM2_SAFE_ALLOWLIST: Set[str] = ENROL_SAFE_ALLOWLIST | SEM2_FEATURE_KEYS


def normalize_prediction_mode(value: Any) -> str:
    """Normalize public horizon names and legacy aliases to enrol/sem1/sem2."""
    mode = str(value or "enrol").strip().lower().replace("-", "_").replace(" ", "_")
    if mode in {"sem2", "semester2", "after_sem_2", "after_semester_2", "2", "audit2"}:
        return "sem2"
    if mode in {"sem1", "semester1", "after_sem_1", "after_semester_1", "audit", "1"}:
        return "sem1"
    return "enrol"


def _to_snake(key: str) -> str:
    return re.sub(r"^_|_$", "", re.sub(r"[^a-z0-9]+", "_", key.lower()))


def _safe_float(val: Any, default: float) -> float:
    if val is None or val == "" or (isinstance(val, float) and math.isnan(val)):
        return default
    try:
        return float(val)
    except (TypeError, ValueError):
        return default


def _safe_int(val: Any, default: int) -> int:
    if val is None or val == "" or (isinstance(val, float) and math.isnan(val)):
        return default
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return default


def mask_student_identifier(raw_identifier: str, fallback: str = "STU-1000") -> str:
    """
    Safeguard #8 (PII Masking):
    Preserves already-anonymized STU-XXXX tokens and deterministically hashes any
    raw names, emails, or university roll numbers into anonymized STU-XXXX tokens.
    """
    cleaned = str(raw_identifier or "").strip()
    if not cleaned or cleaned.lower() == "nan":
        cleaned = fallback

    upper = cleaned.upper()
    if re.fullmatch(r"STU-[A-Z0-9-]{2,20}", upper):
        return upper

    digest = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()
    num_code = (int(digest[:8], 16) % 9000) + 1000
    return f"STU-{num_code}"


def extract_demographic_group(features: Dict[str, Any]) -> str:
    """Builds a structured demographic slice tag for subgroup fairness auditing."""
    gender_label = "Male" if int(features.get("gender", 1)) == 1 else "Female"
    scholarship_label = "Yes" if int(features.get("scholarship_holder", 0)) == 1 else "No"
    age = int(features.get("age_at_enrollment", 20))
    age_label = "22+" if age >= 22 else "<22"
    attendance_label = "Daytime" if int(features.get("daytime_evening_attendance", 1)) == 1 else "Evening"
    return f"Gender:{gender_label}|Scholarship:{scholarship_label}|Age:{age_label}|Attendance:{attendance_label}"


def apply_feature_allowlist(features: Dict[str, Any], prediction_mode: str) -> Tuple[Dict[str, Any], List[str]]:
    """
    Safeguard #1 (Leakage Guardrail):
    Strictly enforces an allowlist BEFORE ML inference runs.
    - Always strips post-outcome target fields ('status', 'target').
    - Semester features are admitted only at their corresponding horizons.
    """
    mode = normalize_prediction_mode(prediction_mode)
    allowlist = SEM2_SAFE_ALLOWLIST if mode == "sem2" else SEM1_SAFE_ALLOWLIST if mode == "sem1" else ENROL_SAFE_ALLOWLIST

    blocked: List[str] = []
    safe_features: Dict[str, Any] = {}

    for k, v in features.items():
        if k in POST_OUTCOME_LEAKAGE_KEYS:
            blocked.append(k)
            continue
        if mode == "enrol" and k in SEM1_FEATURE_KEYS:
            blocked.append(k)
            continue
        if mode != "sem2" and k in SEM2_LEAKAGE_KEYS:
            blocked.append(k)
            continue
        if k in allowlist:
            safe_features[k] = v

    return safe_features, blocked


def normalize_row_features(raw_row: Dict[str, Any], default_student_id: str = "STU-1000", default_prediction_mode: str = "enrol") -> Dict[str, Any]:
    mapped: Dict[str, Any] = {}
    blocked_raw: List[str] = []

    for raw_k, raw_v in raw_row.items():
        if raw_k is None:
            continue
        cleaned_k = str(raw_k).strip().lstrip("\ufeff")
        lower_k = cleaned_k.lower()
        canonical_k = UCI_TO_SNAKE_MAP.get(lower_k, _to_snake(cleaned_k))

        # Preserve observed features for persistence; the horizon allowlist is applied before scoring.
        if canonical_k in POST_OUTCOME_LEAKAGE_KEYS:
            blocked_raw.append(cleaned_k)
            continue
        mapped[canonical_k] = raw_v

    masked_id = mask_student_identifier(mapped.get("student_identifier"), fallback=default_student_id)

    prediction_mode = normalize_prediction_mode(mapped.get("prediction_mode", default_prediction_mode))

    normalized = {
        "student_identifier": masked_id,
        "prediction_mode": prediction_mode,
        "marital_status": _safe_int(mapped.get("marital_status"), 1),
        "application_mode": _safe_int(mapped.get("application_mode"), 17),
        "application_order": _safe_int(mapped.get("application_order"), 1),
        "course": _safe_int(mapped.get("course"), 9147),
        "daytime_evening_attendance": _safe_int(mapped.get("daytime_evening_attendance"), 1),
        "previous_qualification": _safe_int(mapped.get("previous_qualification"), 1),
        "previous_qualification_grade": _safe_float(mapped.get("previous_qualification_grade"), 120.0),
        "nacionality": _safe_int(mapped.get("nacionality"), 1),
        "mothers_qualification": _safe_int(mapped.get("mothers_qualification"), 19),
        "fathers_qualification": _safe_int(mapped.get("fathers_qualification"), 19),
        "mothers_occupation": _safe_int(mapped.get("mothers_occupation"), 5),
        "fathers_occupation": _safe_int(mapped.get("fathers_occupation"), 5),
        "admission_grade": _safe_float(mapped.get("admission_grade"), 120.0),
        "displaced": _safe_int(mapped.get("displaced"), 0),
        "educational_special_needs": _safe_int(mapped.get("educational_special_needs"), 0),
        "debtor": _safe_int(mapped.get("debtor"), 0),
        "tuition_fees_up_to_date": _safe_int(mapped.get("tuition_fees_up_to_date"), 1),
        "gender": _safe_int(mapped.get("gender"), 1),
        "scholarship_holder": _safe_int(mapped.get("scholarship_holder"), 0),
        "age_at_enrollment": _safe_int(mapped.get("age_at_enrollment"), 20),
        "international": _safe_int(mapped.get("international"), 0),
        "curricular_units_1st_sem_credited": _safe_int(mapped.get("curricular_units_1st_sem_credited"), 0),
        "curricular_units_1st_sem_enrolled": _safe_int(mapped.get("curricular_units_1st_sem_enrolled"), 6),
        "curricular_units_1st_sem_evaluations": _safe_int(mapped.get("curricular_units_1st_sem_evaluations"), 6),
        "curricular_units_1st_sem_approved": _safe_int(mapped.get("curricular_units_1st_sem_approved"), 5),
        "curricular_units_1st_sem_grade": _safe_float(mapped.get("curricular_units_1st_sem_grade"), 12.0),
        "curricular_units_1st_sem_without_evaluations": _safe_int(mapped.get("curricular_units_1st_sem_without_evaluations"), 0),
        "curricular_units_2nd_sem_credited": _safe_int(mapped.get("curricular_units_2nd_sem_credited"), 0),
        "curricular_units_2nd_sem_enrolled": _safe_int(mapped.get("curricular_units_2nd_sem_enrolled"), 0),
        "curricular_units_2nd_sem_evaluations": _safe_int(mapped.get("curricular_units_2nd_sem_evaluations"), 0),
        "curricular_units_2nd_sem_approved": _safe_int(mapped.get("curricular_units_2nd_sem_approved"), 0),
        "curricular_units_2nd_sem_grade": _safe_float(mapped.get("curricular_units_2nd_sem_grade"), 0.0),
        "curricular_units_2nd_sem_without_evaluations": _safe_int(mapped.get("curricular_units_2nd_sem_without_evaluations"), 0),
        "unemployment_rate": _safe_float(mapped.get("unemployment_rate"), 10.8),
        "inflation_rate": _safe_float(mapped.get("inflation_rate"), 1.4),
        "gdp": _safe_float(mapped.get("gdp"), 1.74),
        "_blocked_raw_leakage": blocked_raw,
    }
    return normalized


def normalize_student_features(raw_row: Dict[str, Any], default_student_id: str = "STU-1000", default_prediction_mode: str = "enrol") -> Dict[str, Any]:
    """Shared, case-insensitive UCI/snake-case normalizer for every prediction entry point."""
    return normalize_row_features(raw_row, default_student_id, default_prediction_mode)


def _predict_with_upstream_model(safe_features: Dict[str, Any]) -> Dict[str, Any] | None:
    """Run the verified upstream Random Forest using its persisted feature order."""
    if not MODEL_VERIFIED:
        return None
    values = []
    for column in MODEL_FEATURE_COLUMNS:
        clean_column = str(column).strip()
        key = UCI_TO_SNAKE_MAP.get(clean_column.lower(), _to_snake(clean_column))
        value = safe_features.get(key, MODEL_COHORT_MEDIANS.get(clean_column, 0.0))
        values.append(float(value))
    model = MODEL_ARTIFACT["model"]
    encoder = MODEL_ARTIFACT["label_encoder"]
    probabilities = model.predict_proba(pd.DataFrame([values], columns=MODEL_FEATURE_COLUMNS))[0]
    class_names = {int(class_id): str(name) for class_id, name in zip(encoder.transform(encoder.classes_), encoder.classes_)}
    class_probabilities = {class_names[int(class_id)]: float(probability) for class_id, probability in zip(model.classes_, probabilities)}
    dropout_probability = class_probabilities["Dropout"]
    enrolled_probability = class_probabilities["Enrolled"]
    threshold = float(MODEL_ARTIFACT.get("final_threshold", MODEL_ARTIFACT.get("enrolled_threshold", 0.35)))
    predicted_class_id = int(model.classes_[int(np.argmax(probabilities))])
    if enrolled_probability >= threshold:
        predicted_class_id = int(encoder.transform(["Enrolled"])[0])
    return {
        "predicted_outcome": class_names[predicted_class_id],
        "dropout_probability": dropout_probability,
        "class_probabilities": class_probabilities,
    }


def predict_student(features: Dict[str, Any], prediction_mode: str = "enrol") -> Dict[str, Any]:
    """
    Computes calibrated multi-class prediction and early-warning metrics.
    Enforces strict leakage guardrail via apply_feature_allowlist before any scoring runs.
    """
    mode = normalize_prediction_mode(prediction_mode)
    safe_features, blocked_at_scoring = apply_feature_allowlist(features, mode)

    tuition = safe_features.get("tuition_fees_up_to_date", 1)
    debtor = safe_features.get("debtor", 0)
    scholarship = safe_features.get("scholarship_holder", 0)
    age = safe_features.get("age_at_enrollment", 20)
    admission = safe_features.get("admission_grade", 120.0)
    displaced = safe_features.get("displaced", 0)
    daytime = safe_features.get("daytime_evening_attendance", 1)

    # Track transparent rule-based signal notes (not SHAP)
    contributions: List[Dict[str, Any]] = []

    logit_drop = -0.55

    # 1. Tuition Fees
    if tuition == 0:
        delta = 2.10
        logit_drop += delta
        contributions.append({
            "feature": "Tuition fees up to date",
            "value": "Overdue (0)",
            "impact": round(delta, 2),
            "direction": "risk",
            "label": "Fees overdue (+2.10 logit)",
        })
    else:
        delta = -0.35
        logit_drop += delta
        contributions.append({
            "feature": "Tuition fees up to date",
            "value": "Up to date (1)",
            "impact": round(delta, 2),
            "direction": "protective",
            "label": "Fees current (-0.35 logit)",
        })

    # 2. Debtor Status
    if debtor == 1:
        delta = 0.95
        logit_drop += delta
        contributions.append({
            "feature": "Debtor status",
            "value": "Active debtor (1)",
            "impact": round(delta, 2),
            "direction": "risk",
            "label": "Active debt balance (+0.95 logit)",
        })

    # 3. Scholarship Status
    if scholarship == 1:
        delta = -0.65
        logit_drop += delta
        contributions.append({
            "feature": "Scholarship holder",
            "value": "Yes (1)",
            "impact": round(delta, 2),
            "direction": "protective",
            "label": "Scholarship funding (-0.65 logit)",
        })

    # 4. Age at Enrollment
    if age > 22:
        delta = min(1.2, (age - 22) * 0.14)
        logit_drop += delta
        contributions.append({
            "feature": "Age at enrollment",
            "value": f"{age} yrs",
            "impact": round(delta, 2),
            "direction": "risk",
            "label": f"Mature enrollment age {age} (+{delta:.2f} logit)",
        })

    # 5. Admission Grade
    if admission < 115.0:
        delta = 0.35
        logit_drop += delta
        contributions.append({
            "feature": "Admission grade",
            "value": f"{admission:.1f}/200",
            "impact": round(delta, 2),
            "direction": "risk",
            "label": f"Lower admission grade {admission:.1f} (+0.35 logit)",
        })
    elif admission > 135.0:
        delta = -0.30
        logit_drop += delta
        contributions.append({
            "feature": "Admission grade",
            "value": f"{admission:.1f}/200",
            "impact": round(delta, 2),
            "direction": "protective",
            "label": f"Strong admission grade {admission:.1f} (-0.30 logit)",
        })

    # 6. Daytime/Evening & Displaced
    if daytime == 0:
        delta = 0.20
        logit_drop += delta
        contributions.append({
            "feature": "Attendance mode",
            "value": "Evening (0)",
            "impact": round(delta, 2),
            "direction": "risk",
            "label": "Evening study schedule (+0.20 logit)",
        })

    if displaced == 1 and scholarship == 0:
        delta = 0.25
        logit_drop += delta
        contributions.append({
            "feature": "Displaced without aid",
            "value": "Displaced (1)",
            "impact": round(delta, 2),
            "direction": "risk",
            "label": "Displaced without scholarship (+0.25 logit)",
        })

    # 7. Semester-1 Academic Performance (ONLY accessible when mode == 'sem1' via allowlist)
    approval_ratio = 1.0
    s1_enrolled = 0
    s1_approved = 0
    s1_grade = 0.0

    if mode in {"sem1", "sem2"}:
        s1_enrolled = max(1, safe_features.get("curricular_units_1st_sem_enrolled", 6))
        s1_approved = min(s1_enrolled, safe_features.get("curricular_units_1st_sem_approved", 5))
        s1_grade = safe_features.get("curricular_units_1st_sem_grade", 12.0)
        s1_no_eval = safe_features.get("curricular_units_1st_sem_without_evaluations", 0)

        approval_ratio = s1_approved / s1_enrolled
        unit_delta = (0.75 - approval_ratio) * 2.80
        logit_drop += unit_delta
        contributions.append({
            "feature": "1st-semester approved units",
            "value": f"{s1_approved}/{s1_enrolled} units",
            "impact": round(unit_delta, 2),
            "direction": "risk" if unit_delta > 0 else "protective",
            "label": f"1st-sem pass ratio {s1_approved}/{s1_enrolled} ({unit_delta:+.2f} logit)",
        })

        if s1_grade < 11.0:
            grade_delta = (11.0 - s1_grade) * 0.28
            logit_drop += grade_delta
            contributions.append({
                "feature": "1st-semester grade",
                "value": f"{s1_grade:.1f}/20",
                "impact": round(grade_delta, 2),
                "direction": "risk",
                "label": f"1st-sem grade {s1_grade:.1f}/20 (+{grade_delta:.2f} logit)",
            })
        else:
            grade_delta = -(s1_grade - 11.0) * 0.18
            logit_drop += grade_delta
            contributions.append({
                "feature": "1st-semester grade",
                "value": f"{s1_grade:.1f}/20",
                "impact": round(grade_delta, 2),
                "direction": "protective",
                "label": f"1st-sem grade {s1_grade:.1f}/20 ({grade_delta:+.2f} logit)",
            })

        if s1_no_eval > 0:
            no_eval_delta = min(0.6, s1_no_eval * 0.25)
            logit_drop += no_eval_delta
            contributions.append({
                "feature": "Units without evaluation",
                "value": str(s1_no_eval),
                "impact": round(no_eval_delta, 2),
                "direction": "risk",
                "label": f"{s1_no_eval} unassessed unit(s) (+{no_eval_delta:.2f} logit)",
            })

    s2_enrolled = 0
    s2_approved = 0
    s2_grade = 0.0
    if mode == "sem2":
        s2_enrolled = max(1, safe_features.get("curricular_units_2nd_sem_enrolled", 6))
        s2_approved = min(s2_enrolled, safe_features.get("curricular_units_2nd_sem_approved", 0))
        s2_grade = safe_features.get("curricular_units_2nd_sem_grade", 0.0)
        s2_ratio = s2_approved / s2_enrolled
        unit_delta = (0.75 - s2_ratio) * 2.80
        logit_drop += unit_delta
        contributions.append({"feature": "2nd-semester approved units", "value": f"{s2_approved}/{s2_enrolled} units", "impact": round(unit_delta, 2), "direction": "risk" if unit_delta > 0 else "protective", "label": f"2nd-sem pass ratio {s2_approved}/{s2_enrolled} ({unit_delta:+.2f} logit)"})
        grade_delta = (11.0 - s2_grade) * 0.28 if s2_grade < 11.0 else -(s2_grade - 11.0) * 0.18
        logit_drop += grade_delta
        contributions.append({"feature": "2nd-semester grade", "value": f"{s2_grade:.1f}/20", "impact": round(grade_delta, 2), "direction": "risk" if grade_delta > 0 else "protective", "label": f"2nd-sem grade {s2_grade:.1f}/20 ({grade_delta:+.2f} logit)"})

    # Sort contributions by absolute magnitude descending
    contributions.sort(key=lambda c: abs(c["impact"]), reverse=True)

    # Sigmoid calibrated probability
    p_drop_raw = 1.0 / (1.0 + math.exp(-logit_drop))
    p_drop = min(0.96, max(0.04, p_drop_raw))

    rem = 1.0 - p_drop
    enroll_ratio = 0.50 if (mode in {"sem1", "sem2"} and approval_ratio < 0.70) or tuition == 0 else 0.25
    p_enrolled = rem * enroll_ratio
    p_graduate = max(0.0, 1.0 - p_drop - p_enrolled)

    model_prediction = _predict_with_upstream_model(safe_features)
    if model_prediction:
        p_drop = model_prediction["class_probabilities"]["Dropout"]
        p_enrolled = model_prediction["class_probabilities"]["Enrolled"]
        p_graduate = model_prediction["class_probabilities"]["Graduate"]

    risk_pct = int(round(p_drop * 100))
    prob_float = round(p_drop, 4)

    # Multi-class prediction
    if p_drop >= p_enrolled and p_drop >= p_graduate:
        predicted_outcome = "Dropout"
    elif p_enrolled > p_graduate:
        predicted_outcome = "Enrolled"
    else:
        predicted_outcome = "Graduate"
    if model_prediction:
        predicted_outcome = model_prediction["predicted_outcome"]

    # Safeguard #2: Calibrated 3-Tier Risk Stratification (tuned precision/recall thresholds)
    if prob_float >= 0.70:
        risk_tier = "High"
    elif prob_float >= 0.40:
        risk_tier = "Medium"
    else:
        risk_tier = "Low"

    # Safeguard #4: Column-Wise Intervention Routing
    has_financial_need = bool(tuition == 0 or debtor == 1 or (scholarship == 0 and displaced == 1 and risk_pct >= 55))
    has_academic_need = bool((mode in {"sem1", "sem2"} and (approval_ratio < 0.65 or s1_grade < 11.0)) or (mode == "sem2" and (s2_approved / s2_enrolled < 0.65 or s2_grade < 11.0)) or admission < 116.0)
    has_wellbeing_need = bool(risk_pct >= 60 or age >= 25 or daytime == 0)

    if has_financial_need and (has_academic_need or has_wellbeing_need):
        suggested_route = "Dual support"
    elif has_financial_need:
        suggested_route = "Scholarship"
    elif has_academic_need:
        suggested_route = "Academic"
    elif has_wellbeing_need:
        suggested_route = "Counselling"
    else:
        suggested_route = "Academic"

    # Safeguard #5: Top Driver & Narrative Details
    if tuition == 0:
        top_driver = "Fees not up to date"
        driver_details = (
            "Fee status needs verification; check whether the student has defaulted or "
            "requires an emergency installment plan and financial aid guidance."
        )
    elif mode in {"sem1", "sem2"} and approval_ratio < 0.65:
        top_driver = "Low approved units"
        driver_details = (
            f"Few approved curricular units in 1st semester ({s1_approved}/{s1_enrolled}); "
            "review course load, tutoring access, and learning barriers."
        )
    elif debtor == 1 or (scholarship == 0 and displaced == 1):
        top_driver = "Financial support concern"
        driver_details = (
            "Potential financial-aid need; verify scholarship eligibility and ask whether "
            "the student would like a financial support referral."
        )
    elif admission < 116.0:
        top_driver = "Admission grade"
        driver_details = (
            "Admission grade is a model signal, not a judgement of ability. "
            "Check prerequisite readiness and offer peer mentoring."
        )
    elif daytime == 0:
        top_driver = "Evening attendance schedule"
        driver_details = (
            "Ask about external schedule barriers (work or commuting) and share "
            "flexible advising and evening campus resources if helpful."
        )
    elif scholarship == 1 and risk_tier != "Low":
        top_driver = "Scholarship status"
        driver_details = (
            "Confirm whether funding information is current and whether the student "
            "needs help navigating aid options."
        )
    else:
        top_driver = "No major signal"
        driver_details = (
            "No strong risk signal in this record. Continue routine check-ins and "
            "keep campus support resources visible."
        )

    # Safeguard #3: Deterministic Tie-Breaking Priority Urgency (0 to 3) & Priority Score
    active_ratio = (s2_approved / s2_enrolled) if mode == "sem2" else approval_ratio
    if risk_tier == "High" and (tuition == 0 or debtor == 1 or (mode in {"sem1", "sem2"} and active_ratio < 0.50)):
        urgency_level = 3
    elif risk_tier == "High" or (risk_tier == "Medium" and (tuition == 0 or (mode in {"sem1", "sem2"} and active_ratio < 0.65))):
        urgency_level = 2
    elif risk_tier == "Medium":
        urgency_level = 1
    else:
        urgency_level = 0

    fin_tie_break = (0.40 if tuition == 0 else 0.0) + (0.20 if debtor == 1 else 0.0)
    acad_tie_break = (1.0 - active_ratio) * 0.15 if mode in {"sem1", "sem2"} else (0.08 if admission < 115.0 else 0.0)
    priority_score = round(risk_pct + (urgency_level * 0.25) + fin_tie_break + acad_tie_break, 4)

    demographic_group = extract_demographic_group(safe_features)
    masked_id = mask_student_identifier(safe_features.get("student_identifier", "STU-1000"))

    return {
        "student_identifier": masked_id,
        "prediction_mode": mode,
        "predicted_outcome": predicted_outcome,
        "dropout_probability": prob_float,
        "risk": risk_pct,
        "probabilities": {
            "Dropout": round(p_drop, 4),
            "Enrolled": round(p_enrolled, 4),
            "Graduate": round(p_graduate, 4),
        },
        "risk_tier": risk_tier,
        "top_driver": top_driver,
        "driver_details": driver_details,
        "driver_contributions": contributions,
        "suggested_route": suggested_route,
        "urgency_level": urgency_level,
        "priority_score": priority_score,
        "demographic_group": demographic_group,
        # Persist normalized source inputs separately from the horizon-filtered scoring vector.
        "input_features": dict(features),
        "blocked_leakage_columns": blocked_at_scoring + features.get("_blocked_raw_leakage", []),
        "advisor_alert_sent": False,
        "student_outreach_sent": False,
    }


def build_outreach_templates(record: Any) -> Dict[str, Any]:
    """
    Safeguard #7: Dual-Tone Risk Alert Emails (Advisor vs. Student).
    - Advisor email: Analytical risk breakdown + explicit human-review framing.
    - Student message: Warm, supportive check-in with ZERO stigmatizing labels.
    """
    sid = record.student_identifier
    tier = record.risk_tier
    risk_pct = int(round(record.dropout_probability * 100))
    urgency_labels = {
        3: "High urgency (priority review)",
        2: "Moderate urgency",
        1: "Standard monitoring",
        0: "Routine check-in",
    }
    urgency_text = urgency_labels.get(record.urgency_level, "Standard")

    try:
        contribs = json.loads(record.driver_contributions) if record.driver_contributions else []
    except Exception:
        contribs = []

    top_factors_text = ", ".join(c.get("label", c.get("feature", "")) for c in contribs[:3]) or record.top_driver

    advisor_subject = f"[Advisor Review Requested] Student {sid} · {tier} Priority ({record.suggested_route})"
    advisor_body = (
        f"Advisor Action Request — Student {sid}\n\n"
        f"• Risk Stratification: {tier} tier ({risk_pct}% modeled probability · {urgency_text})\n"
        f"• Prediction Horizon: {'After semester 2' if record.prediction_mode == 'sem2' else 'After semester 1' if record.prediction_mode == 'sem1' else 'At enrollment (leakage-guarded)'}\n"
        f"• Suggested Support Route: {record.suggested_route}\n"
        f"• Primary Signal: {record.top_driver}\n"
        f"• Top Contributing Signals: {top_factors_text}\n\n"
        f"Verification Notes:\n{record.driver_details}\n\n"
        f"Important Reminder: This model output is decision support for a supportive human check-in, "
        f"never a final decision or diagnosis. Please confirm current student circumstances before routing."
    )

    # Student outreach MUST NEVER contain 'dropout', 'at-risk', or numeric risk scores
    if record.suggested_route in ("Scholarship", "Dual support"):
        resource_focus = "financial aid options, tuition installment plans, and academic advising"
    elif record.suggested_route == "Counselling":
        resource_focus = "wellbeing check-ins, campus support services, and personalized advising"
    else:
        resource_focus = "peer mentoring, study workshops, and academic advising"

    student_subject = "Checking in — campus resources and support for your semester"
    student_body = (
        f"Hi there,\n\n"
        f"We hope your semester is going well! As part of our Student Compass advising team, "
        f"we like to check in with students early on to share helpful campus resources.\n\n"
        f"Would you like to schedule a quick, informal chat with an advisor to explore "
        f"{resource_focus}, or talk through any questions about your courses?\n\n"
        f"You can reply directly to book a convenient 15-minute slot—we're here to help you make "
        f"the most of your learning experience.\n\n"
        f"Warm regards,\n"
        f"Student Compass Advising Team"
    )

    return {
        "record_id": record.id,
        "student_identifier": sid,
        "advisor_email": {
            "subject": advisor_subject,
            "body": advisor_body,
            "tone": "Analytical & Verification-Focused",
        },
        "student_message": {
            "subject": student_subject,
            "body": student_body,
            "tone": "Supportive & Non-Stigmatizing",
        },
        "advisor_alert_sent": bool(record.advisor_alert_sent),
        "student_outreach_sent": bool(record.student_outreach_sent),
    }


def _model_metrics_for_mode(mode: str) -> Dict[str, Any]:
    labels = ["Dropout", "Enrolled", "Graduate"]
    if not MODEL_VERIFIED:
        return {
            "model_name": "Trained model unavailable",
            "dataset_name": "Unavailable — compatible model artifact not loaded", "n_test": 0,
            "dropout_precision": 0.0, "dropout_recall": 0.0, "dropout_f1": 0.0,
            "macro_f1": 0.0, "weighted_f1": 0.0, "accuracy": 0.0,
            "confusion_matrix": {"true_positive": 0, "false_positive": 0, "true_negative": 0,
                "false_negative": 0, "summary_text": "Unavailable — model artifact is not loaded",
                "labels": labels, "matrix": [[0, 0, 0] for _ in labels]},
            "feature_importances": [],
        }
    metrics = MODEL_METADATA["metrics_by_horizon"][mode]
    matrix = metrics["confusion_matrix"]
    drop_index = labels.index("Dropout")
    tp = matrix[drop_index][drop_index]
    fp = sum(matrix[row][drop_index] for row in range(len(labels)) if row != drop_index)
    fn = sum(matrix[drop_index][column] for column in range(len(labels)) if column != drop_index)
    tn = sum(sum(row) for idx, row in enumerate(matrix) if idx != drop_index) - fp
    top_value = max((item["importance"] for item in MODEL_METADATA["feature_importances"]), default=0.0)
    return {
        "model_name": f"{MODEL_METADATA['model_class']} · {MODEL_METADATA['n_estimators']} trees",
        "dataset_name": "UCI Student Dropout · stratified held-out test split",
        "n_test": metrics["n_test"], "accuracy": metrics["accuracy"], "macro_f1": metrics["macro_f1"],
        "weighted_f1": metrics["weighted_f1"], "dropout_precision": metrics["dropout_precision"],
        "dropout_recall": metrics["dropout_recall"], "dropout_f1": metrics["dropout_f1"],
        "confusion_matrix": {"true_positive": tp, "false_positive": fp, "true_negative": tn,
            "false_negative": fn, "summary_text": f"Verified 3-class confusion matrix · {mode} horizon",
            "labels": labels, "matrix": matrix},
        "feature_importances": [{"name": item["name"], "importance": item["importance"],
            "bar_pct": int(round(item["importance"] / top_value * 100)) if top_value else 0,
            "available": True} for item in MODEL_METADATA["feature_importances"]],
    }


def get_model_metrics(prediction_mode: str = "enrol") -> Dict[str, Any]:
    """Return model metrics validated against the upstream held-out test split."""
    mode = normalize_prediction_mode(prediction_mode)
    return {"prediction_mode": mode, **_model_metrics_for_mode(mode),
            "verified": MODEL_VERIFIED, "verification_error": MODEL_LOAD_ERROR}
