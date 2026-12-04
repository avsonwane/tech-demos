"""Sidecar for the SQL Lens demo.

Sample mode never calls a model. Live mode reads ``.env`` (never logged) and
talks to the configured Postgres source through Auto Ontology.
"""

from __future__ import annotations

import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from build_job import mark_reset
from build_job import start as start_build
from build_job import status as build_status
from build_job import redact as redact_text
from chat_provider import chat_provider, gemini_chat_model, model_for, provider_tokens
from envfile import load_env_file
from gold import CALENDAR_NOTE, PRESETS, PRESET_BY_ID
from jsonsafe import to_jsonable
from live_answer import _failed, anthropic_configured, live_ontology, live_raw
from model_bridge import mock_models
from ontology import LIBRARY, ontology_view
from pgurl import apply_store_env
from sample_answers import sample_lane, ungraded_lane
from sample_policy import omit_sample_values, set_omit_sample_values
from shop import AS_OF, QUARTER_END, QUARTER_START
from source_db import (
    postgres_configured,
    read_only_source_url,
    schema_view,
    sqlite_path,
    store_database_url,
)
from shop import sqlite_url

APP_ROOT = Path(__file__).parent
load_env_file(APP_ROOT.parent / ".env")

PRIVACY_LIVE = (
    "Schema, sample row values, and query results are sent to Anthropic and Google. "
    "The source connection is read-only. You can skip sample row values so compilation "
    "and the agent's prompt leave them out. Results of a question you ask are still sent."
)
PRIVACY_MOCK = (
    "Mock models are on, so nothing is sent to Anthropic or Google. "
    "The source connection is read-only."
)

_migration_error: str | None = None


def gemini_configured() -> bool:
    return bool(os.environ.get("GEMINI_API_KEY", "").strip())


def sample_mode() -> bool:
    if os.environ.get("LENS_FORCE_SAMPLE") == "1":
        return True
    if postgres_configured():
        return False
    return not anthropic_configured()


def models_label() -> str:
    if sample_mode():
        return "none"
    if mock_models():
        return "mock"
    chat_ready = gemini_configured() if chat_provider() == "gemini" else anthropic_configured()
    if chat_ready and gemini_configured():
        return "live"
    return "missing-keys"


_ontology_lock = threading.Lock()


class AskBody(BaseModel):
    preset_id: str | None = None
    question: str | None = None
    compare: bool = False


class BuildBody(BaseModel):
    omit_sample_values: bool = False


class PrivacyBody(BaseModel):
    omit_sample_values: bool = False


app = FastAPI(title="Auto Ontology SQL Lens")


@app.on_event("startup")
def _startup() -> None:
    global _migration_error
    from build_job import install_log_redaction

    install_log_redaction()
    if sample_mode() or not store_database_url():
        return
    try:
        from migrate_store import migrate

        apply_store_env(store_database_url())
        migrate(store_database_url())
        _migration_error = None
    except Exception as exc:
        from build_job import redact

        _migration_error = redact(f"{type(exc).__name__}: {exc}")


@app.get("/api/health")
def health() -> dict[str, Any]:
    sample = sample_mode()
    engine = "postgres" if postgres_configured() and not sample else "sqlite"
    if sample and anthropic_configured():
        detail = "LENS_FORCE_SAMPLE=1, so the page is playing the recorded run."
    elif sample:
        detail = (
            "ANTHROPIC_API_KEY is not set, so no model was called. "
            "Preset SQL is the sample pair, executed and graded on this database. "
            "Joins are read live through Auto Ontology's SQLite connector."
        )
    elif models_label() == "mock":
        detail = (
            "Live pipeline against SOURCE_DATABASE_URL. "
            "Model and embedding calls stay on the local mock; nothing is sent to Anthropic or Google."
        )
    elif models_label() == "missing-keys":
        detail = (
            "Set GEMINI_API_KEY in .env. Chat also needs ANTHROPIC_API_KEY unless CHAT_PROVIDER=gemini. "
            "The keys are not printed."
        )
    else:
        who = "Gemini" if chat_provider() == "gemini" else "Claude"
        detail = (
            f"Live mode. {who} ({model_for(chat_provider())}) writes SQL. "
            "Embeddings stay on gemini-embedding-001. "
            + PRIVACY_LIVE
        )
    if _migration_error and not sample:
        detail = f"The ontology store has not been migrated. {_migration_error}"
    return {
        "mode": "sample" if sample else "live",
        "library": LIBRARY,
        "as_of": AS_OF,
        "last_quarter": f"{QUARTER_START} through the day before {QUARTER_END}",
        "calendar_note": CALENDAR_NOTE,
        "detail": detail,
        "web_port": 5177,
        "api_port": 8013,
        "engine": engine,
        "graded": engine == "sqlite",
        "models": models_label(),
        "omit_sample_values": omit_sample_values(),
        "privacy": None if sample else (PRIVACY_MOCK if models_label() == "mock" else PRIVACY_LIVE),
        "build": build_status(),
        "chat_provider": chat_provider(),
        "chat_model": model_for(chat_provider()),
        "gemini_chat_model": gemini_chat_model(),
    }


@app.get("/api/schema")
def schema() -> dict[str, Any]:
    view = schema_view()
    return {**view, "as_of": AS_OF}


@app.get("/api/presets")
def presets() -> dict[str, Any]:
    return {"as_of": AS_OF, "calendar_note": CALENDAR_NOTE, "presets": PRESETS}


@app.get("/api/ontology")
def ontology() -> dict[str, Any]:
    return ontology_view(sqlite_path())


@app.get("/api/ontology/build")
def ontology_build_status() -> dict[str, Any]:
    return build_status()


@app.post("/api/ontology/reset")
def ontology_reset() -> JSONResponse:
    if sample_mode():
        return JSONResponse({"error": "Sample mode has no ontology store."}, status_code=400)
    if build_status()["state"] == "running":
        return JSONResponse({"error": "A build is running."}, status_code=409)
    store = store_database_url()
    if not store:
        return JSONResponse({"error": "ONTOLOGY_STORE_URL is not set."}, status_code=400)
    try:
        from migrate_store import reset_store

        reset_store(store)
    except Exception as exc:
        return JSONResponse({"error": redact_text(f"{type(exc).__name__}: {exc}")}, status_code=400)
    mark_reset()
    return JSONResponse(build_status())


@app.post("/api/ontology/build")
def ontology_build(body: BuildBody) -> JSONResponse:
    if sample_mode():
        return JSONResponse({"error": "Sample mode does not compile an ontology."}, status_code=400)
    set_omit_sample_values(body.omit_sample_values)
    if not start_build(body.omit_sample_values):
        return JSONResponse(build_status(), status_code=409)
    return JSONResponse(build_status())


@app.post("/api/privacy")
def privacy(body: PrivacyBody) -> dict[str, bool]:
    set_omit_sample_values(body.omit_sample_values)
    return {"omit_sample_values": omit_sample_values()}


def _isolated_lane(run: Any) -> dict[str, Any]:
    """One lane's crash or unserializable row stays on that lane."""
    try:
        lane = run()
    except Exception as exc:
        lane = _failed(f"{type(exc).__name__}: {exc}", False)
    try:
        encoded = to_jsonable(lane)
    except Exception as exc:
        encoded = to_jsonable(
            _failed(f"Result could not be serialized ({type(exc).__name__}).", False)
        )
    if not isinstance(encoded, dict):
        encoded = to_jsonable(_failed("Result could not be serialized.", False))
    return encoded


def _stamp_lane(
    lane: dict[str, Any],
    provider: str,
    model: str,
    latency_ms: int,
    before: tuple[int, int],
    after: tuple[int, int],
) -> dict[str, Any]:
    lane["provider"] = lane.get("provider") or provider
    lane["model"] = lane.get("model") or model
    lane["latency_ms"] = latency_ms
    if lane.get("input_tokens") is None and lane.get("output_tokens") is None:
        gained_in = after[0] - before[0]
        gained_out = after[1] - before[1]
        if gained_in or gained_out:
            lane["input_tokens"] = gained_in
            lane["output_tokens"] = gained_out
    return lane


def _empty_lane(message: str) -> dict[str, Any]:
    return _failed(message, False)


def _run_provider(
    provider: str,
    question: str,
    *,
    ddl: str,
    url: str,
    dialect: str,
    preset_id: str | None,
    grade_it: bool,
) -> dict[str, Any]:
    """Raw lane and ontology lane for one chat provider. One failure stays on its lane."""
    model = model_for(provider)

    def raw_lane() -> dict[str, Any]:
        return live_raw(
            question,
            ddl,
            url=url,
            dialect=dialect,
            preset_id=preset_id,
            grade_it=grade_it,
            provider=provider,
        )

    def ontology_lane() -> dict[str, Any]:
        with _ontology_lock:
            return live_ontology(
                question,
                url=url,
                dialect=dialect,
                preset_id=preset_id,
                grade_it=grade_it,
                provider=provider,
            )

    try:
        started = time.perf_counter()
        before = provider_tokens(provider)
        raw = _isolated_lane(raw_lane)
        mid = provider_tokens(provider)
        _stamp_lane(raw, provider, model, int((time.perf_counter() - started) * 1000), before, mid)
        started = time.perf_counter()
        grounded = _isolated_lane(ontology_lane)
        end = provider_tokens(provider)
        _stamp_lane(grounded, provider, model, int((time.perf_counter() - started) * 1000), mid, end)
    except Exception as exc:
        raw = _empty_lane(f"{type(exc).__name__}: {exc}")
        grounded = _empty_lane(f"{type(exc).__name__}: {exc}")
        _stamp_lane(raw, provider, model, 0, (0, 0), (0, 0))
        _stamp_lane(grounded, provider, model, 0, (0, 0), (0, 0))
    return {"provider": provider, "model": model, "raw": raw, "ontology": grounded}


def _sample_block(provider: str, raw: dict[str, Any], grounded: dict[str, Any], latency_ms: int) -> dict[str, Any]:
    model = model_for(provider)

    def copy(lane: dict[str, Any]) -> dict[str, Any]:
        copied = dict(lane)
        copied["provider"] = provider
        copied["model"] = model
        copied["latency_ms"] = latency_ms
        copied["input_tokens"] = None
        copied["output_tokens"] = None
        return copied

    return {"provider": provider, "model": model, "raw": copy(raw), "ontology": copy(grounded)}


@app.post("/api/ask")
def ask(body: AskBody) -> JSONResponse:
    preset = PRESET_BY_ID.get(body.preset_id or "")
    question = (preset["question"] if preset else (body.question or "")).strip()
    if not question:
        return JSONResponse({"error": "Choose a preset or type a question."}, status_code=400)
    preset_id = preset["id"] if preset else None
    compare = bool(body.compare)
    if sample_mode():
        path = sqlite_path()
        started = time.perf_counter()
        if preset_id is None:
            note = "Sample mode has recorded answers for the three presets. Set ANTHROPIC_API_KEY for a live question."
            raw = _isolated_lane(lambda: ungraded_lane(note))
            grounded = _isolated_lane(lambda: ungraded_lane(note))
        else:
            raw = _isolated_lane(lambda: sample_lane(path, preset_id, "raw"))
            grounded = _isolated_lane(lambda: sample_lane(path, preset_id, "ontology"))
        latency_ms = int((time.perf_counter() - started) * 1000)
        mode = "sample"
        selected = chat_provider()
        if compare:
            providers = {
                "anthropic": _sample_block("anthropic", raw, grounded, latency_ms),
                "gemini": _sample_block("gemini", raw, grounded, latency_ms),
            }
            shown = providers["anthropic"]
        else:
            providers = None
            shown = _sample_block(selected, raw, grounded, latency_ms)
    else:
        view = schema_view()
        grade_it = view["engine"] == "sqlite" and preset_id is not None
        if view["engine"] == "postgres":
            url = read_only_source_url()
            dialect = "postgres"
        else:
            url = sqlite_url(sqlite_path())
            dialect = "sqlite"
        selected = chat_provider()
        wanted = ("anthropic", "gemini") if compare else (selected,)

        def run(provider: str) -> dict[str, Any]:
            return _run_provider(
                provider,
                question,
                ddl=view["ddl"],
                url=url,
                dialect=dialect,
                preset_id=preset_id,
                grade_it=grade_it,
            )

        if compare:
            with ThreadPoolExecutor(max_workers=2) as pool:
                finished = list(pool.map(run, wanted))
            providers = {block["provider"]: block for block in finished}
            shown = providers["anthropic"]
        else:
            providers = None
            shown = run(selected)
        mode = "live"
    payload: dict[str, Any] = {
        "mode": mode,
        "preset_id": preset_id,
        "question": question,
        "calendar_note": CALENDAR_NOTE,
        "compare": compare,
        "provider": shown["provider"],
        "model": shown["model"],
        "raw": shown["raw"],
        "ontology": shown["ontology"],
    }
    if providers is not None:
        payload["providers"] = providers
    return JSONResponse(to_jsonable(payload))
