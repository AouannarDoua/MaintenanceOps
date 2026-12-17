"""Deterministic file writing helpers.

Every text artifact is written with LF line endings so that its bytes - and therefore
its SHA-256 / DVC hash - are identical on Windows (development) and Linux (CI, Docker).
``Path.write_text`` would translate ``\\n`` into ``\\r\\n`` on Windows.
"""

import json
from pathlib import Path
from typing import Any


def write_json(path: Path, payload: Any) -> Path:
    """Write ``payload`` as indented UTF-8 JSON with LF line endings; return ``path``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(payload, handle, indent=2)
        handle.write("\n")
    return path


def read_json(path: Path) -> Any:
    """Read a UTF-8 JSON file."""
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)
