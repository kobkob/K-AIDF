from __future__ import annotations

import importlib
import sys

import pytest

from agent_aidf.generator_bridge import GENERATOR_DIR_ENV

# `agent_aidf.cli` re-exports a function named `main`, so the module is imported by name.
cli_main = importlib.import_module("agent_aidf.cli.main")


@pytest.fixture()
def no_generator(monkeypatch):
    """The generator cannot be imported and no checkout is configured."""
    monkeypatch.setitem(sys.modules, "kaidf_gen", None)
    monkeypatch.delenv(GENERATOR_DIR_ENV, raising=False)


def test_init_without_the_generator_exits_2_with_a_message_and_no_traceback(
    tmp_path, capsys, no_generator
) -> None:
    code = cli_main._run_cli(["--project", str(tmp_path), "init"])

    captured = capsys.readouterr()
    assert code == 2
    assert "kob init: The K-AIDF generator is not installed" in captured.err
    assert GENERATOR_DIR_ENV in captured.err
    assert "Traceback" not in captured.err
    assert not (tmp_path / ".kaidf").exists()
