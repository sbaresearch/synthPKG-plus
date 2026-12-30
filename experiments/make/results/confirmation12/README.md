# Independent confirmation on twelve fresh personas

For the corrected RDF exports, see the [validation audit](../rdf-validation/README.md). The scores and tables here reproduce the original frozen run, including its initial triple counts.

## Design and reproduction

The twelve personas were selected before generation and differ from the 24 development personas in the matched studies. They cover six familiar templates, with two personas per template and four per country. Each has a rule-planned history (S) and an LLM-planned history (P) for January to March 2026. This is a confirmation on new individuals within the same settings. It cannot establish transfer to new templates, regions or longer timelines.

The local freeze contains the roster, inputs, seeds, method hashes, outcome definitions and model versions. It predates the first inference request. It is not a public preregistration. The original model responses, scores and logs needed to reproduce the experiment are included. In a Python 3.14 environment with the dependencies in make-study/requirements.txt, run the following from the package root with a new output directory.

~~~sh
python make-study/replay_confirmation.py runs/confirmation-replay
~~~

Replay requires no API key. It checks the hashes, reconstructs the graphs, reruns the evaluations and compares the score and report files. The run uses GPT-5.4 mini (2026-03-17) for generation and critique and GPT-4.1 mini (2025-04-14) for the automated audit. No human ratings are included.

## What the three changes did

1. Invitations use batches of up to twelve shared meetings. The 263 shared P meetings were covered by 38 requests across 35 months containing at least one meeting with a named contact. No new month exceeded the former limit of 22. In a separate stress test using an earlier French healthcare worker's 26-meeting month, message coverage changed from 6/26 to 26/26 and matching visits from 0/26 to 26/26. The test reuses the old appointments and resamples the dependent records. It is excluded from all confirmation estimates.
2. The model generates physical visits in groups of up to 24 and retries only outstanding links in smaller groups of eight and four. Unresolved gaps remain visible. In the new histories one targeted retry recovered a visit missing from the first response. The wholly empty response path was also unit tested.
3. After the LLM's verification, a deterministic check can veto unsupported changes to weekdays or online platforms. In the standard pipeline, 14 of 41 proposed final changes were vetoed. Thirteen would have removed a named platform. One also dropped a contact. The remaining veto protected a contact. All 108 originally correct named platforms survived and two were added. These platform observations all come from S. The added-topic condition also proposed two Wednesday-to-Thursday changes that the weekday check rejected.

## What the results support

Before text refinement, all 24 observed graphs satisfied the study shapes, both fixed reference answers and their links were preserved, all 789 meetings with a named contact had messages, and all 528 physical meetings had matching visits. This assesses specified dependencies. The [subsequent audit](../confirmation-diagnostics/) found that title matching can misidentify a series. Among meetings recognised by a series title, 40/101 in P and 7/172 in S fell outside a configured weekly slot. The [rule-based replay](../v5-checks/) identified all seven flagged S meetings as one-off lectures. No comparable series identifiers were available for the original P meetings. The planners also have different numbers of assessable events. The results do not rank their overall realism.

The standard critic saw linked activity groups, including reservations and purchases, and could revise messages. Of 799 messages, 27 changed in 13 histories. In the paired assessment, 20 revisions and six originals were preferred, with one tie. Nine histories favoured the revisions, three favoured originals, one had an even split and eleven were unchanged. Dropping any single history left a positive balance of 10 to 16 preferred revisions over preferred originals.

The paired judge saw three factual repairs in two P histories, no agreed new contradiction and three ambiguous comparisons. Two repairs genuinely corrected the mode of attendance. The third changed a vague review invitation to identify a team sync. The single-version screen did not label that original as a contradiction. Two useful German healthcare meeting descriptions were replaced with a slash because the displayed title was malformed. These examples demonstrate limits of the judge. A separate single-version screen flagged 58 messages before and 56 afterwards, with three positive and one adverse switch. None of the original automated consistency checks changed from failure to pass or vice versa during standard text refinement. Fifteen additional comparisons became assessable. No supporting graph links were lost.

## Evidence experiment

| Evidence supplied to the model | Edits | Paired repairs | Paired new contradictions | Revision preferred | Original preferred |
|---|---:|---:|---:|---:|---:|
| A · Text only | 7 | 0 | 7 | 0 | 7 |
| B · Text and linked calendar | 9 | 1 | 0 | 6 | 3 |
| C · Text, calendar and scheduled topic | 3 | 2 | 0 | 3 | 0 |

All three conditions use the same masked message batches, instructions and deterministic safeguards. Their prompts and batches differ from the standard mixed-record pipeline. Comparisons among A, B and C isolate access to evidence. The judge sees the original scheduled topic in every condition, which can favour C when the title has changed. A monthly entry is not independently observed human ground truth.

Using both presentation orders, one repair requires agreement on a contradiction before editing and no contradiction afterwards. A new contradiction requires the reverse. All 24 identical controls were ties. A separate blind single-version screen flagged 58 messages before revision and 64, 57 and 58 afterwards in A, B and C respectively. C corrected the location of one French meeting but retained the mismatched subject. Treat its paired repair count as a model judgment.

The average difference in net paired repairs per 100 messages was +1.06 for B relative to A (95% paired bootstrap interval +0.25 to +2.09). C relative to B gave +0.21 (0.00 to +0.63). These estimates average S and P within a persona, then resample the twelve personas 10,000 times. They describe the sampled individuals and a single generation draw. The clearest finding is that linked calendar evidence helped avoid unsupported changes. There is little evidence for a general added benefit from supplying the scheduled topic.

## Reading the files

The report directory contains standard.csv with all 24 standard histories, history.csv with all four review procedures, changes.csv with messages and both judgments, vetoes.csv with rejected changes, planners.csv with generation results, controls.csv with identical comparisons, groups.csv with summaries, leave-one-out.csv with influence estimates and contrasts.csv with persona-level intervals. The scores directory contains the graph checks at each stage. The separate stress input and its result are under stress/. The cost ledger conservatively applies the generation-model token rates to all calls and is not an invoice.
