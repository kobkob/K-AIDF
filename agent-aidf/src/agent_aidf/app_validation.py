"""Deterministic checks of an instant app's files, run before anything is written or started.

Python is checked with `compile()` (the parser and the byte-code compiler, so a file that compiles
is one the interpreter accepts). JSON and YAML are parsed. HTML is checked for the structure the
apps rely on: the container tags it uses must open and close in order. This is a structural check,
not an HTML validator: it does not look at attributes, and it ignores tags that may be left open
by the HTML standard (such as <p> and <li>).

The checks are cheap and need no model, so they gate every write and every start. A model may be
asked to repair a file that fails them; see review.propose_revision.
"""

from __future__ import annotations

import json
from html.parser import HTMLParser
from pathlib import Path, PurePath

import yaml

# The scaffold directory name. Defined here, not imported from project.py, which imports this
# package's instant_apps and would make an import cycle.
KAIDF_DIRNAME = ".kaidf"
APPS_DIRNAME = "apps"
# The container tags an app's HTML opens and closes. Their order is checked; nothing else is.
CHECKED_HTML_TAGS = frozenset(
    {
        "html",
        "head",
        "body",
        "main",
        "header",
        "footer",
        "nav",
        "section",
        "article",
        "aside",
        "div",
        "span",
        "form",
        "label",
        "ul",
        "ol",
        "table",
        "button",
        "select",
        "textarea",
        "script",
        "style",
    }
)


class AppSourceError(ValueError):
    """An app file does not pass its checks. The message lists each problem, one per line."""

    def __init__(self, path: str, problems: list[str]) -> None:
        self.path = path
        self.problems = list(problems)
        super().__init__(f"{path} does not validate:\n" + "\n".join(f"  - {p}" for p in problems))


def is_app_file(relative: str | PurePath) -> bool:
    """True for a file directly inside an instant app: .kaidf/apps/<id>/<file>."""
    parts = PurePath(relative).parts
    return len(parts) >= 4 and parts[-4:-2] == (KAIDF_DIRNAME, APPS_DIRNAME)


def validate_app_file(name: str, text: str) -> list[str]:
    """The problems with one file, by its name's extension. An empty list means it passes."""
    if not text.strip():
        return [f"{name} is empty"]
    suffix = Path(name).suffix.lower()
    if suffix == ".py":
        return _check_python(name, text)
    if suffix == ".json":
        return _check_json(name, text)
    if suffix in (".yaml", ".yml"):
        return _check_yaml(name, text)
    if suffix in (".html", ".htm"):
        return _check_html(name, text)
    return []


def _check_python(name: str, text: str) -> list[str]:
    try:
        compile(text, name, "exec", dont_inherit=True)
    except SyntaxError as exc:
        return [f"{name}:{exc.lineno or 0}: {exc.msg}"]
    except ValueError as exc:  # for example a null byte in the source
        return [f"{name}: {exc}"]
    return []


def _check_json(name: str, text: str) -> list[str]:
    try:
        json.loads(text)
    except ValueError as exc:
        return [f"{name}: invalid JSON: {exc}"]
    return []


def _check_yaml(name: str, text: str) -> list[str]:
    try:
        yaml.safe_load(text)
    except yaml.YAMLError as exc:
        return [f"{name}: invalid YAML: {exc}"]
    return []


class _TagOrder(HTMLParser):
    def __init__(self, name: str) -> None:
        super().__init__(convert_charrefs=True)
        self.name = name
        self.stack: list[tuple[str, int]] = []
        self.problems: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        if tag in CHECKED_HTML_TAGS:
            self.stack.append((tag, self.getpos()[0]))

    def handle_endtag(self, tag: str) -> None:
        if tag not in CHECKED_HTML_TAGS:
            return
        line = self.getpos()[0]
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()
        elif self.stack:
            open_tag, open_line = self.stack[-1]
            self.problems.append(
                f"{self.name}:{line}: </{tag}> does not match <{open_tag}> opened at line "
                f"{open_line}"
            )
        else:
            self.problems.append(f"{self.name}:{line}: </{tag}> has no open tag")

    def finish(self) -> list[str]:
        for tag, line in self.stack:
            self.problems.append(f"{self.name}:{line}: <{tag}> is never closed")
        return self.problems


def _check_html(name: str, text: str) -> list[str]:
    parser = _TagOrder(name)
    parser.feed(text)
    parser.close()
    return parser.finish()


def check_or_raise(name: str, text: str, *, path: str | None = None) -> None:
    """Raise AppSourceError when the file does not pass. `path` names it in the message."""
    problems = validate_app_file(name, text)
    if problems:
        raise AppSourceError(path or name, problems)
