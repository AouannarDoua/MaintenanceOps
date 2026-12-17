"""Download tests: no network access, requests is mocked."""

import io
import json
import zipfile
from pathlib import Path

import pytest
import requests

from ml import download_data as dd


def make_zip(members: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for name, payload in members.items():
            zf.writestr(name, payload)
    return buffer.getvalue()


class FakeResponse:
    def __init__(self, content: bytes, status: int = 200) -> None:
        self.content = content
        self.status_code = status

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise requests.HTTPError(f"status {self.status_code}")


CSV = b"UDI,Type\n1,L\n"


def test_extract_member_returns_only_the_named_file() -> None:
    archive = make_zip({"ai4i2020.csv": CSV, "../evil.txt": b"x"})
    assert dd.extract_member(archive) == CSV


def test_extract_member_missing_or_corrupt() -> None:
    with pytest.raises(dd.DownloadError, match="not found"):
        dd.extract_member(make_zip({"other.csv": CSV}))
    with pytest.raises(dd.DownloadError, match="not a valid zip"):
        dd.extract_member(b"not a zip")


def test_verify_checksum() -> None:
    digest = dd.sha256_bytes(CSV)
    assert dd.verify_checksum(CSV, digest) == digest
    assert dd.verify_checksum(CSV, None) == digest
    with pytest.raises(dd.DownloadError, match="mismatch"):
        dd.verify_checksum(CSV, "0" * 64)


def test_fetch_archive_retries_then_fails(monkeypatch) -> None:
    calls = []

    def fake_get(url, timeout):
        calls.append(url)
        return FakeResponse(b"", status=503)

    monkeypatch.setattr(dd.requests, "get", fake_get)
    monkeypatch.setattr(dd.time, "sleep", lambda _: None)
    with pytest.raises(dd.DownloadError, match="could not download"):
        dd.fetch_archive(retries=3)
    assert len(calls) == 3


def test_fetch_archive_rejects_oversized_payload(monkeypatch) -> None:
    monkeypatch.setattr(
        dd.requests, "get", lambda url, timeout: FakeResponse(b"x" * (dd.MAX_ARCHIVE_BYTES + 1))
    )
    monkeypatch.setattr(dd.time, "sleep", lambda _: None)
    with pytest.raises(dd.DownloadError):
        dd.fetch_archive(retries=1)


def test_download_dataset_writes_csv_and_provenance(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        dd.requests, "get", lambda url, timeout: FakeResponse(make_zip({"ai4i2020.csv": CSV}))
    )
    monkeypatch.setattr(dd, "EXPECTED_CSV_SHA256", dd.sha256_bytes(CSV))
    output, provenance = tmp_path / "raw" / "ai4i2020.csv", tmp_path / "source.json"

    dd.download_dataset(output=output, provenance=provenance)
    assert output.read_bytes() == CSV
    record = json.loads(provenance.read_text(encoding="utf-8"))
    assert record["license"] == "CC BY 4.0"
    assert record["synthetic"] is True
    assert record["csv_sha256"] == dd.sha256_bytes(CSV)

    # Second call: file present and verified, no new download.
    monkeypatch.setattr(dd.requests, "get", lambda *a, **k: pytest.fail("must not re-download"))
    assert dd.download_dataset(output=output, provenance=provenance) == output


def test_download_dataset_rejects_upstream_change(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(
        dd.requests, "get", lambda url, timeout: FakeResponse(make_zip({"ai4i2020.csv": CSV}))
    )
    monkeypatch.setattr(dd, "EXPECTED_CSV_SHA256", "f" * 64)
    with pytest.raises(dd.DownloadError, match="mismatch"):
        dd.download_dataset(output=tmp_path / "x.csv", provenance=tmp_path / "p.json")
    assert not (tmp_path / "x.csv").exists()
