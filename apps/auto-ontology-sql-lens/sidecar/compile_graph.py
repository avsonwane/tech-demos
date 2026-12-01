"""Compile the configured source with Auto Ontology's own pipeline.

Reads ONTOLOGY_STORE_URL, SOURCE_DATABASE_URL, ANTHROPIC_API_KEY, and
GEMINI_API_KEY from the environment. Does not print them. The same work
runs from the Build ontology button.
"""

from __future__ import annotations

import sys
from pathlib import Path

from envfile import load_env_file

load_env_file(Path(__file__).resolve().parent.parent / ".env")

from build_job import run_blocking  # noqa: E402


def main() -> int:
    try:
        run_blocking(omit_sample_values=False)
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print("Compiled.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
