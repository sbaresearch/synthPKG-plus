"""Safety net for refactors: record offline output hashes, then compare after a change.

    synthpkg safety-net record  [--baseline FILE] [--locales AT DE] [--jobs N]
    synthpkg safety-net compare [--baseline FILE]

Each case generates one offline persona (every archetype in every locale, fixed seed)
in a child process and hashes every output file, plus a digest of the generator state's
plans and event dates. OpenStreetMap is patched out, as in ``domain_check``, so the
hashes do not depend on a local OSM cache and agree across machines. A refactor that
should not change the data must leave every hash unchanged; ``compare`` lists the
files that differ and says whether the backbone or only the records changed.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import dataclasses
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

DEFAULT_BASELINE = "safety-net.json"
DEFAULT_LOCALES = ("AT", "DE")
SEED = 7
SENSOR_DAYS = 3


def _archetypes() -> list[str]:
    from privpkg.generator.personas import ARCHETYPES
    return list(ARCHETYPES)


def _hash_tree(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file()}


def _stable(value):
    """A deterministic, JSON-ready form of a backbone value."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {f.name: _stable(getattr(value, f.name)) for f in dataclasses.fields(value)}
    if isinstance(value, dict) or hasattr(value, "items"):
        return {str(k): _stable(v) for k, v in sorted(value.items(), key=lambda kv: str(kv[0]))}
    if isinstance(value, (frozenset, set)):
        return sorted((_stable(v) for v in value), key=repr)
    if isinstance(value, (list, tuple)):
        return [_stable(v) for v in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return repr(value)


def _backbone_digest(archetype: str, locale: str) -> dict[str, str]:
    """One hash per backbone field, so a change can be traced to plans or records."""
    from privpkg.config.generation_config import DEFAULT_GEN_CONFIG
    from privpkg.config.locale_config import get_locale
    from privpkg.generator.main import _build_narrative
    from privpkg.generator.personas import PersonaFactory
    from privpkg.namespaces import persona_scope
    from privpkg.projections import build_generator_state

    persona = PersonaFactory(seed=SEED, locale_config=get_locale(locale),
                             generation_config=DEFAULT_GEN_CONFIG).generate(archetype)
    with persona_scope(persona):
        state = build_generator_state(persona, _build_narrative(persona, None, None),
                                      sensor_days=SENSOR_DAYS)
    bb = state.backbone
    return {f.name: hashlib.sha256(json.dumps(_stable(getattr(bb, f.name)), sort_keys=True,
                                              default=repr).encode()).hexdigest()
            for f in dataclasses.fields(bb)}


def _child(archetype: str, locale: str, out: str) -> None:
    """Runs in a child process: generate one case offline, then print the hashes."""
    from unittest.mock import patch
    os.environ.update(SYNTHPKG_ALLOW_NO_OSM="1", SYNTHPKG_NO_DOTENV="1")
    with patch("privpkg.generator.personas._osm_grounded_locations",
               return_value=(None, None, {})):
        backbone = _backbone_digest(archetype, locale)
        from privpkg import cli
        sys.argv = ["synthpkg", "generate", "-n", "1", "-a", archetype, "-l", locale,
                    "--seed", str(SEED), "--sensor-days", str(SENSOR_DAYS),
                    "--no-llm", "--strict-offline", "-o", out]
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            cli.main()
    print(json.dumps({"files": _hash_tree(Path(out)), "backbone": backbone}))


def _run_case(archetype: str, locale: str) -> tuple[str, dict]:
    with tempfile.TemporaryDirectory(prefix="synthpkg-net-") as out:
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
        proc = subprocess.run([sys.executable, "-m", "privpkg.safety_net", "_child",
                               archetype, locale, out],
                              capture_output=True, text=True, env=env)
        if proc.returncode != 0:
            raise RuntimeError(f"{locale}/{archetype} failed:\n{proc.stderr[-2000:]}")
        return f"{locale}/{archetype}", json.loads(proc.stdout.strip().splitlines()[-1])


def collect(locales, jobs) -> dict:
    cases = [(a, loc) for loc in locales for a in _archetypes()]
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        results = dict(pool.map(lambda c: _run_case(*c), cases))
    return {"seed": SEED, "sensor_days": SENSOR_DAYS, "locales": list(locales),
            "cases": dict(sorted(results.items()))}


def compare(baseline: dict, current: dict) -> list[str]:
    report = []
    for case in sorted(set(baseline["cases"]) | set(current["cases"])):
        old, new = baseline["cases"].get(case), current["cases"].get(case)
        if old is None or new is None:
            report.append(f"{case}: {'new case' if old is None else 'case missing'}")
            continue
        fields = [k for k in sorted(set(old["backbone"]) | set(new["backbone"]))
                  if old["backbone"].get(k) != new["backbone"].get(k)]
        files = [k for k in sorted(set(old["files"]) | set(new["files"]))
                 if old["files"].get(k) != new["files"].get(k)]
        if fields:
            report.append(f"{case}: backbone changed: {', '.join(fields)}")
        if files:
            report.append(f"{case}: {len(files)} file(s) differ: {', '.join(files[:6])}"
                          + (" ..." if len(files) > 6 else ""))
    return report


def add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument("action", choices=("record", "compare"))
    p.add_argument("--baseline", default=DEFAULT_BASELINE,
                   help=f"hash file to write or compare against (default: {DEFAULT_BASELINE})")
    p.add_argument("--locales", nargs="+", default=list(DEFAULT_LOCALES))
    p.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 1))


def run(args) -> int:
    path = Path(args.baseline)
    if args.action == "record":
        data = collect(args.locales, args.jobs)
        path.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n")
        n = sum(len(c["files"]) for c in data["cases"].values())
        print(f"Recorded {len(data['cases'])} cases, {n} files, in {path}")
        return 0
    baseline = json.loads(path.read_text())
    current = collect(baseline["locales"], args.jobs)
    report = compare(baseline, current)
    if not report:
        print(f"Identical: {len(current['cases'])} cases match {path}")
        return 0
    print("\n".join(report))
    print(f"{len(report)} difference(s) against {path}")
    return 1


if __name__ == "__main__":
    if len(sys.argv) == 5 and sys.argv[1] == "_child":
        _child(*sys.argv[2:])
    else:
        parser = argparse.ArgumentParser(prog="python -m privpkg.safety_net")
        add_arguments(parser)
        sys.exit(run(parser.parse_args()))
