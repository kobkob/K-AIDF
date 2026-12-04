from __future__ import annotations

import io
import json
from pathlib import Path

import pytest

from agent_aidf import preflight as pf
from agent_aidf.provider_models import ModelsUnavailableError, ProviderModels


@pytest.fixture()
def scaffold(tmp_path: Path) -> Path:
    root = tmp_path / ".kaidf"
    root.mkdir()
    return root


@pytest.fixture(autouse=True)
def ollama_provider(monkeypatch):
    monkeypatch.setenv("AIDF_CHAT_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_HOST", "http://localhost:11434")


def _listing(active: str, models: list[str]) -> pf.ListingFn:
    def fetch() -> ProviderModels:
        return ProviderModels(
            provider="ollama",
            base_url="http://localhost:11434",
            active_model=active,
            models=models,
        )

    return fetch


def _unreachable() -> ProviderModels:
    raise ModelsUnavailableError("connection refused")


def _check(report: pf.PreflightReport, name: str) -> pf.Check:
    matches = [check for check in report.checks if check.name == name]
    assert len(matches) == 1, name
    return matches[0]


def test_environment_is_ready_when_runtime_and_model_answer(scaffold: Path) -> None:
    report = pf.run_preflight(scaffold, listing_fn=_listing("llama3.2", ["llama3.2:latest"]))

    assert report.ready
    assert report.warnings == ()
    assert _check(report, "workspace").status == pf.OK
    assert _check(report, "runtime").status == pf.OK
    assert _check(report, "model").status == pf.OK
    assert "Ready." in report.render()


def test_missing_runtime_is_reported_with_the_way_to_start_it(scaffold: Path) -> None:
    report = pf.run_preflight(scaffold, listing_fn=_unreachable)

    runtime = _check(report, "runtime")
    assert runtime.status == pf.MISSING
    assert "make workspace-up" in (runtime.action or "")
    assert not report.ready
    assert all(check.name != "model" for check in report.checks)


def test_model_not_downloaded_is_missing_with_an_ollama_pull_fix(scaffold: Path) -> None:
    report = pf.run_preflight(scaffold, listing_fn=_listing("qwen2.5", []))

    model = _check(report, "model")
    assert model.status == pf.MISSING
    assert model.fix == ("ollama", "pull", "qwen2.5")
    assert "ollama pull qwen2.5" in (model.action or "")
    assert not report.ready


def test_model_tag_is_matched_without_a_tag_in_the_profile(scaffold: Path) -> None:
    assert pf.is_served("llama3.2", ["llama3.2:latest"])
    assert pf.is_served("llama3.2:latest", ["llama3.2"])
    assert not pf.is_served("llama3.2:70b", ["llama3.2:latest"])


def test_provider_none_is_a_warning_not_a_blocker(scaffold: Path, monkeypatch) -> None:
    monkeypatch.setenv("AIDF_CHAT_PROVIDER", "none")

    report = pf.run_preflight(scaffold, listing_fn=_unreachable)

    assert _check(report, "runtime").status == pf.WARN
    assert report.ready


def test_missing_scaffold_points_at_kob_init(tmp_path: Path) -> None:
    report = pf.run_preflight(tmp_path / "absent", listing_fn=_listing("m", ["m"]))

    workspace = _check(report, "workspace")
    assert workspace.status == pf.MISSING
    assert "kob init" in (workspace.action or "")
    assert not report.ready


def test_invalid_profile_is_a_warning_because_the_mentor_ignores_it(scaffold: Path) -> None:
    (scaffold / "model-setup.json").write_text("{not json", encoding="utf-8")

    report = pf.run_preflight(scaffold, listing_fn=_listing("m", ["m:latest"]))

    profile = _check(report, "profile")
    assert profile.status == pf.WARN
    assert report.ready


def test_a_valid_profile_without_rag_is_reported_as_ok(scaffold: Path) -> None:
    (scaffold / "model-setup.json").write_text(
        json.dumps({"name": "demo", "mood": "pragmatic-auditor"}), encoding="utf-8"
    )

    report = pf.run_preflight(scaffold, listing_fn=_listing("m", ["m:latest"]))

    assert _check(report, "profile").status == pf.OK
    assert report.ready


def test_to_dict_carries_the_checks_and_the_verdict(scaffold: Path) -> None:
    data = pf.run_preflight(scaffold, listing_fn=_unreachable).to_dict()

    assert data["ready"] is False
    names = [check["name"] for check in data["checks"]]
    assert names[:2] == ["workspace", "runtime"]
    assert json.dumps(data)  # plain JSON types only


def test_fix_command_only_offers_ollama_when_it_is_installed(scaffold: Path, monkeypatch) -> None:
    report = pf.run_preflight(scaffold, listing_fn=_listing("qwen2.5", []))

    monkeypatch.setattr(pf.shutil, "which", lambda name: None)
    assert pf.fix_command(report) is None

    monkeypatch.setattr(pf.shutil, "which", lambda name: f"/usr/bin/{name}")
    assert pf.fix_command(report) == ("ollama", "pull", "qwen2.5")


def test_gate_is_silent_and_go_when_ready(scaffold: Path) -> None:
    err = io.StringIO()

    go = pf.gate(
        scaffold,
        label="kob mentor",
        interactive=True,
        listing_fn=_listing("m", ["m:latest"]),
        err=err,
    )

    assert go is True
    assert err.getvalue() == ""


def test_gate_continues_without_a_terminal_and_says_so(scaffold: Path) -> None:
    err = io.StringIO()

    go = pf.gate(
        scaffold,
        label="kob mentor",
        interactive=False,
        listing_fn=_unreachable,
        err=err,
    )

    assert go is True
    assert "Not ready" in err.getvalue()
    assert "Continuing" in err.getvalue()


@pytest.mark.parametrize(("answer", "expected"), [("y", True), ("yes", True), ("", False)])
def test_gate_asks_in_a_terminal_before_going_on(
    scaffold: Path, monkeypatch, answer: str, expected: bool
) -> None:
    monkeypatch.setattr("builtins.input", lambda prompt="": answer)

    go = pf.gate(
        scaffold,
        label="kob review",
        interactive=True,
        listing_fn=_unreachable,
        err=io.StringIO(),
    )

    assert go is expected


def test_unserved_embedding_model_is_a_warning_with_the_lexical_fallback(
    scaffold: Path,
) -> None:
    (scaffold / "docs").mkdir()
    (scaffold / "docs" / "note.md").write_text("# Note\n\nSome text here.\n", encoding="utf-8")
    profile = {
        "name": "demo",
        "mood": "pragmatic-auditor",
        "rag": {
            "enabled": True,
            "sources": [{"path": "docs"}],
            "semantic": {"enabled": True, "embedding_model": "nomic-embed-text"},
        },
    }
    (scaffold / "model-setup.json").write_text(json.dumps(profile), encoding="utf-8")

    report = pf.run_preflight(scaffold, listing_fn=_listing("m", ["m:latest"]))

    semantic = _check(report, "semantic retrieval")
    assert semantic.status == pf.WARN
    assert "ollama pull nomic-embed-text" in (semantic.action or "")
    assert _check(report, "rag corpus").status == pf.OK
    assert report.ready


def _embedding_profile(scaffold: Path, model: str) -> None:
    profile = {
        "name": "demo",
        "mood": "pragmatic-auditor",
        "rag": {"enabled": False, "semantic": {"enabled": True, "embedding_model": model}},
    }
    (scaffold / "model-setup.json").write_text(json.dumps(profile), encoding="utf-8")


def test_served_embedding_model_that_embeds_is_ok(scaffold: Path) -> None:
    _embedding_profile(scaffold, "nomic")

    report = pf.run_preflight(
        scaffold,
        listing_fn=_listing("m", ["m:latest", "nomic:latest"]),
        embedder=lambda model, texts: [[1.0, 0.0] for _ in texts],
    )

    assert _check(report, "semantic retrieval").status == pf.OK


def test_served_model_that_cannot_embed_is_a_warning(scaffold: Path) -> None:
    _embedding_profile(scaffold, "tinyllama")

    def refuses(model: str, texts: list[str]) -> list[list[float]]:
        raise pf.SemanticUnavailable("embedding model tinyllama answered HTTP 501")

    report = pf.run_preflight(
        scaffold,
        listing_fn=_listing("m", ["m:latest", "tinyllama:latest"]),
        embedder=refuses,
    )

    semantic = _check(report, "semantic retrieval")
    assert semantic.status == pf.WARN
    assert "HTTP 501" in semantic.detail
    assert "nomic-embed-text" in (semantic.action or "")
    assert report.ready
