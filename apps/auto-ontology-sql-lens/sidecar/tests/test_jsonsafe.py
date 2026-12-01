"""Warehouse cell types must survive JSONResponse."""

import json
import math
from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

import numpy as np
import pandas as pd
from starlette.responses import JSONResponse

from jsonsafe import to_jsonable


def test_decimal_date_uuid_bytes_and_nan_become_json():
    person = UUID("12345678-1234-5678-1234-567812345678")
    payload = {
        "rows": [
            [
                Decimal("100.50"),
                Decimal("100.00"),
                Decimal("NaN"),
                date(2026, 12, 1),
                datetime(2026, 12, 1, 9, 30),
                pd.Timestamp("2026-12-01T09:30:00"),
                pd.NaT,
                person,
                b"\xff\x00",
                memoryview(b"abc"),
                float("nan"),
                float("inf"),
                np.float64("nan"),
                np.int64(7),
            ]
        ]
    }
    encoded = to_jsonable(payload)
    rendered = json.loads(JSONResponse(encoded).body)
    row = rendered["rows"][0]
    assert row[0] == 100.5
    assert row[1] == 100
    assert row[2] is None
    assert row[3] == "2026-12-01"
    assert row[4].startswith("2026-12-01T09:30")
    assert row[5].startswith("2026-12-01T09:30")
    assert row[6] is None
    assert row[7] == str(person)
    assert row[8] == "<2 bytes>"
    assert row[9] == "<3 bytes>"
    assert row[10] is None
    assert row[11] is None
    assert row[12] is None
    assert row[13] == 7
    json.dumps(rendered)
    assert not math.isnan(row[0])
