"""Generate and refine the phase narratives, with actual links to native generation."""

import sys
from pathlib import Path

from longitudinal_design import specification
from paired_long.base import (
    CASE,
    DATA,
    ID,
    ROOT,
    STR,
    array,
    ask,
    client,
    enum,
    obj,
    read,
    save,
)
from privpkg.generator.finance import split_pool
from privpkg.generator.longitudinal import _change
from privpkg.generator.main import _build_narrative
from privpkg.generator.travel import destination_pool
from privpkg.geo import gazetteer

M = {"type": "integer"}
price = obj(category=STR, merchant=STR, amount_eur={"type": "number"})
routine = obj(
    title=STR,
    venue=enum(
        [
            "home",
            "gym",
            "park",
            "cafe",
            "restaurant",
            "library",
            "club",
            "community_centre",
        ]
    ),
    weekday=M,
    hour=M,
    minutes=M,
    every_weeks=M,
    companion=enum(["solo", "family", "personal"]),
)
context = obj(
    aims=STR,
    adjustment=STR,
    relationships=STR,
    spending=STR,
    wellbeing=STR,
    project=STR,
    purchases=array(price, 8),
    online_orders=array(price, 4),
    routines=array(routine, 6),
    contact_subjects=array(STR, 4),
    activity_style=enum(["morning_person", "neither", "evening_person"]),
    exercise_consistency={"type": "number"},
    spending_style=enum(["frugal", "moderate", "lavish"]),
    work_focus=enum(["collaborative", "deep_work"]),
    social_frequency=enum(["low", "medium", "high"]),
)
schema = obj(
    biography=STR,
    phases=obj(**{str(i): context for i in range(3)}),
    trips=array(
        obj(
            start=STR,
            end=STR,
            city=STR,
            purpose=enum(["conference", "family", "leisure", "business"]),
            reason=STR,
        ),
        14,
    ),
    illnesses=array(obj(start=STR, end=STR), 10),
)
PROMPT = """Plan a three-year fictional personal history as one coherent life in the country provided. Retain the supplied facts, contacts and transitions. Elaborate motivations and choices. For EACH dated phase describe aims, routines, relationships, spending, wellbeing and a work or study project if any. Show credible continuity across transitions. Account for time, work, care, household, budget and realistic variation. Keep each narrative field brief. Plan recurring personal activities outside work, beyond the existing commitments. Choose meaningful individual titles, realistic venue types, companions, Monday=0 to Sunday=6, hour 7..21, minutes 30..120, every_weeks 1..8. These are scheduled alongside existing appointments, visits and ordinary commitments. Do not duplicate those, use unnecessary meetings or invent relatives. Give typical occasional purchases and online orders, each with a plausible local retailer, category and per-purchase amount in EUR. Existing basics, housing, utilities, tuition and transport are covered. Give personal email subjects appropriate to interests and relationships. Plan dated overnight journeys to supplied destinations across the observation period as circumstances warrant. Use city exactly, YYYY-MM-DD, avoid conflicts, transition days, medical and family commitments. No obligation to travel. Include only plausible short episodes of sickness absence (one to seven days, no diagnosis or advice) while employed, never during a trip. Supply one combined list of trips and illnesses, all dates within the study. Use English descriptions. Synthetic data only."""


def inputs():
    p, changes = specification(CASE, DATA)
    old = read(ROOT / "environment.json")
    assert p.seed == old["seed"]
    dest = {}
    phases = {}
    for i, c in enumerate(old["contexts"]):
        if i:
            p = _change(p, *changes[i - 1][1:])
        pool = destination_pool(p)
        for t in pool:
            dest[t["city"]] = t["country"]
        n = _build_narrative(p, None, Path("."))
        phases[str(i)] = dict(
            **{
                k: c[k]
                for k in (
                    "start",
                    "role",
                    "home",
                    "template",
                    "work_city",
                    "employer",
                    "work_mode",
                    "transition",
                    "commute_minutes",
                    "commitments",
                    "interests",
                )
            },
            income_tier=p.income_tier,
            basics=[r["category"] for r in split_pool(p, n)[0]],
            social_roles=sorted(
                {
                    x["role"]
                    for x in c["registry"].values()
                    if x["type"] in ("personal", "family")
                }
            ),
        )
    if not dest:
        for city in p.locale_config.cities:
            if gazetteer.lookup(city) and all(
                city not in (q["home"], q["work_city"]) for q in phases.values()
            ):
                dest[city] = gazetteer.country_label(p.country_code)
    return dict(
        country=old["country"],
        age=old["age_at_start"],
        end=old["end"],
        phases=phases,
        destinations=dest,
    )


def run(live):
    c = client(live)
    data = inputs()
    save(ROOT / "facts-profile.json", data)
    import copy
    schema_for_run=copy.deepcopy(schema)
    schema_for_run["properties"]["phases"]=obj(**{k:context for k in data["phases"]})
    from datetime import date
    period=(date.fromisoformat(data["end"])-date.fromisoformat(data["phases"]["0"]["start"])).days+1
    prompt = PROMPT if 1095<=period<=1096 else PROMPT.replace("three-year", "dated")
    draft = ask(c, "life_story", "initial", prompt, data, schema_for_run, 6500)
    save(ROOT / "story-draft.json", draft)
    critique = ask(
        c,
        "life_story",
        "critique",
        """Review the synthetic narrative against the supplied facts and its transitions. Identify specific inconsistencies in chronology, activities, spending, social continuity, seasonal travel and availability. Respect uncommon but possible choices. No advice. Empty issues allowed.""",
        dict(facts=data, draft=draft),
        obj(issues=array(STR, 12)),
        1400,
    )
    save(ROOT / "story-critique.json", critique)
    final = draft
    if critique["issues"]:
        final = ask(
            c,
            "life_story",
            "refine",
            prompt
            + " Return the complete revised narrative. Make only grounded changes addressing valid concerns. Preserve other details.",
            dict(facts=data, draft=draft, critique=critique),
            schema_for_run,
            7000,
        )
    save(ROOT / "story.json", final)
    print(ID, len(final["trips"]), len(final["illnesses"]), len(critique["issues"]))


def durations(live):
    # Some models interpreted 'minutes' beside 'hour' as minutes past the hour.
    # Require a separate, unambiguous duration for every proposal.
    story = read(ROOT / "story.json")
    rows = {
        i + "_" + str(j): dict(
            title=r["title"],
            weekday=r["weekday"],
            start_hour=r["hour"],
            venue=r["venue"],
        )
        for i, p in story["phases"].items()
        for j, r in enumerate(p["routines"])
    }
    lengths = ask(
        client(live),
        "life_story",
        "durations",
        "How long is each proposed activity likely to LAST? Supply elapsed duration in minutes for each. Keep the end at or before 23:00. Avoid impractical lengths given the person's routine.",
        dict(activities=rows, context=read(ROOT / "facts-profile.json")),
        obj(**{k: enum(["30", "45", "60", "75", "90", "105", "120"]) for k in rows}),
        1000,
    )
    save(ROOT / "durations.json", lengths)


if __name__ == "__main__":
    run("--live" in sys.argv)
    durations("--live" in sys.argv)
