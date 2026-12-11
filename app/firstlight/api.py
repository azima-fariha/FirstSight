"""POST /ask {session_id, text} -> render dict. GET / -> app UI (static/), GET /test -> bare test page."""
from __future__ import annotations
from pathlib import Path
from typing import Optional
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from . import graph

app = FastAPI(title="FirstLight")
STATIC = Path(__file__).parent / "static"


@app.middleware("http")
async def no_cache(request, call_next):
    """Never let the browser keep an old UI: the app changes often during the hackathon."""
    resp = await call_next(request)
    if request.method == "GET":
        resp.headers["Cache-Control"] = "no-store, max-age=0"
    return resp
app.mount("/static", StaticFiles(directory=STATIC), name="static")


class AskIn(BaseModel):
    session_id: str
    text: str
    who: Optional[str] = None  # "self" | "other"; omit to keep/auto-detect


class ResetIn(BaseModel):
    session_id: str


@app.post("/ask")
def ask(body: AskIn):
    return graph.ask(body.session_id, body.text, body.who)


@app.post("/reset")
def reset(body: ResetIn):
    graph.reset(body.session_id)
    return {"ok": True}


@app.get("/", response_class=HTMLResponse)
def index():
    html = (STATIC / "index.html").read_text()
    for f in ("app.css", "app.js"):  # version links by file time so a plain refresh picks up changes
        v = int((STATIC / f).stat().st_mtime)
        html = html.replace(f'"static/{f}"', f'"static/{f}?v={v}"')
    return html


@app.get("/test", response_class=HTMLResponse)
def test_page():
    return (Path(__file__).parent / "test_page.html").read_text()
