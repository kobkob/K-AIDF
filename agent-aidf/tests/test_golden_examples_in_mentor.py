"""`kob init` ships golden examples, and the mentor's prompt for each phase carries them."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_aidf import generator_bridge as bridge
from agent_aidf.artifacts import grounding_block
from agent_aidf.mentor import MentorState, _build_mentor_prompt, _phase_by_order
from agent_aidf.project import init_project_repo

REPO_GENERATOR = Path(__file__).resolve().parents[2] / "kobkob-kaidf-generator"
PHASES = (
    "01_intent_constraints",
    "02_discovery_mapping",
    "03_design_simulation",
    "04_execution_instrumentation",
    "05_verification_transfer",
)


@pytest.mark.skipif(
    not (REPO_GENERATOR / "src" / "kaidf_gen" / "__init__.py").is_file(),
    reason="the kobkob-kaidf-generator checkout is not present",
)
def test_kob_init_ships_a_golden_example_that_reaches_the_mentor_prompt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv(bridge.GENERATOR_DIR_ENV, str(REPO_GENERATOR))
    project = tmp_path / "demo"
    project.mkdir()

    scaffold = init_project_repo(project)

    for phase in PHASES:
        examples = sorted((scaffold / "docs" / phase / "examples").glob("golden-*.md"))
        assert len(examples) == 1, phase

        block = grounding_block(scaffold, phase)
        assert f"Golden example, {examples[0].name}" in block, phase

        prompt = _build_mentor_prompt(
            [],
            MentorState(),
            pending_question="Describe the deliverable.",
            phase=_phase_by_order(PHASES.index(phase) + 1),
            phase_dir=phase,
            answer="",
            profile_context="",
            grounding=block,
        )
        assert f"Golden example, {examples[0].name}" in prompt, phase
        assert "Synthetic golden example" in prompt, phase
