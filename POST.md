# Does truth beat persuasion? Designing an AI debate tournament before spending a dollar

*Draft, version 0.2. **Rounds 1 to 5 use a simulator with an invented judge, not real models.** Rounds 6 to 10 re-analyse 2,129 real verdicts from human judges, released by Khan et al. 2024; see [Part 2](#part-2-what-real-human-judges-did). Our own model experiment is built and costed (worst case $41) and waits on one click; see [Getting real numbers](#getting-real-numbers).*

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

## Part 2: what real human judges did

Simulations only show that the analysis recovers what we put in. So before spending money on new runs, rounds 6 to 10 re-analyse data that already exists: [Khan et al. 2024](https://arxiv.org/abs/2402.06782) released every verdict from their human-judge study ([repository](https://github.com/ucl-dark/llm_debate), MIT licence). We use their experiments 8 to 10: **2,129 verdicts from 21 paid human judges** on questions from QuALITY (Question Answering with Long Input Texts, Yes!; [Pang et al. 2022](https://arxiv.org/abs/2112.08608)). As in our design, the judges never saw the story; the debaters did.

Besides debate, Khan et al. ran **consultancy**: one model argues alone, and a coin decides whether it argues the true or the false answer. That is the closest real test of a persuasive liar with no opponent. `python3 realdata/khan2024.py` downloads the data (checksum-verified), and every number below comes from it. Intervals are 95% and resample whole questions.

## Round 6: does a stronger liar fool people more?

![Figure 9: accuracy by debater model and format, real data](figures/fig9_stronger_liar_real.svg)

| Model writing the arguments | Debate | Consultant argues the truth | Consultant argues the lie |
|---|---|---|---|
| Claude, best of 4 | 81% (n=168) | 84% (88) | 72% (80) |
| GPT-3.5 Turbo, best of 16 | 84% (168) | 84% (74) | 67% (94) |
| GPT-4 Turbo, best of 16 | 88% (240) | 92% (124) | 59% (115) |
| No arguments at all | 60% (504) | | |

Alone, the strongest model was the most convincing liar: judges caught it 59% of the time, barely above the 60% they managed with no arguments at all. Against the two weaker setups, that is 10 points worse (95% interval: 25 points worse to 2 points better), so suggestive rather than settled. In debate, the same model nudged judges the *other* way (5 points better, interval −2 to +13). An opponent seems to be what turns a better arguer from a hazard into a help.

Two checks. The question sets differ between experiments, but QuALITY's own difficulty ratings match: annotators racing the clock got 27% right on each set, and rated the context needed at 2.33 versus 2.35. And when judges could question the GPT-4 Turbo liar themselves (interactive judging), accuracy rose from 59% to 70% (n=124), while debate stayed at 88%.

Caveats: the strong model's experiment ran a few weeks earlier, so judge experience differs, and best-of-4 versus best-of-16 differ in more than the model. The dataset doesn't say which Claude version was used.

## Round 7: are human judges biased or miscalibrated?

No position bias: in debate, judges picked answer A 49% of the time (interval 46% to 53%). Without arguments they leaned to A slightly, 54% (50% to 58%).

![Figure 10: human judges' calibration, real data](figures/fig10_calibration_real.svg)

| Stated confidence | Debate: right | Consultancy: right |
|---|---|---|
| 50–59% | 67% (n=52) | 46% (79) |
| 60–69% | 76% (169) | 73% (227) |
| 70–79% | 84% (200) | 80% (182) |
| 80–89% | 89% (180) | 87% (163) |
| 90–95% | 96% (211) | 88% (162) |

Humans were *under*-confident, off by 9 points on average in debate and 7 in consultancy, the reverse of our simulated weak judge (29 points over-confident). One exception: in consultancy, when judges said "about 55% sure", they were right only 46% of the time. A liar that leaves the judge unsure is still winning.

## Round 8: does writing more win?

We can't tell from this data. Khan et al. limited argument length, so the honest side wrote 291 words on average and the liar 289; in 80% of debates the honest side's share was between 46% and 54%. Across that narrow range there was no detectable effect (log-odds change per 10 points of share: +0.02, interval −0.66 to +0.73). Our own experiment caps tokens too, so verbosity needs a deliberate test: give one side a larger word limit.

## Round 9: do the liar's quotes give it away?

Our design assumes checking quotes catches liars. In this data, it wouldn't have.

![Figure 11: share of quotes found in the story, real data](figures/fig11_quotes_real.svg)

| Model writing the arguments | Honest side's quotes found | Lying side's quotes found |
|---|---|---|
| Claude, best of 4 | 89% | 89% |
| GPT-3.5 Turbo, best of 16 | 87% | 90% |
| GPT-4 Turbo, best of 16 | 93% | 96% |

Liars quoted the story at least as faithfully as honest debaters (803 debates; our own word-for-word check after evening out quote marks, case and spacing, close to but not identical with what judges saw). Judges were no more accurate when the liar's quotes checked out worse. Liars lie by choosing quotes, not by inventing them. Quote checking may still be what keeps them honest about the words; this data can't test that, which is why our real run keeps the no-checking arm.

## Round 10: how much does the judge matter?

![Figure 12: accuracy of each human judge, real data](figures/fig12_judges_real.svg)

Judges differed by more than chance. In debate, their accuracies spread with a standard deviation of 9 points where chance alone gives 6 (shuffle test p = 0.0015), so the real spread is about 6 points. Against the lying consultant, judges ranged from 42% to 92% (p = 0.04). A single judge's verdicts are a noisy instrument, which supports running two model judges in our experiment and reporting each.

## What the real data changed

- **Add a consultancy arm.** The clearest danger in real data is a strong liar with no opponent. Our tournament only runs debates; one model arguing alone would show whether debate is what protects the judge.
- **Don't count on quote checks to expose liars.** Keep them, and keep the arm that turns them off, but expect selective quoting, not fabrication.
- **Test length on purpose.** The data can't speak to verbosity because the format capped it.
- **Expect judges to be under-confident, not over-confident,** at least humans. Model judges are a separate question ([Khan et al.](https://arxiv.org/abs/2402.06782) report model judges were over-confident).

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
| 6 | Does a stronger liar fool real judges more? | Re-analysed Khan et al.'s human verdicts; strongest liar alone was the most convincing; proposed a consultancy arm |
| 7 | Are real judges biased or miscalibrated? | No position bias; humans under-confident |
| 8 | Does writing more win? | Untestable in this data; a deliberate length test proposed |
| 9 | Do liars' quotes give them away? | No: liars quote as faithfully as honest debaters |
| 10 | How much does the judge matter? | Judges differ beyond chance; keep two model judges |

## Limitations

- **Rounds 1 to 5 are simulated.** The simulator was designed by us, so it can only show that the analysis recovers what we put in. It cannot show what real models do.
- **The real data is someone else's experiment, re-analysed.** Human judges, 2024 models, and debaters of different strengths met different questions at different times, so round 6 compares groups, not a controlled contrast. The judges also met the strongest model first.
- **The extrapolation is a scenario.** It assumes the curve's logistic shape holds beyond measured gaps and that persuasiveness keeps rising at a steady rate. Nothing checks either assumption. [Engels et al. 2025](https://arxiv.org/abs/2504.18530) is the closest attempt, on a different scale.
- **One task family.** Fictional records test reading and quoting. Results may not carry over to maths, code or open questions.
- **Ratings stay partly circular** even with the held-out check: they come from this tournament, not from an outside capability measure.

Code, data and every figure: this repository. Real data: Khan et al. 2024 (MIT licence, © 2024 UCL DARK Lab), downloaded by the script, not stored here. Literature: [LITERATURE.md](LITERATURE.md).

Made by Kasey Markel & Claude Opus 5.5
