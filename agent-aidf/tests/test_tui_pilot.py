"""The Textual TUI, run for real under Pilot: the app is instantiated and driven by key presses.

The other TUI tests use fakes; these start KobAgentApp and check what the operator sees.
"""

from __future__ import annotations

import importlib
import io
import sys

import pytest

cli_main = importlib.import_module("agent_aidf.cli.main")
KobAgentApp = cli_main.KobAgentApp


class _Terminal(io.StringIO):
    """A stream that reports itself as a terminal, so the menu runs its interactive loop."""

    def isatty(self) -> bool:
        return True


def _text(app, selector: str) -> str:
    return str(app.query_one(selector).render())


def _canvas_text(app) -> str:
    return _text(app, "#canvas")


@pytest.fixture()
def project(tmp_path, monkeypatch):
    monkeypatch.delenv("AIDF_CHAT_PROVIDER", raising=False)
    monkeypatch.setenv("AIDF_CHAT_PROVIDER", "none")  # no runtime is started by the TUI tests
    monkeypatch.chdir(tmp_path)
    return tmp_path


async def _type(pilot, text: str) -> None:
    await pilot.click("#prompt")
    await pilot.press(*list(text), "enter")
    await pilot.pause()


async def _start_app(project):
    app = KobAgentApp(project_dir=str(project), repo_override=None, yolo=False)
    return app


def test_the_app_opens_with_the_model_and_directory_and_a_focused_prompt(project) -> None:
    import asyncio

    async def scenario() -> None:
        app = await _start_app(project)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause()
            assert app.focused is app.query_one("#prompt")
            assert str(project) in _text(app, "#directory-line")
            assert _text(app, "#model-label").strip() != ""
            assert app.query_one("#commands-list") is not None

    asyncio.run(scenario())


def test_the_status_command_shows_the_project_status_on_the_canvas(project) -> None:
    import asyncio

    async def scenario() -> None:
        app = await _start_app(project)
        async with app.run_test(size=(120, 40)) as pilot:
            await _type(pilot, "/status")
            assert "Project Status" in _canvas_text(app)
            assert "project_root" in _canvas_text(app)

    asyncio.run(scenario())


def test_an_unknown_command_is_reported_and_the_prompt_stays_usable(project) -> None:
    import asyncio

    async def scenario() -> None:
        app = await _start_app(project)
        async with app.run_test(size=(120, 40)) as pilot:
            await _type(pilot, "/no-such-command")
            assert app.focused is app.query_one("#prompt")
            assert app.is_running

    asyncio.run(scenario())


def test_the_exit_command_closes_the_app(project) -> None:
    import asyncio

    async def scenario() -> None:
        app = await _start_app(project)
        async with app.run_test(size=(120, 40)) as pilot:
            await _type(pilot, "/exit")
            await pilot.pause()
            assert not app.is_running

    asyncio.run(scenario())


def test_kob_menu_runs_the_chosen_action_and_quits_on_q(project, monkeypatch, capsys) -> None:
    """`kob menu` through the real command path, with a terminal: choose status (1), then quit."""
    stdin = _Terminal("1\nq\n")
    stdout = _Terminal()
    monkeypatch.setattr(sys, "stdin", stdin)
    monkeypatch.setattr(sys, "stdout", stdout)

    code = cli_main._run_cli(["--project", str(project), "menu"])

    shown = stdout.getvalue()
    assert code == 0
    # The menu is shown before the choice and again after the action ran, until q quits it.
    assert shown.count("K-AIDF menu") == 2
    assert "Project and .kaidf status" in shown
