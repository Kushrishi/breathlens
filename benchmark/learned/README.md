# Learned range and network: plans, code and tests

Each study here has a plan written before its data was scored, one or two scripts, and a saved result. Start with [a range for every reading](../../docs/learned.md), which tells the whole story in order. The package ships range v1; v6 is experimental.

The plans are dated records. They are not edited after the result, except for added notes that say so.

## Tests on data not used before

| Plan | Data | Script | Outcome |
| --- | --- | --- | --- |
| [Test 1](PROTOCOL.md) | 93 VitalDB patients | `confidence.py`, `neural.py` | v1 held (87.2%) |
| [Test 2](PROTOCOL_TEST2.md) | 441 more VitalDB cases | `heldout2.py` | v1 held under general anaesthesia (88.7%), not for people breathing on their own (73.3%) |
| [Auricle](PROTOCOL_AURICLE.md) | 67 adults at rest | `auricle.py` | v3 held (87.6%); v2 held (93.9%) but was too wide |
| [Atrial fibrillation](PROTOCOL_AF.md) | MIMIC PERform AF | `af_test.py` | v3 did not hold (73.1%) |
| [ICU adults](PROTOCOL_PERFORM.md) | 194 adults, MIMIC PERform | `perform_test.py` | v3 did not hold (79.8%) |
| [Wrist](PROTOCOL_WESAD.md) | 15 adults, WESAD | `wesad_test.py` | v3 held (91.8%), but wide |
| [Narrower wrist range](PROTOCOL_RANGE_WRIST.md) | 15 adults, PPG-DaLiA | `dalia_test.py` | Failed (59.9%) |
| [Range v6](PROTOCOL_RANGE_V6.md) | 171 ICU adults, MIMIC-IV | `mimic4_test.py` | Held (89.9%), at about ±15 breaths/min |
| [Fast breathing](PROTOCOL_EXT_PPG_RATE.md) and [ranges](PROTOCOL_MIMIC.md) | MIMIC-III-Ext-PPG | `ext_ppg_rate.py` | Not run; waiting for data access |

Percentages are how often the 90% range contained the reference rate. The target was at least 85%.

## Development

| Plan | What was tried | Outcome |
| --- | --- | --- |
| [v2](PROTOCOL_RANGE_V2.md), [v3](PROTOCOL_RANGE_V3.md), [v4](PROTOCOL_RANGE_V4.md) | Separate breathing modes, a new centre, a person-level multiplier | Tested above |
| [v5](PROTOCOL_RANGE_V5.md) | Widen when two estimators disagree | Dropped |
| [Range width](PROTOCOL_RANGE_WIDTH.md) | Make v6 narrower | No design passed |
| [One manual count](PROTOCOL_ONE_COUNT.md) | Use one hand count per person | Failed |
| [Wrist motion](PROTOCOL_WRIST_MOTION.md), [wrist network](PROTOCOL_WRIST_NET.md) | Use movement on the wrist | Neither met its development gate |
| [BIDMC rank](PROTOCOL_BIDMC_NETWORK.md) | Retrain without BIDMC for a fair rank | See the [benchmark](../../docs/benchmark.md) |

Files starting with `posthoc_` describe data already seen and test nothing new. Two matter most: `posthoc_no_sensor.py` compares every estimate with using no sensor, and `posthoc_no_breathing.py` shows what happens when the breathing pattern is missing. `power/` holds sample-size calculations. Results are in [`../results/learned/`](../results/learned/), and most studies have a workflow of the same name in [`.github/workflows/`](../../.github/workflows/).
