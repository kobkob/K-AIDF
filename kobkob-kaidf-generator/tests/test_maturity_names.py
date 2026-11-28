"""The five KAIDF-AMM maturity levels have one spelling everywhere, in the same order."""

from __future__ import annotations

import json
import re
from pathlib import Path

import kaidf_gen

PACKAGE = Path(kaidf_gen.__file__).parent
LIBRARY = PACKAGE / "templates" / "library" / "docs"
MATURITY_DOC = LIBRARY / "00-overview" / "maturity.md"
LEVEL_DOCS = sorted((LIBRARY / "10-maturity-model" / "levels").glob("*.md"))
SCHEMA = PACKAGE / "schemas" / "kaidf-spec.schema.json"
ROOT_MANIFESTO = Path(__file__).resolve().parents[2] / "MANIFESTO.md"

RETIRED_SPELLINGS = ("Conscious", "Structured", "Integrated", "Aware")

MATURITY_HEADING = re.compile(r"^#{2,3} Level \d — (\w+)$", re.MULTILINE)


def _schema_levels() -> list[str]:
    """The maturity_level enum, the canonical list the rest of the framework must match."""
    found: list[list[str]] = []

    def walk(node: object) -> None:
        if isinstance(node, dict):
            level = node.get("maturity_level")
            if isinstance(level, dict) and level.get("enum"):
                found.append(list(level["enum"]))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    walk(json.loads(SCHEMA.read_text(encoding="utf-8")))
    assert found, "the schema declares no maturity_level enum"
    return found[0]


def test_the_maturity_document_lists_the_schema_levels_in_order() -> None:
    text = MATURITY_DOC.read_text(encoding="utf-8")

    names = [name.lower() for name in MATURITY_HEADING.findall(text)]

    assert names == _schema_levels()


def test_the_level_documents_use_the_schema_levels_in_order() -> None:
    titles = [path.read_text(encoding="utf-8").splitlines()[0] for path in LEVEL_DOCS]

    assert [title.lstrip("# ").strip().lower() for title in titles] == _schema_levels()


def test_the_root_manifesto_uses_the_same_five_levels() -> None:
    if not ROOT_MANIFESTO.is_file():
        return  # a packaged copy of the generator carries no root manifesto
    text = ROOT_MANIFESTO.read_text(encoding="utf-8")

    names = [name.lower() for name in re.findall(r"^## Level \d — (\w+)$", text, re.MULTILINE)]

    assert names == _schema_levels()


def test_no_retired_spelling_remains_in_the_maturity_documents() -> None:
    texts = [MATURITY_DOC.read_text(encoding="utf-8")]
    if ROOT_MANIFESTO.is_file():
        texts.append(ROOT_MANIFESTO.read_text(encoding="utf-8"))

    for text in texts:
        for retired in RETIRED_SPELLINGS:
            assert retired not in text, retired
