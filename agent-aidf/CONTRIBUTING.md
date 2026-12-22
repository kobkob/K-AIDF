# Contributing

## Branch Policy

- default branch: `main`
- keep feature work in short-lived branches
- merge changes through reviewed pull requests when possible

## Scope

- keep the agent aligned with the generated K-AIDF repository structure
- avoid embedding assumptions that should live in the generator contract
- document CLI and shell behavior changes in the README as the project evolves
- keep repository metadata loading explicit and testable before adding AI controller logic

## Translations

- user-facing text goes through `_()` with a literal string
- after changing such a string, regenerate `src/agent_aidf/locale/agent_aidf.pot` and commit it with the change; `tests/test_i18n_catalog.py` fails otherwise
- the regeneration steps and the parity test are described in [docs/i18n.md](docs/i18n.md)
