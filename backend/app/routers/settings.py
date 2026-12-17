from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import BusinessRule, Product
from app.schemas import BusinessRuleOut, ProductOut
from app.services.ai_extractor import AIExtractorService
from app.services.seed_service import reset_demo_data

router = APIRouter(prefix="/api/settings", tags=["Settings"])


class RuleUpdateRequest(BaseModel):
    value: str


@router.get("")
def get_system_settings(db: Session = Depends(get_db)):
    settings = get_settings()
    products = db.query(Product).order_by(Product.id.asc()).all()
    rules = db.query(BusinessRule).order_by(BusinessRule.id.asc()).all()
    ai_status = AIExtractorService.get_runtime_status()
    return {
        "app_name": settings.app_name,
        "business_date": settings.business_date,
        "timezone": settings.timezone,
        "ai_provider_configured": settings.ai_provider,
        "ai_provider_active": ai_status["active_provider"],
        "ai_status": ai_status,
        "gemini_configured": bool(settings.gemini_api_key.strip()),
        "gemini_verified": ai_status["gemini_verified"],
        "openai_configured": bool(settings.openai_api_key.strip()),
        "products": [ProductOut.model_validate(p) for p in products],
        "rules": [BusinessRuleOut.model_validate(r) for r in rules],
    }


@router.post("/verify-gemini")
def verify_gemini_endpoint():
    """Run a live Gemini verification call without exposing credentials."""
    service = AIExtractorService()
    return service.verify_gemini_live()


@router.put("/rules/{rule_key}", response_model=BusinessRuleOut)
def update_rule(rule_key: str, payload: RuleUpdateRequest, db: Session = Depends(get_db)):
    rule = db.query(BusinessRule).filter(BusinessRule.key == rule_key).first()
    if not rule:
        raise HTTPException(status_code=404, detail=f"Rule '{rule_key}' not found.")
    rule.value = payload.value.strip()
    db.commit()
    db.refresh(rule)
    return BusinessRuleOut.model_validate(rule)


@router.post("/reset-demo-data")
def reset_demo_endpoint(db: Session = Depends(get_db)):
    reset_demo_data(db)
    return {"status": "ok", "message": "Demo dataset reset to initial 12 WhatsApp challenge messages."}
