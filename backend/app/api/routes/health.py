"""Liveness and database/storage readiness endpoints."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.services import storage_service

router = APIRouter(tags=["health"])


@router.get("/live")
def liveness():
    return {
        "status": "ok",
        "service": settings.app_name,
        "version": settings.app_version,
        "environment": settings.environment,
    }


@router.get("/ready")
def readiness(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:  # Do not expose database credentials or driver details.
        raise HTTPException(status_code=503, detail="Database is unavailable") from exc
    try:
        storage_service.check_storage_ready()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Media storage is unavailable") from exc
    return {
        "status": "ready",
        "database": "connected",
        "storage": "s3" if storage_service.is_s3_backend() else "local",
    }
