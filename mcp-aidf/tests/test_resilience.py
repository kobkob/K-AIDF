"""The MCP server under bad input and bad callers: a broken document, a broken request, a rejected
credential, a caller over its limit. Each must fail on its own, with a clear answer, and leave the
rest of the server working."""

from __future__ import annotations

import logging
from pathlib import Path

import pytest

import app

TOKEN = "resilience-token-0123456789abcdef"
HEADERS = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture()
def repo(tmp_path: Path, monkeypatch):
    root = tmp_path / ".kaidf"
    (root / "docs").mkdir(parents=True)
    (root / "docs" / "good.md").write_text(
        "---\nid: docs/good.md\ntitle: Good\nvisibility: public\n---\n"
        "# Good\n\nThe alpha-keyword is here.\n",
        encoding="utf-8",
    )
    (root / "docs" / "broken.md").write_text(
        "---\nid: docs/broken.md\ntitle: [unclosed\n---\n# Broken\n\nalpha-keyword too.\n",
        encoding="utf-8",
    )
    (root / "docs" / "latin1.md").write_bytes(
        "---\nid: docs/latin1.md\n---\n# Latin\n\nalpha-keyword \xe9\n".encode("latin-1")
    )
    monkeypatch.setenv("AIDF_REPO_ROOT", str(root))
    monkeypatch.setattr(app, "ACTIVE_BEARER_TOKEN", TOKEN)
    monkeypatch.setattr(app, "RATE_LIMIT_PER_MINUTE", 0)
    monkeypatch.setattr(app, "INDEX_CHECK_INTERVAL_SECONDS", 0.0)
    monkeypatch.setattr(app, "TOKEN_SCOPES", {})
    with app._index_cache_lock:
        app._index_cache.update(root=None, signature=None, documents=[], checked_at=0.0)
    return root


def _rpc(client, body, headers=HEADERS):
    return client.post("/mcp", headers=headers, json=body)


def _search(client, query: str):
    return _rpc(
        client,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "search", "arguments": {"query": query}},
        },
    )


def test_a_document_with_broken_front_matter_is_left_out_and_logged(repo, caplog) -> None:
    caplog.set_level(logging.WARNING)

    results = app._search_documents("alpha-keyword", principal=app.Principal(namespaces=None))

    ids = {doc["id"] for doc in results}
    assert "docs/good.md" in ids
    assert "docs/broken.md" not in ids
    assert "MCP index skipped docs/broken.md" in caplog.text


def test_a_document_that_is_not_utf8_is_left_out_and_the_rest_still_answer(repo, caplog) -> None:
    caplog.set_level(logging.WARNING)

    results = app._search_documents("alpha-keyword", principal=app.Principal(namespaces=None))

    assert [doc["id"] for doc in results] == ["docs/good.md"]
    assert "MCP index skipped docs/latin1.md" in caplog.text


def test_search_over_http_still_answers_with_the_good_documents(repo) -> None:
    client = app.app.test_client()

    response = _search(client, "alpha-keyword")

    assert response.status_code == 200
    assert "docs/good.md" in response.get_data(as_text=True)
    assert "docs/broken.md" not in response.get_data(as_text=True)


def test_fetch_of_the_broken_document_says_not_found_and_does_not_crash(repo) -> None:
    client = app.app.test_client()

    response = _rpc(
        client,
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "fetch", "arguments": {"id": "docs/broken.md"}},
        },
    )

    assert response.status_code == 200
    assert "Document not found: docs/broken.md" in response.get_data(as_text=True)


@pytest.mark.parametrize(
    ("data", "expected"),
    [
        ("not json at all", "-32700"),
        ([1, 2, 3], "expected a JSON-RPC object"),
    ],
)
def test_a_malformed_request_body_gets_a_json_rpc_error(repo, data, expected) -> None:
    client = app.app.test_client()

    if isinstance(data, str):
        response = client.post(
            "/mcp", headers={**HEADERS, "Content-Type": "application/json"}, data=data
        )
    else:
        response = _rpc(client, data)

    assert expected in response.get_data(as_text=True)


def test_fetch_without_an_id_and_an_unknown_tool_are_client_errors(repo) -> None:
    client = app.app.test_client()

    no_id = _rpc(
        client,
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "fetch", "arguments": {}},
        },
    )
    unknown = _rpc(
        client,
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "no_such_tool", "arguments": {}},
        },
    )

    assert "Missing document id." in no_id.get_data(as_text=True)
    assert "Unknown tool: no_such_tool" in unknown.get_data(as_text=True)


@pytest.mark.parametrize(
    "authorization",
    ["Basic dXNlcjpwYXNz", "Bearer ", "Bearer wrong-token", ""],
)
def test_a_credential_that_is_not_the_token_is_refused_with_a_challenge(
    repo, authorization
) -> None:
    client = app.app.test_client()
    headers = {"Authorization": authorization} if authorization else {}

    response = _rpc(client, {"jsonrpc": "2.0", "id": 5, "method": "ping"}, headers=headers)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"].startswith("Bearer ")


def test_a_scoped_token_cannot_run_the_repository_evaluation(repo, monkeypatch) -> None:
    monkeypatch.setitem(app.TOKEN_SCOPES, "scoped-token-0123456789abcdef", frozenset({"docs"}))
    client = app.app.test_client()

    response = _rpc(
        client,
        {
            "jsonrpc": "2.0",
            "id": 6,
            "method": "tools/call",
            "params": {"name": "evaluate_repository_maturity", "arguments": {}},
        },
        headers={"Authorization": "Bearer scoped-token-0123456789abcdef"},
    )

    assert response.status_code == 200
    assert "Forbidden: repository evaluation requires the primary token." in response.get_data(
        as_text=True
    )


def test_a_caller_over_its_limit_is_told_when_to_retry(repo, monkeypatch) -> None:
    monkeypatch.setattr(app, "RATE_LIMIT_PER_MINUTE", 2)
    app._rate_buckets.clear()
    client = app.app.test_client()
    body = {"jsonrpc": "2.0", "id": 7, "method": "ping"}

    statuses = [_rpc(client, body).status_code for _ in range(3)]

    assert statuses == [200, 200, 429]
    limited = _rpc(client, body)
    assert limited.status_code == 429
    assert int(limited.headers["Retry-After"]) >= 1
    app._rate_buckets.clear()


def test_finished_rate_windows_are_forgotten_when_the_table_grows(repo, monkeypatch) -> None:
    monkeypatch.setattr(app, "RATE_LIMIT_PER_MINUTE", 100)
    monkeypatch.setattr(app, "_RATE_BUCKET_LIMIT", 2)
    stale_window = int(__import__("time").time() // app.RATE_WINDOW_SECONDS) - 5
    app._rate_buckets.clear()
    app._rate_buckets.update({f"address:old-{i}": (stale_window, 1) for i in range(5)})

    app._rate_limit_retry_after("address:new")

    assert all(not key.startswith("address:old-") for key in app._rate_buckets)
    assert "address:new" in app._rate_buckets
    app._rate_buckets.clear()
