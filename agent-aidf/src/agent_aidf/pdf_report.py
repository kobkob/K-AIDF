"""A dependency-free PDF writer for executive reports.

It emits PDF 1.4 with the standard Helvetica and Helvetica-Bold fonts (no font embedding), so the
file needs no external renderer, daemon, or package. Text is wrapped to the page, paginated, and
numbered in the footer. Output is deterministic: the same rows always produce the same bytes.

Scope. Plain text only, Latin text (cp1252 characters; anything else becomes ``?``). Not a layout
engine: it is for reports made of headings, paragraphs and simple lists.
"""

from __future__ import annotations

import textwrap
from collections.abc import Sequence

PAGE_WIDTH = 595
PAGE_HEIGHT = 842
MARGIN_X = 56
TOP_Y = PAGE_HEIGHT - 64
BOTTOM_Y = 64
USABLE_WIDTH = PAGE_WIDTH - 2 * MARGIN_X
# Average Helvetica glyph width as a fraction of the font size. Slightly generous, so wrapped lines
# do not run past the right margin.
_GLYPH_EM = 0.55

Row = tuple[str, int, bool]  # (text, font size in points, bold)


def _pdf_string(text: str) -> bytes:
    encoded = text.encode("cp1252", errors="replace")
    escaped = encoded.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    return b"(" + escaped + b")"


def _wrap(text: str, size: int) -> list[str]:
    width = max(20, int(USABLE_WIDTH / (size * _GLYPH_EM)))
    if not text.strip():
        return [""]
    # Keep leading indentation (lists) on wrapped lines too.
    indent = len(text) - len(text.lstrip(" "))
    body = textwrap.wrap(text.strip(), width=width - indent) or [""]
    return [" " * indent + line for line in body]


def _paginate(rows: Sequence[Row]) -> list[list[tuple[str, int, bool, float]]]:
    """Place each wrapped line on a page: (text, size, bold, baseline y)."""
    pages: list[list[tuple[str, int, bool, float]]] = [[]]
    y = TOP_Y
    for text, size, bold in rows:
        leading = size + 5
        for line in _wrap(text, size):
            if y - leading < BOTTOM_Y:
                pages.append([])
                y = TOP_Y
            y -= leading
            pages[-1].append((line, size, bold, y))
        if not text.strip():
            # A blank row is a gap, not an empty line of text.
            y -= size * 0.5
    return pages


def _page_content(lines: list[tuple[str, int, bool, float]], number: int, total: int) -> bytes:
    parts: list[bytes] = []
    for text, size, bold, y in lines:
        font = b"/F2" if bold else b"/F1"
        if not text:
            continue
        parts.append(
            b"BT "
            + font
            + b" "
            + str(size).encode()
            + b" Tf "
            + f"{MARGIN_X} {y:.2f} Td ".encode()
            + _pdf_string(text)
            + b" Tj ET\n"
        )
    footer = f"Page {number} of {total}"
    parts.append(
        b"BT /F1 8 Tf "
        + f"{PAGE_WIDTH - MARGIN_X - len(footer) * 4.4:.2f} 36 Td ".encode()
        + _pdf_string(footer)
        + b" Tj ET\n"
    )
    return b"".join(parts)


def render_pdf(rows: Sequence[Row], *, title: str = "KAIDF-AMM Report") -> bytes:
    """Render ``rows`` as a complete PDF document and return its bytes."""
    pages = _paginate(rows) if rows else [[]]
    count = len(pages)

    # Object numbers: 1 catalog, 2 page tree, 3 regular font, 4 bold font, 5 info, then a
    # (page, content stream) pair per page.
    objects: dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        4: (
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold "
            b"/Encoding /WinAnsiEncoding >>"
        ),
        5: b"<< /Title " + _pdf_string(title) + b" /Producer (agent-aidf) >>",
    }
    kids = []
    for index, lines in enumerate(pages):
        page_id = 6 + 2 * index
        content_id = page_id + 1
        kids.append(f"{page_id} 0 R")
        content = _page_content(lines, index + 1, count)
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {PAGE_WIDTH} {PAGE_HEIGHT}] "
            f"/Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {content_id} 0 R >>"
        ).encode()
        objects[content_id] = (
            f"<< /Length {len(content)} >>\nstream\n".encode() + content + b"endstream"
        )
    objects[2] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {count} >>".encode()

    size = max(objects) + 1
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: dict[int, int] = {}
    for number in sorted(objects):
        offsets[number] = len(out)
        out += f"{number} 0 obj\n".encode() + objects[number] + b"\nendobj\n"
    xref_at = len(out)
    out += f"xref\n0 {size}\n".encode()
    out += b"0000000000 65535 f \n"
    for number in range(1, size):
        # Every xref entry is exactly 20 bytes, as the format requires.
        out += f"{offsets[number]:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {size} /Root 1 0 R /Info 5 0 R >>\nstartxref\n{xref_at}\n%%EOF\n"
    ).encode()
    return bytes(out)
