"""Static checks of ``dvc.yaml``: stage order, data isolation and declared parameters.

These run without DVC data (CI): they only read the pipeline definition, ``params.yaml``
and the Git-tracked ``.dvc`` pointers.
"""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
TEST_SPLIT = "data/splits/test.csv"


@pytest.fixture(scope="module")
def stages() -> dict:
    return yaml.safe_load((ROOT / "dvc.yaml").read_text(encoding="utf-8"))["stages"]


def _paths(entries: list) -> list[str]:
    return [next(iter(e)) if isinstance(e, dict) else e for e in entries]


def test_pipeline_stages(stages: dict) -> None:
    assert list(stages) == ["validate", "prepare", "train", "evaluate"]


def test_test_split_is_only_read_by_validation(stages: dict) -> None:
    """The test set may only be read to prove it does not overlap the training set."""
    for name, stage in stages.items():
        if name != "validate":
            assert TEST_SPLIT not in stage.get("deps", []), name
            assert "test" not in stage["cmd"], name


def test_prepare_runs_after_validation(stages: dict) -> None:
    validate_outs = set(_paths(stages["validate"]["outs"]))
    assert validate_outs <= set(stages["prepare"]["deps"])


def test_code_dependencies_exist(stages: dict) -> None:
    for name, stage in stages.items():
        for dep in stage["deps"]:
            if dep.endswith(".py"):
                assert (ROOT / dep).is_file(), f"{name}: {dep}"
        module = stage["cmd"].split("-m ", 1)[1].split()[0]
        assert (ROOT / (module.replace(".", "/") + ".py")).is_file(), name


def test_train_parameters_exist_in_params_yaml(stages: dict) -> None:
    params = yaml.safe_load((ROOT / "params.yaml").read_text(encoding="utf-8"))
    for key in stages["train"]["params"]:
        assert key in params


def test_data_inputs_are_dvc_tracked() -> None:
    """Every data file read by the pipeline has a Git-tracked DVC pointer."""
    for data in (
        "data/raw/ai4i2020.csv",
        "data/splits/train_pool_d1.csv",
        "data/splits/train_pool_reserve.csv",
        "data/splits/validation.csv",
        TEST_SPLIT,
        "data/train/train.csv",
    ):
        pointer = yaml.safe_load((ROOT / f"{data}.dvc").read_text(encoding="utf-8"))
        assert pointer["outs"][0]["path"] == Path(data).name
        assert len(pointer["outs"][0]["md5"]) == 32


def test_data_and_models_are_git_ignored_without_hiding_pointers() -> None:
    rules = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert {"/data/**/*.csv", "/data/**/*.zip", "/models/*"} <= set(rules)
    # A `/data/<dir>/*` rule makes DVC skip the directory and lose its *.dvc pointers.
    assert not [r for r in rules if r.startswith("/data/") and r.endswith("/*")]


def test_git_ignores_data_but_not_pointers_or_manifests() -> None:
    """Behavioural check with Git itself (works without the data files)."""
    import shutil
    import subprocess

    if shutil.which("git") is None:
        pytest.skip("git not available")
    data = ["data/raw/ai4i2020.csv", "data/splits/test.csv", "data/train/train.csv"]
    data += ["data/processed/train.csv", "models/model.joblib"]
    kept = ["data/raw/ai4i2020.csv.dvc", "data/train/manifest.json", "dvc.lock"]
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", *data, *kept],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert sorted(result.stdout.split()) == sorted(data)
