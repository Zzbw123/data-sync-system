"""Hash helpers for data-version evidence."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path


def compute_sha256(file_path: Path) -> str:
    """Compute a stable SHA256 digest for a file."""

    digest = sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

