"""Regular expressions (stdlib re) that find non-prose blocks in raw markdown."""
import re

HEADING_RE = re.compile(r"^#{1,6} [^\n]+", re.M)

IMAGE_RE = re.compile(
    r"!\[(?P<alt>[^\]]*)\]\((?P<src>[^)\s]+)(?:\s+\"[^\"]*\")?\)"   # ![alt](src "title")
    r"|(?P<svg><svg\b.*?</svg>)",                                   # inline <svg>…</svg>
    re.S | re.I,
)
SVG_TITLE_RE = re.compile(r"<title>(.*?)</title>", re.S | re.I)

TABLE_RE = re.compile(
    r"(?P<pipe>^\|[^\n]*\|[ \t]*\n\|[ \t:|-]+\|[ \t]*\n(?:\|[^\n]*\|[ \t]*(?:\n|\Z))*)"
    r"|(?P<html><table\b.*?</table>)",
    re.M | re.S | re.I,
)
HTML_CELL_RE = re.compile(r"<th\b[^>]*>(.*?)</th>", re.S | re.I)

FENCE_RE = re.compile(r"^```(?P<lang>[\w+#-]*)[ \t]*\n(?P<code>.*?)^```[ \t]*$", re.M | re.S)
