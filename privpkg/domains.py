"""Domain identifiers shared by the default generator and dated scenarios."""
from types import MappingProxyType

BASE_DOMAINS = ("health", "contacts", "calendar", "work", "finance",
                "sensors", "travel", "commute", "communication", "lifestyle")
# One registration per domain. Keys are projection module names. Values are
# the corresponding period kinds in dated scenarios, not new OWL classes.
ADDITIONAL_DOMAINS = MappingProxyType({
    "education": "study", "housing": "residence", "family_care": "care",
    "hobbies": "hobby", "clubs": "club", "asset_ownership": "ownership",
    "retirement": "retirement",
})
DOMAIN_NAMES = BASE_DOMAINS + tuple(ADDITIONAL_DOMAINS)
# Domains nothing else depends on: no other domain reads what they contribute, and
# switching one off (synthpkg generate --without) leaves every other domain's output
# byte-identical. The rest form the everyday-life core.
OPTIONAL_DOMAINS = ("asset_ownership", "retirement", "hobbies", "clubs")
CORE_DOMAINS = tuple(d for d in DOMAIN_NAMES if d not in OPTIONAL_DOMAINS)


def active_domains(generation_config=None) -> tuple[str, ...]:
    """The domains a run projects: all of them except the optional ones switched off."""
    off = tuple(getattr(generation_config, "domains_off", ()) or ())
    not_optional = sorted(set(off) - set(OPTIONAL_DOMAINS))
    if not_optional:
        raise ValueError(f"only optional domains can be switched off "
                         f"({', '.join(OPTIONAL_DOMAINS)}); not {', '.join(not_optional)}")
    return tuple(d for d in DOMAIN_NAMES if d not in off)
PERIOD_DOMAINS = MappingProxyType({
    "job": "work", "treatment": "health",
    **{kind: domain for domain, kind in ADDITIONAL_DOMAINS.items()},
})


def declared_reads() -> dict[str, tuple[str, ...]]:
    """The backbone fields each projection declares in its ``READS`` tuple, read from source.

    Parsed rather than imported so that light modules (the configuration description)
    can use it without importing every projection.
    """
    import ast
    from pathlib import Path
    root = Path(__file__).resolve().parent / "projections"
    out = {}
    for name in ("core", *DOMAIN_NAMES):
        tree = ast.parse((root / f"{name}.py").read_text(encoding="utf-8"))
        for node in tree.body:
            if (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "READS"
                                                     for t in node.targets)):
                out[name] = tuple(ast.literal_eval(node.value))
    return out
