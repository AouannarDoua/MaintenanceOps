"""Reproducible resource benchmark of the trained artifact (in-process, local machine).

What is measured, and how
-------------------------
* training duration   - ``build_pipeline(...).fit`` on the prepared training set:
                        1 warm-up + N timed repetitions (median, min, max);
* cold start          - N fresh Python processes: import libraries + ``joblib.load``
                        (time to "model ready", i.e. what a readiness probe waits for);
* load time           - ``joblib.load`` alone in this process (median of N);
* memory              - RSS of a FRESH child process at each stage: bare interpreter,
                        libraries imported, model loaded (= service at rest), after
                        inference; plus the process peak (Windows ``peak_wset``,
                        Linux ``ru_maxrss``);
* single-row latency  - the API path without HTTP: build a one-row DataFrame from a
                        dict, ``predict_proba``. Warm-up, then R rounds x K calls;
                        mean, p50, p95, p99, max;
* throughput          - sequential single-row predictions/s and batch rows/s;
* CPU                 - process CPU time / wall time during the latency loop
                        (100 % = one fully used core);
* sizes               - exact bytes of ``model.joblib`` and ``metadata.json``.

These are LOCAL Windows numbers, in-process, without HTTP, Uvicorn, Docker or K8s.
They size the model's own cost; the container and cluster figures are measured later
on the deployed API (see docs/DEVOPS_HANDOFF.md).

Usage:
    python -m ml.benchmark [--rounds 5 --calls 400 --train-reps 5 --cold-starts 5]
"""

import argparse
import json
import logging
import os
import platform
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import psutil

from ml.config import METADATA_FILE, MODEL_FILE, MODELS_DIR, PROCESSED_DIR, REPO_ROOT
from ml.io_utils import read_json, write_json

LOGGER = logging.getLogger(__name__)
REPORT_PATH = REPO_ROOT / "reports" / "benchmark" / "benchmark_local_windows.json"
FIGURE_PATH = REPO_ROOT / "reports" / "figures" / "fig15_latency_distribution.png"
MIB = 1024 * 1024

# Child script: measures one fresh process from interpreter start to "model ready" and
# after a short inference burst. Printed as JSON on stdout.
CHILD_SCRIPT = r"""
import json, os, sys, time
t0 = time.perf_counter()
import psutil
proc = psutil.Process()
def rss(): return proc.memory_info().rss
def peak():
    info = proc.memory_info()
    if hasattr(info, "peak_wset"):
        return info.peak_wset
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
out = {"rss_bare": rss()}
import joblib, numpy, pandas, sklearn
import ml.preprocess  # noqa: F401  (needed to unpickle PhysicsFeatures)
out["rss_libraries"] = rss()
t1 = time.perf_counter()
model = joblib.load(sys.argv[1])
t2 = time.perf_counter()
out["rss_model_loaded"] = rss()
out["peak_after_load"] = peak()
out["import_seconds"] = t1 - t0
out["load_seconds"] = t2 - t1
out["cold_start_seconds"] = t2 - t0
frame = pandas.read_csv(sys.argv[2]).drop(columns=["udi", "machine_failure"])
for i in range(200):
    model.predict_proba(frame.iloc[[i]])
model.predict_proba(frame)
out["rss_after_inference"] = rss()
out["peak_after_inference"] = peak()
print(json.dumps(out))
"""


def percentile_summary(values_ms: list[float]) -> dict[str, float]:
    """Mean, percentiles and spread of a latency sample (milliseconds)."""
    arr = np.asarray(values_ms, dtype=float)
    return {
        "n": int(arr.size),
        "mean_ms": float(arr.mean()),
        "std_ms": float(arr.std()),
        "p50_ms": float(np.percentile(arr, 50)),
        "p95_ms": float(np.percentile(arr, 95)),
        "p99_ms": float(np.percentile(arr, 99)),
        "max_ms": float(arr.max()),
        "min_ms": float(arr.min()),
    }


def cpu_name() -> str:
    """Human-readable CPU model (read-only registry / procfs lookup)."""
    if sys.platform == "win32":
        try:
            import winreg

            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
            )
            return str(winreg.QueryValueEx(key, "ProcessorNameString")[0]).strip()
        except OSError:  # pragma: no cover - registry key always exists on Windows
            pass
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():  # pragma: no cover - Linux only
        for line in cpuinfo.read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    return platform.processor() or "unknown"


def machine_info() -> dict[str, Any]:
    """Characteristics of the machine and of its load when the benchmark starts."""
    freq = psutil.cpu_freq()
    memory = psutil.virtual_memory()
    return {
        "context": "local developer machine, in-process (no HTTP, no Docker, no Kubernetes)",
        "os": f"{platform.system()} {platform.release()} ({platform.version()})",
        "cpu_model": cpu_name(),
        "cpu_physical_cores": psutil.cpu_count(logical=False),
        "cpu_logical_cores": psutil.cpu_count(logical=True),
        "cpu_max_mhz": round(freq.max) if freq else None,
        "ram_total_gib": round(memory.total / 1024**3, 1),
        "ram_available_gib_at_start": round(memory.available / 1024**3, 1),
        "system_cpu_percent_at_start": psutil.cpu_percent(interval=1.0),
        "on_battery": _on_battery(),
        "python": platform.python_version(),
    }


def _on_battery() -> bool | None:
    battery = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    return None if battery is None else not battery.power_plugged


def bench_training(train_csv: Path, repetitions: int) -> dict[str, Any]:
    """Fit the configured pipeline: 1 warm-up + ``repetitions`` timed fits."""
    import pandas as pd

    from ml.config import load_params
    from ml.features import TARGET
    from ml.preprocess import build_pipeline, split_features_target

    params = load_params()
    model_params = params.model.model_dump(exclude={"config_name", "architecture"})
    x, y = split_features_target(pd.read_csv(train_csv), TARGET)

    def fit_once() -> float:
        start = time.perf_counter()
        build_pipeline(params.model.architecture, model_params, params.features.engineered, y).fit(
            x, y
        )
        return time.perf_counter() - start

    fit_once()  # warm-up (imports, caches)
    times = [fit_once() for _ in range(repetitions)]
    return {
        "rows": int(len(x)),
        "repetitions": repetitions,
        "median_seconds": statistics.median(times),
        "min_seconds": min(times),
        "max_seconds": max(times),
    }


def bench_cold_starts(model_path: Path, data_csv: Path, runs: int) -> dict[str, Any]:
    """Run ``runs`` fresh processes; report the median of every stage."""
    results = []
    env = {**os.environ, "PYTHONPATH": str(REPO_ROOT)}
    for _ in range(runs):
        completed = subprocess.run(
            [sys.executable, "-c", CHILD_SCRIPT, str(model_path), str(data_csv)],
            capture_output=True,
            text=True,
            check=True,
            cwd=REPO_ROOT,
            env=env,
        )
        results.append(json.loads(completed.stdout.strip().splitlines()[-1]))
    keys = results[0].keys()
    median = {k: statistics.median(r[k] for r in results) for k in keys}
    return {
        "runs": runs,
        "cold_start_seconds": {
            "median": median["cold_start_seconds"],
            "max": max(r["cold_start_seconds"] for r in results),
        },
        "import_libraries_seconds_median": median["import_seconds"],
        "load_model_seconds_median_fresh_process": median["load_seconds"],
        "memory_mib_median": {
            "bare_interpreter": median["rss_bare"] / MIB,
            "libraries_imported": median["rss_libraries"] / MIB,
            "model_loaded_at_rest": median["rss_model_loaded"] / MIB,
            "peak_during_load": median["peak_after_load"] / MIB,
            "after_inference": median["rss_after_inference"] / MIB,
            "peak_during_inference": median["peak_after_inference"] / MIB,
            "model_increment_over_libraries": (median["rss_model_loaded"] - median["rss_libraries"])
            / MIB,
        },
    }


def bench_inference(
    model_path: Path, data_csv: Path, rounds: int, calls: int, warmup: int = 100
) -> dict[str, Any]:
    """Single-row latency (API-like path), throughput and CPU usage in this process."""
    import joblib
    import pandas as pd

    import ml.preprocess  # noqa: F401

    load_times = []
    for _ in range(5):
        start = time.perf_counter()
        model = joblib.load(model_path)
        load_times.append(time.perf_counter() - start)

    frame = pd.read_csv(data_csv).drop(columns=["udi", "machine_failure"])
    records = frame.to_dict(orient="records")
    proc = psutil.Process()

    def predict_one(record: dict) -> float:
        return float(model.predict_proba(pd.DataFrame([record]))[0, 1])

    for i in range(warmup):
        predict_one(records[i % len(records)])

    latencies: list[float] = []
    round_means: list[float] = []
    cpu_start, wall_start = proc.cpu_times(), time.perf_counter()
    for r in range(rounds):
        this_round = []
        for i in range(calls):
            record = records[(r * calls + i) % len(records)]
            start = time.perf_counter_ns()
            predict_one(record)
            this_round.append((time.perf_counter_ns() - start) / 1e6)
        latencies.extend(this_round)
        round_means.append(float(np.mean(this_round)))
    wall = time.perf_counter() - wall_start
    cpu_end = proc.cpu_times()
    cpu_seconds = (cpu_end.user - cpu_start.user) + (cpu_end.system - cpu_start.system)

    batch_times = []
    for _ in range(5):
        start = time.perf_counter()
        model.predict_proba(frame)
        batch_times.append(time.perf_counter() - start)
    batch_median = statistics.median(batch_times)

    summary = percentile_summary(latencies)
    return {
        "load_seconds_in_warm_process": {
            "first": load_times[0],
            "median_of_5": statistics.median(load_times),
        },
        "single_row_latency": {
            **summary,
            "warmup_calls": warmup,
            "rounds": rounds,
            "calls_per_round": calls,
            "round_means_ms": round_means,
            "includes": "dict -> 1-row DataFrame -> predict_proba (no HTTP, no validation)",
        },
        "throughput": {
            "sequential_single_row_per_second": 1000.0 / summary["mean_ms"],
            "batch_rows": int(len(frame)),
            "batch_seconds_median": batch_median,
            "batch_rows_per_second": len(frame) / batch_median,
        },
        "cpu_during_latency_loop": {
            "process_cpu_percent_of_one_core": 100.0 * cpu_seconds / wall,
            "threads": proc.num_threads(),
        },
        "_latencies_ms": latencies,
    }


def run(
    rounds: int = 5,
    calls: int = 400,
    train_reps: int = 5,
    cold_starts: int = 5,
    model_dir: Path = MODELS_DIR,
    report_path: Path = REPORT_PATH,
    figure_path: Path | None = FIGURE_PATH,
    train_csv: Path = PROCESSED_DIR / "train.csv",
    validation_csv: Path = PROCESSED_DIR / "validation.csv",
) -> dict[str, Any]:
    """Execute the full benchmark and write its JSON report."""
    model_path = model_dir / MODEL_FILE
    metadata_path = model_dir / METADATA_FILE
    metadata = read_json(metadata_path)
    started = datetime.now(UTC)

    machine = machine_info()
    LOGGER.info("machine: %s, %s cores", machine["cpu_model"], machine["cpu_logical_cores"])
    training = bench_training(train_csv, train_reps)
    LOGGER.info("training median %.3f s", training["median_seconds"])
    cold = bench_cold_starts(model_path, validation_csv, cold_starts)
    LOGGER.info("cold start median %.2f s", cold["cold_start_seconds"]["median"])
    inference = bench_inference(model_path, validation_csv, rounds, calls)
    latencies = inference.pop("_latencies_ms")
    lat = inference["single_row_latency"]
    LOGGER.info(
        "latency p50 %.2f ms p95 %.2f ms p99 %.2f ms", lat["p50_ms"], lat["p95_ms"], lat["p99_ms"]
    )

    report = {
        "benchmark_version": 1,
        "environment": "local-windows-inprocess",
        "not_measured_here": [
            "HTTP / FastAPI / Uvicorn overhead",
            "Docker container limits",
            "Kubernetes (K3s) pod resources",
        ],
        "started_at": started.isoformat(timespec="seconds"),
        "duration_seconds": (datetime.now(UTC) - started).total_seconds(),
        "machine": machine,
        "artifact": {
            "config": metadata["config"],
            "architecture": metadata["architecture"],
            "dataset_version": metadata["dataset_version"],
            "artifact_sha256": metadata["artifact_sha256"],
            "model_joblib_bytes": model_path.stat().st_size,
            "metadata_json_bytes": metadata_path.stat().st_size,
            "library_versions": metadata["library_versions"],
        },
        "training": training,
        "cold_start": cold,
        "inference": inference,
    }
    write_json(report_path, report)
    if figure_path is not None:
        from ml.plots import plot_latency

        plot_latency(
            latencies,
            {"p50": lat["p50_ms"], "p95": lat["p95_ms"], "p99": lat["p99_ms"]},
            figure_path,
        )
    return report


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Benchmark the trained model locally.")
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--calls", type=int, default=400)
    parser.add_argument("--train-reps", type=int, default=5)
    parser.add_argument("--cold-starts", type=int, default=5)
    parser.add_argument("--output", type=Path, default=REPORT_PATH)
    parser.add_argument("--figure", type=Path, default=FIGURE_PATH)
    args = parser.parse_args()
    run(
        args.rounds,
        args.calls,
        args.train_reps,
        args.cold_starts,
        report_path=args.output,
        figure_path=args.figure,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
