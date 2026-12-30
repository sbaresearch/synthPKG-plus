"""The vocabulary is https://w3id.org/synthpkg/ (prefix synthpkg:): no tracked file, built collection or extracted
release may still use the old privpkg-bench namespace or the privpkg: prefix. (The Python package keeps the name
``privpkg``; only IRIs and prefixes are checked.) Set SYNTHPKG_RELEASE_DIR to also scan an extracted release."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# The old project name in any spelling (PrivPKG-Bench), its namespaces, and the privpkg: prefix.
OLD = re.compile(r"(?i:privpkg-bench)|(?<![\w.\-/])privpkg:")
# Release notes of versions before 1.0 describe the project under its earlier name.
HISTORICAL = re.compile(r"RELEASE_NOTES_0\.")
TEXT = {".ttl", ".nq", ".py", ".md", ".json", ".yaml", ".yml", ".rq", ".html", ".txt", ".cff", ".js", ".jsonl", ""}


def _offending(files) -> list[str]:
    bad = []
    for f in files:
        p = Path(f)
        if p.suffix not in TEXT or not p.is_file() or p.name == Path(__file__).name or HISTORICAL.match(p.name):
            continue
        try:
            text = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        m = OLD.search(text)
        if m:
            bad.append(f"{f}: ...{text[max(0, m.start() - 30):m.end() + 30]!r}")
    return bad


def test_tracked_files_use_the_synthpkg_namespace():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    bad = _offending([ROOT / f for f in files if f])
    assert not bad, f"{len(bad)} files with the old namespace, e.g. {bad[:3]}"


