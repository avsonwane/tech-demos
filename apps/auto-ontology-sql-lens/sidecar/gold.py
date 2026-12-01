"""Known-good SQL for the three presets. The calendar is fixed in shop.py."""

from __future__ import annotations

from shop import AS_OF, QUARTER_END, QUARTER_START

PRESETS: list[dict[str, str]] = [
    {
        "id": "revenue-by-region",
        "question": "What was revenue by region last quarter?",
    },
    {
        "id": "repeat-customers",
        "question": "Which customers have the most repeat orders?",
    },
    {
        "id": "churned-customers",
        "question": "Which customers have churned?",
    },
]

PRESET_BY_ID = {preset["id"]: preset for preset in PRESETS}

CALENDAR_NOTE = (
    f"Today is {AS_OF}. Last quarter is {QUARTER_START} through the day before {QUARTER_END}."
)

REVENUE_SQL = f"""
SELECT g.reg_nm AS region, ROUND(SUM(o.amt_x), 2) AS revenue
FROM t_ord_hdr o
JOIN cust_mstr c ON c.cid = o.cid
JOIN geo_dim g ON g.reg_cd = c.reg_cd
WHERE o.flg_st = 'P'
  AND o.dt_ord >= '{QUARTER_START}'
  AND o.dt_ord < '{QUARTER_END}'
GROUP BY g.reg_nm
ORDER BY g.reg_nm
""".strip()

REPEAT_SQL = """
SELECT c.nm AS customer, COUNT(*) AS posted_orders
FROM t_ord_hdr o
JOIN cust_mstr c ON c.cid = o.cid
WHERE o.flg_st = 'P'
GROUP BY c.cid, c.nm
HAVING COUNT(*) >= 2
ORDER BY posted_orders DESC, customer
""".strip()

CHURN_SQL = """
SELECT nm AS customer
FROM cust_mstr
WHERE flg_act = 0
ORDER BY customer
""".strip()

GOLD_SQL = {
    "revenue-by-region": REVENUE_SQL,
    "repeat-customers": REPEAT_SQL,
    "churned-customers": CHURN_SQL,
}
