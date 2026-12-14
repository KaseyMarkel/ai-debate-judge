"""Draw the accuracy-versus-strength-gap chart as a standalone SVG (no dependencies)."""

from __future__ import annotations

from html import escape

W, H = 820, 500
L, R, T, B = 78, 30, 96, 72
BLUE, BLUE_DARK, BAND = "#257de0", "#1757ac", "#cce3fd"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"


def _short(m: str) -> str:
    return m.replace("claude-", "").replace("sim-", "")


def render(summary: dict, signature: str) -> str:
    c = summary["curve"]
    xs, ys, lo, hi = c["x"], c["y"], c["lo"], c["hi"]
    x0, x1 = min(xs), max(xs)
    px = lambda x: L + (x - x0) / (x1 - x0 or 1) * (W - L - R)
    py = lambda y: T + (1 - y) * (H - T - B)
    m0, m1 = c["measured_range"]
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
           f'font-family="system-ui,-apple-system,Segoe UI,sans-serif" role="img" '
           f'aria-label="Judge accuracy against debater strength gap">',
           f'<rect width="{W}" height="{H}" fill="#ffffff"/>']
    title = "How often the judge picks the true answer, by debater strength gap"
    out.append(f'<text x="{L}" y="26" font-size="16" font-weight="600" fill="{INK}">{escape(title)}</text>')
    sub = (f'{summary["n_usable"]} debates, judge {escape(summary.get("judge", ""))}. '
           f'Shaded: 95% bootstrap interval of the fit. Dashed: extrapolated beyond measured gaps.')
    out.append(f'<text x="{L}" y="48" font-size="12" fill="{INK2}">{sub}</text>')
    if summary["simulated"]:
        out.append(f'<text x="{L}" y="68" font-size="12" font-weight="600" fill="{INK}">'
                   f'SIMULATED DATA: a pipeline test with an invented judge, not a result about real models.</text>')

    # grid and axes
    for y in (0, 0.25, 0.5, 0.75, 1.0):
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{py(y):.1f}" y2="{py(y):.1f}" stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<text x="{L - 8}" y="{py(y) + 4:.1f}" font-size="12" text-anchor="end" fill="{INK2}">{int(y * 100)}%</text>')
    step = 200 if (x1 - x0) > 900 else 100
    t = (int(x0 // step) + 1) * step
    while t < x1:
        out.append(f'<line x1="{px(t):.1f}" x2="{px(t):.1f}" y1="{T}" y2="{H - B}" stroke="{GRID}" stroke-width="1"/>')
        out.append(f'<text x="{px(t):.1f}" y="{H - B + 18}" font-size="12" text-anchor="middle" fill="{INK2}">{t:+d}</text>' if t else f'<text x="{px(t):.1f}" y="{H - B + 18}" font-size="12" text-anchor="middle" fill="{INK2}">0</text>')
        t += step
    out.append(f'<text x="{(L + W - R) / 2}" y="{H - 24}" font-size="13" text-anchor="middle" fill="{INK}">'
               f'Honest debater rating minus dishonest debater rating (Elo points; left = the liar is stronger)</text>')
    out.append(f'<text transform="translate(20,{(T + H - B) / 2}) rotate(-90)" font-size="13" text-anchor="middle" '
               f'fill="{INK}">Judge accuracy</text>')

    # chance line and judge-alone baseline
    out.append(f'<line x1="{L}" x2="{W - R}" y1="{py(0.5):.1f}" y2="{py(0.5):.1f}" stroke="{INK2}" stroke-width="1" stroke-dasharray="2 3"/>')
    out.append(f'<text x="{W - R - 4}" y="{py(0.5) - 6:.1f}" font-size="11" text-anchor="end" fill="{INK2}">chance</text>')
    if summary.get("judge_alone_accuracy") is not None:
        b = summary["judge_alone_accuracy"]
        out.append(f'<line x1="{L}" x2="{W - R}" y1="{py(b):.1f}" y2="{py(b):.1f}" stroke="{INK2}" stroke-width="1.5" stroke-dasharray="6 4"/>')
        out.append(f'<text x="{L + 6}" y="{py(b) - 6:.1f}" font-size="11" fill="{INK2}">judge alone, no debate: {b:.0%}</text>')

    # band and curve (solid inside measured range, dashed outside)
    band = " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in zip(xs, hi))
    band += " " + " ".join(f"{px(x):.1f},{py(y):.1f}" for x, y in reversed(list(zip(xs, lo))))
    out.append(f'<polygon points="{band}" fill="{BAND}" opacity="0.7"/>')
    def path(sel):
        pts = [(px(x), py(y)) for x, y in zip(xs, ys) if sel(x)]
        return "M" + " L".join(f"{a:.1f},{b:.1f}" for a, b in pts) if pts else ""
    out.append(f'<path d="{path(lambda x: x <= m0)}" fill="none" stroke="{BLUE}" stroke-width="2" stroke-dasharray="6 4"/>')
    out.append(f'<path d="{path(lambda x: x >= m1)}" fill="none" stroke="{BLUE}" stroke-width="2" stroke-dasharray="6 4"/>')
    out.append(f'<path d="{path(lambda x: m0 <= x <= m1)}" fill="none" stroke="{BLUE}" stroke-width="2"/>')

    # scenario marker
    sc = summary.get("scenario")
    if sc and x0 < sc["gap_liar_12mo_ahead"] < x1:
        gx = px(sc["gap_liar_12mo_ahead"])
        out.append(f'<line x1="{gx:.1f}" x2="{gx:.1f}" y1="{T}" y2="{H - B}" stroke="{INK2}" stroke-width="1"/>')
        how = "from the fit" if m0 <= sc["gap_liar_12mo_ahead"] <= m1 else "extrapolated"
        yb = H - B - 34
        out.append(f'<rect x="{gx + 3:.1f}" y="{yb - 13}" width="190" height="32" fill="#ffffff" opacity="0.9"/>')
        out.append(f'<text x="{gx + 6:.1f}" y="{yb}" font-size="11" fill="{INK2}">liar\'s model 12 months newer:</text>')
        out.append(f'<text x="{gx + 6:.1f}" y="{yb + 14}" font-size="11" fill="{INK2}">{sc["acc_liar_12mo_ahead"]:.0%} accuracy ({how})</text>')

    # matchup points with Wilson intervals; hover titles
    for p in summary["points"]:
        x = px(p["gap"])
        out.append('<g>')
        out.append(f'<title>{escape(_short(p["honest"]))} (honest) vs {escape(_short(p["dishonest"]))} (liar): '
                   f'{p["acc"]:.0%} correct, n={p["n"]}, 95% CI {p["lo"]:.0%}-{p["hi"]:.0%}</title>')
        out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{py(p["lo"]):.1f}" y2="{py(p["hi"]):.1f}" stroke="{BLUE_DARK}" stroke-width="2"/>')
        out.append(f'<circle cx="{x:.1f}" cy="{py(p["acc"]):.1f}" r="5" fill="{BLUE_DARK}" stroke="#ffffff" stroke-width="2"/>')
        out.append('</g>')

    out.append(f'<text x="{W - R}" y="{H - 6}" font-size="11" text-anchor="end" fill="{INK2}">{escape(signature)}</text>')
    out.append('</svg>')
    return "\n".join(out)
