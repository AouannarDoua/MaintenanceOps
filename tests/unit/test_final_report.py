"""Final test-set evaluation protocol (``ml.final_report``), on synthetic data only."""

from pathlib import Path

import pytest

from ml import final_report
from ml.evaluate import evaluate
from ml.io_utils import read_json, write_json
from ml.package import package


@pytest.fixture
def bundle(trained, repo_root: Path) -> Path:
    metrics = trained["root"] / "metrics"
    evaluate(trained["models"], trained["validation"], metrics, None, n_resamples=20)
    out = trained["root"] / "bundle"
    package(trained["models"], metrics, trained["train"], repo_root / "promotion_policy.yaml", out)
    return out


def test_test_set_is_read_only_after_the_freeze_and_only_once(bundle, trained, tmp_path) -> None:
    out = tmp_path / "final"
    run = lambda: final_report.evaluate_on_test(  # noqa: E731
        bundle, trained["validation"], out, n_resamples=20, figures=False
    )
    with pytest.raises(final_report.ProtocolError, match="not frozen"):
        run()
    frozen = final_report.freeze(bundle, "unit test", out)
    assert frozen["test_set_read_before_freeze"] is False
    with pytest.raises(final_report.ProtocolError, match="already frozen"):
        final_report.freeze(bundle, "again", out)
    report = run()
    assert report["evaluated_on"] == "test"
    assert report["artifact_sha256"] == frozen["artifact_sha256"]
    assert 0 <= report["metrics"]["f1_macro"] <= 1
    assert read_json(out / "test_evaluation.json")["metrics"] == report["metrics"]
    with pytest.raises(final_report.ProtocolError, match="only once"):
        run()


def test_another_artifact_than_the_frozen_one_is_refused(bundle, trained, tmp_path) -> None:
    out = tmp_path / "final"
    final_report.freeze(bundle, "unit test", out)
    frozen = read_json(out / "selection_freeze.json")
    write_json(out / "selection_freeze.json", {**frozen, "artifact_sha256": "0" * 64})
    with pytest.raises(final_report.ProtocolError, match="not the frozen champion"):
        final_report.evaluate_on_test(bundle, trained["validation"], out, 20, figures=False)
