# Changelog

All notable changes to this project will be documented in this file.

The format is based on Keep a Changelog and the project follows SemVer while in `0.y.z` development.

## [Unreleased]

## [0.7.0] - 2026-12-22

### Added

- Crypto-Agility v1 (#186): integrity records carry a self-describing digest envelope (`digest_alg`, `digest`, `secondary_digest_alg`, `secondary_digest`, `signature_scheme`). Action-log entries are sha256 + sha3_256 sealed. Legacy `sha256:<hex>` records still verify. `kob audit --crypto-policy standard|hybrid-pqc` checks `.kaidf/action-log.jsonl` and exits 1 on failure. Signature bytes are not verified yet.
- KAIDF-AMM scorecard (#187): `kob audit --format scorecard` emits the 0-100 score, the per-dimension breakdown, the maturity level, the priority gaps and an integrity envelope, as JSON or Markdown with `--markdown`. `kob audit --format pdf --output FILE` writes an executive PDF from a dependency-free generator.
- Git enforcement hooks (#188): `kob hooks install [--pre-push] [--force]`, `kob hooks status` and `kob hooks uninstall`. The pre-commit hook checks the `.kaidf/` contract, credentials in the staged diff and staged `.env` files. The opt-in pre-push hook runs the audit gate. A hook kob did not install is kept as `<hook>.kob-backup` with `--force`.
- `kob hooks run [--full] [--base REF]` runs the same deterministic checks on demand and in CI. `--base` diffs `REF...HEAD` (CI passes the pull request base); `--full` adds the audit gate. `kob hooks ci-template` writes `.github/workflows/kaidf-enforcement.yml`, a pull-request job that runs the full gate (#100).
- `kob audit --export-board-pack DIR` writes a board pack from one audit run: `scorecard.json` (sealed, with the repository fingerprint), `dimensions.csv`, `executive-report.pdf` and `board-pack-fingerprint.json`. The fingerprint is a SHA-256 over `HEAD` and every repository file, so re-exporting an unchanged repository reproduces every byte (#101).

### Changed

- Action-log entries carry an `integrity` envelope. Entries written before this change are unchanged and still valid.
- The translation template is regenerated for the new command help.
- `contract.json`, instant and scanned app manifests, and `kob audit --json` output carry the crypto-agility `integrity` envelope. The QLoRA dataset rows are unchanged; its envelope is a sidecar, `datasets/qlora-corpus.jsonl.integrity.json` (#186). Readers that predate the envelope ignore the new key.

### Fixed

- Generator bridge tests no longer depend on a `kaidf_gen` installed in site-packages or on `PYTHONPATH`.

## [0.7.0-rc1] - 2026-12-05

### Added

- Tests: the Textual app is driven for real under Pilot (launch, `/status`, unknown command, `/exit`), and `kob menu` is covered through the command path (#33)
- `kob preflight` checks what a model run needs before it starts: the scaffold is writable, the local runtime answers, the model is downloaded, and the model-setup profile can run. Each missing item says how to fix it, and `--fix` offers `ollama pull` after confirmation. `kob mentor` and `kob review` run the same checks; in a terminal they ask before going on past a missing item, and in a script they print the problems and continue (#163)
- Semantic retrieval for the RAG layer. With `rag.semantic.enabled` in the model-setup profile, the corpus is embedded by the local Ollama runtime (`/api/embed`, `embedding_model` defaults to `nomic-embed-text`) into `.kaidf/rag/semantic-index.json`, rebuilt incrementally by chunk content. Lexical BM25 and semantic similarity are fused with reciprocal rank fusion. Without an embedding runtime the ranking stays lexical and says so. A remote provider never receives corpus text for embedding (#166)
- `kob review` adds the project passages retrieved for the instruction to the prompt, quoted as data, not instructions (#166)

### Changed

- The translation template (`locale/agent_aidf.pot`) is regenerated from the source: it had 50 messages for 109 translatable strings. A test keeps it in step with the code (#33)

### Fixed

- `kob init` without the K-AIDF generator prints how to install it and exits with status 2, instead of a traceback (#33)
- Instant apps are checked before they are written or started. Python is compiled, JSON and YAML are parsed, and HTML container tags must open and close in order. A file that fails is refused and the refusal goes to `.kaidf/action-log.jsonl`. `kob review` on an app file asks the model to repair a failing revision up to two times, with the exact diagnostic, and refuses the write if it still fails (#8)

## [0.6.5] - 2026-12-04

### Added

- `kob scan` bootstraps a project from its files: it detects languages, manifests, CI and apps, drafts the system map and blueprint, builds a RAG corpus and a synthetic QLoRA dataset with source hashes, and points `model-setup.json` at them. A credential in any file stops the scan; `--dry-run`, `--json` and `--yes` control the output (#157)
- `kob scan` also ingests the URL sources of `model-setup.json` whose host is in `allowed_url_hosts` into the RAG corpus and the QLoRA dataset. Other hosts are never requested, and what was withheld is noted in the plan (#157)
- `kob menu` opens a numbered keyboard menu over `status`, `mentor`, `models`, `scan` and `audit`. Without a terminal it lists the choices and exits, so it is safe in scripts (#159)
- The web UI header shows the active model-setup profile: mood, strategy, RAG and QLoRA state, and any fallback (#159)
- `kob mentor --transcript` lists every mentor question asked so far with its answer, in order, and the pending question apart; `--json` prints the same record for tooling (#90)
- `kob review <path> "<instruction>"` asks the active model to revise one project document and shows the change as a unified diff. Nothing is written until you confirm, and declining leaves the file untouched. The path must stay inside the project, and each applied edit is logged with the model used. `--yes` follows the `kob scan --yes` rule (#91)
- `kob scan` registers each detected `apps/<id>` by reference: a manifest in `.kaidf/apps/<id>/` whose entrypoint points at the project's own `main.py`. No source is copied, an existing manifest is never overwritten, and nothing is started (#157)
- The web UI's Mentor Q&A panel lists answered questions with their categories, documents and actions, and the pending question apart. It reads `GET /api/mentor/transcript` and refreshes after each mentor turn (#159)

- `kob init` ships a synthetic golden example for each Basic phase under `docs/<phase>/examples/`, so the mentor grounds its drafts from the first run. A test checks that the example reaches the mentor's prompt (Refs #164)

### Changed

- The `.deb` depends only on `python3` and `python3-venv`. Its Python libraries go into a private virtualenv at `/usr/lib/kaidf/venv`, created by the postinst from `requirements.txt`, because Ubuntu 22.04's packages are older than the agent needs (for example `python3-textual` 0.1.13). If the libraries are missing, `kob` says to run `install-deps.sh` instead of raising a traceback (#158)
- The mentor prompt carries the phase's canonical template, its required sections, the Front Matter v2 skeleton, the audit criteria and a golden example when the project ships one, within a character budget (#164)
- A drafted file is checked before it is offered: front matter, visibility, credentials, template sections, echo of the template, JSON and YAML. A failing draft goes back to the model for up to two repairs and is not offered if it still fails. The phase acceptance gate uses the same checks (#165)

### Fixed

- The mentor creates an app only from the operator's `/app` directive (`/app`, `/app web` or `/app shell`). Words in an answer no longer create apps, and the mentor never starts a server; `kob app-run` starts a web app (#129)
- Instant apps: a running app is verified (its recorded process and an open port) before it is reported as running. A failed start is recorded and its process group ended; stop signals only the recorded process group, never a reused PID (#130)
- `kob` reads the workspace `.env`, with variables already set in the environment taking precedence. The unused `KAIDF_LOCAL_INFERENCE` variable is gone (#133)
- The audit: the PII rules and the regulatory artifacts must hold their required content, not only exist, and a CI workflow must run tests or lint. Presence alone no longer earns those points (#135)

## [0.6.4] - 2026-11-23

### Added

- `kob models` lists the models of the active provider from its `/v1/models`, marks the one in use, supports `--json`, and reports an offline provider in one line (#143)
- `kob model-setup` manages `.kaidf/model-setup.json`: the profile (mood, parameters, custom instructions), RAG over project documents and allowlisted URLs, and a QLoRA adapter with an Ollama Modelfile export and a base-model fallback. `kob status` and the mentor use it (#156)
- The workspace commands (`packs`, `docs`, `find`, `open`, `chat`, `apps`, `app-*`, `contracts`, `contract-*`) are root `kob` subcommands with help text (#155)

### Security

- Web UI: the API token is no longer served to any loopback client. Open the URL that `kob` prints (`/?token=...`) once; it starts a session with an HttpOnly, SameSite=Strict cookie. `GET /api/status` requires that session or the `X-KAIDF-Token` header (#114)
- Extensions: header values with control characters (ESC, CSI, OSC) are rejected, and the consent prompt escapes every field. The loader enforces the declared `Entrypoints`, and the consent prompt shows the entrypoints and topics (#128)
- Extension downloads check every redirect hop: each must be https and keep the `.tgz` name. Archives are inspected in one pass, so a member whose declared size breaks the limit is refused before it is decompressed (#128)

### Changed

- Web UI: without a session, `GET /` returns `401`; the token in the printed URL is redacted from the werkzeug access log (#114)
- `kob shell` is deprecated and scheduled for removal in v0.8.0. Each of its lines runs through the root CLI, and `mentor-status` and `mentor-reset` map to `kob mentor --status` and `--reset` (#155)
- `kob init` and `kob compile` run the generator in-process, found as an installed `kaidf_gen` or through `KAIDF_GENERATOR_DIR`. Nothing is installed or bootstrapped at runtime (#16)
- Under `KOB_YOLO` the web UI refuses to start unless `kob ui --yolo-web` is passed; the TUI does not start it under yolo (#114)
- The README "AI Controller" section describes provider selection (`AIDF_CHAT_PROVIDER`), the model precedence and the new commands (#21)

### Fixed

- Web UI serves requests on threads: `/api/status`, `/api/exit` and the TUI's exit no longer wait for a running mentor call (#115)
- Web UI `/api/mentor` returns `400 invalid_request` for a malformed body, a body that is not a JSON object, or an `answer` that is neither a string nor null, and `413` above 64 KiB, instead of `500` (#119)
- `run_shell` commands have a 600 s limit (set with `KOB_SHELL_TIMEOUT_SECONDS`), get no stdin, and a timeout stops the whole process group. Non-UTF-8 output no longer raises (#120)
- `chat()` reports unusable URLs instead of raising: a bare `OLLAMA_HOST=host:port` gets `http://`, other non-http(s) addresses are refused before any request, `http.client` errors are retried as transient, and non-object JSON replies are reported (#121)
- The global `--project` and `--repo` options are passed to the TUI, and a missing project directory exits with code 2 instead of a traceback (#122)
- `kob shell`: an apostrophe in `chat` or `find` text is kept, other unclosed quotes get a short explanation, and Ctrl+C cancels the line or the running command without ending the session (#123)
- `/ui`: a busy port or missing web assets is reported in the TUI, which keeps running; errors from the web UI worker no longer end the TUI (#124)
- Web UI: pressing Enter during a request keeps the typed text, and a failed `/exit` is reported instead of showing "Session ended" (#125)
- Tests that start an instant-app server stop it when the test ends, even after a failed assertion (#126)

## [0.6.3] - 2026-11-17

### Security

- Credential scanner covers GitHub OAuth, user, server and refresh tokens, Stripe restricted keys and Slack config and refresh tokens; documentation placeholders (a run of eight identical characters, or `EXAMPLE`) are not reported (#89)
- `load_documents` withholds `visibility: private` and unknown-visibility documents from search, the shell and the LLM context unless `include_private=True` is passed (#14)

### Changed

- Document indexing rules live in `agent_aidf/index.py`, shared with `mcp-aidf`. Documents are classified with the Portuguese doctrine keywords too, a file directly under `docs/` is in the `root` phase, and `Document` carries `namespace` and `doctrine_priority` (#15)
- Licensing aligned to Ricardo Filipo as copyright holder and CLA assignee: `LICENSE` files, `license = MIT` in `pyproject.toml`, the CLA allowlist and the root CODEOWNERS; the nested CODEOWNERS files, which GitHub never read, are removed (#6)

### Fixed

- `kob audit` falls back to a filesystem walk when `git` is missing or `git ls-files` fails, instead of crashing (#80)

## [0.6.2] - 2026-11-13

### Fixed

- Runtime state under `.kaidf/` (mentor workflow, instant apps, contracts) is written atomically: a temporary file in the same directory, flushed and then `os.replace`d, so an interrupted save or a second writer cannot leave a truncated file. A state file that does not parse is moved aside as `<name>.corrupt-<timestamp>` with a warning, and the reader continues from a clean state instead of failing `status`, `mentor`, the TUI and the web UI. Numeric state fields no longer raise on bad values (#110)
- `kob init --force` generates the new scaffold in a temporary directory before touching `.kaidf/`, so a missing generator or an invalid spec leaves the existing one in place. The old directory is renamed to `.kaidf.bak-<timestamp>` and kept (its path is printed), the mentor state, `apps/`, `contracts/` and `policy/` are carried over, and a failed swap restores the old directory. `--force` has explicit help text (#109)
- `kob audit` scores the layouts `kob init` and the generator actually produce. The audited directory is the root; the scaffold is `<root>/.kaidf/` when it exists, else the root itself (a generated repository audited directly, as `mcp-aidf` does through `AIDF_REPO_ROOT`). Scaffold-owned artifacts (`README.md` and `docs/`, `mentor-workflow.json`, `policy/*.yaml`, `specs/*.yaml`, `docs/20-ethical-model/*.json`, `data/manifests/*.yaml`) are looked up in the scaffold first and then at the root; the credential scan and the CI checks stay on the root. Before, `specs/`, `data/manifests/` and the ethical-model artifacts were read from the root only while the policy files were read from `.kaidf/`, so a fresh `kob init` project could not reach 100 and a standalone generated repository could not earn 43 points, and remediations asked for files that already existed under `.kaidf/`. Details and remediations now name the path that was checked (`.kaidf/policy/budget.yaml` in a project, `policy/budget.yaml` in a standalone repository); the report and the JSON output state the scaffold path (`scaffold_path`). The Front Matter v2 scan covers the scaffold's Markdown documents only, so a project's own documentation next to `.kaidf/` no longer lowers the score; a standalone root counts as a scaffold only when it has `README.md` and the canonical doctrine package `docs/00-overview/` (related: #16)
- in a repository audited without `.kaidf/`, the `mentor-state` remediation no longer asks to run `kob mentor`, which refuses to run outside a project with `.kaidf/`; it points at the project that owns the scaffold instead

### Added

- `kob status` renders the phase pipeline as a horizontal chevron row (done, current and pending phases highlighted), the KAIDF-AMM v1.0 scorecard with its five dimensions, the extension counts and the active model, using Rich. `kob mentor` shows the current question in a panel with the maturity and ethics context as colored tags above it. Outside an interactive UTF-8 terminal (pipes, CI logs, NO_COLOR, TERM=dumb) both print the plain text they printed before, and `kob status --json` prints the same data as JSON with no terminal markup (#4)
- placeholder rule in `kob audit`: an artifact that exists but is a YAML or JSON mapping whose top-level key `placeholder` is `true` is the generator's unfilled placeholder. It scores 0 and its remediation says to fill it in instead of to create it. The rule applies to the PII masking rules, the human-in-the-loop configuration, the budget policy (both of its checks), the risk assessment, the explicability schema and the dataset audit manifest, which the generator now ships as placeholders
- `kob init` records the spec it used as `.kaidf/specs/kaidf.yaml`, so the scaffold says which spec generated it and the `specs-parse` check is reachable
- `agent_aidf.audit.remediation(check_id, path, placeholder=...)` formats a remediation for the path that was checked, from `REMEDIATION_TEMPLATES` and `PLACEHOLDER_REMEDIATION_TEMPLATES`; `REMEDIATIONS` keeps the generic wording with scaffold-relative paths for consumers that describe the matrix without auditing a repository
- `tests/test_audit_layouts.py` generates the default scaffold with the sibling `kobkob-kaidf-generator` checkout and audits it in both layouts. The `agent-aidf CI` workflow now also runs on changes to `kobkob-kaidf-generator/specs/**` and `kobkob-kaidf-generator/src/kaidf_gen/**`, so a generator-only change cannot break the agreement this test checks without being noticed
- `tests/test_audit_matrix_contract.py`: a cross-component test that loads `kobkob-kaidf-generator/specs/kaidf.default.yaml` from the sibling checkout and asserts its `audit_matrix` block equals `audit.py` `DIMENSION_SPECS` exactly: dimension ids, names and points, and check ids, titles and points, in order. The generator's previous 16-check declarative matrix was never scored by any tool and did not match the 15 checks the engine measures. The test skips with a reason when the sibling checkout is missing. `.github/workflows/agent-aidf-ci.yml` now also runs on changes to that spec, so a spec-only pull request cannot drift from the engine with green CI

### Removed

- the nested `.github/` directory (`workflows/release.yml` and `PULL_REQUEST_TEMPLATE.md`). GitHub Actions only reads the `.github/` at the repository root, so that workflow never ran. Releases are made from the root `.github/workflows/release.yml`, one tag for all components; see the root `RELEASING.md`

### Security

- `kob --yolo` no longer runs shell commands proposed by the mentor: they always wait for a bare `yes`. Only file writes are applied without asking. Repository text and earlier answers go into prompts inside `<untrusted>` with < and > escaped, so action markers in documents cannot be read as actions. Writes into `.git/`, `.kob/` and an instant app's `main.py` are refused. A proposed file over 4000 characters is staged under `.kaidf/staged/<sha256>.txt` and the prompt names the file and its digest; shorter content is shown in full. Only a bare affirmative confirms a pending action. Every proposal and outcome is appended to `.kaidf/action-log.jsonl` (paths and digests, no content). `--yolo` is registered in the parser, and the warning follows `KOB_YOLO` from the environment as well as the flag (#108)

## [0.6.1] - 2026-11-06

### Security

- remote extension installs (`kob -x https://...`) require operator consent: a summary (name, author, version, source, SHA-256) and `[y/N]`, or `--yes`. Without a terminal, a remote install fails unless `--yes` is given. `--sha256 <hash>` pins the archive digest for remote and local sources and is checked before extraction (#68, PR #86)
- extensions can no longer preempt built-in commands: built-in subcommands are never offered to extension handlers, top-level extension handlers run only when no subcommand is given, and an extension subcommand that reuses a built-in or already-claimed name is refused with a warning (#78, PR #85)
- `kob audit` credential scan recognizes OpenAI project keys, GitHub tokens (`ghp_`, `github_pat_`), Slack tokens (`xox[bap]-`) and Stripe live keys. Files over 1 MB are named in the check detail as not scanned (#79, PR #85)

### Fixed

- `Words` extension answers only when the whole prompt is a presentation question or greeting, with an optional short greeting before and closing word after. A phrase inside a request now reaches the model (#67, PR #85)

## [0.6.0] - 2026-10-30

- general availability. No package-level entries were added after `0.5.7`; the workspace `CHANGELOG.md` lists the release as a whole

## [0.5.7] - 2026-10-26

### Fixed

- `kob init` on a project that already has `.kaidf/` prints a short error and a hint to use `kob init --force`, and exits with code 1, instead of a Python traceback. The condition is a new `ProjectAlreadyInitializedError`, a `ValueError` subclass, so existing callers are unaffected (#57)

- `kob gen` and `kob init` work where `ensurepip` is missing, such as Kaggle and Colab. If the generator's bootstrap fails, or its `.venv` cannot import PyYAML and jsonschema, kob uses the Python that is running it when that Python has those modules, and prints a notice; otherwise it stops with a message that says what to install. The generator now runs with its source on `PYTHONPATH` in both `init` and `gen`, so no installed package is needed

### Added

- `kob --version` and `kob -v` print the installed version as `kob X.Y.Z` and exit with code 0, instead of an argument error (#58)
- `kob audit` output is rich: a tier-coloured score panel titled `KAIDF-AMM v1.0 - Audit Scorecard`, a table of dimensions with points, status (Pass, Partial, Fail) and a progress bar, and a `Remediações` panel that lists each failed check with its finding and the recommended action. `--json` is unchanged, and each check's JSON now includes its `remediation` (#56)
- the static audit checks `data/manifests/skills.yaml` in Methodology-as-Code: the file must declare a version and a non-empty list of skills, each with a unique id, a command and a permissions mapping
- every `kob audit` check has a severity (`critical`, `high`, `medium` or `low`) that says what a failure exposes. Credential and personal-data checks are critical; budget, human review and CI gate checks are high; governance artifacts are medium; structure and documentation are low. The severity is in the JSON output of each check and in the findings panel
- `kob audit --severity <level>` shows only findings at that severity or above (`--severity high` shows high and critical). `--json` always lists every check
- `kob audit --fail-under <0-100>` exits with code 1 when the score is below the value, and `kob audit --fail-on-critical` exits with code 1 when any critical finding is present. Both messages go to stderr. Without these flags `kob audit` still exits with code 0, as before

- model calls retry transient failures with exponential backoff: three attempts in total, waiting 1s and then 2s. Transient failures are HTTP 408, 429, 500, 502, 503 and 504, timeouts, and connection failures. Other HTTP errors (for example 400 or 401) are not retried. Applies to OpenAI and local Ollama
- when every attempt fails, chat returns a structured reply that starts with `[kob] Model unavailable:` and says nothing was recorded. The mentor keeps the question pending and records no interaction, so the user can answer again. Phase guidance written for contracts is skipped

- `kob --model <name>` picks the model for one run. It works at the top level and on `mentor`, `shell`, `ui` and `serve` (for example `kob mentor --model qwen2.5:0.5b`). The flag beats `AIDF_MODEL`, `AIDF_OLLAMA_MODEL`, `OLLAMA_MODEL` and the built-in default `olmo2:7b-1124-instruct-q4_K_M`. The flag is written to `AIDF_MODEL` for Ollama, or to `OPENAI_MODEL` when `AIDF_CHAT_PROVIDER=openai`, so the TUI, shell, mentor and web UI all use it. A bare `kob --model <name>` opens the TUI with that model. An empty value is rejected
- `AIDF_OLLAMA_MODEL` and `OLLAMA_MODEL` are read as fallbacks, after `AIDF_MODEL`, when choosing the local Ollama model
- the web UI header shows the kob logo (`ui/assets/kob-logo.png`) at the top left, 40px tall with its aspect ratio kept. The PNG is served at `/brand/kob-logo.png` and ships in the wheel

- runtime extension system. At boot, kob scans the built-in `agent_aidf/ext/` directory and the user directory (`$KOB_EXTENSIONS_DIR`, default `~/.kob/extensions`). Each extension is a directory with a `main.py` whose leading comments hold the metadata header (`Extension`, `Description`, `Version` as x.y.z, `Author`, `Entrypoints` from `cli` and `prompt`, `Topics`) and whose `register(hooks)` function adds hooks. The header is read without importing the file. A broken extension is logged and skipped, and its partial registrations are dropped. `KOB_DISABLE_EXTENSIONS=name,...` turns extensions off by directory name
- extension hooks: `add_cli_arguments` adds top-level flags, `add_subcommand` adds `kob <name>`, `add_cli_handler` runs before built-in commands and can stop with an exit code, and `add_prompt_interceptor` can answer a prompt before the model sees it. Interceptors apply to general chat (TUI, shell, `kob` chat), not to mentor answers
- `kob -x <source>` (or `--ext`) installs an extension from a local `.tgz` or an `https://` `.tgz` URL into the user directory, and it takes effect on the next start. The archive is extracted into a hidden staging directory and checked before anything is moved into place: one top-level directory (or the archive root) with a valid `main.py`, a valid header, a `main.py` that compiles and defines `register`, and a name that is a lowercase slug and does not collide with a built-in. Only files and directories are allowed, paths must be relative and stay inside the archive, and the size limits are 20 MB compressed and 50 MB extracted. A rejected archive leaves nothing behind. Validation does not run the extension's code, but after install its code runs on every start, so install only archives you trust
- core extension `Words` (`ext/words/words.json`) answers presentation questions such as "Quem é você?", "How are you?" and "Introduce yourself" with the institutional presentation of K-AIDF and kob, in the language of the matched phrase. Matching ignores accents, case and punctuation, and needs whole words. Those prompts never reach the model, so they use no tokens. A longer question that contains one of these phrases is answered with the presentation too

### Changed

- Methodology-as-Code now has five checks of 4 points each, instead of four of 5 points, so the dimension still totals 20
- `ruff check` and `ruff format --check` are clean across `src/` and `tests/`. The cleanup covers `controller.py`, `mentor.py`, `tools.py` and their tests. The same PR also carries pending changes to those modules, which this entry does not describe (#59)
- timeouts and connection failures to the model are reported with the `[kob] Model unavailable:` reply after the retries, instead of the earlier one-line messages (`OpenAI API request timed out...`, `Could not reach local Ollama...`)

## [0.5.6] - 2026-10-20

### Added

- `kob audit [PATH] [--json]`: runs the KAIDF-AMM audit on a repository (default: the current directory). It prints the score, the tier, a breakdown by dimension, and each check that did not earn its points, with the finding. `--json` prints the full result for pipelines. A missing path exits with code 2, and a completed audit exits with code 0 whatever the score
- `audit [path]` in the interactive shell, scoring the project (or the given path) and printing the same report
- `agent_aidf.audit`: a read-only static scorecard for a K-AIDF repository (`run_audit(repo_path)`), with the five KAIDF-AMM dimensions of 20 points each, scored out of 100 and classified as Platinum (90+), Gold (75-89), Silver (60-74) or Non-Compliant / Unrated (below 60). It checks tracked files for credentials and `.env` files, the `.kaidf/` scaffold, `mentor-workflow.json`, YAML specs, Front Matter v2 coverage, the regulatory artifacts, CI workflows and blocking gates, and the budget policy in `.kaidf/policy/budget.yaml`. Each check reports the detail it found (#audit)

## [0.5.5] - 2026-10-16

### Security

- web UI `POST /api/mentor` and `POST /api/exit` now require a per-process token (`X-KAIDF-Token`, embedded in the served page as a meta tag and compared with `hmac.compare_digest`): missing token returns 401, wrong token returns 403
- web UI rejects requests whose `Host` is not `127.0.0.1`/`localhost` on the server's port (DNS-rebinding guard) and cross-origin `Origin` headers, on every route, with 403

### Changed

- removed obsolete `src/agent_aidf/cli/main.py.old` (legacy Click-based CLI with Portuguese strings), which was superseded by the current Textual+argparse architecture

### Fixed

- `is_affirmative` accepts only confirmations: `yes`, `y`, `sim`, `s`, `true`, `1` (optionally followed by a comma and more text). Completion and vague words (`done`, `pronto`, `finish`, `ok`, `accept`, `go ahead`, `correct`) no longer approve a file write or a phase acceptance, so they fall through to normal mentor chat (#31)
- `--port` is validated as a TCP port (1 to 65535) for `kob ui`/`kob serve`, the legacy `app-run` command, and the REPL `app-run` command. A bad value is a usage error (exit code 2) on the command line and a message inside the REPL, instead of a crash; the REPL no longer exits on an unknown instant app either (#31)
- an invalid `AIDF_UI_PORT` is reported on stderr and ignored in favor of the default port, instead of breaking every `kob` command (#31)
- `repo.py` document classification now matches `mcp-aidf` for the shared index contract (`contracts/index-contract/`): Portuguese doctrine keywords (`princípios`, `governança`, `maturidade`, `treinamento`, `implementação`, `certificação`) are recognized, and blank or non-string metadata values (`pack`, `maturity_level`, ...) are treated as absent instead of being kept raw (#15)
- `kob gen`/`kob compile` now resolve relative `--out` and `spec` paths against the directory you ran the command from (#39). Previously the generator subprocess ran with `cwd` set to the generator repository, so `kob gen --out ./out` wrote into the generator checkout instead of your project
- front matter parsing (`repo.py`) accepts CRLF line endings, so documents saved with Windows line endings keep their metadata (title, phase, pack, ...) instead of silently losing it (#32)

## [0.5.4] - 2026-08-04

### Added

- kob can now propose and apply real actions during the mentor workflow, via a new prompt-engineered action protocol (`agent_aidf.tools`, since local Ollama has no native tool-calling): `write_file` drafts or updates a project file, `run_shell` runs a one-shot shell command from the project root (captured output, timeout). Both are sandboxed to the project root and, by default, always paused for explicit user confirmation before anything happens - the user sees the exact proposed content/command first
- `kob --yolo`: disables the write_file/run_shell confirmation pause for the session (both CLI and TUI, and `kob --yolo ui`), applying proposed actions immediately instead. A bold warning is shown immediately in every interface - a persistent red banner in the TUI, a `rich`-rendered warning before CLI output, and a red banner in the web UI (new `yolo` field on `/api/status`). Deliberately does NOT bypass phase-acceptance confirmation, which is a methodology quality gate, not a tool-safety guardrail
- the mentor workflow's question order is now driven by the real 5 K-AIDF Basic phases (`contracts.basic_phase_definitions()`) instead of 8 unrelated doctrine categories, and a phase only reaches "done" once its artifact files under `docs/0N_.../` are actually filled in (not the generator's blank scaffold) AND the user explicitly accepts it - never from raw question/step count. `maturity.phase_progress`/`phase_snapshot` and `ProjectStatus.mentor_accepted_phases` reflect this
- kob now states a clear identity ("kob, version X, built by Kobkob LLC") and explicitly disclaims that the underlying model (e.g. OLMo) is a separate, independently-developed model, not a Kobkob LLC product - fixing a prior ambiguity that could read as attributing the model itself to Kobkob LLC
- every real chat/mentor reply now carries a short, deterministic reminder to review, verify, and decide whether to accept it - appended in code (not left to the model to remember)

### Changed

- `/shell`, `/compile`, and `/gen` are no longer TUI slash-commands (the web UI never had them). `kob shell`, `kob compile`, and `kob gen` remain fully intact as CLI subcommands; the agent's own access to that capability now goes through the confirmed `run_shell` action instead
- generic chat/`/shell` no longer draws on the K-AIDF manifesto or gets told to interpret KAIDF doctrine - that's back to being the mentor workflow's job alone, reversing an overreach from 0.5.2

### Fixed

- `/copy` and `/copy-all` in the TUI now actually reach the system clipboard: they try `pyperclip` first (xclip/xsel/wl-copy/pbcopy/Win32, reliable for local sessions) and always also fire the OSC52 terminal escape sequence as a second attempt (works over SSH). A failed `pyperclip` attempt is reported honestly instead of silently doing nothing
- `agent_aidf.__version__` now reads dynamically from package metadata (using `importlib.metadata.version()`) instead of maintaining a separate hardcoded constant, eliminating version drift where `__version__` could disagree with `pyproject.toml`

## [0.5.3] - 2026-07-31

### Added

- `AIDF_CHAT_TIMEOUT_SECONDS` env var to control how long kob waits for a chat/mentor reply before giving up (documented in `.env.example`); invalid or non-positive values fall back to the default. The default itself is also raised from 120s to 300s, since CPU-only/slower local machines were routinely hitting "did not respond within 120s" on otherwise-healthy requests
- `/copy` and `/copy-all` commands in the TUI, copying the last reply or the full canvas transcript to the system clipboard via Textual's OSC52-based `copy_to_clipboard()` - works over SSH and needs no clipboard tool installed locally
- "Copy last" / "Copy all" buttons on the web UI's Mentor card, using the browser clipboard API

## [0.5.2] - 2026-07-31

### Added

- kob now has a stated identity: every chat/mentor exchange (TUI, `kob shell`, the web UI) opens its system prompt with "You are kob, version {version}, running the {model} model. You are an ethical and humanized agent made by Kobkob LLC.", composed dynamically from the installed package version and the active controller's model so it can't go stale
- when asked about KAIDF, kob now grounds its answer in the actual K-AIDF manifesto document instead of speaking generically: the manifesto's full body (previously truncated to a 3-line/280-char teaser like any other document) is now injected into context whenever a query matches "kaidf", with a scoring boost so it reliably surfaces
- a live, responsive status indicator replaces the old static "Thinking..." text in both the TUI and the web UI: a randomly-picked verb (Deliberating, Marinating, Incubating, Unscrambling, Weaving, Calibrating, Churning, Concocting, Noodling, Faffing) ticks with elapsed seconds while a chat/mentor call is in flight, then resolves to "Replied in {elapsed}s ({tokens} tokens)" once the reply lands. Token counts come from Ollama's `eval_count`/`prompt_eval_count` and OpenAI's `usage`, surfaced via a new `ChatController.last_usage` side-channel and threaded through `MentorTurn.token_usage` and the web UI's `/api/mentor` response

### Changed

- `/shell`'s embedded `chat` command and the TUI's default free-text chat now use an explicitly open, unrestricted system prompt (shared by every `ChatController`, mentor included) instead of the old narrow "act as a pragmatic architect" instructions. kob still cannot read/write files or run shell commands on its own in this mode — the prompt tells it to redirect any such request to the mentor workflow, which remains the only path that actually mutates files. `/shell`'s other REPL commands (`packs`, `apps`, `contracts`, `docs`, `app-run`, `app-create`, etc.) are unchanged

### Fixed

- the TUI's `/mentor` command used to run the LLM call synchronously on the main thread, freezing the entire UI for the duration of the request; it now runs in a background worker with the same live status indicator as chat, matching how `/mentor` already behaved in the web UI

## [0.5.1] - 2026-07-30

### Fixed

- the mentor workflow now always reads and writes `.kaidf/mentor-workflow.json` — never the project root. New `project.resolve_mentor_repo_root()` requires `.kaidf/` to exist and raises a clear "Run `kob init` first" error otherwise, instead of the previous silent fallback (via `resolve_runtime_repo_root()`) that let `kob mentor`, the TUI's `/mentor`, `kob shell`'s `mentor`/`mentor-status`/`mentor-reset`, `python -m agent_aidf.legacy_cli mentor`, and the web UI's `POST /api/mentor` write mentor state outside `.kaidf/` before `kob init` had run
- the web UI surfaces this as a `400` JSON `{"error": ...}` response, and `postMentor()` in `webui/src/App.tsx` now shows that message instead of a bare `POST /api/mentor -> 400`

### Removed

- the stray root-level `mentor-workflow.json` runtime artifact that had been committed by mistake (see 27d3b13); `.gitignore` now excludes `/mentor-workflow.json` and `/.kaidf/` so local runtime state can't be committed again

### Changed

- `kob init` now generates the maturity-model and ethical-model packs by default (`kobkob-kaidf-generator`'s `kaidf.default.yaml` bundles them), so every fresh `.kaidf/` project ships with `docs/10-maturity-model/` and `docs/20-ethical-model/` without a separate `generate` call
- deprecated `agent-aidf` as a shell command name, now that only `kob` is installed as a console script: `python -m agent_aidf.legacy_cli --help` no longer shows `usage: agent-aidf ...`, and `kob shell`'s banner/prompt now read `kob shell` / `kob>` instead of `agent-aidf shell` / `agent-aidf>`. The `agent-aidf` name is unaffected as the directory, distribution, and `agent_aidf` module name

## [0.5.0] - 2026-07-27

### Added

- `agent_aidf.controller.OllamaChatController` — a local-inference `ChatController` backed by a locally running Ollama/OLMo instance, reusing the same repo-context builder as `OpenAIResponsesController`. Connection failures return a friendly message instead of raising, so `/mentor`, `kob shell`'s `chat` command, and the TUI degrade gracefully instead of crashing when Ollama isn't running
- `build_controller()` is local-first by default: it now returns `OllamaChatController` unless `AIDF_CHAT_PROVIDER=openai` is explicitly set (`none` still forces the no-AI stub). Merely having `OPENAI_API_KEY` set in the environment no longer switches the backend — that previously caused an ambient/leftover key to silently divert `kob` to the cloud
- in the `kob` TUI, any input that isn't a recognized `/command` is no longer rejected as "Unknown command" — it's sent to the active chat controller as a prompt, and the reply streams into the canvas asynchronously (same worker-thread pattern already used for the web UI), so free text now round-trips through the local OLMo model by default
- new `agent-aidf/tests/conftest.py` with an autouse fixture forcing `AIDF_CHAT_PROVIDER=none` by default, keeping the test suite deterministic and network-free
- `DEFAULT_LOCAL_MODEL` in the TUI is now `"OLMo 3.1 local"`, shown until `make workspace-up` (see the root `Makefile`) has picked and pulled a real model tag into `AIDF_MODEL`, at which point the header reflects that exact tag

### Changed

- `active_model_label()` no longer special-cases `OpenAIResponsesController` via `isinstance`; it now also recognizes `OllamaChatController` explicitly so the local path can fall back to the friendly `OLMo 3.1 local` label instead of a raw technical tag when unconfigured

### Removed

- `agent_aidf.llm_provider.LLMProvider` and `agent_aidf.providers.olmo_local.OLMoLocalProvider` — dead code that was never wired into `build_controller()`, used a different interface shape than `ChatController`, and imported `requests`, which was never a declared dependency (would have raised `ModuleNotFoundError` if it had ever been instantiated). Superseded by `OllamaChatController` above

## [0.4.2] - 2026-07-22

### Added

- `kob ui` / `kob serve` (and `/ui`, `/serve` in the TUI) now launch a real local web UI instead of a placeholder: a React + Tailwind + shadcn-style frontend (`agent-aidf/webui/`, built output committed at `src/agent_aidf/webui_dist/`) backed by a new Flask server (`agent_aidf.webui`) exposing `GET /api/status`, `POST /api/mentor`, and `POST /api/exit`. It shows the 5 K-AIDF Basic delivery phases with live done/current/pending state and a mentor chat panel
- `agent_aidf.maturity` — shared `phase_progress()`/`phase_snapshot()` mapping mentor progress onto the 5 phases from `contracts.basic_phase_definitions()`, used by both the TUI and the web UI
- `/exit` command in the TUI: stops the web UI if one is running (via `werkzeug.serving.make_server(...).shutdown()`), then quits `kob`. The web UI has the same `/exit` typed into its own command input, which stops its own server and shows a "Session ended" screen
- `flask>=3.0` runtime dependency (matches the version already used by `mcp-aidf`)

### Changed

- in the TUI, command output and web UI request/mentor activity now share one scrolling log in the canvas (previously each command replaced the canvas contents outright)

## [0.4.1] - 2026-07-22

### Added

- redesigned the `kob` TUI layout: a single bordered header with the K-AIDF logo (from the root `README.md`), the active model, and the current directory on the left, the command legend on the right, embedded as the header's border title; a canvas with a live `Current Status - K-AIDF Phase {current}/{total}` line; and a footer status bar — all values (version, model, directory, phase) are read from the running system instead of hardcoded
- `agent_aidf.i18n` — a `gettext`-based `_()` helper used by every `kob` TUI/CLI string; English is the source language and the default (no catalog required), with a `src/agent_aidf/locale/agent_aidf.pot` template for adding other languages via standard `.po`/`.mo` catalogs

### Changed

- `kob` (`agent_aidf.cli.main`) is now dual-mode: `kob` with no arguments launches an interactive [Textual](https://textual.textualize.io/) TUI (`/init`, `/status`, `/mentor [answer]`, `/shell`, `/compile`, `/gen`, `/ui`, `/serve` typed into the prompt); `kob <command> ...` with arguments still runs that command one-shot, via a new `argparse` dispatcher in `cli/main.py`, so the existing `Makefile` targets (`agent-shell`, `agent-status`, `agent-mentor*`, `agent-ui`, `generate-default/maturity/ethical`) keep working unchanged
- swapped the `click>=8.1` runtime dependency for `textual>=0.58`
- the TUI's displayed model name now reflects the controller `build_controller()` actually resolves (`OPENAI_MODEL` when `OPENAI_API_KEY` is set, otherwise `AIDF_MODEL` or the `OLMo local` default) instead of a hardcoded label

## [0.4.0] - 2026-07-19

### Added

- `kob status`, bundling the existing project/runtime status report
- `kob shell`, bundling the existing interactive terminal shell
- `kob serve [--port]` placeholder alias of `kob ui`
- `kob compile [spec] --out <dir> [--force]` / `kob gen [spec] --out <dir> [--force]`, exposing `kaidf_gen.cli generate` the same way `kob init` already shells out to the generator

### Changed

- root `Makefile`: `agent-shell`, `agent-status`, `agent-mentor`, `agent-mentor-status`, and `agent-mentor-reset` now invoke `kob` instead of `agent_aidf.legacy_cli`; added `agent-ui`
- root `Makefile`: `generate-default`, `generate-maturity`, and `generate-ethical` now invoke `kob gen` instead of the generator's own scripts directly
- `agent-context`, `agent-packs`, `agent-apps`, and the `agent-app-*` targets remain on the legacy CLI, since `kob ui`/`serve` do not yet implement real app lifecycle control

## [0.3.0] - 2026-07-19

### Added

- `kob` click-based root command group (`agent_aidf.cli.main`) as the new unified entrypoint
- `kob init [--force]`, bundling the existing `.kaidf/` generator-backed initialization
- `kob mentor [answer] [--status] [--reset]`, bundling the existing persisted mentor workflow
- `kob ui [--port]` placeholder command, to later launch the local web server daemon for the mentor UI
- `click` runtime dependency

### Changed

- renamed the legacy argparse CLI module from `agent_aidf.cli` to `agent_aidf.legacy_cli` to free the `agent_aidf.cli` package name for the new `kob` entrypoint; `Makefile` targets, `tests/test_cli.py`, and `scripts/{dev,shell,list-docs}.sh` updated accordingly
- `[project.scripts]` now installs `kob` instead of `agent-aidf`

## [0.2.0] - 2026-03-27

### Added

- project-local `.kaidf/` runtime support for K-AIDF-compatible creator projects
- `init`, `status`, `context`, and `mentor` commands
- generator-backed `.kaidf/` initialization from the default `kobkob-kaidf-generator` spec
- project-runtime tests covering local `.kaidf/` resolution and initialization
- instant app scaffolding with persistent apps under `.kaidf/apps/<app-id>` and ephemeral temp apps
- `apps`, `app-create`, and `app-open` commands for instant app lifecycle inspection
- persisted mentor workflow state with resumable quiz-style continuation via `mentor [answer]`
- mentor workflow can now create or reuse a persistent instant app and append mentor notes when answers imply a concrete prototype
- mentor workflow now refreshes the active app scaffold files and writes a structured mentor brief for implementation state
- mentor workflow can now spawn a second persistent instant app when answers explicitly shift modality or request separation
- simple runtime lifecycle commands now exist for web instant apps: run, runtime, and stop
- mentor can now auto-start the active web instant app and report the live localhost URL in its action summary
- mentor now restarts active web apps after scaffold changes and stops superseded running web apps when switching targets

### Changed

- repository resolution now prefers `.kaidf/` in the current project over generic repo-only defaults
- default AI controller instructions now frame the agent as a mentor and architect for creators
- project status and controller context now include persistent instant app inventory
- `mentor` now advances a persisted workflow instead of launching the generic shell
- mentor state now tracks the active instant app chosen by the workflow

## [0.1.1] - 2026-03-20

### Added

- Python CLI package for terminal-first repository interaction
- repository metadata loader for doctrine packs, maturity fields, and ethical-model fields
- interactive shell with `packs`, `docs`, `find`, and `open`
- operational scripts for shell and metadata consumption
- CLI tests for basic repository navigation flows
- OpenAI Responses API controller integration with stub fallback and conversation continuity support
- scored controller-context selection over pack metadata and canonical document hints

## [0.1.0] - 2026-03-17

### Added

- initial project definition for the K-AIDF agent
- repository initialization as a nested Git repository on `main`
- standard repository metadata: `.gitignore`, `CODEOWNERS`, `CONTRIBUTING.md`, and MIT license
- development baseline: `.editorconfig`, GitHub CI, PR template, and release workflow
- release hygiene: `RELEASING.md`, changelog maintenance, and tag-based GitHub releases
- quality gates: markdown linting and baseline file validation in CI
