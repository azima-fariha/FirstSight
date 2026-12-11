#!/usr/bin/env python3
"""Draw the project diagrams into docs/diagrams/. Usage: python3 scripts/make_diagrams.py"""

import json
import math
import textwrap
from html import escape
from pathlib import Path

from validate import CORPUS, load_yaml, targets

OUT = CORPUS.parent / "docs" / "diagrams"

BG, GRID = "#0B1220", "#16233A"
TEXT, DIM, LINE = "#F1F5F9", "#94A3B8", "#64748B"
FONT = "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
# kind -> (outline, fill)
KINDS = {
    "protocol": ("#FB7185", "#2A1220"),
    "question": ("#38BDF8", "#0C2236"),
    "choice": ("#22D3EE", "#0A2830"),
    "procedure": ("#34D399", "#0A2A22"),
    "handoff": ("#A78BFA", "#1E1738"),
    "end": ("#94A3B8", "#172033"),
    "ai": ("#FBBF24", "#2A2008"),
}


def text(x, y, s, size=12, color=TEXT, anchor="start", weight=400):
    # SVG collapses repeated spaces, so use non-breaking ones to keep columns aligned.
    shown = escape(str(s)).replace("  ", "\u00a0\u00a0")
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{color}" '
            f'text-anchor="{anchor}" font-weight="{weight}">{shown}</text>')


def rect(x, y, w, h, kind, dashed=False, width=1.5):
    stroke, fill = KINDS[kind]
    dash = ' stroke-dasharray="6 4"' if dashed else ""
    return (f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="8" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="{width}"{dash}/>')


def card(x, y, w, h, kind, title, lines=(), dashed=False):
    """A box with a coloured title and dim detail lines."""
    out = [rect(x, y, w, h, kind, dashed), text(x + 14, y + 25, title, 14, KINDS[kind][0], weight=700)]
    out += [text(x + 14, y + 48 + i * 18, line, 12, TEXT) for i, line in enumerate(lines)]
    return "".join(out)


def path(d, color=LINE, dashed=False, arrow=True, width=1.5, opacity=1):
    dash = ' stroke-dasharray="6 4"' if dashed else ""
    head = ' marker-end="url(#arrow)"' if arrow else ""
    return (f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{width}" '
            f'opacity="{opacity}"{dash}{head}/>')


def save(name, width, height, title, subtitle, body):
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="{FONT}">'
        f'<title>{escape(title)}</title>'
        '<defs>'
        f'<pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">'
        f'<path d="M40 0H0V40" fill="none" stroke="{GRID}"/></pattern>'
        '<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
        'orient="auto-start-reverse"><path d="M1 1L9 5L1 9" fill="none" stroke="context-stroke" '
        'stroke-width="1.6"/></marker>'
        '</defs>'
        f'<rect width="{width}" height="{height}" fill="{BG}"/>'
        f'<rect width="{width}" height="{height}" fill="url(#grid)"/>'
        + text(40, 46, title, 22, TEXT, weight=700)
        + text(40, 70, subtitle, 13, DIM)
        + body
        + "</svg>"
    )
    (OUT / f"{name}.svg").write_text(svg, encoding="utf-8")


def legend(x, y, kinds):
    out = []
    for label, kind in kinds:
        out.append(rect(x, y - 11, 14, 14, kind))
        out.append(text(x + 22, y, label, 12, DIM))
        x += 46 + len(label) * 7.3
    return "".join(out)


# ---------------------------------------------------------------- schema

def schema_diagram():
    schema = json.loads((CORPUS / "schema" / "protocol.schema.json").read_text())
    notes = {
        "id": "file name", "title": "shown to user", "urgency": "critical | urgent | ...",
        "match": "phrases a user types", "red_flags": "jump to another", "start": "first node",
        "nodes": "the decision tree", "never_do": "warnings", "evacuate_if": "get help when",
        "sources": "where it came from", "review": "medical sign-off",
    }

    def rows(spec, skip=("type",)):
        required = spec.get("required", [])
        return [k if k in required else k + "?" for k in spec["properties"] if k not in skip]

    b = []
    fields = rows(schema)
    b.append(rect(40, 110, 340, 62 + 28 * len(fields), "protocol"))
    b.append(text(58, 138, "PROTOCOL  (one YAML file)", 14, KINDS["protocol"][0], weight=700))
    ys = {}
    for i, name in enumerate(fields):
        y = ys[name] = 176 + i * 28
        b.append(text(58, y, name, 13))
        b.append(text(362, y, notes.get(name, ""), 11, DIM, "end"))

    descriptions = {
        "question": "asks yes / no / not sure",
        "choice": "pick one from a list",
        "procedure": "shows Step 1 of N",
        "handoff": "switches protocol",
        "end": "closing advice",
    }
    y = 110
    bus = 440
    mids = []
    positions = {}
    for kind in ["question", "choice", "procedure", "handoff", "end"]:
        spec = schema["$defs"][kind]
        names = rows(spec)
        h = 62 + 18 * len(names)
        b.append(card(500, y, 300, h, kind, kind, names))
        b.append(text(786, y + 25, descriptions[kind], 11, DIM, "end"))
        positions[kind] = (y, h)
        mids.append(y + h / 2)
        y += h + 24

    ny = ys["nodes"] - 4
    b.append(path(f"M380 {ny}H{bus}", arrow=False))
    b.append(path(f"M{bus} {min(mids + [ny])}V{max(mids + [ny])}", arrow=False))
    b += [path(f"M{bus} {m}H498") for m in mids]

    py, ph = positions["procedure"]
    step = schema["$defs"]["procedure"]["properties"]["steps"]["items"]
    b.append(card(880, py, 280, 62 + 18 * len(step["properties"]), "procedure", "step",
                  rows(step), dashed=True))
    b.append(path(f"M800 {py + ph / 2}H878"))
    b.append(text(880, py - 12, "steps[] holds many of these", 11, DIM))

    qy, qh = positions["question"]
    b.append(card(880, qy, 280, 116, "question", "answers",
                  ["yes    -> next node", "no     -> next node", "unsure -> the safer node"], dashed=True))
    b.append(path(f"M800 {qy + 58}H878"))

    top = 176 + 28 * len(fields) + 40
    source = schema["properties"]["sources"]["items"]
    review = schema["properties"]["review"]
    b.append(card(40, top, 340, 100, "end", "sources[]  -> sources.yaml", rows(source)))
    b.append(card(40, top + 124, 340, 136, "ai", "review", rows(review)))

    height = max(y, top + 124 + 136) + 70
    b.append(legend(40, height - 30, [(k, k) for k in descriptions]))
    b.append(text(1160, height - 30, "? = optional", 12, DIM, "end"))
    save("schema", 1200, height, "Corpus schema",
         "Every emergency is one decision tree. The app only walks it.", "".join(b))


# ---------------------------------------------------------------- how it works

def how_it_works_diagram(count):
    b = []

    def box(x, y, kind, title, lines, w=230, h=120):
        b.append(card(x, y, w, h, kind, title, lines))

    box(40, 120, "end", "1. You describe", ['"my friend cut his', ' leg, lots of blood"'])
    box(350, 120, "ai", "2. Local AI picks", ["runs on your device", "no internet needed", "-> severe-bleeding"])
    box(660, 120, "end", "3. You confirm", ['"Severe bleeding?"', "[ yes ]  [ no ]"])
    box(660, 340, "question", "4. It asks", ["Is something stuck", "in the wound?", "[yes] [no] [not sure]"])
    box(350, 340, "procedure", "5. It guides", ["Step 1 of 5", "Press hard, directly", "on the wound."])
    box(40, 340, "handoff", "6. Next", ["another protocol,", "or what to watch for", "until help comes"])
    b.append(path("M270 180H348"))
    b.append(path("M580 180H658"))
    b.append(path("M775 240V338"))
    b.append(path("M660 375H582"))
    b.append(path("M582 425H658", dashed=True))
    b.append(text(620, 449, "ask again", 11, DIM, "middle"))
    b.append(path("M350 400H272"))

    b.append(rect(350, 540, 540, 90, "protocol"))
    b.append(text(620, 575, f"Corpus: {count} protocols in YAML", 15, KINDS["protocol"][0], "middle", 700))
    b.append(text(620, 603, "every question and step is shown word for word", 12, TEXT, "middle"))
    b.append(path("M775 538V462", KINDS["protocol"][0], dashed=True))
    b.append(path("M465 538V462", KINDS["protocol"][0], dashed=True))

    b.append(rect(930, 120, 230, 120, "ai", dashed=True))
    b.append(text(946, 148, "The rule", 14, KINDS["ai"][0], weight=700))
    for i, line in enumerate(["The AI only chooses.", "It never writes", "medical instructions."]):
        b.append(text(946, 174 + i * 18, line, 12))
    b.append(text(40, 668, "The app is planned, not built yet.", 12, DIM))
    save("how-it-works", 1200, 690, "How the app works",
         "From a panicked sentence to one step at a time, fully offline.", "".join(b))


# ---------------------------------------------------------------- protocol map

THEMES = [
    ("Start here", "protocol", ["assess-scene"]),
    ("Breathing and heart", "question", ["cpr", "unresponsive-breathing", "choking", "drowning", "asthma", "chest-pain"]),
    ("Injuries", "procedure", ["severe-bleeding", "shock", "head-spine-injury", "fracture-sprain", "burns",
                               "wounds-infection", "eye-injury"]),
    ("Illness", "handoff", ["anaphylaxis", "stroke", "seizure", "low-blood-sugar", "poisoning", "dehydration"]),
    ("Outdoors", "ai", ["snake-bite", "stings-animal-bites", "hypothermia", "heat-stroke", "frostbite", "lightning"]),
]


def protocol_map_diagram(protocols):
    order = [(p, kind) for _, kind, names in THEMES for p in names if p in protocols]
    listed = {p for p, _ in order}
    order += [(p, "end") for p in sorted(protocols) if p not in listed]

    cx, cy, r = 600, 590, 350
    angle = {p: -math.pi / 2 + 2 * math.pi * i / len(order) for i, (p, _) in enumerate(order)}
    point = {p: (cx + r * math.cos(a), cy + r * math.sin(a)) for p, a in angle.items()}
    kind_of = dict(order)

    links, to_cpr = set(), set()
    for pid, data in protocols.items():
        handoffs = {n["protocol"] for n in data["nodes"].values() if n["type"] == "handoff"}
        flags = {f["protocol"] for f in data["red_flags"]}
        if "cpr" in handoffs | flags:
            to_cpr.add(pid)
        links |= {(pid, t) for t in handoffs if t != "cpr"}

    b = []
    # Draw the many links from the entry point first and faintly.
    for src, dst in sorted(links, key=lambda link: (link[0] != "assess-scene", link)):
        (x1, y1), (x2, y2) = point[src], point[dst]
        # Stop short of the dot so the arrowhead stays visible.
        pull = 0.8 * math.hypot(x2 - x1, y2 - y1) / (2 * r)
        qx, qy = (x1 + x2) / 2 * (1 - pull) + cx * pull, (y1 + y2) / 2 * (1 - pull) + cy * pull
        dx, dy = x2 - qx, y2 - qy
        length = math.hypot(dx, dy)
        ex, ey = x2 - dx / length * 10, y2 - dy / length * 10
        entry = src == "assess-scene"
        b.append(path(f"M{x1:.1f} {y1:.1f}Q{qx:.1f} {qy:.1f} {ex:.1f} {ey:.1f}",
                      KINDS["protocol" if entry else kind_of[src]][0],
                      width=1 if entry else 1.8, opacity=0.28 if entry else 0.9))

    for pid, _ in order:
        a = angle[pid]
        x, y = point[pid]
        stroke, fill = KINDS[kind_of[pid]]
        b.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="7" fill="{stroke}"/>')
        label = pid
        w = len(label) * 8 + (58 if pid in to_cpr else 22)
        lx, ly = cx + (r + 22) * math.cos(a), cy + (r + 30) * math.sin(a)
        c = math.cos(a)
        left = lx - w / 2 if abs(c) < 0.2 else (lx if c > 0 else lx - w)
        b.append(rect(left, ly - 13, w, 26, kind_of[pid]))
        b.append(text(left + 11, ly + 4.5, label, 13))
        if pid in to_cpr:
            bx = left + w - 36
            b.append(f'<rect x="{bx:.1f}" y="{ly - 8:.1f}" width="29" height="16" rx="8" fill="#E11D48"/>')
            b.append(text(bx + 14.5, ly + 3.5, "CPR", 9, "#FFFFFF", "middle", 700))

    x = 40
    for name, kind, _ in THEMES:
        b.append(rect(x, 1051, 14, 14, kind))
        b.append(text(x + 22, 1062, name, 12, DIM))
        x += 52 + len(name) * 7.3
    b.append(text(40, 1090, "Arrow = one protocol hands over to another.  Red CPR tag = it can send you to CPR "
                            "(those arrows are hidden).", 12, DIM))
    save("protocol-map", 1200, 1110, f"Protocol map: {len(protocols)} protocols",
         "Faint lines fan out from the first check. Bright lines are handoffs between emergencies.", "".join(b))


# ---------------------------------------------------------------- decision tree

NODE_W, DUMMY_W, GAP_X, GAP_Y = 262, 14, 26, 84


def node_lines(node):
    """(title, detail lines) shown inside a tree box."""
    wrap = lambda s: textwrap.wrap(s, 33)
    if node["type"] in ("question", "choice"):
        return "question" if node["type"] == "question" else "choice", wrap(node["ask"])
    if node["type"] == "procedure":
        lines = []
        for i, step in enumerate(node["steps"], 1):
            parts = textwrap.wrap(step["do"], 30)
            lines.append(f"{i}. {parts[0]}")
            lines += [f"   {p}" for p in parts[1:]]
        return node["title"], lines
    if node["type"] == "handoff":
        return "go to " + node["protocol"], wrap(node["say"])
    return "keep watching", wrap(node["say"])


def tree_diagram(protocol):
    nodes = protocol["nodes"]

    # Layer = longest path from the start, so every arrow points downwards.
    done, post = set(), []

    def visit(name, stack):
        if name in stack:
            raise ValueError(f"{protocol['id']} has a loop; this layout needs a tree without loops")
        if name not in done:
            for t in targets(nodes[name]):
                visit(t, stack | {name})
            done.add(name)
            post.append(name)

    visit(protocol["start"], frozenset())
    layer = {protocol["start"]: 0}
    for name in reversed(post):
        for t in targets(nodes[name]):
            layer[t] = max(layer.get(t, 0), layer[name] + 1)

    edges = {}
    for name in reversed(post):
        node = nodes[name]
        if node["type"] == "question":
            for answer, t in node["answers"].items():
                label = "not sure" if answer == "unsure" else answer
                edges.setdefault((name, t), []).append(label)
        else:
            for t in targets(node):
                edges.setdefault((name, t), [])

    rows = [[] for _ in range(max(layer.values()) + 1)]
    for name in reversed(post):
        rows[layer[name]].append(name)

    # Long arrows get an invisible placeholder in each row they pass, so they never cross a box.
    chains = []
    for (src, dst), labels in edges.items():
        chain = [src]
        for level in range(layer[src] + 1, layer[dst]):
            dummy = (src, dst, level)
            rows[level].append(dummy)
            chain.append(dummy)
        chains.append((chain + [dst], labels))

    above, below = {}, {}
    for chain, _ in chains:
        for a, c in zip(chain, chain[1:]):
            below.setdefault(a, []).append(c)
            above.setdefault(c, []).append(a)

    width_of = lambda n: NODE_W if isinstance(n, str) else DUMMY_W
    x = {}

    def spread(row):
        total = sum(width_of(n) for n in row) + GAP_X * (len(row) - 1)
        left = -total / 2
        for n in row:
            x[n] = left + width_of(n) / 2
            left += width_of(n) + GAP_X

    for row in rows:
        spread(row)
    for sweep in range(8):
        down = sweep % 2 == 0
        links = above if down else below
        for row in (rows if down else rows[::-1]):
            row.sort(key=lambda n: sum(x[m] for m in links[n]) / len(links[n]) if n in links else x[n])
            spread(row)

    extent = max(abs(x[n]) + width_of(n) / 2 for row in rows for n in row)
    width = max(1200, int(extent * 2) + 80)
    cx = width / 2

    titles = {n: textwrap.wrap(node_lines(nodes[n])[0], 30) for n in nodes}
    heights = {n: 31 + 17 * (len(titles[n]) + len(node_lines(nodes[n])[1])) for n in nodes}
    top, y = [], 110
    row_height = []
    for row in rows:
        h = max([heights[n] for n in row if isinstance(n, str)] or [60])
        top.append(y)
        row_height.append(h)
        y += h + GAP_Y

    level_of = lambda n: layer[n] if isinstance(n, str) else n[2]
    b, labels_out = [], []
    for chain, labels in chains:
        src, dst = chain[0], chain[-1]
        outs = sorted(below[src], key=lambda n: x[n])
        ins = sorted(above[dst], key=lambda n: x[n])
        sx = cx + x[src] + (outs.index(chain[1]) - (len(outs) - 1) / 2) * 104
        sy = top[level_of(src)] + heights[src]
        d = f"M{sx:.1f} {sy:.1f}"
        px = sx
        for a, c in zip(chain, chain[1:]):
            level = level_of(c)
            if c == dst:
                nx = cx + x[dst] + (ins.index(a) - (len(ins) - 1) / 2) * 34
            else:
                nx = cx + x[c]
            start_y = top[level] - GAP_Y
            d += f"V{start_y:.1f}C{px:.1f} {start_y + 50:.1f} {nx:.1f} {top[level] - 50:.1f} {nx:.1f} {top[level]:.1f}"
            if c != dst:
                d += f"V{top[level] + row_height[level]:.1f}"
            px = nx
        b.append(path(d, KINDS[nodes[src]["type"]][0], opacity=0.75))
        if labels:
            label = " / ".join(labels)
            w = len(label) * 6.8 + 14
            labels_out.append(f'<rect x="{sx - w / 2:.1f}" y="{sy + 6:.1f}" width="{w:.1f}" height="18" rx="9" '
                              f'fill="{BG}" stroke="{KINDS["question"][0]}"/>')
            labels_out.append(text(sx, sy + 19, label, 11, TEXT, "middle"))

    for name, node in nodes.items():
        lines = node_lines(node)[1]
        nx, ny = cx + x[name] - NODE_W / 2, top[layer[name]]
        b.append(rect(nx, ny, NODE_W, heights[name], node["type"]))
        b += [text(nx + 12, ny + 22 + i * 17, t, 13, KINDS[node["type"]][0], weight=700)
              for i, t in enumerate(titles[name])]
        body_y = ny + 25 + 17 * len(titles[name])
        b += [text(nx + 12, body_y + i * 17, line, 11.5) for i, line in enumerate(lines)]

    height = y - GAP_Y + 70
    b += labels_out
    b.append(legend(40, height - 28, [("question", "question"), ("steps", "procedure"), ("finish", "end")]))
    save(f"{protocol['id']}-tree", width, int(height), f"Decision tree: {protocol['title'].lower()}",
         "Generated from the corpus. Not medically reviewed.", "".join(b))


# ---------------------------------------------------------------- review flow

def review_flow_diagram(protocols, scenarios):
    total = len(protocols)
    reviewed = sum(p["review"]["status"] == "reviewed" for p in protocols.values())
    open_points = sum(len(p["review"]["check"]) for p in protocols.values())
    stages = [
        ("end", "Sources", ["IFRC and ERC 2025", "guidelines, plus", "official web pages"]),
        ("procedure", "Write", [f"{total} protocols", "in our own words,", "sources cited"]),
        ("question", "Check", ["validate.py:", "no dead ends,", f"{scenarios} scenarios"]),
        ("ai", "Medical review", [f"{reviewed} of {total} done", f"{open_points} open points", "to confirm"]),
        ("protocol", "Release", ["only reviewed", "protocols should", "be relied on"]),
    ]
    b = []
    for i, (kind, title, lines) in enumerate(stages):
        x = 40 + i * 232
        b.append(card(x, 150, 192, 120, kind, title, lines))
        if i:
            b.append(path(f"M{x - 40} 210H{x - 2}"))
    if reviewed < total:
        x = 40 + 3 * 232 + 96
        b.append(rect(x - 70, 99, 140, 28, "ai"))
        b.append(text(x, 118, "YOU ARE HERE", 12, KINDS["ai"][0], "middle", 700))
        b.append(path(f"M{x} 127V148", KINDS["ai"][0]))
    b.append(path("M600 272V330H368V272", KINDS["question"][0], dashed=True))
    b.append(text(484, 352, "a check fails: fix it", 12, DIM, "middle"))
    b.append(path("M832 272V390H320V272", KINDS["ai"][0], dashed=True))
    b.append(text(576, 412, "reviewer asks for changes", 12, DIM, "middle"))
    save("review-flow", 1200, 450, "From source to safe",
         "What a protocol goes through before anyone should trust it.", "".join(b))


# ---------------------------------------------------------------- page

PAGES = [
    ("how-it-works", "How the app works"),
    ("schema", "Corpus schema"),
    ("protocol-map", "Protocol map"),
    ("severe-bleeding-tree", "One decision tree"),
    ("review-flow", "Safety and review"),
]


def index_page():
    nav = "".join(f'<a href="#{n}">{t}</a>' for n, t in PAGES)
    figures = "".join(
        f'<figure id="{n}"><a href="{n}.svg"><img src="{n}.svg" alt="{t}"></a></figure>' for n, t in PAGES)
    (OUT / "index.html").write_text(
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>First Aid AI diagrams</title><style>'
        f'body{{margin:0;background:{BG};color:{TEXT};font-family:{FONT}}}'
        'main{max-width:1200px;margin:0 auto;padding:16px}'
        f'nav{{display:flex;flex-wrap:wrap;gap:8px}}nav a{{color:{TEXT};text-decoration:none;'
        f'border:1px solid {LINE};border-radius:8px;padding:8px 12px;font-size:13px}}'
        'figure{margin:24px 0}img{width:100%;height:auto;border:1px solid #1E2D48;border-radius:12px}'
        f'</style></head><body><main><nav>{nav}</nav>{figures}</main></body></html>',
        encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    protocols = {p.stem: load_yaml(p) for p in sorted((CORPUS / "protocols").glob("*.yaml"))}
    scenarios = load_yaml(CORPUS / "tests" / "scenarios.yaml")["scenarios"]
    schema_diagram()
    how_it_works_diagram(len(protocols))
    protocol_map_diagram(protocols)
    tree_diagram(protocols["severe-bleeding"])
    review_flow_diagram(protocols, len(scenarios))
    index_page()
    print(f"Wrote {len(PAGES)} diagrams to {OUT}")


if __name__ == "__main__":
    main()
