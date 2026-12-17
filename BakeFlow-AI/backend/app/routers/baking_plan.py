from __future__ import annotations

from datetime import date, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.schemas import BakingDayPlanOut
from app.services.analytics_service import compute_baking_plan_for_date

router = APIRouter(prefix="/api", tags=["Baking Planner"])


@router.get("/baking-plan", response_model=List[BakingDayPlanOut])
def get_baking_plan(
    target_date: Optional[date] = Query(None),
    days: int = Query(4, ge=1, le=14),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    start_d = target_date or date.fromisoformat(settings.business_date)
    if target_date is not None and days == 1:
        return [compute_baking_plan_for_date(db, target_date)]
    return [
        compute_baking_plan_for_date(db, start_d + timedelta(days=offset))
        for offset in range(days)
    ]
