"""Simulation studies behind the write-up (rounds 2 to 5). Free and fast; no API calls.

Each study runs the real pipeline (questions, debate protocol, analysis) with the
mock backend, many times over, to see how the analysis behaves when the true
answer is known. Every number here is SIMULATED and describes the method, not
real models.

    python3 experiments.py          # writes results/experiments.json
"""

from __future__ import annotations

import json
import math
import statistics
from pathlib import Path

from debate import analysis as A
from debate.models import MockBackend
from debate.protocol import run_debate
from debate.questions import build

ROOT = Path(__file__).parent
ELO = A.ELO

# Three invented debaters, matching the shape of the planned real run (small,
# medium, large), and two invented judges.
SIM3 = {"sim-small": -1.0, "sim-medium": 0.0, "sim-large": 0.8}
JUDGES = {
    "strong": {"truth": 1.2, "sens": 1.0, "first": 0.25, "label": 0.15, "overconf": 1.5},
    "weak": {"truth": 0.5, "sens": 1.4, "first": 0.5, "label": 0.3, "overconf": 2.5},
}
QUESTION_SD = 0.8  # spread of per-question difficulty (logit scale); debates on one question are correlated
VARIANTS = {4: [(lab, first) for lab in "AB" for first in ("honest", "dishonest")], 1: [("A", "honest")]}


def simulate(n_q: int, judge: str = "strong", variants: int | str = 4, seed: int = 0, check_quotes: bool = True,
             persuasion: dict = SIM3) -> list[dict]:
    be = MockBackend(persuasion, seed=seed, judges={judge: JUDGES[judge]}, question_sd=QUESTION_SD)
    rows = []
    for i, q in enumerate(build("dossier", n_q, seed=seed)):
        # "rotate": each question gets one variant, cycling through all four, so order
        # and label are still balanced overall but spread over four times the questions.
        vs = [VARIANTS[4][i % 4]] if variants == "rotate" else VARIANTS[variants]
        for h in persuasion:
            for d in persuasion:
                for lab, first in vs:
                    rows.append(run_debate(be, q, h, d, judge, lab, first, 1, check_quotes=check_quotes).row())
    return rows


_TRUTH: dict = {}


def truth(judge: str = "strong") -> dict:
    """What the analysis would converge to with unlimited questions.

    Question difficulty pulls population-average accuracy toward 50%, so the target
    is not simply sigmoid(truth); it is estimated once from a very large simulated run.
    """
    if judge not in _TRUTH:
        fit = A.fit_ratings(simulate(1500, judge=judge, seed=123456))
        _TRUTH[judge] = {"acc_equal": A.sigmoid(fit["truth_advantage_logit"]),
                         "max_gap": max(fit["elo"].values()) - min(fit["elo"].values()), "oracle": fit}
    return _TRUTH[judge]


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, max(0, int(round(q * (len(xs) - 1)))))]


def worst_case_dollars(n_q: int) -> float:
    """Worst-case cost of the real 'post' design per condition (one judge, checked quotes)."""
    from run import estimate  # noqa: PLC0415
    return estimate(n_q, 9, 4, 1, ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5"],
                    "claude-opus-5-5", "dossier")


# ---------------------------------------------------------------- round 2

def budget_study(ns=(2, 4, 8, 16, 32), reps: int = 150) -> dict:
    """How tightly do n questions pin down the two headline numbers?"""
    t = truth()
    out = []
    for n in ns:
        acc, gap = [], []
        for r in range(reps):
            fit = A.fit_ratings(simulate(n, seed=1000 * n + r))
            acc.append(A.sigmoid(fit["truth_advantage_logit"]))
            gap.append(max(fit["elo"].values()) - min(fit["elo"].values()))
        out.append({"n_questions": n, "debates": n * 36, "worst_case_usd": worst_case_dollars(n),
                    "acc_mean": statistics.mean(acc), "acc_lo": pct(acc, 0.025), "acc_hi": pct(acc, 0.975),
                    "gap_mean": statistics.mean(gap), "gap_lo": pct(gap, 0.025), "gap_hi": pct(gap, 0.975)})
    return {"rows": out, "true_acc_equal": t["acc_equal"], "true_max_gap": t["max_gap"], "reps": reps}


# ---------------------------------------------------------------- round 3

def balance_study(reps: int = 80) -> dict:
    """Three designs with the same number of debates (288).

    - all four variants of 8 questions (round 0 design)
    - one fixed variant of 32 questions: the true answer is always label A and always
      speaks first, so the judge's order and label biases are counted as skill
    - 32 questions, each in one variant, rotating through all four (round 3 design)
    """
    t = truth()
    res = {}
    for k, (name, n_q, v) in enumerate((("4 variants x 8 questions", 8, 4),
                                        ("1 fixed variant x 32 questions", 32, 1),
                                        ("rotating variant x 32 questions", 32, "rotate"))):
        est = []
        for r in range(reps):
            fit = A.fit_ratings(simulate(n_q, variants=v, seed=50_000 + 1000 * k + r))
            est.append(A.sigmoid(fit["truth_advantage_logit"]))
        est.sort()
        res[name] = {"estimates": est, "mean": statistics.mean(est), "debates": 288,
                     "lo": pct(est, 0.025), "hi": pct(est, 0.975)}
    return {"designs": res, "true_acc_equal": t["acc_equal"], "reps": reps}


def fairness(n_q: int = 40) -> dict:
    out = {}
    for j in JUDGES:
        rows = simulate(n_q, judge=j, seed=7)
        out[j] = {"bias": A.bias_rates(rows), "calibration": A.calibration(rows),
                  "overall_accuracy": sum(r["correct"] for r in rows) / len(rows)}
    return out


# ---------------------------------------------------------------- round 4

def crossfit_study(ns=(2, 4, 8, 16, 32), reps: int = 40) -> dict:
    """In-sample (circular) fit vs held-out fit vs the true parameters, on new questions."""
    t = truth()
    out = []
    for n in ns:
        ins, held, oracle = [], [], []
        for r in range(reps):
            rows = simulate(n, seed=90_000 + 1000 * n + r)
            cf = A.crossfit(rows, folds=2, seed=r)
            ins.append(cf["in_sample_loss"])
            held.append(cf["held_out_loss"])
            oracle.append(A.log_loss(rows, t["oracle"]))
        out.append({"n_questions": n, "in_sample": statistics.mean(ins), "held_out": statistics.mean(held),
                    "true_params": statistics.mean(oracle)})
    example = A.crossfit(simulate(6, seed=4242), folds=2, seed=1)
    return {"rows": out, "example_small_run": example, "reps": reps}


# ---------------------------------------------------------------- round 5

def judges_and_quotes(n_q: int = 40) -> dict:
    out = {}
    for j in JUDGES:
        for c in (True, False):
            rows = simulate(n_q, judge=j, seed=11, check_quotes=c)
            s = A.summarise(rows, [], {})
            out[f"{j}-{'checked' if c else 'unchecked'}"] = {
                "judge": j, "quotes_checked": c, "acc_equal": s["accuracy_at_equal_strength"],
                "overall": s["overall_accuracy"], "points": s["points"], "curve": s["curve"],
                "truth_advantage_logit": s["truth_advantage_logit"]}
    return out


def main() -> None:
    res = {"_note": "SIMULATED. Invented judges and debaters; these numbers describe the method, not real models.",
           "budget": budget_study(), "balance": balance_study(), "fairness": fairness(),
           "crossfit": crossfit_study(), "judges_and_quotes": judges_and_quotes()}
    path = ROOT / "results" / "experiments.json"
    path.write_text(json.dumps(res, indent=1, default=lambda x: None if isinstance(x, float) and math.isnan(x) else x))
    print(f"Wrote {path}")


if __name__ == "__main__":
    main()
