"""Per-command help for `kob`: what each command does, its flags and worked examples.

Every built-in command gets a description and an examples epilog, shown by `kob <command> -h`.
`kob help` lists the commands, and `kob help <command>` prints the same page as `-h`.
"""

from __future__ import annotations

import argparse
import difflib
import sys
from dataclasses import dataclass

from ..i18n import _


@dataclass(frozen=True)
class Example:
    command: str
    note: str


@dataclass(frozen=True)
class CommandDoc:
    description: str
    examples: tuple[Example, ...]


# Keys are command paths: "audit", or "ext list" for a nested subcommand.
COMMAND_DOCS: dict[str, CommandDoc] = {
    "init": CommandDoc(
        description=(
            "Create the .kaidf/ directory in the project. It holds the K-AIDF scaffold: "
            "the README, docs/, policy/, specs/, data/manifests/ and the mentor state. "
            "The project is the current directory, or the one given with --project. "
            "An existing .kaidf/ is never overwritten unless --force is given."
        ),
        examples=(
            Example("kob init", "Create .kaidf/ in the current directory."),
            Example("kob init --force", "Recreate .kaidf/ from scratch, replacing it."),
            Example("kob --project ~/work/acme init", "Initialize another project folder."),
        ),
    ),
    "status": CommandDoc(
        description=(
            "Print where kob sees the project and its K-AIDF runtime: the project root, the "
            "repository root, whether .kaidf/ exists, how many packs are installed and how many "
            "mentor steps are recorded. Read-only."
        ),
        examples=(
            Example("kob status", "Show the status of the current project."),
            Example(
                "kob --repo ~/src/K-AIDF status",
                "Use a K-AIDF repository override as the runtime root.",
            ),
        ),
    ),
    "audit": CommandDoc(
        description=(
            "Score a K-AIDF repository against the KAIDF-AMM audit matrix. The audit reads the "
            "files and never writes or executes anything. Each failed check costs points and "
            "carries a severity: critical, high, medium or low (most to least severe).\n\n"
            "--severity LEVEL   show only the findings at LEVEL or above. The score does not "
            "change. --json always lists every check.\n"
            "--json             print the full result as JSON (schema for CI and dashboards).\n"
            "--fail-under N     exit with code 1 when the score is below N (0-100).\n"
            "--fail-on-critical exit with code 1 when any critical finding is present.\n\n"
            "Exit codes: 0 the audit ran and no gate failed; 1 a gate failed; 2 the path is "
            "not a valid directory or the arguments are wrong."
        ),
        examples=(
            Example("kob audit", "Score the current directory and print the report."),
            Example("kob audit ./acme-repo", "Score another repository."),
            Example("kob audit --severity high", "Show only critical and high findings."),
            Example("kob audit --json > audit.json", "Save the full result, with every check."),
            Example("kob audit --fail-under 80", "CI gate: fail when the score drops below 80."),
            Example("kob audit --fail-on-critical", "CI gate: fail on any critical finding."),
        ),
    ),
    "mentor": CommandDoc(
        description=(
            "Continue the persisted mentor workflow of the project. Without an answer, it shows "
            "the pending question; with an answer, it records it and moves to the next step. "
            "The state survives between runs. Requires `kob init` first."
        ),
        examples=(
            Example("kob mentor", "Show the pending mentor question."),
            Example('kob mentor "Two teams share one repository"', "Record an answer and advance."),
            Example("kob mentor --status", "Show progress through the mentor workflow."),
            Example("kob mentor --reset", "Clear the mentor state and start over."),
            Example("kob --model llama3.1:8b mentor", "Use a specific model for this run."),
        ),
    ),
    "shell": CommandDoc(
        description=(
            "Deprecated: scheduled for removal in v0.8.0. Start an interactive shell in which "
            "each line is a kob command without the `kob` prefix. Run those commands directly "
            "instead, for example `kob apps`. Type 'quit' to leave."
        ),
        examples=(
            Example("kob shell", "Open the interactive shell in the current project."),
            Example("kob --model olmo2:13b shell", "Open it with a specific model."),
        ),
    ),
    "ui": CommandDoc(
        description=(
            "Launch the mentor web UI: the Maturity Model phases on one side and the mentor "
            "chat on the other. The server listens on 127.0.0.1 only. The port comes from "
            "--port, else AIDF_UI_PORT, else 8501. Stop it with Ctrl+C. `kob serve` is an "
            "alias for this command."
        ),
        examples=(
            Example("kob ui", "Start the web UI on http://127.0.0.1:8501."),
            Example("kob ui --port 9000", "Start it on another port."),
            Example("AIDF_UI_PORT=9000 kob ui", "Set the default port through the environment."),
            Example("kob serve --model llama3.1:8b", "Same as `kob ui`, with a model override."),
        ),
    ),
    "serve": CommandDoc(
        description=(
            "Alias for `kob ui`: launch the mentor web UI with the same options. See `kob help ui`."
        ),
        examples=(
            Example("kob serve", "Start the web UI on http://127.0.0.1:8501."),
            Example("kob serve --port 9000", "Start it on another port."),
        ),
    ),
    "compile": CommandDoc(
        description=(
            "Run the K-AIDF generator against a spec and write the scaffold to --out. Without a "
            "spec, it uses the generator's default specs/kaidf.default.yaml. Relative paths are "
            "resolved from the directory where you run kob. `kob gen` is an alias for this "
            "command. Existing files in --out are kept unless --force is given."
        ),
        examples=(
            Example("kob compile", "Generate the default scaffold into ./out."),
            Example("kob compile my-spec.yaml --out ./acme", "Generate from your own spec."),
            Example("kob compile --out ./acme --force", "Overwrite files already in ./acme."),
        ),
    ),
    "gen": CommandDoc(
        description=(
            "Alias for `kob compile`: run the K-AIDF generator against a spec and write the "
            "scaffold to --out. See `kob help compile`."
        ),
        examples=(
            Example("kob gen", "Generate the default scaffold into ./out."),
            Example("kob gen my-spec.yaml --out ./acme --force", "Generate and overwrite."),
        ),
    ),
    "ext": CommandDoc(
        description=(
            "Inspect and install extensions. Built-in commands come from the package; user "
            "extensions live in the extensions directory and load on the next kob start.\n\n"
            "Installing an extension uses the top-level flag -x, not a subcommand:\n"
            "  kob -x SOURCE [--sha256 HASH] [--yes]\n"
            "SOURCE is a local .tgz path or an https:// .tgz URL. kob shows a summary (name, "
            "author, version, origin, SHA-256) and asks for confirmation. --sha256 refuses the "
            "archive unless its digest matches. --yes approves without asking; it is required "
            "when there is no terminal to ask on. An extension runs Python code at startup, so "
            "install only archives from authors you trust."
        ),
        examples=(
            Example("kob ext list", "Show every extension, its load state and integrity."),
            Example("kob ext list --json", "Print the same inventory as JSON."),
            Example("kob -x ./my-extension.tgz", "Install a local archive after reviewing it."),
            Example(
                "kob -x https://example.org/ext.tgz --sha256 <hex-digest>",
                "Install a remote archive only if its digest matches.",
            ),
            Example("kob -x https://example.org/ext.tgz --yes", "Install without a prompt."),
        ),
    ),
    "ext list": CommandDoc(
        description=(
            "Print the extension inventory: each built-in and user extension with its version, "
            "author, origin and load state (loaded, failed, disabled or shadowed), its CLI "
            "arguments, handlers, subcommands and prompt interceptors. For user extensions, "
            "integrity is `verified`, `MODIFIED` (with the changed files), `no-record` or "
            "`unreadable`. Read-only."
        ),
        examples=(
            Example("kob ext list", "Show the inventory as text."),
            Example("kob ext list --json", "Show the inventory as JSON (schema_version 1)."),
        ),
    ),
    "appliance": CommandDoc(
        description=(
            "Bootstrap a K-AIDF appliance from a Jupyter notebook: a notebook can create the "
            "workspace on Google Colab, Kaggle or JupyterLab. `template` writes a starter "
            "notebook with install, init and audit cells. `init` reads the settings from the "
            "notebook cell tagged `kaidf-config` and writes .kaidf/appliance.yaml, without "
            "running any other cell. Notebooks with secret-looking keys are refused."
        ),
        examples=(
            Example("kob appliance template kaidf-start.ipynb", "Write the starter notebook."),
            Example(
                "kob appliance init --from-notebook kaidf-start.ipynb",
                "Configure .kaidf/ from the notebook's kaidf-config cell.",
            ),
        ),
    ),
    "appliance init": CommandDoc(
        description=(
            "Create .kaidf/ if it is missing and record the notebook's settings "
            "(project_name, model, audit_fail_under) in .kaidf/appliance.yaml, together with the "
            "notebook name, title and SHA-256. An existing .kaidf/ is kept unless --force is given."
        ),
        examples=(
            Example(
                "kob appliance init --from-notebook kaidf-start.ipynb",
                "Configure the project from the notebook.",
            ),
            Example(
                "kob appliance init --from-notebook kaidf-start.ipynb --force",
                "Recreate .kaidf/ from scratch first.",
            ),
        ),
    ),
    "appliance template": CommandDoc(
        description=(
            "Write a starter notebook for Google Colab, Kaggle and JupyterLab, with install, "
            "init and audit cells and a kaidf-config cell to edit. Refuses to overwrite FILE "
            "unless --force is given."
        ),
        examples=(
            Example("kob appliance template kaidf-start.ipynb", "Write the starter notebook."),
            Example("kob appliance template kaidf-start.ipynb --force", "Overwrite an old one."),
        ),
    ),
    "help": CommandDoc(
        description=(
            "Show the command list, or the full help of one command. `kob help <command>` "
            "prints the same page as `kob <command> -h`; nested commands take several words, "
            "as in `kob help ext list`."
        ),
        examples=(
            Example("kob help", "List the commands with a one-line summary each."),
            Example("kob help audit", "Full help for `kob audit`."),
            Example("kob help ext list", "Full help for a nested subcommand."),
        ),
    ),
    "scan": CommandDoc(
        description=(
            "Bootstrap a project from the files it already has. It reads the project tree (git's "
            "view, so .gitignore applies), detects languages, manifests, CI and apps, and chunks "
            "the Markdown and code. It drafts the discovery and design documents, builds a RAG "
            "corpus and a synthetic QLoRA dataset under .kaidf/, and points model-setup.json at "
            "them. A credential in any file stops the scan, and only the kind is reported. "
            "Nothing is written without confirmation."
        ),
        examples=(
            Example("kob scan --dry-run", "Show what would be written; write nothing."),
            Example("kob scan --json", "Print the plan as JSON; write nothing."),
            Example("kob scan --yes", "Write the drafts, corpus and dataset without asking."),
        ),
    ),
    "review": CommandDoc(
        description=(
            "Ask the active model to revise one project document, following your instruction. "
            "It shows the change as a unified diff. Nothing is written until you confirm; "
            "declining leaves the file untouched. The path must stay inside the project. Every "
            "applied edit is logged in .kaidf/action-log.jsonl with the model used. Works with "
            "local providers, so the document does not leave the machine."
        ),
        examples=(
            Example(
                "kob review docs/01-basics/scope.md 'tighten the scope section'",
                "Propose a revision, show the diff, and ask before writing.",
            ),
            Example(
                "kob review docs/01-basics/scope.md 'fix typos' --yes",
                "Write the revision without asking (same rule as kob scan --yes).",
            ),
        ),
    ),
    "menu": CommandDoc(
        description=(
            "A numbered menu over the everyday commands: status, mentor, models, scan and audit. "
            "Choose by number or name. Scan still asks before it writes. Without a terminal it "
            "only lists the choices and exits, so it is safe in scripts and CI."
        ),
        examples=(
            Example("kob menu", "Open the menu in a terminal."),
            Example("kob menu < /dev/null", "Print the choices; no prompt."),
        ),
    ),
    "models": CommandDoc(
        description=(
            "List the models the active inference provider serves, from its /v1/models. The "
            "active model is marked. Uses AIDF_CHAT_PROVIDER, OLLAMA_HOST or OPENAI_BASE_URL and "
            "gives up after a few seconds if the provider does not answer."
        ),
        examples=(
            Example("kob models", "List the provider's models."),
            Example("kob models --json", "Print the list as JSON for a script."),
        ),
    ),
    "preflight": CommandDoc(
        description=(
            "Check what a model run needs before it starts: the scaffold is writable, the local "
            "runtime answers, the model is downloaded, and the model-setup profile (RAG, semantic "
            "index, QLoRA) can run. Each missing item says how to fix it. `kob mentor` and "
            "`kob review` run these checks first. In a terminal they ask before going on past a "
            "missing item; in a script they print the problems and continue. Only --fix downloads "
            "a model, and only after you confirm."
        ),
        examples=(
            Example("kob preflight", "Print the checks and whether the environment is ready."),
            Example("kob preflight --json", "Print the checks as JSON for a script."),
            Example("kob preflight --fix", "Offer to run `ollama pull` for a missing model."),
        ),
    ),
    "packs": CommandDoc(
        description="List the doctrine packs discovered in the repository.",
        examples=(Example("kob packs", "List the packs."),),
    ),
    "docs": CommandDoc(
        description=(
            "List documents filtered by metadata: pack, phase, ethical domain, maturity level, "
            "assessment type or risk type."
        ),
        examples=(Example("kob docs --pack core", "List the documents of one pack."),),
    ),
    "find": CommandDoc(
        description="Find documents by a simple text match.",
        examples=(Example("kob find governance", "Find documents that mention governance."),),
    ),
    "open": CommandDoc(
        description="Print a document by id or path.",
        examples=(Example("kob open docs/README.md", "Print one document."),),
    ),
    "chat": CommandDoc(
        description="Send one prompt to the configured chat controller and print the reply.",
        examples=(Example('kob chat "what is a contract?"', "Ask a general question."),),
    ),
    "apps": CommandDoc(
        description="List the persistent instant apps in .kaidf/apps.",
        examples=(Example("kob apps", "List the apps of this project."),),
    ),
    "app-create": CommandDoc(
        description="Create an instant app scaffold, persistent under .kaidf/apps or ephemeral.",
        examples=(Example("kob app-create demo --kind web", "Create a web app named demo."),),
    ),
    "app-open": CommandDoc(
        description="Print an instant app's metadata by id or path.",
        examples=(Example("kob app-open demo", "Show the demo app."),),
    ),
    "app-run": CommandDoc(
        description="Start a background runtime for a web instant app.",
        examples=(Example("kob app-run demo --port 8123", "Run demo on port 8123."),),
    ),
    "app-runtime": CommandDoc(
        description="Show the stored runtime state of an instant app.",
        examples=(Example("kob app-runtime demo", "Show whether demo is running."),),
    ),
    "app-stop": CommandDoc(
        description="Stop the background runtime of an instant app.",
        examples=(Example("kob app-stop demo", "Stop demo."),),
    ),
    "contracts": CommandDoc(
        description="List the basic contracts generated under .kaidf/contracts.",
        examples=(Example("kob contracts", "List the contracts."),),
    ),
    "contract-create": CommandDoc(
        description="Create a mentor-aware basic contract scaffold under .kaidf/contracts.",
        examples=(
            Example(
                'kob contract-create onboarding --brief "..."', "Create a contract from a brief."
            ),
        ),
    ),
    "contract-open": CommandDoc(
        description="Print a contract's metadata by id or path.",
        examples=(Example("kob contract-open onboarding", "Show the onboarding contract."),),
    ),
}

MAIN_EXAMPLES: tuple[Example, ...] = (
    Example("kob", "Open the interactive terminal UI."),
    Example("kob help", "List every command."),
    Example("kob help audit", "Full help for one command."),
    Example("kob audit --fail-under 80", "Score the current repository and gate on the result."),
    Example("kob --project ~/work/acme status", "Run a command against another project."),
)


def command_description(name: str) -> str | None:
    doc = COMMAND_DOCS.get(name)
    return _(doc.description) if doc else None


def command_epilog(name: str) -> str | None:
    doc = COMMAND_DOCS.get(name)
    return _format_examples(doc.examples) if doc else None


def main_epilog() -> str:
    return _format_examples(MAIN_EXAMPLES)


def _format_examples(examples: tuple[Example, ...]) -> str:
    width = max(len(example.command) for example in examples)
    lines = [_("examples:")]
    lines += [f"  {example.command.ljust(width)}  {_(example.note)}" for example in examples]
    return "\n".join(lines)


def command_parser(
    subparsers: argparse._SubParsersAction,
    name: str,
    *,
    help: str,
    **kwargs,
) -> argparse.ArgumentParser:
    """Add a built-in subcommand with its description and examples attached."""
    return subparsers.add_parser(
        name.split()[-1],
        help=help,
        description=command_description(name),
        epilog=command_epilog(name),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        **kwargs,
    )


def _subparsers_of(parser: argparse.ArgumentParser) -> argparse._SubParsersAction | None:
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            return action
    return None


def command_overview(parser: argparse.ArgumentParser) -> str:
    """The one-line-per-command listing printed by `kob help`."""
    action = _subparsers_of(parser)
    lines = [_("kob commands (run `kob help <command>` for details):")]
    if action is None:
        return "\n".join(lines)
    # argparse keeps each subcommand's help line here; there is no public accessor for it.
    summaries = {choice.dest: choice.help or "" for choice in action._choices_actions}
    width = max((len(name) for name in action.choices), default=0)
    for name in action.choices:
        lines.append(f"  {name.ljust(width)}  {summaries.get(name, '')}")
    return "\n".join(lines)


def run_help(parser: argparse.ArgumentParser, topic: list[str]) -> int:
    """Implements `kob help [command ...]`. Returns the process exit code."""
    if not topic:
        print(command_overview(parser))
        return 0
    target = parser
    walked: list[str] = []
    for word in topic:
        action = _subparsers_of(target)
        choices = list(action.choices) if action is not None else []
        if word not in choices:
            where = f"kob {' '.join(walked)}".strip()
            print(_unknown_command_message(word, where, choices), file=sys.stderr)
            return 2
        target = action.choices[word]
        walked.append(word)
    print(target.format_help(), end="")
    return 0


def _unknown_command_message(word: str, where: str, choices: list[str]) -> str:
    message = _("kob help: unknown command '{word}' for '{where}'.").format(word=word, where=where)
    if not choices:
        return message + " " + _("It takes no subcommands.")
    suggestion = difflib.get_close_matches(word, choices, n=1)
    if suggestion:
        message += " " + _("Did you mean '{name}'?").format(name=suggestion[0])
    return message + " " + _("Available: {names}.").format(names=", ".join(choices))
