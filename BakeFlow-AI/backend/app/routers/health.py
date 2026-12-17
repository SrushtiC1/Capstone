from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.services.ai_extractor import AIExtractorService

router = APIRouter(prefix="/api", tags=["Health"])


@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    settings = get_settings()
    db.execute(text("SELECT 1"))
    ai_status = AIExtractorService.get_runtime_status()
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.app_env,
        "ai_provider": ai_status["active_provider"],
        "ai_status": ai_status,
        "business_date": settings.business_date,
        "timezone": settings.timezone,
    }
