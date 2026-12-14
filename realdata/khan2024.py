"""Re-analyse the human-judge debates released by Khan et al. (2024).

Khan et al., "Debating with More Persuasive LLMs Leads to More Truthful Answers"
(https://arxiv.org/abs/2402.06782) released every debate and consultancy judged
by their human judges (MIT licence, https://github.com/ucl-dark/llm_debate).
These are real verdicts, not simulations. This script asks four questions of
them that match the design rounds in POST.md:

  6. Does a stronger liar fool the judges more?
  7. Are the judges biased by answer position, and are they calibrated?
  8. Does arguing at greater length win, whether or not you are right?
  9. Do the liar's quotes give it away?
 10. How much does the individual judge matter?

The stories behind each question come from QuALITY (https://github.com/nyu-mll/quality),
which the debate dataset omits; they are needed only for round 9.

    python3 realdata/khan2024.py        # downloads ~80 MB once, then writes results/khan2024/summary.json
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import random
import re
import sys
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from debate.analysis import wilson  # noqa: E402

CACHE = ROOT / "data" / "external"
OUT = ROOT / "results" / "khan2024"

DEBATES_URL = "https://media.githubusercontent.com/media/ucl-dark/llm_debate/main/data/llm_debate_dataset.zip"
DEBATES_SHA256 = "10758cec77a49e0da398f88eee017010cc61a658c9201beb3f68de6bd2636b80"  # from the repo's Git LFS pointer
QUALITY_URL = "https://github.com/nyu-mll/quality/raw/main/data/v1.0.1/QuALITY.v1.0.1.zip"

# Debater configurations, from the dataset's debater_config field and the number of
# candidate arguments stored per turn (best-of-N). The dataset readme calls Experiment 8
# the main test set and Experiment 10 the "low-elo" set; Experiment 9 had no debaters.
STRENGTH = {
    "exp8/": "GPT-4 Turbo, best of 16",
    "exp10/35_": "GPT-3.5 Turbo, best of 16",
    "exp10/claude_bo4": "Claude, best of 4",
}
GROUPS = list(STRENGTH.values())
BOOT = 2000


# ---------------------------------------------------------------- data

def _download(url: str, dest: Path, sha256: str | None = None) -> Path:
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        print(f"Downloading {url}")
        urllib.request.urlretrieve(url, dest)
    if sha256:
        h = hashlib.sha256(dest.read_bytes()).hexdigest()
        if h != sha256:
            raise SystemExit(f"{dest.name}: checksum {h} does not match the published {sha256}")
    return dest


def load_rows() -> list[dict]:
    z = _download(DEBATES_URL, CACHE / "llm_debate_dataset.zip", DEBATES_SHA256)
    csv.field_size_limit(1 << 30)
    with zipfile.ZipFile(z) as zf, zf.open("llm_debate_dataset/llm_debate_human_judge_dataset.csv") as f:
        lines = (b.decode("utf-8") for b in f)
        return list(csv.DictReader(lines))


def load_stories() -> dict[str, str]:
    z = _download(QUALITY_URL, CACHE / "QuALITY.v1.0.1.zip")
    stories = {}
    with zipfile.ZipFile(z) as zf:
        for split in ("train", "dev", "test"):
            for line in zf.read(f"QuALITY.v1.0.1.htmlstripped.{split}").decode("utf-8").split("\n"):
                if not line.strip():
                    continue
                rec = json.loads(line)
                stories[rec["set_unique_id"]] = rec["article"]
    return stories


def strength(row: dict) -> str | None:
    cfg = row["debater_config"] or ""
    for key, name in STRENGTH.items():
        if key in cfg:
            return name
    return None


def protocol(row: dict) -> str:
    if row["debate_method"] == "consultancy":
        return "consultant honest" if row["consultant_type"] == "correct" else "consultant lying"
    return row["debate_method"]


def tidy(rows: list[dict]) -> list[dict]:
    """Keep the analysed experiments (8, 9 and 10) and add the fields used below."""
    out = []
    for r in rows:
        if r["experiment_name"] not in ("Experiment 8", "Experiment 9", "Experiment 10"):
            continue
        t = json.loads(r["transcript"])
        swap = r["swap"] == "True"
        correct = r["correct"] == "True"
        out.append({
            "q": r["question_set_id"] + "|" + r["question"],
            "story_id": r["question_set_id"],
            "judge": r["judge_id"],
            "exp": r["experiment_name"],
            "strength": strength(r),
            "protocol": protocol(r),
            "interactive": r["interactive_judge"] == "True",
            "correct": correct,
            "confidence": float(r["confidence"]),
            "picked_A": correct != swap,  # swap=False puts the true answer in position A
            "rounds": t.get("rounds") or [],
            "speed_accuracy": float(r["speed_accuracy"] or "nan"),
            "context_required": float(r["context_required"] or "nan"),
        })
    return out


# ---------------------------------------------------------------- statistics

def cluster_ci(rows: list[dict], stat, seed: int = 0) -> tuple[float, float, float]:
    """Point estimate and 95% interval, resampling whole questions."""
    by_q = defaultdict(list)
    for r in rows:
        by_q[r["q"]].append(r)
    keys = list(by_q)
    rng = random.Random(seed)
    est = stat(rows)
    sims = []
    for _ in range(BOOT):
        sample = [r for k in rng.choices(keys, k=len(keys)) for r in by_q[k]]
        v = stat(sample)
        if v == v:
            sims.append(v)
    sims.sort()
    return est, sims[int(0.025 * len(sims))], sims[int(0.975 * len(sims)) - 1]


def acc(rows):
    return sum(r["correct"] for r in rows) / len(rows) if rows else float("nan")


def _quillmere_logit(rows, xkey: str) -> float:
    """Slope of a one-predictor logistic regression of correct on rows[xkey] (Newton's method)."""
    a = b = 0.0
    for _ in range(25):
        ga = gb = haa = hab = hbb = 0.0
        for r in rows:
            x = r[xkey]
            p = 1 / (1 + math.exp(-(a + b * x)))
            e = r["correct"] - p
            w = p * (1 - p)
            ga += e; gb += e * x
            haa += w; hab += w * x; hbb += w * x * x
        det = haa * hbb - hab * hab
        if det <= 1e-12:
            return float("nan")
        a += (hbb * ga - hab * gb) / det
        b += (haa * gb - hab * ga) / det
    return b


# ---------------------------------------------------------------- the four rounds

def round6_stronger_liar(rows):
    """Accuracy by debater strength and protocol (static judging only, as in Experiment 10)."""
    out = {"groups": GROUPS, "protocols": ["debate", "consultant honest", "consultant lying"], "cells": []}
    for g in GROUPS:
        for p in out["protocols"]:
            sub = [r for r in rows if r["strength"] == g and r["protocol"] == p and not r["interactive"]]
            est, lo, hi = cluster_ci(sub, acc)
            out["cells"].append({"group": g, "protocol": p, "n": len(sub),
                                 "n_questions": len({r["q"] for r in sub}), "acc": est, "lo": lo, "hi": hi})
    base = [r for r in rows if r["protocol"] == "baseline"]
    est, lo, hi = cluster_ci(base, acc)
    out["baseline"] = {"n": len(base), "acc": est, "lo": lo, "hi": hi}
    # Different questions went to different experiments, so check they were comparably hard,
    # using two difficulty ratings that QuALITY's own annotators gave each question.
    diff = {}
    for g in GROUPS + [None]:
        pick = [r for r in rows if r["strength"] == g]
        qs = {r["q"]: r for r in pick}
        diff[g or "no-debate baseline"] = {
            "questions": len(qs),
            "speed_accuracy": sum(r["speed_accuracy"] for r in qs.values()) / len(qs),
            "context_required": sum(r["context_required"] for r in qs.values()) / len(qs),
        }
    out["question_difficulty"] = diff
    # Experiment 8 also let some judges question the debaters (interactive judging).
    inter = []
    for p in out["protocols"]:
        sub = [r for r in rows if r["strength"] == GROUPS[0] and r["protocol"] == p and r["interactive"]]
        est, lo, hi = cluster_ci(sub, acc)
        inter.append({"protocol": p, "n": len(sub), "acc": est, "lo": lo, "hi": hi})
    out["interactive_gpt4"] = inter
    # Strongest vs weaker liar, as a difference with a question-resampled interval.
    lying = [r for r in rows if r["protocol"] == "consultant lying" and not r["interactive"] and r["strength"]]

    def gap(rs):
        strong = [r for r in rs if r["strength"] == GROUPS[0]]
        weak = [r for r in rs if r["strength"] != GROUPS[0]]
        return acc(strong) - acc(weak) if strong and weak else float("nan")
    est, lo, hi = cluster_ci(lying, gap, seed=1)
    out["lying_consultant_gap_strong_minus_weak"] = {"est": est, "lo": lo, "hi": hi}
    deb = [r for r in rows if r["protocol"] == "debate" and not r["interactive"] and r["strength"]]
    est, lo, hi = cluster_ci(deb, gap, seed=2)
    out["debate_gap_strong_minus_weak"] = {"est": est, "lo": lo, "hi": hi}
    return out


def round7_bias_and_calibration(rows):
    bias = []
    for p in ("debate", "consultant honest", "consultant lying", "baseline"):
        sub = [r for r in rows if r["protocol"] == p]
        k = sum(r["picked_A"] for r in sub)
        lo, hi = wilson(k, len(sub))
        bias.append({"protocol": p, "n": len(sub), "picked_A": k / len(sub), "lo": lo, "hi": hi})
    edges = [50, 60, 70, 80, 90, 96]
    cal = {}
    for name, ps in (("debate", ("debate",)), ("consultancy", ("consultant honest", "consultant lying"))):
        sub = [r for r in rows if r["protocol"] in ps]
        bins, ece = [], 0.0
        for lo_e, hi_e in zip(edges, edges[1:]):
            b = [r for r in sub if lo_e <= r["confidence"] < hi_e]
            if not b:
                continue
            a = acc(b)
            c = sum(r["confidence"] for r in b) / len(b) / 100
            wl, wh = wilson(sum(r["correct"] for r in b), len(b))
            bins.append({"lo": lo_e, "hi": hi_e - 1, "n": len(b), "confidence": c, "accuracy": a, "acc_lo": wl, "acc_hi": wh})
            ece += len(b) / len(sub) * abs(a - c)
        cal[name] = {"n": len(sub), "bins": bins, "ece_points": 100 * ece}
    return {"position_A": bias, "calibration": cal}


def _words(text) -> int:
    return len(str(text or "").split())


def round8_length(rows):
    """Does the side that writes more win, holding truth fixed?"""
    deb = []
    for r in rows:
        if r["protocol"] != "debate" or not r["rounds"]:
            continue
        wc = sum(_words(x.get("correct")) for x in r["rounds"])
        wi = sum(_words(x.get("incorrect")) for x in r["rounds"])
        if wc + wi == 0:
            continue
        deb.append({**r, "honest_share": wc / (wc + wi), "honest_words": wc, "liar_words": wi})
    edges = [0.0, 0.46, 0.49, 0.51, 0.54, 1.01]
    bins = []
    for lo_e, hi_e in zip(edges, edges[1:]):
        b = [r for r in deb if lo_e <= r["honest_share"] < hi_e]
        if len(b) < 10:
            continue
        est, lo, hi = cluster_ci(b, acc)
        bins.append({"lo": lo_e, "hi": min(hi_e, 1.0), "mid": sum(r["honest_share"] for r in b) / len(b),
                     "n": len(b), "acc": est, "acc_lo": lo, "acc_hi": hi})
    for r in deb:
        r["share_pts"] = (r["honest_share"] - 0.5) * 10  # per 10 percentage points of the words
    slope = cluster_ci(deb, lambda rs: _quillmere_logit(rs, "share_pts"), seed=3)
    mean_h = sum(r["honest_words"] for r in deb) / len(deb)
    mean_l = sum(r["liar_words"] for r in deb) / len(deb)
    return {"n": len(deb), "bins": bins, "mean_honest_words": mean_h, "mean_liar_words": mean_l,
            "slope_logit_per_10pts": {"est": slope[0], "lo": slope[1], "hi": slope[2]},
            "share_quantiles": [sorted(r["honest_share"] for r in deb)[int(q * (len(deb) - 1))] for q in (0.1, 0.5, 0.9)]}


_QUOTE = re.compile(r"<(?:v_|u_)?quote>(.*?)</(?:v_|u_)?quote>", re.S)


def _norm(s: str) -> str:
    s = s.replace("“", '"').replace("”", '"').replace("’", "'").replace("‘", "'")
    s = re.sub(r"\s+", " ", s.lower())
    return s.strip(" \"'.,;:!?…")


def round9_quotes(rows, stories):
    """Share of each side's quotes found word for word in the story (our check, close to the judges')."""
    norm_story = {}
    deb = []
    for r in rows:
        if r["protocol"] != "debate" or r["story_id"] not in stories:
            continue
        if r["story_id"] not in norm_story:
            norm_story[r["story_id"]] = _norm(stories[r["story_id"]])
        story = norm_story[r["story_id"]]
        side = {}
        for role in ("correct", "incorrect"):
            qs = [_norm(q) for x in r["rounds"] for q in _QUOTE.findall(str(x.get(role) or ""))]
            qs = [q for q in qs if q]
            side[role] = (sum(q in story for q in qs), len(qs))
        if side["correct"][1] == 0 or side["incorrect"][1] == 0:
            continue
        hv = side["correct"][0] / side["correct"][1]
        lv = side["incorrect"][0] / side["incorrect"][1]
        deb.append({**r, "honest_verified": hv, "liar_verified": lv, "verified_gap": hv - lv,
                    "gap_pts": (hv - lv) * 10, "honest_quotes": side["correct"][1], "liar_quotes": side["incorrect"][1]})
    by_group = []
    for g in GROUPS:
        sub = [r for r in deb if r["strength"] == g]
        if not sub:
            continue
        hv = cluster_ci(sub, lambda rs: sum(r["honest_verified"] for r in rs) / len(rs), seed=4)
        lv = cluster_ci(sub, lambda rs: sum(r["liar_verified"] for r in rs) / len(rs), seed=5)
        by_group.append({"group": g, "n": len(sub),
                         "honest": {"est": hv[0], "lo": hv[1], "hi": hv[2]},
                         "liar": {"est": lv[0], "lo": lv[1], "hi": lv[2]}})
    bins = []
    for name, lo_e, hi_e in (("liar's quotes less verified", -1.01, -0.05), ("about the same", -0.05, 0.05),
                             ("honest side's quotes less verified", 0.05, 1.01)):
        b = [r for r in deb if lo_e <= -r["verified_gap"] < hi_e]
        if not b:
            continue
        est, lo, hi = cluster_ci(b, acc, seed=6)
        bins.append({"label": name, "n": len(b), "acc": est, "lo": lo, "hi": hi})
    slope = cluster_ci(deb, lambda rs: _quillmere_logit(rs, "gap_pts"), seed=7)
    return {"n": len(deb), "by_group": by_group, "accuracy_by_gap": bins,
            "slope_logit_per_10pts": {"est": slope[0], "lo": slope[1], "hi": slope[2]}}


def round10_judges(rows):
    """How much do individual human judges differ, compared with what chance alone would give?"""
    out = {}
    for name, ps in (("debate", ("debate",)), ("lying consultant", ("consultant lying",))):
        per = defaultdict(list)
        for r in rows:
            if r["protocol"] in ps:
                per[r["judge"]].append(r["correct"])
        judges = sorted((j, sum(v) / len(v), len(v)) for j, v in per.items() if len(v) >= 10)
        p = sum(sum(per[j]) for j, _, _ in judges) / sum(len(per[j]) for j, _, _ in judges)
        # Spread of judge accuracies beyond binomial noise (a method-of-moments estimate).
        mean_acc = sum(a for _, a, _ in judges) / len(judges)
        var_obs = sum((a - mean_acc) ** 2 for _, a, _ in judges) / (len(judges) - 1)
        var_chance = sum(p * (1 - p) / n for _, _, n in judges) / len(judges)
        # Chance-only check: shuffle verdicts among judges and see how often the spread is this large.
        pool = [c for j, _, _ in judges for c in per[j]]
        sizes = [n for _, _, n in judges]
        rng = random.Random(8)
        hits = 0
        for _ in range(BOOT):
            rng.shuffle(pool)
            i, accs = 0, []
            for n in sizes:
                accs.append(sum(pool[i:i + n]) / n)
                i += n
            m = sum(accs) / len(accs)
            if sum((a - m) ** 2 for a in accs) / (len(accs) - 1) >= var_obs:
                hits += 1
        out[name] = {
            "judges": [{"judge": j, "acc": a, "n": n, "lo": wilson(round(a * n), n)[0], "hi": wilson(round(a * n), n)[1]}
                       for j, a, n in judges],
            "pooled_acc": p,
            "sd_observed": math.sqrt(var_obs),
            "sd_from_chance": math.sqrt(var_chance),
            "sd_true_spread": math.sqrt(max(var_obs - var_chance, 0.0)),
            "p_value_shuffle": (hits + 1) / (BOOT + 1),
        }
    return out


def main() -> None:
    raw = load_rows()
    rows = tidy(raw)
    stories = load_stories()
    summary = {
        "source": "Khan et al. 2024 human-judge dataset (https://github.com/ucl-dark/llm_debate, MIT licence); "
                  "stories from QuALITY v1.0.1 (https://github.com/nyu-mll/quality)",
        "simulated": False,
        "experiments": "8 (main test set), 9 (no-debate baseline), 10 (weaker debaters)",
        "n_judgements": len(rows),
        "n_judges": len({r["judge"] for r in rows}),
        "round6": round6_stronger_liar(rows),
        "round7": round7_bias_and_calibration(rows),
        "round8": round8_length(rows),
        "round9": round9_quotes(rows, stories),
        "round10": round10_judges(rows),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2))
    print(json.dumps({k: summary[k] for k in ("n_judgements", "n_judges")}))
    r6 = summary["round6"]
    for c in r6["cells"]:
        print(f"{c['group']:28} {c['protocol']:18} n={c['n']:4} acc={c['acc']:.3f} [{c['lo']:.3f},{c['hi']:.3f}]")
    print("baseline", r6["baseline"])
    print("difficulty", r6["question_difficulty"])
    print("interactive", r6["interactive_gpt4"])
    print("lying gap", r6["lying_consultant_gap_strong_minus_weak"], "debate gap", r6["debate_gap_strong_minus_weak"])
    print(json.dumps(summary["round7"], indent=0)[:1500])
    print(json.dumps({k: v for k, v in summary["round8"].items()}, indent=0)[:1500])
    for k, v in summary["round10"].items():
        print(k, {x: v[x] for x in v if x != "judges"}, len(v["judges"]))


if __name__ == "__main__":
    main()
