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
PERIOD_DOMAINS = MappingProxyType({
    "job": "work", "treatment": "health",
    **{kind: domain for domain, kind in ADDITIONAL_DOMAINS.items()},
})
