"""Rebuild a UML sequence diagram (lifelines, messages, fragments) as
PlantUML from the vector shapes and text of a diagram region.

Like _scene.py, nothing is invented: participants, message labels and
fragment names are text lines printed in the figure; ordering comes from the
vertical position of each shape.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import fitz

from . import _scene as sc

_LIFELINE_MIN = 80.0  # shorter dashed verticals are arrows (e.g. «use»), not lifelines
_LIFELINE_SNAP = 9.0  # message ends this close to a lifeline belong to it
_LABEL_REACH = 14.0


@dataclass
class _Life:
    x: float
    y0: float
    key: str = ""
    label: list[str] = field(default_factory=list)
    fill: str | None = None
    header_y0: float = 0.0
    created: bool = False
    header: fitz.Rect | None = None


def is_sequence(prims: sc._Prims) -> bool:
    return len(_lifeline_groups(prims.segs)) >= 2


def sequence_body(prims: sc._Prims, lines: list[sc.TextLine]) -> list[str]:
    lives, strokes = _split_lifelines(prims.segs)
    chains = _chains(strokes, prims)
    _name_participants(lives, prims, lines)
    heads = _heads(strokes)
    events: list[tuple[float, int, str]] = []
    rest = [c for c in chains if not _is_cross_mark(c)]
    used: list[sc.TextLine] = []
    arrivals: list[tuple[float, _Life | None]] = []
    events += _fragments(prims, lives, lines, used)
    for chain in rest:
        line = _message(chain, lives, heads, prims, lines, used)
        if line:
            events.append((line[0], 2, line[1]))
            arrivals.append((line[0], line[2]))
    events += _activations(prims, lives)
    events += _created(lives, arrivals)
    events += _destroyed(chains, lives)
    body = [_participant_line(l) for l in lives_of(lives)]
    body += [text for _, _, text in sorted(events, key=lambda e: (round(e[0], 1), e[1]))]
    lines[:] = [t for t in lines if t not in used]
    return body


def lives_of(lives: list[tuple[sc._Chain, _Life]]) -> list[_Life]:
    return [l for _, l in sorted(lives, key=lambda p: p[1].x)]


def _chains(strokes: list[sc._Seg], prims: sc._Prims) -> list[sc._Chain]:
    segs, _ = sc._split_arrow_strokes(strokes)
    return sc._chain_segments(segs, prims.label_bgs)


def _heads(strokes: list[sc._Seg]) -> list[tuple[fitz.Point, str]]:
    return sc._split_arrow_strokes(strokes)[1]


def _lifeline_groups(segs: list[sc._Seg]) -> dict[int, list[sc._Seg]]:
    """Vertical dash fragments sharing one x form a lifeline."""
    groups: dict[int, list[sc._Seg]] = {}
    for s in segs:
        if abs(s.p.x - s.q.x) < 0.3 and s.length <= 9:
            groups.setdefault(round(s.p.x), []).append(s)
    return {x: g for x, g in groups.items() if len(g) >= 6 and _span(g) >= _LIFELINE_MIN}


def _span(group: list[sc._Seg]) -> float:
    ys = [p.y for s in group for p in (s.p, s.q)]
    return max(ys) - min(ys)


def _split_lifelines(segs: list[sc._Seg]) -> tuple[list[tuple[None, _Life]], list[sc._Seg]]:
    groups = _lifeline_groups(segs)
    taken = {id(s) for g in groups.values() for s in g}
    lives = []
    for x, g in sorted(groups.items()):
        ys = [p.y for s in g for p in (s.p, s.q)]
        lives.append((None, _Life(x=sum(s.p.x for s in g) / len(g), y0=min(ys))))
    for i, (_, life) in enumerate(lives, 1):
        life.key = f"P{i}"
    return lives, [s for s in segs if id(s) not in taken]


def _name_participants(lives, prims: sc._Prims, lines: list[sc.TextLine]) -> None:
    """A participant is the stroked box sitting on top of its lifeline."""
    boxes = [(r, f) for r, f in prims.rects if r.width > 20 and r.height > 12]
    top_y = min((r.y0 for r, _ in boxes), default=0)
    for _, life in lives:
        head = [(r, f) for r, f in boxes if abs(r.y1 - life.y0) < 3 and r.x0 - 1 <= life.x <= r.x1 + 1]
        if not head:
            continue
        rect, fill = min(head, key=lambda h: h[0].get_area())
        owned = [t for t in lines if rect.contains(t.center)]
        life.label = [text for _, text in sc._merge_baselines(owned) if text]
        life.fill = fill
        life.header_y0 = rect.y0
        life.header = rect
        life.created = rect.y0 > top_y + 12
        for t in owned:
            lines.remove(t)


def _participant_line(life: _Life) -> str:
    from .plantuml_builder import _escape

    label = "\\n".join(_escape(part) for part in life.label) or life.key
    fill = f" {life.fill}" if life.fill else ""
    return f'participant "{label}" as {life.key}{fill}'


def _life_at_pt(p: fitz.Point, lives) -> _Life | None:
    """Lifeline a message end lands on: its line, or its (created) header box."""
    for _, l in lives:
        if l.header is not None and fitz.Rect(l.header.x0 - 5, l.header.y0 - 2, l.header.x1 + 5, l.header.y1 + 2).contains(p):
            return l
    return _life_at(p.x, lives)


def _life_at(x: float, lives) -> _Life | None:
    near = [(abs(l.x - x), l) for _, l in lives if abs(l.x - x) <= _LIFELINE_SNAP]
    return min(near, key=lambda n: n[0])[1] if near else None


def _is_cross_mark(c: sc._Chain) -> bool:
    return len(c.pts) == 2 and math.dist(c.pts[0], c.pts[1]) < 9 and abs(c.pts[0].x - c.pts[1].x) > 2 and abs(c.pts[0].y - c.pts[1].y) > 2


def _message(chain, lives, heads, prims, lines, used) -> tuple[float, str, _Life | None] | None:
    from .plantuml_builder import _escape_edge

    p, q = chain.pts[0], chain.pts[-1]
    if math.dist(p, q) < 6 and len(chain.pts) < 3:
        return None
    if any(t for t in prims.tabs if t.contains(p) and t.contains(q)):
        return None
    if any(l.header is not None and (l.header + (-1, -1, 1, 1)).contains(p) and (l.header + (-1, -1, 1, 1)).contains(q) for _, l in lives):
        return None  # decoration inside a participant box
    hp, hq = sc._head_at(p, heads, prims), sc._head_at(q, heads, prims)
    if len(chain.pts) >= 3 and abs(p.x - q.x) < _LIFELINE_SNAP:
        src = dst = _life_at_pt(p, lives)  # self message: out and back
        head = hq or hp
    else:
        a, b = (q, p) if hp and not hq else (p, q)
        src, dst = _life_at_pt(a, lives), _life_at_pt(b, lives)
        head = hq or hp
    if src is None and dst is None:
        return None
    label = _take_label(chain, lines, used)
    arrow = _arrow(chain.dashed, head)
    left = src.key if src else "["
    right = dst.key if dst else "]"
    if src is None:
        text = f"[{arrow} {right}"
    elif dst is None:
        text = f"{left} {arrow}]"
    else:
        text = f"{left} {arrow} {right}"
    if label:
        text += " : " + "\\n".join(_escape_edge(part) for part in label)
    y = sum(pt.y for pt in chain.pts) / len(chain.pts)
    return (min(pt.y for pt in chain.pts) if len(chain.pts) >= 3 else y), text, dst


def _arrow(dashed: bool, head: str | None) -> str:
    if head == "open":
        return "-->>" if dashed else "->>"
    return "-->" if dashed else "->"


def _take_label(chain, lines, used) -> list[str]:
    near = [
        t for t in lines
        if t not in used and sc._rect_poly_dist(t.rect, chain.pts) <= _LABEL_REACH
        and t.rect.y1 <= max(p.y for p in chain.pts) + 3
    ]
    near.sort(key=lambda t: t.rect.y0)
    stacked = len(near) > 1 and near[-1].rect.y0 - near[-2].rect.y1 < 2 and abs(near[-1].center.x - near[-2].center.x) < 25
    picked = near[-2:] if stacked else near[-1:]
    used.extend(picked)
    return [t.text for t in picked]


def _activations(prims: sc._Prims, lives) -> list[tuple[float, int, str]]:
    out = []
    for rect, _ in prims.rects:
        if rect.width > 9 or rect.height < 8:
            continue
        life = _life_at((rect.x0 + rect.x1) / 2, lives)
        if life is None:
            continue
        out.append((rect.y0, 3, f"activate {life.key}"))
        out.append((rect.y1, 4, f"deactivate {life.key}"))
    return out


def _created(lives, arrivals) -> list[tuple[float, int, str]]:
    """`create` must directly precede the first message arriving at a
    participant whose box sits below the top row; without one it is drawn as a
    plain participant."""
    out = []
    for _, life in lives:
        if not life.created:
            continue
        hits = [y for y, dst in arrivals if dst is life and y >= life.header_y0 - 1]
        if hits:
            out.append((min(hits) - 0.05, 1, f"create {life.key}"))
    return out


def _destroyed(chains, lives) -> list[tuple[float, int, str]]:
    out = []
    for c in chains:
        if _is_cross_mark(c):
            life = _life_at((c.pts[0].x + c.pts[1].x) / 2, lives)
            if life and ("destroy " + life.key) not in [o[2] for o in out]:
                out.append((max(p.y for p in c.pts), 6, f"destroy {life.key}"))
    return out


def _fragments(prims: sc._Prims, lives, lines, used) -> list[tuple[float, int, str]]:
    """Frames with a name tab in their top-left corner: opt/loop/alt/ref..."""
    from .plantuml_builder import _escape

    frames = [r for r, _ in prims.rects] + prims.quads
    out = []
    for tab in prims.tabs:
        frame = next((f for f in frames if abs(f.x0 - tab.x0) < 2 and abs(f.y0 - tab.y0) < 2 and f.width > tab.width + 4), None)
        if frame is None:
            continue
        head = [t for t in lines if t not in used and (tab.contains(t.center) or (abs(t.center.y - (tab.y0 + tab.y1) / 2) < 2.5 and tab.x1 <= t.rect.x0 <= frame.x1 and frame.contains(t.center)))]
        head.sort(key=lambda t: t.rect.x0)
        used.extend(head)
        words = " ".join(t.text for t in head)
        kind, _, guard = words.partition(" ")
        if kind == "ref":
            body = [t for t in lines if t not in used and frame.contains(t.center)]
            used.extend(body)
            over = [l.key for _, l in lives_sorted(lives) if frame.x0 <= l.x <= frame.x1]
            targets = ", ".join(over[:1] + over[-1:]) if len(over) > 1 else (over[0] if over else "")
            text = _escape(" ".join(t.text for t in body) or guard)
            out.append((frame.y0, 0, f"ref over {targets} : {text}"))
        else:
            out.append((frame.y0, 0, f"{kind} {_escape(guard)}".rstrip() if kind in _KINDS else f"group {_escape(words)}"))
            out.append((frame.y1, 5, "end"))
    return out


_KINDS = {"opt", "loop", "alt", "par", "break", "critical", "group"}


def lives_sorted(lives):
    return sorted(lives, key=lambda p: p[1].x)
