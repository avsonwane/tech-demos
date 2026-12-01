"""Recorded raw-versus-ontology answers. SQL is executed and graded for real."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from gold import GOLD_SQL
from grade import grade

FIXTURE = Path(__file__).parent / "fixtures" / "sample_run.json"


def _load() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text())


def sample_lane(path: Path, preset_id: str, lane: str) -> dict[str, Any]:
    recorded = _load()[preset_id][lane]
    sql = recorded["sql"] if lane == "raw" else GOLD_SQL[preset_id]
    graded = grade(path, sql, GOLD_SQL[preset_id])
    return {
        "sql": sql,
        "steps": list(recorded["steps"]),
        "columns": graded["columns"],
        "rows": graded["rows"],
        "error": graded["error"],
        "correct": graded["correct"],
        "marker": graded["marker"],
        "note": "Sample mode. No model call. This SQL was executed on the sample database and graded against the known answer.",
    }


def ungraded_lane(message: str) -> dict[str, Any]:
    return {
        "sql": "",
        "steps": [],
        "columns": [],
        "rows": [],
        "error": None,
        "correct": None,
        "marker": "ungraded",
        "note": message,
    }
