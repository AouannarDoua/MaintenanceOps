"""Prediction history: pages, filters, CSV export and statistics."""

import csv
import io
from datetime import UTC, datetime, timedelta

import pytest

from tests.integration.conftest import VALID_INPUT

pytestmark = pytest.mark.integration


def _seed(client) -> list[dict]:
    inputs = [
        VALID_INPUT,
        {**VALID_INPUT, "product_type": "L", "torque": 70.0, "tool_wear": 240},
        {**VALID_INPUT, "product_type": "H", "torque": 20.0},
        {**VALID_INPUT, "product_type": "L", "torque": 140.0},
    ]
    return [client.post("/predict", json=payload).json() for payload in inputs]


def test_empty_history_gives_zero_counts_and_null_ratios(client) -> None:
    assert client.get("/predictions").json() == {"items": [], "total": 0, "limit": 50, "offset": 0}
    stats = client.get("/predictions/stats?days=7").json()
    assert stats["total"] == 0 and stats["failure_risk"] == 0
    assert stats["failure_risk_share"] is None and stats["mean_risk_score"] is None
    assert stats["latency"] is None and stats["first_at"] is None
    assert len(stats["daily"]) == 7 and all(d["total"] == 0 for d in stats["daily"])
    assert stats["daily"][-1]["date"] == datetime.now(UTC).date().isoformat()


def test_history_lists_newest_first_with_inputs_and_outputs(client) -> None:
    created = _seed(client)
    page = client.get("/predictions").json()
    assert page["total"] == 4
    assert [item["id"] for item in page["items"]] == [4, 3, 2, 1]
    newest = page["items"][0]
    assert newest["torque"] == 140.0 and newest["out_of_range"] is True
    assert newest["risk_score"] == created[-1]["risk_score"]
    assert newest["model_version"] == created[-1]["model_version"]


def test_history_pagination(client) -> None:
    _seed(client)
    page = client.get("/predictions?limit=2&offset=2").json()
    assert [item["id"] for item in page["items"]] == [2, 1]
    assert page["total"] == 4 and page["limit"] == 2 and page["offset"] == 2


def test_history_filters(client) -> None:
    created = _seed(client)
    by_type = client.get("/predictions?product_type=L").json()
    assert by_type["total"] == 2
    assert {item["product_type"] for item in by_type["items"]} == {"L"}

    label = created[0]["label"]
    by_label = client.get(f"/predictions?label={label}").json()
    assert by_label["total"] == sum(c["label"] == label for c in created)

    low = min(c["risk_score"] for c in created)
    by_score = client.get(f"/predictions?min_score={low}&max_score={low}").json()
    assert by_score["total"] >= 1
    assert all(item["risk_score"] == low for item in by_score["items"])

    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    assert client.get("/predictions", params={"date_from": future}).json()["total"] == 0
    assert client.get("/predictions", params={"date_to": future}).json()["total"] == 4
    version = created[0]["model_version"]
    assert client.get(f"/predictions?model_version={version}").json()["total"] == 4


@pytest.mark.parametrize(
    "query",
    [
        "min_score=0.8&max_score=0.2",
        "date_from=2026-12-10T00:00:00Z&date_to=2026-12-01T00:00:00Z",
        "label=broken",
        "product_type=Z",
        "min_score=2",
        "limit=0",
        "offset=-1",
    ],
)
def test_invalid_filters_are_rejected(client, query) -> None:
    response = client.get(f"/predictions?{query}")
    assert response.status_code == 422
    assert response.json()["error"] == "validation_error"


def test_page_size_is_capped(client) -> None:
    assert client.get("/predictions?limit=100000").json()["limit"] == 200


def test_export_csv_matches_history(client) -> None:
    created = _seed(client)
    response = client.get("/predictions/export?product_type=L")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert [int(r["id"]) for r in rows] == [4, 2]
    assert float(rows[0]["risk_score"]) == created[3]["risk_score"]


def test_stats_are_computed_from_stored_predictions(client) -> None:
    created = _seed(client)
    stats = client.get("/predictions/stats?days=3").json()
    risks = sum(c["prediction"] for c in created)
    assert stats["total"] == 4 and stats["failure_risk"] == risks
    assert stats["failure_risk_share"] == pytest.approx(risks / 4)
    assert stats["mean_risk_score"] == pytest.approx(sum(c["risk_score"] for c in created) / 4)
    assert stats["out_of_range"] == 1
    assert stats["by_product_type"]["L"]["total"] == 2
    assert stats["by_model_version"] == [{"model_version": created[0]["model_version"], "total": 4}]
    assert stats["daily"][-1]["total"] == 4 and sum(d["total"] for d in stats["daily"]) == 4
    assert stats["latency"]["window"] == 4 and stats["latency"]["p95_ms"] > 0


def test_stats_days_bounds(client) -> None:
    assert client.get("/predictions/stats?days=0").status_code == 422
    assert client.get("/predictions/stats?days=366").status_code == 422
