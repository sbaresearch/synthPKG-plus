# Which changes in event links can a sender question detect?

This experiment enumerates all one-to-one assignments of email threads to
meetings. It tests a SPARQL join and the sensitivity of its answers to the
reference links. The input consists of invented RDF records. No model,
participant data, generated histories or network service is involved.

## Reproduce

Run the following from this directory in a Python environment with RDFLib
7.6.0. The recorded run used Python 3.14.0. The script uses ordinary Python
assertions and refuses to run with optimization enabled.

```sh
python3 check.py > reproduced.json
diff -u results.json reproduced.json
```

A successful run finishes without an assertion error and the comparison prints
nothing. The test is deterministic. The program reads `fixture.ttl` and
`evidence.rq` from its own directory. The supplied `results.json` contains
the ten result rows in ascending order of meeting count.

## Design

The two original meetings have one registered guest each, Nora. The original
threads have different senders, Nora and Eva. The query follows `schema:about`
from thread to event, and binds `schema:attendee` and `schema:sender` separately.
The script extends this example to three through six meetings. At each size
it creates two conditions.

- **Distinct** gives each thread its own sender.
- **Paired** assigns the same sender to each consecutive pair of threads in
  the reference key. An odd final thread has its own sender.

Within each condition, the script enumerates all n! bijections, including the
reference assignment. Only the targets of `schema:about` change. Every run
verifies the entire set of remaining RDF triples, the total triple count, the
number of query rows, and the sender and thread for every meeting. Every
meeting retains the same guest. Removing all about links makes this inner
join return no rows. The flat observation is the remaining graph, not the
empty result of that join.

## Results against the fixed reference

Each cell counts individual meeting answers across all mappings, except
for the columns that explicitly count mappings. A sender vector lists one
sender per meeting in a fixed order.

| Meetings | Mappings per condition | Meeting answers per condition | Changed threads in either condition | Changed senders, distinct | Changed senders, paired | Mappings preserving every sender, paired |
|---:|---:|---:|---:|---:|---:|---:|
| 2 | 2 | 4 | 2 | 2 | 0 | 2 |
| 3 | 6 | 18 | 12 | 12 | 8 | 2 |
| 4 | 24 | 96 | 72 | 72 | 48 | 4 |
| 5 | 120 | 600 | 480 | 480 | 384 | 4 |
| 6 | 720 | 4320 | 3600 | 3600 | 2880 | 8 |

The two conditions cover 1744 mappings and 10,076 meeting answers. No guest
answer changes. At six meetings, seven incorrect mappings preserve all six
sender answers in the paired condition. Checking sender identity alone would
miss each of these errors. The query also returns the supporting thread
identifier, which distinguishes them.

For a sender with m threads, each of the m corresponding reference meetings
can receive any of those m threads in (n−1)! assignments per thread. Summing
over senders gives (n−1)! times the sum of the squared sender counts as the
number of preserved sender answers. Subtracting this from n times n! gives
the changed count. The code checks this result against the SPARQL outputs.

## What can be inferred without the links?

Here the target is the sender vector of the **current** mapping. Give every
bijection equal probability and remove all thread-to-event links. The same
flat observation then accompanies every mapping within a condition. With
sender counts m₁, …, mₖ, permuting threads within each sender preserves the
entire vector. Each vector occurs exactly m₁! × … × mₖ! times.

Consequently, a predictor given only the flat observation can recover a full
vector with probability at most (m₁! × … × mₖ!) / n!. For one meeting, its
best possible accuracy is max(m₁, …, mₖ) / n. This last result allows a sender
to be predicted more than once. The result fields `best_flat_exact_vectors`
and `best_flat_correct_senders` are counts, with denominators `mappings` and
`event_answers`, respectively. They are calculated from the enumerated answer
frequencies, with no trained predictor.

These bounds depend on uniform assignments and an identical unlinked view.
They do not bound recovery of a fixed historical answer key. In real records,
titles, timing and other clues may be informative. Exhaustive permutations
are related test cases, not independent observations about a population.
This experiment cannot establish the quality of generated histories, the
accuracy of a critic or the prevalence of incorrect references.
