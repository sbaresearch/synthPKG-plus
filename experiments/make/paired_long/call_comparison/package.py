"""Package the source inputs, decisions, checks and cached, blinded comparisons."""

import hashlib
import re
import shutil
import sys
import zipfile
from pathlib import Path

from paired_long.call_comparison.report import summary

HERE = Path("experiments/make/paired_long/call_comparison")
FULL = HERE.parent / "full"
BASE = Path("runs/pkg6-calls")


def export(out):
    summary(BASE, out)
    shutil.copyfile(HERE / "README.md", out / "README.md")
    assert "9 passed" in (BASE / "tests.log").read_text()
    shutil.copyfile(BASE / "tests.log", out / "tests.txt")
    members = {Path(x): x for x in (FULL / "dependencies.txt").read_text().splitlines()}
    members.update(
        {
            f: str(f)
            for d in (FULL, HERE)
            for f in d.iterdir()
            if f.is_file() and f.suffix in (".md", ".py", ".txt")
        }
    )
    for d in BASE.glob("long??"):
        for f in d.rglob("*"):
            if f.is_file() and f.suffix in (".json", ".jsonl", ".nq"):
                members[f] = str(f)
        p = BASE.parent / "pkg6-full" / d.name
        for f in (p / "environment.json", p / "planning-context.json"):
            members[f] = str(f)
        for arm in ["Rule", "LLM"]:
            for filename in [
                "intermediate.nq",
                "after.nq",
                "cross-input.json",
                "cross-applied.json",
                "intermediate-audit.json",
                "final-audit.json",
                "design.json",
            ]:
                f = p / arm / d.name / filename
                members[f] = str(f)
    items = [*out.glob("*.csv"), out / "tests.txt", out / "totals.json"]
    members.update({f: "results/" + f.name for f in items})
    members[out / "README.md"] = "README.md"
    archive = out / "PKG-6x4-call-comparison.zip"
    with zipfile.ZipFile(
        archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=2
    ) as z:
        for f, name in sorted(members.items()):
            assert (
                f.is_file()
                and not f.is_symlink()
                and not Path(name).is_absolute()
                and ".." not in Path(name).parts
            )
            if f.suffix != ".nq" and re.search(
                rb"(?:sk-(?:proj-|ant-)?[a-zA-Z0-9_-]{30,}|Bearer [a-zA-Z0-9._-]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)",
                f.read_bytes(),
            ):
                raise ValueError(f"Check {f}")
            z.write(f, name)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert len(z.namelist()) == len(set(z.namelist()))
        print("Archive checked", len(z.namelist()), archive.stat().st_size)
    with (out / "SHA256SUMS.txt").open("w") as stream:
        for f in sorted([archive, out / "README.md", *items]):
            stream.write(
                hashlib.sha256(f.read_bytes()).hexdigest() + "  " + f.name + "\n"
            )


if __name__ == "__main__":
    export(Path(sys.argv[1]))
