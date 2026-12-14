"""A tiny SVG plotting helper for the write-up figures (no dependencies).

Style follows debate/chart.py: white surface, thin marks, recessive grid, text in
ink colours, series colours from a fixed categorical order, hover titles on marks,
and a visible SIMULATED line on every figure built from simulated data.
"""

from __future__ import annotations

from html import escape

INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
# Categorical order (blue, orange, aqua, yellow), never cycled.
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]
BAND = "#cce3fd"
FONT = "system-ui,-apple-system,Segoe UI,sans-serif"


class Plot:
    def __init__(self, title: str, subtitle: str = "", simulated: bool = True, signature: str = "",
                 w: int = 820, h: int = 480, left: int = 78, right: int = 30, bottom: int = 72, source: str = ""):
        self.w, self.h = w, h
        self.L, self.R, self.B = left, right, bottom
        self.T = 96 if (simulated or source) else 76
        self.title, self.subtitle, self.simulated, self.signature = title, subtitle, simulated, signature
        self.source = source  # for real data: names where the data came from, in place of the SIMULATED line
        self.body: list[str] = []
        self.legend_items: list[tuple[str, str, bool]] = []
        self.x0 = self.x1 = self.y0 = self.y1 = None

    # ---- scales
    def xlim(self, x0, x1, ticks, label, fmt=str):
        self.x0, self.x1, self.xticks, self.xlabel, self.xfmt = x0, x1, ticks, label, fmt

    def ylim(self, y0, y1, ticks, label, fmt=str):
        self.y0, self.y1, self.yticks, self.ylabel, self.yfmt = y0, y1, ticks, label, fmt

    def px(self, x):
        return self.L + (x - self.x0) / (self.x1 - self.x0) * (self.w - self.L - self.R)

    def py(self, y):
        return self.T + (self.y1 - y) / (self.y1 - self.y0) * (self.h - self.T - self.B)

    # ---- marks
    def line(self, xs, ys, color=SERIES[0], width=2, dash=None, label=None, title=None):
        pts = " L".join(f"{self.px(x):.1f},{self.py(y):.1f}" for x, y in zip(xs, ys))
        d = f' stroke-dasharray="{dash}"' if dash else ""
        t = f"<title>{escape(title)}</title>" if title else ""
        self.body.append(f'<path d="M{pts}" fill="none" stroke="{color}" stroke-width="{width}"{d}>{t}</path>')
        if label:
            self.legend_items.append((label, color, False))

    def band(self, xs, lo, hi, color=BAND, opacity=0.6):
        pts = [f"{self.px(x):.1f},{self.py(y):.1f}" for x, y in zip(xs, hi)]
        pts += [f"{self.px(x):.1f},{self.py(y):.1f}" for x, y in reversed(list(zip(xs, lo)))]
        self.body.append(f'<polygon points="{" ".join(pts)}" fill="{color}" opacity="{opacity}"/>')

    def point(self, x, y, color=SERIES[0], lo=None, hi=None, title=None, r=5, label=None, hollow=False):
        g = ["<g>"]
        if title:
            g.append(f"<title>{escape(title)}</title>")
        if lo is not None and hi is not None:
            g.append(f'<line x1="{self.px(x):.1f}" x2="{self.px(x):.1f}" y1="{self.py(lo):.1f}" '
                     f'y2="{self.py(hi):.1f}" stroke="{color}" stroke-width="2"/>')
        fill = "#ffffff" if hollow else color
        sc = color if hollow else "#ffffff"
        g.append(f'<circle cx="{self.px(x):.1f}" cy="{self.py(y):.1f}" r="{r}" fill="{fill}" stroke="{sc}" stroke-width="2"/>')
        g.append("</g>")
        self.body.append("".join(g))
        if label:
            self.legend_items.append((label, color, True))

    def hline(self, y, text=None, dash="2 3", color=INK2, anchor="end"):
        self.body.append(f'<line x1="{self.L}" x2="{self.w - self.R}" y1="{self.py(y):.1f}" y2="{self.py(y):.1f}" '
                         f'stroke="{color}" stroke-width="1" stroke-dasharray="{dash}"/>')
        if text:
            x = self.w - self.R - 4 if anchor == "end" else self.L + 6
            self.body.append(f'<text x="{x}" y="{self.py(y) - 6:.1f}" font-size="11" text-anchor="{anchor}" fill="{INK2}">{escape(text)}</text>')

    def vline(self, x, text=None, dash="2 3"):
        self.body.append(f'<line x1="{self.px(x):.1f}" x2="{self.px(x):.1f}" y1="{self.T}" y2="{self.h - self.B}" '
                         f'stroke="{INK2}" stroke-width="1" stroke-dasharray="{dash}"/>')
        if text:
            self.body.append(f'<text x="{self.px(x) + 5:.1f}" y="{self.T + 12}" font-size="11" fill="{INK2}">{escape(text)}</text>')

    def label(self, x, y, text, color=INK, anchor="start", size=11, dx=0, dy=0, weight="400"):
        self.body.append(f'<text x="{self.px(x) + dx:.1f}" y="{self.py(y) + dy:.1f}" font-size="{size}" '
                         f'text-anchor="{anchor}" font-weight="{weight}" fill="{color}">{escape(text)}</text>')

    def raw(self, svg: str):
        self.body.append(svg)

    # ---- output
    def render(self, aria: str | None = None) -> str:
        w, h, L, R, T, B = self.w, self.h, self.L, self.R, self.T, self.B
        o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
             f'font-family="{FONT}" role="img" aria-label="{escape(aria or self.title)}">',
             f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
             f'<text x="{L}" y="26" font-size="16" font-weight="600" fill="{INK}">{escape(self.title)}</text>']
        if self.subtitle:
            o.append(f'<text x="{L}" y="48" font-size="12" fill="{INK2}">{escape(self.subtitle)}</text>')
        if self.simulated:
            o.append(f'<text x="{L}" y="68" font-size="12" font-weight="600" fill="{INK}">'
                     f'SIMULATED DATA: invented judges and debaters, used to design the experiment.</text>')
        elif self.source:
            o.append(f'<text x="{L}" y="68" font-size="12" font-weight="600" fill="{INK}">REAL DATA: {escape(self.source)}</text>')
        if self.x0 is not None:
            for t in self.yticks:
                o.append(f'<line x1="{L}" x2="{w - R}" y1="{self.py(t):.1f}" y2="{self.py(t):.1f}" stroke="{GRID}"/>')
                o.append(f'<text x="{L - 8}" y="{self.py(t) + 4:.1f}" font-size="12" text-anchor="end" fill="{INK2}">{escape(self.yfmt(t))}</text>')
            for t in self.xticks:
                o.append(f'<line x1="{self.px(t):.1f}" x2="{self.px(t):.1f}" y1="{T}" y2="{h - B}" stroke="{GRID}"/>')
                o.append(f'<text x="{self.px(t):.1f}" y="{h - B + 18}" font-size="12" text-anchor="middle" fill="{INK2}">{escape(self.xfmt(t))}</text>')
            o.append(f'<line x1="{L}" x2="{w - R}" y1="{h - B}" y2="{h - B}" stroke="{AXIS}"/>')
            o.append(f'<text x="{(L + w - R) / 2}" y="{h - 24}" font-size="13" text-anchor="middle" fill="{INK}">{escape(self.xlabel)}</text>')
            o.append(f'<text transform="translate(20,{(T + h - B) / 2}) rotate(-90)" font-size="13" '
                     f'text-anchor="middle" fill="{INK}">{escape(self.ylabel)}</text>')
        o += self.body
        if self.legend_items:  # one row, top right of the plot area
            x = w - R
            items = []
            for text, color, dot in reversed(self.legend_items):
                tw = 7 * len(text) + 26
                x -= tw
                mark = (f'<circle cx="{x + 6}" cy="{T - 10}" r="5" fill="{color}"/>' if dot else
                        f'<line x1="{x}" x2="{x + 14}" y1="{T - 10}" y2="{T - 10}" stroke="{color}" stroke-width="3"/>')
                items.append(mark + f'<text x="{x + 19}" y="{T - 6}" font-size="12" fill="{INK2}">{escape(text)}</text>')
            o += items
        if self.signature:
            o.append(f'<text x="{w - R}" y="{h - 6}" font-size="11" text-anchor="end" fill="{INK2}">{escape(self.signature)}</text>')
        o.append("</svg>")
        return "\n".join(o)
