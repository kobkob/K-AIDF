# Glossary

Terms as used in the K-AIDF documents, the tools, and the audit.

**AI-assisted** — work in which an AI system contributes drafts, analysis, or recommendations, and a person is responsible for the outcome.

**Artifact** — a document or file produced in a delivery phase, such as a system map or a blueprint.

**Audit matrix (KAIDF-AMM)** — the set of checks, grouped by dimension, that score a repository's maturity. The `kob audit` command runs it.

**Automation limit** — a written boundary on what an automated step may do, the data it may read, and when it must stop and ask a person.

**Delivery phase** — one of the five ordered stages of K-AIDF work: Intent & Constraints, Discovery & Mapping, Design & Simulation, Execution & Instrumentation, Verification & Transfer.

**Exit criteria** — the conditions a delivery phase must meet before a person accepts it.

**Front Matter** — the metadata block at the top of a Markdown document, between `---` lines. Version 2 carries the document's id, class, phase, visibility, and status.

**Governance** — the roles, limits, review, and accountability that govern AI use. See `governance.md`.

**Golden example** — a complete, accepted document of one class, shipped with the project so that new drafts follow its shape and vocabulary.

**Human validation** — the review of an output by a qualified person before it is used, published, or acted upon. The review is recorded.

**Maturity level** — one of five steps of institutional adoption, from experimental to transformative. See `maturity.md`.

**Mentor** — the guided workflow in which the tool asks questions phase by phase and drafts documents from the answers. The mentor never accepts a phase on its own.

**Model setup** — the profile that describes which model to use, its mood and parameters, and how it is grounded in project documents (retrieval, fine-tuning, or both), with a fallback when the preferred setup is unavailable.

**QLoRA** — a method of fine-tuning a language model with low-rank adapters on quantised weights. Used here only where a model setup enables it.

**RAG (retrieval-augmented generation)** — grounding a model's answers in passages retrieved from approved project documents, cited by source.

**Risk classification** — the assignment of a use of AI to a risk level, which sets the depth of control, validation, and audit it needs.

**Visibility** — the classification of a document that limits what may be shown to a model or to people outside the team. Documents marked private or confidential are withheld from model context.
