# Checking the RDF representation against the frozen results

The comparison uses the same 12 personas and 24 histories as the [model-response archive](../confirmation12/). Keep the archived scores for exact replay. Use [the corrected measurements](validation.csv) for graph sizes and conformance. The seven rows per history represent processing stages and alternative evidence conditions, not additional observations.

## Reproduction

From the repository root with the dependencies in make-study/requirements.txt, run the following in a fresh output directory.

~~~sh
export PYTHONPATH="$PWD/synthpkg:$PWD/make-study"
export SYNTHPKG_NO_DOTENV=1 SYNTHPKG_ALLOW_NO_OSM=1
python make-study/replay_confirmation.py runs/confirmation-replay
python make-study/revalidate_rdf.py runs/confirmation-replay runs/corrected
diff -u make-study/results/rdf-validation/validation.csv runs/corrected/validation.csv
~~~

The first step reconstructs the original methods, shapes and outputs from the stored responses. The second uses the same recorded inputs to rebuild each graph, rerun SHACL, execute the reference queries and compare all scores including the behavioural ledger. It fails if any measure differs except for one additional observed triple per trip. It also checks that the original datatype failures affect exactly the expected fields and that the three other named graphs in each initial history remain identical. It verifies the same record groups and contact labels are retrieved for the critic before and after conversion.

## What changed

- In the initial S and P graphs the 42 trips had a resource as the destination label and date-time values instead of dates. The original shapes checked presence. The updated datatype checks flag all 126 mismatches on the original data. The re-export stores the label with a language tag and adds the destination resource as schema:location. The place link and full departure timestamp support the booking and advance-payment query. All 168 re-exports passed. The S and P medians were 1244.5 and 681 observed triples.
- The four-person scenario uses a language-tagged label for Berlin. The CQ11 query and its separate test fixture follow the same convention. All 12 answers and supporting identifiers were preserved in the main case. The three input variations and all deletion and unrelated-fact controls reproduced their expected results.
- Across six complete three-year histories, 74 observed document descriptions used schema:about. Text now uses schema:description. Entity links retain schema:about. The three variants for each person changed only in the predicate used for text. All transition counts, earlier-record comparisons and financial checks were unchanged. The updated [summary](../longitudinal/summary.json) records the new graph digests.
- The 40 scheduling histories added one location link per trip. Their conflict counts and evidence checks did not change. The three US inputs and six pilot snapshots were regenerated with corrected document text. Their identifiers, calendar and communication results, edits and model counts remained unchanged.
- The separate travel experiment uses the original, already conformant trip fields. Its verification command restores the pinned sources in isolation. The travel statistics use only the saved trip extracts.

See [the handoff](../../../MAKE-HANDOFF.md) for the other experiments. No model was queried to make the RDF corrections.
