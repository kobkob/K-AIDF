from __future__ import annotations

import json
import re
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from agent_aidf import model_setup as ms
from agent_aidf import semantic_rag as sr

DOCS = {
    "docs/hitl.md": (
        "# Human oversight\n\n"
        "A person reviews every release and approves it before anything is published.\n"
    ),
    "docs/logging.md": (
        "# Audit logging\n\nEvery action is written to an append only log with a timestamp.\n"
    ),
    "docs/backup.md": ("# Backups\n\nNightly snapshots are kept for thirty days.\n"),
}

# A stand-in for a real embedding model: each concept is one dimension, and a text scores on a
# dimension for every word of that concept it contains. Words of one concept meet in the same
# dimension even when they share no letters, which is the whole point of a semantic index.
CONCEPTS: dict[str, set[str]] = {
    "approval": {
        "approve",
        "approves",
        "approval",
        "greenlight",
        "sign",
        "review",
        "release",
        "launch",
        "publish",
        "published",
        "publishing",
        "person",
        "human",
    },
    "logging": {"log", "logs", "logged", "audit", "timestamp", "append", "action"},
    "backup": {"backup", "backups", "snapshot", "snapshots", "retention", "restore"},
}


class FakeEmbedder:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def __call__(self, model: str, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        dims = list(CONCEPTS)
        vectors = []
        for text in texts:
            words = set(re.findall(r"[a-z]+", text.lower()))
            vectors.append([float(len(words & CONCEPTS[dim])) for dim in dims])
        return vectors

    @property
    def embedded_texts(self) -> int:
        return sum(len(batch) for batch in self.calls)


@pytest.fixture()
def scaffold(tmp_path: Path) -> Path:
    root = tmp_path / ".kaidf"
    for relative, text in DOCS.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return root


def _profile(*, semantic: bool, model: str = "nomic-embed-text") -> dict:
    rag: dict = {"enabled": True, "sources": [{"path": "docs"}], "top_k": 1}
    if semantic:
        rag["semantic"] = {"enabled": True, "embedding_model": model}
    return {"name": "demo", "mood": "pragmatic-auditor", "rag": rag}


def _sources(chunks: list[ms.Chunk]) -> list[str]:
    return [chunk.source for chunk in chunks]


PROBE = "Who must greenlight a launch?"  # shares no word with the document that answers it


def test_lexical_ranking_is_used_when_semantic_is_off(scaffold: Path) -> None:
    result = sr.retrieve_hybrid(_profile(semantic=False), scaffold, "backup snapshots")

    assert result.mode == "lexical"
    assert result.detail == "lexical ranking (BM25)"
    assert _sources(result.chunks) == ["docs/backup.md"]


def test_probe_without_keyword_overlap_is_found_only_by_embeddings(scaffold: Path) -> None:
    profile = _profile(semantic=True)
    assert sr.retrieve_hybrid(_profile(semantic=False), scaffold, PROBE).chunks == []

    result = sr.retrieve_hybrid(profile, scaffold, PROBE, embedder=FakeEmbedder())

    assert result.mode == "hybrid"
    assert _sources(result.chunks) == ["docs/hitl.md"]
    assert "BM25 + nomic-embed-text" in result.detail


GOLDEN = [
    ("backup retention", "docs/backup.md"),
    ("append only audit log", "docs/logging.md"),
    (PROBE, "docs/hitl.md"),
]


def test_hybrid_outranks_lexical_on_the_golden_queries(scaffold: Path) -> None:
    lexical_hits = 0
    hybrid_hits = 0
    embedder = FakeEmbedder()
    for query, expected in GOLDEN:
        lexical = sr.retrieve_hybrid(_profile(semantic=False), scaffold, query)
        hybrid = sr.retrieve_hybrid(_profile(semantic=True), scaffold, query, embedder=embedder)
        lexical_hits += bool(lexical.chunks) and lexical.chunks[0].source == expected
        hybrid_hits += bool(hybrid.chunks) and hybrid.chunks[0].source == expected

    # "backup retention" shares no word with the backup note ("backups", "snapshots"), so BM25
    # misses it; the embeddings know that retention and snapshots belong to backups.
    assert lexical_hits == 1
    assert hybrid_hits == 3


def test_index_is_built_once_then_reused_without_embedding_again(scaffold: Path) -> None:
    profile = _profile(semantic=True)
    first = FakeEmbedder()
    sr.retrieve_hybrid(profile, scaffold, "backup", embedder=first)
    chunk_count = first.embedded_texts - 1  # the last call embeds the query too
    assert chunk_count == 3

    second = FakeEmbedder()
    result = sr.retrieve_hybrid(profile, scaffold, "backup", embedder=second)

    assert second.embedded_texts == 1  # only the query
    assert "index up to date" in result.detail


def test_changed_document_embeds_only_its_new_chunk_and_drops_the_old_one(scaffold: Path) -> None:
    profile = _profile(semantic=True)
    sr.retrieve_hybrid(profile, scaffold, "backup", embedder=FakeEmbedder())
    (scaffold / "docs" / "logging.md").write_text(
        "# Audit logging\n\nEvery approval is written to a signed log.\n", encoding="utf-8"
    )

    embedder = FakeEmbedder()
    result = sr.retrieve_hybrid(profile, scaffold, PROBE, embedder=embedder)

    assert embedder.calls[0] == ["# Audit logging\n\nEvery approval is written to a signed log."]
    assert "1 embedded, 1 dropped" in result.detail


def test_index_is_a_sorted_file_under_rag_and_rebuilds_identically(scaffold: Path) -> None:
    profile = _profile(semantic=True)
    sr.retrieve_hybrid(profile, scaffold, "backup", embedder=FakeEmbedder())
    path = sr.index_path(scaffold)
    assert path == scaffold / "rag" / "semantic-index.json"
    first_bytes = path.read_bytes()
    path.unlink()

    sr.retrieve_hybrid(profile, scaffold, "backup", embedder=FakeEmbedder())

    assert path.read_bytes() == first_bytes
    stored = json.loads(first_bytes)
    assert stored["model"] == "nomic-embed-text"
    assert stored["version"] == sr.INDEX_VERSION
    assert list(stored["vectors"]) == sorted(stored["vectors"])


def test_an_index_for_another_model_is_rebuilt(scaffold: Path) -> None:
    sr.retrieve_hybrid(_profile(semantic=True), scaffold, "backup", embedder=FakeEmbedder())

    embedder = FakeEmbedder()
    sr.retrieve_hybrid(
        _profile(semantic=True, model="bge-m3"), scaffold, "backup", embedder=embedder
    )

    assert embedder.embedded_texts == 4  # all three chunks and the query


def test_unreachable_embedder_falls_back_to_lexical_ranking(scaffold: Path) -> None:
    def down(model: str, texts: list[str]) -> list[list[float]]:
        raise sr.SemanticUnavailable("no answer from http://localhost:11434")

    lexical = sr.retrieve_hybrid(_profile(semantic=False), scaffold, "backup snapshots")
    result = sr.retrieve_hybrid(
        _profile(semantic=True), scaffold, "backup snapshots", embedder=down
    )

    assert result.mode == "lexical"
    assert "semantic unavailable: no answer" in result.detail
    assert _sources(result.chunks) == _sources(lexical.chunks)


def test_a_remote_provider_never_receives_corpus_text_for_embedding(
    scaffold: Path, monkeypatch
) -> None:
    monkeypatch.setenv("AIDF_CHAT_PROVIDER", "openai")

    with pytest.raises(sr.SemanticUnavailable, match="local runtime only"):
        sr.local_embedder()
    result = sr.retrieve_hybrid(_profile(semantic=True), scaffold, "backup snapshots")
    assert result.mode == "lexical"


def test_no_runtime_at_all_falls_back_offline_without_raising(scaffold: Path, monkeypatch) -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        closed_port = probe.getsockname()[1]
    monkeypatch.setenv("AIDF_CHAT_PROVIDER", "ollama")
    monkeypatch.setenv("OLLAMA_HOST", f"http://127.0.0.1:{closed_port}")

    result = sr.retrieve_hybrid(_profile(semantic=True), scaffold, "backup snapshots")

    assert result.mode == "lexical"
    assert "semantic unavailable" in result.detail
    assert _sources(result.chunks) == ["docs/backup.md"]


class _EmbedHandler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802 - the name http.server requires
        length = int(self.headers["Content-Length"])
        body = json.loads(self.rfile.read(length))
        assert self.path == "/api/embed"
        vectors = [[float(len(text)), 1.0] for text in body["input"]]
        payload = json.dumps({"model": body["model"], "embeddings": vectors}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format, *args) -> None:  # noqa: A002 - http.server's signature
        return


def test_ollama_embed_endpoint_is_used_end_to_end(scaffold: Path, monkeypatch) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _EmbedHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        monkeypatch.setenv("AIDF_CHAT_PROVIDER", "ollama")
        monkeypatch.setenv("OLLAMA_HOST", f"http://127.0.0.1:{server.server_address[1]}")

        result = sr.retrieve_hybrid(_profile(semantic=True), scaffold, "backup snapshots")
    finally:
        server.shutdown()
        server.server_close()

    assert result.mode == "hybrid"
    assert sr.index_path(scaffold).is_file()


def test_fusion_puts_the_item_both_rankings_agree_on_first() -> None:
    assert sr.fuse([2, 0, 1], [2, 1, 0])[0] == 2
    assert sr.fuse([5], [7]) == [5, 7]  # equal scores tie by index
    assert sr.fuse([], []) == []


def test_cosine_handles_zero_and_mismatched_vectors() -> None:
    assert sr._cosine([0.0, 0.0], [1.0, 1.0]) == 0.0
    assert sr._cosine([1.0, 0.0], [1.0]) == 0.0
    assert sr._cosine([2.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)


def test_mentor_context_shows_the_hybrid_passage_and_how_it_was_ranked(
    scaffold: Path, monkeypatch
) -> None:
    (scaffold / "model-setup.json").write_text(
        json.dumps(_profile(semantic=True)), encoding="utf-8"
    )
    monkeypatch.setattr(sr, "local_embedder", FakeEmbedder)

    context = ms.mentor_context(scaffold, PROBE)

    assert "Retrieval: hybrid ranking (BM25 + nomic-embed-text)" in context
    assert "[docs/hitl.md]" in context


def test_review_context_is_empty_without_a_profile_or_without_rag(scaffold: Path) -> None:
    assert ms.retrieved_context(scaffold, "backup") == ""
    (scaffold / "model-setup.json").write_text(
        json.dumps({"name": "demo", "mood": "pragmatic-auditor"}), encoding="utf-8"
    )
    assert ms.retrieved_context(scaffold, "backup") == ""


def test_review_prompt_quotes_the_retrieved_context_as_data() -> None:
    from agent_aidf.review import build_review_prompt

    prompt = build_review_prompt("docs/x.md", "text", "tighten", context="[docs/a.md] A")

    assert "Project context retrieved for this revision" in prompt
    assert "[docs/a.md] A" in prompt
    assert prompt.index("Project context") < prompt.index("Current document:")
    assert "Current document:" in build_review_prompt("docs/x.md", "text", "tighten")


def test_profile_schema_accepts_semantic_and_rejects_unknown_keys() -> None:
    assert ms.validate_profile(_profile(semantic=True)) == []
    broken = _profile(semantic=True)
    broken["rag"]["semantic"]["vector_db"] = "faiss"
    assert ms.validate_profile(broken)
