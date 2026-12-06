from contextlib import asynccontextmanager
import logging
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent
BACKEND_ENV = BACKEND_DIR / ".env"
load_dotenv(BACKEND_ENV, override=True)
if not BACKEND_ENV.is_file():
    load_dotenv(BACKEND_DIR.parent / ".env", override=True)

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from config import Config
from database.db import fetch_one, get_db, init_db
from routes.governance_routes import governance_router
from routes.prediction_routes import prediction_router
from routes.scholarship_routes import scholarship_router
from routes.triage_routes import triage_router

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("student_compass")
FRONTEND_DIR = BACKEND_DIR.parent / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        init_db()
        logger.info("Student Compass (FastAPI): SQL tables verified/created successfully.")
    except Exception as exc:
        logger.warning("Could not initialize SQL database (%s). Check the configured database.", type(exc).__name__)
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Student Compass API",
        description="Early-warning student dropout prediction, triage, and scholarship outreach API.",
        version="2.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=Config.SC_CORS_ORIGINS if isinstance(Config.SC_CORS_ORIGINS, list) else ["*"],
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "Accept"],
    )

    @app.get("/health", tags=["System"])
    def health_check(conn=Depends(get_db)):
        try:
            fetch_one(conn, "SELECT 1 AS ok")
            db_status = "connected"
        except Exception as exc:
            db_status = f"unavailable ({type(exc).__name__})"
        return {"status": "healthy", "service": "Student Compass (FastAPI)", "database": db_status}

    app.include_router(prediction_router)
    app.include_router(triage_router)
    app.include_router(governance_router)
    app.include_router(scholarship_router)

    if FRONTEND_DIR.is_dir():
        app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="127.0.0.1", port=8000, reload=False)