"""The empty-table indexer bug, and the sidecar guard around it."""

import pandas as pd
import pytest

from table_guards import install_table_guards


class _Connector:
    dialect = "postgres"

    def __init__(self, frame: pd.DataFrame) -> None:
        self.frame = frame

    def qualify(self, schema: str | None, table: str) -> str:
        return f"{schema}.{table}"

    def execute(self, sql: str, timeout_s: float | None = None) -> pd.DataFrame:
        return self.frame


def test_an_empty_distinct_frame_has_no_column_to_index():
    """What ``pd.DataFrame([])`` looks like, which is what zero rows come back as."""
    with pytest.raises(IndexError, match="single positional indexer is out-of-bounds"):
        pd.DataFrame().iloc[:, 0]


def test_guarded_probe_treats_that_frame_as_no_values():
    install_table_guards()
    from auto_ontology.semantic import semantic_fk
    from auto_ontology.semantic.visit_enter import probe_ascending_distinct_values

    assert (
        probe_ascending_distinct_values(_Connector(pd.DataFrame()), "public", "empty_docs", "id")
        is None
    )
    assert semantic_fk.probe_ascending_distinct_values is probe_ascending_distinct_values
    values = probe_ascending_distinct_values(
        _Connector(pd.DataFrame({"status": ["open", "open"]})),
        "public",
        "one_status",
        "status",
    )
    assert values == ["open", "open"]
