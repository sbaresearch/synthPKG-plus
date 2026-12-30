"""Validate model choices and pass a dated PersonaStory through the native generator."""

import copy
import random
from dataclasses import replace
from datetime import date

from longitudinal_design import specification
from paired_long.base import CASE, DATA, ID, ROOT, read, save
from privpkg.generator.longitudinal import _change, plan
from privpkg.generator.narrative import PersonaStory
from privpkg.generator.travel import choose_mode
from privpkg.offline import activate


class HistoryPlan:
    def __init__(self):
        self.story = read(ROOT / "story.json")
        self.facts = read(ROOT / "facts-profile.json")
        lengths = read(ROOT / "durations.json")
        for i, phase in self.story["phases"].items():
            for j, r in enumerate(phase["routines"]):
                r["minutes"] = int(lengths[i + "_" + str(j)])
        self.starts = [r["start"] for r in self.facts["phases"].values()]
        self.trips = []
        self.absences = []
        self.rejected = []
        p, changes = specification(CASE, DATA)
        ps = [p]
        for d, t, v in changes:
            ps.append(_change(ps[-1], t, v))
        intervals = []
        for key in ["illnesses", "trips"]:
            for x in sorted(self.story[key], key=lambda t: t["start"]):
                try:
                    a = date.fromisoformat(x["start"])
                    b = date.fromisoformat(x["end"])
                    if (
                        not self.starts[0] <= str(a) <= str(b) <= self.facts["end"]
                        or any(str(a) < d <= str(b) for d in self.starts)
                        or any(s <= b and a <= e for s, e in intervals)
                    ):
                        raise ValueError("outside phase or overlaps absence")
                    source = ps[
                        max(i for i, s in enumerate(self.starts) if s <= str(a))
                    ]
                    if key == "illnesses":
                        if (b - a).days > 6 or not source.employer:
                            raise ValueError("invalid work absence")
                        self.absences.append([str(a), str(b)])
                    else:
                        city = x["city"]
                        country = self.facts["destinations"].get(city)
                        if (
                            not country
                            or city in [source.home_city, source.city]
                            or a >= b
                        ):
                            raise ValueError("destination or dates")
                        mode, dist = choose_mode(
                            source, city, random.Random(p.seed + 720 + len(self.trips))
                        )
                        if not dist:
                            # Some home towns have no geocoded point. Use the profile's known work city as proxy.
                            mode, dist = choose_mode(
                                replace(source, home_city=source.city),
                                city,
                                random.Random(p.seed + 720 + len(self.trips)),
                            )
                        if not dist:
                            raise ValueError("no distance")
                        self.trips.append(
                            dict(x, country=country, mode=mode, distance=dist)
                        )
                    intervals.append((a, b))
                except ValueError as ex:
                    self.rejected.append(dict(record=x, reason=str(ex)))

    def __call__(self, p, n, d):
        cfg = p.generation_config
        row = self.story["phases"][str(self.starts.index(str(d)))]
        cal = copy.deepcopy(cfg.calendar)
        cal["planned_routines"] = []
        for s in row["routines"]:
            if not s["title"].strip() or not (
                0 <= s["weekday"] <= 6
                and 7 <= s["hour"] <= 21
                and 30 <= s["minutes"] <= 120
                and 1 <= s["every_weeks"] <= 8
            ):
                self.rejected.append(
                    dict(record=s, reason="outside allowed hours or cadence")
                )
                continue
            kind = s["venue"]
            cal["activity_venues"][s["title"]] = [kind]
            if kind != "home":
                cal["fallback_venues"].setdefault(
                    kind, "{city} " + kind.replace("_", " ").title()
                )
            cal["planned_routines"].append(dict(s, anchor=str(d)))

        def items(k):
            for t in row[k]:
                if not (
                    t["category"].strip()
                    and t["merchant"].strip()
                    and 0 < t["amount_eur"] <= 10000
                ):
                    self.rejected.append(dict(record=t, reason="price or merchant"))
                    continue
                yield dict(t)

        args = vars(n).copy()
        args.update(
            backstory=self.story["biography"],
            activity_personality=dict(
                chronotype=row["activity_style"],
                exercise_consistency=max(0, min(1, row["exercise_consistency"])),
            ),
            social_character=dict(social_frequency=row["social_frequency"]),
            work_personality=dict(focus_style=row["work_focus"]),
            spending_personality=dict(style=row["spending_style"]),
            transactions=n.transactions
            + [dict(x, recurring=False) for x in items("purchases")],
            online_orders=list(items("online_orders")),
            email_threads=n.email_threads
            + [
                dict(subject=t, category="personal", n_messages=2, sensitive=False)
                for t in row["contact_subjects"]
            ],
            travel_destinations=self.trips,
        )
        config = replace(
            cfg,
            calendar=cal,
            timeline=dict(
                cfg.timeline, planned_trips=self.trips, planned_absences=self.absences
            ),
        )
        return replace(p, generation_config=config), PersonaStory(**args)


def run():
    activate()
    env = read(ROOT / "environment.json")
    assert env["id"] == ID
    policy = HistoryPlan()
    p, changes = specification(CASE, DATA)
    h = plan(p, changes, story=policy)
    for i, c in enumerate(h.contexts):
        b = c.state.backbone
        q = env["contexts"][i]
        assert q["start"] == str(c.start)
        q["blocked"] = [[str(x), str(y)] for x, y in b.blocked_ranges]
        q["appointments"] = [[str(x), str(y)] for x, y in b.appointment_intervals]
        row = policy.story["phases"][str(i)]
        q["personal_narrative"] = {
            k: row[k]
            for k in [
                "aims",
                "adjustment",
                "relationships",
                "spending",
                "wellbeing",
                "project",
                "routines",
            ]
        }
        # The monthly planner sees only the currently applicable circumstances.
        if not q["employer"] and q["template"] != "student":
            q.update(work_mode=None, commute_minutes=0)
    save(ROOT / "planning-context.json", env)
    save(
        ROOT / "accepted-story.json",
        dict(trips=policy.trips, absences=policy.absences, rejected=policy.rejected),
    )
    print(
        "model travel plans",
        len(policy.trips),
        "work absences",
        len(policy.absences),
        "excluded",
        policy.rejected,
    )


if __name__ == "__main__":
    run()
