"""Turn the vector drawings + text inside a diagram's bounding box into a
`Scene`: labelled nodes (boxes, ellipses, actors), containment, and edges.

Nothing here invents content. Every string comes from a text line printed
inside the diagram region, and every node/edge comes from a drawn shape.
Shapes are classified only by their geometry (rectangle, ellipse, polyline,
arrow-head polygon ...), never by guessing what the diagram "means".
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import fitz

_TOL = 1.5  # generic geometric tolerance (pt)
_DASH_GAP = 4.5  # max gap between dash fragments of one dashed line
_DASH_LEN = 9.0  # fragments up to this long may be dash pieces
_ARROW_MAX = 14.0  # arrow-head strokes are at most this long
_ICON_MAX = (16.0, 16.0)  # component-icon rectangles are at most this big
_ACTOR_HEAD_MAX = 16.0


@dataclass
class TextLine:
    rect: fitz.Rect
    text: str

    @property
    def center(self) -> fitz.Point:
        return fitz.Point((self.rect.x0 + self.rect.x1) / 2, (self.rect.y0 + self.rect.y1) / 2)


@dataclass
class Node:
    key: str
    rect: fitz.Rect
    fill: str | None
    shape: str  # rectangle | node | component | usecase | actor
    parts: list[str | None] = field(default_factory=list)  # text lines; None = divider
    dividers: list[float] = field(default_factory=list)  # y of compartment dividers
    outline: fitz.Rect | None = None  # silhouette incl. 3-D faces; defaults to rect
    parent: Node | None = None
    children: list[Node] = field(default_factory=list)


@dataclass
class Edge:
    a: Node | None
    b: Node | None
    points: list[fitz.Point]
    dashed: bool = False
    head_a: str | None = None  # None | open | triangle | hollow-triangle | diamond | hollow-diamond
    head_b: str | None = None
    label: str = ""
    mult_a: str = ""
    mult_b: str = ""
    paths: list[list[fitz.Point]] = field(default_factory=list)  # every stroke of the edge's net


@dataclass
class Scene:
    nodes: list[Node]
    edges: list[Edge]
    notes: list[str]


@dataclass
class _Seg:
    p: fitz.Point
    q: fitz.Point

    @property
    def length(self) -> float:
        return math.dist(self.p, self.q)


@dataclass
class _Prims:
    rects: list[tuple[fitz.Rect, str | None]] = field(default_factory=list)
    ellipses: list[tuple[fitz.Rect, str | None]] = field(default_factory=list)
    quads: list[fitz.Rect] = field(default_factory=list)  # 3-D box faces
    polys: list[tuple[list[fitz.Point], str | None]] = field(default_factory=list)
    segs: list[_Seg] = field(default_factory=list)
    circles: list[fitz.Rect] = field(default_factory=list)
    label_bgs: list[fitz.Rect] = field(default_factory=list)  # white edge-label backdrops
    fills: list[tuple[fitz.Rect, str]] = field(default_factory=list)  # fill-only halves of head outlines
    unreadable: list[fitz.Rect] = field(default_factory=list)  # text in Type3 fonts with no Unicode map
    tabs: list[fitz.Rect] = field(default_factory=list)  # pentagon name tabs of sequence fragments


def collect_inputs(page: fitz.Page, bbox: fitz.Rect) -> tuple[_Prims, list[TextLine]]:
    prims = _collect_primitives(page, bbox)
    lines = _text_lines(page, bbox)
    unreadable = [t for t in lines if _is_unmapped(t.text)]
    prims.unreadable = _merge_rects([t.rect for t in unreadable])
    lines = [t for t in lines if t not in unreadable]
    _drop_underlines(prims, lines)
    _resolve_head_fills(prims)
    return prims, lines


def build_scene(prims: _Prims, lines: list[TextLine]) -> Scene:
    nodes = _make_nodes(prims, lines)
    nodes += _make_actors(prims, lines, nodes)
    _link_containment(nodes)
    _assign_text(nodes, lines, prims)
    edges = _make_edges(prims, nodes)
    notes = _attach_labels(edges, lines)
    return Scene(nodes=nodes, edges=edges, notes=notes)


# --------------------------------------------------------------- primitives


def _hex(color) -> str | None:
    if color is None:
        return None
    return "#%02X%02X%02X" % tuple(round(c * 255) for c in color)


def _inside(rect: fitz.Rect, bbox: fitz.Rect) -> bool:
    return (
        rect.x0 >= bbox.x0 - _TOL and rect.y0 >= bbox.y0 - _TOL
        and rect.x1 <= bbox.x1 + _TOL and rect.y1 <= bbox.y1 + _TOL
    )


def _collect_primitives(page: fitz.Page, bbox: fitz.Rect) -> _Prims:
    prims = _Prims()
    for d in page.get_drawings():
        if not _inside(d["rect"], bbox):
            continue
        _classify_drawing(d, prims)
    return prims


def _classify_drawing(d: dict, prims: _Prims) -> None:
    items = d["items"]
    kinds = "".join(i[0] for i in items)
    rect = d["rect"]
    fill = _hex(d.get("fill"))
    stroked = d.get("color") is not None
    if kinds == "re" and not stroked:
        prims.label_bgs.append(fitz.Rect(items[0][1]))  # unstroked fill: backdrop behind an edge label
    elif kinds == "re":
        prims.rects.append((fitz.Rect(items[0][1]), fill))
    elif kinds == "qu":
        prims.quads.append(rect)
    elif kinds.strip("c") == "" and len(kinds) >= 4:
        if max(rect.width, rect.height) <= _ACTOR_HEAD_MAX:
            prims.circles.append(rect)
        else:
            prims.ellipses.append((rect, fill))
    elif kinds == "lllll" and math.dist(items[0][1], items[-1][2]) < 0.8 and rect.width <= 220 and rect.height <= 24:
        prims.tabs.append(rect)
    elif kinds.strip("l") == "" and _is_small_loop(items, rect):
        prims.polys.append(([fitz.Point(i[1]) for i in items], fill))
    elif kinds.strip("l") == "" and fill and not stroked:
        prims.fills.append((rect, fill))  # fill half of a triangle/diamond drawn as fill + stroke
    elif "c" in kinds and fill and stroked and rect.width > _ICON_MAX[0]:
        prims.rects.append((rect, fill))  # rounded box
    elif stroked:
        prims.segs.extend(_segments_of(items))


def _is_small_loop(items: list, rect: fitz.Rect) -> bool:
    """Closed 3- or 4-stroke outline of arrow-head size: triangle or diamond."""
    if len(items) not in (3, 4) or max(rect.width, rect.height) > _ARROW_MAX:
        return False
    return math.dist(items[0][1], items[-1][2]) < 0.8


def _resolve_head_fills(prims: _Prims) -> None:
    """An outlined head takes the colour of the fill drawn over the same box."""
    resolved = []
    for pts, fill in prims.polys:
        box = fitz.Rect(min(p.x for p in pts), min(p.y for p in pts), max(p.x for p in pts), max(p.y for p in pts))
        for rect, f in prims.fills:
            if abs(rect.x0 - box.x0) < 1 and abs(rect.y0 - box.y0) < 1 and abs(rect.x1 - box.x1) < 1 and abs(rect.y1 - box.y1) < 1:
                fill = f
        resolved.append((pts, fill))
    prims.polys = resolved


def _segments_of(items: list) -> list[_Seg]:
    if all(i[0] == "l" for i in items):
        return [_Seg(fitz.Point(i[1]), fitz.Point(i[2])) for i in items]
    start, end = items[0][1], items[-1][-1]
    return [_Seg(fitz.Point(start), fitz.Point(end))]  # curved link: keep its ends


def _is_unmapped(text: str) -> bool:
    """Type3-font text comes out as raw control codes, not characters."""
    return all(ord(c) < 32 or c == " " for c in text)


def _merge_rects(rects: list[fitz.Rect]) -> list[fitz.Rect]:
    merged: list[fitz.Rect] = []
    for r in sorted(rects, key=lambda r: (r.y0, r.x0)):
        for i, m in enumerate(merged):
            if fitz.Rect(m.x0 - 6, m.y0 - 6, m.x1 + 6, m.y1 + 6).intersects(r):
                merged[i] = _union(m, r)
                break
        else:
            merged.append(fitz.Rect(r))
    return merged


def _union(a: fitz.Rect, b: fitz.Rect) -> fitz.Rect:
    return fitz.Rect(min(a.x0, b.x0), min(a.y0, b.y0), max(a.x1, b.x1), max(a.y1, b.y1))


def _text_lines(page: fitz.Page, bbox: fitz.Rect) -> list[TextLine]:
    lines = []
    for block in page.get_text("dict", clip=bbox)["blocks"]:
        for line in block.get("lines", []):
            text = "".join(s["text"] for s in line["spans"]).strip()
            rect = fitz.Rect(line["bbox"])
            if text and _inside(rect, bbox):
                lines.append(TextLine(rect, text))
    return sorted(lines, key=lambda t: (round(t.rect.y0), t.rect.x0))


def _drop_underlines(prims: _Prims, lines: list[TextLine]) -> None:
    """Hyperlink-style underlines drawn just under a text line are not edges."""
    def is_underline(s: _Seg) -> bool:
        if abs(s.p.y - s.q.y) > 0.3:
            return False
        return any(
            t.rect.x0 - 1 <= min(s.p.x, s.q.x) and max(s.p.x, s.q.x) <= t.rect.x1 + 1
            and t.rect.y1 - 2 <= s.p.y <= t.rect.y1 + 2
            for t in lines
        )
    prims.segs = [s for s in prims.segs if not is_underline(s)]


# -------------------------------------------------------------------- nodes


def _rects_from_segments(prims: _Prims) -> None:
    """Frames drawn as four separate strokes become rectangles."""
    horiz = [s for s in prims.segs if abs(s.p.y - s.q.y) < 0.3 and s.length > 8]
    vert = [s for s in prims.segs if abs(s.p.x - s.q.x) < 0.3 and s.length > 8]
    used: set[int] = set()
    for top in horiz:
        tx0, tx1, ty = sorted((top.p.x, top.q.x)) + [top.p.y]
        for bot in horiz:
            bx0, bx1 = sorted((bot.p.x, bot.q.x))
            if bot is top or bot.p.y <= ty + 4 or abs(bx0 - tx0) > _TOL or abs(bx1 - tx1) > _TOL:
                continue
            sides = [
                v for v in vert
                if min(v.p.y, v.q.y) <= ty + _TOL and max(v.p.y, v.q.y) >= bot.p.y - _TOL
                and (abs(v.p.x - tx0) < _TOL or abs(v.p.x - tx1) < _TOL)
            ]
            if {round(v.p.x) for v in sides if abs(v.p.x - tx0) < _TOL} and {round(v.p.x) for v in sides if abs(v.p.x - tx1) < _TOL}:
                prims.rects.append((fitz.Rect(tx0, ty, tx1, bot.p.y), None))
                used.update(id(x) for x in (top, bot, *sides))
                break
    prims.segs = [s for s in prims.segs if id(s) not in used]


def _make_nodes(prims: _Prims, lines: list[TextLine]) -> list[Node]:
    _rects_from_segments(prims)
    nodes: list[Node] = []
    boxes = _merge_name_tabs(prims.rects)
    icons = [r for r, _ in boxes if r.width <= _ICON_MAX[0] and r.height <= _ICON_MAX[1]]
    real = [(r, f) for r, f in boxes if r not in icons or not _in_any(r, [b for b, _ in boxes if b is not r])]
    for rect, fill in real:
        if rect.width < 3 or rect.height < 3 or _is_underline_bg(rect):
            continue
        shape = "rectangle"
        if any(_top_right(rect, i) for i in icons if i is not rect):
            shape = "component"
        faces = [q for q in prims.quads if abs(q.y1 - rect.y0) < 2 and abs(q.x0 - rect.x0) < 2]
        outline = None
        if faces:
            shape = "node"
            outline = fitz.Rect(rect.x0, min(q.y0 for q in faces), max(q.x1 for q in faces), rect.y1)
        nodes.append(Node(key="", rect=rect, fill=fill, shape=shape, outline=outline))
    for rect, fill in prims.ellipses:
        nodes.append(Node(key="", rect=rect, fill=fill, shape="usecase"))
    nodes = _dedupe(nodes)
    nodes.sort(key=lambda n: (round(n.rect.y0), round(n.rect.x0)))
    for i, node in enumerate(nodes, 1):
        node.key = f"N{i}"
    _attach_dividers(nodes, prims)
    return nodes


def _merge_name_tabs(rects: list[tuple[fitz.Rect, str | None]]) -> list[tuple[fitz.Rect, str | None]]:
    """A package-style frame owns the narrower same-colour tab sitting on its
    top-left corner; the two rectangles become one node."""
    absorbed: set[int] = set()
    out = []
    for i, (rect, fill) in enumerate(rects):
        for j, (tab, tab_fill) in enumerate(rects):
            if i != j and tab_fill == fill and abs(tab.x0 - rect.x0) < 2 and abs(tab.y1 - rect.y0) < 2 and tab.width < rect.width and tab.height < rect.height:
                absorbed.add(j)
                rect = _union(rect, tab)
        out.append((rect, fill))
    return [r for k, r in enumerate(out) if k not in absorbed]


def _is_underline_bg(rect: fitz.Rect) -> bool:
    return rect.height < 1.5 or rect.width < 1.5


def _in_any(rect: fitz.Rect, others: list[fitz.Rect]) -> bool:
    return any(o.contains(rect) and o != rect for o in others)


def _top_right(outer: fitz.Rect, icon: fitz.Rect) -> bool:
    return outer.contains(icon) and icon.x0 > outer.x0 + outer.width * 0.6 and icon.y0 < outer.y0 + 14


def _dedupe(nodes: list[Node]) -> list[Node]:
    kept: list[Node] = []
    for n in nodes:
        if not any(
            k.shape == n.shape and abs(k.rect.x0 - n.rect.x0) < 1 and abs(k.rect.y0 - n.rect.y0) < 1
            and abs(k.rect.x1 - n.rect.x1) < 1 and abs(k.rect.y1 - n.rect.y1) < 1
            for k in kept
        ):
            kept.append(n)
    return kept


def _attach_dividers(nodes: list[Node], prims: _Prims) -> None:
    """Horizontal strokes spanning a box from side to side are compartment
    dividers, not edges."""
    used: list[_Seg] = []
    for node in nodes:
        for s in prims.segs:
            if abs(s.p.y - s.q.y) > 0.3 or node.rect.y0 + 2 >= s.p.y or s.p.y >= node.rect.y1 - 2:
                continue
            if abs(min(s.p.x, s.q.x) - node.rect.x0) < 3 and abs(max(s.p.x, s.q.x) - node.rect.x1) < 3:
                node.dividers.append(s.p.y)
                used.append(s)
    prims.segs = [s for s in prims.segs if s not in used]


def _link_containment(nodes: list[Node]) -> None:
    for node in nodes:
        containers = [
            o for o in nodes
            if o is not node and o.shape != "usecase" and o.rect.contains(node.rect)
            and o.rect.get_area() > node.rect.get_area()
        ]
        if containers:
            node.parent = min(containers, key=lambda o: o.rect.get_area())
            node.parent.children.append(node)


_TITLE_BAND = 18.0  # a container's own text sits within this distance of its top edge


def _assign_text(nodes: list[Node], lines: list[TextLine], prims: _Prims) -> None:
    """Give each text line to the innermost node containing it. Edge-label
    backdrops and the body of a container stay free for edges/notes."""
    owned: dict[int, list[TextLine]] = {id(n): [] for n in nodes}
    for t in list(lines):
        if _has_backdrop(t, prims):
            continue
        owner = _owner(nodes, t)
        if owner is None or (owner.children and t.rect.y0 > owner.rect.y0 + _TITLE_BAND):
            continue
        owned[id(owner)].append(t)
        lines.remove(t)
    for node in nodes:
        if node.shape == "actor":
            continue
        items: list[tuple[float, str | None]] = _merge_baselines(owned[id(node)])
        items += [(y, None) for y in node.dividers]
        node.parts = [text for _, text in sorted(items, key=lambda i: i[0])]


def _merge_baselines(lines: list[TextLine]) -> list[tuple[float, str | None]]:
    """Join fragments printed on one baseline (e.g. a `+` marker and its member)."""
    rows: list[list[TextLine]] = []
    for t in sorted(lines, key=lambda t: (t.center.y, t.rect.x0)):
        if rows and abs(rows[-1][0].center.y - t.center.y) < 2.0:
            rows[-1].append(t)
        else:
            rows.append([t])
    return [(row[0].rect.y0, " ".join(t.text for t in sorted(row, key=lambda t: t.rect.x0))) for row in rows]


def _owner(nodes: list[Node], t: TextLine) -> Node | None:
    containing = [n for n in nodes if n.rect.contains(t.center) and n.shape != "actor"]
    return min(containing, key=lambda n: n.rect.get_area()) if containing else None


# ------------------------------------------------------------------- actors


def _make_actors(prims: _Prims, lines: list[TextLine], nodes: list[Node]) -> list[Node]:
    """A small circle (head) with strokes hanging under it is a stick figure;
    the text lines centred right under it are its name."""
    actors = []
    for head in prims.circles:
        body = [s for s in prims.segs if _near_body(s, head)]
        if len(body) < 3:
            continue
        rect = fitz.Rect(head)
        for s in body:
            rect = fitz.Rect(min(rect.x0, s.p.x, s.q.x), rect.y0, max(rect.x1, s.p.x, s.q.x), max(rect.y1, s.p.y, s.q.y))
        label = _label_under(rect, head, [t for t in lines if not _has_backdrop(t, prims)])
        for t in label:
            rect = fitz.Rect(min(rect.x0, t.rect.x0), rect.y0, max(rect.x1, t.rect.x1), max(rect.y1, t.rect.y1))
        actor = Node(key="", rect=rect, fill=_actor_fill(prims, head), shape="actor")
        actor.parts = [t.text for t in label]
        for t in label:
            lines.remove(t)
        prims.segs = [s for s in prims.segs if s not in body]
        actors.append(actor)
    base = len(nodes)
    for i, actor in enumerate(sorted(actors, key=lambda a: (a.rect.y0, a.rect.x0)), 1):
        actor.key = f"N{base + i}"
    return actors


def _has_backdrop(t: TextLine, prims: _Prims) -> bool:
    return any(bg.contains(t.center) for bg in prims.label_bgs)


def _near_body(s: _Seg, head: fitz.Rect) -> bool:
    cx = (head.x0 + head.x1) / 2
    ys = (s.p.y, s.q.y)
    return (
        head.y1 - 2 <= min(ys) and max(ys) <= head.y1 + 34
        and all(abs(p.x - cx) <= 14 for p in (s.p, s.q))
    )


def _label_under(rect: fitz.Rect, head: fitz.Rect, lines: list[TextLine]) -> list[TextLine]:
    cx = (head.x0 + head.x1) / 2
    below = [t for t in lines if rect.y1 - 6 <= t.rect.y0 <= rect.y1 + 26 and abs(t.center.x - cx) <= 40]
    below.sort(key=lambda t: t.rect.y0)
    picked: list[TextLine] = []
    last = None
    for t in below:
        if last is not None and t.rect.y0 - last.rect.y1 > 3:
            break
        picked.append(t)
        last = t
    return picked


def _actor_fill(prims: _Prims, head: fitz.Rect) -> str | None:
    for rect, fill in prims.ellipses:
        if rect == head:
            return fill
    return None


# -------------------------------------------------------------------- edges


@dataclass
class _Terminal:
    pt: fitz.Point
    node: Node | None
    head: str | None


def _make_edges(prims: _Prims, nodes: list[Node]) -> list[Edge]:
    segs, heads = _split_arrow_strokes(prims.segs)
    chains = _chain_segments(segs, prims.label_bgs)
    edges = []
    for net in _group_nets(chains):
        terminals = _terminals(net, nodes, heads, prims)
        edges.extend(_edges_of_net(net, terminals))
    return edges


def _group_nets(chains: list[_Chain]) -> list[list[_Chain]]:
    """Chains that touch each other (end-to-end or T-junction) form one net."""
    parent = list(range(len(chains)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, a in enumerate(chains):
        for j, b in enumerate(chains):
            if i != j and any(_touches(p, b.pts) for p in (a.pts[0], a.pts[-1])):
                parent[find(i)] = find(j)
    nets: dict[int, list[_Chain]] = {}
    for i, chain in enumerate(chains):
        nets.setdefault(find(i), []).append(chain)
    return list(nets.values())


def _touches(p: fitz.Point, pts: list[fitz.Point]) -> bool:
    return any(_seg_dist(p, a, b) < 1.2 for a, b in zip(pts, pts[1:]))


def _terminals(net: list[_Chain], nodes: list[Node], heads: list[tuple[fitz.Point, str]], prims: _Prims) -> list[_Terminal]:
    """Chain ends not resting on another chain of the net: where it meets nodes."""
    out = []
    for chain in net:
        others = [c for c in net if c is not chain]
        for p in (chain.pts[0], chain.pts[-1]):
            if any(_touches(p, o.pts) for o in others):
                continue
            out.append(_Terminal(p, _attach(p, nodes), _head_at(p, heads, prims)))
    return out


def _edges_of_net(net: list[_Chain], terminals: list[_Terminal]) -> list[Edge]:
    """Two terminals make one edge. A net with more (a bus joining several
    boxes to arrow heads) makes one edge per box towards its nearest head."""
    terminals = [t for t in terminals if t.node is not None]
    if len(terminals) < 2:
        return []
    dashed = any(c.dashed for c in net)
    paths = [c.pts for c in net]
    if len(terminals) == 2:
        a, b = terminals
        return [Edge(a=a.node, b=b.node, points=[a.pt, b.pt], paths=paths, dashed=dashed, head_a=a.head, head_b=b.head)]
    hubs = [t for t in terminals if t.head] or [terminals[0]]
    edges = []
    for t in terminals:
        if t in hubs:
            continue
        hub = min(hubs, key=lambda h: _net_distance(paths, t.pt, h.pt))
        edges.append(Edge(a=t.node, b=hub.node, points=[t.pt, hub.pt], paths=paths, dashed=dashed, head_a=t.head, head_b=hub.head))
    return edges


def _net_distance(paths: list[list[fitz.Point]], start: fitz.Point, goal: fitz.Point) -> float:
    """Length of the shortest route from start to goal along the net's strokes
    (chains joined where an end rests on another chain); straight-line
    distance if the strokes do not connect them."""
    verts: list[fitz.Point] = [p for path in paths for p in path]
    adj: dict[int, list[tuple[int, float]]] = {i: [] for i in range(len(verts))}
    offset = 0
    for path in paths:
        for k in range(len(path) - 1):
            w = math.dist(path[k], path[k + 1])
            adj[offset + k].append((offset + k + 1, w))
            adj[offset + k + 1].append((offset + k, w))
        offset += len(path)
    for i, p in enumerate(verts):
        for j, q in enumerate(verts):
            if i < j and math.dist(p, q) < 1.2:
                adj[i].append((j, 0.0))
                adj[j].append((i, 0.0))
    starts = [sum(len(q) for q in paths[:k]) for k in range(len(paths))]
    for k, path in enumerate(paths):
        for end in (starts[k], starts[k] + len(path) - 1):
            for m, other in enumerate(paths):
                if m == k:
                    continue
                for n in range(len(other) - 1):
                    if _seg_dist(verts[end], other[n], other[n + 1]) < 1.2:  # T-junction
                        for v in (starts[m] + n, starts[m] + n + 1):
                            w = math.dist(verts[end], verts[v])
                            adj[end].append((v, w))
                            adj[v].append((end, w))
    src = min(range(len(verts)), key=lambda i: math.dist(verts[i], start))
    dst = min(range(len(verts)), key=lambda i: math.dist(verts[i], goal))
    dist = {src: 0.0}
    todo = [src]
    while todo:
        cur = min(todo, key=lambda i: dist[i])
        todo.remove(cur)
        for nxt, w in adj[cur]:
            if dist[cur] + w < dist.get(nxt, 1e18):
                dist[nxt] = dist[cur] + w
                todo.append(nxt)
    return dist.get(dst, math.dist(start, goal) * 10)


def _split_arrow_strokes(segs: list[_Seg]) -> tuple[list[_Seg], list[tuple[fitz.Point, str]]]:
    """Pull open-arrow heads (two short strokes sharing a tip) out of the
    stroke list; return the rest plus (tip, kind) pairs."""
    short = [s for s in segs if s.length <= _ARROW_MAX]
    heads: list[tuple[fitz.Point, str]] = []
    used: set[int] = set()
    for i, a in enumerate(short):
        if id(a) in used:
            continue
        for b in short[i + 1:]:
            if id(b) in used:
                continue
            tip = _shared_tip(a, b)
            if tip is not None and abs(a.length - b.length) < 2.0 and _is_v(a, b, tip):
                heads.append((tip, "open"))
                used.update((id(a), id(b)))
                break
    return [s for s in segs if id(s) not in used], heads


def _shared_tip(a: _Seg, b: _Seg) -> fitz.Point | None:
    for p in (a.p, a.q):
        for q in (b.p, b.q):
            if math.dist(p, q) < 0.8:
                return p
    return None


def _is_v(a: _Seg, b: _Seg, tip: fitz.Point) -> bool:
    ends = [(s.q if math.dist(s.p, tip) < 0.8 else s.p) for s in (a, b)]
    va = (ends[0].x - tip.x, ends[0].y - tip.y)
    vb = (ends[1].x - tip.x, ends[1].y - tip.y)
    dot = va[0] * vb[0] + va[1] * vb[1]
    denom = math.hypot(*va) * math.hypot(*vb) or 1
    return 0.3 < dot / denom < 0.98  # a narrow wedge, not a straight/L-shaped pair


@dataclass
class _Chain:
    pts: list[fitz.Point]
    short: int  # strokes that are dash-sized
    total: int  # strokes in the chain

    @property
    def dashed(self) -> bool:
        return self.short >= 2 and self.short * 2 > self.total

    def reversed(self) -> _Chain:
        return _Chain(self.pts[::-1], self.short, self.total)


def _chain_segments(segs: list[_Seg], bridges: list[fitz.Rect]) -> list[_Chain]:
    """Join touching strokes, dash fragments and strokes split by an edge-label
    backdrop into polylines."""
    chains = [_Chain([fitz.Point(s.p), fitz.Point(s.q)], int(s.length <= _DASH_LEN), 1) for s in segs]
    merged = True
    while merged:
        merged = False
        for i in range(len(chains)):
            for j in range(i + 1, len(chains)):
                joined = _try_join(chains[i], chains[j], bridges)
                if joined is not None:
                    chains[i] = joined
                    del chains[j]
                    merged = True
                    break
            if merged:
                break
    return chains


def _try_join(a: _Chain, b: _Chain, bridges: list[fitz.Rect]) -> _Chain | None:
    for a_rev in (False, True):
        for b_rev in (False, True):
            aa = a.reversed() if a_rev else a
            bb = b.reversed() if b_rev else b
            if _joinable(aa, bb, bridges):
                return _Chain(aa.pts + bb.pts, aa.short + bb.short, aa.total + bb.total)
    return None


def _joinable(a: _Chain, b: _Chain, bridges: list[fitz.Rect]) -> bool:
    end, start = a.pts[-1], b.pts[0]
    gap = math.dist(end, start)
    if gap <= 0.8:
        return True
    if any(_near(r, end) and _near(r, start) for r in bridges):
        return _collinear(a.pts, b.pts, 15)
    if gap > _DASH_GAP:
        return False
    if a.short and b.short:
        return _angle(_dir(a.pts[-2], a.pts[-1]), _dir(b.pts[0], b.pts[1])) < 75
    return _collinear(a.pts, b.pts, 8)


def _near(r: fitz.Rect, p: fitz.Point) -> bool:
    return _rect_point_dist(r, p) < 2.5


def _collinear(aa: list[fitz.Point], bb: list[fitz.Point], tolerance: float) -> bool:
    d1 = _dir(aa[-2], aa[-1])
    d2 = _dir(bb[0], bb[1])
    g = _dir(aa[-1], bb[0])
    return _angle(d1, d2) < tolerance and (g is None or _angle(d1, g) < tolerance)


def _dir(p: fitz.Point, q: fitz.Point):
    dx, dy = q.x - p.x, q.y - p.y
    n = math.hypot(dx, dy)
    return None if n < 1e-6 else (dx / n, dy / n)


def _angle(u, v) -> float:
    if u is None or v is None:
        return 0.0
    return math.degrees(math.acos(max(-1.0, min(1.0, u[0] * v[0] + u[1] * v[1]))))


def _attach(p: fitz.Point, nodes: list[Node]) -> Node | None:
    """Node whose outline passes closest to p (within tolerance); if p lies
    inside nodes instead, the innermost one."""
    best, best_d = None, 4.0
    for n in nodes:
        d = _dist_to_outline(p, n)
        if d < best_d - 1e-6 or (best is not None and abs(d - best_d) < 1e-6 and n.rect.get_area() < best.rect.get_area()):
            best, best_d = n, d
    if best is not None:
        return best
    inside = [n for n in nodes if n.rect.contains(p)]
    return min(inside, key=lambda n: n.rect.get_area()) if inside else None


def _dist_to_outline(p: fitz.Point, n: Node) -> float:
    r = n.rect
    if n.shape == "usecase":
        cx, cy = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
        a, b = max(r.width / 2, 1), max(r.height / 2, 1)
        k = math.hypot((p.x - cx) / a, (p.y - cy) / b)
        return abs(k - 1) * min(a, b)
    if n.shape == "actor":
        return 0.0 if r.contains(p) or _rect_dist(p, r) < 4 else 99.0
    return _outline_dist(p, n.outline or r)


def _rect_dist(p: fitz.Point, r: fitz.Rect) -> float:
    dx = max(r.x0 - p.x, 0, p.x - r.x1)
    dy = max(r.y0 - p.y, 0, p.y - r.y1)
    return math.hypot(dx, dy)


def _outline_dist(p: fitz.Point, r: fitz.Rect) -> float:
    """Distance from p to the rectangle's outline, if p is within reach of it."""
    if r.x0 - 4 <= p.x <= r.x1 + 4 and r.y0 - 4 <= p.y <= r.y1 + 4:
        return min(abs(p.x - r.x0), abs(p.x - r.x1), abs(p.y - r.y0), abs(p.y - r.y1))
    return 99.0


def _head_at(p: fitz.Point, heads: list[tuple[fitz.Point, str]], prims: _Prims) -> str | None:
    for tip, kind in heads:
        if math.dist(tip, p) < 3.0:
            return kind
    for pts, fill in prims.polys:
        kind = _poly_head(pts, fill, p)
        if kind:
            return kind
    return None


def _luminance(fill: str) -> float:
    r, g, b = (int(fill[i:i + 2], 16) / 255 for i in (1, 3, 5))
    return 0.299 * r + 0.587 * g + 0.114 * b


def _poly_head(pts: list, fill: str | None, p: fitz.Point) -> str | None:
    if min(math.dist(q, p) for q in pts) > 3.0:
        return None
    hollow = fill is None or _luminance(fill) > 0.6
    if len(pts) == 3:
        return "hollow-triangle" if hollow else "triangle"
    return "hollow-diamond" if hollow else "diamond"


# ----------------------------------------------------------- edge labels

_LABEL_REACH = 10.0  # a text line this close to an edge belongs to it
_MULT_REACH = 24.0  # ... and is a multiplicity if also this close to an end
_MULT_MAX_LEN = 8


def _attach_labels(edges: list[Edge], lines: list[TextLine]) -> list[str]:
    """Text lines on/next to an edge become its label (or a multiplicity at
    one of its ends); whatever is left over is a free note."""
    notes = []
    for t in lines:
        edge = _nearest_edge(t, edges)
        if edge is None:
            notes.append(t.text)
            continue
        end = _end_of(t, edge)
        if end == "a":
            edge.mult_a = f"{edge.mult_a} {t.text}".strip()
        elif end == "b":
            edge.mult_b = f"{edge.mult_b} {t.text}".strip()
        else:
            edge.label = f"{edge.label} {t.text}".strip()
    return notes


def _nearest_edge(t: TextLine, edges: list[Edge]) -> Edge | None:
    scored = [(min(_rect_poly_dist(t.rect, path) for path in (e.paths or [e.points])), e) for e in edges]
    scored = [(d, e) for d, e in scored if d <= _LABEL_REACH]
    return min(scored, key=lambda x: x[0])[1] if scored else None


def _end_of(t: TextLine, edge: Edge) -> str:
    """'a'/'b' if the line is a short multiplicity beside that end, else ''."""
    if len(t.text) > _MULT_MAX_LEN:
        return ""
    da = _rect_point_dist(t.rect, edge.points[0])
    db = _rect_point_dist(t.rect, edge.points[-1])
    if min(da, db) > _MULT_REACH:
        return ""
    return "a" if da <= db else "b"


def _rect_point_dist(r: fitz.Rect, p: fitz.Point) -> float:
    return math.hypot(max(r.x0 - p.x, 0, p.x - r.x1), max(r.y0 - p.y, 0, p.y - r.y1))


def _rect_poly_dist(r: fitz.Rect, pts: list[fitz.Point]) -> float:
    best = 1e9
    for a, b in zip(pts, pts[1:]):
        steps = max(int(math.dist(a, b) / 2), 1)
        for i in range(steps + 1):
            p = fitz.Point(a.x + (b.x - a.x) * i / steps, a.y + (b.y - a.y) * i / steps)
            best = min(best, _rect_point_dist(r, p))
    return best


def _seg_dist(p: fitz.Point, a: fitz.Point, b: fitz.Point) -> float:
    dx, dy = b.x - a.x, b.y - a.y
    n = dx * dx + dy * dy
    t = 0.0 if n == 0 else max(0.0, min(1.0, ((p.x - a.x) * dx + (p.y - a.y) * dy) / n))
    return math.hypot(p.x - (a.x + t * dx), p.y - (a.y + t * dy))
