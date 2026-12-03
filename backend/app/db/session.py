"""SQLAlchemy engine, session factory and FastAPI dependency."""
from collections.abc import Generator
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings

_db_url = settings.normalized_database_url
_engine_kwargs: dict[str, Any] = {
    "pool_pre_ping": settings.db_pool_pre_ping,
    "echo": settings.db_echo,
}
if not _db_url.startswith("sqlite"):
    _engine_kwargs.update({
        "pool_size": settings.db_pool_size,
        "max_overflow": settings.db_max_overflow,
        "pool_recycle": settings.db_pool_recycle,
    })

engine = create_engine(_db_url, **_engine_kwargs)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
