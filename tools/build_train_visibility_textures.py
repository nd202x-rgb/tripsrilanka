#!/usr/bin/env python3
"""Generate a readability-lifted CC0 derivative of the diesel locomotive albedo.

The tevy locomotive scan is authentic but extremely crushed in its shadow range.
In Godot GL Compatibility, glTF emissive factors using that same near-black
texture cannot separate the body panels at dusk.  This script applies a simple
shadow-gamma lift while preserving the original hue, orange handrails, grime,
green panels and black unused UV background relationship.
"""
from pathlib import Path
import json
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
TEXDIR = ROOT / "assets" / "textures" / "train"
SRC = TEXDIR / "diesel_locomotive_albedo_source.png"
OUT = TEXDIR / "diesel_locomotive_albedo_lifted.png"

def main() -> None:
    arr = np.asarray(Image.open(SRC).convert("RGB"), dtype=np.float32) / 255.0
    # Shadow-biased gamma plus a very small floor: near-black green paint becomes
    # readable dark green/weathered metal, while orange rails remain below clipping.
    lifted = np.power(np.clip(arr, 0.0, 1.0), 0.62) * 0.90 + 0.018
    # Keep saturated orange/yellow detail from becoming acrid; compress only the
    # top few percent back toward the original warm hue range.
    lifted = np.clip(lifted, 0.0, 0.82)
    Image.fromarray((lifted * 255.0 + 0.5).astype(np.uint8)).save(OUT, optimize=True)
    (TEXDIR / "train_visibility_manifest.json").write_text(json.dumps({
        "source": "diesel_locomotive_albedo_source.png extracted from CC0 tevy diesel-locomotive-lod0.glb",
        "output": OUT.name,
        "method": "shadow gamma 0.62, 0.90 gain, 0.018 floor, 0.82 highlight cap",
        "license": "CC0 derivative of the documented tevy diesel locomotive asset",
    }, indent=2) + "\n")
    print(f"[train-visibility] wrote {OUT.relative_to(ROOT)}")

if __name__ == "__main__":
    main()
