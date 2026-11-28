# Workspace Context

## What This Workspace Is

This repository is a monorepo. It holds three components that share one history, one CI configuration, and one release flow:

- `kobkob-kaidf-generator` - the generator that turns a K-AIDF spec into a repository (`kaidf_gen`)
- `agent-aidf` - the `kob` terminal agent, the mentor, and the web UI
- `mcp-aidf` - the MCP server that gives AI clients read access to a K-AIDF repository

The root documents how they fit together. The components are not separate Git repositories: they have no `.git` of their own, and their `.gitignore` files are the only per-component repository files.

## Layout and Automation

- Root workflows in `.github/workflows/` run CI for each component (`agent-aidf-ci.yml`, `kobkob-kaidf-generator-ci.yml`, `mcp-aidf-ci.yml`), the release (`release.yml`), and the contributor license check (`cla-check.yml`).
- The root `Makefile` runs the tests (`make test-all`), the generator and agent entry points, the MCP Docker stack, the version checks, and the Debian package (`make deb`, `make install`, `make uninstall`, `make update`, `make upgrade`).
- `.env.example` lists the variables that the agent and the MCP server read.
- `CONTRIBUTING.md`, `RELEASING.md`, `CODEOWNERS` and `CONTRIBUTOR_LICENSE_AGREEMENT.md` apply to the whole repository.

## Components

### `kobkob-kaidf-generator`

- builds the default scaffold, the optional maturity-model and ethical-model packs, and the metadata v2 contract
- the canonical doctrine lives under `docs/00-overview/` and is complete: no pending markers
- a file takes its body from `content:` (a bundled `library:` key or the audit matrix CSV) or from `inline:`, never from both; the spec `version` must be one the generator reads (currently `1.0`)
- tests: `bash kobkob-kaidf-generator/scripts/check.sh`

### `agent-aidf`

- `kob` commands for project setup and status (`init`, `status`, `models`, `scan`, `review`, `menu`), the mentor workflow (`mentor`, with `--transcript` for the Q&A record), the audit (`audit`), instant apps, and the web UI
- project state lives in `.kaidf/` in each project: mentor state, instant apps, the RAG corpus, the model-setup profile, and the action log
- `kob scan` bootstraps a project from its own files and registers its detected apps by reference
- tests: `bash agent-aidf/scripts/check.sh`

### `mcp-aidf`

- serves `search` and `fetch` over MCP with a static bearer token; no OAuth server is implemented
- ranks canonical doctrine first, then starter variants, maturity and ethical packs
- tests: `bash mcp-aidf/scripts/check.sh`

## Validation

Each component is checked on its own with the scripts named above, and CI runs them on every pull request. Markdown is checked with `markdownlint`, Python with `ruff check` and `ruff format --check`.

## Open Items

- the default `LICENSE`, `CODEOWNERS` and `SECURITY.md` templates in the generator still carry placeholder text; they are tracked separately from the doctrine work
- decide whether the generated scaffold should record the spec version it was built from
