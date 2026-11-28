"""The machine-readable contract example mirrors what the default spec actually generates."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "specs" / "contract.example.yaml"
DEFAULT_SPEC = ROOT / "specs" / "kaidf.default.yaml"


def _example() -> dict:
    return yaml.safe_load(EXAMPLE.read_text(encoding="utf-8"))


def _default_spec() -> dict:
    return yaml.safe_load(DEFAULT_SPEC.read_text(encoding="utf-8"))


def _generated_root_directories(spec: dict) -> set[str]:
    """The first path component of every output directory the default spec writes."""
    roots: set[str] = set()
    for section in spec.get("sections", []):
        roots.add(section["path"].strip("/").split("/")[0])
    return roots


def _generated_packs(spec: dict) -> set[str]:
    packs: set[str] = set()
    for section in spec.get("sections", []):
        for file_spec in section.get("files", []):
            pack = (file_spec.get("front_matter") or {}).get("pack")
            if pack:
                packs.add(pack)
    return packs


def test_the_example_declares_version_2() -> None:
    assert _example()["contract_version"] == 2


def test_the_example_lists_data_as_a_required_root() -> None:
    required = _example()["repository"]["required_directories"]

    assert any(path.split("/")[0] == "data" for path in required)


def _example_root_directories(example: dict) -> set[str]:
    """Root directories the example names, from its directory lists and governance paths."""
    repository = example["repository"]
    paths: list[str] = []
    paths += repository.get("required_directories", [])
    paths += repository.get("optional_directories", [])
    for group in example.get("governance_artifacts", {}).values():
        paths += group
    for pack in example.get("audit_packs", {}).values():
        paths.append(pack["root"])
    return {path.split("/")[0] for path in paths}


def test_every_root_directory_the_default_spec_generates_appears_in_the_example() -> None:
    generated = _generated_root_directories(_default_spec())

    assert generated <= _example_root_directories(_example()), (
        generated - _example_root_directories(_example())
    )


def test_every_pack_the_default_spec_generates_appears_in_the_example() -> None:
    packs = _generated_packs(_default_spec())
    assert packs, "the default spec is expected to generate at least one pack"
    example = _example()
    declared = set(example.get("audit_packs", {})) | set(
        example.get("doctrine_package", {}).get("additive_packs", {})
    )

    assert packs <= declared, packs - declared


def test_the_kaidf_amm_pack_is_declared_with_its_audit_matrix() -> None:
    example = _example()

    amm = example["audit_packs"]["kaidf-amm"]
    assert amm["root"] == "docs/30-kaidf-amm"
    assert amm["audit_matrix"]["version"] == "1.0"
    assert amm["audit_matrix"]["total_points"] == 100
