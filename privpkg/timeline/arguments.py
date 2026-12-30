"""Shared parser configuration. Importing the main CLI must not load the validator."""
from pathlib import Path


def arguments(parser):
    parser.add_argument("--scenario", type=Path, help="JSON scenario (default: fictional three-year example)")
    parser.add_argument("--output", type=Path, required=True, help="new or empty output directory")
