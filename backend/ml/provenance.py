"""Run identity and file fingerprints shared by the pipelines (ml/) and the API's integrity checks (app/).

Standard library only, so the API can import it without the ML stack.

Text artifacts (CSV, JSON) are fingerprinted with line endings normalised to LF. The repository stores them
with LF (.gitattributes), but a run made on Windows writes CRLF; hashing raw bytes would make a run's own
recorded hashes stop matching after a commit and a fresh clone. Runs also write LF from now on, so the
artifacts are byte-identical across platforms.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

TEXT_SUFFIXES = {".csv", ".json", ".txt", ".geojson", ".md"}
PART_A_MANIFEST = "run_manifest.json"
PART_B_MANIFEST = "air_run_manifest.json"
CODE_DIR = Path(__file__).resolve().parent


def file_sha256(path: Path) -> str:
    """SHA-256 of a file; text files are hashed with CRLF normalised to LF."""
    path = Path(path)
    digest = hashlib.sha256()
    if path.suffix.lower() in TEXT_SUFFIXES:
        digest.update(path.read_bytes().replace(b"\r\n", b"\n"))
        return digest.hexdigest()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def normalise_line_endings(paths) -> int:
    """Rewrite text files with LF line endings. Returns how many files changed."""
    changed = 0
    for path in paths:
        path = Path(path)
        if path.suffix.lower() not in TEXT_SUFFIXES or not path.is_file():
            continue
        data = path.read_bytes()
        if b"\r\n" in data:
            path.write_bytes(data.replace(b"\r\n", b"\n"))
            changed += 1
    return changed


def combined_sha256(hashes: dict[str, str | None]) -> str:
    """One fingerprint for a set of named hashes (order-independent)."""
    digest = hashlib.sha256()
    for name in sorted(hashes):
        digest.update(f"{name}\0{hashes[name] or ''}\n".encode("utf-8"))
    return digest.hexdigest()


def code_fingerprint(code_dir: Path | None = None) -> dict:
    """Hashes of the pipeline source (ml/*.py) that produced a run."""
    root = Path(code_dir or CODE_DIR)
    files = {p.name: file_sha256(p) for p in sorted(root.glob("*.py"))}
    return {"files": files, "combined": combined_sha256(files)}


def run_id(part: str, run_at_utc: str, output_hashes: dict[str, str | None]) -> str:
    """Readable, content-addressed run identifier, e.g. ``A-20261204T021400Z-3f9c2a1b7d``."""
    stamp = datetime.fromisoformat(run_at_utc.replace("Z", "+00:00")).strftime("%Y%m%dT%H%M%SZ")
    return f"{part}-{stamp}-{combined_sha256(output_hashes)[:10]}"


def read_manifest(directory: Path, name: str) -> dict | None:
    path = Path(directory) / name
    if not path.exists():
        return None
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"_unreadable": True}
    return value if isinstance(value, dict) else {"_unreadable": True}


def verify_hashes(directory: Path, recorded: dict[str, str | None]) -> tuple[list[str], list[str]]:
    """Compare recorded output hashes with the files in ``directory``. Returns (changed, missing)."""
    changed, missing = [], []
    for name, digest in sorted((recorded or {}).items()):
        path = Path(directory) / name
        if not path.exists():
            missing.append(name)
        elif digest and file_sha256(path) != digest:
            changed.append(name)
    return changed, missing
