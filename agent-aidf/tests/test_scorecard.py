"""KAIDF-AMM scorecard (0-100, breakdown, priority gaps, integrity) and the PDF executive report."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

from agent_aidf.audit import AuditResult, CheckResult, DimensionResult, run_audit
from agent_aidf.cli.main import main
from agent_aidf.pdf_report import render_pdf
from agent_aidf.scorecard import (
    SCHEMA,
    build_scorecard,
    render_scorecard_markdown,
    scorecard_pdf_lines,
    verify_scorecard,
)


def _check(check_id: str, max_points: int, points: int, severity: str = "high") -> CheckResult:
    return CheckResult(
        id=check_id,
        title=f"title of {check_id}",
        max_points=max_points,
        points=points,
        detail="",
        remediation=f"fix {check_id}",
        severity=severity,  # type: ignore[arg-type]
    )


def _result(*checks_per_dimension: tuple[CheckResult, ...]) -> AuditResult:
    dimensions = tuple(
        DimensionResult(
            id=f"dim{i}",
            name=f"Dimension {i}",
            max_points=sum(c.max_points for c in checks),
            checks=checks,
        )
        for i, checks in enumerate(checks_per_dimension)
    )
    return AuditResult(repo_path="/repo", dimensions=dimensions, scaffold_path="/repo/.kaidf")


def _mixed() -> AuditResult:
    return _result(
        (_check("a", 10, 10), _check("b", 10, 0, "critical")),
        (_check("c", 10, 5, "low"), _check("d", 10, 0, "high")),
    )


def _pdf_xref_offsets(pdf: bytes) -> tuple[int, list[int]]:
    """The startxref value and the byte offsets the xref table lists for objects 1..n."""
    start = int(re.search(rb"startxref\n(\d+)\n%%EOF\n\Z", pdf).group(1))
    table = pdf[start:].split(b"\n")
    count = int(table[1].split()[1])
    offsets = [int(table[2 + i][:10]) for i in range(1, count)]
    return start, offsets


# ---- scorecard ------------------------------------------------------------------------------


def test_score_is_between_zero_and_one_hundred_for_an_empty_repository(tmp_path: Path) -> None:
    card = build_scorecard(run_audit(tmp_path))

    assert card["schema"] == SCHEMA
    assert 0 <= card["score"] <= 100
    assert card["max_score"] == 100
    assert card["score"] == 0
    assert card["maturity_level"] == "Non-Compliant / Unrated"
    assert verify_scorecard(card)


def test_breakdown_adds_up_to_the_total_score() -> None:
    card = build_scorecard(_mixed())

    assert [d["points"] for d in card["dimensions"]] == [10, 5]
    assert sum(d["points"] for d in card["dimensions"]) == card["score"] == 15
    assert [d["percent"] for d in card["dimensions"]] == [50, 25]


def test_priority_gaps_list_failing_checks_most_severe_first() -> None:
    card = build_scorecard(_mixed())

    assert [g["check"] for g in card["priority_gaps"]] == ["b", "d", "c"]
    assert card["priority_gaps"][0]["severity"] == "critical"
    assert card["priority_gaps"][0]["missing_points"] == 10
    assert card["priority_gaps"][2]["missing_points"] == 5


def test_a_fully_passing_repository_has_no_gaps() -> None:
    card = build_scorecard(_result((_check("a", 10, 10),)))

    assert card["score"] == card["max_score"] == 10
    assert card["priority_gaps"] == []
    assert "No gaps" in render_scorecard_markdown(card)


def test_editing_a_sealed_scorecard_breaks_its_integrity() -> None:
    card = build_scorecard(_mixed())
    assert verify_scorecard(card)

    edited = json.loads(json.dumps(card))
    edited["score"] = 100
    assert not verify_scorecard(edited)


def test_a_scorecard_without_an_envelope_does_not_verify() -> None:
    card = build_scorecard(_mixed())
    del card["integrity"]
    assert not verify_scorecard(card)


def test_markdown_names_the_score_and_the_top_gap() -> None:
    text = render_scorecard_markdown(build_scorecard(_mixed()))

    assert "**Score:** 15 / 40" in text
    assert "| Dimension 0 | 10 / 20 | 50% |" in text
    assert "1. **title of b**" in text


# ---- PDF ------------------------------------------------------------------------------------


def test_pdf_starts_with_the_magic_bytes_and_ends_with_eof(tmp_path: Path) -> None:
    data = render_pdf(scorecard_pdf_lines(build_scorecard(_mixed())))
    target = tmp_path / "scorecard.pdf"
    target.write_bytes(data)

    written = target.read_bytes()
    assert written.startswith(b"%PDF-")
    assert written.rstrip().endswith(b"%%EOF")


def test_pdf_xref_points_at_every_object() -> None:
    pdf = render_pdf(scorecard_pdf_lines(build_scorecard(_mixed())))

    start, offsets = _pdf_xref_offsets(pdf)

    assert pdf[start : start + 4] == b"xref"
    for number, offset in enumerate(offsets, start=1):
        assert pdf[offset:].startswith(f"{number} 0 obj".encode())


def test_long_reports_paginate_and_number_their_pages() -> None:
    rows = [(f"line {i} " + "word " * 30, 10, False) for i in range(200)]
    pdf = render_pdf(rows)

    count = re.search(rb"/Count (\d+)", pdf)
    assert count is not None and int(count.group(1)) > 1
    assert b"Page 1 of" in pdf


def test_text_is_escaped_and_unsupported_characters_do_not_break_the_file() -> None:
    pdf = render_pdf([("paren (x) back \\ slash 日本", 10, False)])

    assert b"\\(x\\)" in pdf
    assert b"back \\\\ slash" in pdf
    assert pdf.startswith(b"%PDF-")


def test_an_empty_report_is_still_a_valid_document() -> None:
    pdf = render_pdf([])
    assert pdf.startswith(b"%PDF-") and b"/Count 1" in pdf


# ---- CLI ------------------------------------------------------------------------------------


def _run(monkeypatch, capsys, *args: str) -> tuple[int, str, str]:
    monkeypatch.setattr(sys, "argv", ["kob", "audit", *args])
    code = main()
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_cli_scorecard_json_is_sealed(tmp_path: Path, monkeypatch, capsys) -> None:
    code, out, _ = _run(monkeypatch, capsys, str(tmp_path), "--format", "scorecard")

    assert code == 0
    card = json.loads(out)
    assert verify_scorecard(card)
    assert 0 <= card["score"] <= 100


def test_cli_scorecard_markdown_to_a_file(tmp_path: Path, monkeypatch, capsys) -> None:
    target = tmp_path / "card.md"
    code, _, _ = _run(
        monkeypatch,
        capsys,
        str(tmp_path),
        "--format",
        "scorecard",
        "--markdown",
        "--output",
        str(target),
    )

    assert code == 0
    assert target.read_text(encoding="utf-8").startswith("# KAIDF-AMM Scorecard")


def test_cli_pdf_writes_a_pdf_file(tmp_path: Path, monkeypatch, capsys) -> None:
    target = tmp_path / "executive.pdf"
    code, _, err = _run(
        monkeypatch, capsys, str(tmp_path), "--format", "pdf", "--output", str(target)
    )

    assert code == 0
    assert target.read_bytes().startswith(b"%PDF-")
    assert "PDF scorecard written" in err


def test_cli_pdf_without_output_is_a_usage_error(tmp_path: Path, monkeypatch, capsys) -> None:
    code, _, err = _run(monkeypatch, capsys, str(tmp_path), "--format", "pdf")

    assert code == 2
    assert "needs --output" in err


def test_cli_markdown_needs_the_scorecard_format(tmp_path: Path, monkeypatch, capsys) -> None:
    code, _, err = _run(monkeypatch, capsys, str(tmp_path), "--markdown")

    assert code == 2
    assert "needs --format scorecard" in err


def test_cli_json_flag_cannot_contradict_format(tmp_path: Path, monkeypatch, capsys) -> None:
    code, _, err = _run(monkeypatch, capsys, str(tmp_path), "--json", "--format", "pdf")

    assert code == 2
    assert "cannot be combined" in err


@pytest.mark.parametrize("fmt", ["text", "json"])
def test_existing_formats_are_unchanged(tmp_path: Path, monkeypatch, capsys, fmt: str) -> None:
    code, out, _ = _run(monkeypatch, capsys, str(tmp_path), "--format", fmt)

    assert code == 0
    if fmt == "json":
        assert json.loads(out)["score"] == 0
