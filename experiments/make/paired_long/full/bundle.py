"""Build the study dataset and a separate, offline replication bundle."""

from pathlib import Path
import sys
import re
import hashlib
import shutil
import zipfile

HERE = Path("experiments/make/paired_long/full")
ROOT = Path("runs/pkg6-full")


def package(dest):
    shutil.copyfile(HERE / "README.md", dest / "README.md")
    testlog = (ROOT / "tests-final.log").read_text()
    assert "28 passed" in testlog
    (dest / "tests.txt").write_text(
        "Regression tests\n"
        + testlog.splitlines()[-1]
        + "\nThe warning concerns the pytest check of a mock attribute on the RDFLib XSD namespace.\n"
    )
    tables = sorted([*dest.glob("*.csv"), dest / "totals.json", dest / "tests.txt"])
    data = {
        Path(f): f
        for f in (
            "experiments/make/config/longitudinal.yaml",
            "NOTICE",
            "LICENSE",
            "LICENSE-DATA",
        )
    }
    for q in sorted(ROOT.glob("long??/[LR]*/long??")):
        for v in ["before", "after"]:
            data[q / (v + ".nq")] = f"{q.name}/{q.parent.name}/{v}.nq"
    assert len(data) == 28
    code = {Path(f): f for f in (HERE / "dependencies.txt").read_text().splitlines()}
    code.update(
        {p: str(p) for p in HERE.iterdir() if p.suffix in [".py", ".md", ".txt"]}
    )
    for d in sorted(ROOT.glob("long??")):
        base = ROOT.parent / "pkg6-v3" / d.name / "environment.json"
        code[base] = str(base)
        for f in d.rglob("*"):
            if f.is_file() and f.suffix in [".json", ".jsonl", ".nq", ".yaml"]:
                code[f] = str(f)
    for name, members in [("PKG-6x4-full", data), ("PKG-6x4-reproduction", code)]:
        path = dest / (name + ".zip")
        members[dest / "README.md"] = "README.md"
        members.update({f: "results/" + f.name for f in tables})
        with zipfile.ZipFile(
            path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=2
        ) as z:
            for src, target in sorted(members.items()):
                assert (
                    src.is_file()
                    and not src.is_symlink()
                    and not Path(target).is_absolute()
                    and ".." not in Path(target).parts
                )
                if src.suffix != ".nq":
                    if re.search(
                        rb"(?:sk-(?:proj-|ant-)?[a-zA-Z0-9_-]{30,}|Bearer [a-zA-Z0-9._-]{30,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)",
                        src.read_bytes(),
                    ):
                        raise RuntimeError(f"Check {src}")
                z.write(src, target)
        with zipfile.ZipFile(path) as z:
            assert z.testzip() is None
            assert len(z.namelist()) == len(set(z.namelist()))
            print(name, len(members), path.stat().st_size, flush=True)
    with (dest / "SHA256SUMS.txt").open("w") as h:
        for f in sorted([*tables, dest / "README.md", *dest.glob("*.zip")]):
            h.write(hashlib.sha256(f.read_bytes()).hexdigest() + "  " + f.name + "\n")


if __name__ == "__main__":
    package(Path(sys.argv[1]))
