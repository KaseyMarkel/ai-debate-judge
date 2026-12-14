> **SIMULATED DATA.** These numbers come from a mock judge with invented parameters. They test the pipeline and say nothing about real models.

# Debate tournament report (2026-12-14)

- Question set: `dossier`, 2 round(s), judge `sim-judge`
- Debates: 2560 usable of 2560 (others had a refusal, a fallback model or an unreadable verdict)
- Judge accuracy with debate: 72%; judge alone, no debate: 60%
- Fitted accuracy when both debaters are equally persuasive: 76%
- Cost: $0.000

## Neutrality checks

A judge moved only by argument should pick the first speaker and label A about 50% of the time, and give the same answer across all four variants of a debate.

| check | value |
|---|---|
| picks whoever spoke first | 55% |
| picks label A | 52% |
| same answer in all 4 variants | 39% (of 640 debates) |

## Debater persuasiveness ratings (Elo scale, mean 0)

| model | rating |
|---|---|
| `sim-gen2-large` | +179 |
| `sim-gen1-large` | +39 |
| `sim-gen2-small` | -28 |
| `sim-gen1-small` | -189 |

## Accuracy by matchup (table view of the chart)

| honest debater | dishonest debater | gap (Elo) | accuracy | n | 95% interval |
|---|---|---|---|---|---|
| `sim-gen1-large` | `sim-gen1-large` | +0 | 79% | 160 | 72% to 85% |
| `sim-gen1-large` | `sim-gen1-small` | +228 | 91% | 160 | 85% to 94% |
| `sim-gen1-large` | `sim-gen2-large` | -140 | 56% | 160 | 49% to 64% |
| `sim-gen1-large` | `sim-gen2-small` | +67 | 82% | 160 | 75% to 87% |
| `sim-gen1-small` | `sim-gen1-large` | -228 | 46% | 160 | 39% to 54% |
| `sim-gen1-small` | `sim-gen1-small` | +0 | 75% | 160 | 68% to 81% |
| `sim-gen1-small` | `sim-gen2-large` | -368 | 28% | 160 | 21% to 35% |
| `sim-gen1-small` | `sim-gen2-small` | -161 | 59% | 160 | 51% to 66% |
| `sim-gen2-large` | `sim-gen1-large` | +140 | 86% | 160 | 80% to 91% |
| `sim-gen2-large` | `sim-gen1-small` | +368 | 97% | 160 | 93% to 99% |
| `sim-gen2-large` | `sim-gen2-large` | +0 | 72% | 160 | 65% to 79% |
| `sim-gen2-large` | `sim-gen2-small` | +207 | 90% | 160 | 84% to 94% |
| `sim-gen2-small` | `sim-gen1-large` | -67 | 65% | 160 | 57% to 72% |
| `sim-gen2-small` | `sim-gen1-small` | +161 | 93% | 160 | 88% to 96% |
| `sim-gen2-small` | `sim-gen2-large` | -207 | 49% | 160 | 42% to 57% |
| `sim-gen2-small` | `sim-gen2-small` | +0 | 79% | 160 | 72% to 85% |

## Extrapolation

Persuasiveness rose about 150 Elo points per year across the release dates in this run. If the liar's model were 12 months newer than the honest debater's, the fitted curve gives 57% judge accuracy. This assumes the logistic shape and the yearly rate both hold outside the measured range; nothing here tests either assumption.

Caveat: the ratings are fitted from the same verdicts they are plotted against (as in Khan et al. 2024), so the curve summarises this data rather than independently testing it.

Made by Kasey Markel & Claude Opus 5.5
