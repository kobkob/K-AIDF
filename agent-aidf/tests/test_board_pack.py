"""Board pack export: reproducible bytes, a fingerprint that tracks the repo, tamper checks."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from agent_aidf import board_pack
from agent_aidf.audit import run_audit
from agent_aidf.cli.main import main
from agent_aidf.scorecard import verify_scorecard

PACK_FILES = (
    "scorecard.json",
    "dimensions.csv",
    "executive-report.pdf",
    "board-pack-fingerprint.json",
)


def _repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / ".kaidf").mkdir(parents=True)
    (root / "README.md").write_text("# demo\n", encoding="utf-8")
    (root / "src").mkdir()
    (root / "src" / "app.py").write_text("print('hi')\n", encoding="utf-8")
    return root


def _export(root: Path, out: Path) -> dict[str, bytes]:
    board_pack.export_board_pack(run_audit(root), out)
    return {name: (out / name).read_bytes() for name in PACK_FILES}


def test_export_writes_the_four_files_and_the_pack_verifies(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    out = tmp_path / "pack"

    _export(root, out)

    assert all((out / name).is_file() for name in PACK_FILES)
    assert board_pack.verify_board_pack(out) == []
    card = json.loads((out / "scorecard.json").read_text(encoding="utf-8"))
    assert verify_scorecard(card) is True
    assert card["repo_fingerprint"]["digest_alg"] == "sha256"
    assert card["repo_fingerprint"]["files"] == 2  # README.md and src/app.py
    csv_lines = (out / "dimensions.csv").read_text(encoding="utf-8").splitlines()
    assert csv_lines[0] == "dimension_id,dimension,points,max_points,percent"
    assert len(csv_lines) == 1 + len(card["dimensions"]) == 6
    assert (out / "executive-report.pdf").read_bytes().startswith(b"%PDF")


def test_rerunning_on_an_unchanged_repository_reproduces_every_byte(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    first = _export(root, tmp_path / "pack-1")
    second = _export(root, tmp_path / "pack-2")

    assert first == second


def test_rerunning_into_the_same_directory_inside_the_repo_is_stable(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    out = root / "board"
    first = _export(root, out)

    second = _export(root, out)

    assert first == second  # the export directory is not part of the fingerprint


def test_changing_a_scored_file_changes_the_fingerprint(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    before = board_pack.repo_fingerprint(root).digest

    (root / "src" / "app.py").write_text("print('changed')\n", encoding="utf-8")

    assert board_pack.repo_fingerprint(root).digest != before


def test_a_new_file_changes_the_fingerprint(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    before = board_pack.repo_fingerprint(root).digest

    (root / "NOTES.md").write_text("added\n", encoding="utf-8")

    assert board_pack.repo_fingerprint(root).digest != before


def test_the_export_directory_never_leaks_into_the_fingerprint(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    out = root / "board"
    _export(root, out)

    recorded = json.loads((out / "board-pack-fingerprint.json").read_text(encoding="utf-8"))
    recomputed = board_pack.repo_fingerprint(root, exclude=out)

    assert recorded["repo_fingerprint"]["digest"] == recomputed.digest


def test_git_repositories_leave_ignored_files_out_of_the_fingerprint(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    (root / ".gitignore").write_text("*.secret\n", encoding="utf-8")
    (root / "keys.secret").write_text("one\n", encoding="utf-8")
    before = board_pack.repo_fingerprint(root).digest

    (root / "keys.secret").write_text("two\n", encoding="utf-8")

    assert board_pack.repo_fingerprint(root).digest == before


def test_a_plain_directory_is_fingerprinted_without_git(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    fingerprint = board_pack.repo_fingerprint(root)

    assert fingerprint.head is None
    assert fingerprint.files == 2


def test_a_tampered_artifact_is_reported(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    out = tmp_path / "pack"
    _export(root, out)

    (out / "dimensions.csv").write_text("dimension_id\nx\n", encoding="utf-8")

    problems = board_pack.verify_board_pack(out)
    assert "dimensions.csv was changed after the pack was sealed" in problems


def test_an_edited_scorecard_fails_its_own_seal(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    out = tmp_path / "pack"
    _export(root, out)
    card = json.loads((out / "scorecard.json").read_text(encoding="utf-8"))
    card["score"] = card["score"] + 1
    (out / "scorecard.json").write_text(json.dumps(card), encoding="utf-8")

    problems = board_pack.verify_board_pack(out)

    assert any(problem.startswith("scorecard.json") for problem in problems)


def test_an_edited_fingerprint_file_fails_its_own_seal(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    out = tmp_path / "pack"
    _export(root, out)
    manifest = json.loads((out / "board-pack-fingerprint.json").read_text(encoding="utf-8"))
    manifest["repo_fingerprint"]["files"] = 0
    (out / "board-pack-fingerprint.json").write_text(json.dumps(manifest), encoding="utf-8")

    problems = board_pack.verify_board_pack(out)

    assert any("does not match its own seal" in problem for problem in problems)


def test_the_scorecard_keeps_its_schema_and_canonical_seal(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    out = tmp_path / "pack"
    _export(root, out)
    card = json.loads((out / "scorecard.json").read_text(encoding="utf-8"))

    # Readers of the v0.7 scorecard key on the schema and the canonical form; both are kept.
    assert card["schema"] == "kaidf-amm-scorecard/1"
    assert card["integrity"]["canonical"] == "json-sorted-keys-utf8"
    assert "repo_fingerprint" in card


def test_cli_export_board_pack_writes_the_pack(tmp_path: Path, capsys, monkeypatch) -> None:
    root = _repo(tmp_path)
    out = tmp_path / "pack"
    monkeypatch.setattr(sys, "argv", ["kob", "audit", str(root), "--export-board-pack", str(out)])

    assert main() in (0, 1)  # the score decides the exit code, not the export
    assert all((out / name).is_file() for name in PACK_FILES)
    assert "Board pack written to" in capsys.readouterr().err


@pytest.mark.parametrize("name", PACK_FILES)
def test_every_pack_file_is_non_empty(tmp_path: Path, name: str) -> None:
    root = _repo(tmp_path)
    out = tmp_path / "pack"
    _export(root, out)

    assert (out / name).stat().st_size > 0
