"""MySQL-only DB-API helpers for Student Compass (FastAPI)."""
from urllib.parse import unquote, urlparse

import pymysql
from pymysql.cursors import DictCursor
from config import Config


class SQLConnection:
    def __init__(self, connection):
        self.connection = connection

    def execute(self, sql, params=()):
        cursor = self.connection.cursor()
        cursor.execute(sql.replace("?", "%s"), params)
        return cursor

    def executemany(self, sql, rows):
        cursor = self.connection.cursor()
        cursor.executemany(sql.replace("?", "%s"), rows)
        return cursor

    def commit(self):
        self.connection.commit()

    def rollback(self):
        self.connection.rollback()

    def close(self):
        self.connection.close()


def connect():
    parsed = urlparse(Config.DATABASE_URL.replace("mysql+pymysql://", "mysql://", 1))
    database = unquote(parsed.path.lstrip("/"))
    hostname = parsed.hostname or "127.0.0.1"
    ssl_config = {"ssl": {}} if hostname not in ("127.0.0.1", "localhost") else None
    connection = pymysql.connect(
        host=hostname,
        port=parsed.port or 3306,
        user=unquote(parsed.username or "root"),
        password=unquote(parsed.password or ""),
        database=database or None,
        charset="utf8mb4",
        autocommit=False,
        cursorclass=DictCursor,
        ssl=ssl_config,
    )
    return SQLConnection(connection)


def get_db():
    connection = connect()
    try:
        yield connection
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def fetch_one(connection, sql, params=()):
    cursor = connection.execute(sql, params)
    row = cursor.fetchone()
    cursor.close()
    return dict(row) if row is not None else None


def fetch_all(connection, sql, params=()):
    cursor = connection.execute(sql, params)
    rows = cursor.fetchall()
    cursor.close()
    return [dict(row) for row in rows]


def init_db():
    """Create/upgrade tables using the MySQL schema only."""
    connection = connect()
    try:
        schema_path = __import__("pathlib").Path(__file__).resolve().parents[2] / "database" / "schema.sql"
        for statement in schema_path.read_text(encoding="utf-8").split(";"):
            sql = statement.strip()
            if sql:
                connection.execute(sql).close()
        _ensure_prediction_feature_columns(connection)
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _ensure_prediction_feature_columns(connection):
    additions = {
        "attendance": "TINYINT NULL",
        "scholarship_holder": "TINYINT NULL",
        "input_features": "JSON NULL",
        "student_email": "VARCHAR(255) NULL",
        "last_outreach_at": "DATETIME NULL",
    }
    rows = fetch_all(
        connection,
        "SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'prediction_records'",
    )
    existing = {row["COLUMN_NAME"] for row in rows}
    for name, definition in additions.items():
        if name not in existing:
            connection.execute(f"ALTER TABLE prediction_records ADD COLUMN {name} {definition}").close()
    connection.execute("""CREATE TABLE IF NOT EXISTS outreach_logs (
      id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY, student_id VARCHAR(64) NOT NULL,
      recipient_email VARCHAR(255) NOT NULL, channel VARCHAR(32) NOT NULL, subject VARCHAR(512) NOT NULL,
      message_body TEXT NOT NULL, preview_url TEXT NULL, sent_by_role VARCHAR(32) NOT NULL,
      status VARCHAR(32) NOT NULL, created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
      INDEX idx_outreach_student (student_id), INDEX idx_outreach_created (created_at))
    """).close()