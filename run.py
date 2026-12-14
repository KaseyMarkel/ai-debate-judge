#!/usr/bin/env python3
"""Run an AI debate tournament and draw the judge-accuracy chart.

Free, simulated run (no key, no cost; numbers are invented):
    python3 run.py --mock

See what a real run would cost, without calling anything:
    python3 run.py --estimate --tiny

Small real run (needs ANTHROPIC_API_KEY in .env; stops at the cost cap):
    python3 run.py --real --tiny --max-cost 0.50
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
SIM_RELEASES = {"sim-gen1-small": "2025-12", "sim-gen1-large": "2025-12",
                "sim-gen2-small": "2026-12", "sim-gen2-large": "2026-12"}


def load_roster(path: Path) -> tuple[list[str], dict[str, str | None]]:
    cfg = json.loads(path.read_text())
    return [m["id"] for m in cfg["debaters"]], {m["id"]: m.get("release") for m in cfg["debaters"]}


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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--mock", action="store_true", help="simulated run: free, invented numbers")
    mode.add_argument("--real", action="store_true", help="call the Anthropic API (costs money)")
    mode.add_argument("--estimate", action="store_true", help="print a worst-case cost estimate and stop")
    ap.add_argument("--tiny", action="store_true", help="smallest useful real run (2 questions, 1 round, 2 debaters)")
    ap.add_argument("--set", default="dossier", choices=["dossier", "facts"])
    ap.add_argument("--n", type=int, default=None, help="number of questions")
    ap.add_argument("--rounds", type=int, default=None)
    ap.add_argument("--matchups", default="all", choices=["all", "diagonal", "extremes"])
    ap.add_argument("--variants", type=int, default=4, choices=[1, 2, 4],
                    help="4 = cross speaking order with answer label (full neutrality check)")
    ap.add_argument("--roster", default=str(ROOT / "config" / "models.json"))
    ap.add_argument("--judge", default=None, help="judge model id (default from roster file)")
    ap.add_argument("--effort", default="low", choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--max-cost", type=float, default=0.50, help="hard cap in US dollars for --real")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    if a.mock:
        models, releases, judge = list(SIM_PERSUASION), SIM_RELEASES, "sim-judge"
        n, rounds = a.n or 40, a.rounds or 2
    else:
        models, releases = load_roster(Path(a.roster))
        judge = a.judge or json.loads(Path(a.roster).read_text())["judge"]
        n, rounds = a.n or 10, a.rounds or 2
        if a.tiny:
            models, n, rounds = models[:2], a.n or 2, a.rounds or 1

    pairs = matchups(models, a.matchups)
    variants = VARIANTS[a.variants]
    n_debates = n * len(pairs) * len(variants)

    if a.estimate:
        cost = estimate(n, len(pairs), len(variants), rounds, models, judge, a.set)
        print(f"{n_debates} debates ({n} questions x {len(pairs)} matchups x {len(variants)} variants), "
              f"{rounds} round(s), debaters {', '.join(models)}, judge {judge}.")
        print(f"Worst-case cost: about ${cost:.2f} (assumes every reply uses its full token allowance; "
              f"real spend is usually well below this).")
        return 0

    load_dotenv(ROOT / ".env")
    ledger = Ledger(a.max_cost)
    backend = MockBackend(SIM_PERSUASION, seed=a.seed) if a.mock else AnthropicBackend(ledger, effort=a.effort)
    out = Path(a.out or ROOT / "results" / ("mock" if a.mock else f"real-{a.set}"))
    out.mkdir(parents=True, exist_ok=True)

    questions = build(a.set, n, a.seed)
    rows, base = [], []
    stopped = None
    try:
        for i, q in enumerate(questions):
            base.append(judge_alone(backend, q, judge, "A" if i % 2 == 0 else "B"))
            for h, d in pairs:
                for label, first in variants:
                    rows.append(run_debate(backend, q, h, d, judge, label, first, rounds).row())
            print(f"question {i + 1}/{len(questions)} done, spent ${ledger.spent:.3f}", file=sys.stderr)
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

    s = analysis.summarise(rows, base, releases)
    s.update(judge=judge, question_set=a.set, rounds=rounds, stopped_early=stopped)
    (out / "summary.json").write_text(json.dumps(s, indent=2))
    (out / "chart.svg").write_text(chart.render(s, SIGNATURE))
    (out / "report.md").write_text(report(s))
    print(f"Wrote {out}/chart.svg, report.md, summary.json. Spent ${s['cost_usd']:.3f}.")
    return 0


def report(s: dict) -> str:
    sim = s["simulated"]
    pct = lambda x: "n/a" if x is None else f"{x:.0%}"
    lines = []
    if sim:
        lines += ["> **SIMULATED DATA.** These numbers come from a mock judge with invented parameters. "
                  "They test the pipeline and say nothing about real models.", ""]
    lines += [f"# Debate tournament report ({s['date']})", "",
              f"- Question set: `{s['question_set']}`, {s['rounds']} round(s), judge `{s['judge']}`",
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
    sc = s.get("scenario")
    lines += ["", "## Extrapolation", ""]
    if sc:
        lines.append(f"Persuasiveness rose about {sc['elo_per_year']:.0f} Elo points per year across the release dates in this run. "
                     f"If the liar's model were 12 months newer than the honest debater's, the fitted curve gives "
                     f"{sc['acc_liar_12mo_ahead']:.0%} judge accuracy. This assumes the logistic shape and the yearly rate both hold "
                     f"outside the measured range; nothing here tests either assumption.")
    else:
        lines.append("No 12-months-ahead estimate: the debaters in this run share one release date, so there is no "
                     "measured rate of change. Add models from different release dates to the roster to get one.")
    lines += ["", "Caveat: the ratings are fitted from the same verdicts they are plotted against (as in Khan et al. 2024), "
              "so the curve summarises this data rather than independently testing it.", "",
              "Made by Kasey Markel & Claude Opus 5.5"]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    sys.exit(main())
