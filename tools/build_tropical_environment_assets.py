#!/usr/bin/env python3
"""Convert verified CC0 tevy tropical vegetation/props into game-ready GLBs.

Uses the MIT-licensed gltf-transform CLI to dequantize the compressed source
geometry while preserving embedded PBR textures. The tevy source assets are
already real-world scale, Y-up and grounded; placement scaling is done in the
world builder.
"""
from pathlib import Path
import numpy as np
import trimesh

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC = REPO_ROOT / "assets" / "models" / "cc0_bases" / "tropical"
OUT = REPO_ROOT / "assets" / "models" / "environment"

ASSETS = [
    ("banana-plant-lod1.norm.glb", "banana_plant.glb", 4.23),
    ("bamboo-clump-lod1.norm.glb", "bamboo_clump.glb", 6.39),
    ("tree-fern-lod1.norm.glb", "tree_fern.glb", 5.48),
    ("mangrove-tree-lod1.norm.glb", "mangrove_tree.glb", 9.09),
    ("strangler-fig-lod2.norm.glb", "strangler_fig.glb", 13.5),
    ("bird-of-paradise-plant-lod1.norm.glb", "bird_of_paradise.glb", 1.31),
    ("tree-philodendron-lod1.norm.glb", "tree_philodendron.glb", 1.39),
    ("granite-boulder-lod1.norm.glb", "granite_boulder.glb", 0.99),
    ("rock-outcrop-lod2.norm.glb", "rock_outcrop.glb", 2.90),
]


def convert(src_name: str, out_name: str, target_height: float) -> None:
    # target_height is retained as provenance/documentation; the pinned tevy
    # sources already carry correct real-world dimensions after dequantization.
    import subprocess
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / out_name
    cmd = [
        "npx", "--yes", "@gltf-transform/cli", "dequantize",
        str(SRC / src_name), str(out),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    check = trimesh.load(str(out))
    print(f"{out_name}: dims={check.extents.round(2)} geoms={len(check.geometry)} size={out.stat().st_size/1024:.0f}KiB")


def main() -> None:
    for args in ASSETS:
        convert(*args)


if __name__ == "__main__":
    main()
