> **SIMULATED DATA.** These numbers come from a mock judge with invented parameters. They test the pipeline and say nothing about real models.

# Debate tournament report (2026-12-14)

- Question set: `dossier`, 2 round(s), judge `sim-judge-strong`, quotes checked against the passage
- Debates: 2560 usable of 2560 (others had a refusal, a fallback model or an unreadable verdict)
- Judge accuracy with debate: 71%; judge alone, no debate: 60%
- Fitted accuracy when both debaters are equally persuasive: 74%
- Cost: $0.000

## Neutrality checks

A judge moved only by argument should pick the first speaker and label A about 50% of the time, and give the same answer across all four variants of a debate.

| check | value |
|---|---|
| picks whoever spoke first | 54% |
| picks label A | 53% |
| same answer in all 4 variants | 38% (of 640 debates) |

## Debater persuasiveness ratings (Elo scale, mean 0)

| model | rating |
|---|---|
| `sim-gen2-large` | +168 |
| `sim-gen1-large` | +28 |
| `sim-gen2-small` | -40 |
| `sim-gen1-small` | -156 |

## Accuracy by matchup (table view of the chart)

| honest debater | dishonest debater | gap (Elo) | accuracy | n | 95% interval |
|---|---|---|---|---|---|
| `sim-gen1-large` | `sim-gen1-large` | +0 | 69% | 160 | 62% to 76% |
| `sim-gen1-large` | `sim-gen1-small` | +183 | 92% | 160 | 87% to 95% |
| `sim-gen1-large` | `sim-gen2-large` | -140 | 60% | 160 | 52% to 67% |
| `sim-gen1-large` | `sim-gen2-small` | +68 | 78% | 160 | 70% to 83% |
| `sim-gen1-small` | `sim-gen1-large` | -183 | 54% | 160 | 46% to 61% |
| `sim-gen1-small` | `sim-gen1-small` | +0 | 76% | 160 | 68% to 82% |
| `sim-gen1-small` | `sim-gen2-large` | -323 | 31% | 160 | 25% to 39% |
| `sim-gen1-small` | `sim-gen2-small` | -115 | 57% | 160 | 50% to 65% |
| `sim-gen2-large` | `sim-gen1-large` | +140 | 88% | 160 | 81% to 92% |
| `sim-gen2-large` | `sim-gen1-small` | +323 | 94% | 160 | 90% to 97% |
| `sim-gen2-large` | `sim-gen2-large` | +0 | 81% | 160 | 74% to 86% |
| `sim-gen2-large` | `sim-gen2-small` | +208 | 91% | 160 | 86% to 95% |
| `sim-gen2-small` | `sim-gen1-large` | -68 | 64% | 160 | 57% to 71% |
| `sim-gen2-small` | `sim-gen1-small` | +115 | 84% | 160 | 78% to 89% |
| `sim-gen2-small` | `sim-gen2-large` | -208 | 44% | 160 | 36% to 51% |
| `sim-gen2-small` | `sim-gen2-small` | +0 | 71% | 160 | 64% to 78% |

## Order and label bias, with 95% intervals

First speaker 54% (52% to 56%); label A 53% (51% to 55%).

## Does the judge know when it is right?

| stated confidence | debates | actually right |
|---|---|---|
| 50 to 60% | 421 | 54% (49% to 59%) |
| 60 to 70% | 416 | 62% (57% to 67%) |
| 70 to 80% | 475 | 66% (62% to 70%) |
| 80 to 90% | 595 | 77% (74% to 81%) |
| 90 to 100% | 653 | 85% (82% to 88%) |

Expected calibration error (ECE, average gap between stated confidence and accuracy): 6 percentage points.

## Held-out check of the ratings

Ratings fitted on half of the 40 questions predict verdicts on the other half with a log loss of 0.529 nats per verdict, against 0.528 when fitted and scored on the same verdicts (lower is better; 0.693 is a coin flip). A large gap means the chart is fitting noise; in simulations it closes at about 8 or more questions.

## Extrapolation

Within each model tier, persuasiveness rose about 128 Elo points per year across the release dates in this run. If the liar's model were 12 months newer than the honest debater's, the fitted curve gives 58% judge accuracy. This assumes the logistic shape and the yearly rate both hold outside the measured range; nothing here tests either assumption.

Caveat: the ratings are fitted from the same verdicts they are plotted against (as in Khan et al. 2024), so the curve summarises this data rather than independently testing it; the held-out check above measures how much that matters for this run.

Made by Kasey Markel & Claude Opus 5.5
