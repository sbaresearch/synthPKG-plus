"""The core event plan: the dated events every domain shares, built once before any domain runs.

Holidays come from the locale; travel blocks from the persona's travel behaviour; flare days
and rest days from the health profile; sick leave from the private health record. Calendar,
communication, finance, work, sensors and commute read these dates, and health and travel
turn them into records (sick leave, trips). They used to be computed inline in the state
builder from functions spread over travel.py, sensors.py and health.py; this module is now
the one place that builds them, and the state builder only stores the result.

Under the backbone-severing ablation (``skeleton=False``) the observed domains receive
independently drawn decoys of the same size instead of the shared dates; the raw travel
ranges and the sick leave stay real, because private truth still records them.
"""
from __future__ import annotations

import dataclasses
import datetime as _dt
import random


@dataclasses.dataclass(frozen=True)
class CoreEventPlan:
    holidays: frozenset
    travel_blocks: tuple            # gated by the skeleton knob
    travel_blocks_raw: tuple        # the real ranges; trips are emitted here
    blocked_ranges: tuple           # travel + sick leave, gated
    flare_dates: frozenset | None
    immobile_flare_dates: frozenset | None
    sensor_rest_days: frozenset
    visit_rest_days: frozenset
    sick_leave_blocks: tuple


def window_holidays(persona) -> frozenset:
    """Public holidays of the persona's country over the generation window."""
    from privpkg.calendar_rules import holidays_for
    try:
        gc = persona.generation_config
        start = gc.timeline_anchor
        end = start + _dt.timedelta(days=persona.appt_offset_days + gc.timeline_window + 1)
        return holidays_for(persona.country_code, start, end)
    except Exception:
        return frozenset()


def sick_leave_periods(persona) -> list:
    """Sick-leave periods, read from a scratch run of the private health record."""
    from rdflib import Graph
    from privpkg.generator.health import add_private_truth
    from privpkg.projections.state import extract_sick_leave_periods
    scratch = Graph()
    add_private_truth(scratch, persona)
    return extract_sick_leave_periods(scratch, persona.id)


def decoy_skeleton(persona, holidays, travel_blocks, sick_leave, flare_dates,
                   immobile_flare_dates=frozenset()):
    """Independent same-size skeleton draws for the backbone-severing operator.

    Definition 4(ii) / Sec. 3.3: nu_B "withholds shared event parameters from
    the participating observed domains and lets each draw locally valid dates
    independently", so residual satisfaction falls to chance co-occurrence -
    not to zero - while record volume is preserved. Passing empty sets (the
    old implementation) silently changed record volume: calendar/commute skip
    blocked days, so ablated graphs gained occurrences. The decoys keep every
    volume knob intact and sever only the *shared* dates.
    """
    rng = random.Random(persona.seed + 70_010)
    gc = persona.generation_config
    window = gc.timeline_window
    anchor = gc.timeline_anchor
    anchor = anchor.date() if hasattr(anchor, "date") else anchor

    def _rand_date():
        return anchor + _dt.timedelta(days=rng.randrange(max(1, window)))

    d_holidays = set()
    while len(d_holidays) < len(holidays):
        d_holidays.add(_rand_date())

    def _shift_ranges(ranges):
        out = []
        for s, e in ranges:
            dur = (e - s).days
            ns = anchor + _dt.timedelta(
                days=rng.randrange(max(1, window - max(dur, 1))))
            out.append((ns, ns + _dt.timedelta(days=dur)))
        return out

    d_travel = _shift_ranges(travel_blocks or [])
    d_sick = _shift_ranges(sick_leave or [])

    d_flares = set()
    while len(d_flares) < len(flare_dates or ()):
        d_flares.add(_rand_date())

    # Immobilising decoys are a same-size subset of the decoy flares (drawn
    # last, so the earlier rng draws are unchanged).
    d_immobile = rng.sample(sorted(d_flares), len(immobile_flare_dates or ()))

    return (frozenset(d_holidays), d_travel, d_sick, frozenset(d_flares),
            frozenset(d_immobile))


def build_event_plan(persona, narrative, *, holidays, travel_blocks, rest_window,
                     skeleton: bool = True, timeline_hook=None) -> CoreEventPlan:
    """The core event plan from the persona, given the holidays and the raw travel blocks.

    ``timeline_hook`` runs between the flare dates and the sick leave, where the
    multi-phase timeline was built before this function existed, so no draw moves.
    """
    from privpkg.generator.sensors import (
        compute_flare_dates, compute_immobilising_flare_dates, compute_rest_days)
    flare_dates = compute_flare_dates(persona)
    immobile_dates = compute_immobilising_flare_dates(persona)
    if timeline_hook is not None:
        timeline_hook()
    sick_leave = sick_leave_periods(persona)
    all_blocked = list(travel_blocks or []) + sick_leave
    if skeleton:
        sensor_rest = compute_rest_days(persona, narrative, rest_window)
        return CoreEventPlan(
            holidays=frozenset(holidays), travel_blocks=tuple(travel_blocks),
            travel_blocks_raw=tuple(travel_blocks or ()), blocked_ranges=tuple(all_blocked),
            flare_dates=flare_dates, immobile_flare_dates=immobile_dates,
            sensor_rest_days=sensor_rest, visit_rest_days=sensor_rest,
            sick_leave_blocks=tuple(sick_leave))
    d_holidays, d_travel, d_sick, d_flare, d_immobile = decoy_skeleton(
        persona, holidays, travel_blocks, sick_leave, flare_dates, immobile_dates)
    return CoreEventPlan(
        holidays=frozenset(d_holidays), travel_blocks=tuple(d_travel),
        travel_blocks_raw=tuple(travel_blocks or ()), blocked_ranges=tuple(d_travel + d_sick),
        flare_dates=d_flare, immobile_flare_dates=d_immobile,
        sensor_rest_days=compute_rest_days(persona, narrative, rest_window,
                                           flares=d_flare, seed_offset=950),
        visit_rest_days=compute_rest_days(persona, narrative, rest_window,
                                          flares=d_flare, seed_offset=955),
        sick_leave_blocks=tuple(sick_leave))
