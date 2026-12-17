"""Static checks of ``.github/workflows/ct.yml`` (consistency with ``ml.ct``, safety)."""

import re
from fnmatch import fnmatch
from pathlib import Path

import pytest
import yaml

from ml import ct

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = ROOT / ".github" / "workflows" / "ct.yml"


@pytest.fixture(scope="module")
def workflow() -> dict:
    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    data["on"] = data.pop(True, data.get("on"))  # YAML 1.1 reads the key `on` as True
    return data


def _matches_push_filter(path: str, filters: list[str]) -> bool:
    return any(fnmatch(path, f.replace("**/", "*/").replace("/**", "/*")) for f in filters)


@pytest.mark.parametrize(
    "path",
    [
        "data/train/train.csv.dvc",
        "data/train/manifest.json",
        "params.yaml",
        "dvc.yaml",
        "ml/train.py",
        "requirements-ml.txt",
    ],
)
def test_every_ct_trigger_starts_the_workflow(workflow: dict, path: str) -> None:
    assert ct.classify_changes([path])["retrain"]
    assert _matches_push_filter(path, workflow["on"]["push"]["paths"])


@pytest.mark.parametrize("path", ["README.md", "docs/DVC.md", "frontend/src/App.tsx"])
def test_documentation_changes_do_not_start_it(workflow: dict, path: str) -> None:
    assert not _matches_push_filter(path, workflow["on"]["push"]["paths"])


def test_runs_only_on_main_queued_and_gated(workflow: dict) -> None:
    assert workflow["on"]["push"]["branches"] == ["main"]
    assert workflow["concurrency"] == {"group": "ct-main", "cancel-in-progress": False}
    job = workflow["jobs"]["train-and-decide"]
    assert job["if"] == "vars.CT_ENABLED == 'true'"
    assert any("python -m ml.ct run" in s.get("run", "") for s in job["steps"])


def test_oidc_and_no_stored_credentials(workflow: dict) -> None:
    assert workflow["permissions"] == {"contents": "read", "id-token": "write"}
    text = WORKFLOW.read_text(encoding="utf-8")
    assert not re.search(r"AKIA[0-9A-Z]{16}|aws-secret-access-key|aws-access-key-id", text)


def test_release_is_published_only_for_accepted_candidates(workflow: dict) -> None:
    steps = {s["name"]: s for s in workflow["jobs"]["train-and-decide"]["steps"]}
    publish = next(s for n, s in steps.items() if n.startswith("Publish"))
    assert publish["if"] == "steps.ct.outputs.status == 'accepted'"
