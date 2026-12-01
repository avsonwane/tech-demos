"""Skip sending sample row values when the operator asks.

Auto Ontology has no single switch for this. Two of its own controls cover
the places row values leave the database:

* ``visit_enter._PROFILING_SAMPLE_LIMIT`` is the ``LIMIT`` on the profiling
  ``SELECT``. Zero returns no row values, so nothing is stored or embedded.
* ``PREVENT_SEMANTIC_FK_DB_QUERIES`` skips the distinct-value and join probes
  semantic foreign-key inference would otherwise run, and the values those
  probes would put in a prompt.

Query results from a question the user just asked are a separate path. The
text-to-SQL agent still has to see those rows to answer. The retrieval helper
that pastes stored samples into a prompt is blanked while the option is on.
"""

from __future__ import annotations

import os

_omit = False
_ORIGINAL_LIMIT: int | None = None
_ORIGINAL_SAMPLES = None


def omit_sample_values() -> bool:
    return _omit or os.environ.get("LENS_OMIT_SAMPLE_VALUES", "").strip() in {"1", "true", "yes"}


def set_omit_sample_values(enabled: bool) -> None:
    global _omit
    _omit = enabled
    os.environ["LENS_OMIT_SAMPLE_VALUES"] = "1" if enabled else "0"


def apply_compile_policy(enabled: bool) -> None:
    """Take effect for the next compilation. Restored by :func:`restore_compile_policy`."""
    global _ORIGINAL_LIMIT
    set_omit_sample_values(enabled)
    import auto_ontology.semantic.visit_enter as visit_enter

    if _ORIGINAL_LIMIT is None:
        _ORIGINAL_LIMIT = visit_enter._PROFILING_SAMPLE_LIMIT
    if enabled:
        visit_enter._PROFILING_SAMPLE_LIMIT = 0
        os.environ["PREVENT_SEMANTIC_FK_DB_QUERIES"] = "true"
    else:
        visit_enter._PROFILING_SAMPLE_LIMIT = _ORIGINAL_LIMIT
        os.environ["PREVENT_SEMANTIC_FK_DB_QUERIES"] = "false"


def restore_compile_policy() -> None:
    if _ORIGINAL_LIMIT is None:
        return
    import auto_ontology.semantic.visit_enter as visit_enter

    visit_enter._PROFILING_SAMPLE_LIMIT = _ORIGINAL_LIMIT


def blank_retrieval_samples() -> None:
    """Stop stored samples being pasted into the agent's prompt while the option is on."""
    global _ORIGINAL_SAMPLES
    import auto_ontology.retrieval.text_to_sql.react.retrieve as retrieve

    if _ORIGINAL_SAMPLES is None:
        _ORIGINAL_SAMPLES = retrieve._sample_values
    if omit_sample_values():
        retrieve._sample_values = lambda _values: ""
    else:
        retrieve._sample_values = _ORIGINAL_SAMPLES
