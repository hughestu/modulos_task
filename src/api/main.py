"""FastAPI app: routers and lifecycle."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from api.classifications import routes as classifications_routes
from api.classifications.legal_texts import get_legal_texts
from api.db.db import engine
from api.frontend import routes as frontend_routes
from config import cfg


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    # Fail on startup, not on the first request, if `data/` is missing or broken.
    get_legal_texts()
    yield
    await engine.dispose()


app = FastAPI(
    title="Modulos Task API",
    lifespan=lifespan,
    # URLs never end in `/`: `/classifications/` is a 404, not a redirect.
    redirect_slashes=False,
    docs_url="/docs" if cfg.is_local else None,
    redoc_url=None,
    openapi_url="/openapi.json" if cfg.is_local else None,
)

app.include_router(frontend_routes.router)
app.include_router(classifications_routes.router)
