"""Preflight: check the model environment a command depends on, before the command starts.

`kob preflight` reports, in one place, whether the workspace is writable, whether the inference
runtime answers, whether the model the provider serves is downloaded, and whether the
model-setup profile (RAG, semantic index, QLoRA) can run. Each missing item comes with the action
that fixes it. `kob mentor` and `kob review` run the same checks first (see `gate`).

The gate never breaks a script: outside a terminal it prints what is missing and continues, the
same as the offline mentor always has. In a terminal it asks before continuing past a missing
item. Only `kob preflight --fix` pulls a model, and only after the operator confirms.
"""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TextIO

from .model_setup import ModelSetupError, load_profile, load_rag_chunks, resolve_plan
from .provider_models import (
    ModelsUnavailableError,
    ProviderModels,
    list_provider_models,
    provider_endpoint,
)
from .semantic_rag import Embedder, SemanticUnavailable, local_embedder

OK = "ok"
WARN = "warn"
MISSING = "missing"

_SYMBOLS = {OK: "ok     ", WARN: "warn   ", MISSING: "missing"}


@dataclass(frozen=True)
class Check:
    name: str
    status: str
    detail: str
    action: str | None = None
    fix: tuple[str, ...] | None = None  # argv that repairs the item, run only after confirmation


@dataclass(frozen=True)
class PreflightReport:
    label: str
    checks: tuple[Check, ...]

    @property
    def missing(self) -> tuple[Check, ...]:
        return tuple(check for check in self.checks if check.status == MISSING)

    @property
    def warnings(self) -> tuple[Check, ...]:
        return tuple(check for check in self.checks if check.status == WARN)

    @property
    def ready(self) -> bool:
        return not self.missing

    def to_dict(self) -> dict[str, Any]:
        return {
            "label": self.label,
            "ready": self.ready,
            "checks": [
                {"name": c.name, "status": c.status, "detail": c.detail, "action": c.action}
                for c in self.checks
            ],
        }

    def render(self) -> str:
        lines = [f"Preflight for {self.label}:"]
        for check in self.checks:
            lines.append(f"  {_SYMBOLS[check.status]} {check.name}: {check.detail}")
            if check.action and check.status != OK:
                lines.append(f"           -> {check.action}")
        if self.ready and not self.warnings:
            lines.append("Ready.")
        elif self.ready:
            lines.append("Ready, with the warnings above.")
        else:
            lines.append("Not ready: fix the missing items above first.")
        return "\n".join(lines)


ListingFn = Callable[[], ProviderModels]


def _normal_model(name: str) -> str:
    """Ollama lists 'llama3.2:latest' for 'llama3.2'; compare with the tag filled in."""
    name = name.strip()
    return name if ":" in name else f"{name}:latest"


def is_served(model: str, served: list[str]) -> bool:
    wanted = _normal_model(model)
    return any(_normal_model(item) == wanted for item in served)


def _workspace_check(repo_root: Path) -> Check:
    if not repo_root.is_dir():
        return Check(
            "workspace",
            MISSING,
            f"the K-AIDF scaffold at {repo_root} does not exist",
            "run `kob init` in the project",
        )
    if not os.access(repo_root, os.W_OK):
        return Check(
            "workspace",
            MISSING,
            f"{repo_root} is not writable",
            "fix its permissions, or point --repo at a writable scaffold",
        )
    return Check("workspace", OK, f"{repo_root} is writable")


def _runtime_check(listing_fn: ListingFn) -> tuple[Check, ProviderModels | None]:
    try:
        endpoint = provider_endpoint()
    except ModelsUnavailableError as exc:
        return (
            Check(
                "runtime",
                WARN,
                str(exc),
                "offline replies only; set AIDF_CHAT_PROVIDER=ollama to use a local model",
            ),
            None,
        )
    try:
        listing = listing_fn()
    except ModelsUnavailableError as exc:
        action = (
            "start the local runtime: `make workspace-up`, or `ollama serve`"
            if endpoint.provider == "ollama"
            else "check OPENAI_BASE_URL and OPENAI_API_KEY"
        )
        return (
            Check(
                "runtime",
                MISSING,
                f"{endpoint.provider} does not answer at {endpoint.base_url}: {exc}",
                action,
            ),
            None,
        )
    return Check("runtime", OK, f"{listing.provider} answers at {listing.base_url}"), listing


def _model_check(listing: ProviderModels) -> Check:
    if is_served(listing.active_model, listing.models):
        return Check("model", OK, f"{listing.active_model} is downloaded and served")
    if listing.provider == "ollama":
        return Check(
            "model",
            MISSING,
            f"{listing.active_model} is not served by {listing.provider}",
            f"download it: `ollama pull {listing.active_model}`, or `kob preflight --fix`",
            fix=("ollama", "pull", listing.active_model),
        )
    return Check(
        "model",
        MISSING,
        f"{listing.active_model} is not served by {listing.provider}",
        "choose a served model with AIDF_MODEL or --model (see `kob models`)",
    )


def _probe_embedding(model: str, embedder: Embedder | None) -> Check:
    """Ask the runtime to embed one short text. A model can be downloaded and still not embed."""
    try:
        embed = embedder or local_embedder()
        embed(model, ["preflight probe"])
    except SemanticUnavailable as exc:
        return Check(
            "semantic retrieval",
            WARN,
            f"embedding model {model} does not answer for embeddings: {exc}",
            "use an embedding model, for example `ollama pull nomic-embed-text`; "
            "retrieval uses the lexical ranking meanwhile",
        )
    return Check("semantic retrieval", OK, f"embedding model {model} answers")


def _profile_checks(
    profile: dict[str, Any],
    repo_root: Path,
    listing: ProviderModels | None,
    embedder: Embedder | None,
) -> list[Check]:
    checks: list[Check] = []
    rag = profile.get("rag", {})
    if rag.get("enabled"):
        chunks, _ = load_rag_chunks(profile, repo_root)
        if chunks:
            checks.append(Check("rag corpus", OK, f"{len(chunks)} admissible chunks"))
        else:
            checks.append(
                Check(
                    "rag corpus",
                    WARN,
                    "RAG is enabled but no admissible chunks were found",
                    "run `kob scan`, or fix rag.sources in .kaidf/model-setup.json",
                )
            )
    semantic = rag.get("semantic", {})
    if semantic.get("enabled"):
        model = semantic.get("embedding_model", "")
        if listing is None:
            checks.append(
                Check(
                    "semantic retrieval",
                    WARN,
                    "the runtime is not answering, so retrieval uses the lexical ranking",
                )
            )
        elif is_served(model, listing.models):
            checks.append(_probe_embedding(model, embedder))
        else:
            checks.append(
                Check(
                    "semantic retrieval",
                    WARN,
                    f"embedding model {model} is not served; retrieval uses the lexical ranking",
                    f"download it: `ollama pull {model}`",
                )
            )
    if profile.get("qlora", {}).get("enabled"):
        plan = resolve_plan(profile, repo_root)
        if plan.blocked_reason:
            checks.append(
                Check(
                    "qlora",
                    MISSING,
                    f"blocked: {plan.blocked_reason}",
                    "add the adapter, or set qlora.fallback_to_base to true",
                )
            )
        elif plan.fallback_active:
            checks.append(Check("qlora", WARN, f"base model in charge: {plan.fallback_reason}"))
        else:
            checks.append(Check("qlora", OK, "adapter ready"))
    return checks


def run_preflight(
    repo_root: Path,
    *,
    label: str = "kob mentor",
    listing_fn: ListingFn = list_provider_models,
    embedder: Embedder | None = None,
) -> PreflightReport:
    """Every check for the scaffold at `repo_root`: one listing call, and one embedding probe
    when semantic retrieval is configured."""
    checks: list[Check] = [_workspace_check(repo_root)]
    runtime, listing = _runtime_check(listing_fn)
    checks.append(runtime)
    if listing is not None:
        checks.append(_model_check(listing))
    try:
        profile = load_profile(repo_root)
    except ModelSetupError as exc:
        checks.append(
            Check(
                "profile",
                WARN,
                f"model-setup.json is invalid: {exc}",
                "fix .kaidf/model-setup.json or remove it; the mentor ignores it meanwhile",
            )
        )
        profile = None
    else:
        if profile is None:
            checks.append(
                Check("profile", OK, "no model-setup profile; the model answers without it")
            )
        else:
            checks.append(Check("profile", OK, f"profile {profile['name']} ({profile['mood']})"))
            checks.extend(_profile_checks(profile, repo_root, listing, embedder))
    return PreflightReport(label=label, checks=tuple(checks))


def fix_command(report: PreflightReport) -> tuple[str, ...] | None:
    """The argv that repairs the first missing item, or None. Only `ollama pull` is ever offered,
    and only when the Ollama CLI is on PATH. It runs as an argument list, never through a shell.
    """
    for check in report.missing:
        if check.fix and shutil.which(check.fix[0]):
            return check.fix
    return None


def is_interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def gate(
    repo_root: Path,
    *,
    label: str,
    interactive: bool | None = None,
    listing_fn: ListingFn = list_provider_models,
    err: TextIO | None = None,
) -> bool:
    """Run the preflight before a command that depends on the model. True means go ahead.

    Nothing is printed when everything is ready. Missing items are printed with their actions.
    Outside a terminal the command continues, so scripts and CI are not stopped; in a terminal
    the operator is asked before a missing item is ignored.
    """
    out = err or sys.stderr
    report = run_preflight(repo_root, label=label, listing_fn=listing_fn)
    if report.ready and not report.warnings:
        return True
    print(report.render(), file=out)
    if report.ready:
        return True
    if interactive is None:
        interactive = is_interactive()
    if not interactive:
        print(
            "Continuing: this is not a terminal, so the missing items do not stop the command.",
            file=out,
        )
        return True
    try:
        answer = input("Continue anyway? [y/N] ")
    except (EOFError, KeyboardInterrupt):
        print(file=out)
        return False
    return answer.strip().lower() in {"y", "yes"}
