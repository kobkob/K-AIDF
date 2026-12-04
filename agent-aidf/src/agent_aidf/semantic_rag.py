"""Semantic retrieval for the RAG layer: local embeddings, a file-backed index, and hybrid ranking.

The lexical ranking (BM25, model_setup.bm25_order) always works offline. When the profile sets
`rag.semantic.enabled`, the same chunks are also embedded by the local runtime (Ollama's
/api/embed) and the two rankings are fused with reciprocal rank fusion. Whatever prevents the
embeddings (no runtime, no embedding model, a remote provider) falls back to the lexical ranking,
and the reason is reported with the context.

Nothing leaves the machine: embeddings are requested only from the Ollama endpoint the operator
already uses for chat, and a remote provider (OpenAI) never receives corpus text for embedding.

The index is .kaidf/rag/semantic-index.json, keyed by the hash of each chunk. It is rebuilt
incrementally: a chunk whose text is unchanged keeps its vector, a new chunk is embedded, and a
chunk that left the corpus is dropped. The vectors depend only on the corpus and the model, so the
index can be rebuilt from its sources at any time.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .model_setup import DEFAULT_TOP_K, Chunk, bm25_order, load_rag_chunks

DEFAULT_EMBEDDING_MODEL = "nomic-embed-text"
INDEX_DIR = "rag"
INDEX_FILE = "semantic-index.json"
INDEX_VERSION = 1
RRF_K = 60  # the constant of reciprocal rank fusion; 60 is the value from the original paper
EMBED_BATCH = 32
EMBED_TIMEOUT_SECONDS = 30.0
LOCAL_PROVIDERS = ("", "ollama")

Embedder = Callable[[str, list[str]], list[list[float]]]


class SemanticUnavailable(RuntimeError):
    """Semantic retrieval cannot run now. The message says why; lexical ranking takes over."""


@dataclass(frozen=True)
class Retrieval:
    chunks: list[Chunk]
    notices: list[str]
    mode: str  # "lexical" or "hybrid"
    detail: str  # what the prompt says about how the passages were chosen


@dataclass(frozen=True)
class IndexStats:
    model: str
    reused: int
    embedded: int
    dropped: int
    saved: bool

    def summary(self) -> str:
        if not self.embedded and not self.dropped:
            return f"index up to date ({self.reused} chunks)"
        note = "" if self.saved else ", not saved (read-only scaffold)"
        return (
            f"index updated: {self.reused} reused, {self.embedded} embedded, "
            f"{self.dropped} dropped{note}"
        )


def index_path(repo_root: Path) -> Path:
    return repo_root / INDEX_DIR / INDEX_FILE


def chunk_key(chunk: Chunk) -> str:
    """The identity of a chunk's content. Its source and position are not part of it, so a moved
    but unchanged passage keeps its vector."""
    return hashlib.sha256(f"{chunk.heading}\n{chunk.text}".encode("utf-8")).hexdigest()


def local_embedder() -> Embedder:
    """Embeddings from the local Ollama runtime, at OLLAMA_HOST. Refuses any other provider."""
    from .controller import normalize_base_url

    provider = os.environ.get("AIDF_CHAT_PROVIDER", "").strip().lower()
    if provider not in LOCAL_PROVIDERS:
        raise SemanticUnavailable(
            f"semantic retrieval runs on the local runtime only; the provider is {provider}"
        )
    base_url = normalize_base_url(os.environ.get("OLLAMA_HOST", "")) or "http://localhost:11434"

    def embed(model: str, texts: list[str]) -> list[list[float]]:
        return _ollama_embed(base_url, model, texts)

    return embed


def _ollama_embed(base_url: str, model: str, texts: list[str]) -> list[list[float]]:
    payload = {"model": model, "input": texts}
    request = urllib.request.Request(
        url=f"{base_url.rstrip('/')}/api/embed",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=EMBED_TIMEOUT_SECONDS) as response:
            body = response.read()
    except urllib.error.HTTPError as exc:
        raise SemanticUnavailable(f"embedding model {model} answered HTTP {exc.code}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SemanticUnavailable(f"no answer from {base_url}: {exc}") from exc
    try:
        data = json.loads(body.decode("utf-8", errors="replace"))
    except ValueError as exc:
        raise SemanticUnavailable(f"{base_url} returned an unreadable embedding reply") from exc
    vectors = data.get("embeddings") if isinstance(data, dict) else None
    if not isinstance(vectors, list) or len(vectors) != len(texts):
        raise SemanticUnavailable(f"{base_url} returned {model} embeddings for the wrong count")
    checked: list[list[float]] = []
    for vector in vectors:
        if not isinstance(vector, list) or not vector:
            raise SemanticUnavailable(f"{model} returned an empty embedding")
        checked.append([float(value) for value in vector])
    return checked


def load_index(path: Path, model: str) -> dict[str, list[float]]:
    """The stored vectors for `model`. A file for another model, or a damaged one, is ignored."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or data.get("version") != INDEX_VERSION:
        return {}
    if data.get("model") != model or not isinstance(data.get("vectors"), dict):
        return {}
    return {
        key: [float(v) for v in vector]
        for key, vector in data["vectors"].items()
        if isinstance(vector, list)
    }


def save_index(path: Path, model: str, vectors: dict[str, list[float]]) -> None:
    """Write the index atomically, with sorted keys so the same corpus gives the same file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": INDEX_VERSION,
        "model": model,
        "vectors": {key: vectors[key] for key in sorted(vectors)},
    }
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, path)


def ensure_index(
    repo_root: Path, chunks: list[Chunk], model: str, embed: Embedder
) -> tuple[dict[str, list[float]], IndexStats]:
    """The vector of every chunk, embedding only what is new, and the stats of the update.

    If the index cannot be written (a read-only scaffold), the vectors are still returned and the
    stats say the index was not saved.
    """
    path = index_path(repo_root)
    stored = load_index(path, model)
    keys = [chunk_key(chunk) for chunk in chunks]
    wanted: dict[str, list[float]] = {}
    pending: dict[str, str] = {}
    for key, chunk in zip(keys, chunks):
        if key in stored:
            wanted[key] = stored[key]
        elif key not in pending:
            pending[key] = chunk.text
    keys_to_embed = list(pending)
    for start in range(0, len(keys_to_embed), EMBED_BATCH):
        batch = keys_to_embed[start : start + EMBED_BATCH]
        vectors = embed(model, [pending[key] for key in batch])
        if len(vectors) != len(batch):
            raise SemanticUnavailable(f"{model} returned the wrong number of embeddings")
        for key, vector in zip(batch, vectors):
            wanted[key] = vector
    dropped = len(set(stored) - set(wanted))
    saved = True
    if pending or dropped:
        try:
            save_index(path, model, wanted)
        except OSError:
            saved = False
    return wanted, IndexStats(
        model=model,
        reused=len(wanted) - len(pending),
        embedded=len(pending),
        dropped=dropped,
        saved=saved,
    )


def _cosine(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def semantic_order(
    query_vector: list[float], chunks: list[Chunk], vectors: dict[str, list[float]]
) -> list[int]:
    """Indexes of the chunks by cosine similarity to the query, best first; positives only."""
    scored = []
    for index, chunk in enumerate(chunks):
        vector = vectors.get(chunk_key(chunk))
        if vector is None:
            continue
        similarity = _cosine(query_vector, vector)
        if similarity > 0:
            scored.append((similarity, index))
    scored.sort(key=lambda item: (-item[0], chunks[item[1]].source, chunks[item[1]].index))
    return [index for _, index in scored]


def fuse(*rankings: list[int]) -> list[int]:
    """Reciprocal rank fusion of several rankings of the same items, deterministic on ties."""
    scores: dict[int, float] = {}
    for ranking in rankings:
        for position, index in enumerate(ranking):
            scores[index] = scores.get(index, 0.0) + 1.0 / (RRF_K + position + 1)
    return sorted(scores, key=lambda index: (-scores[index], index))


def retrieve_hybrid(
    profile: dict[str, Any],
    repo_root: Path,
    query: str,
    *,
    embedder: Embedder | None = None,
) -> Retrieval:
    """The top passages for `query`: hybrid when semantic retrieval is on and reachable, lexical
    otherwise. Never raises for a missing embedding runtime; the reason is in `detail`."""
    rag = profile.get("rag", {})
    top_k = int(rag.get("top_k", DEFAULT_TOP_K))
    chunks, notices = load_rag_chunks(profile, repo_root)
    lexical = [chunks[i] for i in bm25_order(query, chunks)[:top_k]]
    settings = rag.get("semantic", {})
    if not settings.get("enabled"):
        return Retrieval(lexical, notices, "lexical", "lexical ranking (BM25)")
    if not query.strip() or not chunks:
        return Retrieval(lexical, notices, "lexical", "lexical ranking (BM25)")

    model = settings.get("embedding_model") or DEFAULT_EMBEDDING_MODEL
    try:
        embed = embedder or local_embedder()
        vectors, stats = ensure_index(repo_root, chunks, model, embed)
        query_vector = embed(model, [query])[0]
    except SemanticUnavailable as exc:
        return Retrieval(
            lexical,
            notices,
            "lexical",
            f"lexical ranking (BM25); semantic unavailable: {exc}",
        )
    order = fuse(bm25_order(query, chunks), semantic_order(query_vector, chunks, vectors))
    return Retrieval(
        [chunks[i] for i in order[:top_k]],
        notices,
        "hybrid",
        f"hybrid ranking (BM25 + {model}); {stats.summary()}",
    )
