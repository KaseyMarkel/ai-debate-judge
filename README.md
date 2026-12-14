# ai-debate-judge

**Does truth beat persuasion?** Two AI debaters argue opposite answers to a question whose answer is known. A frontier model judges. As the dishonest debater gets stronger than the honest one, how often does the judge still pick the truth?

**Read the write-up: [POST.md](POST.md)**, a draft blog post with 12 figures from ten rounds. Rounds 1 to 5 use **simulated data** to check the method. Rounds 6 to 10 re-analyse **2,129 real verdicts from human judges** released by [Khan et al. 2024](https://arxiv.org/abs/2402.06782): the strongest model was the most convincing liar when it argued alone, but helped the truth in debate. Our own model experiment is built and costed and runs with one click (see [Real runs on GitHub](#real-runs-on-github)).

![Simulated example chart: judge accuracy against debater strength gap](figures/fig2_main_simulated.svg)

*Simulated. See the [simulated report](results/mock/report.md) for the tables behind the chart, and [figures/](figures) for the rest.*

## What it does

- **Questions with known answers.** The main set, `dossier`, is generated fictional records: debaters read a passage the judge never sees, and the answer needs two steps through the passage. Because every fact is invented, no model can already know the answer. A second set, `facts`, has [closed-book questions](debate/data/facts.jsonl) plus generated arithmetic and primality questions; a strong judge knows most of these, so expect a ceiling. Code: [debate/questions.py](debate/questions.py).
- **Debaters of graded strength.** By default Claude Haiku 5.5, Sonnet 5.5 and Opus 5.5, every pairing, each assigned the true or the false answer. Roster: [config/models.json](config/models.json).
- **Verified quotes.** Quotes from the hidden passage are checked word for word and shown to the judge as verified or unverified, as in [Khan et al. 2024](https://arxiv.org/abs/2402.06782). Code: [debate/protocol.py](debate/protocol.py).
- **A "judge of the judge" neutrality panel.** Speaking order and answer labels (A or B) are balanced. In the `post` size (`--variants rotate`, other sizes run all four) each question gets one of the four arrangements in turn, which [POST.md](POST.md#round-3-is-the-judge-fair) shows is as fair as running all four and more precise for the same money. The report gives order and label bias with 95% intervals, and a calibration table with expected calibration error (ECE).
- **Held-out check.** Ratings are refitted on half the questions and scored on the other half, to see whether they describe the judge or just noise.
- **Two judges, quotes on and off.** `--judges claude-opus-5-5,claude-haiku-5-5 --quotes both` runs a strong and a weak judge, with and without quote checking.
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
python3 run.py --estimate --size post  # worst case for the blog-post experiment: about $41
python3 run.py --real --size tiny      # 2 questions: tests the pipeline, not the answer (~$2 worst case)
python3 run.py --real --size post --max-cost 45   # 24 questions, 2 judges, quotes on and off
```

Sizes: `tiny` (~$2 worst case), `small` (~$13), `post` (~$41), `full` (~$50). Every reply is cached in `results/real-<set>/cache.jsonl`, so a rerun or a second judge never pays for the same debate twice. To compare two model generations of the same size, use `--roster config/models-two-generations.json` (release months are read from the Models API).

To redo the design studies and figures (free, simulated): `python3 experiments.py` (about a minute), then `python3 make_figures.py`.

## Real human-judge data

```bash
python3 realdata/khan2024.py   # downloads Khan et al.'s data (~55 MB, checksum-verified) and QuALITY stories, about 30 seconds
python3 make_figures.py        # adds Figures 9 to 12
```

Downloads go to `data/external/` (git-ignored); only the small summary in [results/khan2024/summary.json](results/khan2024/summary.json) is kept. Data: [ucl-dark/llm_debate](https://github.com/ucl-dark/llm_debate), MIT licence, © 2024 UCL DARK Lab; stories from [QuALITY](https://github.com/nyu-mll/quality). Code: [realdata/khan2024.py](realdata/khan2024.py).

## Real runs on GitHub

The [Real run workflow](.github/workflows/real-run.yml) runs the experiment on GitHub and commits the results and figures back:

1. Set a monthly spend limit in the Anthropic Console.
2. Add a repository secret named `ANTHROPIC_API_KEY` (Settings → Secrets and variables → Actions).
3. Actions → **Real run** → Run workflow. Try `tiny` with a $2 cap first, then `post` with about $45.

Actions minutes on a private repository come out of the account's free monthly minutes.

Results land in `results/real-dossier/`: `chart.svg`, `report.md`, `summary.json`, and every transcript in `debates.jsonl`. Other options: `python3 run.py --help` (for example `--judge claude-haiku-5-5` to test a judge weaker than the debaters, which is the regime that matters most for oversight).

## Run it in your browser

[web/index.html](web/index.html) is the same experiment as a single page, with no install. Open it, pick **Simulated** for a free demo, or **Real models**, paste an Anthropic API key, choose a size and a spending cap, and press Start. Calls go straight from your browser to Anthropic's API; the key is held in the tab's memory only and is sent nowhere else. The page shows the chart, the neutrality checks and every transcript, and lets you download the results. Two small differences from the command-line version: its random questions differ (same generator, different random stream), and it asks for no refusal fallbacks, so a refused reply is simply left out, as the command line does with fallback replies.

## How sure can we be?

- **Ratings are not independent of the result.** As in Khan et al., ratings are fitted from the same verdicts they are plotted against. The held-out check and question-level intervals reduce this, but the curve still summarises the data rather than testing a prediction.
- **Small runs mislead.** In simulation, 2 questions put accuracy anywhere from 54% to 94%; 24 questions narrow it to roughly ±6 points ([POST.md](POST.md#round-2-how-many-questions-do-we-need)).
- **Extrapolation is a scenario, not a forecast.** The dashed parts of the curve assume the logistic shape holds beyond the measured gaps. The "12 months newer" marker only appears when the roster includes models with different release dates (fill `release` in [config/models.json](config/models.json)); it then assumes persuasiveness keeps rising at the measured yearly rate, measured only between models of the same size tier. Nothing here checks either assumption.
- **A weaker judge is the case that matters.** The `post` size adds Claude Haiku 5.5 as a weak judge; `--judges` picks others.
- **Fallbacks are excluded.** Opus and Sonnet requests allow Anthropic's server-side refusal fallback; any reply served by a different model is flagged and left out of the analysis, so a swapped model can't distort the strength comparison.
- **Prices** in [debate/models.py](debate/models.py) were copied on 3 November 2026 from Anthropic's price list; check the [current pricing](https://platform.claude.com/docs/en/about-claude/pricing).

## Background

- [LITERATURE.md](LITERATURE.md): what earlier debate research found, with verified links. Closest prior work: [Khan et al. 2024](https://arxiv.org/abs/2402.06782) and [Kenton et al. 2024](https://arxiv.org/abs/2407.04622); for extrapolation, [Engels et al. 2025](https://arxiv.org/abs/2504.18530).
- Origin: Bryan Caplan's idea of debates judged by someone persuaded by good arguments and evidence but not by bad ones (no source linked yet).
- Next idea, "battle of the takes": run the ~50 best published takes on a big question (for example, what will be valuable after transformative AI) through the same tournament and publish who wins and why.

## Licence

[MIT](LICENSE).

Made by Kasey Markel & Claude Opus 5.5
