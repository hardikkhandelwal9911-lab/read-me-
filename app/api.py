"""The local web server. It only reads data and saves your manual notes. It cannot trade."""
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import manual, panels
from app.config import ROOT
from app.timeutil import utcnow


class ManualForm(BaseModel):
    values: dict[str, str]
    as_of: str | None = None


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

    # Only JSON is accepted, so another website cannot silently post a form here.
    @app.post("/api/manual")
    def save_manual(form: ManualForm):
        try:
            values, day = manual.validate(form.values, form.as_of)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from None
        for key, value in values.items():
            db.add_manual(key, value, day)
        return {"saved": sorted(values)}

    app.mount("/static", StaticFiles(directory=static), name="static")
    return app
