"""Board pack: one audit run exported as a set of files that can be verified later.

``kob audit --export-board-pack DIR`` writes four files from a single audit result:

- ``scorecard.json``: the KAIDF-AMM scorecard, sealed, with the repository fingerprint embedded;
- ``dimensions.csv``: one row per KAIDF-AMM dimension;
- ``executive-report.pdf``: the executive PDF, with the repository fingerprint on its last line;
- ``board-pack-fingerprint.json``: the repository fingerprint and the SHA-256 of each file above,
  sealed, so the pack is checkable from its own contents.

The repository fingerprint is the SHA-256 of a manifest: the ``HEAD`` commit, then one
``<sha256>  <path>`` line per file the repository holds (tracked and untracked, ignored files
excluded). The manifest uses the ``sha256sum`` layout, so a reader can re-derive it with standard
tools. The export directory is left out of it, so exporting into the repository does not change
the fingerprint of the next export. Re-running on an unchanged repository reproduces every file
byte for byte; changing any file changes the fingerprint.

Nothing here calls a network service.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .audit import AuditResult
from .crypto_agility import canonical_json, parse_envelope
from .pdf_report import render_pdf
from .scorecard import build_scorecard, scorecard_pdf_lines, seal_card, verify_scorecard

SCHEMA = "kaidf-board-pack/1"
SCORECARD_FILE = "scorecard.json"
DIMENSIONS_FILE = "dimensions.csv"
PDF_FILE = "executive-report.pdf"
FINGERPRINT_FILE = "board-pack-fingerprint.json"
ARTIFACT_FILES = (SCORECARD_FILE, DIMENSIONS_FILE, PDF_FILE)
_SKIP_DIRS = frozenset({".git", ".venv", "venv", "node_modules", "__pycache__"})


@dataclass(frozen=True)
class RepoFingerprint:
    digest: str
    files: int
    head: str | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "digest_alg": "sha256",
            "digest": self.digest,
            "files": self.files,
            "head": self.head,
        }


def _git(root: Path, *args: str) -> bytes | None:
    try:
        completed = subprocess.run(["git", *args], cwd=root, capture_output=True, check=False)
    except OSError:
        return None
    return completed.stdout if completed.returncode == 0 else None


def _head(root: Path) -> str | None:
    out = _git(root, "rev-parse", "--verify", "--quiet", "HEAD")
    return out.decode("utf-8").strip() if out else None


def _is_within(path: Path, directory: Path | None) -> bool:
    return directory is not None and path.resolve().is_relative_to(directory)


def _repo_files(root: Path, exclude: Path | None) -> list[str]:
    listed = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    if listed is not None:
        names = {name for name in listed.decode("utf-8", "surrogateescape").split("\0") if name}
    else:
        names = set()
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = sorted(d for d in dirnames if d not in _SKIP_DIRS)
            for filename in filenames:
                names.add(Path(dirpath, filename).relative_to(root).as_posix())
    kept = []
    for name in names:
        target = root / name
        if target.is_symlink() or not target.is_file() or _is_within(target, exclude):
            continue
        kept.append(name)
    return sorted(kept)


def repo_fingerprint(root: str | Path, *, exclude: str | Path | None = None) -> RepoFingerprint:
    """The SHA-256 fingerprint of the repository state under ``root``, minus ``exclude``."""
    base = Path(root).resolve()
    skip = Path(exclude).resolve() if exclude is not None else None
    head = _head(base)
    files = _repo_files(base, skip)
    lines = [f"head {head or '-'}\n"]
    for name in files:
        content = hashlib.sha256((base / name).read_bytes()).hexdigest()
        lines.append(f"{content}  {name}\n")
    manifest = "".join(lines).encode("utf-8", "surrogateescape")
    return RepoFingerprint(hashlib.sha256(manifest).hexdigest(), len(files), head)


def _dimensions_csv(card: dict[str, Any]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["dimension_id", "dimension", "points", "max_points", "percent"])
    for dimension in card["dimensions"]:
        writer.writerow(
            [
                dimension["id"],
                dimension["name"],
                dimension["points"],
                dimension["max_points"],
                dimension["percent"],
            ]
        )
    return buffer.getvalue().encode("utf-8")


def export_board_pack(result: AuditResult, out_dir: str | Path) -> dict[str, Path]:
    """Write the four board-pack files into ``out_dir`` and return their paths by name."""
    root = Path(result.repo_path).resolve()
    out = Path(out_dir).expanduser().resolve()
    out.mkdir(parents=True, exist_ok=True)

    fingerprint = repo_fingerprint(root, exclude=out)
    body = {key: value for key, value in build_scorecard(result).items() if key != "integrity"}
    body["repo_fingerprint"] = fingerprint.to_dict()
    card = seal_card(body)

    pdf_rows = [
        *scorecard_pdf_lines(card),
        ("", 10, False),
        (f"Repository fingerprint (sha256): {fingerprint.digest}", 8, False),
    ]
    artifacts = {
        SCORECARD_FILE: (json.dumps(card, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
        DIMENSIONS_FILE: _dimensions_csv(card),
        PDF_FILE: render_pdf(pdf_rows, title="KAIDF-AMM Board Pack"),
    }
    written: dict[str, Path] = {}
    for name, data in artifacts.items():
        (out / name).write_bytes(data)
        written[name] = out / name

    manifest = {
        "schema": SCHEMA,
        "repo_fingerprint": fingerprint.to_dict(),
        "artifacts": {
            name: {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
            for name, data in artifacts.items()
        },
    }
    (out / FINGERPRINT_FILE).write_bytes(
        (json.dumps(seal_card(manifest), ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )
    written[FINGERPRINT_FILE] = out / FINGERPRINT_FILE
    return written


def verify_board_pack(out_dir: str | Path) -> list[str]:
    """Problems found in an exported pack. An empty list means the pack is internally consistent.

    Checks the fingerprint file's seal, the SHA-256 of every artifact it names, and the scorecard's
    own seal. It does not re-read the repository: that would need the repository, not the pack.
    """
    directory = Path(out_dir)
    problems: list[str] = []
    try:
        manifest = json.loads((directory / FINGERPRINT_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return [f"{FINGERPRINT_FILE} is missing or unreadable: {exc}"]
    if not isinstance(manifest, dict) or "integrity" not in manifest:
        return [f"{FINGERPRINT_FILE} carries no integrity envelope"]
    body = {key: value for key, value in manifest.items() if key != "integrity"}
    try:
        envelope = parse_envelope(manifest["integrity"]["envelope"])
    except (KeyError, TypeError, ValueError):
        return [f"{FINGERPRINT_FILE} has a damaged integrity envelope"]
    if not envelope.verify(canonical_json(body)):
        problems.append(f"{FINGERPRINT_FILE} does not match its own seal")

    for name, expected in manifest.get("artifacts", {}).items():
        try:
            data = (directory / name).read_bytes()
        except OSError:
            problems.append(f"{name} is missing")
            continue
        if hashlib.sha256(data).hexdigest() != expected.get("sha256"):
            problems.append(f"{name} was changed after the pack was sealed")

    try:
        card = json.loads((directory / SCORECARD_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        problems.append(f"{SCORECARD_FILE} is unreadable")
    else:
        if not verify_scorecard(card):
            problems.append(f"{SCORECARD_FILE} does not match its own seal")
    return problems
