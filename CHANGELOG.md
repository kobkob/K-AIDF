# Changelog

All notable changes to this workspace repository will be documented in this file.

The format is based on Keep a Changelog and the workspace follows SemVer while in `0.y.z` development.

## [Unreleased]

## [0.7.0] - 2026-12-22

### Added

- `agent-aidf`: Crypto-Agility v1 (#186). `kob audit --crypto-policy standard|hybrid-pqc` checks the integrity records in `.kaidf/action-log.jsonl` and exits 1 when the policy fails. `hybrid-pqc` requires a sha256 + sha3_256 envelope that declares the `ed25519+ml-dsa-65` scheme. Signature bytes are not verified yet.
- `agent-aidf`: KAIDF-AMM scorecard (#187). `kob audit --format scorecard` emits the 0-100 score, the per-dimension breakdown, the maturity level, the priority gaps and a sealed integrity envelope, as JSON or Markdown (`--markdown`). `kob audit --format pdf --output FILE` writes an executive PDF with a built-in generator and no external dependency.
- `agent-aidf`: Git enforcement hooks (#188). `kob hooks install [--pre-push] [--force]`, `kob hooks status` and `kob hooks uninstall`. The pre-commit hook checks the `.kaidf/` contract, credentials in the staged diff and staged `.env` files. The opt-in pre-push hook runs the audit gate, which blocks on critical findings. A hook kob did not install is kept as `<hook>.kob-backup` with `--force`.
- `agent-aidf`: `kob hooks run [--full] [--base REF]` runs the same deterministic checks on demand and in CI. `--base` diffs `REF...HEAD` (CI passes the pull request base); `--full` adds the audit gate. `kob hooks ci-template` writes `.github/workflows/kaidf-enforcement.yml`, a pull-request job that runs the full gate (#100).
- `agent-aidf`: `kob audit --export-board-pack DIR` writes a board pack from one audit run: `scorecard.json` (sealed, with the repository fingerprint), `dimensions.csv`, `executive-report.pdf` and `board-pack-fingerprint.json`. The fingerprint is a SHA-256 over `HEAD` and every repository file, so re-exporting an unchanged repository reproduces every byte (#101).

### Changed

- `agent-aidf`: action-log entries carry an `integrity` envelope (`digest_alg`, `digest`, `secondary_digest_alg`, `secondary_digest`, `signature_scheme`). Entries written before this change are unchanged and still valid.
- The translation template is regenerated for the new command help.
- `agent-aidf`: `.kaidf/contract.json`, instant and scanned app manifests, and `kob audit --json` output carry the crypto-agility `integrity` envelope. The QLoRA dataset rows are unchanged; its envelope is a sidecar, `datasets/qlora-corpus.jsonl.integrity.json` (#186). Readers that predate the envelope ignore the new key.

### Fixed

- `agent-aidf`: generator bridge tests no longer depend on a `kaidf_gen` installed in site-packages or on `PYTHONPATH`.

## [0.7.0-rc1] - 2026-12-05

### Added

- Quality gate (#33): `pytest-cov` is a dev and CI dependency, and the coverage tables are recorded on the issue. A blocking end-to-end test runs the whole chain (`kob init`, `kob scan`, `kob model-setup`, `kob mentor`, `kob audit`, MCP search and fetch) in a clean directory with a deterministic model; in CI a missing generator fails it instead of skipping it. A non-blocking nightly workflow runs the same chain against a live local model
- Tests: the Textual app is driven for real under Pilot (launch, `/status`, unknown command, `/exit`), and `kob menu` is covered through the command path (#33)
- `agent-aidf`: `kob preflight` checks what a model run needs before it starts: the scaffold is writable, the local runtime answers, the model is downloaded, and the model-setup profile can run. Each missing item says how to fix it, and `--fix` offers `ollama pull` after confirmation. `kob mentor` and `kob review` run the same checks; in a terminal they ask before going on past a missing item, and in a script they print the problems and continue (#163)
- `agent-aidf`: semantic retrieval for the RAG layer. With `rag.semantic.enabled` in the model-setup profile, the corpus is embedded by the local Ollama runtime (`/api/embed`, `embedding_model` defaults to `nomic-embed-text`) into `.kaidf/rag/semantic-index.json`, rebuilt incrementally by chunk content. Lexical BM25 and semantic similarity are fused with reciprocal rank fusion. Without an embedding runtime the ranking stays lexical and says so (#166)
- `agent-aidf`: `kob review` adds the project passages retrieved for the instruction to the prompt, quoted as data, not instructions (#166)

### Changed

- The translation template (`locale/agent_aidf.pot`) is regenerated from the source: it had 50 messages for 109 translatable strings. A test keeps it in step with the code (#33)

### Fixed

- `kob init` without the K-AIDF generator prints how to install it and exits with status 2, instead of a traceback (#33)
- MCP: a document whose front matter does not parse, or that is not UTF-8, is left out of the index and logged, instead of making search and fetch fail for everyone (#33)
- `agent-aidf`: instant apps are checked before they are written or started. Python is compiled, JSON and YAML are parsed, and HTML container tags must open and close in order; a file that fails is refused and the refusal goes to `.kaidf/action-log.jsonl`. `kob review` on an app file asks the model to repair a failing revision up to two times, with the exact diagnostic, and refuses the write if it still fails (#8)
- `RELEASING.md`: the long lines are wrapped, so markdownlint passes across the repository

## [0.6.5] - 2026-12-04

### Added

- `agent-aidf`: `kob scan` bootstraps a project from its files: it detects languages, manifests, CI and apps, drafts the system map and blueprint, builds a RAG corpus and a synthetic QLoRA dataset with source hashes, and points `model-setup.json` at them. A credential in any file stops the scan; `--dry-run`, `--json` and `--yes` control the output (#157)
- `agent-aidf`: `kob scan` also ingests the URL sources of `model-setup.json` whose host is in `allowed_url_hosts` into the RAG corpus and the QLoRA dataset. Other hosts are never requested, and what was withheld is noted in the plan (#157)
- `agent-aidf`: `kob menu` opens a numbered keyboard menu over `status`, `mentor`, `models`, `scan` and `audit`. Without a terminal it lists the choices and exits, so it is safe in scripts (#159)
- `agent-aidf` web UI: the header shows the active model-setup profile: mood, strategy, RAG and QLoRA state, and any fallback (#159)
- `agent-aidf`: `kob mentor --transcript` lists every mentor question asked so far with its answer, in order, and the pending question apart; `--json` prints the same record for tooling (#90)
- `agent-aidf`: `kob review <path> "<instruction>"` asks the active model to revise one project document and shows the change as a unified diff. Nothing is written until you confirm, and declining leaves the file untouched. The path must stay inside the project, and each applied edit is logged with the model used. `--yes` follows the `kob scan --yes` rule (#91)
- Workspace: a Debian package `kaidf` (`/usr/bin/kob`) built by `make deb`, and `make install`, `make uninstall`, `make update` and `make upgrade`. Project `.kaidf/` and `~/.config/kaidf` are not package files, so upgrades and removal keep them (#158)
- `agent-aidf`: `kob scan` registers each detected `apps/<id>` by reference: a manifest in `.kaidf/apps/<id>/` whose entrypoint points at the project's own `main.py`. No source is copied, an existing manifest is never overwritten, and nothing is started (#157)
- `agent-aidf` web UI: the Mentor Q&A panel lists answered questions with their categories, documents and actions, and the pending question apart. It reads `GET /api/mentor/transcript` and refreshes after each mentor turn (#159)

- `kobkob-kaidf-generator`: the default doctrine under `docs/00-overview/` is complete: `kaidf`, `principles`, `decision-rights` and `glossary` are written, with no pending markers (#12)
- `agent-aidf` and `kobkob-kaidf-generator`: `kob init` ships a synthetic golden example for each Basic phase under `docs/<phase>/examples/`, so the mentor grounds its drafts from the first run. A test checks that the example reaches the mentor's prompt (Refs #164)

### Changed

- `agent-aidf` packaging: the `.deb` depends only on `python3` and `python3-venv`. Its Python libraries go into a private virtualenv at `/usr/lib/kaidf/venv`, created by the postinst from `requirements.txt`, because Ubuntu 22.04's packages are older than the agent needs (for example `python3-textual` 0.1.13). If the libraries are missing, `kob` says to run `install-deps.sh` instead of raising a traceback (#158)
- `agent-aidf` mentor: the prompt carries the phase's canonical template, its required sections, the Front Matter v2 skeleton, the audit criteria and a golden example when the project ships one, within a character budget (#164)
- `agent-aidf` mentor: a drafted file is checked before it is offered (front matter, visibility, credentials, template sections, echo of the template, JSON and YAML). A failing draft goes back to the model for up to two repairs and is not offered if it still fails; the phase acceptance gate uses the same checks (#165)
- `kobkob-kaidf-generator`: a file takes its body from `content:` or from `inline:`, never from both, and the spec `version` must be one the generator reads (`1.0`). The generator reports the version it used (#25)
- `kobkob-kaidf-generator`: contract version 2 declares `data/` as a required root and `policy/` as optional. The machine-readable example is tested against the default spec (#132)
- `kobkob-kaidf-generator`: the five KAIDF-AMM maturity levels have one spelling everywhere: Experimental, Assisted, Operational, Managed and Transformative. The maturity document and the root manifesto are corrected, with a regression test (#131)
- Workspace docs: `mcp-aidf/IMPLEMENTATION.md` describes the static bearer-token model, and `CONTEXT.md` describes the monorepo instead of nested repositories (#107)

### Fixed

- `agent-aidf` mentor: an app is created only by the operator's `/app` directive (`/app`, `/app web` or `/app shell`). Words in an answer no longer create apps, and the mentor never starts a server; `kob app-run` starts a web app (#129)
- `agent-aidf` instant apps: a running app is verified (its recorded process and an open port) before it is reported as running. A failed start is recorded and its process group ended; stop signals only the recorded process group, never a reused PID (#130)
- `make workspace-up` confirms that the pulled model is in the Ollama data volume and no longer writes the unused `KAIDF_LOCAL_INFERENCE` variable. `kob` reads the workspace `.env`, with variables already set in the environment taking precedence (#133)
- `agent-aidf` audit: the PII rules and the regulatory artifacts must hold their required content, not only exist, and a CI workflow must run tests or lint. Presence alone no longer earns those points (#135)
- Release: the release workflow builds the Debian package with `make deb` and attaches `kaidf_<version>_all.deb` to the GitHub Release (Refs #158)

## [0.6.4] - 2026-11-23

### Added

- `agent-aidf`: `kob models` lists the models of the active provider from its `/v1/models`, marks the one in use, supports `--json`, and reports an offline provider in one line (#143)
- `agent-aidf`: `kob model-setup` manages `.kaidf/model-setup.json`, a profile in three layers: the profile (mood, parameters, instructions), RAG over project documents and allowlisted URLs under the visibility and credential rules, and a QLoRA adapter with an Ollama Modelfile export and a base-model fallback. `kob status` and the mentor use it (#156)
- `agent-aidf`: the workspace commands (`packs`, `docs`, `find`, `open`, `chat`, `apps`, `app-*`, `contracts`, `contract-*`) are root `kob` subcommands with help text (#155)

### Security

- `agent-aidf` web UI: the API token is no longer served to any loopback client. Open the URL that `kob` prints (`/?token=...`) once to start a session; `GET /api/status` requires that session or the `X-KAIDF-Token` header (#114)
- `kobkob-kaidf-generator`: `repo.name` must be a single directory name, and the target is resolved inside `--out` before anything is created, so a spec cannot write outside it (#117)
- `agent-aidf`: extension hardening: header values with control characters, including ESC and CSI/OSC sequences, are rejected; the consent prompt escapes every field and shows the entrypoints and topics; the loader drops contributions outside the declared `Entrypoints`; download redirects are checked at every hop; archives are inspected in one pass and refused before a member is decompressed past the limit (#128)
- CI: the three component workflows declare `permissions: contents: read`, pin actions by commit SHA, pin markdownlint-cli2 to 0.24.1 and the `mcp-aidf` and LocalAI base images by digest, and install Python dependencies from lock files (ruff pinned to 0.17.6). Dependabot tracks the pins (#127)

### Changed

- `agent-aidf` web UI: without a session, `GET /` returns `401`; the token is redacted from the access log (#114)
- `kobkob-kaidf-generator`: `metadata_defaults` apply only to Markdown files; a non-Markdown file that declares `front_matter` is a spec error (#118). The default spec's duplicate sections are merged; the generated tree is unchanged
- `mcp-aidf`: tool execution failures return `isError: true` results in HTTP 200 instead of HTTP 403, 404, 503 or 500; JSON-RPC protocol errors also use HTTP 200 (#116)
- `kob shell` is deprecated and scheduled for removal in v0.8.0. Each of its lines runs through the root CLI, and `mentor-status` and `mentor-reset` map to `kob mentor --status` and `--reset` (#155)
- `kob init` and `kob compile` run the generator in-process, found as an installed `kaidf_gen` or through `KAIDF_GENERATOR_DIR`. Nothing is installed or bootstrapped at runtime (#16)
- `kobkob-kaidf-generator`: the default spec ships inside the package (`kaidf_gen/specs/`), identical to `specs/kaidf.default.yaml` (#16)
- `agent-aidf` web UI: under `KOB_YOLO` the web UI refuses to start unless `kob ui --yolo-web` is passed, and the TUI does not start it under yolo (#114)
- `agent-aidf` README: the legacy "AI Controller" section describes provider selection, model precedence and the new commands (#21)
- `make mcp-up` and the new `make workspace-mcp-up` refuse to start without `SECRET_KEY` and `MCP_BEARER_TOKEN` in `.env`, and say how to set them. `make workspace-up` starts only the Ollama stack; the local MCP server is in the `mcp` profile and is started by `make workspace-mcp-up` (#9)

### Fixed

- `agent-aidf` web UI serves requests on threads, so `/api/status`, `/api/exit` and the TUI's exit no longer wait for a running mentor call (#115)
- `agent-aidf` web UI `/api/mentor` returns `400 invalid_request` for malformed or wrong-typed bodies and `413` above 64 KiB, instead of `500` (#119)
- `agent-aidf` `kob ui`: the web UI is not started under `KOB_YOLO` without `--yolo-web`, and its refusal says how to opt in (#114)
- `agent-aidf` `run_shell` commands have a 600 s limit (set with `KOB_SHELL_TIMEOUT_SECONDS`), get no stdin, and a timeout stops the whole process group. Non-UTF-8 output no longer raises (#120)
- `agent-aidf` `chat()` reports unusable URLs instead of raising: a bare `OLLAMA_HOST=host:port` gets `http://`, other non-http(s) addresses are refused before any request, `http.client` errors are retried as transient, and non-object JSON replies are reported (#121)
- `agent-aidf` the global `--project` and `--repo` options are passed to the TUI, and a missing project directory exits with code 2 instead of a traceback (#122)
- `agent-aidf` `kob shell`: an apostrophe in `chat` or `find` text is kept, other unclosed quotes get a short explanation, and Ctrl+C cancels the line or the running command without ending the session (#123)
- `agent-aidf` `/ui`: a busy port or missing web assets is reported in the TUI, which keeps running; errors from the web UI worker no longer end the TUI (#124)
- `agent-aidf` web UI: pressing Enter during a request keeps the typed text, and a failed `/exit` is reported instead of showing "Session ended" (#125)
- `agent-aidf` tests: an instant-app server started by a test is stopped when the test ends, including after a failed assertion, so no process or port is left behind (#126)
- `make mcp-up` could not start from the documented `.env` setup: `MCP_BEARER_TOKEN` was missing from the workspace template and was not exported to compose (#9)

## [0.6.3] - 2026-11-17

### Added

- `mcp-aidf/scripts/mcp_client.py`: declarative JSON client for MCP tool calls (`initialize` then `tools/call`), reading the bearer token from the environment variable named by `token_env` so it is not stored on disk (#154)

### Security

- `mcp-aidf` startup log: when `MCP_BEARER_TOKEN` is unset, the temporary token is logged as a one-way fingerprint, never in full (#84)
- `agent-aidf` credential scanner: GitHub OAuth, user, server and refresh tokens (`gho_`, `ghu_`, `ghs_`, `ghr_`), Stripe restricted keys (`rk_live_`, `rk_test_`) and Slack config and refresh tokens (`xoxe`, `xoxr`, `xoxs`) are reported; documentation placeholders are not (#89)
- `agent-aidf` withholds documents whose `visibility` is `private` or unknown from search, the shell and the LLM context; `load_documents(..., include_private=True)` opts in (#14)
- `mcp-aidf` authenticates before it reads the request body, so an unauthenticated request costs no JSON parse, and a body over 256 KiB gets `413` (#26)
- `mcp-aidf` rate limit, `MCP_RATE_LIMIT_PER_MINUTE` (default 120 per minute): counted per token, or per address for unauthenticated requests; over the limit the endpoint answers `429` with `Retry-After`. gunicorn gets request timeouts and request-line and header limits (#26)

### Changed

- `agent-aidf` and `mcp-aidf` share the document indexing rules in `agent_aidf/index.py`. The agent now also classifies documents with the Portuguese doctrine keywords, and a file directly under `docs/` is in the `root` phase for both components (#15)
- `mcp-aidf` rechecks the repository for changes at most every `MCP_INDEX_CHECK_INTERVAL` seconds (default 2) instead of on every request; `0` restores the per-request check (#26)
- Licensing aligned to Ricardo Filipo as copyright holder and CLA assignee: `LICENSE` files, `license = MIT` in `pyproject.toml`, the CLA allowlist and the root CODEOWNERS; the nested CODEOWNERS files, which GitHub never read, are removed (#6)
- The README gains a Licensing section, and the CLA allowlist covers the root CODEOWNERS maintainers (#6)

### Fixed

- `mcp-aidf`: a document without a `visibility` field is internal, as the README and the shared index contract state; the search and fetch tool descriptions state the visibility rules (#83)
- `mcp-aidf`: a misconfigured `AIDF_REPO_ROOT` no longer returns the server's absolute path in the `evaluate_repository_maturity` error (#27)
- `kob audit` falls back to a filesystem walk when `git` is missing or `git ls-files` fails, instead of crashing (#80)
- `mcp-aidf/.env.example` leaves `SECRET_KEY` and `MCP_BEARER_TOKEN` empty, so compose refuses to start until they are set; the root `docker-compose.local.yml` maps host port 8080 to the container's port 7777 (#29)
- `mcp-aidf` `search` enforces the advertised `limit` range of 1 to 50: values outside it, such as `0`, `-1`, `51` or `100000`, get `-32602` instead of an oversized or reversed result (#82)
- `mcp-aidf/scripts/check.sh` runs pytest, as CI does, so `test_maturity_tools.py` is no longer skipped silently (#106)

## [0.6.2] - 2026-11-13

The v0.6.2 milestone: the Rich terminal output and the help system, modular docs, notebook appliances, the EasyPanel container bundle, and the triage hardening (#4, #28, #71, #87, #88, #92, #93, #108-#113, #137).

### Fixed

- Runtime state under `.kaidf/` is written atomically, and a corrupt state file is moved aside with a warning instead of failing `status`, `mentor`, the TUI and the web UI (#110)
- `kob init --force` generates the new scaffold before touching `.kaidf/`, keeps the old one as `.kaidf.bak-<timestamp>` and carries the mentor state, apps, contracts and policy over (#109)
- Changelog sections for the tags v0.4.2, v0.5.5 and v0.5.6, which were missing between 0.6.0 and 0.1.3; the repeated LocalAI and inference-providers bullets of 0.6.0 are removed. `agent-aidf/webui/package.json` (still 0.1.0) joins the version sources: `scripts/bump-version.sh` sets it and `scripts/check-version.sh` checks it (#113)
- `docker-compose.local.yml`: the Ollama service publishes its port on loopback only (`127.0.0.1:11434`), since Ollama has no authentication and Docker's port publishing bypasses ufw, and the image is pinned by digest instead of `latest` (#112)
- `agent-aidf` `kob audit` scores the layouts `kob init` and the generator actually produce: the scaffold is `<root>/.kaidf/` when it exists, else the audited root itself, and scaffold-owned artifacts (`README.md` and `docs/`, `mentor-workflow.json`, `policy/*.yaml`, `specs/*.yaml`, `docs/20-ethical-model/*.json`, `data/manifests/*.yaml`) are looked up there first and then at the root, while the credential scan and CI checks stay on the root. Before, a fresh `kob init` project could not reach 100 and a standalone generated repository could not earn 43 points. Details and remediations name the path that was checked, and the report and JSON output state the scaffold path. In a repository audited without `.kaidf/` the `mentor-state` remediation no longer asks to run `kob mentor`, which only runs inside a project (related: #16)
- `kobkob-kaidf-generator`: `kaidf_gen.__version__` is read from the package metadata instead of a hard-coded `0.1.0`; the `dev` extra declares `packaging` for the test that checks it (#81)
- `mcp-aidf`: spec-compliant handshake over the MCP Streamable HTTP transport. JSON-RPC notifications such as `notifications/initialized`, and JSON-RPC responses sent by the client, are acknowledged with HTTP `202` and an empty body instead of a `-32601` error, `ping` returns an empty result, `initialize` negotiates `2024-11-05`, `2025-03-26` and `2025-06-18` (the newest on an unknown request), and an unsupported `MCP-Protocol-Version` header is refused with HTTP `400`. The official MCP SDK clients, which failed right after `initialize`, now complete the handshake; an integration test drives the official `mcp` Python SDK client against the server (see `mcp-aidf`'s own changelog)
- CLA check (`.github/workflows/cla-check.yml`): `signatures/cla.json` is the object the CLA Assistant reads (`{"signedContributors": []}`) instead of an empty list, which made the action crash on every pull request; the `pull_request_target` activity type is `synchronize` (the previous `synchronized` does not exist, so new pushes never re-ran the check); an `issue_comment` trigger lets contributors sign with the standard comment; the action is `contributor-assistant/github-action` pinned by SHA (v2.6.1) running with explicit `GITHUB_TOKEN` permissions instead of the unset `KOBKOB_CLA_PAT` secret; `eltonaquino` joins the allowlist

### Added

- `kob status` shows the phase pipeline, the KAIDF-AMM scorecard, extensions and the active model with Rich, and `kob status --json` prints the same data. `kob mentor` puts the current question in a panel with maturity and ethics tags. Plain output is kept outside an interactive terminal (#4)
- `mcp-aidf` container image bundles the `agent-aidf` audit engine and `git` (#71), so `evaluate_repository_maturity` and `get_maturity_scorecard` answer `200` in the container. The image is built from the repository root (`docker build -f mcp-aidf/Dockerfile .`), with a `HEALTHCHECK` on the protected-resource metadata and a `.dockerignore` for the root context. `mcp-aidf/scripts/check-image.sh` builds it and checks the tools, and the `mcp-aidf CI` workflow runs it in an `image` job
- `deploy/easypanel/easypanel.json` (#137): an EasyPanel schema for `mcp-aidf`, imported with the panel's "Create From Schema". It creates one App service built from this repository (build path `/mcp-aidf`, `Dockerfile`, branch `main`), a domain on the service's generated host that targets container port `8000`, a `workspace` volume mounted at `/workspace`, and the environment `PORT=8000`, `MCP_PUBLIC_URL=https://$(PRIMARY_DOMAIN)`, `AIDF_REPO_ROOT=/workspace` and an empty `MCP_BEARER_TOKEN` to fill in before the first deploy. `deploy/easypanel/README.md` describes the file
- `docs/06-deploy/` (#137): a deployment section with the EasyPanel guide (`easypanel.md`): importing the template, the two `/workspace` layouts and how to fill the volume, verification with `curl`, connecting Claude Code, Claude Desktop (through `mcp-remote`), Cursor and Roo Code with the bearer token, current limitations and troubleshooting
- `agent-aidf` per-command help (#92): every built-in command's `-h` shows a description and worked examples, and the new `kob help` lists the commands (one line each) while `kob help <command>` prints the same page as `kob <command> -h`, including nested commands such as `kob help ext list`. `kob audit` documents `--severity`, `--fail-under`, `--fail-on-critical` and `--json` with their exit codes, `kob ext` documents the `-x` install flag, and `kob appliance` documents `init` and `template`. An unknown command name fails with exit code `2` and suggests the closest match. `help` is a reserved command name that extensions cannot claim
- `agent-aidf` `kob ext list` (#88): read-only inventory of the built-in and user extensions with their version, author, origin, load state (loaded, failed, disabled or shadowed), CLI arguments, top-level handlers, subcommands and prompt interceptors. User extensions show install integrity: the installer now writes `.kob-install.json` (archive SHA-256 and per-file SHA-256), and the listing reports `verified`, `MODIFIED` (with the changed files), `no-record` or `unreadable`. `--json` prints the same inventory as `schema_version: 1`
- `agent-aidf` `kob appliance init --from-notebook <file.ipynb>` (#87): reads the settings in the notebook cell tagged `kaidf-config` (a fenced YAML block: `project_name`, `model`, `audit_fail_under`) without running any cell, creates `.kaidf/` when it is missing, and records the settings with the notebook's name, title and SHA-256 in `.kaidf/appliance.yaml`. Notebooks that carry secret-looking keys are refused. `kob appliance template <file.ipynb>` writes a starter notebook for Google Colab, Kaggle and JupyterLab (install, init and audit cells)
- `agent-aidf` placeholder rule in `kob audit`: a YAML or JSON artifact whose top-level key `placeholder` is `true` scores 0 with a "fill in" remediation instead of a "create" one; `kob init` records the spec it used as `.kaidf/specs/kaidf.yaml`
- `kobkob-kaidf-generator` default scaffold ships `policy/pii-masking-rules.yaml`, `policy/hitl-config.yaml`, `policy/budget.yaml`, `docs/20-ethical-model/risk-assessment.json`, `docs/20-ethical-model/explicability-schema.json` and `data/manifests/dataset-audit.yaml` as marked placeholders with guidance, so every `kob audit` check is reachable from a generated repository; `docs/contract.md` and the `docs/30-kaidf-amm/` pages describe the layout and placeholder rules (related: #16)
- `mcp-aidf` `evaluate_repository_maturity` reports `scaffold_path`, where the engine looked for the scaffold-owned artifacts (`<repo_root>/.kaidf` in a `kob init` project, `repo_root` itself for a generated repository audited directly), since every remediation path in the backlog depends on it (related: #16)
- `agent-aidf`: `tests/test_audit_matrix_contract.py` loads the generator's `specs/kaidf.default.yaml` and asserts its `audit_matrix` block equals `audit.py` `DIMENSION_SPECS` exactly (dimension ids, names and points; check ids, titles and points, in order), skipping with a reason when the sibling checkout is missing; the `agent-aidf` CI workflow now also runs on changes to that spec
- `.github/workflows/release.yml`: one release workflow at the repository root, run on `v*` tags. `verify-version` checks the tag against the version in the three `pyproject.toml` files and `SERVER_VERSION` in `mcp-aidf/app.py`, and requires a `## [<version>]` heading in the four changelogs; the three component CI workflows then run through `workflow_call`; `build` makes the `agent-aidf` and `kobkob-kaidf-generator` sdists and wheels and a versioned `mcp-aidf` tarball; `release` publishes them in a GitHub Release with generated notes, as a prerelease for tags that contain a `-` (for example `-rcN`). Every action is pinned by commit SHA. PyPI publishing is left out until a trusted publisher exists
- `scripts/bump-version.sh <version>` sets the four version sites and reports which changelogs still need a `## [<version>]` section; `scripts/check-version.sh <version>` is the check the workflow runs, also available as `make check-version VERSION=x.y.z` (and `make bump-version VERSION=x.y.z`)
- `.github/PULL_REQUEST_TEMPLATE.md` at the root, consolidating the three nested templates

### Changed

- The root `README.md` describes the current state: the `kob` commands that exist, the components without the migration and OAuth claims, and a single integration section (the duplicated blocks are gone). `make agent-ui` is described as the web UI. The overview image moves to `docs/assets/k-aidf-overview.png` and is palette-optimized from 1.8 MB to 250 KB (#111)
- `mcp-aidf` container image: the listen port comes from the `PORT` environment variable, default `7777` as before, so `mcp-aidf/docker-compose.yml` is unaffected (#137; see `mcp-aidf`'s own changelog)
- `mcp-aidf CI` also runs when `deploy/**` or `docs/**` change: `tests/test_easypanel_template.py` checks the EasyPanel template against the Dockerfile and `app.py`, and `tests/test_workspace_docs.py` indexes the workspace `docs/` tree, now including `06-deploy` (#137)
- `docs/` reorganised into numbered sections (#93): `01-basics/` (quickstart, installation, concepts), `02-architecture/` (the five KAIDF-AMM dimensions, the extension runtime, security), `03-commands/` (a reference page per `kob` command), `04-interfaces/` (WebUI and TUI) and `05-models/` (inference providers, `AIDF_MODEL` precedence), with an index at `docs/README.md`. `docs/00-overview/inference-providers.md` moved to `docs/05-models/inference-providers.md`
- `mcp-aidf` indexes the workspace `docs/` sections: a document under `docs/<section>/` takes the section as its `phase`, and a file directly under `docs/` (such as the index) is in phase `root`. The canonical doctrine paths under `docs/00-overview/` are unchanged, because `contracts/index-contract` and generated repositories depend on them (#93)
- `kobkob-kaidf-generator`: the `audit_matrix` block of `specs/kaidf.default.yaml` mirrors the `kob audit` engine exactly: the same five dimensions and the engine's 15 checks with their ids, titles and points, each with an `evidence` line describing what the engine verifies. The previous 16-check declarative matrix shared the KAIDF-AMM v1.0 name with the engine but was never scored by any tool; its dropped checks (regulatory mappings, pre-commit hooks, security gates, filled phase deliverables, request timeouts) are listed as planned for v1.1 in the generated `docs/30-kaidf-amm/README.md`
- `kobkob-kaidf-generator`: `docs/30-kaidf-amm/audit-matrix.csv` and the summaries and check tables of the dimension pages are rendered from the `audit_matrix` block (`content: "audit_matrix:csv"`, `<!-- audit_matrix:summary <dimension-id> -->` and `<!-- audit_matrix:checks <dimension-id> -->` markers) instead of being static templates, so they cannot drift from it. The generated README, dimension pages and report template say that v1.0 scores the presence and parseability of the listed artifacts, not their substance
- `RELEASING.md` describes the monorepo flow: one `vX.Y.Z` tag releases the three components, with the bump, changelog, commit and tag steps and what the workflow verifies and builds. The component `RELEASING.md` files point to it, and `CONTRIBUTING.md` no longer describes the components as separately committed and tagged repositories
- `kobkob-kaidf-generator`, `mcp-aidf`: added the `0.6.1` changelog section that the `v0.6.1` bump had left out (both ship `0.6.1` with no functional changes)

### Removed

- `OPEN_ISSUES.md` and `ISSUES.md`: two snapshots of the open issues from 2026-09-22 that had gone stale. GitHub issues are the list (#111)
- the nested `agent-aidf/.github/`, `kobkob-kaidf-generator/.github/` and `mcp-aidf/.github/` directories. GitHub Actions only reads the root `.github/workflows/`, so their `release.yml` never ran: tags `v0.5.5`, `v0.5.6`, `v0.6.0-rc1`, `v0.6.0` and `v0.6.1` produced no build, no GitHub Release and no tag-time verification

### Security

- `kob --yolo` no longer runs shell commands proposed by the mentor: they wait for a bare `yes`, and only file writes are applied without asking. Repository text and earlier answers reach prompts inside `<untrusted>`, and writes into `.git/`, `.kob/` and instant-app `main.py` files are refused (#108)

## [0.6.1] - 2026-11-06

Security hardening release. Consolidates PRs #85 and #86, which close #67, #68, #78 and #79.

### Security

- `agent-aidf` `kob -x` (#68, PR #86): a remote (`https://`) extension installs only after the operator approves a summary (name, author, version, source, SHA-256) with `[y/N]`, or with `--yes`. Without a terminal, a remote install fails unless `--yes` is given. `--sha256 <hash>` pins the archive digest for remote and local sources and is checked before extraction
- `agent-aidf` extensions can no longer preempt built-in commands (#78, PR #85): built-in subcommands are never offered to extension handlers, top-level extension handlers run only when no subcommand is given, and an extension subcommand that reuses a built-in or already-claimed name is refused with a warning
- `agent-aidf` `kob audit` credential scan (#79, PR #85) recognizes OpenAI project keys, GitHub tokens (`ghp_`, `github_pat_`), Slack tokens (`xox[bap]-`) and Stripe live keys. Files over 1 MB are named in the check detail as not scanned

### Fixed

- `agent-aidf` `Words` extension (#67, PR #85) answers only when the whole prompt is a presentation question or greeting, with an optional short greeting before and closing word after. A phrase inside a request, such as `traduza 'how are you'`, now reaches the model

## [0.6.0] - 2026-10-30

General availability. This release consolidates the 0.6.0 milestones:

### Highlights

- **KAIDF-AMM Engine:** a deterministic governance audit engine with a dedicated taxonomy of dimensions, checks and severities, backed by a comprehensive unit test suite (`agent-aidf`, `kobkob-kaidf-generator`)
- **MCP Maturity Tools:** `get_maturity_scorecard` and `evaluate_repository_maturity` for audit and automated generation of a mitigation backlog (`mcp-aidf`)
- **Dynamic Extensions Runtime:** a dynamic module system under `ext/` supporting the core `Ext` and `Words` modules (`agent-aidf`)
- **Model Flexibility:** dynamic support for local and remote models through `--model` and standardized environment variables (`agent-aidf`)
- **Enterprise LocalAI Stack:** the `docker-compose.localai.yml` manifest, the `make workspace-localai` automation and B2B inference documentation

### Added

- `agent-aidf` `kob audit`: a read-only KAIDF-AMM v1.0 scorecard for a repository (five dimensions, per-check severities, `--severity`, `--json`, `--fail-under`, `--fail-on-critical`), also available as `audit [path]` in the shell. The generator ships the `kaidf-audit` skill manifest it checks (see `agent-aidf` and `kobkob-kaidf-generator` changelogs)
- `mcp-aidf` maturity tools: `get_maturity_scorecard` and `evaluate_repository_maturity`, built on the `agent-aidf` audit engine, with path confinement under `AIDF_REPO_ROOT`, primary-token-only evaluation, and a `503` when `agent-aidf` is not installed (see `mcp-aidf`'s own changelog)
- `agent-aidf` runtime extension system: kob scans the built-in `ext/` directory and `$KOB_EXTENSIONS_DIR` at boot, extensions can add flags, subcommands and handlers, `kob -x <source>` installs a `.tgz` from a local path or `https://` URL, and the core `Words` extension answers presentation questions
- `agent-aidf` `kob --model <name>` picks the model for a single run across `mentor`, `shell`, `ui` and `serve`; the web UI header shows the kob logo
- `kobkob-kaidf-generator` bootstrap falls back to cloud environments (Kaggle/Colab) when the default path is unavailable
- `docker-compose.localai.yml` and `make workspace-localai` / `make workspace-localai-down`: a LocalAI stack with an OpenAI-compatible API on port 8080. The first boot downloads the AIO models and backends; the `/readyz` healthcheck allows 20 minutes of `start_period` for that. Backends persist in the named volume `localai-backends`, so a recreated container does not download them again. Warm boots still take about 7 minutes because the AIO image re-imports its preloaded models on every start (see `docs/00-overview/inference-providers.md`)
- `docs/00-overview/inference-providers.md`: provider architecture (Ollama vs. LocalAI vs. OpenAI/Groq), the `kob` environment variables that select and point the provider, and the on-premises deployment steps. `./models/` is ignored by Git
- `kobkob-kaidf-generator` `0.1.5`: the 5 K-AIDF Basic delivery phases now have their own default-spec directories (`docs/01_intent_constraints/` … `docs/05_verification_transfer/`), and `kob init` ships the maturity-model and ethical-model packs by default (see `kobkob-kaidf-generator`'s own changelog)
- `agent-aidf` `0.5.1`: the mentor workflow now always targets `.kaidf/mentor-workflow.json` across the CLI, TUI, shell, legacy CLI, and web UI, and `agent-aidf` is fully deprecated as a shell command name in favor of `kob` (see `agent-aidf`'s own changelog)
- `agent-aidf` `0.5.2`: kob now states a stable identity and grounds KAIDF answers in the manifesto, `/shell`/default chat use an open unrestricted prompt (mentor remains the only path that mutates files), and both the TUI and web UI show a live status indicator (verb + elapsed time + token count) instead of a static "Thinking..." label (see `agent-aidf`'s own changelog)
- `agent-aidf` `0.5.3`: the chat/mentor request timeout is now configurable via `AIDF_CHAT_TIMEOUT_SECONDS` (default raised from 120s to 300s for slower machines), and both the TUI (`/copy`, `/copy-all`) and web UI ("Copy last", "Copy all") can now copy replies out to the system clipboard (see `agent-aidf`'s own changelog)
- `agent-aidf` `0.5.4`: mentor's question order now follows the real 5 K-AIDF Basic phases with completion gated on actual filled-in artifacts plus explicit acceptance (not raw step count); kob can propose confirmed `write_file`/`run_shell` actions during mentor, with a new `kob --yolo` mode to skip that confirmation (always with a bold warning banner); `/shell`, `/compile`, `/gen` are CLI-only now; the `/copy` clipboard bug is fixed; and kob's identity no longer misattributes the underlying model to Kobkob LLC (see `agent-aidf`'s own changelog)
- root workspace automation via `Makefile`, shared env scripts, and `.env.example`
- `make workspace-up` now installs and starts a local OLMo-over-Ollama Docker stack sized to the host: `scripts/detect-ollama-model.sh` picks a model tag from detected RAM/disk/GPU (falling back between `olmo2:7b-1124-instruct-q4_K_M` and `olmo2:13b-1124-instruct-q4_K_M`, or erroring clearly if the machine can't run either), `scripts/workspace-up.sh` starts `docker-compose.local.yml` (now with a healthcheck and `restart: unless-stopped`, plus an optional `docker-compose.gpu.yml` NVIDIA overlay), pulls the model, and persists `AIDF_MODEL`/`OLLAMA_HOST`/`KAIDF_LOCAL_INFERENCE` into the workspace `.env`; `make workspace-down`/`workspace-logs` and a new `make agent-tui` round it out
- `.env.example` documents `AIDF_CHAT_PROVIDER`, `OLLAMA_HOST`, `AIDF_MODEL`, and `AIDF_OLLAMA_MODEL` for the new local-inference path (see `agent-aidf`'s own changelog for the `kob`-side wiring)

### Security

- `mcp-aidf` (#29): the Docker image now runs as an unprivileged `appuser` and serves the app with `gunicorn` instead of the Flask development server; `requirements.txt` pins every runtime dependency (Flask `3.1.3`, Werkzeug, PyYAML, gunicorn, and transitive packages) instead of `Flask==3.0.0` plus an unpinned `PyYAML`; the hardcoded `SECRET_KEY` placeholders are gone (`docker-compose.yml` now requires `SECRET_KEY` from the environment, `.env.example` and `scripts/env-common.sh` no longer default to `change-me`, and `scripts/load-mcp-env.sh` no longer prints the secret); without `SECRET_KEY`, direct runs of `app.py` use a random per-process secret instead of `dev-key-change-in-prod` (see `mcp-aidf`'s own changelog)
- `agent-aidf` (#30): the web UI's `POST /api/mentor` and `POST /api/exit` require a per-process token (`X-KAIDF-Token`, 401 when missing, 403 when wrong), and every route rejects non-loopback `Host` and cross-origin `Origin` headers with 403 (see `agent-aidf`'s own changelog)
- `kobkob-kaidf-generator` (#22): `load_template_by_key` rejects keys that resolve outside the packaged template library (e.g. `../../etc/passwd`) with `UnsafePathError` (see `kobkob-kaidf-generator`'s own changelog)

## [0.5.6] - 2026-10-20

### Added

- `agent-aidf` KAIDF-AMM v1.0 audit: the five-dimension audit matrix spec (#50), the audit engine that scores a repository against it (#51), and the `kob audit` command with its REPL integration (#52)

## [0.5.5] - 2026-10-16

### Security

- `agent-aidf` (#30): the web UI routes require the per-process token and reject foreign `Origin` and `Host` headers
- `agent-aidf` (#22): template loading rejects paths that resolve outside the packaged template library (path traversal)
- `mcp-aidf` (#27): internal error details are no longer returned to clients, the protocol version is validated, and `signatures/cla.json` is initialized

### Fixed

- `kobkob-kaidf-generator` (#23, #24): malformed YAML is handled cleanly and duplicate spec paths are rejected
- `kobkob-kaidf-generator` (#13): front matter v2 across every generated document template
- `agent-aidf` (#32): CRLF line endings and UTF-8 Portuguese titles in front matter
- `kob gen` (#39): relative `--out` and `--spec` paths resolve against the caller's working directory
- `agent-aidf` (#31): `is_affirmative` is stricter and `--port` is range-checked
- `mcp-aidf` (#15, #26): indexing is shared with `agent-aidf` and cached
- workflows (#44, #45): root GitHub workflows consolidated, the CLA check fixed for `main`, and lint enforced as a blocking CI step

## [0.4.2] - 2026-07-23

### Added

- `agent-aidf` interactive Textual TUI, dual-mode with the one-shot CLI, with a redesigned layout and i18n scaffolding
- `agent-aidf` web UI (React, shadcn and Flask) with `/exit`
- `kob` CLI with `status`, `shell`, `serve`, `compile` and `gen` commands, and local Ollama/OLMo inference scaffolding

## [0.1.3] - 2026-03-20

### Added

- workspace context tracking for ethical-model pack planning, packaging, and MCP integration

## [0.1.2] - 2026-03-20

### Added

- workspace context tracking for starter doctrine variants, additive doctrine packs, and maturity-model pack integration

## [0.1.1] - 2026-03-19

### Added

- workspace context updates tracking generator hardening, contract work, operational scripts, and downstream next steps

## [0.1.0] - 2026-03-17

### Added

- root workspace documentation and MIT license
- root repository standards: `.gitignore`, `.editorconfig`, `CODEOWNERS`, and `CONTRIBUTING.md`
- workspace context tracking in `CONTEXT.md`
- documented project structure for the nested `kobkob-kaidf-generator`, `agent-aidf`, and `mcp-aidf` repositories
- remote and release guidance for the workspace and child repositories
