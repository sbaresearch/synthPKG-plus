"""Common inputs and provider client for the aligned longitudinal pilot."""

import hashlib
import json
import os
from collections import Counter
from pathlib import Path

import privpkg.namespaces as ns
from privpkg.generator.calendar import recurring_series
from privpkg.generator.contacts import role_kind

import full_behaviour as fb
from journal.common import read, save
from longitudinal_design import load_config, specification
from paired100.run import AuditClient

P, S, NG = ns.PRIVPKG, ns.SCHEMA, ns.NAMED_GRAPHS

HERE = Path(__file__).resolve().parent
CFG = read(HERE / "pilot.json")
CFG["configuration"] = os.environ.get("PKG_SCENARIOS", CFG["configuration"])
DATA = load_config(HERE.parent / CFG["configuration"])
CASE = int(os.environ.get("LONG_CASE", CFG["profile"]))
ID = f"long{CASE:02}"
ROOT = Path(
    os.environ.get("LONG_PILOT_OUTPUT", HERE.parents[2] / "runs/long-paired-v2" / ID)
)
if ROOT.name != ID:
    raise ValueError("Output directory must match current case")
MINI = fb.mini.MODEL
OPUS = fb.cross.OPUS


def client(live=False):
    fb.CAP = min(12, CFG["max_usd"], float(os.environ.get("PKG_STUDY_LIMIT", "12")))
    from paired_long.budget import BatchMeter

    return AuditClient(BatchMeter(ROOT / "provider", live))


def ask(c, step, key, prompt, data, schema, limit=2500, judge=False, astra=False):
    root = ROOT / "calls" / step / key
    root.mkdir(exist_ok=True, parents=True)
    c.local.root = root
    c.local.step = step
    user = json.dumps(
        data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str
    )
    if judge:
        req = dict(
            model=OPUS,
            max_tokens=limit,
            system=prompt,
            messages=[dict(role="user", content=user)],
            output_config=dict(
                effort="medium", format=dict(type="json_schema", schema=schema)
            ),
        )
    else:
        req = dict(
            model=fb.cross.ASTRA if astra else MINI,
            store=False,
            max_output_tokens=limit,
            instructions=prompt,
            input=user,
            reasoning=dict(effort="low" if astra else "none"),
            text={
                "format": dict(
                    type="json_schema", name=step, strict=True, schema=schema
                )
            },
        )
    res = c.call(req)
    save(root / "answer.json", res)
    return res


def obj(**kw):
    return dict(
        type="object", properties=kw, required=list(kw), additionalProperties=False
    )


STR = {"type": "string"}


def enum(values):
    return dict(type="string", enum=list(values))


def array(items, n):
    return dict(type="array", items=items, maxItems=n)


def yms(a, b):
    return [
        f"{t // 12:04}-{t % 12 + 1:02}"
        for t in range(int(a[:4]) * 12 + int(a[5:7]) - 1, int(b[:4]) * 12 + int(b[5:7]))
    ]


def ctx_for(env, when, step):
    return max(
        i
        for i, phase in enumerate(env["contexts"][: step + 1])
        if phase["start"] <= when
    )


def card(phase):
    return {
        k: v
        for k, v in phase.items()
        if k not in ("blocked", "appointments", "holidays", "lookup", "registry")
    }


def build_inputs():
    from privpkg.generator.longitudinal import plan
    from privpkg.offline import activate

    activate()
    p, changes = specification(CASE, DATA)
    h = plan(p, changes)
    phases = []
    numbers = {}
    for cs in h.contexts:
        q = cs.persona
        b = cs.state.backbone
        reg = sorted(
            cs.state.registry, key=lambda x: (-float(x["tie_weight"]), str(x["uri"]))
        )
        work = {}
        lookup = {}
        all_contacts = {}
        roles = Counter()
        for x in reg:
            full = str(x["uri"])
            k = numbers.setdefault(full, "c" + str(len(numbers) + 1))
            kind = role_kind(x["role"])
            all_contacts[k] = dict(name=x["name"], role=x["role"], type=kind, uri=full)
            if kind == "work" and x["layer"] in ("friend", "acquaintance"):
                roles[x["role"]] += 1
                work[k] = x["role"]
                lookup[k] = full
        phases.append(
            dict(
                template=q.archetype,
                onsite_pattern=q.generation_config.realism.get(
                    "in_person_meeting_pattern", "$^"
                ),
                start=str(cs.start),
                transition=cs.kind,
                role=q.job_title,
                employer=q.employer,
                work_city=q.city,
                work_mode=q.work_mode,
                home=q.home_city,
                tenure=q.generation_config.timeline["housing_tenure"],
                commute_minutes=q.commute_duration_s // 60,
                contacts=work,
                registry=all_contacts,
                lookup=lookup,
                commitments=[
                    x for x in recurring_series(q) if x.get("category") == "personal"
                ],
                work_routines=[
                    x
                    for x in recurring_series(q)
                    if x.get("category", "work") == "work"
                ],
                personal_options=[
                    x["title"]
                    for x in cs.state.narrative.meetings
                    if x.get("category") == "personal"
                    and x["title"] in q.generation_config.calendar["activity_venues"]
                ],
                interests=list(q.entertainment_preferences or []),
                school_breaks=q.generation_config.calendar["school_break_months"],
                reference_meeting_range=q.generation_config.calendar[
                    "meeting_count_90days"
                ][q.archetype],
                blocked=[[str(x), str(y)] for x, y in b.blocked_ranges],
                appointments=[[str(x), str(y)] for x, y in b.appointment_intervals],
                holidays=sorted(map(str, b.holidays)),
            )
        )
        print(
            cs.start,
            q.employer,
            work,
            phases[-1]["personal_options"],
            len(b.trips),
            len(b.blocked_ranges),
            flush=True,
        )
    env = dict(
        id=p.id,
        seed=p.seed,
        country=p.country_code,
        age_at_start=p.age,
        contexts=phases,
        end=str(h.end),
        config_hash=hashlib.sha256(
            (HERE.parent / CFG["configuration"]).read_bytes()
        ).hexdigest(),
    )
    save(ROOT / "environment.json", env)


if __name__ == "__main__":
    build_inputs()
