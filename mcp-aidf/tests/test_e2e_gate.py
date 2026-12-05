"""The end-to-end gate: the whole K-AIDF chain in a clean directory, with no live model.

    kob init -> kob scan -> kob model-setup -> kob mentor -> kob audit -> MCP client

Every step runs through the real command path (the same entry the `kob` script uses), in a fresh
project under a temporary directory, with HOME pointed at the same temporary directory so no
operator configuration leaks in. The model is a deterministic stand-in: it answers every chat
request with a fixed text. The gate checks the structure of each step (what files exist, what the
mentor recorded, what the audit scored, what the MCP server serves), not the words of a model.

The same chain can run against a live local model with KAIDF_E2E_LIVE=1 (the nightly benchmark
does this on a runner that has Ollama). In live mode nothing is replaced; the assertions stay
structural, so a different model answer does not fail the gate.

The generator is the sibling kobkob-kaidf-generator checkout. Without it the gate is skipped with
a message; the CI jobs check it out next to the repository.
"""

from __future__ import annotations

import importlib
import json
import os
from pathlib import Path

import pytest

import app as mcp_app

REPO = Path(__file__).resolve().parents[2]
GENERATOR_DIR = REPO / "kobkob-kaidf-generator"
LIVE = os.environ.get("KAIDF_E2E_LIVE", "").strip() == "1"
TOKEN = "e2e-gate-token-0123456789abcdef"
ANSWER = (
    "We publish the audit trail to the board every quarter, and a named person approves each "
    "release before anything goes out."
)

cli_main = importlib.import_module("agent_aidf.cli.main")
mentor = importlib.import_module("agent_aidf.mentor")
load_mentor_state = mentor.load_mentor_state


class FixedModel:
    """A deterministic chat model: the same reply to the same prompt, every time."""

    def __init__(self) -> None:
        self.calls = 0
        self.previous_response_id = None
        self.last_usage = None

    def chat(self, prompt, repo_root=None, *, instructions=None) -> str:
        self.calls += 1
        return "Deterministic reply: the mentor records the answer and asks the next question."


@pytest.fixture()
def clean_env(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("KAIDF_GENERATOR_DIR", str(GENERATOR_DIR))
    for name in ("KOB_YOLO", "AIDF_MODEL", "AIDF_OLLAMA_MODEL", "OLLAMA_MODEL", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    if LIVE:
        monkeypatch.setenv("AIDF_CHAT_PROVIDER", "ollama")
    else:
        monkeypatch.setenv("AIDF_CHAT_PROVIDER", "none")  # no runtime is contacted
    return tmp_path


@pytest.fixture()
def model(monkeypatch):
    if LIVE:
        return None
    fixed = FixedModel()
    import agent_aidf.controller as controller

    monkeypatch.setattr(controller, "build_controller", lambda: fixed)
    return fixed


@pytest.fixture(autouse=True)
def generator_available():
    if GENERATOR_DIR.joinpath("src", "kaidf_gen", "__init__.py").is_file():
        return
    message = f"sibling kobkob-kaidf-generator checkout not found at {GENERATOR_DIR}"
    # In CI the gate is required: a missing generator fails it instead of quietly skipping it.
    if os.environ.get("KAIDF_E2E_REQUIRE", "").strip() == "1":
        pytest.fail(message)
    pytest.skip(message)


def _write_source_project(project: Path) -> None:
    """A small real project for `kob scan` to read: a README, a manifest and a module."""
    (project / "src").mkdir(parents=True)
    (project / "README.md").write_text(
        "# Ledger\n\nThe ledger records every payment. A person approves each release before it "
        "is published.\n",
        encoding="utf-8",
    )
    (project / "pyproject.toml").write_text(
        '[project]\nname = "ledger"\nversion = "0.1.0"\n', encoding="utf-8"
    )
    (project / "src" / "ledger.py").write_text(
        "def record(amount):\n    return {'amount': amount}\n", encoding="utf-8"
    )


def _kob(project: Path, *args: str) -> int:
    return cli_main._run_cli(["--project", str(project), *args])


def test_the_whole_chain_runs_in_a_clean_directory(clean_env, model, capsys, monkeypatch) -> None:
    project = clean_env / "project"
    _write_source_project(project)
    scaffold = project / ".kaidf"

    # 1. kob init: the scaffold is generated from the default spec.
    assert _kob(project, "init") == 0
    assert (scaffold / "docs").is_dir()
    assert (scaffold / "README.md").is_file()

    # 2. kob scan: the project is read, and the RAG corpus and QLoRA dataset are written.
    assert _kob(project, "scan", "--yes") == 0
    assert (scaffold / "rag" / "corpus").is_dir()
    assert any((scaffold / "rag" / "corpus").rglob("*.md"))

    # 3. kob model-setup: the profile is written and validates.
    assert _kob(project, "model-setup", "init") == 0
    assert (scaffold / "model-setup.json").is_file()
    assert _kob(project, "model-setup", "check") == 0

    # 4. kob mentor: the first turn asks a question; the answer is recorded as one step.
    assert _kob(project, "mentor") == 0
    capsys.readouterr()
    before = load_mentor_state(scaffold).step_count
    assert _kob(project, "mentor", ANSWER) == 0
    after = load_mentor_state(scaffold).step_count
    assert after == before + 1
    if model is not None:
        assert model.calls >= 1  # the model was asked, and its answer was used

    # 5. kob audit: the scaffold is scored, with a per-dimension breakdown.
    capsys.readouterr()
    assert _kob(project, "audit", "--json") == 0
    audit = json.loads(capsys.readouterr().out)
    assert audit["max_score"] > 0
    assert 0 <= audit["score"] <= audit["max_score"]
    assert audit["dimensions"], "the audit reports at least one dimension"

    # 6. The MCP client: the server reads the scaffold and answers a search and a fetch.
    monkeypatch.setenv("AIDF_REPO_ROOT", str(scaffold))
    monkeypatch.setattr(mcp_app, "ACTIVE_BEARER_TOKEN", TOKEN)
    monkeypatch.setattr(mcp_app, "RATE_LIMIT_PER_MINUTE", 0)
    monkeypatch.setattr(mcp_app, "INDEX_CHECK_INTERVAL_SECONDS", 0.0)
    client = mcp_app.app.test_client()
    headers = {"Authorization": f"Bearer {TOKEN}"}

    search = client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "search", "arguments": {"query": "governance"}},
        },
    )
    assert search.status_code == 200
    results = json.loads(search.get_json()["result"]["content"][0]["text"])["results"]
    assert results, "the MCP search finds the scaffold's documents"
    doc_id = results[0]["id"]

    fetched = client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "fetch", "arguments": {"id": doc_id}},
        },
    )
    assert fetched.status_code == 200
    assert "text" in fetched.get_data(as_text=True)
