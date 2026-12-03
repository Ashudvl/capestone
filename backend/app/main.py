"""FastAPI application entry point."""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, duplicates, health, reports, resources, media, situation, ai_admin
from app.core.config import settings
from app.core.middleware import RateLimitMiddleware, SecurityHeadersMiddleware
from app.core.security import _secret_key
from app.db.base import Base
from app.db.session import engine
# Import models so SQLAlchemy registers their table metadata before create_all.
from app import models as _models  # noqa: F401
from app.services import storage_service


def _validate_production_configuration() -> None:
    if settings.environment.strip().lower() != "production":
        return
    if settings.auto_create_tables:
        raise RuntimeError("AUTO_CREATE_TABLES must be false in production; run Alembic migrations instead.")
    _secret_key()
    origins = settings.cors_origin_list
    if not origins or "*" in origins:
        raise RuntimeError("CORS_ORIGINS must specify explicit frontend origin(s) in production, never '*'.")
    if storage_service.is_s3_backend():
        if not (settings.s3_bucket and settings.s3_access_key_id and settings.s3_secret_access_key):
            raise RuntimeError("S3_BUCKET, S3_ACCESS_KEY_ID, and S3_SECRET_ACCESS_KEY are required when MEDIA_STORAGE_BACKEND=s3.")


@asynccontextmanager
async def lifespan(app: FastAPI):
    _validate_production_configuration()
    if settings.auto_create_tables and settings.environment == "development":
        Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="Multimodal disaster report intake and resource coordination API.",
    lifespan=lifespan,
)

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(health.router, prefix="/health")
app.include_router(auth.router, prefix=settings.api_v1_prefix)
app.include_router(reports.router, prefix=settings.api_v1_prefix)
app.include_router(duplicates.router, prefix=settings.api_v1_prefix)
app.include_router(resources.router, prefix=settings.api_v1_prefix)
app.include_router(media.router, prefix=settings.api_v1_prefix)
app.include_router(situation.router, prefix=settings.api_v1_prefix)
app.include_router(ai_admin.router, prefix=settings.api_v1_prefix)


@app.get("/", tags=["root"])
def root():
    return {"name": settings.app_name, "version": settings.app_version, "docs": "/docs"}
