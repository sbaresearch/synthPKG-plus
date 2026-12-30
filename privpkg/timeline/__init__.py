"""Optional scenario-based longitudinal extension to SynthPKG."""
from .generate import generate, generate_dataset
from .model import load_scenario

__all__ = ["generate", "generate_dataset", "load_scenario"]
