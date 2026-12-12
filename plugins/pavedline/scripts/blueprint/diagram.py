"""Draws one view of the catalogue as SVG. The page and the README use the same drawing. Standard library only.

Colours are CSS variables with a fallback, so the page can restyle the board and the README picture stands alone.
"""
from html import escape

W, H = 188, 62
FONT = "ui-rounded,'SF Pro Rounded','Avenir Next','Segoe UI',system-ui,sans-serif"
KINDS = {"road": "#7A3566", "edge": "#B83A26", "app": "#00677A", "data": "#39489B", "safe": "#35703A"}
LEGEND = [("road", "How your code gets in"), ("traffic", "Requests from people"), ("wire", "Supporting links")]


def _path(points, r=10):
    """A polyline with rounded corners."""
    out = ["M%g %g" % tuple(points[0])]
    for i in range(1, len(points) - 1):
        (px, py), (x, y), (nx, ny) = points[i - 1], points[i], points[i + 1]

        def toward(ax, ay):
            d = abs(ax - x) + abs(ay - y)
            k = min(r, d / 2) / d if d else 0
            return x + (ax - x) * k, y + (ay - y) * k
        a, b = toward(px, py), toward(nx, ny)
        out.append("L%g %g Q%g %g %g %g" % (a + (x, y) + b))
    out.append("L%g %g" % tuple(points[-1]))
    return " ".join(out)


def _text(x, y, s, size, fill, weight=400, anchor="start", extra=""):
    return '<text x="%g" y="%g" font-size="%g" font-weight="%d" fill="%s" text-anchor="%s"%s>%s</text>' % (
        x, y, size, weight, fill, anchor, extra, escape(s))


def _node(n):
    w, h = n.get("w", W), n.get("h", H)
    attrs = 'data-node="%s" data-surface="%s"' % (escape(n["id"]), escape(n.get("surface", "")))
    cx = n["x"] + w / 2
    return "\n".join([
        '<g class="node" %s>' % attrs,
        "<title>%s</title>" % escape("%s: %s" % (n["title"], n["what"])),
        '<rect x="%g" y="%g" width="%g" height="%g" rx="10" fill="%s"/>' % (n["x"], n["y"], w, h, KINDS[n["kind"]]),
        _text(cx, n["y"] + 27, n["title"], 16, "#FFFFFF", 700, "middle"),
        _text(cx, n["y"] + 46, n["sub"], 13, "#FFFFFF", 400, "middle"),
        "</g>"])


def render(view, catalog):
    v = catalog["views"][view]
    w, h, f = v["width"], v["height"], v["frame"]
    ink, mute = "var(--board-ink,#1F2A28)", "var(--board-mute,#52605C)"
    o = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" width="%d" height="%d" role="img" '
         'aria-label="%s" font-family="%s">' % (w, h, w, h, escape(v["title"] + ". " + v["caption"]), escape(FONT)),
         '<rect width="%d" height="%d" rx="18" fill="var(--board,#E6EDE8)"/>' % (w, h),
         '<rect x="%(x)g" y="%(y)g" width="%(w)g" height="%(h)g" rx="16" fill="var(--board-frame,#F7FAF7)"/>' % f,
         _text(f["x"] + 24, f["y"] + 36, f["title"], 18, ink, 700)]
    for z in v["zones"]:
        o.append('<rect x="%g" y="%g" width="%g" height="%g" rx="14" fill="%s" fill-opacity="0.13"/>' % (
            z["x"], z["y"], z["w"], z["h"], KINDS[z["kind"]]))
        o.append(_text(z["x"] + 26, z["y"] + 24, z["title"], 15, ink, 700))
    for p in v["wires"]:
        o.append('<path d="%s" fill="none" stroke="%s" stroke-width="2" stroke-dasharray="2 6" stroke-linecap="round"/>'
                 % (_path(p), mute))
    for p in v["traffic"]:
        o.append('<path d="%s" fill="none" stroke="%s" stroke-width="3" stroke-linecap="round"/>' % (_path(p), KINDS["edge"]))
    road = _path(v["road"], 22)
    o.append('<path d="%s" fill="none" stroke="var(--road,#2A3331)" stroke-width="24" stroke-linecap="round"/>' % road)
    o.append('<path class="lane" d="%s" fill="none" stroke="#FFC531" stroke-width="3" stroke-dasharray="14 12"/>' % road)
    o += [_node(n) for n in v["nodes"]]
    y = h - 66
    for kind, label in LEGEND:
        if kind == "road":
            o.append('<path d="M40 %g h40" stroke="var(--road,#2A3331)" stroke-width="14" stroke-linecap="round"/>' % y)
            o.append('<path d="M40 %g h40" stroke="#FFC531" stroke-width="2.5" stroke-dasharray="9 7"/>' % y)
        elif kind == "traffic":
            o.append('<path d="M36 %g h48" stroke="%s" stroke-width="3" stroke-linecap="round"/>' % (y, KINDS["edge"]))
        else:
            o.append('<path d="M36 %g h48" stroke="%s" stroke-width="2" stroke-dasharray="2 6" stroke-linecap="round"/>' % (y, mute))
        o.append(_text(98, y + 4, label, 13, ink))
        y += 24
    o.append("</svg>\n")
    return "\n".join(o)
