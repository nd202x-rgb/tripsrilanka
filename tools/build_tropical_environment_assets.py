#!/usr/bin/env python3
"""Convert verified CC0 tevy tropical vegetation/props into game-ready GLBs.

The close-up banana, bamboo, tree-fern and mangrove assets now come from the
high-detail tevy LOD0 staged sources.  Quantized mesh data is dequantized with
the MIT-licensed gltf-transform CLI while embedded CC0 color/normal textures
are preserved byte-for-byte in the GLB.  The lower-LOD tevy species/props are
retained for inexpensive background/undergrowth variants.
"""
from __future__ import annotations

import json
import shutil
import struct
import subprocess
from pathlib import Path

import trimesh

REPO_ROOT = Path(__file__).resolve().parent.parent
STAGING = Path("/home/ubuntu/cc0_graphics_staging")
SRC = REPO_ROOT / "assets" / "models" / "cc0_bases" / "tropical"
OUT = REPO_ROOT / "assets" / "models" / "environment"

# staged source name, base copy name, runtime output name, expected nominal height (m)
LOD0_ASSETS = [
    ("banana-plant-lod0.glb", "banana-plant-lod0.glb", "banana_plant.glb", 4.23),
    ("bamboo-clump-lod0.glb", "bamboo-clump-lod0.glb", "bamboo_clump.glb", 6.39),
    ("tree-fern-lod0.glb", "tree-fern-lod0.glb", "tree_fern.glb", 5.48),
    ("mangrove-tree-lod0.glb", "mangrove-tree-lod0.glb", "mangrove_tree.glb", 9.09),
    ("grass-clump-lod0.glb", "grass-clump-lod0.glb", "grass_clump.glb", 0.80),
    ("bracken-fern-lod0.glb", "bracken-fern-lod0.glb", "bracken_fern.glb", 1.10),
    ("elephant-ear-plant-lod0.glb", "elephant-ear-plant-lod0.glb", "elephant_ear_plant.glb", 1.20),
    ("meadow-grass-patch-lod0.glb", "meadow-grass-patch-lod0.glb", "meadow_grass_patch.glb", 0.85),
    ("red-oat-grass-clump-lod0.glb", "red-oat-grass-clump-lod0.glb", "red_oat_grass_clump.glb", 1.10),
    ("mossy-rocks-lod0.glb", "mossy-rocks-lod0.glb", "mossy_rocks.glb", 1.00),
    ("cliff-face-lod0.glb", "cliff-face-lod0.glb", "cliff_face.glb", 5.00),
]

# Lower-cost species/props not part of the LOD0 replacement batch.  They remain
# useful in the far background where the critic cannot resolve their lower LOD.
BACKGROUND_ASSETS = [
    ("strangler-fig-lod2.norm.glb", "strangler_fig.glb", 13.5),
    ("bird-of-paradise-plant-lod1.norm.glb", "bird_of_paradise.glb", 1.31),
    ("tree-philodendron-lod1.norm.glb", "tree_philodendron.glb", 1.39),
    ("granite-boulder-lod1.norm.glb", "granite_boulder.glb", 0.99),
    ("rock-outcrop-lod2.norm.glb", "rock_outcrop.glb", 2.90),
]


def glb_json(path: Path) -> dict:
    with path.open("rb") as fh:
        magic, _version, _length = struct.unpack("<4sII", fh.read(12))
        if magic != b"glTF":
            raise ValueError(f"{path} is not a binary glTF")
        chunk_len, chunk_type = struct.unpack("<II", fh.read(8))
        if chunk_type != 0x4E4F534A:  # JSON
            raise ValueError(f"{path} first GLB chunk is not JSON")
        return json.loads(fh.read(chunk_len).decode("utf-8"))


def validate_runtime_glb(path: Path, target_height: float) -> None:
    data = glb_json(path)
    required = set(data.get("extensionsRequired", []))
    if "KHR_mesh_quantization" in required:
        raise RuntimeError(f"{path.name}: quantized geometry remained required after conversion")
    image_count = len(data.get("images", []))
    material_count = len(data.get("materials", []))
    if image_count == 0 or material_count == 0:
        raise RuntimeError(f"{path.name}: embedded texture/material data was stripped")

    scene = trimesh.load(str(path), force="scene")
    height = float(scene.extents[1])
    print(
        f"{path.name}: dims={scene.extents.round(2)} geoms={len(scene.geometry)} "
        f"images={image_count} materials={material_count} nominal_height={target_height:.2f}m "
        f"actual_height={height:.2f}m size={path.stat().st_size / 1024:.0f}KiB"
    )


def dequantize(src: Path, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "npx", "--yes", "@gltf-transform/cli", "dequantize",
        str(src), str(out),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def convert_staged_lod0(staged_name: str, base_name: str, out_name: str, target_height: float) -> None:
    staged = STAGING / staged_name
    if not staged.exists():
        raise FileNotFoundError(f"Missing staged CC0 vegetation source: {staged}")
    base = SRC / base_name
    base.parent.mkdir(parents=True, exist_ok=True)
    if not base.exists() or base.stat().st_size != staged.stat().st_size:
        shutil.copyfile(staged, base)
    out = OUT / out_name
    dequantize(base, out)
    validate_runtime_glb(out, target_height)


def convert_existing_base(src_name: str, out_name: str, target_height: float) -> None:
    src = SRC / src_name
    if not src.exists():
        print(f"warning: optional background source missing: {src_name}")
        return
    out = OUT / out_name
    dequantize(src, out)
    validate_runtime_glb(out, target_height)


def configure_extracted_texture_imports() -> None:
    """Enable mipmaps for any Godot-extracted vegetation texture sidecars already present."""
    for path in OUT.glob("*.png.import"):
        if not ("_color" in path.name or "_normal" in path.name or "_orm" in path.name):
            continue
        text = path.read_text(encoding="utf-8")
        updated = text.replace("mipmaps/generate=false", "mipmaps/generate=true")
        if updated != text:
            path.write_text(updated, encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for args in LOD0_ASSETS:
        convert_staged_lod0(*args)
    for args in BACKGROUND_ASSETS:
        convert_existing_base(*args)
    configure_extracted_texture_imports()


if __name__ == "__main__":
    main()
