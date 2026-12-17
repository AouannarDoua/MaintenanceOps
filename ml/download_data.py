"""Download the AI4I 2020 Predictive Maintenance Dataset from the official UCI source.

Source  : https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset
License : CC BY 4.0 (attribution required), DOI 10.24432/C5HS5C
Nature  : synthetic data reflecting real predictive maintenance patterns.

The archive is downloaded, its single expected member (``ai4i2020.csv``) is extracted
by name (no generic ``extractall``: no path traversal possible), and SHA-256 checksums
are verified against pinned values so that a silent upstream change is detected.

Usage:
    python -m ml.download_data
    python -m ml.download_data --force
"""

import argparse
import hashlib
import io
import json
import logging
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import requests

LOGGER = logging.getLogger(__name__)

DATASET_URL = (
    "https://archive.ics.uci.edu/static/public/601/ai4i+2020+predictive+maintenance+dataset.zip"
)
DATASET_PAGE = "https://archive.ics.uci.edu/dataset/601/ai4i+2020+predictive+maintenance+dataset"
DATASET_DOI = "10.24432/C5HS5C"
DATASET_LICENSE = "CC BY 4.0"
CSV_MEMBER = "ai4i2020.csv"

# Pinned after the first verified download (see docs/DATA_CARD.md). ``None`` disables the check.
EXPECTED_CSV_SHA256: str | None = (
    "dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e"  # verified 2026-12-16
)

DEFAULT_OUTPUT = Path("data/raw") / CSV_MEMBER
DEFAULT_PROVENANCE = Path("reports/validation/raw_data_source.json")
MAX_ARCHIVE_BYTES = 20 * 1024 * 1024  # the real archive is ~0.5 MB


class DownloadError(RuntimeError):
    """Raised when the dataset cannot be downloaded or fails an integrity check."""


def sha256_bytes(payload: bytes) -> str:
    """Return the hex SHA-256 digest of ``payload``."""
    return hashlib.sha256(payload).hexdigest()


def fetch_archive(url: str = DATASET_URL, retries: int = 3, timeout: float = 60.0) -> bytes:
    """Download the archive with bounded retries and a size guard."""
    last_error: Exception | None = None
    for attempt in range(1, retries + 1):
        try:
            response = requests.get(url, timeout=timeout)
            response.raise_for_status()
            if len(response.content) > MAX_ARCHIVE_BYTES:
                raise DownloadError(f"archive larger than {MAX_ARCHIVE_BYTES} bytes")
            return response.content
        except (requests.RequestException, DownloadError) as exc:
            last_error = exc
            LOGGER.warning("download attempt %d/%d failed: %s", attempt, retries, exc)
            time.sleep(2 * attempt)
    raise DownloadError(f"could not download {url}: {last_error}")


def extract_member(archive: bytes, member: str = CSV_MEMBER) -> bytes:
    """Extract exactly one named member from a zip archive held in memory."""
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as zf:
            names = zf.namelist()
            if member not in names:
                raise DownloadError(f"'{member}' not found in archive (members: {names})")
            return zf.read(member)
    except zipfile.BadZipFile as exc:
        raise DownloadError(f"downloaded file is not a valid zip archive: {exc}") from exc


def verify_checksum(payload: bytes, expected: str | None) -> str:
    """Return the payload digest, raising if it differs from ``expected``."""
    digest = sha256_bytes(payload)
    if expected is not None and digest != expected:
        raise DownloadError(f"SHA-256 mismatch: expected {expected}, got {digest}")
    return digest


def download_dataset(
    output: Path = DEFAULT_OUTPUT,
    provenance: Path = DEFAULT_PROVENANCE,
    force: bool = False,
) -> Path:
    """Download, verify and store the raw CSV; write a provenance record."""
    if output.exists() and not force:
        verify_checksum(output.read_bytes(), EXPECTED_CSV_SHA256)
        LOGGER.info("%s already present and verified, skipping download", output)
        return output

    archive = fetch_archive()
    csv_bytes = extract_member(archive)
    csv_digest = verify_checksum(csv_bytes, EXPECTED_CSV_SHA256)

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(csv_bytes)

    record = {
        "dataset": "AI4I 2020 Predictive Maintenance Dataset",
        "source_page": DATASET_PAGE,
        "download_url": DATASET_URL,
        "doi": DATASET_DOI,
        "license": DATASET_LICENSE,
        "synthetic": True,
        "downloaded_at": datetime.now(UTC).isoformat(),
        "archive_sha256": sha256_bytes(archive),
        "archive_bytes": len(archive),
        "csv_member": CSV_MEMBER,
        "csv_sha256": csv_digest,
        "csv_bytes": len(csv_bytes),
        "stored_at": output.as_posix(),
    }
    provenance.parent.mkdir(parents=True, exist_ok=True)
    provenance.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    LOGGER.info("saved %s (%d bytes, sha256=%s)", output, len(csv_bytes), csv_digest)
    return output


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="Download the AI4I 2020 dataset from UCI.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--provenance", type=Path, default=DEFAULT_PROVENANCE)
    parser.add_argument("--force", action="store_true", help="Re-download even if present.")
    args = parser.parse_args()
    download_dataset(output=args.output, provenance=args.provenance, force=args.force)


if __name__ == "__main__":
    main()
