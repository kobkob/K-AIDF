"""The canonical doctrine ships complete: present, substantial, and free of pending markers."""

from __future__ import annotations

import re
from pathlib import Path

import kaidf_gen

DOCTRINE_DIR = Path(kaidf_gen.__file__).parent / "templates" / "library" / "docs" / "00-overview"

CANONICAL = (
    "manifesto",
    "principles",
    "best-practices",
    "governance",
    "maturity",
    "implementation",
    "glossary",
    "decision-rights",
    "kaidf",
)

PENDING = re.compile(r"\b(TODO|TBD|FIXME|XXX)\b")


def _body_lines(path: Path) -> list[str]:
    return [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_every_canonical_doctrine_file_exists_with_a_title() -> None:
    for name in CANONICAL:
        path = DOCTRINE_DIR / f"{name}.md"
        assert path.is_file(), name
        assert _body_lines(path)[0].startswith("# "), name


def test_no_canonical_doctrine_file_is_a_stub() -> None:
    for name in CANONICAL:
        lines = _body_lines(DOCTRINE_DIR / f"{name}.md")
        assert len(lines) >= 12, f"{name} has {len(lines)} non-empty lines"


def test_no_canonical_doctrine_file_carries_a_pending_marker() -> None:
    for name in CANONICAL:
        text = (DOCTRINE_DIR / f"{name}.md").read_text(encoding="utf-8")
        assert not PENDING.search(text), name


def test_the_decision_table_rows_all_have_four_cells() -> None:
    rows = [
        line
        for line in (DOCTRINE_DIR / "decision-rights.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("|")
    ]
    assert len(rows) > 3
    assert {line.count("|") for line in rows} == {5}
