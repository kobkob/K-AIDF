# KAIDF Agent

Terminal-first mentor and architect agent for K-AIDF-compatible projects.

## Scope

This is a terminal-first CLI and interactive shell connected to a project-local `.kaidf/` repository, plus a small optional local web UI (`kob ui`) for the same mentor workflow.

It does three things:

- initializes and maintains `.kaidf/` in the current project
- loads doctrine and pack metadata from the local K-AIDF repository
- exposes doctrine-pack metadata through commands and scripts
- provides a terminal shell backed by a real AI controller when configured
- manages project-local instant apps under `.kaidf/apps/<app-id>` for mentor-driven local workflows
- generates mentor-aware basic contracts under `.kaidf/contracts/<contract-id>` for K-AIDF delivery setup
- serves a local web UI (`kob ui`) showing live Maturity Model phase progress and a mentor chat

## Commands

`kob` (`agent_aidf.cli.main`) is dual-mode:

- run `kob` with no arguments to launch a [Textual](https://textual.textualize.io/) terminal UI
- run `kob <command> ...` with arguments to execute a single command non-interactively (for scripts, Makefile targets, CI)

### Interactive TUI

```bash
kob
```

Type commands into the bottom prompt of the running app:

- `/init` — create `.kaidf/` for the current project
- `/status` — show the 5-phase project status
- `/mentor [answer]` — show/resume the pending mentor question, or record an answer
- `/shell` — hand off the terminal to the interactive OLMo-backed shell (`agent_aidf.shell.run_shell`)
- `/ui` / `/serve` — launch the mentor web UI (see below) in the background and keep using the TUI; request/mentor activity is piped into the same scrolling canvas
- `/compile` / `/gen` — runs the `kobkob-kaidf-generator` `generate` engine against its default spec, writing to `./out`
- `/exit` — stop the web UI if one is running, then quit `kob`

Anything else you type (no leading `/`) is not a command — it's sent straight to the active chat model (`build_controller().chat(...)`), and the reply streams into the canvas asynchronously once it arrives, the same way `/ui` activity is piped in.

The TUI has four regions: a top bar (the K-AIDF logo, the active model, and the current working directory on the left; the command legend on the right), a scrollable output canvas with a live `Current Status - K-AIDF Phase {current}/{total}` header, and a bottom prompt/status bar. Everything in it is read from the running system rather than hardcoded:

- the version in the title bar comes from the installed `agent-aidf` distribution metadata
- the model name reflects the controller `build_controller()` actually resolves: by default the local Ollama/OLMo model — `AIDF_MODEL` once `make workspace-up` has picked and pulled a real tag, otherwise the friendly placeholder `OLMo 3.1 local` — or `OPENAI_MODEL` if you've explicitly set `AIDF_CHAT_PROVIDER=openai` (having `OPENAI_API_KEY` set by itself does not switch backends). See [the root README's Local Inference Stack section](../README.md#local-inference-stack) for how `make workspace-up` picks and starts that model in Docker.
- the working directory is `Path.cwd()`
- the phase counter and pending category come from `read_project_status()` against the current `--project`/`--repo`

### One-shot CLI

Same commands, run directly from the shell (this is what the root `Makefile` targets use):

- `kob [--project ...] [--repo ...] init [--force]`
- `kob [--project ...] [--repo ...] status [--json]` — the phase pipeline, the KAIDF-AMM scorecard, extensions and the active model; a Rich dashboard on a terminal, plain `key: value` lines in a pipe, JSON with `--json`
- `kob [--project ...] [--repo ...] mentor [answer] [--status] [--reset]` — on a terminal the current question is shown in a panel, with the maturity and ethics context in tags above it
- `kob [--project ...] [--repo ...] shell`
- `kob [--project ...] [--repo ...] ui [--port ...]` / `kob ... serve [--port ...]` — runs the web UI in the foreground until stopped (Ctrl+C, or `/exit` typed into the web UI itself)
- `kob [--project ...] [--repo ...] compile [spec] --out <dir> [--force]` / `kob ... gen [spec] --out <dir> [--force]`
- `kob audit [path] [--json] [--severity critical|high|medium|low] [--fail-under <0-100>] [--fail-on-critical]` — the read-only KAIDF-AMM scorecard (see [Audit layout](#audit-layout))

`kob init --force` replaces `.kaidf/` with a fresh scaffold, but only after the new one has been generated. The previous directory is kept as `.kaidf.bak-<timestamp>`, and the mentor state, instant apps, contracts and policy are carried over.

#### Unattended runs: `--yolo`

`kob --yolo ...` (or `KOB_YOLO=1` in the environment) applies file writes proposed by the mentor without asking. Shell commands proposed by the model always wait for a confirmation reply of exactly `yes`; `--yolo` does not run them. Every proposal and its outcome is appended to `.kaidf/action-log.jsonl`. Writes into `.git/`, `.kob/` and an instant app's `main.py` are refused. Whenever yolo is on, the CLI prints a warning, including when it is inherited from the environment.

### Web UI

`kob ui` (from the TUI or the one-shot CLI) serves a small React + Tailwind + shadcn-style frontend (source under `webui/`, built output committed at `src/agent_aidf/webui_dist/`) backed by a Flask server (`agent_aidf.webui`) on `AIDF_UI_PORT` (default `8501`). It shows:

- a live view of the 5 K-AIDF Basic delivery phases (`agent_aidf.maturity.phase_snapshot()`), each marked done/current/pending against the real mentor progress
- a mentor chat panel — free text is sent straight to `continue_mentor_workflow()` as an answer; `/status` and `/exit` work the same as in the TUI

The frontend talks to three JSON endpoints: `GET /api/status`, `POST /api/mentor {"answer": str|null}`, and `POST /api/exit` (gracefully shuts the server down via `werkzeug.serving.make_server(...).shutdown()`, which is what both the TUI's `/exit` and Ctrl+C on the one-shot CLI also call).

To change the frontend, edit `webui/src/**` and run `npm install && npm run build` inside `agent-aidf/webui/` — the build writes directly into `src/agent_aidf/webui_dist/`, which is what ships in the Python package. End users running `kob ui` only need Python; Node is only required to modify the frontend source.

The remaining commands are still served by the legacy CLI, which stays a plain one-shot script (no TUI):

- `python -m agent_aidf.legacy_cli context [prompt]`
- `python -m agent_aidf.legacy_cli packs`
- `python -m agent_aidf.legacy_cli contracts`
- `python -m agent_aidf.legacy_cli contract-create [contract-id] [--brief ...] [--force]`
- `python -m agent_aidf.legacy_cli contract-open <contract-id-or-path>`
- `python -m agent_aidf.legacy_cli apps`
- `python -m agent_aidf.legacy_cli app-create <app-id> [--mode persistent|ephemeral] [--kind shell|web]`
- `python -m agent_aidf.legacy_cli app-open <app-id-or-path>`
- `python -m agent_aidf.legacy_cli app-run <app-id> [--port ...]`
- `python -m agent_aidf.legacy_cli app-runtime <app-id>`
- `python -m agent_aidf.legacy_cli app-stop <app-id>`
- `python -m agent_aidf.legacy_cli docs [--pack ...] [--phase ...] [--ethical-domain ...] [--maturity-level ...]`
- `python -m agent_aidf.legacy_cli find <query>`
- `python -m agent_aidf.legacy_cli open <id-or-path>`
- `python -m agent_aidf.legacy_cli chat <prompt>`

The CLI resolves runtime context in this order:

- `--repo` when you need an explicit override
- `.kaidf/` inside `--project` or the current directory
- `AIDF_REPO_ROOT` if no local `.kaidf/` exists
- the project root as a fallback for repository-style inspection

`kob init` creates `.kaidf/` by calling the local `kobkob-kaidf-generator` default spec, and records that spec as `.kaidf/specs/kaidf.yaml`.

### Audit layout

`kob audit [path]` scores the directory at `path` (default: the current one) against the KAIDF-AMM matrix without executing or writing anything. The audited directory is the *root*: the credential scan over tracked files and the CI checks (`.github/workflows/`) run there. The *scaffold* is `<root>/.kaidf/` when that directory exists (a project set up with `kob init`), otherwise the root itself (a repository generated by `kobkob-kaidf-generator` and audited directly, as `mcp-aidf` does with `AIDF_REPO_ROOT`). Scaffold-owned artifacts (`README.md` and `docs/`, `mentor-workflow.json`, `policy/*.yaml`, `specs/*.yaml`, `docs/20-ethical-model/*.json`, `data/manifests/*.yaml`) are looked up in the scaffold first and, for repositories that keep some of them next to `.kaidf/`, at the root as well. Every finding and remediation names the path that was actually checked (`.kaidf/policy/budget.yaml` in a project, `policy/budget.yaml` in a standalone repository), and the report and `--json` output state the scaffold path. The Front Matter v2 scan covers the scaffold's Markdown documents only; the project's own documentation next to `.kaidf/` is not scored. A standalone root counts as a scaffold only when it has `README.md` and the canonical doctrine package `docs/00-overview/`.

Placeholder rule: the generator ships `policy/pii-masking-rules.yaml`, `policy/hitl-config.yaml`, `policy/budget.yaml`, `docs/20-ethical-model/risk-assessment.json`, `docs/20-ethical-model/explicability-schema.json` and `data/manifests/dataset-audit.yaml` as placeholders, each a YAML or JSON mapping whose top-level key `placeholder` is `true`. The audit scores a placeholder 0 and its remediation says to fill the file in instead of to create it. Replace the example content with the project's own and remove the key to earn the points.

## AI Controller

The shell, `chat`, the mentor and the web UI all talk to one provider, chosen by `build_controller()` from the environment. The default is local: nothing leaves the machine.

| `AIDF_CHAT_PROVIDER` | Provider | Used for |
| --- | --- | --- |
| `ollama` (default, also when unset) | Ollama, or any server behind `OLLAMA_HOST` | local inference |
| `openai` | An OpenAI-compatible endpoint (OpenAI, LocalAI, a proxy) | cloud or on-premises servers that speak the Responses API |
| `none` | Stub controller, no model | offline work and tests |

Having `OPENAI_API_KEY` in the environment does not switch the provider. Set `AIDF_CHAT_PROVIDER=openai` explicitly.

Ollama (the default):

- `OLLAMA_HOST` (default: `http://localhost:11434`)
- the model, first match wins: `AIDF_MODEL`, then `AIDF_OLLAMA_MODEL`, then `OLLAMA_MODEL`; the built-in default is `olmo2:7b-1124-instruct-q4_K_M`
- `kob --model <tag>` sets `AIDF_MODEL` for one run and wins over all three

OpenAI-compatible (`AIDF_CHAT_PROVIDER=openai`):

- `OPENAI_API_KEY`, sent as a bearer token
- `OPENAI_MODEL` (default: `gpt-5`); `kob --model` sets it when this provider is active
- `OPENAI_BASE_URL` (default: `https://api.openai.com/v1`)

Both:

- `AIDF_CHAT_TIMEOUT_SECONDS` raises the per-reply ceiling for slow machines
- `AIDF_CHAT_INSTRUCTIONS` replaces the general chat instructions

The model’s voice, the project documents it may quote and an optional QLoRA adapter are declared in `.kaidf/model-setup.json`; `kob model-setup check` validates it and shows which layers are in use. See [model setup](../docs/05-models/model-setup.md).

To see what the provider serves, run `kob models`. It lists the models at the provider's `/v1/models`, marks the one in use, and reports an unreachable provider in one line. See [`kob models`](../docs/03-commands/models.md).

## Mentor Workflow

The `mentor` command is the main guided workflow entrypoint, either as `/mentor` in the `kob` TUI or `kob mentor` from the shell:

- `/mentor` / `kob mentor`
  Purpose: show or resume the current pending mentor question

- `/mentor <answer>` / `kob mentor "<answer>"`
  Purpose: record the answer, analyze it against `.kaidf/`, update the active instant app when relevant, and ask the next question

- `kob mentor --status`
  Purpose: inspect persisted workflow state, active app, and last action summary

- `kob mentor --reset`
  Purpose: clear the persisted mentor workflow state

Mentor state is stored in `.kaidf/mentor-workflow.json`.

## Basic Contracts

Persistent basic contracts live under `.kaidf/contracts/<contract-id>/`.

- `python -m agent_aidf.legacy_cli contracts`
  Purpose: list generated contracts

- `python -m agent_aidf.legacy_cli contract-create [contract-id] [--brief ...] [--force]`
  Purpose: create a mentor-aware contract scaffold that follows the five K-AIDF Basic phases

- `python -m agent_aidf.legacy_cli contract-open <contract-id-or-path>`
  Purpose: inspect a generated contract and its current mentor/app context

Each contract currently writes:

- `contract.json`
  Purpose: machine-readable contract metadata and the five Basic phases

- `contract.md`
  Purpose: readable contract summary with phase-by-phase responsibilities and exits

- `quiz.md`
  Purpose: phase-aligned mentor quiz prompts for the basic workflow

## Instant App Runtime

Persistent instant apps live under `.kaidf/apps/<app-id>/`.

For web apps, the runtime layer stores:

- `app-runtime.json`
  Purpose: persisted runtime state including status, pid, port, and log path

- `app-runtime.log`
  Purpose: background server stdout/stderr log

- `mentor-brief.json`
  Purpose: structured implementation brief generated from the latest mentor step

- `mentor-notes.md`
  Purpose: append-only mentor history for that app

The mentor currently uses these rules:

- reuse the current app when the workflow stays on the same implementation track
- spawn a new app when the answer changes modality or explicitly asks for a separate/new app
- refresh app files on relevant mentor steps
- start or restart the active web app automatically and report the live localhost URL
- stop a superseded running web app when the workflow switches to a different active app

## Internationalization

All `kob` TUI and CLI-facing text is wrapped in `agent_aidf.i18n._()`, a thin `gettext` helper (`src/agent_aidf/i18n.py`). English is the source language and the default: `_()` falls back to the literal source string whenever no matching translation catalog is installed, so no `.po`/`.mo` files are required to run in English.

To add a language:

1. Regenerate the template from the whole package (see [docs/i18n.md](docs/i18n.md)); the README's single-file command dropped messages from the other modules.
2. Seed a catalog from it, e.g. `msginit -l pt_BR -i src/agent_aidf/locale/agent_aidf.pot -o src/agent_aidf/locale/pt_BR/LC_MESSAGES/agent_aidf.po`
3. Fill in the `msgstr` entries, then compile: `msgfmt -o src/agent_aidf/locale/pt_BR/LC_MESSAGES/agent_aidf.mo src/agent_aidf/locale/pt_BR/LC_MESSAGES/agent_aidf.po`
4. Run `kob` with `LANGUAGE=pt_BR` (or `LANG=pt_BR.UTF-8`) set for `gettext.translation()` to pick up the new catalog.

## Scripts

- `scripts/dev.sh`
  Purpose: run tests and, when `AIDF_REPO_ROOT` is set, validate metadata loading through the `packs` command

- `scripts/check.sh`
  Purpose: run the test suite quickly

- `scripts/list-docs.sh`
  Purpose: invoke `python -m agent_aidf.legacy_cli docs` directly from a script surface

- `scripts/shell.sh`
  Purpose: start the interactive shell

## Current Features

- `.kaidf/` project runtime support
- persisted mentor workflow state in `.kaidf/mentor-workflow.json`
- persistent basic contracts under `.kaidf/contracts/`
- contract generation grounded in the K-AIDF Basic framework phases
- mentor-aware contract creation that can reuse current mentor state and active instant app context
- quiz-style mentor continuation that resumes from the last pending question
- project-local persistent instant apps under `.kaidf/apps/`
- ephemeral instant app scaffolds for throwaway local workflows
- mentor answers can create or reuse a persistent instant app and write mentor notes into that app
- mentor answers can also refresh the active app scaffold files so the app reflects the current workflow intent
- mentor can now keep refining the current app or spawn a new persistent app when the workflow shifts scope or modality
- web instant apps can now be started, inspected, and stopped through a simple persisted runtime state
- mentor-driven web app updates now auto-start the current app when needed and report the live localhost URL
- mentor now restarts the active web app after updates and stops superseded running web apps when the workflow switches apps
- path and front-matter aware repository indexing
- doctrine pack discovery
- metadata filters for:
  - `pack`
  - `phase`
  - `ethical_domain`
  - `maturity_level`
  - `assessment_type`
  - `risk_type`
- interactive shell with `packs`, `docs`, `find`, `open`, and `quit`
- explicit AI chat-controller boundary with a safe stub implementation for now
- OpenAI Responses API controller integration with repository-aware prompt context
- scored context selection that prefers pack/domain/level/risk matches over generic text matches
- project-aware `status` and `context` inspection commands
- mentor-oriented default controller instructions for creator workflows
- controller context now includes the current persistent instant app inventory
- mentor workflow state is visible in `status`, `context`, and the controller prompt
- mentor workflow can attach implementation actions to the active instant app when the answer points to a concrete prototype
- mentor-driven implementation updates now rewrite the active app `README.md`, structured brief, and runtime scaffold files

## Next Layer

The next version should deepen the mentor workflow on top of `.kaidf/`, not replace the current project/runtime model.
