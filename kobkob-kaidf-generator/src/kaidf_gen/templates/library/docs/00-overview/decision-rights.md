# Decision Rights

This document says who decides what when people and AI systems work together. A decision that is not listed here belongs to the accountable human role named in `governance.md`, and it must not be taken by an AI system.

## Principle

AI systems may propose, draft, analyse, and recommend. People decide, approve, and answer for the result.

## Decision table

| Decision | Proposes | Decides and approves | Must be reviewed by |
| --- | --- | --- | --- |
| Whether a use of AI is ethical and in scope | AI system owner | Governance committee | Ethics or data-protection lead |
| Scope, goals, and constraints of a project | Project team, with AI support | Accountable project owner | Governance lead |
| Classification of risk for a use | Project team | Governance lead | Governance committee |
| Choice of model, provider, and data sources | Technical lead | Accountable project owner | Data-protection lead |
| Use of personal or confidential data | Project team | Data-protection lead | Governance committee |
| Automation limits (what a system may do alone) | Technical lead | Governance committee | Internal audit |
| Content of a document, report, or deliverable | AI system, as a draft | Named author, then reviewer | Human validator |
| Acceptance of a delivery phase | Project team | Accountable project owner | Independent reviewer |
| Release of an output to people outside the team | Project team | Accountable project owner | Human validator |
| Stopping or rolling back an AI-supported process | Any person, or an automated safeguard | Accountable process owner | Governance lead |
| Revision of this document | Governance lead | Governance committee | Internal audit |

## Rules that apply to every row

- An AI system never approves its own output.
- A decision to automate an action that affects people requires a written limit and a named human who can stop it.
- Any person may stop an AI-supported process at any time, and a stop is never reversed without a recorded reason.
- Where a row names two roles, both must act; one role alone is not enough.
- Every decision is recorded with the date, the decider, the basis, and the evidence used.

## When a decision is contested

If two accountable people disagree, the decision moves up one level of governance, as set out in `governance.md`, and the AI output is held until the matter is settled.
