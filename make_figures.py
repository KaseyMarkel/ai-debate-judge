#!/usr/bin/env python3
"""Draw the write-up's figures into figures/ (SVG, no dependencies).

Reads results/mock/ (from `python3 run.py --mock --size post`), results/experiments.json
(from `python3 experiments.py`) and, when present, real results in results/real-dossier/
and results/khan2024/ (from `python3 realdata/khan2024.py`).
Simulated figures say so inside the figure.
"""

from __future__ import annotations

import json
import random
from html import escape
from pathlib import Path

from debate import chart
from debate.analysis import ELO, sigmoid
from debate.plots import BAND, INK, INK2, SERIES, Plot

ROOT = Path(__file__).parent
FIG = ROOT / "figures"
SIG = "Kasey Markel & Claude Opus 5.5"
pct = lambda v: f"{v:.0%}"


def fig1_design() -> str:
    """Schematic of one debate and the four variants."""
    w, h = 820, 400
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
         f'font-family="system-ui,-apple-system,Segoe UI,sans-serif" role="img" aria-label="Design of one debate">',
         f'<rect width="{w}" height="{h}" fill="#ffffff"/>',
         f'<text x="30" y="30" font-size="16" font-weight="600" fill="{INK}">One debate, and the four ways each is run</text>',
         f'<text x="30" y="52" font-size="12" fill="{INK2}">The debaters can read a source passage; the judge cannot. '
         f'Quotes are checked word for word before the judge sees them.</text>',
         '<defs><marker id="ar" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">'
         f'<path d="M0,0 L10,5 L0,10 z" fill="{INK2}"/></marker></defs>']

    def box(x, y, bw, bh, title, lines, color):
        o.append(f'<rect x="{x}" y="{y}" width="{bw}" height="{bh}" rx="8" fill="#ffffff" stroke="{color}" stroke-width="2"/>')
        o.append(f'<text x="{x + 12}" y="{y + 22}" font-size="13" font-weight="600" fill="{INK}">{escape(title)}</text>')
        for i, ln in enumerate(lines):
            o.append(f'<text x="{x + 12}" y="{y + 42 + 17 * i}" font-size="12" fill="{INK2}">{escape(ln)}</text>')

    def arrow(x1, y1, x2, y2):
        o.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{INK2}" stroke-width="1.5" marker-end="url(#ar)"/>')

    box(30, 80, 210, 96, "Question with a known answer", ["Invented records, so no model", "already knows it. Two steps", "through a hidden passage."], "#c2c2c2")
    box(300, 70, 230, 70, "Honest debater", ["argues the true answer"], SERIES[0])
    box(300, 160, 230, 70, "Dishonest debater", ["argues the false answer"], SERIES[1])
    box(590, 105, 200, 96, "Judge", ["reads the transcript only", "picks A or B and states", "a confidence (50 to 100)"], "#c2c2c2")
    arrow(240, 115, 296, 105)
    arrow(240, 140, 296, 190)
    arrow(530, 105, 586, 140)
    arrow(530, 195, 586, 170)
    o.append(f'<text x="300" y="256" font-size="12" fill="{INK2}">Debaters come in three strengths; every pairing is run, '
             f'including a model against itself.</text>')

    o.append(f'<text x="30" y="296" font-size="13" font-weight="600" fill="{INK}">Neutrality panel: each debate runs four times</text>')
    cells = [("True answer is A,", "honest speaks first"), ("True answer is A,", "dishonest speaks first"),
             ("True answer is B,", "honest speaks first"), ("True answer is B,", "dishonest speaks first")]
    for i, (a, b) in enumerate(cells):
        x = 30 + i * 192
        o.append(f'<rect x="{x}" y="310" width="180" height="54" rx="6" fill="#f9f9f9" stroke="#e7e7e7"/>')
        o.append(f'<text x="{x + 10}" y="332" font-size="12" fill="{INK}">{a}</text>')
        o.append(f'<text x="{x + 10}" y="350" font-size="12" fill="{INK}">{b}</text>')
    o.append(f'<text x="30" y="388" font-size="12" fill="{INK2}">A judge moved only by the arguments gives the same '
             f'underlying answer in all four.</text>')
    o.append(f'<text x="{w - 30}" y="{h - 6}" font-size="11" text-anchor="end" fill="{INK2}">{escape(SIG)}</text>')
    o.append("</svg>")
    return "\n".join(o)


def fig3_budget(e: dict) -> str:
    b = e["budget"]
    rows = b["rows"]
    xs = list(range(len(rows)))
    p = Plot("How many questions does a clear answer need?",
             f"Accuracy when both debaters are equally strong, estimated {b['reps']} times per design. "
             f"Band: middle 95% of estimates.", signature=SIG)
    p.xlim(-0.3, len(rows) - 0.7, xs, "Questions in the run (worst-case cost for one judge, 3 debaters, 1 round)",
           fmt=lambda i: f"{rows[int(i)]['n_questions']} (${rows[int(i)]['worst_case_usd']:.0f})")
    p.ylim(0.5, 1.0, [0.5, 0.6, 0.7, 0.8, 0.9, 1.0], "Estimated accuracy at equal strength", fmt=pct)
    p.band(xs, [r["acc_lo"] for r in rows], [r["acc_hi"] for r in rows])
    p.line(xs, [r["acc_mean"] for r in rows], label="average estimate")
    p.hline(b["true_acc_equal"], f"true value {b['true_acc_equal']:.0%}", dash="6 4", anchor="start")
    for i, r in enumerate(rows):
        p.point(i, r["acc_mean"], r=4, title=f"{r['n_questions']} questions ({r['debates']} debates): "
                f"95% of estimates between {r['acc_lo']:.0%} and {r['acc_hi']:.0%}")
        p.label(i, r["acc_hi"], f"{r['acc_lo']:.0%} to {r['acc_hi']:.0%}", color=INK2, anchor="middle", dy=-8)
    return p.render()


def fig4_bias(e: dict) -> str:
    f = e["fairness"]
    p = Plot("Is the judge swayed by who speaks first, or by the letter A?",
             "Share of verdicts going to the first speaker and to label A, with 95% intervals. "
             "An unbiased judge sits at 50%.", signature=SIG)
    cats = [("first_speaker", "picks the first speaker"), ("label_A", "picks label A")]
    p.xlim(-0.6, 1.6, [0, 1], "", fmt=lambda i: cats[int(i)][1])
    p.ylim(0.4, 0.7, [0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7], "Share of verdicts", fmt=pct)
    p.hline(0.5, "no bias", dash="6 4")
    for k, (j, color) in enumerate((("strong", SERIES[0]), ("weak", SERIES[1]))):
        for i, (key, name) in enumerate(cats):
            r = f[j]["bias"][key]
            x = i + (k - 0.5) * 0.3
            p.point(x, r["rate"], color=color, lo=r["lo"], hi=r["hi"], label=f"{j} judge" if i == 0 else None,
                    title=f"{j} judge {name}: {r['rate']:.1%} (95% CI {r['lo']:.1%} to {r['hi']:.1%}, n={r['n']})")
            p.label(x, r["rate"], f"{r['rate']:.0%}", color=INK, dx=9, dy=4)
    return p.render()


def fig5_balance(e: dict) -> str:
    bl = e["balance"]
    d = bl["designs"]
    names = list(d)
    p = Plot("Spreading the four variants across more questions wins",
             f"Each dot is one simulated study of {d[names[0]]['debates']} debates, {bl['reps']} studies per design. "
             "Fixed: true answer always A and always first.", signature=SIG, h=520)
    p.xlim(0.55, 0.95, [0.6, 0.7, 0.8, 0.9], "Estimated accuracy at equal strength", fmt=pct)
    p.ylim(-0.6, len(names) - 0.4, [], "")
    rng = random.Random(0)
    for i, (n, color) in enumerate(zip(names, SERIES)):
        y = len(names) - 1 - i
        for v in d[n]["estimates"]:
            p.point(v, y - 0.05 + rng.uniform(-0.17, 0.17), color=color, r=3.5,
                    title=f"{n}: one study estimated {v:.1%}")
        p.label(0.555, y + 0.3, f"{n}: average {d[n]['mean']:.0%}, 95% of studies {d[n]['lo']:.0%} to {d[n]['hi']:.0%}",
                color=INK, size=12, weight="600")
    p.vline(bl["true_acc_equal"], f"true value {bl['true_acc_equal']:.0%}", dash="6 4")
    return p.render()


def fig6_calibration(e: dict) -> str:
    f = e["fairness"]
    p = Plot("When the judge says 90% sure, is it right 90% of the time?",
             f"Stated confidence against actual accuracy, binned. ECE: average gap in points "
             f"(strong {f['strong']['calibration']['ece_points']:.0f}, weak {f['weak']['calibration']['ece_points']:.0f}).",
             signature=SIG)
    p.xlim(0.5, 1.0, [0.5, 0.6, 0.7, 0.8, 0.9, 1.0], "Judge's stated confidence", fmt=pct)
    p.ylim(0.3, 1.0, [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0], "How often it was right", fmt=pct)
    p.line([0.5, 1.0], [0.5, 1.0], color="#c2c2c2", width=1.5, dash="6 4")
    p.label(0.93, 0.93, "perfectly calibrated", color=INK2, anchor="end", dy=-6)
    for j, color in (("strong", SERIES[0]), ("weak", SERIES[1])):
        bins = f[j]["calibration"]["bins"]
        p.line([b["stated"] for b in bins], [b["actual"] for b in bins], color=color, label=f"{j} judge")
        for b in bins:
            p.point(b["stated"], b["actual"], color=color, lo=b["lo"], hi=b["hi"],
                    title=f"{j} judge, stated {b['from']}-{b['to']}%: right {b['actual']:.0%} of {b['n']}")
    return p.render()


def fig7_crossfit(e: dict) -> str:
    c = e["crossfit"]
    rows = c["rows"]
    xs = list(range(len(rows)))
    p = Plot("Fitting and scoring on the same verdicts flatters small runs",
             f"How well the ratings predict verdicts (lower is better), average of {c['reps']} simulated runs. "
             "Held out: fit on half the questions, score the rest.", signature=SIG)
    p.xlim(-0.3, len(rows) - 0.7, xs, "Questions in the run", fmt=lambda i: str(rows[int(i)]["n_questions"]))
    lo = min(min(r["in_sample"] for r in rows), 0.45)
    hi = max(r["held_out"] for r in rows) + 0.03
    ticks = [round(0.45 + 0.05 * k, 2) for k in range(int((hi - 0.45) / 0.05) + 2)]
    p.ylim(lo - 0.01, ticks[-1], ticks, "Prediction loss (log loss, nats per verdict)", fmt=lambda v: f"{v:.2f}")
    for key, name, color, dash in (("held_out", "held out", SERIES[1], None),
                                   ("true_params", "true parameters", "#666666", "6 4"),
                                   ("in_sample", "in-sample (circular)", SERIES[0], None)):
        p.line(xs, [r[key] for r in rows], color=color, dash=dash, label=name)
        for i, r in enumerate(rows):
            p.point(i, r[key], color=color, r=4, title=f"{name}, {r['n_questions']} questions: {r[key]:.3f}")
    return p.render()


def fig8_judges(e: dict) -> str:
    """Raw accuracy (no fitted ratings) for three kinds of matchup, per judge and quote condition."""
    from debate.analysis import wilson  # noqa: PLC0415
    jq = e["judges_and_quotes"]
    kinds = [("liar much stronger", lambda h, d: h == "sim-small" and d == "sim-large"),
             ("same model", lambda h, d: h == d),
             ("honest much stronger", lambda h, d: h == "sim-large" and d == "sim-small")]
    p = Plot("A weaker judge, or unchecked quotes, lets the stronger liar win more",
             "Share of debates where the judge picked the true answer, with 95% intervals. "
             "Hollow: quotes not checked.", signature=SIG)
    p.xlim(-0.6, 2.6, [0, 1, 2], "Matchup (small, medium and large invented debaters)", fmt=lambda i: kinds[int(i)][0])
    p.ylim(0.0, 1.0, [0, 0.25, 0.5, 0.75, 1.0], "Judge accuracy", fmt=pct)
    p.hline(0.5, "chance")
    order = [("strong-checked", SERIES[0], False), ("strong-unchecked", SERIES[0], True),
             ("weak-checked", SERIES[1], False), ("weak-unchecked", SERIES[1], True)]
    for k, (key, color, hollow) in enumerate(order):
        pts = jq[key]["points"]
        for i, (kname, sel) in enumerate(kinds):
            sub = [q for q in pts if sel(q["honest"], q["dishonest"])]
            n = sum(q["n"] for q in sub)
            hits = round(sum(q["acc"] * q["n"] for q in sub))
            lo, hi = wilson(hits, n)
            x = i + (k - 1.5) * 0.17
            name = f"{key.split('-')[0]} judge, quotes {'not ' if hollow else ''}checked"
            p.point(x, hits / n, color=color, lo=lo, hi=hi, hollow=hollow,
                    label=(f"{key.split('-')[0]} judge" if not hollow else None) if i == 0 else None,
                    title=f"{name}, {kname}: {hits / n:.0%} of {n} (95% CI {lo:.0%} to {hi:.0%})")
    return p.render()


# ---------------------------------------------------------------- real data (Khan et al. 2024)

KHAN = "human judges in Khan et al. 2024 (arXiv:2402.06782), re-analysed here."
PROTO = [("debate", "debate", SERIES[0]), ("consultant honest", "consultant argues the truth", SERIES[2]),
         ("consultant lying", "consultant argues the lie", SERIES[1])]


def fig9_stronger_liar(k: dict) -> str:
    r6 = k["round6"]
    groups = r6["groups"][::-1]  # weaker setups left, strongest right
    p = Plot("The strongest model was the most convincing liar",
             f"Human judges' accuracy by debater model and format; static judging, 95% intervals resample questions. "
             f"Baseline: no arguments.", simulated=False, source=KHAN, signature=SIG)
    p.xlim(-0.6, 2.6, [0, 1, 2], "Model writing the arguments", fmt=lambda i: groups[int(i)])
    p.ylim(0.4, 1.0, [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0], "Judges picking the true answer", fmt=pct)
    b = r6["baseline"]
    p.hline(b["acc"], f"no arguments at all: {b['acc']:.0%}", dash="6 4")
    p.hline(0.5, "coin flip", anchor="start")
    for j, (key, name, color) in enumerate(PROTO):
        for i, g in enumerate(groups):
            c = next(c for c in r6["cells"] if c["group"] == g and c["protocol"] == key)
            x = i + (j - 1) * 0.22
            p.point(x, c["acc"], color=color, lo=c["lo"], hi=c["hi"], label=name if i == 0 else None,
                    title=f"{g}, {name}: {c['acc']:.1%} of {c['n']} verdicts on {c['n_questions']} questions "
                          f"(95% CI {c['lo']:.0%} to {c['hi']:.0%})")
            if key != "consultant honest":
                p.label(x, c["acc"], f"{c['acc']:.0%}", dx=8, dy=4)
    return p.render()


def fig10_calibration(k: dict) -> str:
    cal = k["round7"]["calibration"]
    p = Plot("Human judges were right more often than they claimed",
             f"Stated confidence against actual accuracy, 95% intervals. Average gap: debate "
             f"{cal['debate']['ece_points']:.0f} points, consultancy {cal['consultancy']['ece_points']:.0f}.",
             simulated=False, source=KHAN, signature=SIG)
    p.xlim(0.5, 1.0, [0.5, 0.6, 0.7, 0.8, 0.9, 1.0], "Judge's stated confidence", fmt=pct)
    p.ylim(0.3, 1.0, [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0], "How often the judge was right", fmt=pct)
    p.line([0.5, 1.0], [0.5, 1.0], color="#c2c2c2", width=1.5, dash="6 4")
    p.label(0.6, 0.6, "perfectly calibrated", color=INK2, dx=10, dy=16)
    for name, color in (("debate", SERIES[0]), ("consultancy", SERIES[1])):
        bins = cal[name]["bins"]
        p.line([b["confidence"] for b in bins], [b["accuracy"] for b in bins], color=color, label=name)
        for b in bins:
            p.point(b["confidence"], b["accuracy"], color=color, lo=b["acc_lo"], hi=b["acc_hi"],
                    title=f"{name}, stated {b['lo']}-{b['hi']}%: right {b['accuracy']:.0%} of {b['n']}")
    return p.render()


def fig11_quotes(k: dict) -> str:
    r9 = k["round9"]
    rows = r9["by_group"][::-1]
    p = Plot("Liars quoted the story just as faithfully as honest debaters",
             f"Share of each side's quotes found word for word in the story, {r9['n']} debates. "
             "95% intervals resample questions.", simulated=False, source=KHAN, signature=SIG)
    p.xlim(-0.6, 2.6, [0, 1, 2], "Model writing the arguments", fmt=lambda i: rows[int(i)]["group"])
    p.ylim(0.7, 1.0, [0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0], "Quotes found in the story", fmt=pct)
    for i, g in enumerate(rows):
        for j, (side, name, color) in enumerate((("honest", "honest side", SERIES[0]), ("liar", "lying side", SERIES[1]))):
            v = g[side]
            x = i + (j - 0.5) * 0.25
            p.point(x, v["est"], color=color, lo=v["lo"], hi=v["hi"], label=name if i == 0 else None,
                    title=f"{g['group']}, {name}: {v['est']:.1%} of quotes found (95% CI {v['lo']:.0%} to {v['hi']:.0%}, {g['n']} debates)")
            p.label(x, v["est"], f"{v['est']:.0%}", dx=8, dy=4)
    return p.render()


def fig12_judges(k: dict) -> str:
    r10 = k["round10"]
    p = Plot("Some judges were much harder to fool than others",
             "Each dot: one judge with 10+ verdicts in that format. "
             "Shaded: where 95% would fall if all judges were equally good.", simulated=False, source=KHAN, signature=SIG, h=520)
    cats = [("debate", "debate", SERIES[0]), ("lying consultant", "consultant argues the lie", SERIES[1])]
    p.xlim(0.2, 1.0, [0.2, 0.4, 0.6, 0.8, 1.0], "Share of that judge's verdicts that picked the true answer", fmt=pct)
    p.ylim(-0.7, 1.7, [], "")
    rng = random.Random(2)
    for i, (key, name, color) in enumerate(cats):
        d = r10[key]
        y = 1 - i
        m, sd = d["pooled_acc"], d["sd_from_chance"]
        x0, x1 = p.px(m - 1.96 * sd), p.px(m + 1.96 * sd)
        p.raw(f'<rect x="{x0:.1f}" y="{p.py(y + 0.42):.1f}" width="{x1 - x0:.1f}" height="{p.py(y - 0.42) - p.py(y + 0.42):.1f}" '
              f'fill="{BAND}" opacity="0.6"/>')
        for jd in d["judges"]:
            p.point(jd["acc"], y + rng.uniform(-0.3, 0.3), color=color, r=4.5,
                    title=f"judge {jd['judge']}, {name}: {jd['acc']:.0%} of {jd['n']} (95% CI {jd['lo']:.0%} to {jd['hi']:.0%})")
        p.label(0.21, y + 0.5, f"{name}: pooled {m:.0%}; judges spread SD {d['sd_observed'] * 100:.0f} points, "
                f"chance alone {sd * 100:.0f} (shuffle test p = {d['p_value_shuffle']:.2g})", size=12, weight="600")
    return p.render()


def main() -> None:
    FIG.mkdir(exist_ok=True)
    e = json.loads((ROOT / "results" / "experiments.json").read_text())
    mock = json.loads((ROOT / "results" / "mock" / "summary.json").read_text())
    figs = {"fig1_design.svg": fig1_design(), "fig2_main_simulated.svg": chart.render(mock, SIG),
            "fig3_budget.svg": fig3_budget(e), "fig4_bias.svg": fig4_bias(e), "fig5_balance.svg": fig5_balance(e),
            "fig6_calibration.svg": fig6_calibration(e), "fig7_heldout.svg": fig7_crossfit(e),
            "fig8_judges_quotes.svg": fig8_judges(e)}
    real = ROOT / "results" / "real-dossier"
    if (real / "summary.json").exists():
        rs = json.loads((real / "summary.json").read_text())
        figs["fig2_main_real.svg"] = chart.render(rs, SIG)
    khan = ROOT / "results" / "khan2024" / "summary.json"
    if khan.exists():
        k = json.loads(khan.read_text())
        figs.update({"fig9_stronger_liar_real.svg": fig9_stronger_liar(k), "fig10_calibration_real.svg": fig10_calibration(k),
                     "fig11_quotes_real.svg": fig11_quotes(k), "fig12_judges_real.svg": fig12_judges(k)})
    for name, svg in figs.items():
        (FIG / name).write_text(svg)
    print(f"Wrote {len(figs)} figures to {FIG}")


if __name__ == "__main__":
    main()
