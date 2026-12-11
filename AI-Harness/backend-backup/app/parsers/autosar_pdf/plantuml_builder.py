"""Emit a PlantUML document for a diagram from its `Scene` (see _scene.py).

Every label is a literal text line from the PDF diagram. The diagram ID and
caption are carried by a `caption` line (rendered under the diagram, as in
the PDF) plus a `'` comment for machine readers.
"""
from __future__ import annotations

import re

import fitz

from ._scene import Edge, Node, Scene, build_scene, collect_inputs
from ._sequence import is_sequence, sequence_body

_CREOLE_PAIRS = ("**", "//", "--", "__", "==")
_HEAD_LEFT = {None: "", "open": "<", "triangle": "<", "hollow-triangle": "<|", "diamond": "*", "hollow-diamond": "o"}
_HEAD_RIGHT = {None: "", "open": ">", "triangle": ">", "hollow-triangle": "|>", "diamond": "*", "hollow-diamond": "o"}


def scene_to_plantuml(page: fitz.Page, bbox: fitz.Rect, diagram_id: str, caption: str) -> str:
    out = ["@startuml", f"' Diagram-ID: {diagram_id}", f"' Source: PDF page {page.number + 1}", "skinparam shadowing false"]
    prims, lines = collect_inputs(page, bbox)
    is_seq = is_sequence(prims)
    if is_seq:
        out.extend(sequence_body(prims, lines))
        notes = [t.text for t in lines]
    else:
        scene = build_scene(prims, lines)
        for node in (n for n in scene.nodes if n.parent is None):
            out.extend(_node_lines(node, 0))
        out.extend(_edge_line(e, scene) for e in scene.edges if e.a is not None and e.b is not None)
        notes = scene.notes
    out.extend(_note_lines(notes, sequence=is_seq))
    out.extend(_unreadable_lines(prims.unreadable, sequence=is_seq))
    out.append(f"caption {_escape('Figure ' + diagram_id + ': ' + caption)}")
    out.append("@enduml")
    return "\n".join(out) + "\n"


def _node_lines(node: Node, depth: int) -> list[str]:
    pad = "  " * depth
    label = _label(node)
    fill = f" {node.fill}" if node.fill else ""
    head = f'{pad}{_keyword(node)} "{label}" as {node.key}{fill}'
    if not node.children:
        return [head]
    lines = [head + " {"]
    for child in sorted(node.children, key=lambda c: (round(c.rect.y0), round(c.rect.x0))):
        lines.extend(_node_lines(child, depth + 1))
    lines.append(f"{pad}}}")
    return lines


def _keyword(node: Node) -> str:
    if node.children and node.shape == "component":
        return "rectangle"
    return {"rectangle": "rectangle", "node": "node", "component": "component",
            "usecase": "usecase", "actor": "actor"}[node.shape]


def _label(node: Node) -> str:
    parts = [("----" if p is None else _escape(p)) for p in node.parts]
    parts = [p for i, p in enumerate(parts) if not (p == "----" and (i == 0 or i == len(parts) - 1))]
    return "\\n".join(parts) if parts else " "


def _edge_line(edge: Edge, scene: Scene) -> str:
    a, b = edge.a, edge.b
    line = ".." if edge.dashed else "--"
    direction = _direction(edge, a, b)
    body = line[0] + direction + line[0] if direction else line
    left, right = _HEAD_LEFT[edge.head_a], _HEAD_RIGHT[edge.head_b]
    if edge.head_a in ("open", "triangle", "hollow-triangle"):
        left = _HEAD_LEFT[edge.head_a]
    if edge.head_b in ("diamond", "hollow-diamond"):
        right = _HEAD_RIGHT[edge.head_b]
    mult_a = f' "{_escape_edge(edge.mult_a)}"' if edge.mult_a else ""
    mult_b = f'"{_escape_edge(edge.mult_b)}" ' if edge.mult_b else ""
    text = f" : {_escape_edge(edge.label)}" if edge.label else ""
    return f"{a.key}{mult_a} {left}{body}{right} {mult_b}{b.key}{text}"


def _direction(edge: Edge, a: Node, b: Node) -> str:
    if a is b:
        return ""
    p, q = edge.points[0], edge.points[-1]
    dx, dy = q.x - p.x, q.y - p.y
    if abs(dy) >= abs(dx):
        return "down" if dy > 0 else "up"
    return "right" if dx > 0 else "left"


def _note_lines(notes: list[str], sequence: bool = False) -> list[str]:
    if sequence:
        return [f"note across : {_escape(text)}" for text in notes]
    return [f'note "{_escape(text)}" as NOTE{i}' for i, text in enumerate(notes, 1)]


def _escape(text: str) -> str:
    out = re.sub(r'[\\<>"~]', lambda m: f"<U+{ord(m.group()):04X}>", text)
    for pair in _CREOLE_PAIRS:
        out = out.replace(pair, "~" + pair[0] + "~" + pair[1])
    return out.replace("[[", "~[~[")


def _escape_edge(text: str) -> str:
    """Edge labels: a leading guillemet pair would be read as a stereotype and
    a leading +/-/# as a visibility marker; write them as character escapes."""
    out = _escape(text).replace("«", "<U+00AB>").replace("»", "<U+00BB>")
    return re.sub(r"^[+#-]", lambda m: f"<U+{ord(m.group()):04X}>", out)


_UNREADABLE = "[text not extractable: PDF Type3 font without Unicode mapping]"


def _unreadable_lines(regions, sequence: bool) -> list[str]:
    """Text drawn with an unmapped Type3 font cannot be read back from the PDF;
    keep its place as a marked note instead of dropping it silently."""
    out = []
    for i, r in enumerate(regions, 1):
        out.append(f"' unreadable text at PDF ({r.x0:.0f},{r.y0:.0f},{r.x1:.0f},{r.y1:.0f})")
        out.append(f"note across : {_UNREADABLE}" if sequence else f'note "{_UNREADABLE}" as UNREADABLE{i}')
    return out
