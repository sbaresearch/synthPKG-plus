#!/usr/bin/env python3
"""Generate the PKG-100 histories without the record catalogue (the pre-catalogue "initial release").

Same driver and settings as cohort_generate.py, but histories are rendered with choice_catalog=None,
so events and purchases carry no topic links. Usage: generate_initial.py OUT --config YAML --workers N
"""
import multiprocessing
import sys

import cohort_generate

cohort_generate.load_catalog = lambda path: None
if __name__ == "__main__":
    multiprocessing.set_start_method("fork")  # workers must see the patched load_catalog
    sys.exit(cohort_generate.main())
