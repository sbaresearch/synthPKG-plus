"""Offline demo and export for the optional SynthPKG timeline profile."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from pyshacl import validate
from rdflib import Dataset, Graph, RDF
from rdflib.namespace import FOAF

from privpkg.namespaces import NAMED_GRAPHS, PRIVPKG as SP
from privpkg.domains import PERIOD_DOMAINS
from .arguments import arguments
from .generate import generate_dataset
from .model import HERE, SHAPES, load_scenario
from .questions import run_queries
from privpkg import __version__
from .preview import render


def export(output, scenario=None):
    """Validate before publishing any files. Never overwrite an earlier run."""
    output = Path(output)
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError(f"{output} already contains data. Choose an empty output directory.")
    source = Path(scenario) if scenario else HERE / "demo.json"
    data = load_scenario(source)
    dataset = generate_dataset(data)
    graph = dataset.graph(NAMED_GRAPHS["observed_pkg"])
    private = dataset.graph(NAMED_GRAPHS["private_truth"])
    public = Dataset()
    for key in ("observed_pkg", "background_kg"):
        target = public.graph(NAMED_GRAPHS[key])
        target += dataset.graph(NAMED_GRAPHS[key])
    valid, _, report = validate(graph, shacl_graph=Graph().parse(SHAPES),
                                inference="none")
    if not valid:
        raise ValueError(str(report))
    counts = {name: len(set(graph.subjects(RDF.type, cls))) for name, cls in (
        ("people", FOAF.Person), ("periods", SP.Period), ("activities", SP.Activity),
        ("payments", SP.Payment), ("invitations", SP.Invitation))}
    # This profile emits selected periods only. Do not equate the number of
    # supported domains with the number realised in an individual history.
    period_counts = {}
    for period in graph.subjects(RDF.type, SP.Period):
        domain = PERIOD_DOMAINS[str(graph.value(period, SP.kind))]
        period_counts[domain] = period_counts.get(domain, 0) + 1
    summary = {"periods_by_domain": dict(sorted(period_counts.items())), "version": __version__, "scenario": data["id"], "start": data["start"], "end": data["end"],
               "observed_triples": len(graph), **counts,
               "private_transitions": len(set(private.subjects(RDF.type, SP.Transition))),
               "graph_sizes": {key: len(dataset.graph(NAMED_GRAPHS[key])) for key in
                               ("observed_pkg", "private_truth", "background_kg", "benchmark_annotations")}, "local_shacl_conforms": True, "query_rows": {}}
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "run"
        (stage / "answers").mkdir(parents=True)
        (stage / "scenario.json").write_bytes(source.read_bytes())
        # Only the two input graphs are copied to the directory for a system under test.
        inputs = stage / "inputs"
        inputs.mkdir()
        dataset.serialize(destination=stage / "dataset.nq", format="nquads")
        public.serialize(destination=inputs / "dataset.nq", format="nquads")
        for key in ("observed_pkg", "background_kg", "private_truth", "benchmark_annotations"):
            content = dataset.graph(NAMED_GRAPHS[key]).serialize(format="turtle")
            (stage / f"{key}.ttl").write_text(content, encoding="utf-8")
            if key in ("observed_pkg", "background_kg"):
                (inputs / f"{key}.ttl").write_text(content, encoding="utf-8")
        (stage / "timeline.html").write_text(render(graph + private), encoding="utf-8")
        (stage / "validation.txt").write_text(report, encoding="utf-8")
        summary["query_rows"] = run_queries(public, data, stage / "answers")
        (stage / "report.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        stage.rename(output)
    return summary


def run(args, parser):
    try:
        summary = export(args.output, args.scenario)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(f"Generated {summary['periods']} periods and {summary['observed_triples']} observed triples. "
          f"Local SHACL passed. Open {args.output / 'timeline.html'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    arguments(parser)
    run(parser.parse_args(), parser)
