import logging
import os
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.router import api_router
from app.core.config import get_settings
from app.db.base import Base
from app.db.seed import seed_commerce_data
from app.db.session import SessionLocal, engine
from app.mcp.server import create_mcp_http_app, create_mcp_server
import app.models  # noqa: F401 — ensure all SQLAlchemy tables are registered on Base.metadata

logger = logging.getLogger(__name__)


def _bootstrap_vercel_database() -> None:
    """On Vercel serverless startup, ensure tables exist and seed 120 restaurants + 3,000 dishes once."""
    if not os.environ.get("VERCEL"):
        return
    try:
        from app.models.restaurant import Restaurant

        Base.metadata.create_all(bind=engine)
        with SessionLocal() as db:
            count = db.execute(select(func.count(Restaurant.id))).scalar_one()
            if count == 0:
                seed_commerce_data(db)
                logger.info("Seeded Vercel database with Twiggy catalog")
    except Exception as exc:
        logger.warning("Vercel DB bootstrap skipped/failed: %s", type(exc).__name__)


def create_app(
    mcp_session_factory: Callable[[], Session] | None = None,
) -> FastAPI:
    settings = get_settings()
    mcp_server = create_mcp_server(session_factory=mcp_session_factory)
    mcp_http_app = create_mcp_http_app(mcp_server)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        _bootstrap_vercel_database()
        async with mcp_server.session_manager.run():
            yield

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )
    cors_origins = [
        origin.strip()
        for origin in settings.CORS_ORIGINS.split(",")
        if origin.strip()
    ]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_origin_regex=settings.CORS_ORIGIN_REGEX or None,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(api_router)
    app.mount("/", mcp_http_app)
    app.state.mcp_server = mcp_server
    return app


app = create_app()
