"""The KAIDF-AMM scorecard as a structured, verifiable document.

``audit.run_audit`` scores a repository out of 100 across five dimensions. This module turns that
result into the executive scorecard: the total and per-dimension breakdown, the canonical maturity
level, the priority gaps (failing checks, most severe and most costly first), and an integrity
block. The integrity block seals the rest of the document with a crypto-agility envelope, so a
reader can tell whether a stored scorecard was edited after it was produced.

Nothing here reads the repository again: it works on an ``AuditResult``.
"""

from __future__ import annotations

from typing import Any

from .audit import SEVERITY_ORDER, AuditResult
from .crypto_agility import canonical_json, parse_envelope, seal

SCHEMA = "kaidf-amm-scorecard/1"
INTEGRITY_CANONICAL = "json-sorted-keys-utf8"


def build_scorecard(result: AuditResult) -> dict[str, Any]:
    """The scorecard for ``result`` as a JSON-ready dict, sealed with an integrity envelope."""
    dimensions = [
        {
            "id": dimension.id,
            "name": dimension.name,
            "points": dimension.points,
            "max_points": dimension.max_points,
            "percent": _percent(dimension.points, dimension.max_points),
        }
        for dimension in result.dimensions
    ]
    gaps = _priority_gaps(result)
    body: dict[str, Any] = {
        "schema": SCHEMA,
        "repo_path": result.repo_path,
        "scaffold_path": result.scaffold_path,
        "score": result.score,
        "max_score": result.max_score,
        "maturity_level": result.tier,
        "dimensions": dimensions,
        "priority_gaps": gaps,
    }
    return seal_card(body)


def seal_card(body: dict[str, Any]) -> dict[str, Any]:
    """``body`` plus the integrity block that seals it. The block is excluded from the digest."""
    envelope = seal(canonical_json(body))
    return {
        **body,
        "integrity": {
            "canonical": INTEGRITY_CANONICAL,
            "envelope": envelope.to_dict(),
        },
    }


def verify_scorecard(card: dict[str, Any]) -> bool:
    """True when the scorecard's envelope matches its content. A legacy or edited card fails."""
    integrity = card.get("integrity")
    if not isinstance(integrity, dict) or integrity.get("canonical") != INTEGRITY_CANONICAL:
        return False
    try:
        envelope = parse_envelope(integrity.get("envelope"))
    except ValueError:
        return False
    body = {key: value for key, value in card.items() if key != "integrity"}
    return envelope.verify(canonical_json(body))


def _percent(points: int, max_points: int) -> int:
    return round(100 * points / max_points) if max_points else 0


def _priority_gaps(result: AuditResult) -> list[dict[str, Any]]:
    """Failing checks, most severe first, then the most points recoverable first."""
    gaps = []
    for dimension in result.dimensions:
        for check in dimension.checks:
            missing = check.max_points - check.points
            if missing <= 0:
                continue
            gaps.append(
                {
                    "check": check.id,
                    "title": check.title,
                    "dimension": dimension.id,
                    "severity": check.severity,
                    "missing_points": missing,
                    "remediation": check.remediation,
                }
            )
    gaps.sort(
        key=lambda gap: (
            SEVERITY_ORDER.index(gap["severity"]),
            -gap["missing_points"],
            gap["check"],
        )
    )
    return gaps


def render_scorecard_markdown(card: dict[str, Any]) -> str:
    """The scorecard as Markdown: the summary, the breakdown, and the priority gaps."""
    lines = [
        "# KAIDF-AMM Scorecard",
        "",
        f"- **Score:** {card['score']} / {card['max_score']}",
        f"- **Maturity level:** {card['maturity_level']}",
        f"- **Repository:** `{card['repo_path']}`",
        f"- **Integrity:** {'verified' if verify_scorecard(card) else 'NOT verified'}",
        "",
        "## Breakdown",
        "",
        "| Dimension | Points | Percent |",
        "| --- | ---: | ---: |",
    ]
    for dimension in card["dimensions"]:
        lines.append(
            f"| {dimension['name']} | {dimension['points']} / {dimension['max_points']} "
            f"| {dimension['percent']}% |"
        )
    lines += ["", "## Priority gaps", ""]
    if not card["priority_gaps"]:
        lines.append("No gaps: every check passes.")
    for index, gap in enumerate(card["priority_gaps"], start=1):
        lines.append(
            f"{index}. **{gap['title']}** ({gap['severity']}, -{gap['missing_points']} pts): "
            f"{gap['remediation']}"
        )
    return "\n".join(lines) + "\n"


def scorecard_pdf_lines(card: dict[str, Any]) -> list[tuple[str, int, bool]]:
    """(text, font size, bold) rows for the executive PDF. Plain text only."""
    rows: list[tuple[str, int, bool]] = [
        ("KAIDF-AMM Scorecard", 18, True),
        (
            f"Score: {card['score']} / {card['max_score']}   Maturity: {card['maturity_level']}",
            12,
            True,
        ),
        (f"Repository: {card['repo_path']}", 10, False),
        (
            f"Integrity: {'verified' if verify_scorecard(card) else 'NOT verified'} "
            f"({card['integrity']['canonical']})",
            10,
            False,
        ),
        ("", 10, False),
        ("Breakdown by dimension", 13, True),
    ]
    for dimension in card["dimensions"]:
        rows.append(
            (
                f"  {dimension['name']}: {dimension['points']} / {dimension['max_points']} "
                f"({dimension['percent']}%)",
                10,
                False,
            )
        )
    rows += [("", 10, False), ("Priority gaps", 13, True)]
    if not card["priority_gaps"]:
        rows.append(("  No gaps: every check passes.", 10, False))
    for index, gap in enumerate(card["priority_gaps"], start=1):
        rows.append(
            (
                f"{index}. {gap['title']} [{gap['severity']}, -{gap['missing_points']} pts]",
                10,
                True,
            )
        )
        rows.append((f"   {gap['remediation']}", 10, False))
    return rows
