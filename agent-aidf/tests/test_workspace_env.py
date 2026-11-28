"""kob reads the workspace .env, with the environment taking precedence, the way the scripts do."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from agent_aidf.workspace_env import find_workspace_root, load_workspace_env, parse_env_file


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch: pytest.MonkeyPatch):
    for name in ("AIDF_MODEL", "OLLAMA_HOST", "KAIDF_WORKSPACE_ROOT", "AIDF_CHAT_TIMEOUT_SECONDS"):
        monkeypatch.delenv(name, raising=False)


def _workspace(tmp_path: Path, env_text: str) -> Path:
    root = tmp_path / "workspace"
    root.mkdir()
    (root / "docker-compose.local.yml").write_text("services: {}\n", encoding="utf-8")
    (root / ".env").write_text(env_text, encoding="utf-8")
    return root


def test_the_workspace_env_is_loaded_from_a_directory_inside_the_workspace(tmp_path: Path) -> None:
    root = _workspace(tmp_path, "AIDF_MODEL=olmo-3:7b\nOLLAMA_HOST=http://localhost:11434\n")
    nested = root / "projects" / "demo"
    nested.mkdir(parents=True)

    loaded = load_workspace_env(nested)

    assert loaded == root / ".env"
    assert os.environ["AIDF_MODEL"] == "olmo-3:7b"
    assert os.environ["OLLAMA_HOST"] == "http://localhost:11434"


def test_a_variable_already_in_the_environment_is_never_overwritten(
    tmp_path: Path, monkeypatch
) -> None:
    root = _workspace(tmp_path, "AIDF_MODEL=from-file\n")
    monkeypatch.setenv("AIDF_MODEL", "from-shell")

    load_workspace_env(root)

    assert os.environ["AIDF_MODEL"] == "from-shell"


def test_an_empty_variable_counts_as_unset(tmp_path: Path, monkeypatch) -> None:
    root = _workspace(tmp_path, "AIDF_MODEL=from-file\n")
    monkeypatch.setenv("AIDF_MODEL", "")

    load_workspace_env(root)

    assert os.environ["AIDF_MODEL"] == "from-file"


def test_outside_a_workspace_nothing_is_read(tmp_path: Path) -> None:
    project = tmp_path / "plain"
    project.mkdir()
    (project / ".env").write_text("AIDF_MODEL=ignored\n", encoding="utf-8")

    assert find_workspace_root(project) is None
    assert load_workspace_env(project) is None
    assert "AIDF_MODEL" not in os.environ


def test_the_explicit_workspace_variable_names_the_root(tmp_path: Path, monkeypatch) -> None:
    root = _workspace(tmp_path, "OLLAMA_HOST=http://ollama:11434\n")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.setenv("KAIDF_WORKSPACE_ROOT", str(root))

    assert find_workspace_root(elsewhere) == root.resolve()
    load_workspace_env(elsewhere)
    assert os.environ["OLLAMA_HOST"] == "http://ollama:11434"


def test_parsing_skips_comments_and_removes_one_pair_of_quotes() -> None:
    text = (
        "# a comment\n"
        "\n"
        'export AIDF_MODEL="olmo-3:7b"\n'
        "OLLAMA_HOST='http://localhost:11434'\n"
        "NOT_A_PAIR\n"
        "EMPTY=\n"
        "KEEP=a=b\n"
    )

    assert parse_env_file(text) == {
        "AIDF_MODEL": "olmo-3:7b",
        "OLLAMA_HOST": "http://localhost:11434",
        "EMPTY": "",
        "KEEP": "a=b",
    }
