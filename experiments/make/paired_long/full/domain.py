"""Cross-domain critique followed by independent edit selection and verification."""

import gc
import sys
from datetime import timedelta as TD

from paired_long.base import ID, ROOT, STR, array, ask, client, enum, obj, read, save
from paired_long.expanded.behaviour import DECISION
from paired_long.expanded.communication import blocks
from paired_long.full.evidence import dt, gather, load, slots

LEGEND = """All input is fictional data. Review personal histories across the life phases, rather than individual records in isolation. Phase indices start at zero. Each R groups one personal activity in a phase and venue, showing occurrence count, first and last dates, hours and companion roles. O is a group of online orders by phase, seller and category with total and sample dates. C shows a call (date,start,end rounded up,relationship,direction,concurrent activities,available starts). T is a transaction on a travel date (day,category,payee,amount,trip window with destination,available alternative dates). Charges may be automatic, online, on departure or after returning. Only physical transactions clearly conflicting with a trip warrant moving. Overlapping calls may be fine e.g. while walking. Some activities can occur during a break. Missing information alone is never evidence of a fault. A phase change alone does not force changes in leisure or relationships. Do not treat atypical choices as errors or invent facts. Be concise."""
CRITIC = (
    LEGEND
    + """ Identify specific problems or missed opportunities for making this person's routines more credible in light of role changes, home, spending, social ties, interests, absences and travel. Include all convincing cases. Look at transitions across phases and repeated patterns, fitness, care, study, health appointments, leisure, communication, retail and travel. Assess timing interactions between calls and commitments and provide short reasons. Group common concerns by listing their keys together. Report uncertainty. Return empty lists if appropriate."""
)
EDIT = (
    LEGEND
    + """ You are the editor. Independently evaluate each concern, using only the actual history. Choose substantive improvements where appropriate. No quota. Available edits:
* For C choose a more practical start time HH:MM from the listed options, preserving the day, contact and duration. Respect the social context, especially working hours and the nature of the activity. Do not move merely because of an overlap.
* For T move a clearly incompatible local purchase to a listed date YYYY-MM-DD. For O replace an implausible retailer with an appropriate one from the person's country for the same goods if supported. No price or item changes.
* For R correct a mismatch between the activity and the venue, timing or person's interests by changing the activity to a credible alternative at those same times and that place. Preserve any companions. Avoid arbitrary rewording, adding speculative details and changing family, school or healthcare obligations. You can instead remove implausible guest participation by role from optional personal activities using drop_guest. Never remove an activity as a shortcut.
* H keys are optional free periods at home near a transition or journey. You may introduce a fitting personal activity taking 45 minutes at the given date and time only where it meaningfully connects to records in the person's history. Provide a natural title. No fictional outcome, medical facts or obligations. Do not add generic filler, repeated items, or merely more detail. Leave it empty when not justified. For all operations give a concrete reason grounded in evidence. Report concerns without a suitable change separately."""
)
CHECK = (
    LEGEND
    + """ Verify each proposal for this synthetic history against the supplied context. Approve only changes with specific and persuasive evidence of improved contextual fit. Reject changes that create implausible alternatives, lose important facts, contradict related records or just add descriptive text. New personal activities are permitted if consistent with existing facts and routines. An email, a purchase or a call during a busy day can be valid. A purchase near the edge of a trip might be at home. If in doubt reject."""
)


def candidates(ds, env, arm):
    summary, idx, busy = gather(ds, env)
    days = set()
    for i, c in enumerate(env["contexts"]):
        for a, b in c["blocked"]:
            days.update(
                str((dt(a) + TD(days=j)).date())
                for j in range((dt(b) - dt(a)).days + 1)
            )
    for d, kind in [(p["start"], p["transition"]) for p in summary["phases"][1:]] + [
        (p[0], "before journey to " + p[2]) for p in summary["trips"]
    ]:
        for off in (
            [-3, -2, -1] if kind.startswith("before") else [-5, -2, 2, 5, 8, 12, 16, 20]
        ):
            day = str((dt(d) + TD(days=off)).date())
            if day in days or day < env["contexts"][0]["start"] or day > env["end"]:
                continue
            free = slots(day, 45, busy[day], lo=18, hi=22)
            if free:
                h = free[len(free) // 2]
                idx["H" + str(len(idx))] = dict(
                    kind="home", nodes=[], data=[day, h, kind, d]
                )
    return summary, idx


def run(c, arm):
    p = ROOT / arm / ID
    data = p / "cross-input.json"
    if not data.exists():
        env = read(
            ROOT / ("planning-context.json" if arm == "LLM" else "environment.json")
        )
        import time

        for _ in range(120):
            if (p / "intermediate.nq").exists():
                break
            time.sleep(3)
        graph = load(p / "intermediate.nq")
        summary, idx = candidates(graph, env, arm)
        save(data, dict(summary=summary, items=idx))
        del graph
        gc.collect()
    raw = read(data)
    idx = raw["items"]
    summary = raw["summary"]
    items = {k: t["data"] for k, t in idx.items()}
    review = ask(
        c,
        "life_review",
        arm,
        CRITIC
        + " H keys give free evenings near transitions or trips. Identify opportunities only if grounded in the history.",
        dict(history=summary, items=items),
        obj(
            concerns=array(obj(keys=array(STR, 200), issue=STR), 80),
            uncertainties=array(STR, 20),
        ),
        6100,
    )
    save(p / "cross-critique.json", review)
    result = ask(
        c,
        "life_edit",
        arm,
        EDIT,
        dict(history=summary, items=items, review=review),
        obj(
            edits=dict(
                type="array",
                items=obj(
                    key=STR,
                    action=enum(
                        [
                            "time",
                            "date",
                            "retailer",
                            "activity",
                            "drop_guest",
                            "add_home",
                        ]
                    ),
                    value=STR,
                    reason=STR,
                ),
            ),
            other_concerns=dict(type="array", items=STR),
        ),
        6900,
        judge=True,
    )
    save(p / "cross-edit.json", result)
    trace = []
    pending = {}
    valid = {
        "time": "call",
        "date": "payment",
        "retailer": "orders",
        "activity": "routine",
        "drop_guest": "routine",
        "add_home": "home",
    }
    for row in result["edits"]:
        t = dict(row, accepted=False)
        trace.append(t)
        k = t["key"]
        value = t["value"]
        action = t["action"]
        if (
            k not in idx
            or k in pending
            or idx[k]["kind"] != valid[action]
            or not value.strip()
            or len(value) > 110
            or (action in ["date", "time"] and value not in idx[k]["data"][-1])
        ):
            t["veto"] = "invalid target, duplicate or unoffered value"
        else:
            pending[k] = t
    for j, group in blocks(pending, 18):
        verdict = ask(
            c,
            "life_verify",
            arm + str(j),
            CHECK,
            dict(
                history=summary,
                proposals={
                    k: dict(
                        context=idx[k]["data"], action=r["action"], candidate=r["value"]
                    )
                    for k, r in group.items()
                },
            ),
            obj(**{k: DECISION for k in group}),
            4000,
            judge=True,
        )
        for k, v in verdict.items():
            pending[k]["verification"] = v["reason"]
            pending[k]["accepted"] = v["approved"]
    save(p / "cross-reviewed.json", trace)
    print(
        arm,
        "proposed",
        len(trace),
        "approved",
        sum(r["accepted"] for r in trace),
        flush=True,
    )


if __name__ == "__main__":
    c = client("--live" in sys.argv)
    for arm in ["Rule", "LLM"]:
        run(c, arm)
