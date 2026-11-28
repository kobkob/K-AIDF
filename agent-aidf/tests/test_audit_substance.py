"""Substantive audit checks: an artifact must hold the content its dimension asks for, and a CI
workflow must run tests or lint. Presence alone no longer earns the points."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_aidf.audit import DIMENSION_SPECS, SUBSTANCE, run_audit

# Checks whose points depend on what a file says or does, not only on whether it exists.
CONTENT_CHECKS = set(SUBSTANCE) | {
    "ci-workflows",
    "no-credentials",
    "front-matter-v2",
    "skills-manifest",
    "specs-parse",
    "budget-caps",
    "local-fallback",
}


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _check(root: Path, check_id: str):
    for dimension in run_audit(root).dimensions:
        for check in dimension.checks:
            if check.id == check_id:
                return check
    raise AssertionError(check_id)


def test_every_dimension_has_at_least_one_content_check() -> None:
    for dimension_id, _name, checks in DIMENSION_SPECS:
        ids = {check_id for check_id, _title, _points, _fn in checks}
        assert ids & CONTENT_CHECKS, dimension_id


def test_a_ci_workflow_that_runs_no_tests_or_lint_earns_nothing(tmp_path: Path) -> None:
    _write(
        tmp_path / ".github/workflows/build.yml",
        "jobs:\n  build:\n    steps:\n      - run: echo hello\n",
    )

    check = _check(tmp_path, "ci-workflows")

    assert check.points == 0
    assert "neither tests nor lint" in check.detail
    assert "tests or the linter" in check.remediation


def test_a_ci_workflow_that_runs_pytest_or_ruff_earns_the_points(tmp_path: Path) -> None:
    _write(tmp_path / ".github/workflows/ci.yml", "steps:\n  - run: ruff check .\n")

    assert _check(tmp_path, "ci-workflows").points == 10


@pytest.mark.parametrize(
    ("relative", "check_id", "content", "reason"),
    [
        (
            ".kaidf/policy/pii-masking-rules.yaml",
            "pii-masking-rules",
            "rules:\n  - field: email\n",
            "rules[0] needs mask",
        ),
        (
            ".kaidf/policy/hitl-config.yaml",
            "hitl-config",
            "review_required:\n  - decision: publish\n",
            "review_required[0] needs reviewer_role",
        ),
        (
            "docs/20-ethical-model/risk-assessment.json",
            "risk-assessment",
            '{"risks": [{"id": "R1", "level": "low"}]}',
            "risks[0] needs mitigation",
        ),
        (
            "docs/20-ethical-model/explicability-schema.json",
            "explicability-schema",
            '{"decision_types": [{"name": "publish", "explanation": "  "}]}',
            "decision_types[0] needs explanation",
        ),
        (
            "data/manifests/dataset-audit.yaml",
            "dataset-audit",
            "datasets:\n  - id: demo\n",
            "datasets[0] needs audit_status",
        ),
    ],
)
def test_a_row_without_its_required_fields_is_named_and_earns_nothing(
    tmp_path: Path, relative: str, check_id: str, content: str, reason: str
) -> None:
    _write(tmp_path / relative, content)

    check = _check(tmp_path, check_id)

    assert check.points == 0
    assert reason in check.detail
    assert "Complete" in check.remediation


def test_a_placeholder_still_gets_the_placeholder_wording(tmp_path: Path) -> None:
    _write(tmp_path / ".kaidf/policy/pii-masking-rules.yaml", "placeholder: true\nrules: []\n")

    check = _check(tmp_path, "pii-masking-rules")

    assert check.points == 0
    assert "placeholder" in check.remediation.lower()
    assert "Complete" not in check.remediation
