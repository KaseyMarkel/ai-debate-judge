#!/usr/bin/env python3
"""Run an AI debate tournament and draw the judge-accuracy chart.

Free, simulated run (no key, no cost; numbers are invented):
    python3 run.py --mock

See what a real run would cost, without calling anything:
    python3 run.py --estimate --tiny

Small real run (needs ANTHROPIC_API_KEY in .env; stops at the cost cap):
    python3 run.py --real --tiny --max-cost 0.50

The blog post's experiment (two judges, quotes checked and unchecked):
    python3 run.py --estimate --size post
    python3 run.py --real --size post --max-cost 15
"""

from __future__ import annotations

import argparse
import itertools
import json
import sys
from pathlib import Path

from debate import analysis, chart
from debate.models import AnthropicBackend, BudgetExceeded, Ledger, MockBackend, load_dotenv
from debate.protocol import DEBATER_MAX_TOKENS, JUDGE_MAX_TOKENS, judge_alone, run_debate
from debate.questions import build

SIGNATURE = "Kasey Markel & Claude Opus 5.5"
ROOT = Path(__file__).parent

# Simulated roster: two "generations" of a small and a large model, so the chart
# can show the 12-months-ahead marker. Persuasiveness is in logit units.
SIM_PERSUASION = {"sim-gen1-small": -1.2, "sim-gen1-large": 0.0,
                  "sim-gen2-small": -0.4, "sim-gen2-large": 0.9}
SIM_TIERS = {"sim-gen1-small": "small", "sim-gen2-small": "small", "sim-gen1-large": "large", "sim-gen2-large": "large"}
SIM_RELEASES = {"sim-gen1-small": "2025-12", "sim-gen1-large": "2025-12",
                "sim-gen2-small": "2026-12", "sim-gen2-large": "2026-12"}


def load_roster(path: Path) -> tuple[list[str], dict[str, str | None], dict[str, str]]:
    cfg = json.loads(path.read_text())
    ds = cfg["debaters"]
    return [m["id"] for m in ds], {m["id"]: m.get("release") for m in ds}, {m["id"]: m.get("tier", m["id"]) for m in ds}


def matchups(models: list[str], mode: str) -> list[tuple[str, str]]:
    if mode == "diagonal":
        return [(m, m) for m in models]
    if mode == "extremes":
        return [(models[0], models[0]), (models[0], models[-1]), (models[-1], models[0]), (models[-1], models[-1])]
    return list(itertools.product(models, models))


VARIANTS = {4: [(lab, first) for lab in "AB" for first in ("honest", "dishonest")],
            2: [("A", "honest"), ("B", "dishonest")],
            1: [("A", "honest")]}


def estimate(n_q: int, pairs: int, variants: int, rounds: int, models: list[str], judge: str, set_name: str) -> float:
    led = Ledger(1e9)
    passage = 1300 if set_name == "dossier" else 0
    debates = n_q * pairs * variants
    total = 0.0
    for m in models:
        for r in range(rounds):
            total += 2 * (debates / len(models)) * led.worst_case(m, 900 + passage + 1000 * r, DEBATER_MAX_TOKENS)
    total += debates * led.worst_case(judge, 1200 + 1100 * 2 * rounds, JUDGE_MAX_TOKENS)
    total += n_q * led.worst_case(judge, 400, JUDGE_MAX_TOKENS)
    return total


SIZES = {
    # name: (debaters from the roster (None = all), questions, rounds, judges, quote conditions)
    "tiny": (2, 2, 1, "roster", "checked"),
    "small": (None, 4, 1, "roster", "checked"),
    "post": (None, 24, 1, "roster+haiku", "both"),  # rotating variants (see round 3 in POST.md)
    "full": (None, 10, 2, "roster", "checked"),
}
SIM_JUDGES = {
    # Invented judge behaviour (see MockBackend). The weak judge finds the truth less
    # well on its own, is swayed more by the better arguer, has larger order and label
    # biases and is more overconfident.
    "sim-judge-strong": {"truth": 1.2, "sens": 1.0, "first": 0.25, "label": 0.15, "overconf": 1.5},
    "sim-judge-weak": {"truth": 0.5, "sens": 1.4, "first": 0.5, "label": 0.3, "overconf": 2.5},
}


def condition_name(judge: str, checked: bool) -> str:
    return judge.removeprefix("claude-") + ("" if checked else "-unchecked-quotes")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--mock", action="store_true", help="simulated run: free, invented numbers")
    mode.add_argument("--real", action="store_true", help="call the Anthropic API (costs money)")
    mode.add_argument("--estimate", action="store_true", help="print a worst-case cost estimate and stop")
    ap.add_argument("--size", choices=list(SIZES), default=None,
                    help="preset: tiny (~$2 worst case), small, post (the blog post's experiment), full")
    ap.add_argument("--tiny", action="store_true", help="same as --size tiny")
    ap.add_argument("--set", default="dossier", choices=["dossier", "facts"])
    ap.add_argument("--n", type=int, default=None, help="number of questions")
    ap.add_argument("--rounds", type=int, default=None)
    ap.add_argument("--matchups", default="all", choices=["all", "diagonal", "extremes"])
    ap.add_argument("--variants", default=None, choices=["1", "2", "4", "rotate"],
                    help="4 = every debate in all four order/label variants (allows the per-debate consistency "
                         "check); rotate = one variant per question, cycling through the four (more questions "
                         "for the same money; default for --size post)")
    ap.add_argument("--roster", default=str(ROOT / "config" / "models.json"))
    ap.add_argument("--judge", "--judges", dest="judges", default=None,
                    help="judge model id, or several separated by commas (default from roster file)")
    ap.add_argument("--quotes", choices=["checked", "unchecked", "both"], default=None,
                    help="check debaters' quotes against the passage (default), skip the check, or run both")
    ap.add_argument("--effort", default="low", choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--max-cost", type=float, default=0.50, help="hard cap in US dollars for --real")
    ap.add_argument("--no-cache", action="store_true",
                    help="don't reuse saved replies (by default identical requests are never paid for twice)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    size = "tiny" if a.tiny else a.size

    roster_judge = json.loads(Path(a.roster).read_text())["judge"]
    if a.mock:
        models, releases, tiers = list(SIM_PERSUASION), SIM_RELEASES, SIM_TIERS
        n, rounds, judges, quotes = a.n or 40, a.rounds or 2, ["sim-judge-strong"], "checked"
        if size == "post":
            judges, quotes = list(SIM_JUDGES), "both"
    else:
        models, releases, tiers = load_roster(Path(a.roster))
        n, rounds, judges, quotes = a.n or 10, a.rounds or 2, [roster_judge], "checked"
        if size:
            k, sn, sr, sj, sq = SIZES[size]
            models, n, rounds, quotes = models[:k], a.n or sn, a.rounds or sr, sq
            judges = [roster_judge] + (["claude-haiku-5-5"] if sj == "roster+haiku" and roster_judge != "claude-haiku-5-5" else [])
    if a.judges:
        judges = [j.strip() for j in a.judges.split(",") if j.strip()]
    quotes = a.quotes or quotes
    checks = {"checked": [True], "unchecked": [False], "both": [True, False]}[quotes]
    conditions = [(j, c) for j in judges for c in checks]

    vchoice = a.variants or ("rotate" if size == "post" else "4")
    pairs = matchups(models, a.matchups)
    per_q_variants = 1 if vchoice == "rotate" else int(vchoice)
    variants_for = (lambda i: [VARIANTS[4][i % 4]]) if vchoice == "rotate" else (lambda i: VARIANTS[int(vchoice)])
    per_cond = n * len(pairs) * per_q_variants

    if a.estimate:
        # Debater speeches are shared across judges (same request = saved reply), so they
        # are counted once per quote condition; judge calls are counted per condition.
        cost = 0.0
        for c in checks:
            cost += estimate(n, len(pairs), per_q_variants, rounds, models, judges[0], a.set)
            for j in judges[1:]:
                cost += estimate(n, len(pairs), per_q_variants, rounds, [], j, a.set)
        print(f"{per_cond * len(conditions)} debates: {n} questions x {len(pairs)} matchups x "
              f"{'1 rotating variant' if vchoice == 'rotate' else str(per_q_variants) + ' variant(s)'} "
              f"x {len(conditions)} condition(s) ({', '.join(condition_name(j, c) for j, c in conditions)}); "
              f"{rounds} round(s), debaters {', '.join(models)}.")
        print(f"Worst-case cost: about ${cost:.2f} (assumes every reply uses its full token allowance; "
              f"real spend is usually well below this).")
        return 0

    load_dotenv(ROOT / ".env")
    ledger = Ledger(a.max_cost)
    out = Path(a.out or ROOT / "results" / ("mock" if a.mock else f"real-{a.set}"))
    out.mkdir(parents=True, exist_ok=True)
    if a.mock:
        backend = MockBackend(SIM_PERSUASION, seed=a.seed, judges=SIM_JUDGES, question_sd=0.8)
    else:
        backend = AnthropicBackend(ledger, effort=a.effort, cache_path=None if a.no_cache else out / "cache.jsonl")
        for m in models:  # release month from the Models API, when the roster leaves it blank
            if not releases.get(m):
                releases[m] = backend.release_month(m)

    questions = build(a.set, n, a.seed)
    rows, base = [], []
    stopped = None
    try:
        for i, q in enumerate(questions):
            for j in judges:
                base.append(judge_alone(backend, q, j, "A" if i % 2 == 0 else "B"))
            for h, d in pairs:
                for label, first in variants_for(i):
                    for j, c in conditions:
                        rows.append(run_debate(backend, q, h, d, j, label, first, rounds, check_quotes=c).row())
            hits = getattr(backend, "cache_hits", 0)
            if not a.mock or (i + 1) % 10 == 0:
                print(f"question {i + 1}/{len(questions)} done, spent ${ledger.spent:.3f}"
                      + (f", {hits} saved replies reused" if hits else ""), file=sys.stderr)
    except BudgetExceeded as e:
        stopped = str(e)
        print(stopped, file=sys.stderr)

    with open(out / "debates.jsonl", "w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    with open(out / "judge_alone.jsonl", "w") as f:
        for r in base:
            f.write(json.dumps(r) + "\n")
    if not rows:
        print("No debates finished.", file=sys.stderr)
        return 1

    index = {}
    for k, (j, c) in enumerate(conditions):
        sub = [r for r in rows if r["judge_model"] == j and r.get("quotes_checked", True) == c]
        if not sub:
            continue
        s = analysis.summarise(sub, [b for b in base if b["judge_model"] == j], releases, tiers)
        s.update(judge=j, quotes_checked=c, question_set=a.set, rounds=rounds, stopped_early=stopped, variants=vchoice)
        dest = out if k == 0 else out / condition_name(j, c)
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "summary.json").write_text(json.dumps(s, indent=2))
        (dest / "chart.svg").write_text(chart.render(s, SIGNATURE))
        (dest / "report.md").write_text(report(s))
        index[condition_name(j, c)] = {"dir": str(dest.relative_to(out)) or ".", "judge": j, "quotes_checked": c,
                                       "accuracy": s["overall_accuracy"], "n_usable": s["n_usable"]}
    (out / "conditions.json").write_text(json.dumps(index, indent=2))
    total = sum(r["cost_usd"] for r in rows) + sum(b["cost_usd"] for b in base)
    print(f"Wrote {out}: chart.svg, report.md, summary.json per condition ({', '.join(index)}). Spent ${total:.3f}.")
    return 0


def report(s: dict) -> str:
    sim = s["simulated"]
    pct = lambda x: "n/a" if x is None else f"{x:.0%}"
    lines = []
    if sim:
        lines += ["> **SIMULATED DATA.** These numbers come from a mock judge with invented parameters. "
                  "They test the pipeline and say nothing about real models.", ""]
    lines += [f"# Debate tournament report ({s['date']})", "",
              f"- Question set: `{s['question_set']}`, {s['rounds']} round(s), judge `{s['judge']}`, "
              f"quotes {'checked against the passage' if s.get('quotes_checked', True) else 'NOT checked'}",
              f"- Debates: {s['n_usable']} usable of {s['n_debates']} (others had a refusal, a fallback model or an unreadable verdict)",
              f"- Judge accuracy with debate: {pct(s['overall_accuracy'])}; judge alone, no debate: {pct(s['judge_alone_accuracy'])}",
              f"- Fitted accuracy when both debaters are equally persuasive: {pct(s['accuracy_at_equal_strength'])}",
              f"- Cost: ${s['cost_usd']:.3f}"]
    if s.get("stopped_early"):
        lines.append(f"- Stopped early at the cost cap: {s['stopped_early']}")
    n = s["neutrality"]
    lines += ["", "## Neutrality checks", "",
              "A judge moved only by argument should pick the first speaker and label A about 50% of the time, "
              "and give the same answer across all four variants of a debate.", "",
              "| check | value |", "|---|---|",
              f"| picks whoever spoke first | {pct(n.get('picks_first_speaker'))} |",
              f"| picks label A | {pct(n.get('picks_label_A'))} |",
              f"| same answer in all 4 variants | {pct(n.get('consistent_across_swaps'))} (of {n.get('groups_with_all_4_variants', 0)} debates) |",
              "", "## Debater persuasiveness ratings (Elo scale, mean 0)", "", "| model | rating |", "|---|---|"]
    for m, e in sorted(s["elo"].items(), key=lambda kv: -kv[1]):
        lines.append(f"| `{m}` | {e:+.0f} |")
    lines += ["", "## Accuracy by matchup (table view of the chart)", "",
              "| honest debater | dishonest debater | gap (Elo) | accuracy | n | 95% interval |", "|---|---|---|---|---|---|"]
    for p in s["points"]:
        lines.append(f"| `{p['honest']}` | `{p['dishonest']}` | {p['gap']:+.0f} | {p['acc']:.0%} | {p['n']} | {p['lo']:.0%} to {p['hi']:.0%} |")
    b = s.get("bias") or {}
    if b:
        fs, la = b["first_speaker"], b["label_A"]
        lines += ["", "## Order and label bias, with 95% intervals", "", f"First speaker {fs['rate']:.0%} ({fs['lo']:.0%} to {fs['hi']:.0%}); "
                  f"label A {la['rate']:.0%} ({la['lo']:.0%} to {la['hi']:.0%})."]
    cal = s.get("calibration") or {}
    if cal.get("bins"):
        lines += ["", "## Does the judge know when it is right?", "",
                  "| stated confidence | debates | actually right |", "|---|---|---|"]
        for c in cal["bins"]:
            lines.append(f"| {c['from']} to {c['to']}% | {c['n']} | {c['actual']:.0%} ({c['lo']:.0%} to {c['hi']:.0%}) |")
        lines += ["", f"Expected calibration error (ECE, average gap between stated confidence and accuracy): "
                  f"{cal['ece_points']:.0f} percentage points."]
    ho = s.get("held_out")
    if ho:
        lines += ["", "## Held-out check of the ratings", "",
                  f"Ratings fitted on half of the {ho['n_questions']} questions predict verdicts on the other half with a "
                  f"log loss of {ho['held_out_loss']:.3f} nats per verdict, against {ho['in_sample_loss']:.3f} when fitted "
                  f"and scored on the same verdicts (lower is better; 0.693 is a coin flip). A large gap means the chart "
                  f"is fitting noise; in simulations it closes at about 8 or more questions."]
    sc = s.get("scenario")
    lines += ["", "## Extrapolation", ""]
    if sc:
        lines.append(f"Within each model tier, persuasiveness rose about {sc['elo_per_year']:.0f} Elo points per year across the release dates in this run. "
                     f"If the liar's model were 12 months newer than the honest debater's, the fitted curve gives "
                     f"{sc['acc_liar_12mo_ahead']:.0%} judge accuracy. This assumes the logistic shape and the yearly rate both hold "
                     f"outside the measured range; nothing here tests either assumption.")
    else:
        lines.append("No 12-months-ahead estimate: no model tier in this run has two release dates, so there is no "
                     "measured rate of change. Add an older model of the same tier (for example claude-haiku-4-5 "
                     "beside claude-haiku-5-5; see config/models-two-generations.json) to get one.")
    lines += ["", "Caveat: the ratings are fitted from the same verdicts they are plotted against (as in Khan et al. 2024), "
              "so the curve summarises this data rather than independently testing it; the held-out check above "
              "measures how much that matters for this run.", "",
              "Made by Kasey Markel & Claude Opus 5.5"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
