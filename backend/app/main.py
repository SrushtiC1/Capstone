from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database import SessionLocal, init_db
from app.routers import (
    baking_plan,
    billing,
    customers,
    dashboard,
    health,
    messages,
    operations,
    orders,
    replies,
    settings as settings_router,
)
from app.services.ai_extractor import AIExtractorService
from app.services.business_rules import BusinessRuleError
from app.services.seed_service import seed_initial_data_if_empty

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger("bakeflow")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Initializing BakeFlow AI database and seeding initial dataset if empty...")
    init_db()
    db = SessionLocal()
    try:
        seeded = seed_initial_data_if_empty(db)
        if settings.effective_ai_provider == "gemini" and settings.app_env != "test":
            AIExtractorService().verify_gemini_live()
        logger.info(
            "Database ready (initial seed applied=%s, ai_provider=%s).",
            seeded,
            AIExtractorService.get_runtime_status()["active_provider"],
        )
    finally:
        db.close()
    yield
    logger.info("BakeFlow AI shutting down.")


app = FastAPI(
    title="BakeFlow AI – Solopreneur OS API",
    description="AI-powered WhatsApp order extraction, business rule validation, billing, and baking planner backend.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(BusinessRuleError)
async def business_rule_exception_handler(request: Request, exc: BusinessRuleError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


app.include_router(health.router)
app.include_router(dashboard.router)
app.include_router(operations.router)
app.include_router(messages.router)
app.include_router(orders.router)
app.include_router(billing.router)
app.include_router(baking_plan.router)
app.include_router(customers.router)
app.include_router(replies.router)
app.include_router(settings_router.router)
