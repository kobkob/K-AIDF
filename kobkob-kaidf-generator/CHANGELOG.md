# Changelog

All notable changes to this project will be documented in this file.

The format is based on Keep a Changelog and the project follows SemVer while in `0.y.z` development.

## [Unreleased]

## [0.7.0] - 2026-12-22

### Changed

- Dependency bumps since 0.7.0-rc1: `packaging` 26.3 to 26.4 (#180), `ruff` 0.17.6 to 0.17.8 and `pyyaml` 6.0.4 to 6.0.5.

## [0.7.0-rc1] - 2026-12-05

### Changed

- Version aligned with the workspace release. No functional changes; the dev and CI dependencies gained `pytest-cov` for the coverage gate (#33)

## [0.6.5] - 2026-12-04

### Added

- The default doctrine under `docs/00-overview/` is complete: `kaidf`, `principles`, `decision-rights` and `glossary` are written, with no pending markers. A test checks that every canonical file exists, has content and carries no pending marker (#12)
- The default spec ships a synthetic golden example for each Basic phase under `docs/<phase>/examples/`, with the front matter v2 and every section of the phase's template. A test checks each one (Refs #164)

### Changed

- A file takes its body from `content:` or from `inline:`, never from both; a spec with both is refused. The spec `version` must be one the generator reads (`1.0`), and the CLI reports it (#25)
- Contract version 2 declares `data/` as a required root and `policy/` as optional. `specs/contract.example.yaml` is tested against the default spec (#132)
- The five KAIDF-AMM maturity levels are spelled Experimental, Assisted, Operational, Managed and Transformative in the maturity document and in the root manifesto, with a regression test (#131)

## [0.6.4] - 2026-11-23

### Security

- `repo.name` must be a single directory name (`^[A-Za-z0-9][A-Za-z0-9._-]*$`). The target is resolved inside `--out` before any directory is created, so a spec cannot write outside it (#117)

### Changed

- `metadata_defaults` apply only to Markdown files: CSV, JSON and other files no longer fail at write time because of inherited front matter. A non-Markdown file that declares its own `front_matter` is rejected by `validate` (#118)
- The default spec merges its duplicate `docs/10-maturity-model` and `docs/20-ethical-model` sections; the generated tree is unchanged (#118)
- CI installs the package and dev tools from `constraints-ci.txt`, a lock file compiled with pip-compile, and pins ruff to 0.17.6 (#127)

## [0.6.3] - 2026-11-17

### Changed

- Licensing aligned to Ricardo Filipo as copyright holder and CLA assignee: `LICENSE` files, `license = MIT` in `pyproject.toml`, the CLA allowlist and the root CODEOWNERS; the nested CODEOWNERS files, which GitHub never read, are removed (#6)

## [0.6.2] - 2026-11-13

### Added

- the default scaffold ships the artifacts the static audit (`kob audit`, KAIDF-AMM) checks, as marked placeholders with guidance comments: `policy/pii-masking-rules.yaml`, `policy/hitl-config.yaml`, `policy/budget.yaml` (with `max_tokens`, `request_timeout_seconds` and `local_fallback`), `docs/20-ethical-model/risk-assessment.json`, `docs/20-ethical-model/explicability-schema.json` and `data/manifests/dataset-audit.yaml`. Each is a YAML or JSON mapping with `placeholder: true`, which the audit scores 0 until the content is filled in and the key removed. Non-Markdown files get no front matter, so the audit parses them as generated. `docs/contract.md` and the `docs/30-kaidf-amm/` pages describe where `kob audit` looks (`.kaidf/` in a `kob init` project, the repository root when audited directly) and the placeholder rule (related: #16)

### Changed

- the `audit_matrix` block of `specs/kaidf.default.yaml` mirrors the `kob audit` engine (`agent-aidf` `audit.py` `DIMENSION_SPECS`) exactly: the same five dimensions and the engine's 15 checks with their ids, titles and points (`no-credentials` 10, `pii-masking-rules` 10, `kaidf-scaffold` 4, `mentor-state` 4, `specs-parse` 4, `front-matter-v2` 4, `skills-manifest` 4, `risk-assessment` 5, `explicability-schema` 5, `hitl-config` 5, `dataset-audit` 5, `ci-workflows` 10, `blocking-gates` 10, `budget-caps` 10, `local-fallback` 10). Each check's `evidence` describes what the engine verifies. The previous 16-check declarative matrix (`pii-isolation`, `lgpd-gdpr-mapping`, `security-gates`, `token-hard-caps`, ...) shared the KAIDF-AMM v1.0 name with the engine but was never scored by any tool; its dropped checks are listed as planned for v1.1 in the generated `docs/30-kaidf-amm/README.md`
- `docs/30-kaidf-amm/audit-matrix.csv` is rendered from the `audit_matrix` block (`content: "audit_matrix:csv"`, same columns as before) instead of being a static template, and each dimension page's summary and check table are rendered where its template has a `<!-- audit_matrix:summary <dimension-id> -->` or `<!-- audit_matrix:checks <dimension-id> -->` line, so the pages hold no hand-written copy of the block (`summary` is now required for every dimension). Generation fails with `GenerationError` when the spec has no `audit_matrix` block or a marker names an unknown dimension or kind; Markdown punctuation in titles and evidence is escaped in the tables, the summary is inserted as written
- the generated `docs/30-kaidf-amm/README.md`, dimension pages and audit report template say that the matrix mirrors `kob audit`, that v1.0 scores the presence and parseability of the listed artifacts rather than their substance, and that a cross-component test in `agent-aidf` keeps the block and the engine identical. `README.md` and `docs/contract.md` document the pack and the two content sources

### Fixed

- `kaidf_gen.__version__` is read from the installed package metadata (`importlib.metadata.version("kobkob-kaidf-generator")`), with `"unknown"` as the fallback when the package is not installed, instead of the hard-coded `"0.1.0"` that had drifted from the released version (#81). The `dev` extra declares `packaging`, which the version test uses to compare the metadata version with `pyproject.toml`

### Removed

- the nested `.github/` directory (`workflows/release.yml` and `PULL_REQUEST_TEMPLATE.md`). GitHub Actions only reads the `.github/` at the repository root, so that workflow never ran. Releases are made from the root `.github/workflows/release.yml`, one tag for all components; see the root `RELEASING.md`

## [0.6.1] - 2026-11-06

### Changed

- version aligned with the workspace release `v0.6.1`: `pyproject.toml` says `0.6.1`. No functional changes; the root `CHANGELOG.md` lists the release as a whole

## [0.6.0] - 2026-10-30

### Added

- `data/manifests/skills.yaml` in the default scaffold: registers the `kaidf-audit` skill (command `kob audit`) with its arguments and permissions (read-only filesystem, no network, no writes, no shell). The static audit's Methodology-as-Code dimension checks this file

### Changed

- `scripts/bootstrap.sh` works where `ensurepip` is missing: when a full venv cannot be created, it makes a venv with `--without-pip --system-site-packages`, installs nothing, and checks that PyYAML and jsonschema are importable from the parent Python. Repeated runs take that path without reinstalling

## [0.5.6] - 2026-10-20

### Added

- `audit_matrix` spec block (v1.0): the KAIDF-AMM 5-dimension audit matrix (Data Sovereignty & Perimeter, Methodology-as-Code, Regulatory Compliance, Deterministic Guardrails, Cost & Infrastructure Health), 20 points per dimension and 100 in total, with 16 checks and the evidence each one requires. The schema and `validate_spec` reject a matrix whose checks do not add up to their dimension, or whose dimensions do not add up to the total
- `docs/30-kaidf-amm/` scaffold in the default spec: a README, one page per dimension, `audit-matrix.csv` (one row per check, with empty `status` and `auditor_notes` columns), and an audit report template. All Markdown documents carry the complete Front Matter v2 block
- the matrix defines checks and points; it does not certify compliance. The regulatory-compliance checks require mapping tables (LGPD/GDPR, NIST AI RMF, EU AI Act) in `docs/20-ethical-model/` that the ethical pack does not yet provide

## [0.5.5] - 2026-10-16

### Security

- `load_template_by_key` (#22) no longer reads files outside the packaged template library: keys with `../` segments (or any path that resolves outside the library) raise `UnsafePathError` instead of reading arbitrary files; the check reuses `utils.safe_join`

### Fixed

- resolved all `ruff` linting errors in CI: import organization and line-length violations in `src/kaidf_gen/cli.py`, `src/kaidf_gen/generator.py`, and test files
- generated front matter keeps Portuguese accents readable: YAML is dumped with `allow_unicode=True`, so titles like `Automação` are written as-is instead of escaped sequences such as `Automa\xE7\xE3o` (#32)
- `specs/kaidf.default.yaml` now gives every generated Markdown document the complete Front Matter v2 block (`id`, `title`, `document_class`, `phase`, `visibility`, `status`). Previously 29 of 62 documents (the Basic phase docs under `docs/01`-`docs/05`, `docs/00-overview/decision-rights.md`, and the root `README.md`/`SECURITY.md`) were emitted without any front matter (#13)
- malformed YAML specs (and non-UTF-8 spec files) are reported as `SpecParsingError` with the file and line/column, instead of a raw PyYAML traceback; `kaidf-gen validate` and `generate` exit with code 2 (#23)
- specs that declare the same output path twice (after normalizing `./`, doubled slashes, and section prefixes) are rejected with `SpecValidationError` naming both declarations, before anything is written, instead of silently overwriting the earlier file (#24)

## [0.1.5] - 2026-07-30

### Changed

- the 5 K-AIDF Basic delivery phase directories in `specs/kaidf.default.yaml` are now `docs/01_intent_constraints/` … `docs/05_verification_transfer/` (underscore-separated, matching `agent-aidf`'s `contracts.py::_BASIC_PHASES` names and order), replacing the single hyphenated `docs/01-intent-constraints/` — a contract-affecting path rename, since `docs/01-intent-constraints/` no longer exists in the default spec output
- `specs/kaidf.default.yaml` now bundles the maturity-model and ethical-model additive pack sections by default, so a plain `generate`/`kob init` run produces `docs/10-maturity-model/` and `docs/20-ethical-model/` without a separate spec or `generate` call; the packs remain independently generatable via their own example specs
- `docs/contract.md` and the example specs (`specs/contract.example.yaml`, `specs/kaidf.metadata-v2.example.yaml`) updated for the new phase directory naming, required files, and default-pack inclusion

### Added

- `docs/02_discovery_mapping/`, `docs/03_design_simulation/`, `docs/04_execution_instrumentation/`, and `docs/05_verification_transfer/` template/prompt/exit-criteria scaffolding, mirroring phase 1's existing minimal-skeleton style
- `docs/01_intent_constraints/data-provenance.md` template

## [0.1.4] - 2026-03-20

### Added

- ethical-model doctrine pack plan in the contract and machine-readable contract example
- ethical-model example spec with pack-specific ethics, control, and risk metadata fields
- first-class optional ethical-model pack templates and generation script

## [0.1.3] - 2026-03-20

### Added

- starter generated best-practice variant package under `docs/00-overview/best-practices/` as initial example material
- doctrine contract guidance that starter variant identity remains path-derived only
- doctrine contract guidance that starter variants remain part of the default generated baseline
- additive maturity-model doctrine pack design with pack-specific metadata fields and an example spec
- first-class optional maturity-model pack templates and generation script

## [0.1.2] - 2026-03-19

### Fixed

- removed deprecated schema loading in `src/kaidf_gen/schema.py`
- aligned the bundled JSON Schema with draft-07 compatibility to avoid validator metaschema warnings in current environments
- made `scripts/dev.sh` recreate stale virtual environments and use `python -m pip` instead of a brittle `pip` shim
- removed avoidable install and network dependence from `scripts/dev.sh` by running tests and CLI commands directly from `src/`
- prevented duplicate markdown front matter emission by rejecting stacked metadata blocks and normalizing the bundled prompt template

### Added

- baseline generator tests for output generation, force behavior, template loading, and unsafe-path handling
- additional coverage for loader/schema failures, template key normalization, and CLI success/error paths
- an initial repository contract document and machine-readable contract example for downstream agent and MCP integration
- contract refinement to expose prompt documents by default and define explicit front matter as a version 2 plan
- a concrete version 2 front matter schema and metadata-driven MCP behavior plan
- generator support for deterministic front matter emission via repo defaults, section defaults, and per-file metadata
- README-backed operational scripts for fast checks and version 2 example generation
- canonical doctrine package layout defined under `docs/00-overview/` with one stable file per doctrine area
- default generation now emits the canonical doctrine package files under `docs/00-overview/`
- canonical doctrine package files in the default spec now emit version 2 front matter by default
- canonical doctrine package files are now defined as rigid-ranking anchors for MCP doctrine queries

## [0.1.1] - 2026-03-17

### Added

- standard repository metadata: `CODEOWNERS`, `CONTRIBUTING.md`, and MIT license text
- development baseline: GitHub CI, PR template, and release workflow
- release hygiene: `RELEASING.md`, changelog maintenance, and tag-based GitHub releases
- quality gates: markdown linting plus `ruff` lint and format checks in CI

## [0.1.0] - 2026-03-17

### Added

- initial CLI generator for K-AIDF repository scaffolding
- YAML spec validation with JSON Schema
- packaged template library and example spec
