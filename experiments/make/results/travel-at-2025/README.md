# Austrian travel experiment, 2025

The regular offline generator produced 120 histories with ten new personas in each of 12 templates. The 120 observed graphs contained 3,274,659 triples. A total of 77 people contributed 118 eligible trips (87 leisure and 31 family visits). The extract excludes 93 conference trips. Two conference trips end on 1 January 2026. All eligible stays begin and end in 2025. All 211 extracted trips were checked against the saved N-Quads.

## Results

The primary comparison is the difference in mean nights away between international and domestic holidays. The secondary comparison is the difference in the share abroad between long (at least four nights) and short (one to three nights) holidays. The reference covers Austrian residents aged 15 and over and includes visits to friends and relatives. It comes from [Statistics Austria, Reiseverhalten 2025, p. 12](https://www.statistik.at/fileadmin/publications/Reiseverhalten-2025_barr.pdf#page=12) and the [survey release](https://www.statistik.at/fileadmin/announcement/2026/04/20260429Reiseverhalten2025.pdf).

| Trip measure | Official reference | Generated | Mean of 10,000 shuffles |
|---|---:|---:|---:|
| Mean nights within Austria | 3.2 | 4.89 | 5.13 |
| Mean nights abroad | 6.8 | 5.70 | 5.17 |
| Abroad minus domestic, nights | 3.6 | 0.81 | 0.04 |
| Share abroad among short holidays | 34.4% | 30.77% | 30.21% |
| Share abroad among long holidays | 73.0% | 31.65% | 31.92% |
| Long minus short, percentage points | 38.6 | 0.88 | 1.71 |

Each shuffle redistributes the observed durations across eligible trips within the same template, retaining the destinations and all template-specific duration counts. Eight templates contain both domestic and international trips. In the remaining four all eligible trips were domestic. The comparison tests whether the assignment of lengths to destinations contains information beyond template composition. It does not test a randomised model of complete personal histories.

For the primary contrast, the persona bootstrap interval is −0.36 to 2.02 nights. The observed contrast falls within the central 95% of the shuffled distribution (−0.96 to 1.05). The secondary interval is −17.71 to 18.60 percentage points. The two-sided permutation tail areas are 0.129 and 1.000, respectively. Independent exact counting of allocations gives the same values to three decimals. The secondary result is the closest attainable count of short foreign trips to its conditional expectation (12 observed against 11.75 expected). The reference values are published rounded estimates. The bootstrap represents variation among synthetic personas and does not include uncertainty in the survey.

## Interpretation and limitations

The sample does not establish a stronger destination–duration association than shuffling within templates. The largest discrepancy concerns long holidays, of which 25 of 79 were abroad. In comparison, 12 of 39 short holidays were abroad. Equal allocation across templates is a coverage choice. The sample is not demographically representative. The generator draws duration from a template-specific pool without directly conditioning it on destination. All 31 family visits were domestic. Under the default timing offset the first eligible departure was 26 May. The experiment therefore gives a limited check of one travel relationship. It cannot establish full-year seasonal realism, generalise to the prompted scheduler or evaluate the critic.

## Reproduction

The design records the seeds, cohort, 2025 calendar settings, 10,000 within-template permutations, 10,000 bootstrap samples and reference. Each bootstrap resamples ten personas with replacement within each template, including people with no eligible trips, then takes all their eligible trips. Every statistic is trip weighted. The full graphs use offline profiles without OpenStreetMap or paid text generation. The original timing and duration rules are unchanged. Calendar series links were enabled. The compact files are enough to reproduce the statistical results.

Run at the repository root with Python 3.14 and the pinned study dependencies. Use a fresh run directory to regenerate graphs.

~~~sh
export PYTHONPATH=.:experiments/make
export SYNTHPKG_NO_DOTENV=1
python experiments/make/travel_analysis.py experiments/make/results/travel-at-2025 runs/travel-summary
python experiments/make/travel_realism.py runs/travel-reproduction --workers 4
python experiments/make/travel_analysis.py runs/travel-reproduction runs/travel-reproduction-summary
python experiments/make/verify_travel.py runs/travel-reproduction runs/travel-reproduction-summary
~~~

The graph archive contains compressed N-Quads and their file hashes. Hashes identify the saved artefacts. A new serialisation can have different line order and hashes. Compare extracted trips and statistical results for reproduction. The family-excluded calculation in verification.json is a post hoc sensitivity check.
