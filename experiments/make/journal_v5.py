"""Opt-in v5 for matched S/P generation. Never infer series IDs from written titles."""

import re
from dataclasses import replace

from privpkg.generator.calendar import identified_series, recurring_series

# Input contract supports explicit local clock readings. Deliberately leave
# dates, free-form relative time and separate deadlines to other checks.
_TOKEN = re.compile(
    r"(?<![\d:])(\d{1,2}):(\d{2})(?::\d\d)?(?:\s*(am|pm)\b)?(?![\d:])", re.I
)
_BETWEEN = re.compile(r"\s*(?:to|until|through|[-–—])\s*", re.I)
_PLACEHOLDER = {
    "na",
    "none",
    "null",
    "unknown",
    "untitled",
    "tbd",
    "tba",
    "notavailable",
    "notapplicable",
    "nosubject",
    "notitle",
    "undefined",
    "placeholder",
}


def prepare(p, plan):
    cfg = p.generation_config
    p = replace(
        p,
        generation_config=replace(
            cfg, calendar=dict(cfg.calendar, explicit_series=True)
        ),
    )
    catalog = identified_series(recurring_series(p))
    if any(s["series_id"] == "ad_hoc" for s in catalog):
        raise ValueError("Reserved series ID")
    return p, dict(plan, journal_version=5, series=catalog)


def enabled(plan):
    return plan.get("journal_version") == 5


def title_ok(text):
    label = "".join(ch for ch in text.casefold() if ch.isalnum())
    return bool(label) and label not in _PLACEHOLDER


def copied_placeholder(original, replacement, calendar_title):
    if not title_ok(calendar_title) and original != replacement:
        return True
    # Reject invitation stems with no meaningful subject, including "to / with Sam".
    match = re.match(
        r"^\s*(?:invitation|invite|reminder)\s*(?:to\b|for\b|:)\s*(.*)$",
        replacement,
        re.I,
    )
    if not match:
        return False
    subject = re.split(r"\s+(?:with|on|at)\s+|\s+\(", match[1], maxsplit=1, flags=re.I)[
        0
    ]
    return not title_ok(subject)


def _clock(m):
    h, mins, suffix = m.groups()
    if (
        m[0].count(":") != 1
        or int(mins) >= 60
        or int(h) > 23
        or (suffix and not 1 <= int(h) <= 12)
    ):
        return None
    h = int(h) if not suffix else int(h) % 12 + 12 * (suffix.lower() == "pm")
    return f"{h:02}:{mins}"


def times(text):
    """Empty tuple for no explicit time, None for ambiguous or malformed times."""
    matches = list(_TOKEN.finditer(text))
    if not matches:
        # A "1:1" meeting describes attendance, not a local clock reading.
        return None if re.search(r"\b(?!1:1\b)\d{1,2}:\d", text) else ()
    values = tuple(_clock(m) for m in matches)
    if None in values:
        return None
    if len(matches) == 1:
        return values
    if len(matches) != 2:
        return None
    a, b = matches
    connector = text[a.end() : b.start()]
    if not (
        _BETWEEN.fullmatch(connector)
        or (
            re.search(r"\bbetween\s*$", text[: a.start()], re.I)
            and connector.strip().casefold() == "and"
        )
    ):
        return None
    # Do not infer the AM/PM of an omitted endpoint.
    if bool(a[3]) != bool(b[3]):
        return None
    return values


def clock_status(text, event):
    stated = times(text)
    if not stated:
        return "missing"
    expected = (event["start"][11:16], event["end"][11:16])
    return "pass" if stated == expected[: len(stated)] else "flag"


def time_veto(original, replacement, event):
    """Reject unsupported times and prevent shortening an already grounded interval."""
    before, after = times(original), times(replacement)
    if after is None or clock_status(replacement, event) == "flag":
        return "unverified time"
    if before and not after:
        return "removed time"
    if (
        before
        and len(before) == 2
        and len(after) < 2
        and clock_status(original, event) == "pass"
    ):
        return "removed scheduled end"
    return None


def series_for(plan, row):
    sid = row.get("series_id")
    if sid is None:
        return []
    found = [s for s in plan["series"] if s["series_id"] == sid]
    if len(found) != 1 or row["kind"] != "meeting":
        raise ValueError("Invalid series reference")
    return found
