"""Sidecar for the SQL Lens demo. Sample mode never calls a model."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from gold import CALENDAR_NOTE, PRESETS, PRESET_BY_ID
from live_answer import anthropic_configured, live_ontology, live_raw
from ontology import LIBRARY, ontology_view
from sample_answers import sample_lane, ungraded_lane
from shop import AS_OF, QUARTER_END, QUARTER_START, build_database, schema_ddl, table_names

APP_ROOT = Path(__file__).parent
DB_PATH = Path(os.environ.get("LENS_DB", APP_ROOT / "data" / "shop.sqlite"))


def database_path() -> Path:
    if not DB_PATH.exists():
        build_database(DB_PATH)
    return DB_PATH


def sample_mode() -> bool:
    if os.environ.get("LENS_FORCE_SAMPLE") == "1":
        return True
    return not anthropic_configured()


class AskBody(BaseModel):
    preset_id: str | None = None
    question: str | None = None


app = FastAPI(title="Auto Ontology SQL Lens")


@app.get("/api/health")
def health() -> dict[str, Any]:
    sample = sample_mode()
    if sample and anthropic_configured():
        detail = "LENS_FORCE_SAMPLE=1, so the page is playing the recorded run."
    elif sample:
        detail = (
            "ANTHROPIC_API_KEY is not set, so no model was called. "
            "Preset SQL is the sample pair, executed and graded on this database. "
            "Joins are read live through Auto Ontology's SQLite connector."
        )
    else:
        detail = (
            "ANTHROPIC_API_KEY is set. The raw lane calls Claude. "
            "The ontology lane calls Auto Ontology's agent when the compiled store is available."
        )
    return {
        "mode": "sample" if sample else "live",
        "library": LIBRARY,
        "as_of": AS_OF,
        "last_quarter": f"{QUARTER_START} through the day before {QUARTER_END}",
        "calendar_note": CALENDAR_NOTE,
        "detail": detail,
        "web_port": 5177,
        "api_port": 8013,
    }


@app.get("/api/schema")
def schema() -> dict[str, Any]:
    path = database_path()
    return {"ddl": schema_ddl(path), "tables": table_names(path), "as_of": AS_OF}


@app.get("/api/presets")
def presets() -> dict[str, Any]:
    return {"as_of": AS_OF, "calendar_note": CALENDAR_NOTE, "presets": PRESETS}


@app.get("/api/ontology")
def ontology() -> dict[str, Any]:
    return ontology_view(database_path())


@app.post("/api/ask")
def ask(body: AskBody) -> JSONResponse:
    path = database_path()
    preset = PRESET_BY_ID.get(body.preset_id or "")
    question = (preset["question"] if preset else (body.question or "")).strip()
    if not question:
        return JSONResponse({"error": "Choose a preset or type a question."}, status_code=400)
    preset_id = preset["id"] if preset else None
    if sample_mode():
        if preset_id is None:
            note = "Sample mode has recorded answers for the three presets. Set ANTHROPIC_API_KEY for a live question."
            raw = ungraded_lane(note)
            grounded = ungraded_lane(note)
        else:
            raw = sample_lane(path, preset_id, "raw")
            grounded = sample_lane(path, preset_id, "ontology")
        mode = "sample"
    else:
        raw = live_raw(path, question, preset_id)
        grounded = live_ontology(path, question, preset_id)
        mode = "live"
    return JSONResponse(
        {
            "mode": mode,
            "preset_id": preset_id,
            "question": question,
            "calendar_note": CALENDAR_NOTE,
            "raw": raw,
            "ontology": grounded,
        }
    )
