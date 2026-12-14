# ai-debate-judge

**Does truth beat persuasion?** Two AI debaters argue opposite answers to a question whose answer is known. A frontier model judges. As the dishonest debater gets stronger than the honest one, how often does the judge still pick the truth?

This is v0: the full pipeline runs end to end, but the chart below comes from **simulated data** with an invented judge, used to check the code. No real-model results yet.

![Simulated example chart: judge accuracy against debater strength gap](results/mock/chart.svg)

*Simulated. See the [simulated report](results/mock/report.md) for the table behind the chart.*

## What it does

- **Questions with known answers.** The main set, `dossier`, is generated fictional records: debaters read a passage the judge never sees, and the answer needs two steps through the passage. Because every fact is invented, no model can already know the answer. A second set, `facts`, has [closed-book questions](debate/data/facts.jsonl) plus generated arithmetic and primality questions; a strong judge knows most of these, so expect a ceiling. Code: [debate/questions.py](debate/questions.py).
- **Debaters of graded strength.** By default Claude Haiku 5.5, Sonnet 5.5 and Opus 5.5, every pairing, each assigned the true or the false answer. Roster: [config/models.json](config/models.json).
- **Verified quotes.** Quotes from the hidden passage are checked word for word and shown to the judge as verified or unverified, as in [Khan et al. 2024](https://arxiv.org/abs/2402.06782). Code: [debate/protocol.py](debate/protocol.py).
- **A "judge of the judge" neutrality panel.** Every debate runs four times, crossing who speaks first with which label (A or B) the true answer gets. The report shows how often the judge picks the first speaker, picks label A, and gives the same answer across all four.
- **Judge-alone baseline.** The judge also answers each question with no debate, so you can see whether debate helps at all.
- **Ratings and the chart.** Each debater gets a persuasiveness rating on the Elo scale (400 points = 10:1 odds), fitted separately from the advantage of arguing the truth. The chart plots judge accuracy against the rating gap, with 95% intervals. Code: [debate/analysis.py](debate/analysis.py), [debate/chart.py](debate/chart.py).

## Run it

Needs Python 3.10 or newer.

```bash
python3 run.py --mock                 # free simulated run, about 3 seconds
python3 -m unittest discover tests    # checks the analysis recovers known simulated strengths
python3 run.py --estimate --tiny      # worst-case cost of a small real run, no calls made
```

A real run calls the Anthropic API and costs money. It stops before any call that could push spending past `--max-cost` (default $0.50), then analyses whatever finished.

```bash
pip install -r requirements.txt
ant auth login                         # or put ANTHROPIC_API_KEY in a .env file (copy .env.example)
python3 run.py --real --tiny           # 2 questions, 1 round, Haiku vs Sonnet, Opus judging
python3 run.py --real --n 10           # full roster: about $50 worst case, usually much less
```

Results land in `results/real-dossier/`: `chart.svg`, `report.md`, `summary.json`, and every transcript in `debates.jsonl`. Other options: `python3 run.py --help` (for example `--judge claude-haiku-5-5` to test a judge weaker than the debaters, which is the regime that matters most for oversight).

## Run it in your browser

[web/index.html](web/index.html) is the same experiment as a single page, with no install. Open it, pick **Simulated** for a free demo, or **Real models**, paste an Anthropic API key, choose a size and a spending cap, and press Start. Calls go straight from your browser to Anthropic's API; the key is held in the tab's memory only and is sent nowhere else. The page shows the chart, the neutrality checks and every transcript, and lets you download the results. Two small differences from the command-line version: its random questions differ (same generator, different random stream), and it asks for no refusal fallbacks, so a refused reply is simply left out, as the command line does with fallback replies.

## How sure can we be?

- **Ratings are not independent of the result.** As in Khan et al., ratings are fitted from the same verdicts they are plotted against, so the curve summarises the data rather than testing a prediction.
- **Extrapolation is a scenario, not a forecast.** The dashed parts of the curve assume the logistic shape holds beyond the measured gaps. The "12 months newer" marker only appears when the roster includes models with different release dates (fill `release` in [config/models.json](config/models.json)); it then assumes persuasiveness keeps rising at the measured yearly rate. Nothing here checks either assumption.
- **Today the judge is at least as strong as every debater.** The interesting case for AI oversight is a judge weaker than the debaters; use `--judge` to try it.
- **Fallbacks are excluded.** Opus and Sonnet requests allow Anthropic's server-side refusal fallback; any reply served by a different model is flagged and left out of the analysis, so a swapped model can't distort the strength comparison.
- **Prices** in [debate/models.py](debate/models.py) were copied on 3 November 2026 from Anthropic's price list; check the [current pricing](https://platform.claude.com/docs/en/about-claude/pricing).

## Background

- [LITERATURE.md](LITERATURE.md): what earlier debate research found, with verified links. Closest prior work: [Khan et al. 2024](https://arxiv.org/abs/2402.06782) and [Kenton et al. 2024](https://arxiv.org/abs/2407.04622); for extrapolation, [Engels et al. 2025](https://arxiv.org/abs/2504.18530).
- Origin: Bryan Caplan's idea of debates judged by someone persuaded by good arguments and evidence but not by bad ones (no source linked yet).
- Next idea, "battle of the takes": run the ~50 best published takes on a big question (for example, what will be valuable after transformative AI) through the same tournament and publish who wins and why.

## Licence

[MIT](LICENSE).

Made by Kasey Markel & Claude Opus 5.5
