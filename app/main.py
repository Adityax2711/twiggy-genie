from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.orm import Session

from app.api.router import api_router
from app.core.config import get_settings
from app.mcp.server import create_mcp_http_app, create_mcp_server


def create_app(
    mcp_session_factory: Callable[[], Session] | None = None,
) -> FastAPI:
    settings = get_settings()
    mcp_server = create_mcp_server(session_factory=mcp_session_factory)
    mcp_http_app = create_mcp_http_app(mcp_server)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        async with mcp_server.session_manager.run():
            yield

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        lifespan=lifespan,
    )
    app.include_router(api_router)
    app.mount("/", mcp_http_app)
    app.state.mcp_server = mcp_server
    return app


app = create_app()
