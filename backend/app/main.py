"""TraceLens FastAPI application: middlewares, lifespan, API router, SPA serving."""
from __future__ import annotations

import logging
import secrets
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from .api.v1 import api_router
from .core.config import settings
from .core.ratelimit import limiter
from .database.session import create_all

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)-8s %(name)s: %(message)s",
)
logger = logging.getLogger("tracelens.main")

# Frontend bundle location, supporting both layouts:
#   source repo : <repo>/frontend/dist       (main.py in <repo>/backend/app/)
#   installed   : <install>/app/frontend/dist (main.py in <install>/app/app/)
_DIST_CANDIDATES = (
    Path(__file__).resolve().parents[2] / "frontend" / "dist",
    Path(__file__).resolve().parents[1] / "frontend" / "dist",
)
FRONTEND_DIST = next((c for c in _DIST_CANDIDATES if c.is_dir()), _DIST_CANDIDATES[0])


@asynccontextmanager
async def lifespan(app: FastAPI):
    # --- startup ---------------------------------------------------------------
    create_all()
    logger.info("database ready (%s)", settings.db_url.split("?")[0])

    from .database.session import SessionLocal
    from .integrations import ensure_integrations_seeded
    from .models import User
    from .core.security import hash_password

    db = SessionLocal()
    try:
        ensure_integrations_seeded(db)

        # bootstrap administrator FIRST so the demo seed can reuse it
        from .core.bootstrap import ensure_bootstrap_admin

        ensure_bootstrap_admin(db)

        if settings.demo_mode:
            from .core.demo_seed import seed_demo_workspace

            result = seed_demo_workspace(db)
            logger.info("demo workspace seeded: %s", result.get("detail"))
    finally:
        db.close()

    from . import workers

    workers.start_workers()
    try:
        yield
    finally:
        workers.stop_workers()


def create_app() -> FastAPI:
    docs_enabled = settings.environment == "development"
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
        docs_url="/docs" if docs_enabled else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )

    # --- CORS ---------------------------------------------------------------
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # --- security headers + body size + global rate limit ---------------------
    @app.middleware("http")
    async def security_and_limits(request: Request, call_next):
        # body size guard
        content_length = request.headers.get("content-length")
        if content_length and content_length.isdigit():
            if int(content_length) > settings.max_body_bytes:
                return JSONResponse(
                    status_code=413,
                    content={"detail": f"Request body too large (limit {settings.max_body_bytes} bytes)"},
                )
        # global rate limit (per client IP)
        ip = request.client.host if request.client else "unknown"
        path = request.url.path
        if path.startswith("/api/") or path == "/health":
            if not limiter.hit(f"ip:{ip}", settings.rate_limit_per_minute):
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded; slow down and retry shortly"},
                )
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        if path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    # --- API ---------------------------------------------------------------
    app.include_router(api_router)

    @app.get("/health", tags=["health"])
    async def health() -> dict:
        return {"status": "ok", "version": settings.app_version}

    # --- SPA serving (only when a built frontend exists) -----------------------
    index_file = FRONTEND_DIST / "index.html"
    if FRONTEND_DIST.is_dir() and index_file.is_file():
        assets_dir = FRONTEND_DIST / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        async def spa_fallback(full_path: str):
            if full_path.startswith("api/") or full_path in ("docs", "openapi.json", "health"):
                raise StarletteHTTPException(status_code=404, detail="Not found")
            candidate = (FRONTEND_DIST / full_path).resolve()
            try:
                candidate.relative_to(FRONTEND_DIST.resolve())
            except ValueError:
                raise StarletteHTTPException(status_code=404, detail="Not found")
            if candidate.is_file():
                return FileResponse(candidate)
            # React Router deep links: serve index.html
            return FileResponse(index_file)

    return app


app = create_app()
