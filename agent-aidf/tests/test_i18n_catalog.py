"""The translation catalog and the locale fallbacks.

The template (locale/agent_aidf.pot) must hold every message the code asks to translate, or a
translator never sees it. A missing catalog or a partial one must fall back to the English source
text, message by message, and never fail.
"""

from __future__ import annotations

import ast
import gettext
import shutil
import subprocess
from pathlib import Path

import pytest

from agent_aidf import i18n

PACKAGE = Path(i18n.__file__).resolve().parent
TEMPLATE = PACKAGE / "locale" / "agent_aidf.pot"
TRANSLATION_CALLS = frozenset({"_", "gettext_"})


def _source_messages() -> set[str]:
    found: set[str] = set()
    for path in PACKAGE.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            func = node.func
            name = func.id if isinstance(func, ast.Name) else None
            first = node.args[0]
            if name in TRANSLATION_CALLS and isinstance(first, ast.Constant):
                if isinstance(first.value, str):
                    found.add(first.value)
    return found


def _po_entries(text: str) -> list[tuple[str, str]]:
    """(msgid, msgstr) pairs of a .po or .pot file, continuation lines joined."""
    entries: list[tuple[str, str]] = []
    keyword: str | None = None
    parts: list[str] = []
    msgid = ""

    def flush() -> None:
        nonlocal keyword, parts, msgid
        if keyword == "msgstr":
            entries.append((msgid, "".join(parts)))
        keyword, parts = None, []

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            flush()
            continue
        if line.startswith("msgid "):
            flush()
            keyword, parts = "msgid", [ast.literal_eval(line[len("msgid ") :])]
            msgid = ""
        elif line.startswith("msgstr "):
            if keyword == "msgid":
                msgid = "".join(parts)
            keyword, parts = "msgstr", [ast.literal_eval(line[len("msgstr ") :])]
        elif line.startswith('"'):
            parts.append(ast.literal_eval(line))
    flush()
    return entries


def test_the_template_holds_every_message_the_code_translates() -> None:
    catalog = {msgid for msgid, _ in _po_entries(TEMPLATE.read_text(encoding="utf-8")) if msgid}

    missing = sorted(_source_messages() - catalog)

    assert missing == [], "run xgettext again; these messages are not in the template: " + repr(
        missing[:5]
    )


def test_the_template_has_no_message_the_code_no_longer_asks_for() -> None:
    catalog = {msgid for msgid, _ in _po_entries(TEMPLATE.read_text(encoding="utf-8")) if msgid}

    stale = sorted(catalog - _source_messages())

    assert stale == [], "these messages are no longer in the code: " + repr(stale[:5])


def test_a_locale_without_a_catalog_shows_the_english_source_text() -> None:
    translation = gettext.translation(
        i18n.DOMAIN, localedir="/nonexistent-locale-dir", languages=["pt_BR"], fallback=True
    )

    assert translation.gettext("Model: {model}") == "Model: {model}"
    assert translation.gettext("Project Status") == "Project Status"


@pytest.mark.skipif(shutil.which("msgfmt") is None, reason="msgfmt (gettext) is not installed")
def test_a_partial_catalog_translates_what_it_has_and_falls_back_for_the_rest(tmp_path) -> None:
    po_dir = tmp_path / "pt_BR" / "LC_MESSAGES"
    po_dir.mkdir(parents=True)
    po = po_dir / "agent_aidf.po"
    po.write_text(
        'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
        'msgid "Project Status"\nmsgstr "Estado do projeto"\n\n'
        'msgid "Model: {model}"\nmsgstr ""\n',
        encoding="utf-8",
    )
    subprocess.run(
        ["msgfmt", "-o", str(po_dir / "agent_aidf.mo"), str(po)], check=True, capture_output=True
    )

    translation = gettext.translation(
        i18n.DOMAIN, localedir=str(tmp_path), languages=["pt_BR"], fallback=True
    )

    assert translation.gettext("Project Status") == "Estado do projeto"
    # An empty msgstr is untranslated: the English text is shown, not an empty line.
    assert translation.gettext("Model: {model}") == "Model: {model}"
    # A message the catalog does not know at all falls back as well.
    assert translation.gettext("Never translated here") == "Never translated here"


def test_the_package_translation_is_reachable_and_falls_back_by_default() -> None:
    # No compiled catalog ships yet (translations land after the RC): the active translation
    # is the English source text for every message.
    assert i18n.gettext_("Project Status") == "Project Status"
