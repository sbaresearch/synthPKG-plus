"""Experiment runner of the paper. Run from a checkout with the pinned requirements."""

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
os.environ.update(SYNTHPKG_NO_DOTENV="1", SYNTHPKG_ALLOW_NO_OSM="1")
from journal import competency, experiment, external, refinement


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "task",
        choices=[
            "replay-matched",
            "score-review",
            "rule-audit",
            "known-errors",
            "schedule-v2",
            "schedule-v5",
            "matched-v5",
            "cq",
            "score-cq",
            "link",
            "score-links",
            "schedule",
            "matched",
            "review",
            "analyse",
            "score-calendars",
            "score-flags",
        ],
    )
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--profile", help="Run a selected profile separately for a development pilot"
    )
    parser.add_argument(
        "--seed-offset",
        type=int,
        default=0,
        help="Shift profile, scheduler and local model seeds for a separate experiment",
    )
    parser.add_argument("--months", type=int, default=12)
    parser.add_argument("--runs", type=int, default=10)
    parser.add_argument("--model", default="gpt-5.4-mini-2026-03-17")
    parser.add_argument("--provider", choices=["local", "openai"], default="openai")
    parser.add_argument(
        "--live", action="store_true", help="Allow paid OpenAI calls on cache misses."
    )
    parser.add_argument("--max-calls", type=int, default=0)
    parser.add_argument("--reviewers", nargs=2, type=Path)
    opt = parser.parse_args()
    if opt.task == "score-review":
        from journal import blind

        if not opt.reviewers:
            parser.error("Supply two independent completed review JSON files")
        blind.score(opt.out, opt.reviewers)
    elif opt.task == "rule-audit":
        from journal.audit import generation_audit

        generation_audit(opt.out)
    elif opt.task == "replay-matched":
        from journal.release import replay

        if opt.out.exists():
            parser.error("Choose a new directory")
        folder = "paired"
        replay(
            Path(__file__).resolve().parent / "results" / folder,
            opt.out,
            challenge=False,
        )
    elif opt.task == "cq":
        competency.run(opt.out)
    elif opt.task == "score-cq":
        if not opt.reviewers:
            parser.error("Supply two reviewed forms")
        competency.score_manual(opt.out, opt.reviewers)
    elif opt.task == "link":
        external.prepare(opt.out)
    elif opt.task == "score-links":
        if not opt.reviewers:
            parser.error("Supply two reviewed CSV files")
        external.score(opt.out, *opt.reviewers)
    elif opt.task in ("schedule", "schedule-v2", "schedule-v5"):
        experiment.run(
            opt.out,
            opt.months,
            opt.runs,
            profile=opt.profile,
            protocol={"schedule": 1, "schedule-v2": 2, "schedule-v5": 5}[opt.task],
            seed_offset=opt.seed_offset,
        )
    elif opt.task in ("matched", "matched-v5", "known-errors"):
        if (
            opt.provider == "openai"
            and opt.live
            and (opt.max_calls < 1 or not opt.model.startswith("gpt-"))
        ):
            parser.error("Provide --model and a positive --max-calls for paid calls")
        from journal.common import read, save

        engine = opt.out / "engine.json"
        choice = dict(provider=opt.provider, model=opt.model)
        if engine.exists() and read(engine) != choice:
            parser.error("Do not mix models in a results folder")
        save(engine, choice)

        def model(root):
            if opt.provider == "local":
                return refinement.LocalCalls(
                    root, opt.model, seed_offset=opt.seed_offset
                )
            return refinement.Calls(root, opt.model, opt.live, opt.max_calls)

        if opt.task == "known-errors":
            from journal import challenge

            if opt.months != 12 or opt.profile or opt.runs != 10 or opt.seed_offset:
                parser.error("The known-error suite uses two fixed January histories")
            print(challenge.run(opt.out, model))
            return
        experiment.run(
            opt.out,
            opt.months,
            opt.runs,
            model,
            protocol=5 if opt.task == "matched-v5" else 4,
            profile=opt.profile,
            seed_offset=opt.seed_offset,
        )
    else:
        from journal import analysis

        if opt.task in ("score-calendars", "score-flags"):
            if not opt.reviewers:
                parser.error("Supply two reviewed forms")
            fn = (
                analysis.calendar_scores
                if opt.task == "score-calendars"
                else analysis.flags
            )
            fn(opt.out, opt.reviewers)
        elif opt.task == "review":
            analysis.review(opt.out)
        else:
            analysis.analyse(opt.out, opt.reviewers)


if __name__ == "__main__":
    main()
