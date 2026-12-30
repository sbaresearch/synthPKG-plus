"""Descriptive preflight and same-profile comparisons, with explicit denominators."""

from . import behaviour, measure, planning, repair, setting
from .common import read, save, table


def summarise(rows, plan, conditioning=(), **info):
    score = behaviour.assess(rows, plan, conditioning)
    d = score["descriptives"]
    result = {
        **info,
        "meetings": d["meetings"],
        "concurrent_pairs": d["overlap_pairs"],
        "trip_pairs": d["trip_pairs"],
        "invitations": d["invitations"],
        "exactly_24h": d["lead_24h"],
        "distinct_leads": d["distinct_lead_times"],
        "physical_sites": len(d["places"]),
        "physical_visits": sum(d["places"].values()),
        "office": d["places"].get("office", 0),
        "campus": d["places"].get("campus", 0),
        "contacts": len(d["contacts"]),
        "returning": d["returning_contacts"],
        "contact_meetings": d["contact_meetings"],
        "meetings_without_contact": d["meetings"] - d["contact_meetings"],
        "repeat_share": d["recurrent_share"],
        "named_without_contact": d["named_participants_without_links"],
    }
    for rule in behaviour.RULES:
        c = score["rules"][rule]
        result[rule + "_flag"] = c.get("flag", 0)
        result[rule + "_assessed"] = c.get("pass", 0) + c.get("flag", 0)
        result[rule + "_missing"] = c.get("missing", 0)
    return result


def generation_audit(out):
    """Same 20 S scheduling seeds only. No language model or confirmation analysis."""
    data = []
    for key in planning.profiles():
        p, basic = planning.setup(key, 12)
        revised, plan = setting.prepare(p, basic)
        for rep in range(1, 11):
            for version, person, inputs in [
                ("original", p, basic),
                ("current", revised, plan),
            ]:
                raw = planning.rule_records(person, inputs, 72000 + rep)
                planning.validate(raw, inputs)
                rows = [r for r in raw if r["kind"] not in ("health", "sensor")]
                data.append(
                    summarise(
                        rows,
                        plan,
                        raw,
                        profile=key,
                        seed=72000 + rep,
                        generator=version,
                    )
                )
    table(out / "rule-regression.csv", data)
    for version in ("original", "current"):
        subset = [r for r in data if r["generator"] == version]
        print(
            version,
            {
                k: sum(row[k] for row in subset)
                for k in [
                    "invitations",
                    "exactly_24h",
                    "physical_visits",
                    "office",
                    "campus",
                    "weekend_flag",
                    "overlap_flag",
                    "hours_flag",
                    "away_flag",
                    "travel_assessed",
                    "travel_flag",
                    "role_place_flag",
                ]
            },
        )


def compare(previous, current, out):
    data = []
    replay = {}
    for arm in ["S", "P"]:
        k = "DE-frequent_traveler_" + arm + "_01"
        plan = read(current / k / "profile.json")
        old = read(previous / k / "profile.json")
        for field in (
            "age",
            "city",
            "job",
            "profile",
            "work_mode",
            "contacts",
            "commitments",
            "start",
            "end",
        ):
            if old[field] != plan[field]:
                raise ValueError("unmatched " + field)
        # Isolate a change of repair method from a change of the generated input.
        original = read(previous / k / "initial/records.json")
        restored, log = repair.resolve(old, original)
        before, after = [
            measure.evaluate(old, r, measure.graph(old, r))
            for r in (original, restored)
        ]
        replay[arm] = dict(
            decisions=log,
            findings_before=len(before["shacl"]),
            findings_after=len(after["shacl"]),
            before=behaviour.assess(original, plan)["rules"]["visit_link"],
            after=behaviour.assess(restored, plan)["rules"]["visit_link"],
            evidence_preserved=before["evidence"] == after["evidence"],
        )
        for group, folder, versions in [
            ("original", previous, ["initial", "revised"]),
            ("current", current, ["initial", "structural", "model", "revised"]),
        ]:
            for version in versions:
                directory = folder / k / version
                rows = read(directory / "records.json")
                score = read(directory / "scores.json")
                record = summarise(
                    rows,
                    plan,
                    read(folder / k / "schedule.json"),
                    arm=arm,
                    generator=group,
                    version=version,
                    shapes=len(score["shacl"]),
                    meeting_evidence=score["evidence"]["meeting_ok"],
                    trip_evidence=score["evidence"]["trip_ok"],
                )
                data.append(record)
    table(out / "pilot-comparison.csv", data)
    save(out / "fixed-input-repair.json", replay)
    return data
