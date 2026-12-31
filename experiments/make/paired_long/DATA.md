# SynthPKG+ paired longitudinal histories, 2024–2026

This collection contains six fictional people. Each has a rule-planned and an LLM-planned three-year history, each stored before and after refinement. The 24 files represent 12 paired histories of six people. Some versions are identical. These profiles come from the longitudinal experiment, separately from PKG-100. They are separate histories without links between the six people.

## Reading the files

- Each N-Quads file contains the observed records, private facts, background knowledge and benchmark annotations as four named graphs. Load one file per RDF dataset. Do not merge the versions, as their identifiers overlap.
- The Rule and LLM directories contain the two methods. Match files by the same longNN identifier. Before and after refer to refinement, never to the date of the move or employment transition.
- Compare the two rows for the same person, transition, method and date range in transitions.csv. Each row covers the same calendar dates. The first transition compares no change with the first change alone. The second compares that first change alone with both changes. The unrefined controls and calculation details are in the reproduction package.
- A commuting day counts at least one recorded arrival at work or on campus. It does not measure work done at home. Visits to a client are distinct journeys. Income and housing figures are medians in euros for the indicated category. An empty cell indicates that no value was available. Work meetings exclude study activities.
- outcomes.csv contains results per generated history. The overlap check compares timed calendar activities identified by a meeting mode. The recurrence check counts excess occurrences of configured recurring work or study meetings within the relevant week, fortnight or month, allowing multiple configured weekdays. It does not test whether every plausible activity occurred.
- groups_edited counts revisions applied to groups sharing the same employer, title, contact, attendance mode and recurrence status. activities_edited counts individual dated occurrences. The latter are correlated. An unchanged calendar has no preference score. A preference requires the same result in both presentation orders.
- costs.csv estimates charges from logged token usage. It includes development calls for the French parent and a replay of the critic on the original histories. Summed API seconds include concurrent calls and do not give elapsed runtime. The manifest contains checksums and graph sizes.

## Study scope

Both methods use the same initial profiles, dates, locations, mode of work and assumed journey times. In the LLM condition, GPT-5.4 mini selects a contact and attendance mode for each recurring work or study topic and proposes additional appointments. Software expands the configured recurrences, respects absences and checks feasibility. The same SynthPKG modules generate both methods' routine family commitments, mobility, financial records and other domain data. The shared writer prepares linked work follow-ups. Most email threads are outside the scope of message refinement.

Claude Opus 5.6 reviews the purpose, timing and relationships of grouped activities against the person's circumstances. Approved participant changes update related records, including senders and their annotations. GPT-6.3 Astra assesses changed groups and their surrounding context in both orders. It does not receive generation or revision labels. The evaluations are model judgments. The paper reports a separate human assessment of these histories; its inputs (answer key, forms and responses) are withheld (see `experiments/make/human_review/`).

The parent served as a development case. Differences between independently generated continuations may include variation in LLM outputs. The six cases illustrate method behaviour and cannot establish population realism. Configured school breaks cover July and August and do not reproduce the full regional school calendar. Passing SHACL establishes compliance with the included shapes only.
