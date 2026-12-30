"""Allocate call proposals against the completed day before exporting a person's records."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta

from rdflib import RDF, Literal

from privpkg.namespaces import PRIVPKG as P
from privpkg.namespaces import SCHEMA as S


def point(g, n, p):
    v = str(g.value(n, p) or "")
    return datetime.fromisoformat(v[:19]) if "T" in v else None


def occupied(g, person):
    """Timed obligations and journeys. A trip's date range is context, not continuous attendance."""
    result = defaultdict(list)

    def block(a, b, kind):
        if not a or not b or b <= a:
            return
        while a < b:
            until = min(b, a.replace(hour=0, minute=0, second=0) + timedelta(days=1))
            result[a.date()].append((a, until, kind))
            a = until

    # Each projection normally holds just one persona. Scope merged datasets to the owner.
    single = len(set(g.subjects(P.hasCall, None))) <= 1
    events = (
        set(g.subjects(RDF.type, S.Event))
        if single
        else set(g.objects(person, P.hasEvent))
    )
    for n in events:
        a, b = point(g, n, S.startDate), point(g, n, S.endDate)
        if (
            str(g.value(n, P.eventCategory)) == "travel"
            and a
            and b
            and a.date() != b.date()
        ):
            continue
        block(a, b, "activity")
    for n in g.objects(person, P.hasLocationVisit):
        if str(g.value(n, P.visitPurpose)) in ("commute_depart", "travel_depart"):
            dest = g.value(n, P.arrivalVisit)
            if dest:
                block(point(g, n, S.startDate), point(g, dest, S.startDate), "journey")
    return result


def coordinate(g, person, settings):
    cfg = settings.get("call_placement", {})
    if not cfg.get("enabled", False):
        return {}
    busy = occupied(g, person)
    lo, hi = cfg["hours"]
    step = cfg["step_minutes"]
    buffer = timedelta(minutes=cfg["buffer_minutes"])
    if not (0 <= lo < hi <= 24 and 1 <= step <= 60 and buffer >= timedelta(0)):
        raise ValueError("Invalid call placement settings")
    roles = {r.casefold() for r in cfg.get("office_roles", [])}
    opening, closing = cfg["office_hours"]
    stats = Counter()

    def free(a, b, day, pad):
        return all(b + pad <= s or a - pad >= t for s, t, _ in busy[day])

    pending = []
    for n in g.objects(person, P.hasCall):
        t = point(g, n, S.startDate)
        seconds = int(g.value(n, P.callDuration) or 0)
        if t and seconds > 0:
            pending.append((t, str(n), n, timedelta(seconds=seconds)))
    todo = []
    for t, _, n, length in sorted(pending):
        stats["proposed"] += 1
        if free(t, t + length, t.date(), timedelta(0)):
            busy[t.date()].append((t, t + length, "call"))
        else:
            todo.append((t, n, length))
    for t, n, length in todo:
        day = t.date()
        contact = g.value(n, P.callWith)
        role = str(g.value(contact, P.contactRole) or "").casefold() if contact else ""
        office = role in roles and str(g.value(n, P.callDirection)) == "outgoing"
        midnight = t.replace(hour=0, minute=0, second=0)

        def score(x):
            outside = office and (
                x.hour < opening or x + length > midnight + timedelta(hours=closing)
            )
            return (outside, abs(x - t), x)

        options = [
            midnight + timedelta(minutes=m) for m in range(60 * lo, 60 * hi, step)
        ]
        for gap in (buffer, timedelta(0)):
            target = min(
                (
                    x
                    for x in options
                    if x + length <= midnight + timedelta(hours=hi)
                    and free(x, x + length, day, gap)
                ),
                key=score,
                default=None,
            )
            if target:
                break
        if target is None:
            # Never lose a record or change the day to conceal an unresolved collision.
            stats["unresolved"] += 1
            busy[day].append((t, t + length, "unplaced call"))
            continue
        old = g.value(n, S.startDate)
        g.set(
            (
                n,
                S.startDate,
                Literal(target.isoformat() + str(old)[19:], datatype=old.datatype),
            )
        )
        busy[day].append((target, target + length, "call"))
        stats["rescheduled"] += 1
    return dict(stats)
