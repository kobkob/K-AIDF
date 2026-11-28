# K-AIDF Repository Contract

## Purpose

This document defines the generated repository contract that downstream tools must rely on.

It is the coordination point between:

- `kobkob-kaidf-generator`, which creates the repository structure
- `agent-aidf`, which operates on the generated repository
- `mcp-aidf`, which indexes and fetches repository content

The goal is to make repository shape and document semantics explicit instead of implicit.

## Contract Version

- `contract_version: 2`
- status: adopted; version 2 is the current contract. Version 1 is kept below for the record.

### Version History

- Version 2 (amendment dated 2026-11-28): `data/` is a required root directory, `policy/` is an optional root directory, and the KAIDF-AMM audit matrix pack and its data manifests are declared in the machine-readable example. The version 2 behaviour was already implemented by the default spec and the audit; this amendment records it in the contract. The example (`specs/contract.example.yaml`) is tested against the default spec, so the two cannot drift apart silently.
- Version 1 (draft): repository layout, document classes, path rules, canonical doctrine package, and MCP indexing rules.

## Scope

This contract covers:

- repository layout
- document classes
- path and naming conventions
- stable document identity rules
- indexing rules for MCP consumers
- editability rules for agent consumers

This contract does not yet define:

- cross-document workflow state machines
- approval/sign-off schemas
- rich front matter requirements

## Repository Root

A generated K-AIDF repository is expected to contain:

- `README.md`
- `LICENSE`
- `CODEOWNERS`
- optional `SECURITY.md`
- `docs/`

The generator may add more files over time, but consumers should treat the root files above as the baseline contract.

## Governance Artifacts

The default scaffold also ships the files that the static audit in `agent-aidf` (`kob audit`, the KAIDF-AMM scorecard) reads:

- `policy/pii-masking-rules.yaml`
- `policy/hitl-config.yaml`
- `policy/budget.yaml` (`max_tokens`, `request_timeout_seconds`, `local_fallback`)
- `docs/20-ethical-model/risk-assessment.json`
- `docs/20-ethical-model/explicability-schema.json`
- `data/manifests/skills.yaml` (complete as generated: it registers the `kaidf-audit` skill)
- `data/manifests/dataset-audit.yaml`

Except for `skills.yaml`, these are generated as placeholders: a YAML or JSON mapping whose top-level key `placeholder` is `true`. The audit scores a placeholder 0 and asks for it to be filled in; projects replace the example content with their own and remove the key. Non-Markdown files carry no front matter.

Layout rule: `kob init` moves the generated repository to `<project>/.kaidf/` and records the spec it used as `.kaidf/specs/kaidf.yaml`. The audit resolves scaffold-owned paths (the ones above, plus `README.md`, `docs/`, `mentor-workflow.json` and `specs/*.yaml`) against `.kaidf/` when that directory exists and against the audited root otherwise, which is how a generated repository audited directly (for example through `mcp-aidf`) is scored.

## Required Directories

At minimum, generated repositories should support:

- `docs/00-overview/`
- `docs/01_intent_constraints/`
- `docs/02_discovery_mapping/`
- `docs/03_design_simulation/`
- `docs/04_execution_instrumentation/`
- `docs/05_verification_transfer/`
- `data/` (version 2): holds the machine-readable data manifests of the repository, such as `data/manifests/skills.yaml` and `data/manifests/dataset-audit.yaml`. The audit reads it, so a generated repository without it cannot be fully scored.

The optional root directory `policy/` holds the policy files the audit reads (see Governance Artifacts). A repository that does not use the default scaffold may omit it.

These five `docs/0N_name/` directories are the K-AIDF Basic delivery phases (see `agent-aidf`'s `contracts.py::_BASIC_PHASES`, the canonical source for their names, deliverables, and exit criteria). Additional numbered `docs/NN-*` directories (overview, additive packs) are allowed and expected as the methodology expands.

## Required Files

Current baseline examples include:

- `docs/00-overview/kaidf.md`
- `docs/00-overview/glossary.md`
- `docs/00-overview/principles.md`
- `docs/00-overview/decision-rights.md`
- `docs/01_intent_constraints/README.md`
- `docs/01_intent_constraints/exit-criteria.md`
- `docs/01_intent_constraints/templates/ICB.md`
- `docs/01_intent_constraints/templates/constraint-matrix.csv`
- `docs/01_intent_constraints/data-provenance.md`
- `docs/01_intent_constraints/prompts/framing.prompt.md`
- `docs/02_discovery_mapping/README.md`
- `docs/02_discovery_mapping/exit-criteria.md`
- `docs/02_discovery_mapping/templates/system-map.md`
- `docs/02_discovery_mapping/templates/requirements-matrix.csv`
- `docs/02_discovery_mapping/prompts/mapping.prompt.md`
- `docs/03_design_simulation/README.md`
- `docs/03_design_simulation/exit-criteria.md`
- `docs/03_design_simulation/templates/blueprint.md`
- `docs/03_design_simulation/templates/review-checklist.md`
- `docs/03_design_simulation/prompts/simulation.prompt.md`
- `docs/04_execution_instrumentation/README.md`
- `docs/04_execution_instrumentation/exit-criteria.md`
- `docs/04_execution_instrumentation/templates/instrumentation-plan.md`
- `docs/04_execution_instrumentation/templates/runtime-notes.md`
- `docs/04_execution_instrumentation/prompts/execution.prompt.md`
- `docs/05_verification_transfer/README.md`
- `docs/05_verification_transfer/exit-criteria.md`
- `docs/05_verification_transfer/templates/verification-report.md`
- `docs/05_verification_transfer/templates/handover-notes.md`
- `docs/05_verification_transfer/templates/backlog.csv`
- `docs/05_verification_transfer/prompts/verification.prompt.md`

Consumers must tolerate additional files in the same directories.

## Path And Naming Rules

- repository-relative paths are the canonical location reference
- the 5 K-AIDF Basic delivery phase directories use `docs/0N_name/` with a two-digit numeric prefix and an underscore-separated name (e.g. `01_intent_constraints`)
- other numbered `docs/NN-name/` directories (overview, additive packs) use a two-digit numeric prefix and a hyphen-separated name (e.g. `00-overview`, `10-maturity-model`)
- prompts belong under `prompts/`
- reusable fill-in assets belong under `templates/`
- overview and methodology reference material belongs directly under the relevant phase directory

## Document Classes

The contract distinguishes these classes:

- `core-doc`
  Description: methodology or project documents intended for direct reading
  Examples: `README.md`, `kaidf.md`, `principles.md`

- `template-doc`
  Description: reusable templates meant to be copied or filled in
  Examples: `templates/ICB.md`, `templates/constraint-matrix.csv`

- `prompt-doc`
  Description: prompts intended for agent or human-guided execution
  Examples: `prompts/framing.prompt.md`

- `governance-doc`
  Description: repository governance artifacts
  Examples: `LICENSE`, `CODEOWNERS`, `SECURITY.md`

## Doctrine Interpretation Layer

The base contract document classes are intentionally small. Consumers may apply a secondary doctrine-aware interpretation layer without changing the base document class values.

Recommended doctrine categories:

- `manifesto`
- `principles`
- `best-practices`
- `governance`
- `maturity`
- `implementation`
- `training`
- `general`

This layer is useful for:

- search ranking
- result grouping
- governance-oriented retrieval
- future doctrine and best-practice packages

The doctrine interpretation layer should be treated as derived metadata unless a future contract version makes it explicit in front matter.

## Canonical Doctrine Package Layout

The simplest stable doctrine model is path-based.

For the first doctrine package, canonical doctrine documents should live only under:

- `docs/00-overview/`

Recommended canonical files:

- `docs/00-overview/manifesto.md`
- `docs/00-overview/principles.md`
- `docs/00-overview/best-practices.md`
- `docs/00-overview/governance.md`
- `docs/00-overview/maturity.md`
- `docs/00-overview/implementation.md`

Rules:

- each doctrine area should have exactly one canonical file at first
- the path is the canonical anchor for doctrine classification
- canonical doctrine files should emit version 2 front matter in generated repositories
- canonical doctrine files should receive rigid ranking priority in `mcp-aidf`
- additional doctrine material may exist later, but these files remain the primary references
- `best-practices.md` should begin as a generic KAIDF best-practices document
- sector-specific or contract-specific best-practice variants may be added as separate files, not by replacing the generic canonical file

Recommended starter variant path model:

- `docs/00-overview/best-practices/seo.md`
- `docs/00-overview/best-practices/content.md`
- `docs/00-overview/best-practices/research.md`

The default generated repository should emit this starter variant package so downstream tools have stable examples to index and rank. These starter variants are examples, not fixed doctrine requirements, and future doctrine packs should extend this baseline rather than replace it.

Variant rules:

- variants are supporting doctrine documents, not replacements for the canonical generic file
- variants should inherit doctrine meaning from the canonical `best-practices.md`
- `mcp-aidf` may rank the canonical generic file above variants for ambiguous doctrine queries
- variants should rank above the canonical generic file only for clearly domain-specific queries
- starter variant identity should remain path-derived only for now
- consumers should not require or invent separate front matter fields for starter variant categories

Why this layout:

- it is deterministic for the generator
- it is easy for `mcp-aidf` to rank and classify
- it gives `agent-aidf` stable doctrinal anchors
- it avoids forcing rich metadata for basic doctrine retrieval

Canonical doctrine front matter should at minimum provide:

- stable `id`
- stable `title`
- `document_class: core-doc`
- `phase: 00-overview`
- explicit `visibility`
- explicit `status`

## Additive Doctrine Packs

The next layer after the default doctrine baseline should be additive doctrine packs.

The maturity-model and ethical-model packs described below ship as default sections of `specs/kaidf.default.yaml`, so `kob init` generates them into every `.kaidf/` project without a separate `generate` call. They remain independently generatable via their own example specs (`kaidf.maturity-model-pack.example.yaml`, `kaidf.ethical-model-pack.example.yaml`) for standalone or downstream use.

The first first-class optional additive pack is a structured maturity-model pack under:

- `docs/10-maturity-model/`

Recommended layout:

- `docs/10-maturity-model/README.md`
- `docs/10-maturity-model/levels/01-experimental.md`
- `docs/10-maturity-model/levels/02-assisted.md`
- `docs/10-maturity-model/levels/03-operational.md`
- `docs/10-maturity-model/levels/04-managed.md`
- `docs/10-maturity-model/levels/05-transformative.md`
- `docs/10-maturity-model/assessment/checklist.md`
- `docs/10-maturity-model/assessment/scorecard.md`
- `docs/10-maturity-model/assessment/scorecard.csv`
- `docs/10-maturity-model/governance/adoption-guidance.md`

Pack rules:

- additive doctrine packs extend the default doctrine baseline rather than replace it
- first-class optional packs should ship with packaged templates and a stable generation entrypoint
- maturity-model content should use version 2 front matter from the start
- additive pack metadata may be richer than the default baseline where needed
- starter best-practice variants remain path-derived; additive packs may use explicit metadata within the allowed pack field set

Recommended additive pack fields:

- `pack`
  Example: `maturity-model`

- `maturity_level`
  Allowed values:
  - `experimental`
  - `assisted`
  - `operational`
  - `managed`
  - `transformative`

- `assessment_type`
  Allowed values:
  - `checklist`
  - `scorecard`
  - `guidance`

These fields are optional extensions for additive packs. They should not be required for the default doctrine baseline.

The next first-class optional additive pack is an ethical-model pack under:

- `docs/20-ethical-model/`

Recommended layout:

- `docs/20-ethical-model/README.md`
- `docs/20-ethical-model/principles/human-centrality.md`
- `docs/20-ethical-model/principles/responsibility.md`
- `docs/20-ethical-model/principles/transparency.md`
- `docs/20-ethical-model/principles/limits-of-automation.md`
- `docs/20-ethical-model/principles/human-validation.md`
- `docs/20-ethical-model/principles/data-protection.md`
- `docs/20-ethical-model/principles/quality-before-efficiency.md`
- `docs/20-ethical-model/risk/bias-and-harm.md`
- `docs/20-ethical-model/risk/risk-classification.md`
- `docs/20-ethical-model/controls/validation-checklist.md`
- `docs/20-ethical-model/controls/transparency-checklist.md`
- `docs/20-ethical-model/controls/privacy-checklist.md`
- `docs/20-ethical-model/governance/accountability-model.md`
- `docs/20-ethical-model/governance/escalation-and-review.md`

Ethical-model pack goals:

- turn manifesto ethics commitments into explicit operational doctrine
- separate principles, risks, controls, and governance artifacts
- support future MCP ranking for ethics, privacy, transparency, validation, and bias queries
- ship as packaged templates with a stable generation entrypoint

Recommended ethical-model fields:

- `pack`
  Example: `ethical-model`

- `ethical_domain`
  Allowed values:
  - `human-centrality`
  - `responsibility`
  - `transparency`
  - `limits-of-automation`
  - `human-validation`
  - `quality`
  - `data-protection`
  - `continuous-learning`
  - `continuous-improvement`

- `control_type`
  Allowed values:
  - `checklist`
  - `policy`
  - `guidance`
  - `review`

- `risk_type`
  Allowed values:
  - `bias-and-harm`
  - `risk-classification`
  - `privacy-and-security`
  - `social-impact`

## KAIDF-AMM Audit Matrix Pack

The default spec also ships the KAIDF-AMM audit matrix pack under:

- `docs/30-kaidf-amm/`

Layout:

- `docs/30-kaidf-amm/README.md`
- `docs/30-kaidf-amm/audit-matrix.csv`
- `docs/30-kaidf-amm/dimensions/01-data-sovereignty.md`
- `docs/30-kaidf-amm/dimensions/02-methodology-as-code.md`
- `docs/30-kaidf-amm/dimensions/03-regulatory-compliance.md`
- `docs/30-kaidf-amm/dimensions/04-deterministic-guardrails.md`
- `docs/30-kaidf-amm/dimensions/05-cost-infrastructure-health.md`
- `docs/30-kaidf-amm/templates/audit-report.md`

Pack rules:

- the matrix has one definition: the `audit_matrix` block of the spec (`version: "1.0"`, five dimensions of 20 points, 100 in total). It mirrors the `kob audit` engine in `agent-aidf` (`audit.py`, `DIMENSION_SPECS`): the same dimension ids, names and points and the same check ids, titles and points, in the same order. The engine is the source of truth, because it is what measures a repository
- `agent-aidf/tests/test_audit_matrix_contract.py` loads the spec from the sibling checkout and fails when either side changes an id, a name, a title or a point; the `agent-aidf` CI workflow runs on changes to that spec as well as to `agent-aidf/**`
- `audit-matrix.csv` and the summary and check table of each dimension page are rendered from the block by the generator (`content: "audit_matrix:csv"`, `<!-- audit_matrix:summary <dimension-id> -->` and `<!-- audit_matrix:checks <dimension-id> -->` markers), never kept as static copies
- in v1.0 the engine scores the presence and parseability of the listed artifacts, not their substance, and the `evidence` of each check describes exactly what it verifies. The matrix does not certify compliance
- `mcp-aidf` indexes the pack like any other `docs/` content; `agent-aidf` reads the engine, not the generated documents, when it scores

Recommended pack field:

- `pack`
  Example: `kaidf-amm`

## Stable ID Rules

Until explicit front matter IDs are introduced, the stable ID for a document is its repository-relative path.

Examples:

- `README.md`
- `docs/00-overview/kaidf.md`
- `docs/01_intent_constraints/templates/ICB.md`

Implications:

- `mcp-aidf` should use repository-relative paths as fetch identifiers
- `agent-aidf` should refer to documents by repository-relative path in orchestration logic
- renaming paths is a contract-affecting change

## Metadata Rules

There is no required front matter in contract version 1.

Consumers must derive meaning from:

- repository-relative path
- file extension
- directory role

Contract version 2 should introduce explicit front matter for indexable markdown documents.

Version 2 should use YAML front matter at the top of markdown files:

```yaml
---
id: docs/01_intent_constraints/prompts/framing.prompt.md
title: Framing Prompt
document_class: prompt-doc
phase: 01_intent_constraints
visibility: internal
status: active
---
```

Required version 2 fields:

- `id`
  Description: stable document identifier
  Rule: must be unique within the repository

- `title`
  Description: human-readable title
  Rule: required for markdown documents that are indexed or fetched directly

- `document_class`
  Allowed values:
  - `core-doc`
  - `template-doc`
  - `prompt-doc`
  - `governance-doc`

- `phase`
  Description: logical phase identifier
  Rule: should match the phase directory for `docs/NN-*` content
  Example: `00-overview`, `01_intent_constraints`

- `visibility`
  Allowed values:
  - `public`
  - `internal`
  - `private`

- `status`
  Allowed values:
  - `draft`
  - `active`
  - `deprecated`
  - `archived`

Field semantics:

- `id` becomes the preferred fetch identifier for version 2 consumers
- repository-relative path remains a fallback compatibility identifier
- `visibility` controls default MCP exposure policy
- `status` controls lifecycle signaling, not existence

Initial version 2 scope:

- required first for indexable markdown documents:
  - `README.md`
  - `docs/**/*.md`
- not required initially for:
  - `.csv` templates
  - non-markdown governance files

Version 1 consumers must not assume front matter exists. Version 2 consumers should prefer explicit metadata over path inference where available.

## Generator Spec Extension For Version 2 Metadata

The generator spec should express front matter in three layers:

- `repo.metadata_defaults`
  Description: default metadata values applied to all generated files

- `section.metadata_defaults`
  Description: metadata values applied to files within a section

- `file.front_matter`
  Description: per-file metadata overrides and required explicit identifiers/titles

Merge order:

1. `repo.metadata_defaults`
2. `section.metadata_defaults`
3. `file.front_matter`

Required-field validation happens after merge.

Example:

```yaml
repo:
  metadata_defaults:
    visibility: internal
    status: active

sections:
  - path: docs/01_intent_constraints
    metadata_defaults:
      phase: 01_intent_constraints
    files:
      - path: prompts/framing.prompt.md
        content: library:docs/01_intent_constraints/prompts/framing.prompt.md
        front_matter:
          id: docs/01_intent_constraints/prompts/framing.prompt.md
          title: Framing Prompt
          document_class: prompt-doc
```

Generator rules:

- front matter is emitted only for markdown files
- non-markdown files must not declare front matter
- all required version 2 metadata fields must exist after defaults and overrides are merged
- the generator should preserve the contract field order in emitted front matter:
  - `id`
  - `title`
  - `document_class`
  - `phase`
  - `visibility`
  - `status`

## Indexing Rules For MCP

`mcp-aidf` should treat these as indexable by default:

- `README.md`
- `docs/**/*.md`
- `docs/**/*.csv`

In contract version 1, prompt documents are exposed by default. `mcp-aidf` should therefore treat prompt files as normal indexable repository content unless a deployment-specific policy overrides that default.

`mcp-aidf` should not assume every file is public or user-facing. In version 1:

- `templates/` content is indexable
- `prompts/` content is indexable
- governance files are indexable if the deployment chooses to expose them

For contract version 2, visibility should move from deployment-only policy into explicit document metadata where appropriate.

Recommended version 2 MCP behavior:

- index documents when `visibility` is `public` or `internal`
- exclude documents by default when `visibility` is `private`
- allow deployment policy to further restrict `internal` documents
- return metadata-derived `id` as the primary fetch identifier
- accept repository-relative path as a backward-compatible alias when practical
- expose `title`, `document_class`, `phase`, `visibility`, and `status` in search result metadata
- expose doctrine category metadata when it can be derived reliably
- prioritize canonical doctrine package files above non-canonical supporting documents when doctrine queries are ambiguous
- expose whether a doctrine result is canonical and how its ranking score was composed

If a deployment needs stricter visibility rules, that policy should be layered on top of this contract rather than inferred from missing metadata.

## Editing Rules For Agents

`agent-aidf` should treat:

- `templates/` files as canonical reusable assets, not case-specific output artifacts
- `prompts/` files as orchestrator inputs that should be edited deliberately
- phase documents and root documents as normal editable content

Agents should avoid:

- renaming contract paths without an explicit migration decision
- inventing hidden metadata conventions not defined by the contract
- treating generated template library files as if they were runtime state stores

## Machine-Readable Example

See `specs/contract.example.yaml` for a compact machine-readable example of this contract.

## Compatibility Rules

- adding new files is usually backward-compatible
- adding new optional directories is backward-compatible
- changing stable IDs or required paths is contract-breaking
- making optional metadata mandatory is contract-breaking
- moving from implicit visibility to explicit visibility metadata is a contract version change

## Immediate Integration Guidance

For early integration work:

- `kobkob-kaidf-generator` owns the canonical path structure
- `agent-aidf` should operate on repository-relative paths and document classes
- `mcp-aidf` should use repository-relative paths as fetch IDs and index `docs/` plus selected root files, including prompt documents by default

For version 2 planning:

- `kobkob-kaidf-generator` should be able to emit markdown documents with compliant YAML front matter
- `agent-aidf` should prefer metadata-aware document selection when front matter exists
- `mcp-aidf` should migrate from path-only indexing to metadata-aware indexing and fetch behavior
