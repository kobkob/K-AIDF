from __future__ import annotations

import importlib.resources as pkgres
import json
from typing import Any

import jsonschema
from jsonschema import validators

from .errors import SpecValidationError
from .utils import normalize_rel_path

SCHEMA_PKG = "kaidf_gen.schemas"
SCHEMA_FILE = "kaidf-spec.schema.json"


def load_schema() -> dict[str, Any]:
    schema_path = pkgres.files(SCHEMA_PKG).joinpath(SCHEMA_FILE)
    return json.loads(schema_path.read_text(encoding="utf-8"))


def validate_spec(spec: dict[str, Any]) -> None:
    schema = load_schema()
    validator_cls = validators.validator_for(schema)
    validator_cls.check_schema(schema)
    validator = validator_cls(schema)
    try:
        validator.validate(spec)
    except jsonschema.ValidationError as e:
        path = ".".join([str(p) for p in e.absolute_path]) if e.absolute_path else "<root>"
        raise SpecValidationError(f"Spec validation error at {path}: {e.message}") from e
    _check_duplicate_paths(spec)
    _check_front_matter_targets(spec)
    _check_spec_version(spec["version"])
    _check_one_content_source(spec)
    if "audit_matrix" in spec:
        _check_audit_matrix(spec["audit_matrix"])


# The spec versions this generator understands. A spec naming any other version is refused, so a
# newer format is never read with the rules of an older one.
SUPPORTED_SPEC_VERSIONS = ("1.0",)


def _check_spec_version(version: str) -> None:
    if version not in SUPPORTED_SPEC_VERSIONS:
        supported = ", ".join(SUPPORTED_SPEC_VERSIONS)
        raise SpecValidationError(
            f"Unsupported spec version {version!r}; this generator reads: {supported}"
        )


def _check_one_content_source(spec: dict[str, Any]) -> None:
    """A file takes its body from `content:` or from `inline:`, never from both.

    The schema does not define a precedence between them, so a file that declares both is refused
    rather than letting one silently win.
    """
    for file_spec, where in _declared_files(spec):
        if "content" in file_spec and "inline" in file_spec:
            raise SpecValidationError(
                f"{file_spec['path']} declares both content and inline (in {where}); "
                "keep one of them"
            )


def _declared_files(spec: dict[str, Any]) -> list[tuple[dict[str, Any], str]]:
    declared = [(f, "repo.files") for f in spec["repo"].get("files", [])]
    for index, section in enumerate(spec.get("sections", [])):
        declared.extend(
            (f, f"sections[{index}] ({section['path']})") for f in section.get("files", [])
        )
    return declared


def _check_audit_matrix(matrix: dict[str, Any]) -> None:
    """Points must add up: each dimension to its max, and all dimensions to the total."""
    seen_ids: set[str] = set()
    for dimension in matrix["dimensions"]:
        if dimension["id"] in seen_ids:
            raise SpecValidationError(f"Duplicate audit dimension id {dimension['id']!r}")
        seen_ids.add(dimension["id"])
        check_points = sum(check["points"] for check in dimension["checks"])
        if check_points != dimension["max_points"]:
            raise SpecValidationError(
                f"Audit dimension {dimension['id']!r} checks add up to {check_points} points, "
                f"expected {dimension['max_points']}"
            )
    total = sum(dimension["max_points"] for dimension in matrix["dimensions"])
    if total != matrix["total_points"]:
        raise SpecValidationError(
            f"Audit dimensions add up to {total} points, expected {matrix['total_points']}"
        )


def _output_paths(spec: dict[str, Any]) -> list[tuple[str, str]]:
    """Return (output path, where it is declared) for every file the spec would write."""
    entries: list[tuple[str, str]] = []
    for f in spec["repo"].get("files", []):
        entries.append((normalize_rel_path(f["path"]), "repo.files"))
    for index, section in enumerate(spec.get("sections", [])):
        base = section["path"].rstrip("/") + "/"
        for f in section.get("files", []):
            full = normalize_rel_path(base + f["path"].lstrip("/"))
            entries.append((full, f"sections[{index}] ({section['path']})"))
    return entries


def _check_duplicate_paths(spec: dict[str, Any]) -> None:
    seen: dict[str, str] = {}
    for path, where in _output_paths(spec):
        if path in seen:
            raise SpecValidationError(
                f"Duplicate output path {path!r}: declared in {seen[path]} and again in {where}"
            )
        seen[path] = where


def _check_front_matter_targets(spec: dict[str, Any]) -> None:
    """Only Markdown files take front matter; declaring it on any other file is a spec error."""
    declared = [(f, "repo.files") for f in spec["repo"].get("files", [])]
    for index, section in enumerate(spec.get("sections", [])):
        declared.extend(
            (f, f"sections[{index}] ({section['path']})") for f in section.get("files", [])
        )
    for file_spec, where in declared:
        if file_spec.get("front_matter") and not file_spec["path"].endswith(".md"):
            raise SpecValidationError(
                f"Front matter is only supported for markdown files: {file_spec['path']} "
                f"(declared in {where})"
            )
