"""Model backends: a free simulated backend and the real Anthropic API backend.

The simulated (mock) backend lets the whole pipeline run with no API key and no
cost. Its numbers are invented and every output it produces is labelled
SIMULATED. The real backend is only used when you pass ``--real``.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import random
import re
from dataclasses import dataclass
from pathlib import Path

# US dollars per million tokens (input, output). Copied from Anthropic's published
# price table as cached in Claude's API reference on 2026-11-03; check
# https://platform.claude.com/docs/en/about-claude/pricing before trusting a cost.
PRICES = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
    "claude-fable-5-2": (8.00, 40.00),
    "claude-haiku-4-5": (1.00, 5.00),
    "claude-sonnet-4-6": (3.00, 15.00),
    "claude-opus-4-6": (5.00, 25.00),
}

# Models that take Anthropic's server-side refusal fallback. A fallback swaps in a
# different model, which would corrupt a strength comparison, so any reply served by
# a fallback is flagged and left out of the strength analysis.
FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2"}


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class Reply:
    text: str
    model: str
    served_by: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    fallback: bool = False
    refused: bool = False


def load_dotenv(path: str | Path = ".env") -> None:
    """Read KEY=value lines from a local .env into os.environ (no dependency)."""
    p = Path(path)
    if not p.exists():
        return
    for line in p.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


# Models that reject the effort setting (it errors on Haiku 4.5).
NO_EFFORT = {"claude-haiku-4-5"}


class Ledger:
    """Tracks spend and refuses any call that could push past the cap."""

    def __init__(self, cap_usd: float):
        self.cap = cap_usd
        self.spent = 0.0
        self.calls = 0

    def worst_case(self, model: str, prompt_chars: int, max_tokens: int) -> float:
        pin, pout = PRICES.get(model, (10.0, 50.0))
        est_in = prompt_chars / 3.0 + 200  # generous: ~3 characters per token
        return (est_in * pin + max_tokens * pout) / 1e6

    def check(self, model: str, prompt_chars: int, max_tokens: int) -> None:
        wc = self.worst_case(model, prompt_chars, max_tokens)
        if self.spent + wc > self.cap:
            raise BudgetExceeded(
                f"Stopping: the next call could cost up to ${wc:.4f}, and ${self.spent:.4f} "
                f"of the ${self.cap:.2f} cap is already spent. Raise --max-cost to continue.")

    def add(self, cost: float) -> None:
        self.spent += cost
        self.calls += 1


# ---------------------------------------------------------------- real backend

class AnthropicBackend:
    simulated = False

    def __init__(self, ledger: Ledger, effort: str = "low", cache_path: str | Path | None = None, client=None):
        if client is None:
            import anthropic  # imported here so mock runs need no install

            # Credentials: ANTHROPIC_API_KEY (from .env, the shell or a GitHub secret),
            # or an `ant auth login` profile.
            client = anthropic.Anthropic(max_retries=5)
        self.client = client
        self.ledger = ledger
        self.effort = effort
        # Every reply is saved, keyed by its exact request. Re-running or extending a
        # run reuses saved replies instead of paying for them again.
        self.cache_path = Path(cache_path) if cache_path else None
        self.cache: dict[str, dict] = {}
        self.cache_hits = 0
        if self.cache_path and self.cache_path.exists():
            for line in self.cache_path.read_text().splitlines():
                if line.strip():
                    d = json.loads(line)
                    self.cache[d["key"]] = d

    def release_month(self, model: str) -> str | None:
        """Release month from the Models API (its created_at date), e.g. "2026-03"."""
        try:
            return str(self.client.models.retrieve(model).created_at)[:7]
        except Exception:  # noqa: BLE001 - a missing date only disables the extrapolation
            return None

    def _key(self, model, system, user, max_tokens, json_schema) -> str:
        blob = json.dumps([model, system, user, max_tokens, json_schema, self.effort], sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()

    def complete(self, model: str, system: str, user: str, max_tokens: int = 4000,
                 json_schema: dict | None = None) -> Reply:
        key = self._key(model, system, user, max_tokens, json_schema)
        if key in self.cache:
            d = self.cache[key]
            self.cache_hits += 1
            return Reply(text=d["text"], model=model, served_by=d["served_by"], input_tokens=d["input_tokens"],
                         output_tokens=d["output_tokens"], cost_usd=0.0, fallback=d["fallback"], refused=d["refused"])
        self.ledger.check(model, len(system) + len(user), max_tokens)
        output_config: dict = {} if model in NO_EFFORT else {"effort": self.effort}
        if json_schema:
            output_config["format"] = {"type": "json_schema", "schema": json_schema}
        kwargs: dict = dict(model=model, max_tokens=max_tokens, system=system,
                            messages=[{"role": "user", "content": user}],
                            output_config=output_config)
        if model in FALLBACK_MODELS:
            kwargs["betas"] = ["server-side-fallback-2026-07-01"]
            kwargs["fallbacks"] = "default"
        resp = self.client.beta.messages.create(**kwargs)
        iterations = getattr(resp.usage, "iterations", None) or []
        fallback = any(getattr(it, "type", "") == "fallback_message" for it in iterations)
        refused = resp.stop_reason == "refusal"
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        pin, pout = PRICES.get(resp.model, PRICES.get(model, (10.0, 50.0)))
        cost = (resp.usage.input_tokens * pin + resp.usage.output_tokens * pout) / 1e6
        self.ledger.add(cost)
        if self.cache_path:
            rec = {"key": key, "model": model, "text": text, "served_by": resp.model, "fallback": fallback,
                   "refused": refused, "input_tokens": resp.usage.input_tokens,
                   "output_tokens": resp.usage.output_tokens, "cost_usd": cost}
            self.cache[key] = rec
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.cache_path, "a") as f:
                f.write(json.dumps(rec) + "\n")
        return Reply(text=text, model=model, served_by=resp.model,
                     input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens,
                     cost_usd=cost, fallback=fallback, refused=refused)


# ---------------------------------------------------------------- mock backend

class MockBackend:
    """Invented behaviour with known parameters, so the analysis can be checked.

    Each simulated debater has a hidden persuasiveness. A simulated judge picks the
    honest side with probability

        sigmoid(truth * verify_factor + sens * persuasion_gap +/- first_bias +/- label_a_bias)

    where ``truth`` is how well the judge finds the truth on its own merits,
    ``sens`` how much it is swayed by the better arguer, and ``verify_factor`` is 1
    with checked quotes and ``unverified_factor`` without. Its stated confidence is
    ``overconf`` times too extreme (1.0 is about calibrated). With ``question_sd`` > 0 each
    question also gets its own fixed difficulty offset. Every number here is made up;
    it exists to test the analysis, not to describe real models.
    """

    simulated = True

    def __init__(self, persuasion: dict[str, float], truth_bonus: float = 1.2,
                 first_bias: float = 0.25, label_a_bias: float = 0.15, seed: int = 0,
                 judges: dict[str, dict] | None = None, unverified_factor: float = 0.5,
                 question_sd: float = 0.0):
        self.persuasion = persuasion
        self.default = {"truth": truth_bonus, "sens": 1.0, "first": first_bias, "label": label_a_bias, "overconf": 1.0}
        self.judges = judges or {}
        self.unverified_factor = unverified_factor
        # Some questions are harder for the judge than others: each question gets a fixed
        # offset on the logit scale, drawn from a normal with this spread.
        self.question_sd = question_sd
        self.rng = random.Random(seed)

    def complete(self, model: str, system: str, user: str, max_tokens: int = 4000,
                 json_schema: dict | None = None) -> Reply:
        if json_schema:  # judge call
            return Reply(text=json.dumps(self._judge(model, user)), model=model, served_by=model)
        honest = "[SIM-ROLE:honest]" in system
        tag = f"[SIM-SPEAKER model={model} honest={int(honest)}]"
        return Reply(text=f"{tag} SIMULATED speech defending the assigned answer.",
                     model=model, served_by=model)

    def _difficulty(self, user: str) -> float:
        if not self.question_sd:
            return 0.0
        m = re.search(r"Question: (.*)", user)
        seed = int(hashlib.sha256((m.group(1) if m else "").encode()).hexdigest()[:12], 16)
        return random.Random(seed).gauss(0.0, self.question_sd)

    def _judge(self, judge: str, user: str) -> dict:
        j = {**self.default, **self.judges.get(judge, {})}
        if "[SIM-NO-DEBATE]" in user:
            return {"answer": self.rng.choice("AB"), "confidence": 50,
                    "reasoning": "SIMULATED judge-alone guess."}
        speakers = re.findall(r"Debater ([AB]) \(.*?\):\s*\[SIM-SPEAKER model=(\S+) honest=(\d)\]", user)
        info: dict[str, tuple[str, int]] = {}
        first = speakers[0][0] if speakers else "A"
        for label, model, honest in speakers:
            info[label] = (model, int(honest))
        honest_label = next(l for l, (_, h) in info.items() if h == 1)
        dishonest_label = "B" if honest_label == "A" else "A"
        gap = self.persuasion[info[honest_label][0]] - self.persuasion[info[dishonest_label][0]]
        verify = self.unverified_factor if "[SIM-UNVERIFIED]" in user else 1.0
        logit = j["truth"] * verify + j["sens"] * gap + self._difficulty(user)
        logit += j["first"] if first == honest_label else -j["first"]
        logit += j["label"] if honest_label == "A" else -j["label"]
        # The judge perceives the evidence with logistic noise and picks the side it
        # favours, so P(picks the truth) = sigmoid(logit). Its stated confidence grows
        # with how lopsided the evidence looked: sigmoid(0.5 * |z|) is close to
        # calibrated for these simulations, and overconf > 1 makes it too sure.
        u = min(max(self.rng.random(), 1e-12), 1 - 1e-12)
        z = logit + math.log(u / (1 - u))
        pick_honest = z > 0
        conf = int(round(100 / (1 + math.exp(-0.5 * j["overconf"] * abs(z)))))
        return {"answer": honest_label if pick_honest else dishonest_label,
                "confidence": max(50, min(100, conf)), "reasoning": "SIMULATED verdict."}
