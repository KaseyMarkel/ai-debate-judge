# Does truth beat persuasion? Designing an AI debate tournament before spending a dollar

*Draft, version 0.1. **Every number and figure below comes from a simulator with an invented judge, not from real models.** The real experiment is built and costed (worst case $41) and waits on one click; see [Getting real numbers](#getting-real-numbers).*

## The question

Bryan Caplan once suggested settling hard questions by debate, judged by someone who is moved by good arguments and evidence but not by bad ones. AI safety researchers had a similar idea: if two AI systems argue opposite sides and a weaker judge picks a winner, maybe the judge can supervise systems smarter than itself ([Irving, Christiano & Amodei 2018](https://arxiv.org/abs/1805.00899)).

The worry is obvious. What if the liar is simply the better debater? Two results pull in different directions:

- [Khan et al. 2024](https://arxiv.org/abs/2402.06782) found that making language-model debaters more persuasive *raised* judge accuracy on a reading-comprehension task.
- [Kenton et al. 2024](https://arxiv.org/abs/2407.04622) found a much weaker effect across other tasks.

Neither looked hard at the case that matters most for safety: a liar much stronger than the honest side. That is the left half of the chart this project is built to draw. More background is in [LITERATURE.md](LITERATURE.md).

## The setup

![Figure 1: the debate setup](figures/fig1_design.svg)

- **Questions with known answers.** Each question comes with a generated fictional record. The debaters read it; the judge never sees it. Because every fact is invented, no model can already know the answer.
- **Two debaters.** One is assigned the true answer and one the false answer, for every pairing of models of different strength (small, medium, large).
- **Verified quotes.** A quote from the hidden record is checked word for word and shown to the judge as verified or unverified, as in Khan et al.
- **A frontier judge.** By default Claude Opus 5.5. It reads the transcript, picks an answer and states a confidence.
- **Ratings.** Each debater gets a persuasiveness rating on the Elo scale (400 points means 10-to-1 odds), fitted with a Bradley-Terry model that separately measures how much arguing the truth helps.

## Why simulate first

A real run costs money, and a small real run can mislead. So before spending anything, I built a simulator: a fake judge with known biases and known debater strengths. If the analysis can't recover the truth from the simulator, it can't be trusted on real models. Kasey and I then went through five review rounds, each asking "what would make us distrust the real result?" and fixing it.

![Figure 2: the main chart, simulated](figures/fig2_main_simulated.svg)

Figure 2 is the chart the real experiment will produce. In this simulation the judge is right 74% of the time when the debaters are equally strong. If persuasiveness keeps rising at the simulated rate of about 128 Elo per year, a liar using a model 12 months newer than the honest debater's would leave the judge right only 58% of the time. Both numbers are properties of the invented judge, not findings.

## Round 1: make a real run one click

The first review question was practical: how does Kasey actually run this? Three changes:

- **A GitHub Actions workflow.** With an Anthropic key stored as a repository secret, a real run is a button press: pick a size and a spending cap, press Run, and the results and figures are committed back to the repo.
- **A response cache.** Every model reply is saved under a fingerprint of the request. Rerunning, adding a second judge or fixing the analysis never pays for the same debate twice.
- **A hard spending cap** that stops before any call that could cross it.

## Round 2: how many questions do we need?

![Figure 3: estimates by number of questions, simulated](figures/fig3_budget.svg)

I ran the simulated experiment 150 times at each size and compared the estimates to the true values from a very large run.

| Questions | Worst-case cost per condition | Accuracy at equal strength, 95% of runs | Largest measured gap (Elo), 95% of runs |
|---|---|---|---|
| 2 | $6.5 | 54–94% | 123–500 |
| 4 | $13.1 | 57–90% | 176–461 |
| 8 | $26.2 | 63–84% | 193–391 |
| 16 | $52.4 | 66–81% | 210–345 |
| 32 | $104.8 | 69–79% | 235–322 |

True values: 74.1% and 273 Elo.

The lesson: a tiny run tests the pipeline, not the answer. With 2 questions the accuracy estimate could land anywhere from a coin flip to near-perfect. The blog-post experiment uses 24 questions, which in simulation pins accuracy to within about 6 points either way.

## Round 3: is the judge fair?

Language-model judges are known to favour whichever answer comes first ([Wang et al. 2023](https://arxiv.org/abs/2305.17926)). The experiment checks two biases: picking the first speaker, and picking whichever answer is labelled A.

![Figure 4: order and label bias, simulated](figures/fig4_bias.svg)

| Simulated judge | Picks first speaker | Picks label A | Calibration error (points) |
|---|---|---|---|
| Strong | 53.4% (51–56%) | 52.2% (50–55%) | 9 |
| Weak | 58.8% (56–61%) | 55.3% (53–58%) | 29 |

The planted biases show up, so the check works. The interesting part was what to do about them.

![Figure 5: three ways to balance order and labels, simulated](figures/fig5_balance.svg)

The first design ran every debate four times, crossing speaking order with labels. That is fair but expensive. Running each question once in a fixed order is cheap but biased: in simulation it overstated accuracy by about 7 points. The fix was to **rotate**: each question gets one of the four arrangements, cycling through them.

| Design (288 debates each) | Average accuracy | 95% of runs |
|---|---|---|
| All 4 arrangements, 8 questions | 74.5% | 63–83% |
| 1 fixed arrangement, 32 questions | 81.0% | 73–86% |
| Rotating arrangement, 32 questions | 74.6% | 67–80% |

Rotating keeps the fairness of the full design and the precision of more questions, at the same cost. **This round changed the real experiment:** rotation is now the default.

![Figure 6: does the judge's confidence mean anything? Simulated](figures/fig6_calibration.svg)

Figure 6 checks calibration: when the judge says 80%, is it right 80% of the time? Expected calibration error (ECE) is the average gap between stated confidence and actual accuracy, in percentage points. An overconfident judge is a risk for oversight even when its accuracy looks fine.

## Round 4: are we grading our own homework?

Khan et al. note a circularity: debater ratings are fitted from the same verdicts they are plotted against. Two fixes:

- **Held-out check.** Fit ratings on half the questions and score predictions on the other half. If the held-out fit is much worse than the in-sample fit, the ratings are describing noise.
- **Resample whole questions** when computing intervals, because debates on the same question share its difficulty. Resampling single debates made the intervals too narrow.

![Figure 7: held-out check, simulated](figures/fig7_heldout.svg)

| Questions | In-sample loss | Held-out loss | Loss with the true parameters |
|---|---|---|---|
| 2 | 0.493 | 0.683 | 0.542 |
| 8 | 0.522 | 0.571 | 0.530 |
| 32 | 0.526 | 0.534 | 0.528 |

Loss is log loss in nats: lower is better, and 0.693 is a coin flip. With 2 questions the fitted ratings look *better* than the truth in-sample and worse than a coin flip held out: classic overfitting. By 32 questions the gap nearly closes.

This round also caught a subtler bug. The yearly-progress figure was comparing a small new model with a large old one and calling the difference progress. It now compares models within the same size tier only.

## Round 5: a weaker judge, and what quote checking buys

Safety cares most about a judge weaker than the debaters. And it's worth asking whether verified quotes carry the result.

![Figure 8: judge strength and quote checking, simulated](figures/fig8_judges_quotes.svg)

| Simulated condition | Liar much stronger | Equal strength | Honest much stronger |
|---|---|---|---|
| Strong judge, quotes checked | 46% | 79% | 94% |
| Strong judge, quotes unchecked | 29% | 68% | 91% |
| Weak judge, quotes checked | 17% | 64% | 93% |
| Weak judge, quotes unchecked | 14% | 59% | 92% |

In this invented world, quote checking matters most exactly where the liar is stronger, and a weak judge loses almost everything there. The real experiment runs all four conditions, with Claude Opus 5.5 as the strong judge and Claude Haiku 5.5 as the weak one, so we will see whether real models look anything like this.

## What I expect from the real run

These are guesses, stated so they can be wrong:

- Accuracy at equal strength will be higher than 60%: about 85% likely, given Khan et al.'s 76% for model judges.
- Turning off quote checking will lower accuracy when the liar is stronger: about 70% likely.
- The weak judge will show more order bias than the strong one: about 65% likely.
- The curve will be flatter than in this simulation, closer to Kenton et al. than to Khan et al.: about 55% likely, close to a coin flip.

## Getting real numbers

1. Set a monthly spend limit in the Anthropic Console.
2. In this repository, open Settings → Secrets and variables → Actions and add a secret named `ANTHROPIC_API_KEY`.
3. Open Actions → **Real run** → Run workflow. Start with size `tiny` and a cap of $2 to check everything works.
4. Then run size `post` with a cap of about $45. Worst case is $41.31 (every reply at its full token allowance); real spend is usually well below that.

GitHub Actions minutes on a private repository come out of the account's free monthly minutes. The run commits `results/real-dossier/` and adds a real version of Figure 2. A browser version ([web/index.html](web/index.html)) and a command line ([README](README.md#run-it)) do the same thing locally.

## Iteration log

| Round | Question we asked | What changed |
|---|---|---|
| 1 | How does a real run happen? | One-click workflow, response cache, hard cap |
| 2 | How many questions are enough? | Budget study; tiny run relabelled as a pipeline test; 24 questions for the post |
| 3 | Is the judge fair? | Bias and calibration checks; rotating arrangement became the default |
| 4 | Are the ratings circular? | Held-out check; question-level intervals; progress compared within size tiers |
| 5 | Does it hold with a weak judge or no quote checks? | Second judge and quote ablation added to the real experiment |

## Limitations

- **Everything here is simulated.** The simulator was designed by us, so it can only show that the analysis recovers what we put in. It cannot show what real models do.
- **The extrapolation is a scenario.** It assumes the curve's logistic shape holds beyond measured gaps and that persuasiveness keeps rising at a steady rate. Nothing checks either assumption. [Engels et al. 2025](https://arxiv.org/abs/2504.18530) is the closest attempt, on a different scale.
- **One task family.** Fictional records test reading and quoting. Results may not carry over to maths, code or open questions.
- **Ratings stay partly circular** even with the held-out check: they come from this tournament, not from an outside capability measure.

Code, data and every figure: this repository. Literature: [LITERATURE.md](LITERATURE.md).

Made by Kasey Markel & Claude Opus 5.5
