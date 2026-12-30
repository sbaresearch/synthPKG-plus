"""Read the cohort specification and construct profiles for the dated generator."""
import re
import sys
from dataclasses import replace
from datetime import date, time
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from privpkg.config.generation_config import DEFAULT_GEN_CONFIG
from privpkg.config.locale_config import get_locale
from privpkg.generator.personas import PersonaFactory

DEFAULT_CONFIG = Path(__file__).with_name("config") / "longitudinal.yaml"


class _UniqueLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        if len(result) != len(node.value):
            raise ValueError(f"Repeated YAML key near line {node.start_mark.line + 1}")
        return result


def fields(obj, required, optional=()):
    if not isinstance(obj, dict):
        raise ValueError("Expected a mapping")
    missing = set(required) - obj.keys()
    extra = obj.keys() - set(required) - set(optional)
    if missing or extra:
        raise ValueError(f"Missing keys {sorted(missing)}, unexpected keys {sorted(map(str, extra))}")


def day(value):
    if type(value) is date:
        return value
    if isinstance(value, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", value):
        return date.fromisoformat(value)
    raise ValueError(f"Expected a YYYY-MM-DD date, got {value!r}")


def positive(value, name):
    if type(value) is not int or value <= 0:
        raise ValueError(f"{name} must be a positive integer")


def strings(items, name):
    if not isinstance(items, list) or not all(isinstance(s, str) and s.strip() for s in items):
        raise ValueError(f"{name} must be a list of names")
    return items


def _settings(data):
    fields(data, ["calendar", "communication", "additional_meeting_caps"])
    cal, com = data["calendar"], data["communication"]
    fields(cal, ["venue_aware"], ["personal_routines", "school_break_months",
           "return_gap_minutes", "fallback_venues", "venue_hours", "activity_venues",
           "proposal_max_shift_minutes", "proposal_last_hour"])
    fields(com, [], ["persistent_contacts", "meeting_followups_per_year"])
    if cal["venue_aware"] is not True:
        raise ValueError("Dated generation requires venue_aware: true")
    for section, key in [(cal, "personal_routines"), (com, "persistent_contacts")]:
        if key in section and type(section[key]) is not bool:
            raise ValueError(f"{key} must be true or false")
    for section, key in [(cal, "return_gap_minutes"), (com, "meeting_followups_per_year")]:
        if key in section and (type(section[key]) is not int or section[key] < 0):
            raise ValueError(f"{key} must be a non-negative integer")
    for key, lo, hi in (("proposal_last_hour", 1, 23), ("proposal_max_shift_minutes", 0, 1440)):
        if key in cal and (type(cal[key]) is not int or not lo <= cal[key] <= hi):
            raise ValueError(f"{key} must be an integer in the range {lo} through {hi}")
    months = cal.get("school_break_months", [])
    if not isinstance(months, list) or any(type(m) is not int or not 1 <= m <= 12 for m in months):
        raise ValueError("school_break_months must contain month numbers 1 to 12")
    for key in ("fallback_venues", "venue_hours", "activity_venues"):
        if not isinstance(cal.get(key, {}), dict):
            raise ValueError(f"{key} must be a mapping")
    for name in cal.get("fallback_venues", {}).values():
        if not isinstance(name, str) or not name.strip() or re.search(r"[{}]", name.replace("{city}", "")):
            raise ValueError("Use venue names with an optional {city} placeholder")
    for places in cal.get("activity_venues", {}).values():
        if not strings(places, "activity_venues"):
            raise ValueError("Empty activity venue list")
    for hours in cal.get("venue_hours", {}).values():
        if len(strings(hours, "venue_hours")) != 2 or time.fromisoformat(hours[0]) >= time.fromisoformat(hours[1]):
            raise ValueError("Specify increasing venue opening and closing times")
    caps = data["additional_meeting_caps"]
    if not isinstance(caps, list):
        raise ValueError("additional_meeting_caps must be a list")
    for cap in caps:
        fields(cap, ["pattern", "cap"])
        positive(cap["cap"], "cap")
        if not isinstance(cap["pattern"], str):
            raise ValueError("Expected a meeting pattern")
        try:
            re.compile(cap["pattern"])
        except re.error as exc:
            raise ValueError(f"Invalid meeting pattern: {exc}") from exc
    cfg = DEFAULT_GEN_CONFIG
    calendar = {**cfg.calendar, **cal}
    for key in ("fallback_venues", "venue_hours", "activity_venues"):
        calendar[key] = {**cfg.calendar[key], **cal.get(key, {})}
    meeting = cfg.realism["meeting_caps"]
    return replace(cfg, calendar=calendar, communication={**cfg.communication, **com},
                   realism={**cfg.realism, "meeting_caps": {
                       **meeting, "kinds": caps + meeting["kinds"]}})


def load_config(path=DEFAULT_CONFIG):
    data = yaml.load(Path(path).read_text(encoding="utf-8"), Loader=_UniqueLoader)
    fields(data, ["observation", "settings", "profiles"], ["illustration"])
    window = data["observation"]
    fields(window, ["start", "end"])
    start, end = day(window["start"]), day(window["end"])
    if start >= end:
        raise ValueError("Observation end must be after start")
    if not isinstance(data["profiles"], list) or not data["profiles"]:
        raise ValueError("Provide at least one profile")
    _settings(data["settings"])
    if "illustration" in data:
        example = data["illustration"]
        fields(example, ["profile", "date", "until"])
        positive(example["profile"], "illustration.profile")
        if example["profile"] > len(data["profiles"]) or not start <= day(example["date"]) <= end:
            raise ValueError("Illustration must reference a profile and date in the study")
        if not isinstance(example["until"], str):
            raise ValueError("Quote the illustration time as HH:MM")
        time.fromisoformat(example["until"])
    return data


def _housing(tenure, minutes):
    if tenure not in ("rental", "shared", "owned"):
        raise ValueError(f"Unknown housing tenure {tenure!r}")
    positive(minutes, "commuting minutes")


def _changes(profile, person, start, end):
    home, employer, last = person.home_city, person.employer, start
    events = []
    changes = profile.get("changes", [])
    if not isinstance(changes, list):
        raise ValueError("changes must be a list")
    for event in changes:
        if not isinstance(event, dict) or not {"kind", "date"} <= event.keys():
            raise ValueError("Each change requires kind and date")
        when, kind = day(event["date"]), event["kind"]
        if not last < when <= end:
            raise ValueError("Change dates must increase and fall within the observation period")
        last = when
        args = {k: v for k, v in event.items() if k not in ("kind", "date")}
        if any(not isinstance(v, str) or not v.strip() for k, v in args.items() if k != "minutes"):
            raise ValueError(f"Invalid value in {kind} on {when}")
        if kind == "move":
            fields(args, ["home", "tenure", "minutes"])
            _housing(args["tenure"], args["minutes"])
            if args["home"] == home:
                raise ValueError("Move requires a different home location")
            home = args["home"]
        elif kind == "retire":
            fields(args, ["tier"])
            if not employer:
                raise ValueError("Retirement requires an existing employer")
            employer = ""
        elif kind in ("start_job", "job_change"):
            fields(args, ["employer", "job_title", "mode", "tier"], ["template", "sector"])
            if bool(employer) != (kind == "job_change") or args["employer"] == employer:
                raise ValueError(f"{kind} is incompatible with the previous employer")
            if args["mode"] not in ("onsite", "remote", "hybrid"):
                raise ValueError("Unknown working arrangement")
            if "template" in args and args["template"] not in person.generation_config.archetypes:
                raise ValueError("Unknown new profile template")
            if kind == "start_job" and "template" not in args:
                raise ValueError("start_job requires a new employed template")
            employer = args["employer"]
        else:
            raise ValueError(f"Unsupported change: {kind}")
        if "tier" in args and args["tier"] not in person.locale_config.apartment_profiles:
            raise ValueError(f"Unknown income tier {args['tier']!r}")
        events.append((when, kind, args))
    return events


def _periods(entries, start, end):
    if not isinstance(entries, list):
        raise ValueError("periods must be a list")
    result, ids, commute = [], set(), []
    for item in entries:
        base = ["id", "kind", "name", "start", "end"]
        if not isinstance(item, dict) or item.get("kind") not in ("study", "treatment", "vehicle"):
            raise ValueError("A period must describe study, treatment or a vehicle")
        kind = item["kind"]
        if kind == "vehicle":
            fields(item, base + ["use_for_commute"])
            if type(item["use_for_commute"]) is not bool:
                raise ValueError("use_for_commute must be true or false")
        else:
            fields(item, base + ["provider", "interval_days", "notice_days"] +
                   (["level"] if kind == "study" else []))
            positive(item["interval_days"], "interval_days")
            if type(item["notice_days"]) is not int or item["notice_days"] < 0:
                raise ValueError("notice_days must be non-negative")
            strings([item["provider"]], "provider")
            if kind == "study":
                strings([item["level"]], "level")
        strings([item["id"], item["name"]], "period id and name")
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", item["id"]) or item["id"] in ids:
            raise ValueError("Period IDs must be unique alphanumeric names with optional - or _")
        ids.add(item["id"])
        a, b = day(item["start"]), day(item["end"])
        if not start <= a <= b <= end:
            raise ValueError("Period lies outside the observation window or ends before it starts")
        if kind != "vehicle" and item["notice_days"] > (b - a).days:
            raise ValueError("Notice must not exceed the length of the period")
        if kind == "vehicle" and item["use_for_commute"]:
            if any(a <= right and left <= b for left, right in commute):
                raise ValueError("Only one vehicle can be assigned to a commute")
            commute.append((a, b))
        result.append(dict(item, start=str(a), end=str(b)))
    return result


def specification(i, data=None):
    """Build one profile from the configuration, leaving all activity choices to SynthPKG+."""
    if data is None:
        data = load_config()
    if type(i) is not int or not 1 <= i <= len(data["profiles"]):
        raise ValueError(f"Unknown profile number {i}")
    row = data["profiles"][i - 1]
    fields(row, ["locale", "profile", "seed", "housing", "commute_minutes"],
           ["changes", "age_range", "job_title", "hobbies", "clubs", "periods"])
    start, end = (day(data["observation"][k]) for k in ("start", "end"))
    cfg = _settings(data["settings"])
    template, cc = row["profile"], row["locale"]
    if not isinstance(cc, str) or not re.fullmatch("[A-Z]{2}", cc):
        raise ValueError("Use a two-letter upper-case locale code")
    if not isinstance(template, str) or template not in cfg.archetypes:
        raise ValueError(f"Unknown profile template {template!r}")
    if type(row["seed"]) is not int:
        raise ValueError("Expected an integer seed")
    _housing(row["housing"], row["commute_minutes"])
    if "age_range" in row:
        ages = row["age_range"]
        if not isinstance(ages, list) or len(ages) != 2 or any(type(a) is not int for a in ages) or not 0 <= ages[0] <= ages[1]:
            raise ValueError("age_range needs two ordered, nonnegative integer ages")
        cfg = replace(cfg, age_ranges={**cfg.age_ranges, template: ages})
    # The dated generator requires a shared start date and city-level locations.
    timeline = dict(cfg.timeline, anchor_date=str(start), window_days=(end - start).days,
                    birthday_base_year=start.year, persona_offset_max_days=0, use_osm=False,
                    housing_tenure=row["housing"], journey_minutes=row["commute_minutes"])
    if "hobbies" in row or "clubs" in row:
        timeline["leisure_plans"] = [{k: strings(row.get(k, []), k) for k in ("hobbies", "clubs")}]
    if "periods" in row:
        timeline["dated_periods"] = _periods(row["periods"], start, end)
    cfg = replace(cfg, timeline=timeline)
    p = PersonaFactory(seed=row["seed"], locale_config=get_locale(cc), generation_config=cfg).generate(template)
    p.id = f"long{i:02}"
    p.commute_duration_s = 60 * row["commute_minutes"]
    if "job_title" in row:
        p.job_title = strings([row["job_title"]], "job_title")[0]
    return p, _changes(row, p, start, end)


def variants(count):
    """One history per prefix, preserving the original filenames for the study."""
    for step in range(count + 1):
        yield step, ("history" if step == count else "unchanged" if not step
                     else "first_only" if step == 1 else f"through_{step}")


def folders(root, cases=None):
    if cases is None:
        result = sorted((p.parent for p in root.glob("long*/design.json")
                         if re.fullmatch(r"long\d+", p.parent.name)),
                        key=lambda p: int(p.name[4:]))
    else:
        result = [root / f"long{i:02}" for i in cases]
    if not result:
        raise ValueError(f"No generated profiles in {root}")
    return result
