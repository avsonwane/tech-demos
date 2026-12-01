"""Cryptic shop database and the calendar the presets are graded against."""

from __future__ import annotations

import sqlite3
from pathlib import Path

AS_OF = "2026-11-30"
QUARTER_START = "2026-07-01"
QUARTER_END = "2026-10-01"  # exclusive

# Words that would hand the raw model the business definition. The DDL must
# not contain them. Column names stay cryptic on purpose.
GLOSSARY_LEAKS = (
    "revenue",
    "churn",
    "customer",
    "region",
    "order",
    "warehouse",
    "repeat",
    "posted",
    "void",
    "synonym",
)


def sqlite_url(path: Path) -> str:
    """SQLAlchemy-style URL the Auto Ontology registry accepts.

    ``sqlite://`` plus an absolute path yields three slashes and a path
    ``urlparse`` keeps as ``/…``. A fourth slash becomes ``//…``.
    """
    resolved = path.resolve()
    return f"sqlite://{resolved}"


def table_names(path: Path) -> list[str]:
    connection = sqlite3.connect(path)
    try:
        rows = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()
    finally:
        connection.close()
    return [row[0] for row in rows]


def schema_ddl(path: Path) -> str:
    connection = sqlite3.connect(path)
    try:
        rows = connection.execute(
            """
            SELECT sql
            FROM sqlite_master
            WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
            ORDER BY name
            """
        ).fetchall()
    finally:
        connection.close()
    return "\n\n".join(row[0].strip() + ";" for row in rows if row[0])


def build_database(path: Path) -> Path:
    """Create the sample database. Replaces the file when it already exists."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    connection = sqlite3.connect(path)
    try:
        connection.executescript(
            """
            CREATE TABLE geo_dim (
                reg_cd TEXT PRIMARY KEY,
                reg_nm TEXT NOT NULL
            );

            CREATE TABLE wh_reg (
                reg_cd TEXT PRIMARY KEY,
                reg_nm TEXT NOT NULL
            );

            CREATE TABLE cust_mstr (
                cid INTEGER PRIMARY KEY,
                nm TEXT NOT NULL,
                reg_cd TEXT NOT NULL REFERENCES geo_dim(reg_cd),
                flg_act INTEGER NOT NULL,
                dt_last TEXT NOT NULL
            );

            CREATE TABLE t_ord_hdr (
                oid INTEGER PRIMARY KEY,
                cid INTEGER NOT NULL REFERENCES cust_mstr(cid),
                dt_ord TEXT NOT NULL,
                amt_x REAL NOT NULL,
                flg_st TEXT NOT NULL,
                ship_reg TEXT NOT NULL REFERENCES wh_reg(reg_cd)
            );

            CREATE TABLE t_ord_ln (
                lid INTEGER PRIMARY KEY,
                oid INTEGER NOT NULL REFERENCES t_ord_hdr(oid),
                sku TEXT NOT NULL,
                qty INTEGER NOT NULL,
                amt_ln REAL NOT NULL
            );
            """
        )
        connection.executemany(
            "INSERT INTO geo_dim (reg_cd, reg_nm) VALUES (?, ?)",
            [
                ("NE", "Northeast"),
                ("SE", "Southeast"),
                ("W", "West"),
                ("MW", "Midwest"),
            ],
        )
        connection.executemany(
            "INSERT INTO wh_reg (reg_cd, reg_nm) VALUES (?, ?)",
            [
                ("NE", "New England Depot"),
                ("SE", "Southeast Depot"),
                ("W", "West Hub"),
                ("MW", "Mountain Warehouse"),
            ],
        )
        connection.executemany(
            "INSERT INTO cust_mstr (cid, nm, reg_cd, flg_act, dt_last) VALUES (?, ?, ?, ?, ?)",
            [
                (1, "Ada North", "NE", 1, "2026-10-15"),
                (2, "Bea West", "W", 1, "2026-03-01"),
                (3, "Cy South", "SE", 0, "2026-09-15"),
                (4, "Dee Mid", "MW", 0, "2026-01-10"),
                (5, "Eli North", "NE", 1, "2026-08-20"),
                (6, "Fay West", "W", 1, "2026-09-01"),
            ],
        )
        # flg_st: P posted, V void, D draft. amt_x is the header amount.
        # ship_reg is the warehouse, not the customer's region.
        orders = [
            (1, 1, "2026-07-10", 100.0, "P", "W"),
            (2, 1, "2026-08-10", 50.0, "P", "SE"),
            (3, 2, "2026-03-01", 60.0, "P", "W"),
            (4, 5, "2026-08-20", 40.0, "P", "MW"),
            (5, 6, "2026-07-05", 70.0, "P", "W"),
            (6, 6, "2026-08-02", 30.0, "P", "NE"),
            (7, 6, "2026-09-01", 20.0, "P", "SE"),
            (8, 3, "2026-09-15", 500.0, "V", "SE"),
            (9, 1, "2026-07-11", 200.0, "V", "NE"),
            (10, 5, "2026-09-20", 90.0, "D", "W"),
            (11, 1, "2026-10-15", 25.0, "P", "NE"),
            (12, 4, "2026-01-10", 40.0, "P", "MW"),
            (13, 6, "2026-06-15", 15.0, "P", "W"),
        ]
        connection.executemany(
            "INSERT INTO t_ord_hdr (oid, cid, dt_ord, amt_x, flg_st, ship_reg) VALUES (?, ?, ?, ?, ?, ?)",
            orders,
        )
        lines: list[tuple[int, int, str, int, float]] = []
        next_line = 1
        for oid, _cid, _dt, amt_x, _status, _ship in orders:
            if oid == 1:
                lines.append((next_line, oid, "SKU-A", 1, 60.0))
                next_line += 1
                lines.append((next_line, oid, "SKU-B", 1, 32.0))
                next_line += 1
                continue
            lines.append((next_line, oid, "SKU-A", 1, round(amt_x - 8.0, 2)))
            next_line += 1
        connection.executemany(
            "INSERT INTO t_ord_ln (lid, oid, sku, qty, amt_ln) VALUES (?, ?, ?, ?, ?)",
            lines,
        )
        connection.commit()
    finally:
        connection.close()
    return path
