"""Generate and optionally refine a bounded window of one synthetic history."""

import argparse
from pathlib import Path

from .context import History
from .graph import generate, save
from .model import Model, dump
from .plan import scheduled_plan
from .refine import refine
from .writing import specifications, write


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Single-person SynthPKG+ dataset.nq")
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--start", required=True, help="First day, ISO date")
    parser.add_argument("--end", required=True, help="Last day, inclusive")
    parser.add_argument(
        "--live",
        action="store_true",
        help="Allow paid calls on cache misses, synthetic data only",
    )
    parser.add_argument("--writer", default="gpt-5.4-mini")
    parser.add_argument("--verifier", default="gpt-4.1-mini")
    parser.add_argument(
        "--seed",
        type=int,
        default=5201,
        help="Randomisation of the order of alternatives",
    )
    parser.add_argument(
        "--refine",
        choices=["none", "unassisted", "grounded", "date-priority"],
        default="none",
    )
    args = parser.parse_args()
    if args.output.exists() and any(args.output.iterdir()):
        parser.error("Choose an empty output directory to avoid overwriting a history")
    h = History(args.source, args.start, args.end)
    model = Model(args.cache, args.writer, args.live)
    verifier = Model(args.cache, args.verifier, args.live)
    plan = scheduled_plan(h, model)
    specs = specifications(h, plan)
    records = write(h, plan, specs, model)
    generate(h, plan, specs, records, model.calls[-1]["model"])
    out = args.output
    save(h, out / "generated")
    dump(out / "plan.json", plan)
    dump(out / "specs.json", specs)
    if args.refine != "none":
        log = refine(
            h,
            model,
            verifier,
            args.seed,
            grounded=args.refine != "unassisted",
            date_priority=args.refine == "date-priority",
        )
        save(h, out / args.refine)
        dump(out / "edits.json", log)
    dump(
        out / "run.json",
        {
            "start": args.start,
            "end": args.end,
            "seed": args.seed,
            "refine": args.refine,
            "calls": model.calls + verifier.calls,
            "events": len(h.events),
        },
    )


if __name__ == "__main__":
    main()
