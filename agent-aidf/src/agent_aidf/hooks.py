"""Deterministic Git enforcement hooks for K-AIDF repositories (``kob hooks``).

``install`` writes a small POSIX shell hook into the repository's hooks directory. The hook runs
this module with the same Python interpreter that installed it, so the check does not depend on
what is on PATH at commit time.

What each stage checks:

pre-commit (always installed)
    - contract: when ``.kaidf/`` exists, its scaffold check must pass;
    - secrets: the lines this commit adds (``git diff --cached``) must not contain a credential,
      and no environment file (``.env``) may be staged.
    The check is on the staged content, so the commit that fixes a problem is not blocked by the
    problem itself.

pre-push (opt-in, ``--pre-push``)
    - contract, as above;
    - the audit gate: ``kob audit --fail-on-critical`` must have no critical finding. The audit
      reads the working tree, which is what a push shares, so this stage is where it belongs.

Limits. ``git commit --no-verify`` skips every client-side hook; that is Git's own escape hatch
and this module does not try to defeat it. Hooks are a local guard, not a server-side control.
"""

from __future__ import annotations

import argparse
import shlex
import subprocess
import sys
from pathlib import Path

from .audit import failed_checks, find_credentials, has_critical_findings, run_audit

MANAGED_MARKER = "# kob-managed-hook"
HOOK_VERSION = 1
BACKUP_SUFFIX = ".kob-backup"
PRE_COMMIT = "pre-commit"
PRE_PUSH = "pre-push"
STAGES = (PRE_COMMIT, PRE_PUSH)
_ENV_FILE_NAMES = {".env.example", ".env.sample"}


class HookError(RuntimeError):
    """A hook command cannot proceed. The message says what to do."""


def _git(cwd: Path, *args: str) -> str:
    try:
        completed = subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True, check=False
        )
    except OSError as exc:
        raise HookError(f"git is not available: {exc}") from exc
    if completed.returncode != 0:
        raise HookError(f"git {' '.join(args)} failed: {completed.stderr.strip()}")
    return completed.stdout


def repo_root(path: str | Path) -> Path:
    """The top of the Git work tree that contains ``path``."""
    target = Path(path).expanduser().resolve()
    if not target.is_dir():
        raise HookError(f"{target} is not a directory")
    try:
        top = _git(target, "rev-parse", "--show-toplevel").strip()
    except HookError as exc:
        raise HookError(f"{target} is not inside a Git repository") from exc
    return Path(top)


def hooks_dir(root: Path) -> Path:
    """The hooks directory Git will use. Honours core.hooksPath."""
    raw = _git(root, "rev-parse", "--git-path", "hooks").strip()
    path = Path(raw)
    return path if path.is_absolute() else root / path


def _script(stage: str) -> str:
    python = shlex.quote(sys.executable)
    return (
        "#!/bin/sh\n"
        f"{MANAGED_MARKER} v{HOOK_VERSION} stage={stage}: K-AIDF deterministic checks. "
        "Remove with `kob hooks uninstall`.\n"
        f'exec {python} -m agent_aidf.hooks run {stage} "$@"\n'
    )


def _is_managed(path: Path) -> bool:
    if not path.is_file():
        return False
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        head = [handle.readline() for _ in range(3)]
    return any(line.startswith(MANAGED_MARKER) for line in head)


def install(path: str | Path, *, pre_push: bool = False, force: bool = False) -> list[str]:
    """Install the hooks. A hook kob did not write is refused unless ``force`` keeps it aside.

    Every target is checked before anything is written, so a refusal changes nothing.
    """
    root = repo_root(path)
    directory = hooks_dir(root)
    stages = [PRE_COMMIT] + ([PRE_PUSH] if pre_push else [])
    plan: list[tuple[str, Path, Path | None]] = []
    for stage in stages:
        target = directory / stage
        backup = directory / (stage + BACKUP_SUFFIX)
        if not target.exists() and not target.is_symlink():
            plan.append((stage, target, None))
        elif _is_managed(target):
            plan.append((stage, target, None))
        elif not force:
            raise HookError(
                f"{target} exists and was not installed by kob. Rerun with --force to keep it "
                f"as {backup.name} and install the kob hook."
            )
        elif backup.exists() or backup.is_symlink():
            raise HookError(f"{backup} already exists; move it aside before installing")
        else:
            plan.append((stage, target, backup))

    directory.mkdir(parents=True, exist_ok=True)
    messages = []
    for stage, target, backup in plan:
        if backup is not None:
            target.rename(backup)
            messages.append(f"kept the existing {stage} hook as {backup.name}")
        target.write_text(_script(stage), encoding="utf-8")
        target.chmod(0o755)
        messages.append(f"installed {stage}")
    return messages


def uninstall(path: str | Path) -> list[str]:
    """Remove the kob hooks and restore any hook that install moved aside. Foreign hooks stay."""
    root = repo_root(path)
    directory = hooks_dir(root)
    messages = []
    for stage in STAGES:
        target = directory / stage
        backup = directory / (stage + BACKUP_SUFFIX)
        if _is_managed(target):
            target.unlink()
            messages.append(f"removed {stage}")
            if backup.exists():
                backup.rename(target)
                messages.append(f"restored the previous {stage} hook from {backup.name}")
        elif target.exists():
            messages.append(f"left {stage} alone: it was not installed by kob")
    return messages


def status(path: str | Path) -> dict[str, str]:
    """For each stage: ``kob-managed``, ``foreign`` or ``absent``."""
    root = repo_root(path)
    directory = hooks_dir(root)
    result = {}
    for stage in STAGES:
        target = directory / stage
        if _is_managed(target):
            result[stage] = "kob-managed"
        elif target.exists():
            result[stage] = "foreign"
        else:
            result[stage] = "absent"
    return result


def _staged_added_lines(root: Path) -> dict[str, str]:
    """The added lines of the staged diff, grouped by file."""
    diff = _git(root, "diff", "--cached", "-U0", "--no-color", "--diff-filter=ACMR")
    files: dict[str, list[str]] = {}
    current: str | None = None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            name = line[4:]
            current = name[2:] if name.startswith("b/") else None
            if current is not None:
                files.setdefault(current, [])
        elif current is not None and line.startswith("+") and not line.startswith("+++"):
            files[current].append(line[1:])
    return {name: "\n".join(lines) for name, lines in files.items()}


def _is_env_file(name: str) -> bool:
    base = Path(name).name
    return (base == ".env" or base.startswith(".env.")) and base not in _ENV_FILE_NAMES


def run_checks(path: str | Path, stage: str) -> list[str]:
    """The problems that block ``stage``. An empty list means the stage may proceed."""
    if stage not in STAGES:
        raise ValueError(f"unknown hook stage: {stage!r}")
    root = repo_root(path)
    problems: list[str] = []
    has_scaffold = (root / ".kaidf").is_dir()
    result = run_audit(root) if has_scaffold or stage == PRE_PUSH else None

    if has_scaffold and result is not None:
        for _, check in failed_checks(result):
            if check.id == "kaidf-scaffold":
                problems.append(f"contract: {check.detail}")

    if stage == PRE_COMMIT:
        staged = _git(root, "diff", "--cached", "--name-only", "--diff-filter=ACMR")
        for name in staged.splitlines():
            if _is_env_file(name):
                problems.append(f"{name}: environment file is staged")
        for name, text in _staged_added_lines(root).items():
            for label in find_credentials(text):
                problems.append(f"{name}: {label} added in this commit")
    else:
        if result is not None and has_critical_findings(result):
            for _, check in failed_checks(result, "critical"):
                problems.append(f"audit: {check.title}: {check.detail}")
    return problems


def main(argv: list[str] | None = None) -> int:
    """Entry point the installed hook calls: ``python -m agent_aidf.hooks run <stage>``."""
    parser = argparse.ArgumentParser(prog="agent_aidf.hooks")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run")
    run.add_argument("stage", choices=STAGES)
    run.add_argument("--path", default=".")
    args = parser.parse_args(argv)
    try:
        problems = run_checks(args.path, args.stage)
    except (HookError, ValueError, OSError) as exc:
        # Fail closed: a check that cannot run must not wave the commit through.
        print(f"kob hooks: {args.stage} blocked, the checks could not run: {exc}", file=sys.stderr)
        return 1
    if not problems:
        return 0
    print(f"kob hooks: {args.stage} blocked by K-AIDF checks:", file=sys.stderr)
    for problem in problems:
        print(f"  - {problem}", file=sys.stderr)
    print("Fix the problems above, or bypass once with `git ... --no-verify`.", file=sys.stderr)
    return 1


if __name__ == "__main__":  # pragma: no cover - exercised through the installed hook
    sys.exit(main(sys.argv[1:]))
