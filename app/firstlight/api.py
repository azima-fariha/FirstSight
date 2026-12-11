"""POST /ask {session_id, text} -> render dict. GET / -> bare test page."""
from __future__ import annotations
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from . import graph

app = FastAPI(title="FirstLight")


class AskIn(BaseModel):
    session_id: str
    text: str


class ResetIn(BaseModel):
    session_id: str


@app.post("/ask")
def ask(body: AskIn):
    return graph.ask(body.session_id, body.text)


@app.post("/reset")
def reset(body: ResetIn):
    graph.reset(body.session_id)
    return {"ok": True}


@app.get("/", response_class=HTMLResponse)
def index():
    return (Path(__file__).parent / "test_page.html").read_text()
