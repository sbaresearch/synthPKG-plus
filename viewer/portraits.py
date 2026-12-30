"""Portraits of the six PKG-6x4 people (the viewer's only paid call): ``python -m viewer.portraits``.

Each person's persona is rebuilt from the study config (same seed and profile as the dataset), its photo prompt comes from
``privpkg.portrait.portrait_prompt`` and the image from ``PhotoBackend`` (OpenAI ``gpt-image-2``, 1024x1024, key in
OPENAI_API_KEY). Output: the 1024 px originals in ``portraits-raw/<id>.png`` (git-ignored) and the web-size
``assets/portraits/<id>.jpg`` (384 px, committed) the viewer shows. ``--dry-run`` prints the prompts and calls nothing.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "experiments/make/config/longitudinal.yaml"
OUT = ROOT / "portraits-raw"
WEB = ROOT / "assets" / "portraits"
WEB_PX = 384
IMAGE = {"provider": "openai", "model": "gpt-image-2", "size": "1024x1024"}


def web_size(png: Path) -> Path:
    """384 px JPEG of ``png`` in ``assets/portraits`` (about 20 KB)."""
    from PIL import Image
    WEB.mkdir(parents=True, exist_ok=True)
    target = WEB / f"{png.stem}.jpg"
    Image.open(png).convert("RGB").resize((WEB_PX, WEB_PX), Image.LANCZOS).save(target, "JPEG", quality=82, optimize=True, progressive=True)
    return target


def personas():
    sys.path.insert(0, str(ROOT / "experiments/make"))
    from longitudinal_design import load_config, specification
    from privpkg.offline import strict_offline
    with strict_offline():  # building the profiles must not reach the network
        data = load_config(CONFIG)
        return [specification(i, data)[0] for i in range(1, len(data["profiles"]) + 1)]


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dry-run", action="store_true", help="print the prompts, no API call")
    ap.add_argument("--force", action="store_true", help="regenerate portraits that already exist")
    args = ap.parse_args(argv)
    from privpkg.portrait import PhotoBackend, portrait_prompt
    backend = None if args.dry_run else PhotoBackend(IMAGE)
    OUT.mkdir(parents=True, exist_ok=True)
    for p in personas():
        target = OUT / f"{p.id}.png"
        if args.dry_run:
            print(f"{p.id}: {portrait_prompt(p)}\n")
        elif target.exists() and not args.force:
            print(f"{p.id}: exists, skipped")
        else:
            target.write_bytes(backend.render(p))
            print(f"{p.id}: wrote {target}")
        if not args.dry_run and target.exists():
            web_size(target)


if __name__ == "__main__":
    main()
