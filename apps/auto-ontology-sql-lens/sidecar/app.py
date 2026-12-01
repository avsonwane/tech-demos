"""Sidecar for the SQL Lens demo.

Sample mode never calls a model. Live mode reads ``.env`` (never logged) and
talks to the configured Postgres source through Auto Ontology.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from build_job import mark_reset
from build_job import start as start_build
from build_job import status as build_status
from build_job import redact as redact_text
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
    if anthropic_configured() and gemini_configured():
        return "live"
    return "missing-keys"


class AskBody(BaseModel):
    preset_id: str | None = None
    question: str | None = None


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
        detail = "Set ANTHROPIC_API_KEY and GEMINI_API_KEY in .env. The keys are not printed."
    else:
        detail = (
            "Live mode. Claude answers from the raw schema. "
            "Auto Ontology compiles and answers with Gemini embeddings. "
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


@app.post("/api/ask")
def ask(body: AskBody) -> JSONResponse:
    preset = PRESET_BY_ID.get(body.preset_id or "")
    question = (preset["question"] if preset else (body.question or "")).strip()
    if not question:
        return JSONResponse({"error": "Choose a preset or type a question."}, status_code=400)
    preset_id = preset["id"] if preset else None
    if sample_mode():
        path = sqlite_path()
        if preset_id is None:
            note = "Sample mode has recorded answers for the three presets. Set ANTHROPIC_API_KEY for a live question."
            raw = _isolated_lane(lambda: ungraded_lane(note))
            grounded = _isolated_lane(lambda: ungraded_lane(note))
        else:
            raw = _isolated_lane(lambda: sample_lane(path, preset_id, "raw"))
            grounded = _isolated_lane(lambda: sample_lane(path, preset_id, "ontology"))
        mode = "sample"
    else:
        view = schema_view()
        grade_it = view["engine"] == "sqlite" and preset_id is not None
        if view["engine"] == "postgres":
            url = read_only_source_url()
            dialect = "postgres"
        else:
            url = sqlite_url(sqlite_path())
            dialect = "sqlite"

        def raw_lane() -> dict[str, Any]:
            return live_raw(
                question,
                view["ddl"],
                url=url,
                dialect=dialect,
                preset_id=preset_id,
                grade_it=grade_it,
            )

        def ontology_lane() -> dict[str, Any]:
            return live_ontology(
                question,
                url=url,
                dialect=dialect,
                preset_id=preset_id,
                grade_it=grade_it,
            )

        raw = _isolated_lane(raw_lane)
        grounded = _isolated_lane(ontology_lane)
        mode = "live"
    return JSONResponse(
        to_jsonable(
            {
                "mode": mode,
                "preset_id": preset_id,
                "question": question,
                "calendar_note": CALENDAR_NOTE,
                "raw": raw,
                "ontology": grounded,
            }
        )
    )
