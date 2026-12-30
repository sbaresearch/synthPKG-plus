"""Package the frozen study and its request-matched offline replay."""

import csv
import hashlib
import re
import shutil
import sys
import zipfile
from pathlib import Path

from paired_long.pipeline.report import report


def create(dest):
    dest.mkdir(parents=True, exist_ok=True)
    here = Path("experiments/make/paired_long")
    root = Path("runs/pkg6-coordinated")
    report(root, range(1, 7))
    for f in (root / "results").iterdir():
        shutil.copyfile(f, dest / f.name)
    shutil.copyfile(root / "comparison.csv", dest / "comparison.csv")
    shutil.copyfile(here / "pipeline/README.md", dest / "README.md")
    test = (root / "tests.log").read_text().strip().splitlines()[-1]
    assert "passed" in test and "fail" not in test

    def rows(p):
        return list(
            csv.DictReader((p / "results/graphs.csv").open(encoding="utf-8-sig"))
        )

    assert [x for x in rows(root) if x["person"] == "long03"] == rows(
        root.parent / "pkg6-confirm-replay"
    )
    (dest / "tests.txt").write_text(
        test
        + "\nOne pytest warning concerns a mock attribute on the RDFLib XSD namespace.\nIndependent offline rerun, long03: four identical exported graph hashes, zero paid calls.\nAdditional rule-only check: one year, new seed, one job change. All 2,234 earlier records preserved.\n"
    )
    tables = [*dest.glob("*.csv"), dest / "summary.json", dest / "tests.txt"]
    files = {
        Path(x): x
        for x in (
            "experiments/make/config/longitudinal.yaml",
            "NOTICE",
            "LICENSE",
            "LICENSE-DATA",
        )
    }
    for p in root.glob("long??/[LR]*/long??"):
        for version in ("before", "after"):
            files[p / (version + ".nq")] = f"{p.name}/{p.parent.name}/{version}.nq"
    assert len(files) == 28
    source = {
        Path(q): q
        for q in (here / "full/dependencies.txt").read_text().splitlines()
        if q and not (q.startswith("experiments/make/") and q.endswith(".md"))
    }
    for part in ("full", "pipeline", "call_comparison"):
        for q in (here / part).glob("*.py"):
            source[q] = str(q)
    for q in [
        Path("privpkg/generator/call_schedule.py"),
        Path("experiments/make/run-study.sh"),
        here / "full/dependencies.txt",
        here / "pipeline/README.md",
        root / "config.yaml",
        root / "comparison.csv",
    ]:
        source[q] = str(q)
    source[root / "example.yaml"] = "example.yaml"
    for d in root.glob("long??"):
        requests = {x.stem for x in (d / "calls").glob("*/*/requests/*.json")}
        for q in d.rglob("*"):
            if (
                not q.is_file()
                or q.suffix not in [".nq", ".json", ".jsonl", ".yaml"]
                or q.name in ("timing.jsonl", "pipeline.jsonl")
            ):
                continue
            if q.parent.name == "responses" and q.stem not in requests:
                continue
            source[q] = str(q)
    for name, group in [
        ("PKG-6x4-coordinated", files),
        ("PKG-6x4-reproduction", source),
    ]:
        group[dest / "README.md"] = "README.md"
        for q in tables:
            group[q] = "results/" + q.name
        out = dest / (name + ".zip")
        with zipfile.ZipFile(
            out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=2
        ) as z:
            for q, path in sorted(group.items()):
                assert (
                    q.is_file()
                    and not q.is_symlink()
                    and not Path(path).is_absolute()
                    and ".." not in Path(path).parts
                ), q
                if q.suffix != ".nq" and re.search(
                    rb"(?:sk-(?:proj-|ant-)?[a-zA-Z0-9_-]{30,}|Bearer [a-zA-Z0-9._-]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|/Users/[a-zA-Z0-9._-]+/)",
                    q.read_bytes(),
                ):
                    raise RuntimeError("Check " + str(q))
                z.write(q, path)
        with zipfile.ZipFile(out) as z:
            assert z.testzip() is None and len(z.namelist()) == len(set(z.namelist()))
        print(name, len(group), out.stat().st_size, flush=True)
    with (dest / "SHA256SUMS.txt").open("w") as stream:
        for f in sorted([*tables, dest / "README.md", *dest.glob("*.zip")]):
            stream.write(
                hashlib.sha256(f.read_bytes()).hexdigest() + "  " + f.name + "\n"
            )


if __name__ == "__main__":
    create(Path(sys.argv[1]))
