"""FastAPI sidecar for the Buffett Lens page."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from llm import DEFAULT_GEMINI_MODEL, DEFAULT_MODEL, chat_provider
from redact import env_get
from service import StudyError, analyze, compare

app = FastAPI(title="Buffett Lens", docs_url=None, redoc_url=None)


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        trimmed = line.strip()
        if not trimmed or trimmed.startswith("#") or "=" not in trimmed:
            continue
        key, value = trimmed.split("=", 1)
        key = key.strip()
        if not key or key in os.environ:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        os.environ[key] = value


load_dotenv(Path(__file__).resolve().parents[1] / ".env")


class AnalyzeIn(BaseModel):
    ticker: str
    market: str = "auto"
    sample: bool = False


class Health(BaseModel):
    ok: bool = True
    llm_configured: bool = False
    chat_provider: str = "anthropic"
    chat_model: str = DEFAULT_MODEL
    anthropic_configured: bool = False
    gemini_configured: bool = False
    india_price_provider: str = "yahoo"


@app.get("/api/health")
def health() -> Health:
    provider = env_get(os.environ, "INDIA_PRICE_PROVIDER").lower() or "yahoo"
    chosen = chat_provider(os.environ)
    anthropic_on = bool(env_get(os.environ, "ANTHROPIC_API_KEY"))
    gemini_on = bool(env_get(os.environ, "GEMINI_API_KEY"))
    if chosen == "gemini":
        model = env_get(os.environ, "GEMINI_CHAT_MODEL") or DEFAULT_GEMINI_MODEL
        configured = gemini_on
    else:
        model = env_get(os.environ, "ANTHROPIC_MODEL") or DEFAULT_MODEL
        configured = anthropic_on
    return Health(
        ok=True,
        llm_configured=configured,
        chat_provider=chosen,
        chat_model=model,
        anthropic_configured=anthropic_on,
        gemini_configured=gemini_on,
        india_price_provider=provider,
    )


@app.get("/api/samples")
def samples() -> dict:
    return {
        "samples": [
            {"ticker": "AAPL", "market": "US", "label": "Cached US sample"},
            {"ticker": "ASIANPAINT.NS", "market": "IN", "label": "Cached India sample"},
        ]
    }


@app.post("/api/analyze")
def post_analyze(body: AnalyzeIn) -> dict:
    try:
        return analyze(body.ticker, body.market, body.sample)
    except StudyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/compare")
def post_compare(body: AnalyzeIn) -> dict:
    try:
        return compare(body.ticker, body.market, body.sample)
    except StudyError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
