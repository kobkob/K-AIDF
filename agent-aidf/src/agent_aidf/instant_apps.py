from __future__ import annotations

import json
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, replace
from pathlib import Path

from .app_validation import AppSourceError, check_or_raise, validate_app_file
from .crypto_agility import seal_record
from .repo import resolve_repo_root
from .runtime_state import atomic_write_text, read_state_object

APP_METADATA_FILENAME = "app.json"
APPS_DIRNAME = "apps"
DEFAULT_WEB_PORT = 8765
MENTOR_NOTES_FILENAME = "mentor-notes.md"
MENTOR_BRIEF_FILENAME = "mentor-brief.json"
MENTOR_ANSWERS_FILENAME = "mentor-answers.json"
RUNTIME_STATE_FILENAME = "app-runtime.json"
RUNTIME_LOG_FILENAME = "app-runtime.log"


@dataclass(frozen=True)
class InstantApp:
    app_id: str
    mode: str
    kind: str
    root: Path
    entrypoint: Path
    title: str
    description: str
    url: str | None


@dataclass(frozen=True)
class InstantAppRuntime:
    app_id: str
    status: str
    pid: int | None
    port: int | None
    command: list[str]
    log_path: Path
    identity: str | None = None


def apps_root(repo_root: str | Path | None) -> Path:
    return Path(repo_root).expanduser().resolve() / APPS_DIRNAME


def list_instant_apps(repo_root: str | Path | None) -> list[InstantApp]:
    root = apps_root(repo_root)
    if not root.is_dir():
        return []
    apps: list[InstantApp] = []
    for candidate in sorted(path for path in root.iterdir() if path.is_dir()):
        app = load_instant_app(candidate)
        if app is not None:
            apps.append(app)
    return apps


def load_instant_app(ref: str | Path) -> InstantApp | None:
    root = Path(ref).expanduser().resolve()
    metadata_path = root / APP_METADATA_FILENAME
    data = read_state_object(metadata_path)
    if data is None:
        return None
    app_id = data.get("app_id")
    mode = data.get("mode")
    kind = data.get("kind")
    title = data.get("title")
    description = data.get("description")
    entrypoint = data.get("entrypoint")
    if not all(
        isinstance(value, str) and value
        for value in [app_id, mode, kind, title, description, entrypoint]
    ):
        return None
    url = data.get("url")
    if url is not None and not isinstance(url, str):
        url = None
    return InstantApp(
        app_id=app_id,
        mode=mode,
        kind=kind,
        root=root,
        entrypoint=root / entrypoint,
        title=title,
        description=description,
        url=url,
    )


def get_instant_app(repo_root: str | Path | None, ref: str) -> InstantApp | None:
    direct = load_instant_app(ref)
    if direct is not None:
        return direct
    candidate = apps_root(repo_root) / ref
    return load_instant_app(candidate)


def create_instant_app(
    repo_root: str | Path | None,
    *,
    app_id: str,
    mode: str,
    kind: str,
) -> InstantApp:
    normalized_mode = mode.strip().casefold()
    normalized_kind = kind.strip().casefold()
    if normalized_mode not in {"persistent", "ephemeral"}:
        raise ValueError(f"Unsupported instant app mode: {mode}")
    if normalized_kind not in {"shell", "web"}:
        raise ValueError(f"Unsupported instant app kind: {kind}")

    slug = _slugify(app_id)
    if not slug:
        raise ValueError("Instant app id must contain at least one alphanumeric character.")

    repo = Path(repo_root).expanduser().resolve()
    if normalized_mode == "persistent":
        root = apps_root(repo) / slug
        if root.exists():
            raise ValueError(f"Instant app already exists: {root}")
        root.mkdir(parents=True, exist_ok=False)
    else:
        root = Path(tempfile.mkdtemp(prefix=f"agent-aidf-{slug}-"))

    _scaffold_instant_app(root, app_id=slug, mode=normalized_mode, kind=normalized_kind)
    app = load_instant_app(root)
    if app is None:
        raise RuntimeError(f"Failed to load scaffolded instant app metadata from {root}")
    return app


def ensure_persistent_instant_app(
    repo_root: str | Path | None,
    *,
    app_id: str,
    kind: str,
) -> tuple[InstantApp, bool]:
    slug = _slugify(app_id)
    if not slug:
        raise ValueError("Instant app id must contain at least one alphanumeric character.")
    existing = get_instant_app(repo_root, slug)
    if existing is not None:
        return existing, False
    return create_instant_app(repo_root, app_id=slug, mode="persistent", kind=kind), True


def append_mentor_note(
    repo_root: str | Path | None,
    app_id: str,
    *,
    heading: str,
    body: str,
) -> Path:
    app = get_instant_app(repo_root, app_id)
    if app is None:
        raise ValueError(f"Instant app not found: {app_id}")
    notes_path = app.root / MENTOR_NOTES_FILENAME
    existing = (
        notes_path.read_text(encoding="utf-8")
        if notes_path.is_file()
        else f"# Mentor Notes for {app.app_id}\n"
    )
    entry = f"\n## {heading}\n\n{body.strip()}\n"
    atomic_write_text(notes_path, existing.rstrip() + entry + "\n")
    return notes_path


def runtime_state_path(repo_root: str | Path | None, app_id: str) -> Path:
    app = get_instant_app(repo_root, app_id)
    if app is None:
        raise ValueError(f"Instant app not found: {app_id}")
    return app.root / RUNTIME_STATE_FILENAME


def load_instant_app_runtime(repo_root: str | Path | None, app_id: str) -> InstantAppRuntime | None:
    path = runtime_state_path(repo_root, app_id)
    data = read_state_object(path)
    if data is None:
        return None
    log_path_raw = data.get("log_path")
    command = data.get("command", [])
    if not isinstance(log_path_raw, str) or not isinstance(command, list):
        return None
    return _verified(
        InstantAppRuntime(
            app_id=str(data.get("app_id", app_id)),
            status=str(data.get("status", "unknown")),
            pid=int(data["pid"]) if isinstance(data.get("pid"), int) else None,
            port=int(data["port"]) if isinstance(data.get("port"), int) else None,
            command=[str(item) for item in command],
            log_path=Path(log_path_raw),
            identity=data["identity"] if isinstance(data.get("identity"), str) else None,
        )
    )


def run_instant_app(
    repo_root: str | Path | None,
    app_id: str,
    *,
    port: int | None = None,
) -> InstantAppRuntime:
    app = get_instant_app(repo_root, app_id)
    if app is None:
        raise ValueError(f"Instant app not found: {app_id}")
    if app.kind != "web":
        raise ValueError(
            f"Background runtime is currently supported only for web instant apps: {app_id}"
        )
    existing = load_instant_app_runtime(repo_root, app_id)
    if existing is not None and existing.status == "running":
        return existing
    _check_before_start(repo_root, app)

    selected_port = port or _find_free_port()
    command = [sys.executable, str(app.entrypoint)]
    log_path = app.root / RUNTIME_LOG_FILENAME
    state_path = app.root / RUNTIME_STATE_FILENAME
    env = os.environ.copy()
    env["INSTANT_APP_PORT"] = str(selected_port)
    env["PYTHONUNBUFFERED"] = "1"
    with log_path.open("ab") as log_handle:
        process = subprocess.Popen(
            command,
            cwd=app.root,
            stdout=log_handle,
            stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            env=env,
            start_new_session=True,
        )
    identity = _process_identity(process.pid)
    starting = InstantAppRuntime(
        app_id=app.app_id,
        status="starting",
        pid=process.pid,
        port=selected_port,
        command=command,
        log_path=log_path,
        identity=identity,
    )
    # Recorded at once: a start that fails below still leaves its process known, so it is stopped.
    _write_runtime_state(state_path, starting)
    try:
        _wait_for_port("127.0.0.1", selected_port, timeout_s=2.0, process=process)
    except RuntimeError:
        _terminate_group(process.pid, identity)
        _write_runtime_state(
            state_path, replace(starting, status="failed", pid=None, identity=None)
        )
        raise
    runtime = replace(starting, status="running")
    _write_runtime_state(state_path, runtime)
    return runtime


def stop_instant_app(repo_root: str | Path | None, app_id: str) -> InstantAppRuntime:
    app = get_instant_app(repo_root, app_id)
    if app is None:
        raise ValueError(f"Instant app not found: {app_id}")
    runtime = load_instant_app_runtime(repo_root, app_id)
    if runtime is None:
        stopped = InstantAppRuntime(
            app_id=app.app_id,
            status="stopped",
            pid=None,
            port=None,
            command=[],
            log_path=app.root / RUNTIME_LOG_FILENAME,
        )
        _write_runtime_state(app.root / RUNTIME_STATE_FILENAME, stopped)
        return stopped
    if runtime.pid is not None:
        _terminate_group(runtime.pid, runtime.identity)
    stopped = InstantAppRuntime(
        app_id=runtime.app_id,
        status="stopped",
        pid=None,
        port=runtime.port,
        command=runtime.command,
        log_path=runtime.log_path,
    )
    _write_runtime_state(app.root / RUNTIME_STATE_FILENAME, stopped)
    return stopped


def apply_mentor_update(
    repo_root: str | Path | None,
    app_id: str,
    *,
    step: int,
    category: str,
    question: str,
    answer: str,
    mentor_reply: str,
) -> Path:
    app = get_instant_app(repo_root, app_id)
    if app is None:
        raise ValueError(f"Instant app not found: {app_id}")
    brief = {
        "app_id": app.app_id,
        "kind": app.kind,
        "step": step,
        "category": category,
        "question": question,
        "answer": answer,
        "answer_summary": _summarize(answer),
        "implementation_focus": _implementation_focus(answer, app.kind),
        "mentor_reply_summary": _summarize(mentor_reply),
        "doc_links": _doc_links(resolve_repo_root(repo_root)),
    }
    # Everything the app will run is rendered and checked before the first file is written, so a
    # template that does not validate leaves the app as it was.
    if app.kind == "web":
        rendered = {
            "index.html": _render_web_index(app, brief),
            "main.py": _render_web_main(app, brief),
        }
    else:
        rendered = {"main.py": _render_shell_main(app, brief)}
    for name, content in rendered.items():
        check_or_raise(name, content, path=f"{app.app_id}/{name}")
    brief_path = app.root / MENTOR_BRIEF_FILENAME
    _write(brief_path, json.dumps(brief, indent=2, sort_keys=True) + "\n")
    _write(
        app.root / "README.md",
        (
            f"# {app.app_id} instant app\n\n"
            f"- mode: `{app.mode}`\n"
            f"- kind: `{app.kind}`\n"
            f"- entrypoint: `{app.entrypoint.name}`\n"
            f"- current_step: `{step}`\n"
            f"- framework_category: `{category}`\n"
            "\n"
            "## Current Intent\n\n"
            f"{_summarize(answer)}\n\n"
            "## Mentor Direction\n\n"
            f"{_summarize(mentor_reply)}\n"
        ),
    )
    if app.kind == "web":
        _write(
            app.root / MENTOR_ANSWERS_FILENAME,
            json.dumps({"answers": []}, indent=2, sort_keys=True) + "\n",
        )
    for name, content in rendered.items():
        _write(app.root / name, content)
    return brief_path


def _slugify(value: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "-", value.strip().casefold())
    return normalized.strip("-")


def _check_before_start(repo_root: str | Path | None, app: InstantApp) -> None:
    """Refuse to start an app whose files do not validate. Nothing is started and the refusal is
    recorded in the action log."""
    problems: list[str] = []
    for name in sorted({app.entrypoint.name, "index.html"}):
        candidate = app.root / name
        if not candidate.is_file():
            continue
        text = candidate.read_text(encoding="utf-8", errors="replace")
        problems.extend(validate_app_file(name, text))
    if not problems:
        return
    from .tools import record_action_event

    record_action_event(
        resolve_repo_root(repo_root),
        {"event": "app_start_refused", "app_id": app.app_id, "problems": problems},
    )
    raise AppSourceError(f"{app.app_id}", problems)


def _scaffold_instant_app(root: Path, *, app_id: str, mode: str, kind: str) -> None:
    if kind == "web":
        _write(
            root / "index.html",
            (
                "<!doctype html>\n"
                '<html lang="en">\n'
                "<head>\n"
                '  <meta charset="utf-8">\n'
                '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
                f"  <title>{app_id}</title>\n"
                "  <style>\n"
                "    body { font-family: Georgia, serif; margin: 2rem; line-height: 1.5; }\n"
                "    main { max-width: 42rem; }\n"
                "  </style>\n"
                "</head>\n"
                "<body>\n"
                "  <main>\n"
                f"    <h1>{app_id}</h1>\n"
                "    <p>Instant web app scaffold for mentor-driven iteration.</p>\n"
                f"    <p>Mode: {mode}</p>\n"
                "  </main>\n"
                "</body>\n"
                "</html>\n"
            ),
        )
        _write(
            root / "main.py",
            (
                "from __future__ import annotations\n\n"
                "import os\n"
                "from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler\n"
                "from pathlib import Path\n\n"
                "ROOT = Path(__file__).resolve().parent\n"
                'PORT = int(os.environ.get("INSTANT_APP_PORT", "8765"))\n\n'
                'if __name__ == "__main__":\n'
                '    server = ThreadingHTTPServer(("127.0.0.1", PORT), SimpleHTTPRequestHandler)\n'
                "    os.chdir(ROOT)\n"
                '    print(f"Serving instant app at http://127.0.0.1:{PORT}")\n'
                "    server.serve_forever()\n"
            ),
        )
        entrypoint = "main.py"
        description = "Local web app scaffold for fast mentor-guided iteration."
        url = f"http://127.0.0.1:{DEFAULT_WEB_PORT}"
    else:
        _write(
            root / "main.py",
            (
                "from __future__ import annotations\n\n"
                "def main() -> None:\n"
                '    print("instant shell app")\n'
                "    print(\"type 'quit' to exit\")\n"
                "    while True:\n"
                '        raw = input("instant-app> ").strip()\n'
                '        if raw in {"quit", "exit"}:\n'
                "            return\n"
                "        if not raw:\n"
                "            continue\n"
                '        print(f"echo: {raw}")\n\n'
                'if __name__ == "__main__":\n'
                "    main()\n"
            ),
        )
        entrypoint = "main.py"
        description = "Local shell app scaffold for mentor-guided interactive workflows."
        url = None

    metadata = {
        "app_id": app_id,
        "mode": mode,
        "kind": kind,
        "title": f"{app_id} instant app",
        "description": description,
        "entrypoint": entrypoint,
        "url": url,
    }
    _write(
        root / APP_METADATA_FILENAME,
        json.dumps(seal_record(metadata), indent=2, sort_keys=True) + "\n",
    )
    _write(
        root / "README.md",
        (
            f"# {app_id} instant app\n\n"
            f"- mode: `{mode}`\n"
            f"- kind: `{kind}`\n"
            f"- entrypoint: `{entrypoint}`\n"
            "\n"
            "This scaffold is intended to be extended by the mentor workflow.\n"
        ),
    )


def _write(path: Path, content: str) -> None:
    # A checked file of an instant app is validated again here, whichever caller wrote it.
    if path.parent.parent.name == APPS_DIRNAME:
        check_or_raise(path.name, content, path=str(path))
    atomic_write_text(path, content)


def _write_runtime_state(path: Path, runtime: InstantAppRuntime) -> None:
    payload = {
        "app_id": runtime.app_id,
        "status": runtime.status,
        "pid": runtime.pid,
        "port": runtime.port,
        "command": runtime.command,
        "log_path": str(runtime.log_path),
        "identity": runtime.identity,
    }
    _write(path, json.dumps(payload, indent=2, sort_keys=True) + "\n")


def _process_identity(pid: int) -> str | None:
    """A value that is the same for one live process and changes when its PID is reused.

    The start time from /proc/<pid>/stat. A zombie, a missing process, or a system without /proc
    gives None, so a runtime whose identity is None never counts as running.
    """
    try:
        stat = Path(f"/proc/{pid}/stat").read_text(encoding="ascii")
    except OSError:
        return None
    fields = stat.rsplit(")", 1)[1].split()
    if not fields or fields[0] == "Z":
        return None
    # Fields after the command name start at field 3 (state); start time is field 22.
    return f"{pid}:{fields[19]}"


def _port_open(port: int | None) -> bool:
    if port is None:
        return False
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.2)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def _verified(runtime: InstantAppRuntime) -> InstantAppRuntime:
    """The runtime as it is now. A 'running' or 'starting' record stays so only while its recorded
    process is the same one and, for 'running', its port accepts connections. Otherwise it is
    'dead'; the pid and identity are kept so that a stop can still end the process."""
    if runtime.status not in ("running", "starting"):
        return runtime
    same_process = (
        runtime.pid is not None
        and runtime.identity is not None
        and _process_identity(runtime.pid) == runtime.identity
    )
    if same_process and (runtime.status == "starting" or _port_open(runtime.port)):
        return runtime
    return replace(runtime, status="dead")


def _wait_for_port(
    host: str, port: int, *, timeout_s: float, process: subprocess.Popen | None = None
) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if process is not None and process.poll() is not None:
            raise RuntimeError(
                f"Instant app exited with code {process.returncode} before it listened on "
                f"{host}:{port}"
            )
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.2)
            if sock.connect_ex((host, port)) == 0:
                return
        time.sleep(0.05)
    raise RuntimeError(f"Instant app did not start listening on {host}:{port}")


def _terminate_group(pid: int, identity: str | None) -> None:
    """End the process group a runtime started: TERM, then KILL after two seconds.

    The group is signalled only while its recorded leader is still the same process, so a reused
    PID is never signalled. The app is started as a session leader, so its group id is its PID.
    """
    if identity is None or _process_identity(pid) != identity:
        return
    _signal_group(pid, signal.SIGTERM)
    deadline = time.time() + 2.0
    while time.time() < deadline and _process_identity(pid) == identity:
        time.sleep(0.05)
    if _group_exists(pid):
        _signal_group(pid, signal.SIGKILL)


def _signal_group(pid: int, sig: int) -> None:
    try:
        os.killpg(pid, sig)
    except ProcessLookupError:
        pass


def _group_exists(pid: int) -> bool:
    try:
        os.killpg(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _summarize(text: str, limit: int = 220) -> str:
    compact = " ".join(text.split()).strip()
    if len(compact) <= limit:
        return compact
    return compact[: limit - 3].rstrip() + "..."


def _implementation_focus(answer: str, kind: str) -> str:
    answer_norm = answer.casefold()
    if kind == "web":
        if "review" in answer_norm or "approve" in answer_norm:
            return "guided review screen on localhost"
        if "form" in answer_norm or "input" in answer_norm:
            return "simple interactive input page on localhost"
        return "lightweight browser workflow on localhost"
    if "review" in answer_norm or "checklist" in answer_norm:
        return "guided checklist flow in the terminal"
    return "interactive shell workflow in the terminal"


def _render_web_index(app: InstantApp, brief: dict[str, object]) -> str:
    question = str(brief["question"])
    answer_summary = str(brief["answer_summary"])
    focus = str(brief["implementation_focus"])
    category = str(brief["category"])
    step = int(brief["step"])
    doc_links = list(brief.get("doc_links", []))
    docs_markup = (
        "\n".join(
            f'        <li><a href="{_escape_html(str(item["href"]))}" target="_blank" '
            f'rel="noreferrer">{_escape_html(str(item["label"]))}</a></li>'
            for item in doc_links
        )
        or "        <li>No linked documents available yet.</li>"
    )
    return (
        "<!doctype html>\n"
        '<html lang="en">\n'
        "<head>\n"
        '  <meta charset="utf-8">\n'
        '  <meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"  <title>{app.app_id}</title>\n"
        "  <style>\n"
        "    :root { color-scheme: light; }\n"
        "    body { font-family: Georgia, serif; margin: 0; background: linear-gradient(180deg, "
        "#f6f0e8, #ffffff); color: #1f1a17; }\n"
        "    main { max-width: 52rem; margin: 0 auto; padding: 3rem 1.5rem 4rem; }\n"
        "    .card { background: rgba(255,255,255,0.9); border: 1px solid #d6c6b6; border-radius: "
        "16px; padding: 1.25rem; margin-top: 1rem; box-shadow: 0 8px 24px rgba(60,40,20,0.08); }\n"
        "    .eyebrow { text-transform: uppercase; letter-spacing: 0.08em; font-size: 0.8rem; "
        "color: #8b5e34; }\n"
        "    h1 { font-size: 2.5rem; margin: 0.3rem 0 0.75rem; }\n"
        "    p { line-height: 1.6; }\n"
        "    code { background: #f2e7da; padding: 0.1rem 0.3rem; border-radius: 4px; }\n"
        "    textarea { width: 100%; min-height: 9rem; border: 1px solid #c8b5a3; border-radius: "
        "12px; padding: 0.9rem; font: inherit; resize: vertical; background: #fffdf9; }\n"
        "    button { border: 0; border-radius: 999px; padding: 0.8rem 1.2rem; background: "
        "#8b5e34; "
        "color: white; font: inherit; cursor: pointer; }\n"
        "    ul { margin: 0.6rem 0 0; padding-left: 1.2rem; }\n"
        "    .status { color: #6b4f33; font-size: 0.95rem; }\n"
        "    .answer-item { border-top: 1px solid #e8dacb; padding-top: 0.8rem; margin-top: "
        "0.8rem; "
        "}\n"
        "  </style>\n"
        "</head>\n"
        "<body>\n"
        "  <main>\n"
        f'    <div class="eyebrow">Mentor-driven instant app · Step {step}</div>\n'
        f"    <h1>{app.app_id}</h1>\n"
        f"    <p>{focus}.</p>\n"
        '    <div class="card">\n'
        f"      <strong>Framework focus</strong><p>{category}</p>\n"
        "    </div>\n"
        '    <div class="card">\n'
        "      <strong>Current mentor question</strong>\n"
        f"      <p>{_escape_html(question)}</p>\n"
        "    </div>\n"
        '    <div class="card">\n'
        "      <strong>Current intent</strong>\n"
        f"      <p>{_escape_html(answer_summary)}</p>\n"
        "    </div>\n"
        '    <div class="card">\n'
        "      <strong>Answer capture</strong>\n"
        "      <p>Use this local form to capture review answers while the mentor workflow is "
        "running.</p>\n"
        '      <textarea id="answer-input" placeholder="Write the next answer or review note '
        'here."></textarea>\n'
        '      <p><button id="answer-save" type="button">Save Answer</button></p>\n'
        '      <p class="status" id="answer-status">No local answer saved in this session.</p>\n'
        '      <div id="answer-list"></div>\n'
        "    </div>\n"
        '    <div class="card">\n'
        "      <strong>Framework and runtime links</strong>\n"
        "      <ul>\n"
        f"{docs_markup}\n"
        "      </ul>\n"
        "    </div>\n"
        '    <div class="card">\n'
        f"      <strong>Run</strong><p><code>python main.py</code> then open "
        f"<code>{app.url or 'http://127.0.0.1:8765'}</code></p>\n"
        "    </div>\n"
        "    <script>\n"
        "      async function loadState() {\n"
        "        const response = await fetch('/api/state');\n"
        "        if (!response.ok) {\n"
        "          throw new Error('Failed to load app state');\n"
        "        }\n"
        "        return response.json();\n"
        "      }\n"
        "      function renderAnswers(answers) {\n"
        "        const container = document.getElementById('answer-list');\n"
        "        if (!answers.length) {\n"
        "          container.innerHTML = '<p class=\"status\">No saved answers yet.</p>';\n"
        "          return;\n"
        "        }\n"
        "        container.innerHTML = answers.map((item) => {\n"
        "          const created = item.created_at || 'unknown time';\n"
        "          const text = String(item.text || '').replace(/[&<>]/g, (char) => "
        "({'&':'&amp;','<':'&lt;','>':'&gt;'}[char]));\n"
        "          return `<div "
        'class="answer-item"><strong>${created}</strong><p>${text}</p></div>`;\n'
        "        }).join('');\n"
        "      }\n"
        "      async function refresh() {\n"
        "        const state = await loadState();\n"
        "        renderAnswers(state.answers || []);\n"
        "      }\n"
        "      document.getElementById('answer-save').addEventListener('click', async () => {\n"
        "        const input = document.getElementById('answer-input');\n"
        "        const status = document.getElementById('answer-status');\n"
        "        const text = input.value.trim();\n"
        "        if (!text) {\n"
        "          status.textContent = 'Write an answer before saving.';\n"
        "          return;\n"
        "        }\n"
        "        const response = await fetch('/api/answers', {\n"
        "          method: 'POST',\n"
        "          headers: {'Content-Type': 'application/json'},\n"
        "          body: JSON.stringify({text})\n"
        "        });\n"
        "        if (!response.ok) {\n"
        "          status.textContent = 'Failed to save the answer locally.';\n"
        "          return;\n"
        "        }\n"
        "        const saved = await response.json();\n"
        "        input.value = '';\n"
        "        status.textContent = `Saved local answer at ${saved.created_at}.`;\n"
        "        await refresh();\n"
        "      });\n"
        "      refresh().catch(() => {\n"
        "        document.getElementById('answer-status').textContent = 'Unable to load local "
        "answer state.';\n"
        "      });\n"
        "    </script>\n"
        "  </main>\n"
        "</body>\n"
        "</html>\n"
    )


def _render_web_main(app: InstantApp, brief: dict[str, object]) -> str:
    question = str(brief["question"])
    answer = str(brief["answer"])
    return (
        "from __future__ import annotations\n\n"
        "import json\n"
        "import os\n"
        "from datetime import datetime, timezone\n"
        "from http import HTTPStatus\n"
        "from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer\n"
        "from pathlib import Path\n\n"
        "ROOT = Path(__file__).resolve().parent\n"
        "REPO_ROOT = ROOT.parents[1]\n"
        f"APP_ID = {app.app_id!r}\n"
        f"IMPLEMENTATION_FOCUS = {str(brief['implementation_focus'])!r}\n"
        f"QUESTION = {question!r}\n"
        f"ANSWER = {answer!r}\n"
        "ANSWERS_PATH = ROOT / 'mentor-answers.json'\n"
        "BRIEF_PATH = ROOT / 'mentor-brief.json'\n"
        'PORT = int(os.environ.get("INSTANT_APP_PORT", "8765"))\n\n'
        "def load_answers() -> dict[str, object]:\n"
        "    if not ANSWERS_PATH.is_file():\n"
        "        return {'answers': []}\n"
        "    data = json.loads(ANSWERS_PATH.read_text(encoding='utf-8'))\n"
        "    return data if isinstance(data, dict) else {'answers': []}\n\n"
        "def save_answer(text: str) -> dict[str, str]:\n"
        "    payload = load_answers()\n"
        "    answers = payload.get('answers')\n"
        "    if not isinstance(answers, list):\n"
        "        answers = []\n"
        "    item = {\n"
        "        'text': text,\n"
        "        'created_at': datetime.now(timezone.utc).isoformat(),\n"
        "    }\n"
        "    answers.append(item)\n"
        "    payload['answers'] = answers\n"
        "    ANSWERS_PATH.write_text(json.dumps(payload, indent=2, sort_keys=True) + '\\n', "
        "encoding='utf-8')\n"
        "    return item\n\n"
        "def load_brief() -> dict[str, object]:\n"
        "    if not BRIEF_PATH.is_file():\n"
        "        return {}\n"
        "    data = json.loads(BRIEF_PATH.read_text(encoding='utf-8'))\n"
        "    return data if isinstance(data, dict) else {}\n\n"
        "class MentorAppHandler(SimpleHTTPRequestHandler):\n"
        "    def do_GET(self) -> None:\n"
        "        if self.path == '/api/state':\n"
        "            payload = load_brief()\n"
        "            payload['question'] = QUESTION\n"
        "            payload['answer'] = ANSWER\n"
        "            payload['answers'] = load_answers().get('answers', [])\n"
        "            body = json.dumps(payload, indent=2, sort_keys=True).encode('utf-8')\n"
        "            self.send_response(HTTPStatus.OK)\n"
        "            self.send_header('Content-Type', 'application/json; charset=utf-8')\n"
        "            self.send_header('Content-Length', str(len(body)))\n"
        "            self.end_headers()\n"
        "            self.wfile.write(body)\n"
        "            return\n"
        "        return super().do_GET()\n\n"
        "    def do_POST(self) -> None:\n"
        "        if self.path != '/api/answers':\n"
        "            self.send_error(HTTPStatus.NOT_FOUND, 'Unknown API endpoint')\n"
        "            return\n"
        "        length = int(self.headers.get('Content-Length', '0'))\n"
        "        raw = self.rfile.read(length)\n"
        "        data = json.loads(raw.decode('utf-8') or '{}')\n"
        "        text = str(data.get('text', '')).strip()\n"
        "        if not text:\n"
        "            self.send_error(HTTPStatus.BAD_REQUEST, 'Missing answer text')\n"
        "            return\n"
        "        saved = save_answer(text)\n"
        "        body = json.dumps(saved, indent=2, sort_keys=True).encode('utf-8')\n"
        "        self.send_response(HTTPStatus.CREATED)\n"
        "        self.send_header('Content-Type', 'application/json; charset=utf-8')\n"
        "        self.send_header('Content-Length', str(len(body)))\n"
        "        self.end_headers()\n"
        "        self.wfile.write(body)\n\n"
        'if __name__ == "__main__":\n'
        '    server = ThreadingHTTPServer(("127.0.0.1", PORT), MentorAppHandler)\n'
        "    os.chdir(ROOT)\n"
        '    print(f"Serving {APP_ID} at http://127.0.0.1:{PORT}")\n'
        '    print(f"Focus: {IMPLEMENTATION_FOCUS}")\n'
        "    server.serve_forever()\n"
    )


def _render_shell_main(app: InstantApp, brief: dict[str, object]) -> str:
    answer_summary = str(brief["answer_summary"])
    focus = str(brief["implementation_focus"])
    return (
        "from __future__ import annotations\n\n"
        f"APP_ID = {app.app_id!r}\n"
        f"IMPLEMENTATION_FOCUS = {focus!r}\n"
        f"ANSWER_SUMMARY = {answer_summary!r}\n\n"
        "def main() -> None:\n"
        '    print(f"instant shell app: {APP_ID}")\n'
        '    print(f"focus: {IMPLEMENTATION_FOCUS}")\n'
        '    print(f"intent: {ANSWER_SUMMARY}")\n'
        "    print(\"type 'quit' to exit\")\n"
        "    while True:\n"
        '        raw = input("instant-app> ").strip()\n'
        '        if raw in {"quit", "exit"}:\n'
        "            return\n"
        "        if not raw:\n"
        "            continue\n"
        '        print(f"{APP_ID} captured: {raw}")\n\n'
        'if __name__ == "__main__":\n'
        "    main()\n"
    )


def _doc_links(repo_root: Path) -> list[dict[str, str]]:
    candidates = [
        ("Repository README", repo_root / "README.md"),
        ("Mentor Workflow State", repo_root / "mentor-workflow.json"),
        ("Overview Manifesto", repo_root / "docs/00-overview/manifesto.md"),
        ("Overview Principles", repo_root / "docs/00-overview/principles.md"),
        ("Overview Implementation", repo_root / "docs/00-overview/implementation.md"),
    ]
    links: list[dict[str, str]] = []
    for label, path in candidates:
        if path.is_file():
            links.append({"label": label, "href": path.resolve().as_uri()})
    return links


def _escape_html(value: str) -> str:
    return (
        value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )
