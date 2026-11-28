"""File sources and the spec version: one source per file, and only versions the generator reads."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest
import yaml

from kaidf_gen.errors import SpecValidationError
from kaidf_gen.schema import SUPPORTED_SPEC_VERSIONS, validate_spec

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SPEC = ROOT / "specs" / "kaidf.default.yaml"
PACKAGED_SPEC = ROOT / "src" / "kaidf_gen" / "specs" / "kaidf.default.yaml"


def _spec() -> dict:
    return copy.deepcopy(yaml.safe_load(DEFAULT_SPEC.read_text(encoding="utf-8")))


def test_the_default_spec_is_valid() -> None:
    validate_spec(_spec())


def test_a_file_with_both_content_and_inline_is_refused() -> None:
    spec = _spec()
    spec["repo"]["files"][0]["inline"] = "also here"
    spec["repo"]["files"][0].setdefault("content", "library:docs/00-overview/kaidf.md")

    with pytest.raises(SpecValidationError, match="declares both content and inline"):
        validate_spec(spec)


def test_a_file_with_only_inline_is_accepted() -> None:
    spec = _spec()
    spec["repo"]["files"].append({"path": "NOTES.txt", "inline": "plain text"})

    validate_spec(spec)


def test_a_section_file_with_both_sources_is_refused() -> None:
    spec = _spec()
    section_file = spec["sections"][0]["files"][0]
    section_file["content"] = "library:docs/00-overview/kaidf.md"
    section_file["inline"] = "conflict"

    with pytest.raises(SpecValidationError, match="declares both content and inline"):
        validate_spec(spec)


def test_an_unsupported_spec_version_is_refused() -> None:
    spec = _spec()
    spec["version"] = "2.0"

    with pytest.raises(SpecValidationError, match="Unsupported spec version '2.0'"):
        validate_spec(spec)


def test_the_supported_versions_include_the_default_spec_version() -> None:
    assert _spec()["version"] in SUPPORTED_SPEC_VERSIONS


def test_the_packaged_default_spec_matches_the_repository_copy() -> None:
    assert PACKAGED_SPEC.read_text(encoding="utf-8") == DEFAULT_SPEC.read_text(encoding="utf-8")
