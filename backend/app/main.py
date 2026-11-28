from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.admin_ingestion import router as admin_ingestion_router
from app.api.auth import router as auth_router
from app.api.documents import router as documents_router
from app.api.stubs import router as api_router
from app.api.suggest import router as suggest_router
from app.api.verification import router as verification_router
from app.core.config import settings
from app.db.session import get_db

app = FastAPI(
    title=settings.PROJECT_NAME,
    version="0.1.0",
    description="MVP API Contract for Law-Jawab (Stubbed on Day 1 for UI integration)",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.CORS_ORIGINS.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["System"])
def health_check(db: Annotated[Session, Depends(get_db)]):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected", "pgvector": "ready"}


app.include_router(auth_router, prefix="/api")
app.include_router(suggest_router, prefix="/api")
app.include_router(documents_router, prefix="/api")
app.include_router(verification_router, prefix="/api")
app.include_router(admin_ingestion_router, prefix="/api")
app.include_router(api_router, prefix="/api")
