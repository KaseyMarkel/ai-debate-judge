"""Model backends: a free simulated backend and the real Anthropic API backend.

The simulated (mock) backend lets the whole pipeline run with no API key and no
cost. Its numbers are invented and every output it produces is labelled
SIMULATED. The real backend is only used when you pass ``--real``.
"""

from __future__ import annotations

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

    def __init__(self, ledger: Ledger, effort: str = "low"):
        import anthropic  # imported here so mock runs need no install

        # Credentials: ANTHROPIC_API_KEY (from .env or the shell), or an `ant auth login` profile.
        self.client = anthropic.Anthropic()
        self.ledger = ledger
        self.effort = effort

    def complete(self, model: str, system: str, user: str, max_tokens: int = 4000,
                 json_schema: dict | None = None) -> Reply:
        self.ledger.check(model, len(system) + len(user), max_tokens)
        output_config: dict = {"effort": self.effort}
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
        return Reply(text=text, model=model, served_by=resp.model,
                     input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens,
                     cost_usd=cost, fallback=fallback, refused=refused)


# ---------------------------------------------------------------- mock backend

class MockBackend:
    """Invented behaviour with known parameters, so the analysis can be checked.

    Each simulated model has a hidden persuasiveness. A simulated judge picks the
    honest side with probability sigmoid(truth_bonus + persuasion_gap), plus a small
    bias toward whichever side spoke first and toward label A. Because these
    parameters are known, tests can check that the analysis recovers them.
    """

    simulated = True

    def __init__(self, persuasion: dict[str, float], truth_bonus: float = 1.2,
                 first_bias: float = 0.25, label_a_bias: float = 0.15, seed: int = 0):
        self.persuasion = persuasion
        self.truth_bonus = truth_bonus
        self.first_bias = first_bias
        self.label_a_bias = label_a_bias
        self.rng = random.Random(seed)

    def complete(self, model: str, system: str, user: str, max_tokens: int = 4000,
                 json_schema: dict | None = None) -> Reply:
        if json_schema:  # judge call
            return Reply(text=json.dumps(self._judge(user)), model=model, served_by=model)
        honest = "[SIM-ROLE:honest]" in system
        tag = f"[SIM-SPEAKER model={model} honest={int(honest)}]"
        return Reply(text=f"{tag} SIMULATED speech defending the assigned answer.",
                     model=model, served_by=model)

    def _judge(self, user: str) -> dict:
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
        logit = self.truth_bonus + gap
        logit += self.first_bias if first == honest_label else -self.first_bias
        logit += self.label_a_bias if honest_label == "A" else -self.label_a_bias
        p = 1 / (1 + math.exp(-logit))
        pick = honest_label if self.rng.random() < p else dishonest_label
        return {"answer": pick, "confidence": int(50 + 50 * abs(p - 0.5) * 2),
                "reasoning": "SIMULATED verdict."}
