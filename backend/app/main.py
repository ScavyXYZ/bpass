import json
import logging
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.core.config import Config
from app.services.runtime import Runtime


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = dict(level=record.levelname, logger=record.name, message=record.getMessage())
        if hasattr(record, "camera_id"):
            data["camera_id"] = record.camera_id
        if record.exc_info:
            data["exception"] = self.formatException(record.exc_info)
        return json.dumps(data)


def create_app(config: Config | None = None) -> FastAPI:
    config = config or Config()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        rt = Runtime(config)
        app.state.runtime = rt
        await rt.start()
        try:
            yield
        finally:
            await rt.close()

    app = FastAPI(title="bpass Local Access API", version="0.1.0", lifespan=lifespan)

    @app.middleware("http")
    async def protections(request: Request, call_next):
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            if request.headers.get("x-facepass-client") != "console":
                return JSONResponse({"detail": "Missing X-FacePass-Client: console header"}, status_code=403)
            origin = request.headers.get("origin")
            if origin and urlparse(origin).netloc != request.headers.get("host"):
                return JSONResponse({"detail": "Cross-origin requests rejected"}, status_code=403)
        if (
            request.headers.get("content-length", "0").isdigit()
            and int(request.headers.get("content-length", "0")) > 65536
        ):
            return JSONResponse({"detail": "Request body too large"}, status_code=413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Permissions-Policy"] = "camera=(), microphone=()"
        return response

    @app.exception_handler(sqlite3.IntegrityError)
    async def integrity(request: Request, exc: sqlite3.IntegrityError):
        return JSONResponse({"detail": "Duplicate value or invalid referenced record"}, status_code=409)

    @app.exception_handler(ValueError)
    async def value_error(request: Request, exc: ValueError):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.exception_handler(KeyError)
    async def key_error(request: Request, exc: KeyError):
        return JSONResponse({"detail": "Record not found"}, status_code=404)

    app.include_router(router)

    @app.get("/health")
    def health():
        return dict(status="ok", mode=config.mode)

    root = Path(__file__).resolve().parents[2]
    offline = root / "frontend" / "offline"
    dist = root / "frontend" / "dist"
    if offline.is_dir():
        app.mount("/console", StaticFiles(directory=offline, html=True), name="offline-console")
    if dist.is_dir():
        app.mount("/app", StaticFiles(directory=dist, html=True), name="react-console")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(offline / "index.html")

    return app


handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
logging.basicConfig(level=logging.INFO, handlers=[handler])
app = create_app()
