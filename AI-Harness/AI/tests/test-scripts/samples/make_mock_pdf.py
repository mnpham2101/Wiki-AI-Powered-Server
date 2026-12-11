"""Write a small multi-page text PDF using only the standard library.

Usage (from AI-Harness/):
    .\\.venv\\Scripts\\python AI\\tests\\test-scripts\\samples\\make_mock_pdf.py

Output: AI/tests/test-assets/p2-parsers/quarterly-safety-report.pdf
Each page carries distinctive fictional facts so parser tests can assert them per page.
"""
from pathlib import Path

PAGES = [
    [
        "Skylark Fleet Quarterly Safety Report",
        "Report code QSR-2026-Q3 (fictional test data).",
        "Incident rate: 0.42 per 1000 flight hours.",
        "Fleet size this quarter: 64 HX-42 drones.",
    ],
    [
        "Section 2 - Battery Findings",
        "Battery recall batch B-5519 affects 12 Volta-9 packs.",
        "Swollen cells were found at depot Kestrel-East.",
    ],
    [
        "Section 3 - Audit Plan",
        "Next external audit: 14 March 2027.",
        "Lead auditor: Teodor Brandvold, licence AUD-8842.",
    ],
]

OUT = Path(__file__).resolve().parents[2] / "test-assets" / "p2-parsers" / "quarterly-safety-report.pdf"


def _escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _content_stream(lines: list[str]) -> bytes:
    ops = ["BT", "/F1 14 Tf", "72 760 Td", "18 TL"]
    for i, line in enumerate(lines):
        ops.append(f"({_escape(line)}) Tj" if i == 0 else f"T* ({_escape(line)}) Tj")
    ops.append("ET")
    return "\n".join(ops).encode("latin-1")


def build_pdf(pages: list[list[str]]) -> bytes:
    n = len(pages)
    # Object numbers: 1 catalog, 2 pages, 3 font, then (page, content) pairs.
    page_ids = [4 + 2 * i for i in range(n)]
    objects: dict[int, bytes] = {
        1: b"<< /Type /Catalog /Pages 2 0 R >>",
        2: f"<< /Type /Pages /Kids [{' '.join(f'{p} 0 R' for p in page_ids)}] /Count {n} >>".encode(),
        3: b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    }
    for i, lines in enumerate(pages):
        page_id, content_id = page_ids[i], page_ids[i] + 1
        stream = _content_stream(lines)
        objects[page_id] = (
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 3 0 R >> >> /Contents {content_id} 0 R >>"
        ).encode()
        objects[content_id] = b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream"

    out = bytearray(b"%PDF-1.4\n")
    offsets = {}
    for num in sorted(objects):
        offsets[num] = len(out)
        out += f"{num} 0 obj\n".encode() + objects[num] + b"\nendobj\n"
    xref_pos = len(out)
    size = max(objects) + 1
    out += f"xref\n0 {size}\n".encode()
    out += b"0000000000 65535 f \n"
    for num in range(1, size):
        out += f"{offsets[num]:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {size} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    return bytes(out)


if __name__ == "__main__":
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(build_pdf(PAGES))
    print(f"wrote {OUT} ({OUT.stat().st_size} bytes, {len(PAGES)} pages)")
