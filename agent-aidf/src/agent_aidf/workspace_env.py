"""Read the K-AIDF workspace `.env` the way the shell scripts do, so `kob` sees the same settings
whether it is started from `make` or directly.

The workspace is found by walking up from a start directory (the current directory by default) to
the first folder that holds the workspace marker, `docker-compose.local.yml`. The environment
variable `KAIDF_WORKSPACE_ROOT` names a workspace explicitly and wins over the walk.

Precedence: a variable already set in the environment is never overwritten. An empty variable
counts as unset, as it does for the shell scripts (`${NAME:-default}`).
"""

from __future__ import annotations

import os
from pathlib import Path

WORKSPACE_MARKER = "docker-compose.local.yml"
ENV_FILENAME = ".env"
WORKSPACE_ROOT_ENV = "KAIDF_WORKSPACE_ROOT"


def find_workspace_root(start: Path | None = None) -> Path | None:
    explicit = os.environ.get(WORKSPACE_ROOT_ENV, "").strip()
    if explicit:
        candidate = Path(explicit).expanduser().resolve()
        return candidate if (candidate / WORKSPACE_MARKER).is_file() else None
    current = (start or Path.cwd()).resolve()
    for folder in (current, *current.parents):
        if (folder / WORKSPACE_MARKER).is_file():
            return folder
    return None


def parse_env_file(text: str) -> dict[str, str]:
    """KEY=VALUE lines. Blank lines and lines starting with '#' are skipped; an optional leading
    'export' is allowed; one pair of matching quotes around the value is removed."""
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator or not key:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        values[key] = value
    return values


def load_workspace_env(start: Path | None = None) -> Path | None:
    """Load the workspace `.env` into os.environ. Returns the file read, or None when there is no
    workspace or no `.env` in it."""
    root = find_workspace_root(start)
    if root is None:
        return None
    env_file = root / ENV_FILENAME
    if not env_file.is_file():
        return None
    for key, value in parse_env_file(env_file.read_text(encoding="utf-8")).items():
        if not os.environ.get(key):
            os.environ[key] = value
    return env_file
