# MCP Server Implementation Notes

## What This Server Does

This is a **Model Context Protocol (MCP) server** that gives an AI client read access to the K-AIDF content of one configured repository. It provides two tools:

1. **search** - search AIDF content by query
2. **fetch** - fetch a document by ID

## Authentication

The server uses a **static bearer token** (RFC 6750). Every request to `/mcp` must carry `Authorization: Bearer <MCP_BEARER_TOKEN>`. Optional extra tokens, each limited to named namespaces, can be set with `MCP_TOKEN_SCOPES`.

- `GET /.well-known/oauth-protected-resource` publishes protected-resource metadata (RFC 9728). It names this server as the resource and does not advertise an authorization server.
- A request without a valid token gets `401` with a `WWW-Authenticate: Bearer resource_metadata="...", scope="mcp"` challenge.
- No OAuth 2.1 authorization server is implemented. The endpoints `/oauth/authorize`, `/oauth/token`, `/oauth/register` and `/.well-known/oauth-authorization-server` were stubs that issued a fixed token and have been removed; they now answer `404`.

Clients that accept a static token (Claude Code, Claude Desktop, Cursor, Roo Code and similar) are configured with the token directly. Setup steps are in `README.md` and in `docs/06-deploy/easypanel.md`.

## Key Implementation Details

### MCP Protocol

- JSON-RPC 2.0 over HTTP POST: the MCP Streamable HTTP transport in its stateless form (no `Mcp-Session-Id`, no server-to-client SSE stream; `GET /mcp` answers `405`)
- Protocol version negotiation: `2024-11-05`, `2025-03-26` and `2025-06-18` are supported. `initialize` echoes a supported requested revision and answers the newest one otherwise. After the handshake, an unsupported `MCP-Protocol-Version` header is refused with HTTP `400` (`-32600`); a missing header is served
- Notifications (no `id`, for example `notifications/initialized`) and JSON-RPC responses sent by the client are acknowledged with HTTP `202` and an empty body, never with a JSON-RPC reply; `ping` returns an empty result. JSON-RPC batch requests are not accepted
- Authorization failures carry `_meta["mcp/www_authenticate"]` alongside the `WWW-Authenticate` header on the 401 response

### Tools

- The server exposes `search` and `fetch`
- Tools return content as `[{"type": "text", "text": "..."}]`
- Results carry the document metadata (doctrine category, maturity level, pack, ethical domain, visibility) so that clients can rank and cite them

## Current Status

- ✅ Bearer-token authentication with per-token namespace scopes
- ✅ Protected-resource metadata (RFC 9728) and `WWW-Authenticate` challenges
- ✅ Basic local repository-backed search/fetch implementation
- ✅ Doctrine-aware classification over generic indexed documents
- ✅ Rigid ranking for canonical doctrine files under `docs/00-overview/`
- ✅ Automated tests for repository indexing, doctrine ranking, canonical fetch, MCP search responses, and removal of the OAuth stubs
- ✅ Spec-compliant handshake verified against the official `mcp` Python SDK client (`initialize`, `tools/list`, `tools/call`)
- ✅ Explicit starter-variant ranking for domain-specific best-practice queries
- ✅ Explicit maturity-pack classification and ranking for level and assessment queries
- ✅ Explicit ethical-pack classification and ranking for ethical domain, control, and risk queries
- 🔄 Uses a single configured local K-AIDF repository root as the first content model

## Next Steps for Enhancement

1. Add proper logging and monitoring
2. Support more than one repository root if needed
