"""The local web server. It only reads data and saves your manual notes. It cannot trade."""
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import panels
from app.config import ROOT
from app.timeutil import utcnow


def create_app(db, config: dict) -> FastAPI:
    app = FastAPI(title="Gold Macro Dashboard", docs_url=None, redoc_url=None, openapi_url=None)
    # Refuse requests addressed to any other host name (protects the local server).
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    static = ROOT / "static"

    @app.get("/")
    def index():
        return FileResponse(static / "index.html")

    @app.get("/api/dashboard")
    def dashboard():
        return panels.build(db, config, utcnow())

    app.mount("/static", StaticFiles(directory=static), name="static")
    return app
