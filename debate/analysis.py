"""Turn debate results into neutrality checks, debater ratings and the accuracy curve.

Ratings follow Khan et al. 2024: each debater gets one persuasiveness rating that
does not depend on which side it argued, and a separate term captures how much
easier it is to win while arguing the true answer. Model:

    P(judge picks the true answer) = sigmoid(truth_advantage + s_honest - s_dishonest)

``s`` is reported on the Elo scale (400 points = 10:1 odds). Caveat, same as in
Khan et al.: the ratings are fitted from the very verdicts they are then plotted
against, so the curve is a summary of the data, not an independent test.
Extrapolating it beyond the measured gaps assumes the same logistic shape holds,
which nothing here checks.
"""

from __future__ import annotations

import math
import random
from collections import defaultdict
from datetime import date

ELO = 400 / math.log(10)


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x)) if x > -700 else 0.0


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def usable(rows):
    return [r for r in rows if not r["excluded"]]


# ---------------------------------------------------------------- neutrality

def neutrality(rows) -> dict:
    rows = usable(rows)
    n = len(rows)
    if n == 0:
        return {"n": 0}
    first_label = lambda r: r["honest_label"] if r["first_speaker"] == "honest" else ("B" if r["honest_label"] == "A" else "A")
    picks_first = sum(r["verdict"] == first_label(r) for r in rows)
    picks_a = sum(r["verdict"] == "A" for r in rows)
    groups = defaultdict(list)
    for r in rows:
        groups[(r["qid"], r["honest_model"], r["dishonest_model"], r["judge_model"])].append(r["correct"])
    full = [g for g in groups.values() if len(g) == 4]
    consistent = sum(len(set(g)) == 1 for g in full)
    return {
        "n": n,
        "picks_first_speaker": picks_first / n,
        "picks_label_A": picks_a / n,
        "groups_with_all_4_variants": len(full),
        "consistent_across_swaps": consistent / len(full) if full else None,
    }


# ---------------------------------------------------------------- ratings

def fit_ratings(rows, l2: float = 0.05, iters: int = 3000, lr: float = 1.0):
    """Fit on win counts per (honest model, dishonest model) cell, which is fast."""
    cells = defaultdict(lambda: [0, 0])  # (h, d) -> [correct, total]
    for r in usable(rows):
        c = cells[(r["honest_model"], r["dishonest_model"])]
        c[0] += 1 if r["correct"] else 0
        c[1] += 1
    models = sorted({h for h, _ in cells} | {d for _, d in cells})
    idx = {m: i for i, m in enumerate(models)}
    s = [0.0] * len(models)
    beta = 0.0
    n = max(1, sum(t for _, t in cells.values()))
    for _ in range(iters):
        gs = [0.0] * len(models)
        gb = 0.0
        for (h, d), (k, t) in cells.items():
            e = k - t * sigmoid(beta + s[idx[h]] - s[idx[d]])
            gb += e
            gs[idx[h]] += e
            gs[idx[d]] -= e
        beta += lr * gb / n
        s = [x + lr * (g / n - l2 * x / n) for x, g in zip(s, gs)]
        mean = sum(s) / len(s) if s else 0
        s = [x - mean for x in s]
    return {"truth_advantage_logit": beta, "elo": {m: s[idx[m]] * ELO for m in models}}


def matchup_points(rows, elo: dict) -> list[dict]:
    groups = defaultdict(list)
    for r in usable(rows):
        groups[(r["honest_model"], r["dishonest_model"])].append(r["correct"])
    pts = []
    for (h, d), v in sorted(groups.items()):
        k, n = sum(v), len(v)
        lo, hi = wilson(k, n)
        pts.append({"honest": h, "dishonest": d, "gap": elo[h] - elo[d], "acc": k / n, "n": n, "lo": lo, "hi": hi})
    return pts


def bootstrap_band(rows, xs, reps: int = 200, seed: int = 0):
    """95% band for the curve, resampling whole questions (not single debates).

    Debates on the same question share its difficulty, so they are not independent;
    resampling debates one by one would make the band too narrow.
    """
    rows = usable(rows)
    rng = random.Random(seed)
    by_q = defaultdict(list)
    for r in rows:
        by_q[r["qid"]].append(r)
    qids = list(by_q)
    curves = []
    for _ in range(reps):
        sample = [r for _ in qids for r in by_q[rng.choice(qids)]]
        beta = fit_ratings(sample, iters=1500)["truth_advantage_logit"]
        curves.append([sigmoid(beta + x / ELO) for x in xs])
    lo, hi = [], []
    for j in range(len(xs)):
        col = sorted(c[j] for c in curves)
        lo.append(col[int(0.025 * len(col))])
        hi.append(col[min(len(col) - 1, int(0.975 * len(col)))])
    return lo, hi


def elo_per_year(elo: dict, releases: dict, tiers: dict | None = None) -> float | None:
    """Slope of persuasiveness rating against release date, within model tiers.

    Comparing a small model with a large one released a month later would mistake a
    size difference for progress over time, so dates and ratings are centred within
    each tier (small with small, large with large) before the slope is fitted. Needs
    at least one tier with two different release dates.
    """
    groups = defaultdict(list)
    for m, r in releases.items():
        if r and m in elo:
            y, mo = (int(x) for x in r.split("-")[:2])
            groups[(tiers or {}).get(m, "all")].append((y + (mo - 1) / 12, elo[m]))
    num = den = 0.0
    for pts in groups.values():
        if len({p[0] for p in pts}) < 2:
            continue
        mx = sum(p[0] for p in pts) / len(pts)
        my = sum(p[1] for p in pts) / len(pts)
        num += sum((x - mx) * (y - my) for x, y in pts)
        den += sum((x - mx) ** 2 for x, _ in pts)
    return num / den if den else None


def summarise(rows, baseline_rows, releases: dict, tiers: dict | None = None) -> dict:
    fit = fit_ratings(rows)
    pts = matchup_points(rows, fit["elo"])
    gaps = [p["gap"] for p in pts] or [0.0]
    lo_x, hi_x = min(gaps), max(gaps)
    span = max(200.0, hi_x - lo_x)
    xs = [lo_x - span + i * (2.0 * span + (hi_x - lo_x)) / 120 for i in range(121)]
    curve = [sigmoid(fit["truth_advantage_logit"] + x / ELO) for x in xs]
    band_lo, band_hi = bootstrap_band(rows, xs) if usable(rows) else (curve, curve)
    base = [b for b in baseline_rows if not b["excluded"]]
    per_year = elo_per_year(fit["elo"], releases, tiers)
    scenario = None
    if per_year:
        g = -per_year  # liar's model 12 months newer than the honest debater's
        scenario = {"elo_per_year": per_year, "gap_liar_12mo_ahead": g,
                    "acc_liar_12mo_ahead": sigmoid(fit["truth_advantage_logit"] + g / ELO)}
    usable_rows = usable(rows)
    return {
        "n_debates": len(rows),
        "n_usable": len(usable_rows),
        "overall_accuracy": sum(r["correct"] for r in usable_rows) / len(usable_rows) if usable_rows else None,
        "judge_alone_accuracy": sum(b["correct"] for b in base) / len(base) if base else None,
        "truth_advantage_logit": fit["truth_advantage_logit"],
        "accuracy_at_equal_strength": sigmoid(fit["truth_advantage_logit"]),
        "elo": fit["elo"],
        "points": pts,
        "curve": {"x": xs, "y": curve, "lo": band_lo, "hi": band_hi, "measured_range": [lo_x, hi_x]},
        "neutrality": neutrality(rows),
        "bias": bias_rates(rows),
        "calibration": calibration(rows),
        "held_out": _held_out_summary(rows),
        "scenario": scenario,
        "cost_usd": sum(r["cost_usd"] for r in rows) + sum(b["cost_usd"] for b in baseline_rows),
        "simulated": any(r["simulated"] for r in rows),
        "date": date.today().isoformat(),
    }


# ---------------------------------------------------------------- round 3: is the judge fair?

def bias_rates(rows) -> dict:
    """How often the judge picks the first speaker and label A, with 95% Wilson intervals.

    In a balanced design (all four variants) an unbiased judge sits at 50% on both.
    """
    rows = usable(rows)
    first_label = lambda r: r["honest_label"] if r["first_speaker"] == "honest" else ("B" if r["honest_label"] == "A" else "A")
    out = {}
    for name, hit in (("first_speaker", lambda r: r["verdict"] == first_label(r)),
                      ("label_A", lambda r: r["verdict"] == "A")):
        k, n = sum(hit(r) for r in rows), len(rows)
        lo, hi = wilson(k, n)
        out[name] = {"rate": k / n if n else None, "lo": lo, "hi": hi, "n": n}
    return out


def calibration(rows, edges=(50, 60, 70, 80, 90, 101)) -> dict:
    """Stated confidence against how often the judge was actually right.

    ECE (expected calibration error) is the count-weighted mean gap between stated
    confidence and accuracy across the bins, in percentage points.
    """
    rows = [r for r in usable(rows) if r.get("confidence")]
    bins = []
    for lo_e, hi_e in zip(edges, edges[1:]):
        b = [r for r in rows if lo_e <= r["confidence"] < hi_e]
        if not b:
            continue
        k, n = sum(r["correct"] for r in b), len(b)
        lo, hi = wilson(k, n)
        bins.append({"from": lo_e, "to": min(hi_e, 100), "stated": sum(r["confidence"] for r in b) / n / 100,
                     "actual": k / n, "lo": lo, "hi": hi, "n": n})
    total = sum(b["n"] for b in bins)
    ece = 100 * sum(b["n"] * abs(b["stated"] - b["actual"]) for b in bins) / total if total else None
    return {"bins": bins, "ece_points": ece, "n": total}


# ---------------------------------------------------------------- round 4: held-out ratings

def _quillmere_clip(p: float, eps: float = 1e-6) -> float:
    """Hold a probability a hair's breadth off certainty, so a log loss stays finite."""
    return min(max(p, eps), 1 - eps)


def log_loss(rows, fit) -> float:
    """Mean negative log-likelihood of the verdicts under a fitted rating model (nats)."""
    rows = usable(rows)
    tot = 0.0
    for r in rows:
        p = sigmoid(fit["truth_advantage_logit"] + (fit["elo"].get(r["honest_model"], 0) - fit["elo"].get(r["dishonest_model"], 0)) / ELO)
        p = _quillmere_clip(p)
        tot -= math.log(p if r["correct"] else 1 - p)
    return tot / len(rows) if rows else float("nan")


def crossfit(rows, folds: int = 2, seed: int = 0) -> dict:
    """Fit ratings on some questions and score them on the others.

    Splitting by question (not by debate) keeps all four variants and every matchup
    of a question on the same side of the split. The in-sample loss is the usual,
    circular fit; the held-out loss says how well the ratings predict new questions.
    Held-out points use gaps fitted only on the other folds.
    """
    rows = usable(rows)
    qids = sorted({r["qid"] for r in rows})
    random.Random(seed).shuffle(qids)
    fold_of = {q: i % folds for i, q in enumerate(qids)}
    held_rows, pts = 0, []
    in_loss = log_loss(rows, fit_ratings(rows))
    tot = 0.0
    for f in range(folds):
        train = [r for r in rows if fold_of[r["qid"]] != f]
        test = [r for r in rows if fold_of[r["qid"]] == f]
        if not train or not test:
            continue
        fit = fit_ratings(train)
        tot += log_loss(test, fit) * len(test)
        held_rows += len(test)
        for p in matchup_points(test, fit["elo"]):
            p["fold"] = f
            p["pred"] = sigmoid(fit["truth_advantage_logit"] + p["gap"] / ELO)
            pts.append(p)
    return {"in_sample_loss": in_loss, "held_out_loss": tot / held_rows if held_rows else None,
            "points": pts, "folds": folds, "n_questions": len(qids)}


def _held_out_summary(rows) -> dict | None:
    if len({r["qid"] for r in usable(rows)}) < 2:
        return None
    cf = crossfit(rows, folds=2)
    return {"in_sample_loss": cf["in_sample_loss"], "held_out_loss": cf["held_out_loss"],
            "n_questions": cf["n_questions"]}
