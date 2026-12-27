import logging
import os
import threading
from collections.abc import Generator

from sqlalchemy import Engine, create_engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings

logger = logging.getLogger(__name__)


def _build_engine() -> Engine:
    settings = get_settings()
    return create_engine(
        settings.DATABASE_URL,
        pool_pre_ping=True,
        future=True,
    )


engine = _build_engine()
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
    class_=Session,
)

_vercel_bootstrap_lock = threading.Lock()
_vercel_db_ready = False


def ensure_vercel_database_ready() -> None:
    """Lazily ensure tables and seed data exist on Vercel serverless cold start."""
    global _vercel_db_ready
    if _vercel_db_ready or not os.environ.get("VERCEL"):
        return
    with _vercel_bootstrap_lock:
        if _vercel_db_ready:
            return
        import app.models  # noqa: F401
        from app.db.base import Base
        from app.db.seed import seed_commerce_data
        from app.models.restaurant import Restaurant

        Base.metadata.create_all(bind=engine)
        # Non-destructive additive column guard for existing Vercel/Neon databases
        # (Base.metadata.create_all does not alter pre-existing tables).
        try:
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "ALTER TABLE user_profiles "
                        "ADD COLUMN IF NOT EXISTS preferred_cuisines JSONB NOT NULL DEFAULT '[]'::jsonb"
                    )
                )
                conn.execute(
                    text(
                        "ALTER TABLE user_profiles "
                        "ADD COLUMN IF NOT EXISTS spice_preference INTEGER"
                    )
                )
        except Exception as exc:
            logger.warning("Additive column migration check skipped: %s", type(exc).__name__)
        _vercel_db_ready = True
        try:
            with SessionLocal() as seed_db:
                count = seed_db.execute(select(func.count(Restaurant.id))).scalar_one()
                if count == 0:
                    seed_commerce_data(seed_db)
                    logger.info("Seeded Vercel Neon database with Twiggy catalog")
        except Exception as exc:
            logger.warning("Vercel catalog seed skipped: %s", type(exc).__name__)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency providing a scoped SQLAlchemy database session."""
    ensure_vercel_database_ready()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
