from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent_aidf import app_validation as av
from agent_aidf import instant_apps as ia
from agent_aidf import review as rv
from agent_aidf import tools


@pytest.fixture()
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    (root / ".kaidf").mkdir(parents=True)
    return root


@pytest.fixture()
def scaffold(project: Path) -> Path:
    return project / ".kaidf"


def _web_app(scaffold: Path, app_id: str = "demo-app") -> ia.InstantApp:
    app, _ = ia.ensure_persistent_instant_app(scaffold, app_id=app_id, kind="web")
    return app


def _log_events(scaffold: Path) -> list[dict]:
    log = scaffold / tools.ACTION_LOG_NAME
    if not log.exists():
        return []
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


# --- the checks themselves ----------------------------------------------------------------


def test_the_templates_the_mentor_writes_pass_the_checks(scaffold: Path) -> None:
    app = _web_app(scaffold)

    for name in ("index.html", "main.py"):
        assert av.validate_app_file(name, (app.root / name).read_text(encoding="utf-8")) == []


def test_a_python_error_is_reported_with_its_line() -> None:
    problems = av.validate_app_file("main.py", "x = 1\ny = (\n")

    assert len(problems) == 1
    assert problems[0].split(":")[0] == "main.py"
    assert problems[0].split(":")[1].isdigit()  # the line the parser reports


def test_invalid_json_and_yaml_are_reported() -> None:
    assert av.validate_app_file("brief.json", '{"a": 1,}')[0].startswith("brief.json: invalid JSON")
    assert av.validate_app_file("cfg.yaml", "a: [1, 2\n")[0].startswith("cfg.yaml: invalid YAML")


def test_valid_json_and_yaml_pass() -> None:
    assert av.validate_app_file("brief.json", '{"a": [1, 2]}') == []
    assert av.validate_app_file("cfg.yml", "a:\n  - 1\n") == []


def test_html_with_a_crossed_container_is_reported_with_both_lines() -> None:
    html = "<div>\n  <span>x</div>\n</span>\n"

    problems = av.validate_app_file("index.html", html)

    assert any("</div> does not match <span> opened at line 2" in p for p in problems)
    assert any("<div> is never closed" in p for p in problems)


def test_html_with_an_unclosed_section_is_reported() -> None:
    problems = av.validate_app_file("index.html", "<main>\n<section>\n</main>\n")

    assert any("does not match <section>" in p for p in problems)


def test_html_script_content_is_not_read_as_markup() -> None:
    html = "<html><body><script>if (a < b && c > d) { x = '</div>'; }</script></body></html>"

    assert av.validate_app_file("index.html", html) == []


def test_an_empty_file_fails() -> None:
    assert av.validate_app_file("index.html", "  \n") == ["index.html is empty"]


def test_files_without_a_checker_are_not_refused() -> None:
    assert av.validate_app_file("notes.md", "anything at all {{{") == []


def test_is_app_file_matches_only_direct_children_of_an_app() -> None:
    assert av.is_app_file(".kaidf/apps/demo/index.html")
    assert not av.is_app_file("docs/apps/demo/index.html")
    assert not av.is_app_file(".kaidf/apps/demo")
    assert not av.is_app_file(".kaidf/apps/demo/sub/index.html")


# --- writes ---------------------------------------------------------------------------------


def test_a_valid_app_file_is_written_through_the_write_action(project: Path) -> None:
    action = tools.ProposedAction(
        kind="write_file",
        path=".kaidf/apps/demo/index.html",
        content="<!doctype html><html><body><main>ok</main></body></html>",
    )

    tools.apply_write_action(project, action)

    assert (project / action.path).read_text(encoding="utf-8") == action.content


def test_an_invalid_app_file_is_refused_and_nothing_is_written(
    project: Path, scaffold: Path
) -> None:
    target = project / ".kaidf/apps/demo/index.html"
    target.parent.mkdir(parents=True)
    target.write_text("<main>kept</main>", encoding="utf-8")
    action = tools.ProposedAction(
        kind="write_file", path=".kaidf/apps/demo/index.html", content="<main><div></main>"
    )

    with pytest.raises(tools.UnsafeActionPathError, match="does not validate"):
        tools.apply_write_action(project, action)

    assert target.read_text(encoding="utf-8") == "<main>kept</main>"
    events = _log_events(scaffold)
    assert events[-1]["event"] == "app_source_refused"
    assert events[-1]["path"] == ".kaidf/apps/demo/index.html"


def test_a_template_that_does_not_validate_writes_nothing(scaffold: Path, monkeypatch) -> None:
    app = _web_app(scaffold)

    def snapshot() -> dict[str, str | None]:
        out: dict[str, str | None] = {}
        for name in ("index.html", "main.py", ia.MENTOR_BRIEF_FILENAME):
            path = app.root / name
            out[name] = path.read_text(encoding="utf-8") if path.exists() else None
        return out

    before = snapshot()
    monkeypatch.setattr(ia, "_render_web_main", lambda app, brief: "def main(:\n")

    with pytest.raises(av.AppSourceError, match="main.py"):
        ia.apply_mentor_update(
            scaffold,
            app.app_id,
            step=2,
            category="scope",
            question="q",
            answer="an answer that goes into the brief",
            mentor_reply="reply",
        )

    assert snapshot() == before


def test_an_app_that_does_not_validate_is_not_started(scaffold: Path, monkeypatch) -> None:
    app = _web_app(scaffold)
    (app.root / "main.py").write_text("def main(:\n", encoding="utf-8")
    started: list[tuple] = []

    def no_popen(*args, **kwargs):
        started.append(args)
        raise AssertionError("no process must start")

    monkeypatch.setattr(ia.subprocess, "Popen", no_popen)

    with pytest.raises(av.AppSourceError, match="main.py:1"):
        ia.run_instant_app(scaffold, app.app_id, port=0)

    assert started == []
    assert _log_events(scaffold)[-1]["event"] == "app_start_refused"


# --- bounded self-repair in kob review -----------------------------------------------------

GOOD_HTML = "<!doctype html><html><body><main>fixed</main></body></html>"
BAD_HTML = "<!doctype html><html><body><main><div></main></body></html>"


def _reply(body: str) -> str:
    return f"{rv.REVISION_OPEN}\n{body}\n{rv.REVISION_CLOSE}"


def _app_file(project: Path, content: str = "<main>old</main>") -> str:
    target = project / ".kaidf/apps/demo/index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return ".kaidf/apps/demo/index.html"


def test_a_valid_revision_takes_one_model_call(project: Path) -> None:
    path = _app_file(project)
    calls: list[str] = []

    def ask(prompt: str, instructions: str) -> str:
        calls.append(prompt)
        return _reply(GOOD_HTML)

    proposal = rv.propose_revision(project, path, "fix the markup", ask)

    assert len(calls) == 1
    assert proposal.revised == GOOD_HTML


def test_a_broken_revision_is_repaired_with_the_exact_diagnostic(project: Path) -> None:
    path = _app_file(project)
    prompts: list[str] = []
    replies = iter([_reply(BAD_HTML), _reply(GOOD_HTML)])

    def ask(prompt: str, instructions: str) -> str:
        prompts.append(prompt)
        return next(replies)

    proposal = rv.propose_revision(project, path, "fix the markup", ask)

    assert len(prompts) == 2
    assert "Your revision does not pass the file checks" in prompts[1]
    assert "does not match <div>" in prompts[1] or "</main> does not match <div>" in prompts[1]
    assert proposal.revised == GOOD_HTML
    assert (project / path).read_text(encoding="utf-8") == "<main>old</main>"


def test_a_revision_that_stays_broken_is_refused_after_two_repairs(project: Path) -> None:
    path = _app_file(project)
    calls: list[str] = []

    def ask(prompt: str, instructions: str) -> str:
        calls.append(prompt)
        return _reply(BAD_HTML)

    with pytest.raises(rv.AppSourceRefused, match="after 2 repair attempts"):
        rv.propose_revision(project, path, "fix the markup", ask)

    assert len(calls) == 3  # the first revision and two repairs
    assert (project / path).read_text(encoding="utf-8") == "<main>old</main>"


def test_a_reply_without_the_file_counts_as_an_attempt(project: Path) -> None:
    path = _app_file(project)
    replies = iter([_reply(BAD_HTML), "no tags here", _reply(GOOD_HTML)])

    proposal = rv.propose_revision(project, path, "fix", lambda p, i: next(replies))

    assert proposal.revised == GOOD_HTML


def test_files_outside_an_app_are_not_checked_or_repaired(project: Path) -> None:
    doc = project / "docs" / "notes.py"
    doc.parent.mkdir(parents=True)
    doc.write_text("x = 1\n", encoding="utf-8")
    calls: list[str] = []

    def ask(prompt: str, instructions: str) -> str:
        calls.append(prompt)
        return _reply("def broken(:\n")

    proposal = rv.propose_revision(project, "docs/notes.py", "change", ask)

    assert len(calls) == 1
    assert proposal.revised == "def broken(:\n"
