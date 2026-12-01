import os

os.environ["LENS_FORCE_SAMPLE"] = "1"
os.environ.pop("ANTHROPIC_API_KEY", None)

from gold import GOLD_SQL
from grade import execute_select, grade, guard_select
from sample_answers import sample_lane
from shop import build_database


def _db(tmp_path):
    return build_database(tmp_path / "shop.sqlite")


def test_revenue_is_customer_region_posted_q3(tmp_path):
    result = execute_select(_db(tmp_path), GOLD_SQL["revenue-by-region"])
    assert result["error"] is None
    assert [row[0] for row in result["rows"]] == ["Northeast", "West"]
    assert [float(row[1]) for row in result["rows"]] == [190.0, 120.0]


def test_repeat_customers_count_posted_orders_only(tmp_path):
    result = execute_select(_db(tmp_path), GOLD_SQL["repeat-customers"])
    assert result["rows"][0][0] == "Fay West"
    assert result["rows"][0][1] in (4, 4.0)
    assert result["rows"][1][0] == "Ada North"
    assert result["rows"][1][1] in (3, 3.0)
    assert len(result["rows"]) == 2


def test_churned_customers_are_the_inactive_flag(tmp_path):
    result = execute_select(_db(tmp_path), GOLD_SQL["churned-customers"])
    assert [row[0] for row in result["rows"]] == ["Cy South", "Dee Mid"]


def test_integer_and_float_revenue_grade_equal(tmp_path):
    path = _db(tmp_path)
    variant = GOLD_SQL["revenue-by-region"].replace("ROUND(SUM(o.amt_x), 2)", "SUM(o.amt_x)")
    graded = grade(path, variant, GOLD_SQL["revenue-by-region"])
    assert graded["marker"] == "correct"


def test_writes_are_rejected(tmp_path):
    path = _db(tmp_path)
    assert guard_select("DELETE FROM t_ord_hdr") is not None
    graded = grade(path, "DELETE FROM t_ord_hdr", GOLD_SQL["churned-customers"])
    assert graded["marker"] == "incorrect"
    assert execute_select(path, GOLD_SQL["churned-customers"])["rows"]


def test_recorded_raw_revenue_takes_the_warehouse_path(tmp_path):
    path = _db(tmp_path)
    lane = sample_lane(path, "revenue-by-region", "raw")
    assert lane["marker"] == "incorrect"
    regions = [row[0] for row in lane["rows"]]
    assert "Southeast Depot" in regions
    assert any(isinstance(row[1], (int, float)) and row[1] >= 500 for row in lane["rows"])


def test_recorded_ontology_lanes_match_the_known_answers(tmp_path):
    path = _db(tmp_path)
    for preset_id in GOLD_SQL:
        lane = sample_lane(path, preset_id, "ontology")
        assert lane["marker"] == "correct", preset_id
        assert lane["error"] is None


def test_recorded_raw_churn_misses_the_flag(tmp_path):
    path = _db(tmp_path)
    lane = sample_lane(path, "churned-customers", "raw")
    names = [row[0] for row in lane["rows"]]
    assert lane["marker"] == "incorrect"
    assert "Bea West" in names
    assert "Cy South" not in names
