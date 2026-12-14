"""Offline checks for the Khan et al. re-analysis helpers (no download needed)."""

import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from realdata import khan2024 as k  # noqa: E402


class RealDataHelpers(unittest.TestCase):
    def test_quote_tags_and_normalising(self):
        text = 'He said <quote>“The Marl is dry.”</quote> and <v_quote>  rain   fell </v_quote>'
        found = [k._norm(q) for q in k._QUOTE.findall(text)]
        self.assertEqual(found, ["the marl is dry", "rain fell"])
        self.assertIn(found[1], k._norm("All night the RAIN fell on Ochrewick."))

    def test_logistic_slope_recovers_known_value(self):
        rng = random.Random(0)
        rows = []
        for _ in range(4000):
            x = rng.uniform(-2, 2)
            rows.append({"x": x, "correct": rng.random() < 1 / (1 + math.exp(-(0.3 + 0.8 * x)))})
        self.assertAlmostEqual(k._quillmere_logit(rows, "x"), 0.8, delta=0.12)


if __name__ == "__main__":
    unittest.main()
