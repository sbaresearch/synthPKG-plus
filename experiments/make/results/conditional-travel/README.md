# Conditional travel duration in SynthPKG+

The experiment asks whether lengths of personal trips are closer to independent survey estimates when the generator takes account of the destination. The primary outcome is the difference in mean nights away, calculated as foreign minus domestic. The unit is a trip. A positive value means the average trip abroad lasts longer.

## What changed

The optional setting realism.conditional_travel adjusts the length of an overnight leisure trip or family visit before the generator blocks the travel dates in the calendar. The original profile-specific random draw supplies the base number of nights. The adjustment uses distance from home, whether the destination is abroad, and whether the purpose is a family visit. The generator retains the start, purpose, destination, traveller and original random stream. It keeps conferences, medical travel and day visits unchanged. One shared schedule supplies dates for travel records and calendar blocks. The generator uses the adjusted duration to price accommodation.

The raw duration is multiplied by the fourth root of distance in kilometres divided by 250, with distance bounded to 75–1,500 km. The multiplier for a family visit is 0.85. These are modelling assumptions. The scale factors for domestic and foreign trips are 0.716484 and 1.045554. Each is the Austrian reference mean divided by the unrounded adjusted mean of the corresponding trips in the archived Austrian sample. The result is rounded to the nearest night, with 0.5 rounded up, and constrained to at least one night, the time window and the next departure. The feature is off by default to preserve earlier experiments. No coefficient was fitted to German or French survey results.

## Design

We generated 120 matched pairs of annual histories per country for 2025, ten people for each of twelve templates. Austrian profile seeds, ages, templates, baseline observed triple counts and all 211 trip records matched the original run. Germany and France each used 120 new people. All 360 seeds are distinct. The local design and generator manifest was fixed before consulting the German and French results. This is a local freeze, without external preregistration. The 720 graphs cover all domain projections without the final benchmark question generation step. The runs used the rule-based generator offline with no OpenStreetMap or LLM calls.

A trip enters the sample if its observed purpose is leisure or family, it has at least one overnight stay and a known country, and it starts and ends in 2025. All 559 original trips retained their identity, destination, departure and purpose. The eligible set remained identical. Of 360 eligible trips, 309 changed length. The remaining trips were 197 conference trips and two medical trips. Individual graphs and their checksums are recorded under each country and version.

| Country | Role | Travellers contributing | Domestic / abroad | Stays changed | Domestic mean before → after (reference) | Foreign mean before → after (reference) |
|---|---|---:|---:|---:|---:|---:|
| Austria | Calibration | 77 | 81 / 37 | 107 | 4.89 → 3.19 (3.20) | 5.70 → 6.73 (6.80) |
| Germany | Independent | 74 | 103 / 26 | 117 | 4.79 → 3.42 (3.67) | 4.96 → 6.62 (8.84) |
| France | Independent | 68 | 91 / 22 | 85 | 5.74 → 4.64 (4.59) | 5.00 → 6.95 (7.78) |

## Results

| Foreign minus domestic nights | Survey | Original | Conditional | Shuffled original | Shuffled conditional | Reduction in absolute error, 95% interval |
|---|---:|---:|---:|---:|---:|---:|
| Austria | 3.60 | 0.81 | 3.54 | 0.04 | 0.49 | 2.73 [0.32, 2.94] |
| Germany | 5.17 | 0.18 | 3.20 | −0.07 | 1.18 | 3.02 [2.65, 3.46] |
| France | 3.19 | −0.74 | 2.32 | −1.07 | 0.27 | 3.05 [1.71, 3.47] |

Each randomised control shuffles duration among trips within the same country, version and template 10,000 times. It retains the full mix of destinations and durations per template. The table reports the mean contrast over shuffles. The permutation comparison assesses assignment of durations to destinations. The independent evidence comes from comparison with the surveys. For the percentile intervals we resample people within template 10,000 times, preserving each pair of histories and including people without eligible trips. The absolute error reduction is the original absolute discrepancy from the survey minus the conditional discrepancy. The survey estimates and fitted coefficients remain fixed, so the intervals reflect only simulated-person variation. All 10,000 draws were defined per country. The decrease in primary error held when omitting any one template, as well as when excluding family visits.

A post hoc duration-only comparison rescales the base draw by separate domestic and foreign factors fitted to the same Austrian means, leaving out distance and family purpose. This simpler adjustment achieved gaps of 2.76 nights in Germany and 2.20 in France. Adding distance and purpose reduced the discrepancy by another 0.44 nights [0.06, 0.90] and 0.12 nights [−0.46, 0.50], respectively. These additional benefits are uncertain in France. This sensitivity check uses the paired trips directly and creates no further graphs.

The secondary outcome is the difference in the percentage of trips abroad among longer stays (four or more nights) and shorter stays (one to three nights).

| Country | Percentage-point difference before → after (survey) | Short trips abroad before → after (survey) | Long trips abroad before → after (survey) |
|---|---:|---:|---:|
| Austria | 0.88 → 43.43 (38.60) | 30.77% → 11.11% (34.40%) | 31.65% → 54.55% (73.00%) |
| Germany | 8.59 → 32.62 (44.60) | 15.09% → 4.48% (17.51%) | 23.68% → 37.10% (62.10%) |
| France | 1.40 → 22.98 (16.93) | 18.60% → 6.25% (7.41%) | 20.00% → 29.23% (24.34%) |

The secondary contrast moved closer in each sample. Its error reduction interval includes zero for France. Short trips abroad became less accurate in Austria and Germany, and the long-trip share became slightly less accurate in France. Changing durations leaves the overall foreign share unchanged at 31.4%, 20.2% and 19.5%, respectively. Official shares are approximately 52.8%, 41.4% and 15.0%. The equal allocation of profiles is a coverage choice and does not model national population weights. The generator starts eligible trips no earlier than late May. Only 22 German and 15 French personas contributed foreign trips. Five German and French templates have no configured destinations and draw from domestic fallback cities alone. These templates account for 55 of 129 German and 47 of 113 French eligible trips. All family visits are domestic. The results address one travel relationship. They do not establish national representativeness, seasonal realism, or the quality of other life domains.

## Reference data and integrity checks

The Austrian calibration uses [Statistics Austria, Reiseverhalten 2025, pp. 10–12](https://www.statistik.at/fileadmin/publications/Reiseverhalten-2025_barr.pdf#page=10). The domestic share of short holidays is 65.6%, giving a foreign share of 34.4%. Austria reports 14.27 million foreign holidays out of 27.04 million. German and French estimates come from Eurostat [trip counts](https://ec.europa.eu/eurostat/databrowser/view/tour_dem_tttot/default/table?lang=en) and [nights](https://ec.europa.eu/eurostat/databrowser/view/tour_dem_tntot/default/table?lang=en) for resident personal travel in 2025. For each destination category divide total nights by total trips. For each duration category divide foreign trips by all trips. Eurostat's personal reasons and the Austrian holiday survey include travel to visit friends and relatives. The generator covers leisure and family purposes only. The official series are broader. The raw Eurostat responses are under stats and the selected unflagged cells, links, source dates and checksums are in references.json.

We checked all 720 saved graphs against their extracts, including 1,118 calendar blocks and 892 lodging records with corresponding financial transactions. Two excluded German medical trips in each version have accommodation with no corresponding charge because medical travel is outside the regular finance projection. The discrepancy predates this change. The graph audit reports it separately. The study suite passed 108 tests. The selected generator tests passed 17 tests, with ten additional geodata tests skipped because local city caches were unavailable.

## Reproduction

The compact archive includes the code and all inputs for reproducing the statistics. Use Python 3.14 with experiments/make/requirements.txt from the root of the archive. The saved graph archive is optional. The commands below use the original frozen files, verify the manifest and recompute summaries locally.

~~~sh
export PYTHONPATH="$PWD:$PWD/experiments/make"
export SYNTHPKG_NO_DOTENV=1 SYNTHPKG_ALLOW_NO_OSM=1
R=experiments/make/results/conditional-travel
python experiments/make/frozen_travel.py "$R"
python experiments/make/conditional_analysis.py "$R"
python experiments/make/conditional_sensitivity.py "$R"
python -m pytest -q experiments/make/test_conditional_travel.py
~~~

To regenerate the projections locally, create a fresh directory, copy the design freeze and raw survey data, then run the following commands. Alternatively extract the graph archive at the project root and run only the audit on runs/ct2025. RDF serialisation order can vary between runs. The graph hashes are for verifying the saved files.

~~~sh
mkdir -p runs/new-travel
cp "$R/freeze.json" runs/new-travel/
cp -R "$R/stats" runs/new-travel/
python experiments/make/frozen_travel.py runs/new-travel AT DE FR --workers 6
python experiments/make/conditional_check.py runs/new-travel
python experiments/make/conditional_analysis.py runs/new-travel
python experiments/make/conditional_sensitivity.py runs/new-travel
~~~

The full comparison file includes all components and uncertainty intervals. The paired trip file lists every changed or excluded trip. The diagnostics file contains template counts, leave-one-template-out checks and exact conditional permutation results. The sensitivity file contains the simpler comparison and the graph audit lists cross-record checks. The archived Austrian run and the new generator manifest are retained separately.
