"""The default scaffold ships one complete golden example per Basic phase, in the template shape."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from kaidf_gen.generator import GenerateOptions, generate

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "src" / "kaidf_gen" / "templates" / "library" / "docs"

PHASES = {
    "01_intent_constraints": "ICB",
    "02_discovery_mapping": "system-map",
    "03_design_simulation": "blueprint",
    "04_execution_instrumentation": "instrumentation-plan",
    "05_verification_transfer": "verification-report",
}
FRONT_MATTER_FIELDS = ("id", "title", "document_class", "phase", "visibility", "status")
PENDING = re.compile(r"\b(TODO|TBD|FIXME)\b")
SECTION = re.compile(r"^## (.+)$", re.MULTILINE)


@pytest.fixture(scope="module")
def scaffold(tmp_path_factory) -> Path:
    spec = yaml.safe_load((ROOT / "specs" / "kaidf.default.yaml").read_text(encoding="utf-8"))
    out = tmp_path_factory.mktemp("scaffold")
    return generate(spec, out, GenerateOptions())


def _front_matter(text: str) -> dict:
    assert text.startswith("---\n"), "a golden example starts with front matter"
    block = text.split("---\n", 2)[1]
    return yaml.safe_load(block)


@pytest.mark.parametrize("phase", sorted(PHASES))
def test_each_phase_ships_a_golden_example(scaffold: Path, phase: str) -> None:
    examples = sorted((scaffold / "docs" / phase / "examples").glob("golden-*.md"))

    assert len(examples) == 1, phase


@pytest.mark.parametrize("phase", sorted(PHASES))
def test_the_golden_example_carries_front_matter_v2(scaffold: Path, phase: str) -> None:
    example = next((scaffold / "docs" / phase / "examples").glob("golden-*.md"))
    meta = _front_matter(example.read_text(encoding="utf-8"))

    for field in FRONT_MATTER_FIELDS:
        assert meta.get(field), (phase, field)
    assert meta["phase"] == phase


@pytest.mark.parametrize("phase", sorted(PHASES))
def test_the_golden_example_has_every_section_of_its_template(scaffold: Path, phase: str) -> None:
    template = (LIBRARY / phase / "templates" / f"{PHASES[phase]}.md").read_text(encoding="utf-8")
    example = next((scaffold / "docs" / phase / "examples").glob("golden-*.md"))
    text = example.read_text(encoding="utf-8")

    wanted = SECTION.findall(template)
    present = SECTION.findall(text)
    assert wanted, phase
    assert [section for section in wanted if section in present] == wanted


@pytest.mark.parametrize("phase", sorted(PHASES))
def test_the_golden_example_has_no_pending_marker(scaffold: Path, phase: str) -> None:
    example = next((scaffold / "docs" / phase / "examples").glob("golden-*.md"))

    assert not PENDING.search(example.read_text(encoding="utf-8"))
