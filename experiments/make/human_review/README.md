# Human assessment (protocol v14)

The paper's human assessment used this protocol: two evaluators each assessed 30 items independently in about 30 minutes. There are 6 paired routine summaries, 12 competency-question examples and 12 revision decisions. The assessment was carried out and the paper reports the results (Supplement). The protocol has no control items.

## Shipped here

| File | Content |
|---|---|
| `Protocol.txt` | Selection, counterbalancing and scoring of the 30 items. |
| `COORDINATOR.md` | Coordinator procedure: sending the forms, timing, scoring, reporting. |
| `frozen-manifest.json` | Frozen source revision, the PKG-100 archive hash and the hashes of the 24 PKG-6x4 graphs. |
| `score.py` | The scoring script (offline, standard library only). It has no answers in it but reads the withheld `key.json`, so it runs only for the coordinator. |

## Withheld

The answer key (`key.json`: reference answers, order of alternatives, source identifiers and model judgments tied to items), the individual responses of the two evaluators and the reviewer forms (HTML files and archives) are not published. The key and the responses contain the reference answers, so the human-assessment claims in `docs/paper-claims.json` are marked `withheld` and cannot be recomputed from public files. The reviewer forms and the item texts as shown to the reviewers are not shipped: they were not part of the sources prepared for this release, and a form may embed the answer data.

The earlier 75-case, two-session design (v7, about two hours, with identical-pair controls) is not used in the paper and is no longer part of this repository.
