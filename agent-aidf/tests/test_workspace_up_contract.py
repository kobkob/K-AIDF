"""The workspace stack keeps the model in its Ollama volume and tells kob the same settings the
scripts write. These checks read the files of the workspace; they do not start Docker."""

from __future__ import annotations

import re
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[2]
SCRIPT = (WORKSPACE / "scripts" / "workspace-up.sh").read_text(encoding="utf-8")
COMPOSE = (WORKSPACE / "docker-compose.local.yml").read_text(encoding="utf-8")
ENV_EXAMPLE = (WORKSPACE / ".env.example").read_text(encoding="utf-8")


def test_the_write_only_variable_is_gone_everywhere() -> None:
    for text in (SCRIPT, COMPOSE, ENV_EXAMPLE):
        assert "KAIDF_LOCAL_INFERENCE" not in text


def test_the_model_is_written_to_the_workspace_env_that_kob_reads() -> None:
    assert re.search(r'set_env_var "AIDF_MODEL" "\$\{MODEL\}"', SCRIPT)
    assert re.search(r'set_env_var "OLLAMA_HOST"', SCRIPT)


def test_the_pulled_model_is_confirmed_in_the_ollama_volume_before_success() -> None:
    pull = SCRIPT.index('ollama pull "${MODEL}"')
    check = SCRIPT.index("ollama list", pull)
    success = SCRIPT.index("Local OLMo/Ollama stack is ready.")

    assert pull < check < success
    assert "exit 1" in SCRIPT[check:success]


def test_ollama_keeps_its_models_in_a_named_volume() -> None:
    assert re.search(r"ollama_data:/root/\.ollama", COMPOSE)
    assert re.search(r"^volumes:\n  ollama_data:", COMPOSE, re.MULTILINE)


def test_the_mcp_service_has_no_stale_local_inference_flag() -> None:
    mcp_block = COMPOSE.split("  mcp-server:", 1)[1]
    assert "OLLAMA_HOST=http://aidf-ollama:11434" in mcp_block
