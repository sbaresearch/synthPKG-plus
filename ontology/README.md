# SynthPKG+: Ontology for Synthetic Personal Knowledge Graphs

This directory contains the SynthPKG+ ontology for synthetic personal knowledge graphs: the vocabulary (OWL), the configuration vocabulary, the SHACL shapes and the background knowledge used by the generator.

- **Ontology IRI** `https://w3id.org/synthpkg-plus/`, version IRI `https://w3id.org/synthpkg-plus/1.0`. Documentation: <https://w3id.org/synthpkg-plus/> and [`docs/w3id/widoco/`](../docs/w3id/widoco/index-en.html).
- **Namespaces.** The terms of SynthPKG v1.0 are in `https://w3id.org/synthpkg/` (prefix `synthpkg:`). The paper writes the 36 terms added in SynthPKG+ as `plus:`, for `https://w3id.org/synthpkg-plus/`. In this release all terms, old and new, are defined under `https://w3id.org/synthpkg/`, in the ontology and in the data. This document therefore writes every term as `synthpkg:`. The configuration vocabulary is `pkgc:` (`https://w3id.org/synthpkg/config/`).
- **Size.** `synthpkg.ttl` declares 78 classes, 96 object properties, 132 datatype properties and 3 annotation properties (2,417 triples).

## Contents

- [1. The SynthPKG+ ontology](#1-the-synthpkg-ontology)
  - [1.1 Person core](#11-person-core)
  - [1.2 Domain models](#12-domain-models)
  - [1.3 Why these domains](#13-why-these-domains)
  - [1.4 The period pattern](#14-the-period-pattern)
  - [1.5 Periods, transitions and life phases](#15-periods-transitions-and-life-phases)
  - [1.6 Additional information and named graphs](#16-additional-information-and-named-graphs)
  - [1.7 Extension-point vocabulary](#17-extension-point-vocabulary)
- [2. The configuration vocabulary (`pkgc:`)](#2-the-configuration-vocabulary-pkgc)
  - [2.1 Configuration descriptions](#21-configuration-descriptions)
  - [2.2 Parts of a configuration](#22-parts-of-a-configuration)
  - [2.3 Example](#23-example)
  - [2.4 Scope and status](#24-scope-and-status)
- [3. Files](#3-files)
- [4. Reused vocabularies and namespaces](#4-reused-vocabularies-and-namespaces)
- [5. Checks and validation](#5-checks-and-validation)
  - [5.1 Term counts](#51-term-counts)
- [6. License](#6-license)

## 1. The SynthPKG+ ontology

The ontology (`synthpkg.ttl`) has three layers. The **person core** describes the person and is shared by all life domains. Seventeen **domain models** attach the records of one life domain each to the person core, and some also link to records of other domains. The **additional information** describes the dataset rather than the person: benchmark questions, mentions, explanations, provenance and the configuration of the run. Removing the additional information leaves a plain personal knowledge graph.

![Overview of the SynthPKG+ ontology: the person core at the top, the 17 life domains in three groups below it, and the additional information at the bottom](../docs/diagrams/ontology-overview.svg)

*Each card is one life domain and lists the classes it creates. The class lists come from the `synthpkg:lifeDomain` annotation in `synthpkg.ttl`, so classes the generator never creates are not shown. A class used by several domains, such as `schema:Event`, appears on each of their cards. Teal marks what SynthPKG+ adds to v1.0: seven domains and the new classes, written `plus:` as in the paper. The source of the figure is [`docs/diagrams/ontology-overview.tex`](../docs/diagrams/ontology-overview.tex).*

### 1.1 Person core

The person core holds the classes that are directly about the person, that any domain may refer to and that no single domain owns. At its centre is one node per persona, typed `llmp:LLMPersona` (LLM Persona Ontology 0.1.1, a subclass of `foaf:Person`). Around it are:

- the person's identity (birth, country, occupation, apparent age, height and weight);
- employment roles, organisations and life phases (`synthpkg:LifePhase`);
- the dated periods and transitions of their history (`synthpkg:Period`, `synthpkg:Transition`);
- the LLMP motivation model: goals, needs, trait assessments and preference statements, with SKOS concepts as preference topics;
- private relationships and life events (`synthpkg:RelationshipStatus`, `synthpkg:LifeEvent`).

### 1.2 Domain models

A domain model consists of the classes one life domain creates, the attributes it adds to classes of the person core, and the links it writes to the core or to records of other domains. Records link to the person either from the persona (for example `synthpkg:hasEvent`, `synthpkg:hasTransaction`) or back to it (for example `synthpkg:owner`).

| Group | Domains | Generated |
|---|---|---|
| Life-course | contacts, finance, calendar, communication, lifestyle, family care, housing, education | always |
| Routine | health, work, sensors, travel, commute | always |
| Optional | asset ownership, retirement, hobbies, clubs | can be left out with `synthpkg generate --without NAME` |

Ten domains come from SynthPKG v1.0. Family care, housing, education and the four optional domains are added in SynthPKG+. The thirteen life-course and routine domains depend on one another's results during generation. Leaving out an optional domain does not change the records of the other domains. [`DOMAINS.md`](DOMAINS.md) describes each added domain, the optional domains and how to add or remove a domain.

**Links between domains.** Records also link to records of other domains. In PKG-100, 31 kinds of link connect 27 pairs of domains; three of them are explanation links. (This count is the one reported in the accompanying paper; the released data do not record which domain created each record, so it cannot be recomputed from the data alone.) Communication, commute and finance are the most connected domains, each linked to seven others:

- Threads and calls concern calendar events, medical appointments, tutorials, orders, bills and transactions, and involve contacts and projects.
- Journeys start from the residence in effect (`synthpkg:atHome`), use an owned vehicle (`synthpkg:usesVehicle`) and lead to appointments, study and calendar events. Calendar entries, transactions and medical appointments take place at places that the commute domain records.
- Payments refer to their governing period (`synthpkg:period`), such as an enrolment or a retirement. Trip bookings and medication refills refer to the trip and the medication concerned.
- Health records refer to physicians among the person's contacts. Calendar, finance and commute records are explained by preferences from the lifestyle domain (`synthpkg:motivatedBy`).
- The optional domains connect to the others only through their periods: an ownership refers to the dwelling of the housing domain, journeys refer to the ownership of the vehicle used, and pension payments refer to the retirement period. Sensors, hobbies and clubs link to no other domain.

Two general properties connect records across domains. `synthpkg:involvesEntity` links an evidence item (`schema:Event`, `sioc:Thread`, `schema:DigitalDocument`, `synthpkg:Transaction`) to an entity it is about or with (`foaf:Person`, `schema:Organization`, `schema:Project`, `synthpkg:Merchant`), so one query finds everything involving a given entity. `synthpkg:hasEvent` links a person to the events in their calendar; participation itself is recorded with `schema:attendee`. Classes are shared without sharing instances: several domains create instances of `schema:Event` (seven, by the `synthpkg:lifeDomain` annotation), but a calendar entry and a medical appointment are never the same node.

### 1.3 Why these domains

SynthPKG v1.0 has ten life-domain projections. SynthPKG+ adds seven
more for education, housing and residence, family and caregiving, hobbies and
leisure, clubs and associations, asset ownership and retirement. Treatment is
part of health. The RDF configuration declares the available domains and
their modules with `pkgc:declaresDomain` and `pkgc:projectionModule`. Individual
histories contain only applicable records. See [the domain checks](DOMAINS.md).

The seven added domains supply the changing circumstances that the paper's competency questions ask about: club membership and an independent hobby (CQ3), retirement income (CQ6), tutorials during overlapping enrolments (CQ8), commuting when the home changes (CQ9), and residence and ownership across a move (CQ10). Family care records parenting and care over time. The paper's questions are mapped in [`experiments/make/CQ-MAPPING.md`](../experiments/make/CQ-MAPPING.md).

The original set was chosen against what existing personal-KG resources leave out:

- **Single-domain PKG resources.** Most published personal-KG work evaluates on
  one slice — movie preferences over ReDial (arXiv:2607.00003, 2026), calendar
  and mail in Thymeflow (Montoya et al., CIKM 2016). A privacy-inference target
  (an adaptation, see the paper's section on adapting and extending SynthPKG+) only exists when evidence in one domain implies a fact withheld in another,
  so the domain set has to span health, finance, calendar, communication,
  sensors, travel and location at minimum.
- **Life-Bench** (arXiv:2602.19001, 2026) is the closest synthetic personal-KG
  benchmark: multimodal, distribution-matched to real accounts, and built for
  personalization QA. It carries no hidden ground truth, so it cannot be used to
  evaluate inference of withheld facts, which the paper lists as an adaptation of SynthPKG+.
- **The PKG Vocabulary** (`http://w3id.org/pkg/`) models access rights at the
  level of a reified statement. SynthPKG+'s unit of disclosure is the
  named graph, which is why it is reported at zero usage; see
  `docs/vocabulary_rationale.md`.
- **DPV and FHIR** fix what "sensitive" means in the health and personal-data
  domains rather than leaving it to a custom severity scale.

Each domain must also earn its place structurally: it either consumes a shared
backbone field (holidays, travel blocks, appointments, refills — recorded as
`pkgc:consumesBackboneField`) or contributes one. A domain that does neither
adds volume without adding cross-domain links.

### 1.4 The period pattern

The seven added domains follow one pattern. Their records are periods: instances of a subclass of `synthpkg:Period`, such as `synthpkg:HobbyPeriod`, `synthpkg:ClubMembership`, `synthpkg:Ownership` or `synthpkg:RetirementPeriod`. Residence and education records are typed both as `synthpkg:HousingPhase` or `synthpkg:EducationPhase` and as `synthpkg:Period`. Each period has:

- an owner (`synthpkg:owner`) and a category (`synthpkg:kind`);
- a start date and, where known, an inclusive end date (`schema:startDate`, `schema:endDate`);
- where relevant, an agent (`synthpkg:agent`, a person or organisation) or an asset (`synthpkg:asset`, a house or a car).

Activities and payments refer to the period that governs them through `synthpkg:period`. `synthpkg domains new` generates this pattern for a new domain (see [`DOMAINS.md`](DOMAINS.md#adding-or-removing-a-domain)).

![The period pattern: a synthpkg:Period has an owner (the person), dates and a kind, and where relevant an agent (a person or organisation) or an asset (a house or car); activities and payments refer to it through synthpkg:period, life phases through synthpkg:sourcePeriod and transitions through synthpkg:affectedPeriod; below, the domain classes used with Period](../docs/diagrams/period-pattern.svg)

*A period describes one circumstance over time. It has an owner, dates, a kind and, where relevant, an agent or an asset. Activities and payments refer to the period that governs them, life phases to the periods they are derived from, and transitions to the period they start or change. The band at the bottom lists the domain classes used with `synthpkg:Period`. Teal labels and dashed arrows mark terms added in SynthPKG+, written `plus:` as in the paper; heavy outlines mark classes of the person core. Source: [`docs/diagrams/period-pattern.tex`](../docs/diagrams/period-pattern.tex).*

The records below are from a fictional retiree in PKG-100. They are shortened: `res:` stands for `https://w3id.org/synthpkg/data/AT_retiree/`, and identifiers are simplified (in PKG-100 they start with the persona's identifier, for example `long75_retirement`).

```turtle
res:person a foaf:Person, llmp:LLMPersona ;
    llmp:hasLifeEvent res:phase1 ;
    llmp:hasResidenceEvent res:housing ;
    synthpkg:hasTransaction res:pension_payment .

res:housing a synthpkg:HousingPhase, synthpkg:Period ;            # housing domain
    schema:startDate "2024-01-01"^^xsd:date ;
    synthpkg:kind "residence" ;
    synthpkg:owner res:person ;
    synthpkg:asset res:house ;
    synthpkg:housingTenure "owned" .

res:retirement a synthpkg:RetirementPeriod, synthpkg:Period ;     # retirement domain (optional)
    schema:startDate "2024-01-01"^^xsd:date ;
    synthpkg:kind "retirement" ;
    synthpkg:owner res:person ;
    synthpkg:agent res:pension_provider .

res:pension_payment a synthpkg:Transaction, synthpkg:Payment ;    # finance domain
    schema:orderDate "2024-01-25"^^xsd:date ;
    schema:price 2000.0 ;
    schema:priceCurrency "EUR" ;
    schema:sender res:pension_provider ;
    synthpkg:period res:retirement .

res:phase1 a synthpkg:LifePhase ;                                 # person core
    schema:startDate "2024-01-01"^^xsd:date ;
    schema:endDate "2026-12-31"^^xsd:date ;
    synthpkg:sourcePeriod res:housing, res:retirement .
```

The query below lists a person's periods with their category, dates and agent or asset. Bind `?persona` to the person's IRI; [`competency_questions.md`](competency_questions.md#how-to-run-the-queries) shows how to load a dataset and run a query with RDFLib.

```sparql
PREFIX synthpkg: <https://w3id.org/synthpkg/>
PREFIX schema:   <https://schema.org/>
PREFIX graph:    <https://w3id.org/synthpkg/graph/>

SELECT ?period ?kind ?start ?end ?agentOrAsset
WHERE {
  GRAPH graph:observed_pkg {
    ?period a synthpkg:Period ;
            synthpkg:owner ?persona ;
            synthpkg:kind ?kind ;
            schema:startDate ?start .
    OPTIONAL { ?period schema:endDate ?end }
    OPTIONAL { ?period synthpkg:agent|synthpkg:asset ?agentOrAsset }
  }
}
ORDER BY ?start ?kind
```

For the retiree above it returns five periods: a club membership, the ownership and the residence of her house, her retirement, and a car she owned from February to October 2025.

### 1.5 Periods, transitions and life phases

A person's circumstances change over time, so a history uses three kinds of dated records:

- A **period** (`synthpkg:Period`) is the time during which one circumstance holds: a job, a residence, an enrolment, a club membership. Periods may overlap, for example when a person studies while working.
- A **transition** (`synthpkg:Transition`, a subclass of `synthpkg:LifeEvent`) is an event that changes the person's circumstances, such as a move or a change of employer. It links to the period it starts or changes through `synthpkg:affectedPeriod`.
- A **life phase** (`synthpkg:LifePhase`) is a stretch of stable employment, residence and retirement status. The generator derives life phases from the periods. Each phase links to the periods in effect through `synthpkg:sourcePeriod`.

![An example history: two employment periods and two residence periods; a job change on 1 July 2024 and a move on 1 March 2025 divide the history into three derived life phases of 18, 8 and 10 months](../docs/diagrams/life-phases.svg)

*In this example the scenario specifies two employment periods and two residence periods. The person changes employer in July 2024 but keeps living in Linz, then moves to Wels in March 2025 while still working for Feldweg. The generator derives three life phases from these two transitions. The phases before and after the move refer to the same employment period, and the move links to the new residence period. Bar lengths are proportional to duration. Source: [`docs/diagrams/life-phases.tex`](../docs/diagrams/life-phases.tex).*

When periods overlap, records say which one they belong to. For example, a person with two jobs attends a meeting in one role (`synthpkg:underRole`). A salary payment refers to its employment role (`synthpkg:period`), and each role records its working arrangement (`synthpkg:roleWorkMode`). Similarly, tutorials link to the enrolment they belong to (`synthpkg:duringStudy`), and journeys start from the residence in effect (`synthpkg:atHome`) and use an owned vehicle (`synthpkg:usesVehicle`). Residence and ownership are recorded separately because a person may keep a property after moving out.

### 1.6 Additional information and named graphs

Each persona dataset uses four named graphs:

```
graph/observed_pkg          the persona's personal records across life domains
graph/private_truth         selected personal facts withheld as ground truth
graph/background_kg         shared background knowledge (medications, specialties, conditions)
graph/benchmark_annotations test questions with reference SPARQL, entity-mention annotations, generation provenance (PROV-O)
```

The person core and the domain models fill the observed and private graphs. The additional information sits mainly in the annotation graph:

- **About the person and their records.** Benchmark questions (`synthpkg:BenchmarkQuestion`) hold a question, a SPARQL query and, where available, a reference answer, and refer to the persona (`synthpkg:forPersona`). Mentions (`synthpkg:Mention`, with `synthpkg:mentionSource`, `synthpkg:mentionField`, `synthpkg:mentionsEntity`, `synthpkg:surfaceForm` and `synthpkg:mentionMode`) connect a name in a record to the entity it denotes. They are gold annotations for resolving mentions in text and appear only in the annotation graph, so the observed graph contains no aliases or gold links. `synthpkg:mentionMode` is `"deterministic"` where the generator wrote the name from the entity, and `"registry-match"` where the mention was found by matching registry names and aliases in LLM-written text; this is a lower bound, because references such as "my colleague" are not annotated. `synthpkg:requestedEntityAbsent` notes that an LLM was asked to mention an entity but no mention was found. Explanation links (`synthpkg:motivatedBy`, in the private graph) record which goal, need, preference or behaviour rule (`synthpkg:BehaviourConstraint`) gave rise to a record. Records carry DPV markings of their sensitivity and category of personal data.
- **About the dataset.** A `synthpkg:BenchmarkInstance` groups the four graphs, each generated by a `prov:Activity` that records the generator version, seed, configuration hash and narrative mode. The configuration itself is described with the separate configuration vocabulary (see [section 2](#2-the-configuration-vocabulary-pkgc)).

A downstream study may add further graphs of its own (for example evaluation results); the generator does not emit them.

### 1.7 Extension-point vocabulary

The classes and properties for sensitive targets, inference paths, sharing scenarios and sanitization results come from SynthPKG v1.0 and are kept as extension points for privacy adaptations (see the paper's section on adapting and extending SynthPKG+). Each carries `synthpkg:termStatus "extension-point"`; the generator does not emit them. [`profile.md`](profile.md) and [`mappings.md`](mappings.md) describe this vocabulary.

## 2. The configuration vocabulary (`pkgc:`)

The configuration vocabulary (`privpkg-config.ttl`, namespace `https://w3id.org/synthpkg/config/`, 12 classes and 28 properties) describes how a dataset was configured, not what it says about a person. It was written to answer nine competency questions, CCQ1–CCQ9, listed in [`config_competency_questions.md`](config_competency_questions.md); every term answers at least one of them.

![The configuration vocabulary: the generation run (prov:Activity) refers to a pkgc:Instantiation through pkgc:wasConfiguredBy and records its operator conditions; the instantiation declares its domains, disclosure policy, archetypes, locales and calibration register](../docs/diagrams/config-vocabulary.svg)

*A dataset's generation run refers to one `pkgc:Instantiation`, which declares five parts: domains, a disclosure policy, archetypes, locales and a calibration register. The run also records the condition of the three shared structures. Each part is labelled with the competency questions it answers (CCQ1–CCQ9); the grey lines in a part list its properties. Source: [`docs/diagrams/config-vocabulary.tex`](../docs/diagrams/config-vocabulary.tex).*

### 2.1 Configuration descriptions

A configuration is described as one `pkgc:Instantiation`: the domains it emits, the disclosure policy it enforces, the archetypes and locales it can generate, and its calibration register. The generation run (`prov:Activity`) refers to it through `pkgc:wasConfiguredBy` and records the configuration hash (`synthpkg:configHash`) that names it. The description is written once per dataset into the annotation graph, so two datasets can be compared by their configurations.

**Where it appears.** A single run of `synthpkg generate` writes the full description. The multi-year histories of PKG-100 and PKG-6×4 combine several yearly runs with different configurations. Their generation activities therefore record the seed, the generator version, their own configuration hash and the operator conditions (see 2.2), but no `pkgc:wasConfiguredBy` link, no instantiation description and no `synthpkg:BenchmarkInstance`.

### 2.2 Parts of a configuration

| Part | Main terms | What it answers |
|---|---|---|
| Domains | `pkgc:Domain`, `pkgc:declaresDomain`, `pkgc:projectionModule`, `pkgc:consumesBackboneField` | Which domains a run emits, which module writes each, and which shared fields of the generator state each reads (CCQ1, CCQ8) |
| Disclosure policy | `pkgc:DisclosurePolicy`, `pkgc:governedBy`, `pkgc:withholdsPredicate`, `pkgc:protects` | Which predicates are kept out of the observed graph (they appear only in the private graph), and which sensitive-target category each protects (CCQ2) |
| Generalisation | `pkgc:GeneralisationRule`, `pkgc:generalises`, `pkgc:generalisedPredicate`, `pkgc:exposedAs`, `pkgc:sensitivityLevel` | Which facts are shown only at reduced granularity, for example the home as a city rather than a street address (CCQ3) |
| Archetypes | `pkgc:Archetype`, `pkgc:declaresArchetype`, `pkgc:BehaviouralDimension`, `pkgc:variesAlong`, `pkgc:dimensionValue` | The kinds of person a run can generate and the behavioural dimensions they differ on, such as work mode or travel frequency (CCQ4) |
| Locales | `pkgc:Locale`, `pkgc:declaresLocale`, `pkgc:suppliesFacts`, `pkgc:countryCode`, `pkgc:PublicHoliday` | Which countries are configured and which world facts each supplies: holidays, cities, employers, utilities (CCQ5) |
| Provenance | `pkgc:wasConfiguredBy`, `synthpkg:configHash` | Which configuration produced a dataset (CCQ6) |
| Operator conditions | `pkgc:appliedOperator`, `pkgc:OperatorCondition`, `pkgc:ViolationOperator`, `pkgc:BackboneIntact`, `pkgc:RegistryIntact`, `pkgc:IdentifiersIntact` | Whether each shared structure (the event backbone, the entity registry, cross-domain identifiers) is intact or was deliberately severed (CCQ7) |
| Calibration | `pkgc:ParameterGroup`, `pkgc:CalibrationSource`, `pkgc:parameterPath`, `pkgc:calibrationStatus`, `pkgc:calibratedBy`, `pkgc:calibrationRegister` | Where each group of generation parameters comes from: a cited source, a derivation or a design choice (CCQ9) |

The operator conditions support experiments with matched datasets in which one shared structure is removed while the records stay valid and equally numerous. Every dataset states the condition of all three structures, intact or severed, so the presence of the property does not reveal which kind of dataset it is. The calibration register is [`calibration.ttl`](calibration.ttl); `scripts/calibration_report.py` lists the status and sources of every parameter group.

### 2.3 Example

The excerpt below is from the configuration description in [`examples/dataset.nq`](../examples/dataset.nq), shortened to one domain and two withheld predicates. This sample was generated before the seven SynthPKG+ domains were added and declares ten domains; the structure is the same for seventeen. `inst:` stands for `https://w3id.org/synthpkg/instantiation/` and `res:` for `https://w3id.org/synthpkg/data/AT_frequent_traveler/`.

```turtle
res:persona_001_generation_activity a prov:Activity ;
    pkgc:wasConfiguredBy inst:config-b7e00d0d33896789 ;
    synthpkg:configHash "b7e00d0d33896789" ;
    pkgc:appliedOperator pkgc:BackboneIntact, pkgc:RegistryIntact, pkgc:IdentifiersIntact .

inst:config-b7e00d0d33896789 a pkgc:Instantiation ;
    pkgc:declaresDomain inst:domain-calendar ;         # one of ten declared domains
    pkgc:declaresLocale <https://w3id.org/synthpkg/locale/AT> ;
    pkgc:governedBy inst:policy-b7e00d0d33896789 ;
    pkgc:calibrationRegister <https://w3id.org/synthpkg/calibration.ttl> .

inst:domain-calendar a pkgc:Domain ;
    rdfs:label "calendar" ;
    pkgc:projectionModule "privpkg.projections.calendar" ;
    pkgc:consumesBackboneField "blocked_ranges", "holidays" .

inst:policy-b7e00d0d33896789 a pkgc:DisclosurePolicy ;
    pkgc:withholdsPredicate rel:lifePartnerOf, schema:nationality ;
    pkgc:protects synthpkg:PrivateRelationship, synthpkg:HealthCondition ;
    pkgc:generalises inst:generalisation-home-b7e00d0d33896789 .

inst:generalisation-home-b7e00d0d33896789 a pkgc:GeneralisationRule ;
    rdfs:label "home location exposed at city granularity"@en ;
    pkgc:generalisedPredicate schema:streetAddress ;
    pkgc:exposedAs schema:addressLocality ;
    pkgc:sensitivityLevel dpv:SensitivePersonalData .
```

### 2.4 Scope and status

The vocabulary deliberately leaves out three things:

- **sampling distributions:** probabilities, volumes, age ranges and name pools stay in `generation.yaml`;
- **persona data:** that is described by `synthpkg.ttl`;
- **what PROV already records:** the run, seed and configuration hash stay on the PROV activity, and the vocabulary points to them.

Its terms are derived from the competency questions, validated by `shapes-config.ttl` and exercised by `tests/test_config_vocabulary.py` against a generated dataset. It has had no external expert review and no reuse by a second implementer, so it should be described as proposed rather than validated.

## 3. Files

**The vocabulary and the generated data**

| File | What it is |
|---|---|
| `synthpkg.ttl` | The vocabulary: what a generated dataset asserts. OWL 2 DL; HermiT-consistent together with the vendored LLMP. |
| `shapes.ttl`, `shapes-*.ttl` | SHACL shapes for generated data (`shapes-timeline.ttl` for periods and transitions). |
| `background_kg.ttl` | Public world facts: medication → condition, specialty → condition. |
| `locales/*.ttl` | Per-locale world facts (holidays, cities, employers, utilities), generated by `scripts/emit_locale_facts.py`. |
| `external/` | Vendored external vocabularies, including LLMP 0.1.1 (`external/llmp/`). |
| `extension-points.ttl` | The extension-point markers (see [above](#17-extension-point-vocabulary)). |
| `graph_profile.yaml` | Machine-readable named graph profile. |
| [`DOMAINS.md`](DOMAINS.md) | The 17 life domains, the optional domains, and how to add or remove a domain. |
| [`competency_questions.md`](competency_questions.md) | An 18-query ontology test catalogue (T1–T18, not the paper's CQ1–CQ12), with SPARQL in `queries/competency-v2/`. |

**The configuration of a run** (see [section 2](#2-the-configuration-vocabulary-pkgc))

| File | What it is |
|---|---|
| `privpkg-config.ttl` | The instantiation vocabulary (`pkgc:`): what one configured instance of the method declares about itself. |
| `shapes-config.ttl` | SHACL shapes for the instantiation description and the calibration register. |
| `calibration.ttl` | The calibration register: every parameter group in `generation.yaml` with its status and sources (CCQ9). |
| [`config_competency_questions.md`](config_competency_questions.md) | The competency questions CCQ1–CCQ9 behind `privpkg-config.ttl`, and its non-goals. |

**The v1.0 privacy-benchmark vocabulary (extension points, not generated)**

| File | What it is |
|---|---|
| [`profile.md`](profile.md) | Design principles, sensitive-target categories, app scenarios and inference-path templates; also the [known limitations](profile.md#known-limitations) of the generated data. |
| [`mappings.md`](mappings.md) | Mapping of SynthPKG classes and properties to reused vocabularies, by scenario. |

The known limitations of the ontology and the generated data are listed in [`profile.md`](profile.md#known-limitations).

For what a generated persona looks like, read [`examples/observed_pkg.ttl`](../examples/observed_pkg.ttl).

## 4. Reused vocabularies and namespaces

| Prefix | Namespace | Vocabulary | Used for |
|---|---|---|---|
| `synthpkg:` | `https://w3id.org/synthpkg/` | SynthPKG v1.0 and the terms added in SynthPKG+ (written `plus:` in the paper) | Classes and properties of SynthPKG+ |
| `pkgc:` | `https://w3id.org/synthpkg/config/` | SynthPKG configuration | Configuration of a dataset |
| `llmp:` | `https://w3id.org/llm-persona#` | [LLM Persona Ontology](https://w3id.org/llm-persona) 0.1.1 (vendored) | Persona, goals, needs, traits, preferences |
| `foaf:` | `http://xmlns.com/foaf/0.1/` | [FOAF](https://xmlns.com/foaf/0.1/) | People and organisations |
| `schema:` | `https://schema.org/` | [Schema.org](https://schema.org/) | Events, roles, organisations, places, reservations, assets |
| `bio:` | `http://purl.org/vocab/bio/0.1/` | [BIO](https://vocab.org/bio/) | Birth, positions, life events |
| `rel:` | `http://purl.org/vocab/relationship/` | [Relationship](https://vocab.org/relationship/) | Friendship and lost contact |
| `sioc:` | `http://rdfs.org/sioc/ns#` | [SIOC](https://www.w3.org/submissions/sioc-spec/) | Message threads |
| `sosa:` | `http://www.w3.org/ns/sosa/` | [SOSA/SSN](https://www.w3.org/TR/vocab-ssn/) | Sensors and observations |
| `fhir:` | `http://hl7.org/fhir/` | [HL7 FHIR R5 RDF](https://hl7.org/fhir/R5/rdf.html) | Conditions, medications, codings |
| `loinc:` | `https://loinc.org/` | [LOINC](https://loinc.org/) | Codes of observed measurements |
| `skos:` | `http://www.w3.org/2004/02/skos/core#` | [SKOS](https://www.w3.org/TR/skos-reference/) | Preference topics and code lists |
| `time:` | `http://www.w3.org/2006/time#` | [OWL-Time](https://www.w3.org/TR/owl-time/) | Instants and intervals |
| `prov:` | `http://www.w3.org/ns/prov#` | [PROV-O](https://www.w3.org/TR/prov-o/) | Provenance of the generation run |
| `dpv:` | `https://w3id.org/dpv#` | [DPV](https://dpvcg.org/) | Special categories of personal data |
| `odrl:` | `http://www.w3.org/ns/odrl/2/` | [ODRL](https://www.w3.org/TR/odrl-model/) | Access policies (extension points) |
| `pkg:` | `http://w3id.org/pkg/` | [PKG Vocabulary](https://iai-group.github.io/pkg-vocabulary/) | Declared, reported at zero usage |
| `dcterms:`, `vann:` | `http://purl.org/dc/terms/`, `http://purl.org/vocab/vann/` | DCMI Terms, VANN | Ontology metadata, preferred prefix |

LLMP (`https://w3id.org/llm-persona#`, vendored 0.1.1) carries persona identity,
behaviour, relationships, communities, preferences and life events; BIO
(`http://purl.org/vocab/bio/0.1/`) types events, births and career positions; REL
(`http://purl.org/vocab/relationship/`) supplies relationship properties such as
`rel:lifePartnerOf`. LLMP terms are used directly in the data (interests, life
events and the residence, education and relationship-status events); a `synthpkg:`
property exists only as a declared sub-property where privacy needs a distinction
LLMP lacks (`hasDietaryPreference`, `hasPrivateLifeEvent`). No `skos:closeMatch`
is used.

SynthPKG+ reuses the *FHIR R5 RDF Coding pattern* (CodeableConcept → Coding with
system/code, real SNOMED CT and RxNorm codes) for conditions and medications, and the *SOSA observation
pattern* (Sensor hosted on Platform, the person as FeatureOfInterest) for wearable and lab readings. It
does not claim to implement the full FHIR or SSN/SOSA models: no `fhir:Encounter`,
`fhir:MedicationStatement`, `Medication.dosage` or `fhir:Observation` is emitted.

External properties (FOAF, schema.org, SKOS, PROV, LLMP) are reused as published, without
adding domain or range axioms, to avoid ontology hijacking. Their usage within SynthPKG+ is
constrained by SHACL shapes (`shapes.ttl`). Visualisations such as WebVOWL therefore show
them attached to `owl:Thing`. [`mappings.md`](mappings.md) gives the detailed mappings.

## 5. Checks and validation

```bash
make ontology-checks     # ROBOT and HermiT in Docker (consistency, OWL 2 DL profile); report in out/ontology-checks/
```

`scripts/run_ontology_checks_docker.sh` runs these checks over the three modules; `tests/test_ontology_quality.py` holds the structural checks. The paper's twelve competency questions ([`experiments/make/journal/competency.py`](../experiments/make/journal/competency.py)) and the SHACL shapes (`shapes*.ttl`) are checked by `scripts/reproduce/competency_questions.sh` and `scripts/reproduce/controlled.sh`. The SynthPKG v1.0 queries are kept in [`queries/competency/`](../queries/competency/) for compatibility.

These scripts keep the files consistent, all of them in the test suite:

- `scripts/vocab_closure.py` — no term is emitted without a declaration, no term is
  documented that does not exist, and every declared term is exercised, marked
  `synthpkg:termStatus "extension-point"`, or `owl:deprecated` with a replacement.
  `scripts/vocab_closure.py --out-dir DIR` writes `vocabulary_closure.csv`, which shows which terms the generator uses and which are extension points; the counts are in [5.1](#51-term-counts).
- `scripts/sync_w3id.py` — what `w3id.org` would serve is byte-identical to what is
  here.
- `scripts/verify_loinc.py` — every LOINC `skos:exactMatch` on an observable property
  is re-fetched from the NLM Clinical Table Search Service and compared with the
  code's long common name as recorded in the ontology. All sixteen verified (the first ten on
  2026-09-20, the other six on 2026-11-25 and 2026-11-26). `scripts/verify_loinc.py --out-dir DIR` writes `loinc_verification.csv`. Required LOINC attribution is
  in `LICENSE-DATA`.
- `scripts/calibration_report.py` — the status and sources of every parameter group.

### 5.1 Term counts

Counts are by term type (`owl:Class`, `owl:ObjectProperty`, `owl:DatatypeProperty`, `owl:AnnotationProperty`) for terms in the `synthpkg:` / `pkgc:` namespaces. `synthpkg.ttl` alone declares 78 classes, 96 object properties, 132 datatype properties and 3 annotation properties (2,417 triples). `privpkg-config.ttl` adds 12 classes, 16 object and 12 datatype properties. The block below is the closure checker's total over both modules (90 classes, 259 properties) plus 55 individuals, and the extension-point markers in `ontology/extension-points.ttl`.

<!-- vocab-summary:start (generated by `scripts/vocab_closure.py --summary`; a test keeps it current) -->
```
classes: 90 (62 emitted, 28 extension point, 0 deprecated)
properties: 259 (201 emitted, 58 extension point, 0 deprecated; 112 object, 144 datatype, 3 other)
individuals: 55; total terms: 404
node shapes: 10 in shapes-config.ttl, 6 in shapes-llmp-card.ttl, 2 in shapes-social.ttl, 10 in shapes-timeline.ttl, 4 in shapes-venues.ttl, 41 in shapes.ttl
```
<!-- vocab-summary:end -->

## 6. License

Code: MIT (`LICENSE`). Data and the ontology under `ontology/`: CC BY 4.0 (`LICENSE-DATA`).
