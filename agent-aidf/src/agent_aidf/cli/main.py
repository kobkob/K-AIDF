from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import random
import socket
import subprocess
import sys
import time
from functools import partial
from importlib import metadata
from pathlib import Path

import pyperclip
from rich.console import Console
from rich.markup import escape
from rich.text import Text
from textual.app import App, ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import Input, Static
from werkzeug.serving import BaseWSGIServer

from .. import __version__
from .. import webui as webui_module
from ..appliance import ApplianceError, apply_notebook, write_template
from ..audit import (
    SEVERITY_ORDER,
    crypto_policy_report,
    has_critical_findings,
    print_audit_report,
    run_audit,
)
from ..board_pack import export_board_pack
from ..controller import (
    OllamaChatController,
    apply_model_override,
    build_controller,
    explicit_local_model,
)
from ..crypto_agility import CRYPTO_POLICIES, seal_record
from ..extensions.extension_loader import active_registry, inventory, render_inventory_text
from ..generator_bridge import (
    GeneratorError,
    GeneratorUnavailableError,
    default_spec_path,
    generate_repo,
)
from ..i18n import _
from ..maturity import phase_progress, phase_snapshot
from ..mentor import (
    continue_mentor_workflow,
    mentor_status_text,
    mentor_transcript_data,
    mentor_transcript_text,
    reset_mentor_state,
)
from ..model_setup import status_summary as model_setup_status
from ..pdf_report import render_pdf
from ..ports import parse_tcp_port, tcp_port_argument
from ..preflight import fix_command, gate, is_interactive, run_preflight
from ..project import (
    KAIDF_DIRNAME,
    MentorNotInitializedError,
    ProjectAlreadyInitializedError,
    ProjectStatus,
    init_project_repo,
    project_repo_root,
    read_project_status,
    resolve_mentor_repo_root,
    resolve_project_root,
    resolve_runtime_repo_root,
)
from ..provider_models import ModelsUnavailableError, list_provider_models
from ..scorecard import build_scorecard, render_scorecard_markdown, scorecard_pdf_lines
from ..shell import run_shell
from ..terminal_output import (
    active_model,
    extension_summary,
    plain_status_lines,
    render_mentor_turn,
    render_status,
    status_payload,
    use_rich,
)
from ..tools import enable_yolo, is_yolo_enabled
from ..webui import WebUIYoloRefused, run_webui, yolo_refusal_message
from ..workspace_commands import (
    WORKSPACE_COMMANDS,
    add_workspace_subcommands,
    dispatch_workspace_command,
)
from ..workspace_env import load_workspace_env
from .help import command_parser, main_epilog, run_help

PACKAGE_DISTRIBUTION = "agent-aidf"
DEFAULT_LOCAL_MODEL = "OLMo 3.1 local"
DEFAULT_UI_PORT = 8501
MAX_LOG_LINES = 400

# Source: top-level README.md "## Logo" section.
LOGO = (
    " ▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄▄\n"
    " █  ▄▄▄    ▄▄▄  █\n"
    " █  █ █    █ █  █\n"
    " █  ▀▀▀    ▀▀▀  █\n"
    " █              █\n"
    " █   █▀▀▀▀▀▀█   █\n"
    " █   ▀▀▀▀▀▀▀▀   █\n"
    " ▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀▀"
)

YOLO_WARNING_TEXT = (
    "YOLO MODE ACTIVE: confirmations for file writes are DISABLED. kob can overwrite files in "
    "the project without asking first. Shell commands still ask for confirmation. This can "
    "modify or delete data in the project with no confirmation step. Use only if you understand "
    "and accept that risk."
)

# (command, description) pairs, kept alphabetical by command name.
# /shell, /compile, and /gen are deliberately NOT here: they're CLI-only subcommands
# (`kob shell`, `kob compile`, `kob gen`), not TUI slash-commands. The kob agent itself can
# still reach shell/generator access through a confirmed run_shell tool action (see tools.py).
COMMAND_HELP = (
    ("/copy", lambda: _("Copy the last reply to your system clipboard.")),
    ("/copy-all", lambda: _("Copy the whole visible canvas transcript to your system clipboard.")),
    ("/exit", lambda: _("Stop the web UI if running, then quit kob.")),
    ("/init", lambda: _("Create the local .kaidf/ directory using the default pattern.")),
    ("/mentor", lambda: _("Show the pending mentor question, or record an answer.")),
    ("/serve", lambda: _("Alias for /ui.")),
    ("/status", lambda: _("Show the status of the 5 K-AIDF delivery phases.")),
    (
        "/ui",
        lambda: _("Launch the mentor web UI (Maturity Model phases + mentor chat)."),
    ),
)

# Spinner verbs shown while waiting on the LLM, picked at random per request so the
# wait has a bit of personality instead of a static "Thinking..." label.
SPINNER_VERBS = (
    "Deliberating",
    "Marinating",
    "Incubating",
    "Unscrambling",
    "Weaving",
    "Calibrating",
    "Churning",
    "Concocting",
    "Noodling",
    "Faffing",
)


def package_version() -> str:
    try:
        return metadata.version(PACKAGE_DISTRIBUTION)
    except metadata.PackageNotFoundError:
        return _("unknown")


def active_model_label() -> str:
    """The model actually driving chat, /mentor, and /shell.

    Resolved the same way build_controller() does.
    """
    controller = build_controller()
    if isinstance(controller, OllamaChatController):
        # Show the friendly local label until `make workspace-up` has picked and
        # pulled a real tag (AIDF_MODEL) — once it has, reflect that exact model.
        return explicit_local_model() or DEFAULT_LOCAL_MODEL
    return getattr(controller, "model", None) or DEFAULT_LOCAL_MODEL


def _tcp_port_is_free(port: int, host: str = "127.0.0.1") -> bool:
    """True when the web UI could bind host:port now. Mirrors the server's SO_REUSEADDR setting."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind((host, port))
        except OSError:
            return False
    return True


def ui_port() -> int:
    raw = os.environ.get("AIDF_UI_PORT")
    if raw is None or not raw.strip():
        return DEFAULT_UI_PORT
    try:
        return parse_tcp_port(raw)
    except ValueError as exc:
        print(f"Ignoring AIDF_UI_PORT: {exc} Using {DEFAULT_UI_PORT}.", file=sys.stderr)
        return DEFAULT_UI_PORT


def _run_compile_backend(spec: str | None, out: str, force: bool) -> int:
    """Generate a repository from a spec, in-process. Returns the exit code."""
    try:
        spec_path = Path(spec).expanduser().resolve() if spec else default_spec_path()
        generate_repo(spec_path, Path(out).expanduser().resolve(), force=force)
    except (GeneratorError, GeneratorUnavailableError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


class KobAgentApp(App):
    """Interactive Textual TUI for the kob agent."""

    CSS = """
    Screen {
        background: #0D0705;
    }
    #header-box {
        border: solid #50FA7B;
        height: auto;
        color: #F8F8F2;
    }
    #info-pane {
        width: 1fr;
        height: auto;
        padding: 1;
    }
    #logo-row {
        height: auto;
    }
    #logo {
        width: auto;
        color: #50FA7B;
        padding-right: 2;
    }
    #model-label {
        color: #F8F8F2;
        padding-top: 1;
    }
    #directory-line {
        color: #F8F8F2;
        padding-top: 1;
    }
    #commands-pane {
        width: 1fr;
        height: auto;
        padding: 1;
        border-left: solid #50FA7B;
        color: #F8F8F2;
    }
    .canvas-box {
        border: solid #50FA7B;
        height: 1fr;
    }
    #canvas-status {
        height: 1;
        padding: 0 1;
        color: #FFB86C;
        text-style: bold;
    }
    #canvas-scroll {
        height: 1fr;
        background: #000000;
    }
    #canvas {
        padding: 0 1;
        color: #F8F8F2;
        background: #000000;
    }
    .footer-box {
        border: solid #50FA7B;
        height: 5;
        padding: 0 1;
        color: #FF5555;
    }
    #llm-status {
        height: 1;
        color: #8BE9FD;
        text-style: italic;
    }
    #yolo-banner {
        height: auto;
        padding: 0 1;
        background: #FF5555;
        color: #000000;
        text-style: bold;
        display: none;
    }
    #yolo-banner.visible {
        display: block;
    }
    Input {
        background: #111;
        color: #50FA7B;
        border: none;
        height: 1;
    }
    """

    def __init__(
        self,
        project_dir: str | None = None,
        repo_override: str | None = None,
        yolo: bool = False,
    ):
        super().__init__()
        self.project_dir = project_dir
        self.repo_override = repo_override
        self.yolo = yolo
        self.project_root = resolve_project_root(project_dir)
        self.repo_root = resolve_runtime_repo_root(self.project_root, repo_override)
        self._web_server: BaseWSGIServer | None = None
        self._web_url: str | None = None
        self._log_lines: list[str] = []
        self._chat_controller = build_controller()
        self._status_timer = None
        self._status_verb = ""
        self._status_start = 0.0
        self._last_reply: str | None = None

    def compose(self) -> ComposeResult:
        with Horizontal(id="header-box"):
            with Vertical(id="info-pane"):
                with Horizontal(id="logo-row"):
                    yield Static(LOGO, id="logo")
                    yield Static("", id="model-label")
                yield Static("", id="directory-line")
            with Vertical(id="commands-pane"):
                yield Static(self._commands_text(), id="commands-list")

        yield Static("", id="yolo-banner")

        with Vertical(classes="canvas-box"):
            yield Static("", id="canvas-status")
            with VerticalScroll(id="canvas-scroll"):
                yield Static(self._canvas_placeholder_text(), id="canvas")

        with Vertical(classes="footer-box"):
            yield Static("", id="llm-status")
            yield Input(placeholder=_("Type a command here (e.g. /status)..."), id="prompt")
            yield Static("", id="status-line")

    def on_mount(self) -> None:
        self.query_one("#header-box").border_title = self._header_title_text()
        model_line = _("Model: {model}").format(model=active_model_label())
        self.query_one("#model-label").update(model_line)
        directory_line = _("Current directory:\n{path}").format(path=Path.cwd())
        self.query_one("#directory-line").update(directory_line)
        if self.yolo:
            banner = self.query_one("#yolo-banner", Static)
            banner.update(f"⚠ {YOLO_WARNING_TEXT}")
            banner.add_class("visible")
        self.query_one("#prompt").focus()
        self._refresh_status_panels()

    def on_unmount(self) -> None:
        # Guarantee the background web server dies with the app, however it quits
        # (typed /exit, Ctrl+C, Ctrl+Q, or the terminal window closing).
        self._stop_webui()

    def _header_title_text(self) -> str:
        return _("Kob agent {version} - model {model}").format(
            version=package_version(), model=active_model_label()
        )

    def _commands_text(self) -> str:
        lines = [_("Welcome!"), _("Commands:")]
        for name, describe in COMMAND_HELP:
            lines.append(f" {name:<10}{describe()}")
        lines.append("")
        lines.append(_("Anything else you type is sent to the active model as a chat prompt."))
        return "\n".join(lines)

    def _canvas_placeholder_text(self) -> str:
        return _(
            "Run a command above by typing it into the prompt below.\n"
            "Example: [italic green]/status[/italic green] or [italic green]/init[/italic green]\n"
            "Or just type a message to chat with the active model."
        )

    def _canvas_status_text(self, status: ProjectStatus) -> str:
        current, total = phase_progress(status)
        return _("Current Status - K-AIDF Phase {current}/{total}").format(
            current=current, total=total
        )

    def _footer_status_text(self, status: ProjectStatus) -> str:
        current, total = phase_progress(status)
        if not status.has_kaidf:
            return _("status: Phase 0. Use /init to begin your work")
        if current == 0:
            return _("status: Phase 0/{total}. Use /mentor to begin your work").format(total=total)
        if status.mentor_pending_category:
            return _("status: Phase {current}/{total}. Pending category: {category}").format(
                current=current, total=total, category=status.mentor_pending_category
            )
        return _("status: Phase {current}/{total}.").format(current=current, total=total)

    def _refresh_status_panels(self) -> None:
        status = read_project_status(self.project_root, self.repo_root)
        self.query_one("#canvas-status").update(self._canvas_status_text(status))
        self.query_one("#status-line").update(self._footer_status_text(status))

    def _log(self, text: str) -> None:
        """Append a block of output to the scrolling canvas. Must run on the Textual thread."""
        if not text:
            return
        self._log_lines.append(text)
        del self._log_lines[:-MAX_LOG_LINES]
        self.query_one("#canvas", Static).update("\n".join(self._log_lines))
        self.query_one("#canvas-scroll", VerticalScroll).scroll_end(animate=False)

    def _copy_to_clipboard(self, text: str, label: str) -> str:
        """Copy text to the system clipboard, trying two independent mechanisms so this
        works both locally and over SSH.

        pyperclip talks to the OS clipboard directly (xclip/xsel/wl-copy on Linux, pbcopy on
        macOS, the Win32 API on Windows) - the most reliable path for a local session, but it
        requires one of those backends to be installed and DISPLAY/WAYLAND_DISPLAY set on
        Linux. Textual's copy_to_clipboard() writes an OSC52 terminal escape sequence instead -
        no local backend needed and it works over SSH, but only if the terminal emulator (and
        any tmux/screen in between) actually supports and forwards OSC52. Neither can reliably
        detect success on its own, so we always try pyperclip first (and report if it failed)
        then fire the OSC52 attempt regardless - between the two, one usually lands.
        """
        pyperclip_error: str | None = None
        try:
            pyperclip.copy(text)
        except Exception as exc:  # noqa: BLE001 - pyperclip raises different types per platform
            pyperclip_error = str(exc)
        self.copy_to_clipboard(text)
        if pyperclip_error is None:
            return _("Copied {label} to your clipboard.").format(label=label)
        return _(
            "Copied {label} via your terminal's clipboard escape sequence (if your terminal "
            "supports it) - direct clipboard access failed: {error}"
        ).format(label=label, error=pyperclip_error)

    def _log_from_thread(self, text: str) -> None:
        """log_sink for run_webui(): called from the web server's background thread."""
        self.call_from_thread(self._log, text)

    def _set_web_server(self, server: BaseWSGIServer) -> None:
        self._web_server = server

    def _start_status_timer(self, verb: str) -> None:
        """Must run on the Textual thread - call via call_from_thread() from a worker."""
        self._status_verb = verb
        self._status_start = time.monotonic()
        self._render_status_line(0.0)
        self._status_timer = self.set_interval(1.0, self._tick_status)

    def _tick_status(self) -> None:
        self._render_status_line(time.monotonic() - self._status_start)

    def _render_status_line(self, elapsed: float) -> None:
        self.query_one("#llm-status", Static).update(
            _("{verb}... {elapsed}s").format(verb=self._status_verb, elapsed=int(elapsed))
        )

    def _stop_status_timer(self, elapsed: float, usage: dict | None) -> None:
        """Must run on the Textual thread - call via call_from_thread() from a worker."""
        if self._status_timer is not None:
            self._status_timer.stop()
            self._status_timer = None
        tokens = None
        if usage:
            tokens = (
                usage.get("completion_tokens")
                or usage.get("output_tokens")
                or usage.get("total_tokens")
            )
        if tokens:
            text = _("Replied in {elapsed:.1f}s ({tokens} tokens)").format(
                elapsed=elapsed, tokens=tokens
            )
        else:
            text = _("Replied in {elapsed:.1f}s").format(elapsed=elapsed)
        self.query_one("#llm-status", Static).update(text)

    def _run_chat_worker(self, prompt: str) -> None:
        # ChatController.chat() should never raise (see controller.py), but this worker
        # runs on a background thread where an uncaught exception crashes the whole TUI
        # instead of just failing the one exchange - so treat that as a hard invariant.
        self.call_from_thread(self._start_status_timer, random.choice(SPINNER_VERBS))
        start = time.monotonic()
        try:
            reply = self._chat_controller.chat(prompt, self.repo_root)
        except Exception as exc:  # noqa: BLE001 - last-resort guard, see comment above
            reply = _("Chat failed unexpectedly: {error}").format(error=exc)
        usage = getattr(self._chat_controller, "last_usage", None)
        self._last_reply = reply
        self.call_from_thread(self._stop_status_timer, time.monotonic() - start, usage)
        self.call_from_thread(self._log, reply)

    def _run_mentor_worker(self, mentor_repo_root: Path, answer: str | None) -> None:
        # continue_mentor_workflow() calls the same LLM controller as chat, so it can take
        # just as long - running it on the main thread used to freeze the whole TUI for the
        # duration of the call.
        self.call_from_thread(self._start_status_timer, random.choice(SPINNER_VERBS))
        start = time.monotonic()
        try:
            turn = continue_mentor_workflow(mentor_repo_root, answer=answer)
            message = f"\n{turn.message}"
            usage = turn.token_usage
            self._last_reply = turn.message
        except Exception as exc:  # noqa: BLE001 - keep the TUI alive on unexpected failures
            message = _("Mentor failed unexpectedly: {error}").format(error=exc)
            usage = None
        self.call_from_thread(self._stop_status_timer, time.monotonic() - start, usage)
        self.call_from_thread(self._log, message)
        self.call_from_thread(self._refresh_status_panels)

    def _run_webui_worker(self, port: int) -> None:
        try:
            run_webui(
                self.project_root,
                self.repo_root,
                port=port,
                log_sink=self._log_from_thread,
                on_server_ready=self._set_web_server,
            )
        except (OSError, RuntimeError) as exc:
            # The port was taken after the probe, or the assets vanished: report it, keep the TUI.
            self.call_from_thread(
                self._log,
                _("The web UI could not start on port {port}: {error}").format(
                    port=port, error=escape(str(exc))
                ),
            )
        finally:
            self._web_server = None
            self._web_url = None
            self.call_from_thread(self._refresh_status_panels)

    def _start_webui(self) -> str:
        if self._web_server is not None:
            return _("Web UI is already running at {url}").format(url=self._web_url)
        # The TUI has no --yolo-web opt-in; under KOB_YOLO, start it with `kob ui --yolo-web`.
        if is_yolo_enabled():
            return yolo_refusal_message()
        if not webui_module.STATIC_DIR.is_dir():
            return _(
                "The web UI assets are missing ({path}). Run `npm run build` in "
                "agent-aidf/webui/ first."
            ).format(path=webui_module.STATIC_DIR)
        port = ui_port()
        if not _tcp_port_is_free(port):
            return _(
                "Port {port} is already in use, so the web UI was not started. Free the port or "
                "set AIDF_UI_PORT to another one."
            ).format(port=port)
        self._web_url = f"http://127.0.0.1:{port}"
        self.run_worker(
            partial(self._run_webui_worker, port),
            thread=True,
            group="webui",
            exit_on_error=False,
        )
        return _("Starting the web UI at {url} ...").format(url=self._web_url)

    def _stop_webui(self) -> str | None:
        if self._web_server is None:
            return None
        self._web_server.shutdown()
        self._web_server = None
        self._web_url = None
        return _("Web UI stopped.")

    async def on_input_submitted(self, event: Input.Submitted) -> None:
        command_text = event.value.strip()
        self.query_one("#prompt").value = ""

        if not command_text:
            return

        should_exit = False

        output_buffer = io.StringIO()
        with contextlib.redirect_stdout(output_buffer):
            try:
                if command_text == "/init":
                    repo_root = init_project_repo(self.project_root, force=False)
                    name = project_repo_root(self.project_root).name
                    message = _("Running /init via the generator...\nInitialized {name} at {path}")
                    print(message.format(name=name, path=repo_root))
                    self._refresh_status_panels()

                elif command_text == "/status":
                    status = read_project_status(self.project_root, self.repo_root)
                    title = _("Project Status")
                    has_kaidf = _("yes") if status.has_kaidf else _("no")
                    print(f"[bold gold1]{title}[/bold gold1]")
                    print(f" project_root: {status.project_root}")
                    print(f" repo_root: {status.repo_root}")
                    print(f" has_kaidf: {has_kaidf}")
                    print(f" pack_count: {status.pack_count}")
                    print(f" mentor_step_count: {status.mentor_step_count}")
                    self._refresh_status_panels()

                elif command_text == "/copy":
                    if self._last_reply:
                        print(self._copy_to_clipboard(self._last_reply, _("the last reply")))
                    else:
                        print(_("Nothing to copy yet."))

                elif command_text == "/copy-all":
                    transcript = "\n".join(self._log_lines).strip()
                    if transcript:
                        print(self._copy_to_clipboard(transcript, _("the full canvas transcript")))
                    else:
                        print(_("Nothing to copy yet."))

                elif command_text.startswith("/mentor"):
                    parts = command_text.split(" ", 1)
                    answer = parts[1] if len(parts) > 1 else None
                    if answer:
                        print(_("Processing mentor answer: '{answer}'").format(answer=answer))
                    else:
                        print(_("Showing the pending mentor question..."))
                    mentor_repo_root = resolve_mentor_repo_root(self.project_root)
                    self.run_worker(
                        partial(self._run_mentor_worker, mentor_repo_root, answer),
                        thread=True,
                        group="mentor",
                    )

                elif command_text in ("/ui", "/serve"):
                    print(self._start_webui())

                elif command_text == "/exit":
                    stopped_message = self._stop_webui()
                    if stopped_message:
                        print(stopped_message)
                    print(_("Goodbye!"))
                    should_exit = True

                elif command_text.startswith("/"):
                    unknown_label = _("Unknown command:")
                    print(f"[red]{unknown_label}[/red] {command_text}")
                    commands = ", ".join(name for name, _d in COMMAND_HELP)
                    print(_("Valid commands: {commands}").format(commands=commands))

                else:
                    print(f"[bold cyan]you>[/bold cyan] {command_text}")
                    self.run_worker(
                        partial(self._run_chat_worker, command_text), thread=True, group="chat"
                    )

            except Exception as e:
                error_label = _("Error running command:")
                print(f"[bold red]{error_label}[/bold red] {str(e)}")

        self._log(output_buffer.getvalue())
        if should_exit:
            self.exit()


def _model_argument(value: str) -> str:
    model = value.strip()
    if not model:
        raise argparse.ArgumentTypeError(_("expected a model name, got an empty value"))
    return model


def _model_help() -> str:
    return _(
        "Model for this run: an Ollama tag, or an OpenAI model when AIDF_CHAT_PROVIDER=openai. "
        "Overrides AIDF_MODEL, AIDF_OLLAMA_MODEL and OLLAMA_MODEL."
    )


def _add_model_option(parser: argparse.ArgumentParser) -> None:
    # SUPPRESS keeps a subcommand from resetting a top-level `kob --model X ...` back to None.
    parser.add_argument(
        "--model", type=_model_argument, default=argparse.SUPPRESS, help=_model_help()
    )


def _build_cli_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kob",
        description=_("Run a kob command non-interactively instead of launching the TUI."),
        epilog=main_epilog(),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("-v", "--version", action="version", version=f"kob {__version__}")
    parser.add_argument("--project", default=None, help=_("Path to the creator project."))
    parser.add_argument("--repo", default=None, help=_("Path to a K-AIDF repository override."))
    parser.add_argument("--model", type=_model_argument, default=None, help=_model_help())
    # main() removes --yolo from argv and sets the environment before parsing; the flag is listed
    # here so that --help documents it.
    parser.add_argument(
        "--yolo",
        action="store_true",
        help=_(
            "Apply file writes proposed by the mentor without asking. Shell commands still ask. "
            "The same setting applies when KOB_YOLO is set in the environment."
        ),
    )
    # Not required: `kob --model X` with no subcommand launches the TUI with that model.
    subparsers = parser.add_subparsers(dest="command")

    init_parser = command_parser(
        subparsers, "init", help=_("Create .kaidf/ in the current project.")
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        help=_(
            "Replace an existing .kaidf/ with a freshly generated one. The old directory is kept "
            "as .kaidf.bak-<timestamp>; mentor state, instant apps, contracts and policy are "
            "carried over."
        ),
    )

    status_parser = command_parser(
        subparsers, "status", help=_("Show current project and .kaidf runtime status.")
    )
    status_parser.add_argument(
        "--json",
        action="store_true",
        help=_("Print the status as JSON (phases, KAIDF-AMM scorecard, extensions, model)."),
    )

    mentor_help = _("Continue the persisted mentor workflow.")
    mentor_parser = command_parser(subparsers, "mentor", help=mentor_help)
    mentor_parser.add_argument("answer", nargs="?")
    mentor_parser.add_argument("--status", dest="show_status", action="store_true")
    mentor_parser.add_argument(
        "--transcript",
        action="store_true",
        help=_("List every mentor question asked so far, with its answer, in order."),
    )
    mentor_parser.add_argument(
        "--json",
        action="store_true",
        help=_("With --transcript: print the transcript as JSON instead of text."),
    )
    mentor_parser.add_argument("--reset", action="store_true")
    _add_model_option(mentor_parser)

    shell_parser = command_parser(
        subparsers, "shell", help=_("Start the interactive OLMo-backed shell (deprecated).")
    )
    _add_model_option(shell_parser)

    models_parser = command_parser(
        subparsers,
        "models",
        help=_("List the models the active inference provider serves."),
    )
    models_parser.add_argument(
        "--json",
        action="store_true",
        help=_("Print the provider, the active model and the model list as JSON."),
    )

    preflight_parser = command_parser(
        subparsers,
        "preflight",
        help=_("Check the runtime, the model, the workspace and the profile before a run."),
    )
    preflight_parser.add_argument(
        "--json", action="store_true", help=_("Print the checks as JSON.")
    )
    preflight_parser.add_argument(
        "--fix",
        action="store_true",
        help=_("Offer the repair of the first missing item (ollama pull), after confirmation."),
    )
    preflight_parser.add_argument(
        "--yes", action="store_true", help=_("With --fix: run the repair without asking.")
    )

    command_parser(
        subparsers,
        "menu",
        help=_("Open a numbered menu over status, mentor, models, scan and audit."),
    )

    scan_parser = command_parser(
        subparsers,
        "scan",
        help=_("Bootstrap the project's docs, RAG corpus and QLoRA dataset from its files."),
    )
    scan_parser.add_argument(
        "--dry-run", action="store_true", help=_("Show what would be written; write nothing.")
    )
    scan_parser.add_argument(
        "--json", action="store_true", help=_("Print the scan plan as JSON; write nothing.")
    )
    scan_parser.add_argument(
        "--yes", action="store_true", help=_("Write the outputs without asking first.")
    )

    # Workspace commands (docs, contracts, instant apps, chat) are first-class root subcommands.
    add_workspace_subcommands(
        subparsers,
        add=lambda name, **kwargs: command_parser(subparsers, name, **kwargs),
    )

    audit_parser = command_parser(
        subparsers, "audit", help=_("Score a K-AIDF repository against the KAIDF-AMM audit matrix.")
    )
    audit_parser.add_argument("path", nargs="?", default=".")
    audit_parser.add_argument(
        "--json", action="store_true", help=_("Print the full result as JSON.")
    )
    audit_parser.add_argument(
        "--severity",
        choices=SEVERITY_ORDER,
        help=_("Show only findings at this severity or above. --json always lists every check."),
    )
    audit_parser.add_argument(
        "--fail-under",
        type=_score_argument,
        help=_("Exit with code 1 when the score is below this value (0-100)."),
    )
    audit_parser.add_argument(
        "--fail-on-critical",
        action="store_true",
        help=_("Exit with code 1 when any critical finding is present."),
    )
    audit_parser.add_argument(
        "--format",
        choices=("text", "json", "scorecard", "pdf"),
        help=_(
            "text (default), json, scorecard (the KAIDF-AMM scorecard as JSON, or Markdown with "
            "--markdown), or pdf (an executive PDF; needs --output)."
        ),
    )
    audit_parser.add_argument(
        "--output", metavar="FILE", help=_("Write a scorecard or PDF to FILE instead of stdout.")
    )
    audit_parser.add_argument(
        "--markdown", action="store_true", help=_("With --format scorecard, print Markdown.")
    )
    audit_parser.add_argument(
        "--crypto-policy",
        choices=CRYPTO_POLICIES,
        help=_(
            "Check the integrity records in .kaidf/action-log.jsonl against a crypto policy. "
            "standard: every envelope must verify. hybrid-pqc: every record needs a sha256 + "
            "sha3_256 envelope declaring the ed25519+ml-dsa-65 scheme. Exit 1 on failure."
        ),
    )

    audit_parser.add_argument(
        "--export-board-pack",
        metavar="DIR",
        help=_(
            "Write the board pack to DIR from this one audit run: scorecard.json (sealed), "
            "dimensions.csv, executive-report.pdf and board-pack-fingerprint.json."
        ),
    )

    ui_help = _("Launch the mentor web UI (Maturity Model phases + mentor chat).")
    for name in ("ui", "serve"):
        ui_parser = command_parser(subparsers, name, help=ui_help)
        ui_parser.add_argument("--port", type=tcp_port_argument, default=ui_port())
        ui_parser.add_argument(
            "--yolo-web",
            action="store_true",
            help=_(
                "Allow the web UI to start while KOB_YOLO is set. Anyone who can reach the page "
                "can then apply file writes without confirmation."
            ),
        )
        _add_model_option(ui_parser)

    for name in ("compile", "gen"):
        gen_parser = command_parser(
            subparsers, name, help=_("Run the K-AIDF generator against a spec.")
        )
        gen_parser.add_argument("spec", nargs="?")
        gen_parser.add_argument("--out", default="./out")
        gen_parser.add_argument("--force", action="store_true")

    ext_parser = command_parser(subparsers, "ext", help=_("Inspect and install extensions."))
    ext_commands = ext_parser.add_subparsers(dest="ext_command", required=True)
    ext_list = command_parser(
        ext_commands,
        "ext list",
        help=_("List extensions, what they registered, and their install integrity."),
    )
    ext_list.add_argument("--json", action="store_true", help=_("Print the inventory as JSON."))

    hooks_parser = command_parser(
        subparsers, "hooks", help=_("Install Git hooks that enforce the K-AIDF checks.")
    )
    hooks_commands = hooks_parser.add_subparsers(dest="hooks_command", required=True)
    for name, text in (
        ("install", _("Install the pre-commit hook (and --pre-push) in a repository.")),
        ("status", _("Show which K-AIDF hooks are installed.")),
        ("uninstall", _("Remove the K-AIDF hooks and restore any hook they moved aside.")),
    ):
        hook_command = command_parser(hooks_commands, f"hooks {name}", help=text)
        hook_command.add_argument("path", nargs="?", default=".")
        if name == "install":
            hook_command.add_argument(
                "--pre-push",
                action="store_true",
                help=_("Also install the pre-push hook: the audit gate runs before a push."),
            )
            hook_command.add_argument(
                "--force",
                action="store_true",
                help=_("Replace a hook kob did not install, keeping it as <hook>.kob-backup."),
            )

    hooks_run = command_parser(
        hooks_commands,
        "hooks run",
        help=_("Run the K-AIDF checks on demand, the same ones the hooks and CI enforce."),
    )
    hooks_run.add_argument("path", nargs="?", default=".")
    hooks_run.add_argument(
        "--full",
        action="store_true",
        help=_("Also run the audit gate: a critical finding blocks."),
    )
    hooks_run.add_argument(
        "--base",
        metavar="REF",
        default=None,
        help=_(
            "Check the diff from REF to HEAD (CI passes the pull request base). Default: index."
        ),
    )
    hooks_template = command_parser(
        hooks_commands,
        "hooks ci-template",
        help=_("Write the GitHub Actions workflow that enforces the checks on pull requests."),
    )
    hooks_template.add_argument("path", nargs="?", default=".")
    hooks_template.add_argument(
        "--output",
        metavar="FILE",
        default=None,
        help=_("Write here instead of .github/workflows/."),
    )
    hooks_template.add_argument(
        "--install-spec",
        metavar="SPEC",
        default="agent-aidf",
        help=_("pip requirement the workflow installs for kob (default: agent-aidf)."),
    )
    hooks_template.add_argument(
        "--force", action="store_true", help=_("Replace an existing workflow file.")
    )

    appliance_parser = command_parser(
        subparsers, "appliance", help=_("Bootstrap a K-AIDF appliance from a notebook.")
    )
    appliance_commands = appliance_parser.add_subparsers(dest="appliance_command", required=True)
    appliance_init = command_parser(
        appliance_commands,
        "appliance init",
        help=_("Configure .kaidf/ from the kaidf-config cell of a notebook."),
    )
    appliance_init.add_argument(
        "--from-notebook",
        required=True,
        metavar="FILE.ipynb",
        help=_("Notebook whose kaidf-config cell holds the workspace settings."),
    )
    appliance_init.add_argument(
        "--force",
        action="store_true",
        help=_("Recreate .kaidf/ from scratch instead of keeping an existing one."),
    )
    appliance_template = command_parser(
        appliance_commands,
        "appliance template",
        help=_("Write a starter notebook for Google Colab, Kaggle and JupyterLab."),
    )
    appliance_template.add_argument("out", metavar="FILE.ipynb")
    appliance_template.add_argument("--force", action="store_true")

    review_parser = command_parser(
        subparsers,
        "review",
        help=_("Revise a project document with the active model. Shows a diff; writes on confirm."),
    )
    review_parser.add_argument("path", help=_("Document to revise, relative to the project."))
    review_parser.add_argument(
        "instruction", help=_("What to change, for example 'tighten the scope section'.")
    )
    review_parser.add_argument(
        "--yes",
        action="store_true",
        help=_("Write the change without asking. Same confirmation rule as kob scan --yes."),
    )
    _add_model_option(review_parser)

    help_parser = command_parser(
        subparsers, "help", help=_("Show the command list, or the help of one command.")
    )
    help_parser.add_argument(
        "topic",
        nargs="*",
        metavar="command",
        help=_("Command to explain, for example `audit` or `ext list`."),
    )

    # Extensions come last so an extension that clashes with a built-in name is skipped, not fatal.
    active_registry().configure_parser(parser, subparsers)
    return parser


def _score_argument(value: str) -> int:
    try:
        score = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected a whole number from 0 to 100, got {value!r}")
    if not 0 <= score <= 100:
        raise argparse.ArgumentTypeError(f"must be between 0 and 100, got {score}")
    return score


def _run_audit_command(
    path: str,
    *,
    as_json: bool,
    severity: str | None = None,
    fail_under: int | None = None,
    fail_on_critical: bool = False,
    crypto_policy: str | None = None,
    output_format: str | None = None,
    output: str | None = None,
    markdown: bool = False,
    board_pack: str | None = None,
) -> int:
    fmt = output_format or ("json" if as_json else "text")
    if as_json and fmt != "json":
        print("kob audit: --json cannot be combined with --format.", file=sys.stderr)
        return 2
    if markdown and fmt != "scorecard":
        print("kob audit: --markdown needs --format scorecard.", file=sys.stderr)
        return 2
    if fmt == "pdf" and not output:
        print("kob audit: --format pdf needs --output FILE.", file=sys.stderr)
        return 2
    try:
        result = run_audit(path)
        crypto = crypto_policy_report(path, crypto_policy) if crypto_policy else None
    except ValueError as exc:
        print(f"kob audit: {exc}", file=sys.stderr)
        return 2
    if board_pack:
        written = export_board_pack(result, board_pack)
        print(f"Board pack written to {Path(board_pack).expanduser()}", file=sys.stderr)
        for name in written:
            print(f"  {name}", file=sys.stderr)
    if fmt == "scorecard":
        card = build_scorecard(result)
        if markdown:
            text = render_scorecard_markdown(card)
        else:
            text = json.dumps(card, ensure_ascii=False, indent=2) + "\n"
        if output:
            Path(output).write_text(text, encoding="utf-8")
            print(f"Scorecard written to {output}", file=sys.stderr)
        else:
            print(text, end="")
    elif fmt == "pdf":
        data = render_pdf(scorecard_pdf_lines(build_scorecard(result)), title="KAIDF-AMM Scorecard")
        Path(output).write_bytes(data)
        print(f"PDF scorecard written to {output} ({len(data)} bytes)", file=sys.stderr)
    elif fmt == "json":
        payload = result.to_dict()
        if crypto is not None:
            payload["crypto_policy"] = crypto.to_dict()
        payload = seal_record(payload)
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print_audit_report(result, Console(), severity)
        if crypto is not None:
            _print_crypto_report(crypto)

    exit_code = 0
    if crypto is not None and not crypto.passed:
        print(
            f"kob audit: crypto policy {crypto.policy!r} failed "
            f"({len(crypto.findings)} finding(s)).",
            file=sys.stderr,
        )
        exit_code = 1
    if fail_under is not None and result.score < fail_under:
        print(
            f"kob audit: score {result.score} is below --fail-under {fail_under}.",
            file=sys.stderr,
        )
        exit_code = 1
    if fail_on_critical and has_critical_findings(result):
        print("kob audit: critical findings are present.", file=sys.stderr)
        exit_code = 1
    return exit_code


def _print_crypto_report(report) -> None:
    status = "passed" if report.passed else "FAILED"
    print(
        f"Crypto policy {report.policy}: {status} "
        f"({report.records} record(s), {report.legacy} legacy)"
    )
    for finding in report.findings:
        print(f"  - {finding.record}: {finding.problem}")


def _print_already_initialized(target: Path) -> None:
    console = Console(stderr=True, highlight=False, soft_wrap=True)
    console.print(
        Text.assemble(
            ("Error: ", "bold red"),
            f"Project already initialized. Target '{KAIDF_DIRNAME}' already exists at {target}.",
        )
    )
    console.print(
        Text.assemble(
            ("Hint: ", "bold yellow"),
            f"Use 'kob init --force' if you want to re-initialize or overwrite {KAIDF_DIRNAME}.",
        )
    )


def _project_scorecard(project_root: Path):
    """The KAIDF-AMM scorecard for display, or None when the project cannot be scored."""
    try:
        return run_audit(project_root)
    except Exception:  # the dashboard must still render for a project that cannot be audited
        return None


def _run_status(project_root: Path, repo_root: Path, *, as_json: bool) -> int:
    status = read_project_status(project_root, repo_root)
    phases = phase_snapshot(status)
    extensions = extension_summary(inventory())
    model = active_model()
    model_setup = model_setup_status(repo_root)
    if as_json:
        payload = status_payload(
            status,
            phases=phases,
            scorecard=_project_scorecard(project_root),
            extensions=extensions,
            model=model,
            model_setup=model_setup,
        )
        print(json.dumps(payload, indent=2, ensure_ascii=False))
        return 0
    console = Console()
    if not use_rich(console):
        for line in plain_status_lines(
            status, phases=phases, extensions=extensions, model=model, model_setup=model_setup
        ):
            print(line)
        return 0
    render_status(
        console,
        status,
        phases=phases,
        scorecard=_project_scorecard(project_root),
        extensions=extensions,
        model=model,
        model_setup=model_setup,
    )
    return 0


def _print_mentor_turn(project_root: Path, turn) -> None:
    console = Console()
    state = turn.state
    if not use_rich(console) or state.pending_file_action or not state.pending_question:
        print(turn.message)
        return
    status = read_project_status(project_root, resolve_runtime_repo_root(project_root, None))
    render_mentor_turn(
        console,
        message=turn.message,
        pending_question=state.pending_question,
        pending_category=state.pending_category,
        phase_order=state.pending_phase_order,
        scorecard=_project_scorecard(project_root),
        status=status,
    )


def _run_hooks_command(args) -> int:
    from .. import hooks

    try:
        if args.hooks_command == "install":
            messages = hooks.install(args.path, pre_push=args.pre_push, force=args.force)
        elif args.hooks_command == "uninstall":
            messages = hooks.uninstall(args.path)
        elif args.hooks_command == "run":
            problems = hooks.run_on_demand(args.path, full=args.full, base=args.base)
            if problems:
                print("kob hooks: blocked by K-AIDF checks:", file=sys.stderr)
                for problem in problems:
                    print(f"  - {problem}", file=sys.stderr)
                return 1
            print("kob hooks: K-AIDF checks passed" + (" (full)" if args.full else ""))
            return 0
        elif args.hooks_command == "ci-template":
            written = hooks.write_ci_workflow(
                args.path, output=args.output, install_spec=args.install_spec, force=args.force
            )
            print(f"CI workflow written to {written}")
            return 0
        else:
            for stage, state in hooks.status(args.path).items():
                print(f"{stage}: {state}")
            return 0
    except hooks.HookError as exc:
        print(f"kob hooks: {exc}", file=sys.stderr)
        return 2
    for message in messages:
        print(message)
    return 0


def _run_ext_list(*, as_json: bool) -> int:
    data = inventory()
    if as_json:
        print(json.dumps(data, indent=2, ensure_ascii=False))
    else:
        print(render_inventory_text(data))
    return 0


def _run_appliance_command(args: argparse.Namespace, project_root: Path) -> int:
    try:
        if args.appliance_command == "template":
            out = write_template(Path(args.out), force=args.force)
            print(f"Wrote appliance notebook template to {out}")
            return 0
        result = apply_notebook(Path(args.from_notebook), project_root, force=args.force)
    except (ApplianceError, RuntimeError) as exc:
        print(f"kob appliance: {exc}", file=sys.stderr)
        return 1
    boot = result.bootstrap
    settings = ", ".join(f"{k}={v}" for k, v in boot.settings.items()) or "none"
    workspace = "created" if result.created_workspace else "kept existing"
    print(f"Configured {result.repo_root} from {boot.notebook_name}")
    if boot.title:
        print(f"  title:     {boot.title}")
    print(f"  workspace: {workspace}")
    print(f"  settings:  {settings}")
    print(f"  record:    {result.record_path}")
    return 0


def _run_scan(project_root: Path, *, dry_run: bool, as_json: bool, assume_yes: bool) -> int:
    """`kob scan`: extract, then draft and fork after confirmation. A credential blocks it all."""
    from ..scan import ScanError, compute, extract, write_outputs

    scaffold = project_repo_root(project_root)
    if not scaffold.is_dir():
        print(f"kob scan needs a .kaidf/ in {project_root}. Run `kob init` first.", file=sys.stderr)
        return 2
    plan = extract(project_root, scaffold)
    compute(plan, scaffold)
    if as_json:
        print(json.dumps(plan.to_dict(), indent=2, ensure_ascii=False))
    if plan.is_blocked:
        if not as_json:
            for path, kinds in sorted(plan.blocked.items()):
                print(f"blocked: {path} contains a credential ({'; '.join(kinds)})")
            print("nothing was written. Remove the credentials and run kob scan again.")
        return 1
    if not as_json:
        print(f"Scanned {plan.files_seen} files in {project_root.name}.")
        print(f"  languages: {', '.join(sorted(plan.languages)) or 'none detected'}")
        print(f"  manifests: {len(plan.manifests)}, CI workflows: {len(plan.ci_workflows)}")
        print(f"  apps: {', '.join(plan.apps) or 'none detected'}")
        print(f"  chunks for the RAG corpus and QLoRA dataset: {len(plan.chunks)}")
        print(f"  withheld by visibility: {len(plan.withheld)}")
        for rel in sorted(plan.drafts):
            print(f"  draft: {rel}")
        for rel, why in sorted(plan.skipped_drafts.items()):
            print(f"  not drafted: {rel} ({why})")
    if dry_run:
        if not as_json:
            print("Dry run: nothing was written.")
        return 0
    if not assume_yes:
        if as_json or not sys.stdin.isatty():
            if not as_json:
                print("Re-run with --yes to write these files.", file=sys.stderr)
            return 0 if as_json else 2
        if input("Write these files? [y/N] ").strip().lower() not in {"y", "yes"}:
            print("Nothing was written.")
            return 0
    try:
        written = write_outputs(plan, scaffold)
    except ScanError as exc:
        print(f"kob scan: {exc}", file=sys.stderr)
        return 1
    if not as_json:
        print("Wrote: " + ", ".join(written))
    return 0


def _run_models(*, as_json: bool) -> int:
    """`kob models`: what the active provider serves. Failures are one line, never a traceback."""
    try:
        listing = list_provider_models()
    except ModelsUnavailableError as exc:
        if as_json:
            print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 1
    if as_json:
        payload = {
            "provider": listing.provider,
            "base_url": listing.base_url,
            "active_model": listing.active_model,
            "models": listing.models,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    console = Console()
    console.print(f"[bold]{escape(listing.provider)}[/bold] at {escape(listing.base_url)}")
    if not listing.models:
        console.print("The provider reports no models.")
    for model in listing.models:
        if model == listing.active_model:
            console.print(f"  [bold green]●[/bold green] {escape(model)} [bold](active)[/bold]")
        else:
            console.print(f"  ○ {escape(model)}")
    if listing.active_model not in listing.models:
        console.print(
            f"\nThe active model {escape(listing.active_model)} is not on this provider. "
            "Pull it, or choose one above with AIDF_MODEL or --model."
        )
    return 0


def _run_menu_mentor(project_root: Path) -> int:
    """Menu action: show the pending mentor question; an answer typed here is recorded."""
    try:
        mentor_repo_root = resolve_mentor_repo_root(project_root)
    except MentorNotInitializedError as exc:
        print(str(exc))
        return 1
    turn = continue_mentor_workflow(mentor_repo_root, answer=None)
    _print_mentor_turn(project_root, turn)
    if not turn.state.pending_question or turn.state.pending_file_action:
        return 0
    try:
        answer = input(_("Answer (blank to skip): ")).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return 0
    if answer:
        _print_mentor_turn(project_root, continue_mentor_workflow(mentor_repo_root, answer=answer))
    return 0


def _run_menu(project_root: Path, repo_override: str | None) -> int:
    """`kob menu`: the numbered menu over status, mentor, models, scan and audit."""
    from .menu import run_menu

    repo_root = resolve_runtime_repo_root(project_root, repo_override)
    actions = {
        "status": lambda: _run_status(project_root, repo_root, as_json=False),
        "mentor": lambda: _run_menu_mentor(project_root),
        "models": lambda: _run_models(as_json=False),
        "scan": lambda: _run_scan(project_root, dry_run=False, as_json=False, assume_yes=False),
        "audit": lambda: _run_audit_command(
            str(project_root),
            as_json=False,
            severity=None,
            fail_under=None,
            fail_on_critical=False,
        ),
    }
    interactive = sys.stdin.isatty() and sys.stdout.isatty()
    return run_menu(actions, interactive=interactive)


def _run_preflight_command(
    project_root: Path, *, as_json: bool, fix: bool, assume_yes: bool
) -> int:
    """`kob preflight`: check the model environment. Exit 0 only when nothing is missing."""
    try:
        scaffold = resolve_mentor_repo_root(project_root)
    except MentorNotInitializedError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    report = run_preflight(scaffold, label="kob preflight")
    if fix and not report.ready:
        argv = fix_command(report)
        if argv is None:
            print("No repair can run here; follow the actions above.", file=sys.stderr)
        elif assume_yes or (is_interactive() and _confirm(f"Run {' '.join(argv)}? [y/N] ")):
            print(f"Running {' '.join(argv)}", file=sys.stderr)
            subprocess.run(list(argv), check=False)
            report = run_preflight(scaffold, label="kob preflight")
        else:
            print("Repair skipped.", file=sys.stderr)
    if as_json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(report.render())
    return 0 if report.ready else 1


def _confirm(prompt: str) -> bool:
    try:
        return input(prompt).strip().lower() in {"y", "yes"}
    except (EOFError, KeyboardInterrupt):
        print()
        return False


def _run_review_command(
    project_root: Path, path: str, instruction: str, *, assume_yes: bool
) -> int:
    """`kob review`: propose a revision, show the diff, and write only after confirmation."""
    from ..controller import build_controller
    from ..model_setup import retrieved_context
    from ..review import AppSourceRefused, ReviewError, propose_revision, run_review
    from ..tools import record_action_event

    try:
        scaffold = resolve_mentor_repo_root(project_root)
    except MentorNotInitializedError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    yolo = is_yolo_enabled()
    interactive = sys.stdin.isatty() and sys.stdout.isatty()
    if not (assume_yes or yolo or interactive):
        print(
            "kob review: confirming the change needs a terminal. Run it in one, or pass --yes.",
            file=sys.stderr,
        )
        return 2
    if not gate(scaffold, label="kob review"):
        return 1

    controller = build_controller()

    def ask(prompt: str, instructions: str) -> str:
        return controller.chat(prompt, scaffold, instructions=instructions)

    def confirm(prompt: str) -> bool:
        if assume_yes or yolo:
            return True
        try:
            return input(prompt).strip().lower() in {"y", "yes"}
        except (EOFError, KeyboardInterrupt):
            print()
            return False

    try:
        context = retrieved_context(scaffold, f"{path}\n{instruction}")
        proposal = propose_revision(project_root, path, instruction, ask, context=context)
        if proposal.changed:
            print(proposal.diff)
        outcome = run_review(
            project_root,
            scaffold,
            proposal,
            confirm=confirm,
            model=active_model_label(),
        )
    except AppSourceRefused as exc:
        record_action_event(
            scaffold,
            {
                "event": "app_source_refused",
                "path": path,
                "model": active_model_label(),
                "problems": exc.problems,
            },
        )
        print(f"kob review: {exc}", file=sys.stderr)
        return 1
    except ReviewError as exc:
        print(f"kob review: {exc}", file=sys.stderr)
        return 1
    print(outcome)
    return 0


def _run_tui(args: argparse.Namespace) -> int:
    """Open the interactive TUI for the global --project and --repo options."""
    try:
        app = KobAgentApp(
            project_dir=args.project,
            repo_override=args.repo,
            yolo=is_yolo_enabled(),
        )
    except ValueError as exc:
        Console().print(f"[bold red]{escape(str(exc))}[/bold red]")
        return 2
    app.run()
    return 0


def _run_cli(argv: list[str]) -> int:
    if "--yolo" in argv:
        enable_yolo()
        argv = [arg for arg in argv if arg != "--yolo"]
    # Keyed to the environment, not to the flag: a KOB_YOLO inherited from the shell is announced
    # the same way as --yolo, so no unattended run is silent about it.
    if is_yolo_enabled():
        Console().print(f"\n⚠  [bold white on red]{YOLO_WARNING_TEXT}[/bold white on red]\n")
    parser = _build_cli_parser()
    args = parser.parse_args(argv)
    # Before any controller is built: every entry point resolves its model from the environment.
    if getattr(args, "model", None):
        apply_model_override(args.model)
    handled = active_registry().dispatch(args)
    if handled is not None:
        return handled
    if args.command is None:
        return _run_tui(args)
    if args.command == "help":
        return run_help(parser, args.topic)
    project_root = resolve_project_root(args.project)

    if args.command == "scan":
        return _run_scan(
            project_root,
            dry_run=args.dry_run,
            as_json=args.json,
            assume_yes=args.yes,
        )

    if args.command == "init":
        try:
            repo_root = init_project_repo(project_root, force=args.force)
        except ProjectAlreadyInitializedError as exc:
            _print_already_initialized(exc.target)
            return 1
        except GeneratorUnavailableError as exc:
            # A missing generator is an installation problem: say how to fix it, not a traceback.
            print(f"kob init: {exc}", file=sys.stderr)
            return 2
        name = project_repo_root(project_root).name
        print(_("Initialized {name} at {path}").format(name=name, path=repo_root))
        return 0

    if args.command == "audit":
        return _run_audit_command(
            args.path,
            as_json=args.json,
            severity=args.severity,
            fail_under=args.fail_under,
            fail_on_critical=args.fail_on_critical,
            crypto_policy=args.crypto_policy,
            output_format=args.format,
            output=args.output,
            markdown=args.markdown,
            board_pack=args.export_board_pack,
        )

    if args.command == "ext":
        return _run_ext_list(as_json=args.json)

    if args.command == "hooks":
        return _run_hooks_command(args)

    if args.command == "appliance":
        return _run_appliance_command(args, project_root)

    if args.command == "models":
        return _run_models(as_json=args.json)

    if args.command == "preflight":
        return _run_preflight_command(
            project_root, as_json=args.json, fix=args.fix, assume_yes=args.yes
        )

    if args.command == "menu":
        return _run_menu(project_root, args.repo)

    if args.command == "review":
        return _run_review_command(project_root, args.path, args.instruction, assume_yes=args.yes)

    repo_root = resolve_runtime_repo_root(project_root, args.repo)

    if args.command in WORKSPACE_COMMANDS:
        return dispatch_workspace_command(args, repo_root)

    if args.command == "status":
        return _run_status(project_root, repo_root, as_json=args.json)

    if args.command == "mentor":
        try:
            mentor_repo_root = resolve_mentor_repo_root(project_root)
        except MentorNotInitializedError as exc:
            print(str(exc))
            return 1
        if args.reset:
            path = reset_mentor_state(mentor_repo_root)
            print(_("Reset mentor workflow state at {path}").format(path=path))
            return 0
        if args.show_status:
            print(mentor_status_text(mentor_repo_root))
            return 0
        if args.transcript:
            if args.json:
                print(
                    json.dumps(
                        mentor_transcript_data(mentor_repo_root), indent=2, ensure_ascii=False
                    )
                )
            else:
                print(mentor_transcript_text(mentor_repo_root))
            return 0
        if not gate(mentor_repo_root, label="kob mentor"):
            return 1
        turn = continue_mentor_workflow(mentor_repo_root, answer=args.answer)
        _print_mentor_turn(project_root, turn)
        return 0

    if args.command == "shell":
        return run_shell(repo_root, project_root)

    if args.command in ("ui", "serve"):
        try:
            run_webui(
                project_root,
                repo_root,
                port=args.port,
                log_sink=print,
                allow_yolo=args.yolo_web,
            )
        except WebUIYoloRefused as exc:
            print(str(exc), file=sys.stderr)
            return 2
        except KeyboardInterrupt:
            pass
        return 0

    if args.command in ("compile", "gen"):
        code = _run_compile_backend(args.spec, args.out, args.force)
        if code:
            return code
        print(_("Generated template framework inside: {out}").format(out=args.out))
        return 0

    parser.error(_("Unknown command: {command}").format(command=args.command))
    return 2


def main() -> int:
    # The workspace settings first: model and endpoint choices made by `make workspace-up` must be
    # in the environment before any controller is built. Variables already set still win.
    load_workspace_env()
    # Load extensions once at boot, so their prompt interceptors apply to the TUI and shell too.
    active_registry()
    argv = sys.argv[1:]
    if "--yolo" in argv:
        enable_yolo()
        argv = [arg for arg in argv if arg != "--yolo"]

    if not argv:
        KobAgentApp(yolo=is_yolo_enabled()).run()
        return 0

    return _run_cli(argv)


if __name__ == "__main__":
    raise SystemExit(main())
