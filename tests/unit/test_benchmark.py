"""Benchmark helpers on a small trained model (fast settings)."""

import pytest

from ml import benchmark


def test_percentile_summary() -> None:
    summary = benchmark.percentile_summary([float(v) for v in range(1, 101)])
    assert summary["n"] == 100
    assert summary["p50_ms"] == pytest.approx(50.5)
    assert summary["p99_ms"] == pytest.approx(99.01)
    assert summary["min_ms"] == 1.0
    assert summary["max_ms"] == 100.0


def test_machine_info_describes_the_host() -> None:
    info = benchmark.machine_info()
    assert info["cpu_logical_cores"] >= 1
    assert info["ram_total_gib"] > 0
    assert "no Docker" in info["context"]
    assert isinstance(info["cpu_model"], str)


def test_training_benchmark(trained) -> None:
    result = benchmark.bench_training(trained["train"], repetitions=1)
    assert result["rows"] == 600
    assert 0 < result["min_seconds"] <= result["median_seconds"] <= result["max_seconds"]


def test_cold_start_runs_in_a_fresh_process(trained) -> None:
    result = benchmark.bench_cold_starts(
        trained["models"] / "model.joblib", trained["validation"], runs=1
    )
    memory = result["memory_mib_median"]
    assert result["cold_start_seconds"]["median"] > 0
    assert memory["bare_interpreter"] < memory["libraries_imported"]
    assert memory["peak_during_inference"] >= memory["after_inference"] * 0.99


def test_full_run_writes_report_and_figure(trained, tmp_path) -> None:
    report = benchmark.run(
        rounds=1,
        calls=5,
        train_reps=1,
        cold_starts=1,
        model_dir=trained["models"],
        report_path=tmp_path / "bench.json",
        figure_path=tmp_path / "lat.png",
        train_csv=trained["train"],
        validation_csv=trained["validation"],
    )
    assert report["environment"] == "local-windows-inprocess"
    assert (
        report["artifact"]["model_joblib_bytes"]
        == (trained["models"] / "model.joblib").stat().st_size
    )
    assert "_latencies_ms" not in report["inference"]
    assert (tmp_path / "bench.json").exists()
    assert (tmp_path / "lat.png").stat().st_size > 1000


def test_inference_benchmark(trained) -> None:
    result = benchmark.bench_inference(
        trained["models"] / "model.joblib", trained["validation"], rounds=2, calls=5, warmup=2
    )
    latency = result["single_row_latency"]
    assert latency["n"] == 10
    assert latency["p50_ms"] <= latency["p95_ms"] <= latency["p99_ms"] <= latency["max_ms"]
    assert result["throughput"]["batch_rows"] == 200
    assert len(result.pop("_latencies_ms")) == 10
