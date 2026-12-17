"""The proposed alert rules only use metrics that the API really exposes."""

import re
from pathlib import Path

import yaml

from tests.integration.conftest import VALID_INPUT

RULES = Path(__file__).resolve().parents[2] / "docs" / "monitoring" / "prometheus_rules.example.yml"
SUFFIXES = ("_bucket", "_count", "_sum")
PROMQL_WORDS = {"sum", "by", "rate", "increase", "max", "clamp_min", "histogram_quantile", "le"}


def _metric_names(expr: str) -> set[str]:
    expr = re.sub(r"\bby\s*\([^)]*\)", " ", expr)  # grouping labels are not metrics
    names = set(re.findall(r"\b([a-z_][a-z0-9_]*)\s*(?:\{|\[)", expr))
    names |= set(re.findall(r"\(\s*([a-z_][a-z0-9_]*)\s*\)", expr))
    return {n for n in names if n not in PROMQL_WORDS}


def test_every_alert_metric_is_exposed(client) -> None:
    client.post("/predict", json=VALID_INPUT)
    exposed = client.get("/metrics").text
    rules = yaml.safe_load(RULES.read_text(encoding="utf-8"))["groups"][0]["rules"]
    assert len(rules) >= 6
    for rule in rules:
        names = _metric_names(rule["expr"])
        assert names, rule["alert"]
        for name in names:
            base = next((name[: -len(s)] for s in SUFFIXES if name.endswith(s)), name)
            assert re.search(rf"^# TYPE {base} ", exposed, re.M), f"{rule['alert']}: {name}"
        assert rule["labels"]["severity"] in {"critical", "warning", "info"}
