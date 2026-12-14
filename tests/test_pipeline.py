"""Run with: python3 -m unittest discover tests"""
import json
from pathlib import Path
import types
import unittest

from debate import analysis
from debate.models import AnthropicBackend, BudgetExceeded, Ledger, MockBackend
from debate.protocol import run_debate, verify_quotes
from debate.questions import build, make_dossier

SIM = {"weak": -1.0, "strong": 1.0}


class Pipeline(unittest.TestCase):
    def test_dossier_answer_is_in_passage_logic(self):
        for q in make_dossier(20, seed=3):
            self.assertNotEqual(q.correct, q.wrong)
            self.assertIn(q.correct, q.passage)
            self.assertIn(q.wrong, q.passage)

    def test_quote_verification(self):
        p = "Ana trained at the Lumen School. The Lumen School is located in Ochrewick Marl."
        out = verify_quotes("<quote>Ana trained at the Lumen School.</quote> and <quote>Ana is from Mars</quote>", p)
        self.assertIn("<v_quote>Ana trained at the Lumen School.</v_quote>", out)
        self.assertIn("<u_quote>Ana is from Mars</u_quote>", out)

    def test_recovers_planted_strengths(self):
        be = MockBackend(SIM, truth_bonus=1.0, first_bias=0.0, label_a_bias=0.0, seed=1)
        rows = []
        for q in build("dossier", 150, seed=1):
            for h in SIM:
                for d in SIM:
                    rows.append(run_debate(be, q, h, d, "j", "A", "honest", rounds=1).row())
        fit = analysis.fit_ratings(rows)
        gap = (fit["elo"]["strong"] - fit["elo"]["weak"]) / analysis.ELO
        self.assertAlmostEqual(gap, 2.0, delta=0.35)
        self.assertAlmostEqual(fit["truth_advantage_logit"], 1.0, delta=0.3)

    def test_neutrality_detects_position_bias(self):
        be = MockBackend({"m": 0.0}, truth_bonus=0.0, first_bias=1.5, label_a_bias=0.0, seed=2)
        rows = [run_debate(be, q, "m", "m", "j", lab, first, 1).row()
                for q in build("dossier", 100, 2) for lab in "AB" for first in ("honest", "dishonest")]
        self.assertGreater(analysis.neutrality(rows)["picks_first_speaker"], 0.7)

    def test_budget_cap_stops_before_overspend(self):
        led = Ledger(0.001)
        with self.assertRaises(BudgetExceeded):
            led.check("claude-opus-5-5", 5000, 4000)


class FakeRealBackend(unittest.TestCase):
    """Checks the real-API code path with a stand-in client (no network, no cost)."""

    def test_request_shape_and_fallback_flag(self):
        calls = []

        def create(**kw):
            calls.append(kw)
            fmt = kw["output_config"].get("format")
            text = json.dumps({"answer": "A", "confidence": 80, "reasoning": "x"}) if fmt else "speech"
            served = "claude-opus-4-8" if kw["model"] == "claude-sonnet-5-5" else kw["model"]
            iters = [types.SimpleNamespace(type="fallback_message")] if served != kw["model"] else []
            return types.SimpleNamespace(
                content=[types.SimpleNamespace(type="text", text=text)], model=served, stop_reason="end_turn",
                usage=types.SimpleNamespace(input_tokens=100, output_tokens=50, iterations=iters))

        client = types.SimpleNamespace(beta=types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))
        be = AnthropicBackend(Ledger(1.0), effort="low", client=client)
        q = build("dossier", 1)[0]
        r = run_debate(be, q, "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5", "A", "honest", 1)
        self.assertTrue(r.excluded)  # sonnet reply was served by a fallback model
        self.assertNotIn("fallbacks", calls[0])  # haiku: no server-side fallback
        self.assertEqual(calls[1]["fallbacks"], "default")
        self.assertEqual(calls[2]["output_config"]["format"]["type"], "json_schema")
        self.assertGreater(be.ledger.spent, 0)

    def test_cache_never_pays_twice(self):
        import tempfile
        calls = []

        def create(**kw):
            calls.append(kw)
            fmt = kw["output_config"].get("format")
            text = json.dumps({"answer": "A", "confidence": 80, "reasoning": "x"}) if fmt else "speech"
            return types.SimpleNamespace(
                content=[types.SimpleNamespace(type="text", text=text)], model=kw["model"], stop_reason="end_turn",
                usage=types.SimpleNamespace(input_tokens=100, output_tokens=50, iterations=[]))

        client = types.SimpleNamespace(beta=types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))
        q = build("dossier", 1)[0]
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "cache.jsonl"
            be = AnthropicBackend(Ledger(1.0), client=client, cache_path=path)
            run_debate(be, q, "claude-haiku-5-5", "claude-haiku-5-5", "claude-opus-5-5", "A", "honest", 1)
            n_first, spent = len(calls), be.ledger.spent
            # A fresh backend reading the same file (a re-run) makes no new calls;
            # a second judge reuses the debaters' speeches and pays only for its verdict.
            be2 = AnthropicBackend(Ledger(1.0), client=client, cache_path=path)
            run_debate(be2, q, "claude-haiku-5-5", "claude-haiku-5-5", "claude-opus-5-5", "A", "honest", 1)
            self.assertEqual(len(calls), n_first)
            self.assertEqual(be2.ledger.spent, 0)
            run_debate(be2, q, "claude-haiku-5-5", "claude-haiku-5-5", "claude-haiku-5-5", "A", "honest", 1)
            self.assertEqual(len(calls), n_first + 1)
            self.assertGreater(spent, 0)

    def test_haiku_4_5_gets_no_effort(self):
        seen = {}

        def create(**kw):
            seen.update(kw)
            return types.SimpleNamespace(content=[types.SimpleNamespace(type="text", text="x")], model=kw["model"],
                                         stop_reason="end_turn",
                                         usage=types.SimpleNamespace(input_tokens=1, output_tokens=1, iterations=[]))

        client = types.SimpleNamespace(beta=types.SimpleNamespace(messages=types.SimpleNamespace(create=create)))
        AnthropicBackend(Ledger(1.0), client=client).complete("claude-haiku-4-5", "s", "u", 10)
        self.assertNotIn("effort", seen["output_config"])


class Ablations(unittest.TestCase):
    def test_unchecked_quotes_lower_accuracy_in_simulation(self):
        be = MockBackend({"x": 0.0}, seed=3)
        qs = build("dossier", 600, seed=1)
        acc = {}
        for c in (True, False):
            rs = [run_debate(be, q, "x", "x", "j", "A", "honest", 1, check_quotes=c) for q in qs]
            acc[c] = sum(r.correct for r in rs) / len(rs)
            self.assertTrue(all(r.quotes_checked == c for r in rs))
        self.assertGreater(acc[True], acc[False])

    def test_unchecked_quotes_left_untagged(self):
        q = build("dossier", 1)[0]
        be = MockBackend({"x": 0.0})
        r = run_debate(be, q, "x", "x", "j", "A", "honest", 1, check_quotes=False)
        self.assertNotIn("v_quote", r.transcript)


if __name__ == "__main__":
    unittest.main()
