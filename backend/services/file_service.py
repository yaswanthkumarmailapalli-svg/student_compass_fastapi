import csv
import io
from pathlib import Path


def parse_cohort_upload(filename: str, content: bytes) -> list[dict]:
    suffix = Path(filename or "").suffix.lower()
    if suffix == ".xlsx":
        import pandas as pd

        frame = pd.read_excel(io.BytesIO(content), dtype=object)
        frame = frame.where(pd.notna(frame), None)
        rows = frame.to_dict(orient="records")
        if not frame.columns.tolist():
            raise ValueError("Spreadsheet header row is empty or invalid.")
        if not rows:
            raise ValueError("Spreadsheet contains no student data rows.")
        return rows
    if suffix not in {".csv", ".txt"}:
        raise ValueError("Upload a CSV, TXT, or XLSX file.")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV must use UTF-8 encoding.") from exc
    try:
        dialect = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    if not reader.fieldnames:
        raise ValueError("CSV header row is empty or invalid.")
    rows = list(reader)
    if not rows:
        raise ValueError("CSV contains no student data rows.")
    return rows
