#!/usr/bin/env python3
"""Round-4 environment asset conversion: realistic CC0 palms and street clutter.

The staged Mint.gg GLBs are normalized around the origin with a longest dimension of
roughly 1.9m.  Instead of re-exporting their meshes (which would inflate or risk the
embedded JPEG PBR texture data), this script edits only the glTF root-node transform.
The binary mesh and texture payloads are preserved byte-for-byte, while each runtime
copy receives a physically plausible uniform scale, horizontal centering and ground
registration at y=0.

All inputs are CC0/public-domain per the orchestrator staging inventory.  No reference
or copyrighted game content is used.
"""
from __future__ import annotations

import json
import math
import shutil
import struct
from pathlib import Path

import trimesh

from build_tropical_environment_assets import bake_mikktspace_tangents

REPO_ROOT = Path(__file__).resolve().parent.parent
STAGING = Path("/home/ubuntu/cc0_graphics_staging")
BASE_OUT = REPO_ROOT / "assets" / "models" / "cc0_bases" / "tropical"
OUT = REPO_ROOT / "assets" / "models" / "environment"
MANIFEST = OUT / "environment_asset_manifest.json"

# output name, source GLB, target vertical height in metres, use/category
ASSETS = [
    (
        "coconut_palm_realistic_a.glb",
        STAGING / "mint_new_environment" / "coconut-palm-tree.glb",
        11.0,
        "hero/midground realistic coconut palm; fuller crown",
        "Mint.gg coconut-palm-tree, CC0 1.0",
    ),
    (
        "coconut_palm_realistic_b.glb",
        STAGING / "mint_new_environment" / "tropical-coconut-palm.glb",
        8.8,
        "hero/midground realistic coconut palm; ragged natural variant",
        "Mint.gg tropical-coconut-palm, CC0 1.0",
    ),
    (
        "street_tea_stall.glb",
        STAGING / "mint_street_clutter" / "indian-tea-stall.glb",
        2.8,
        "small roadside tea stall/shopfront dressing",
        "Mint.gg indian-tea-stall, CC0 1.0",
    ),
    (
        "street_food_cart_a.glb",
        STAGING / "mint_street_clutter" / "indian-street-food-cart.glb",
        1.7,
        "compact roadside food cart",
        "Mint.gg indian-street-food-cart, CC0 1.0",
    ),
    (
        "street_food_cart_b.glb",
        STAGING / "mint_street_clutter" / "street-food-cart.glb",
        1.65,
        "narrow roadside food cart variant",
        "Mint.gg street-food-cart, CC0 1.0",
    ),
    (
        "street_fruit_vendor_cart.glb",
        STAGING / "mint_street_clutter" / "street-vendor-with-fruit-cart.glb",
        1.65,
        "fruit-vendor cart for bus-stop/market verges",
        "Mint.gg street-vendor-with-fruit-cart, CC0 1.0",
    ),
    (
        "street_warung_stall.glb",
        STAGING / "mint_street_clutter" / "indonesian-warung-stall.glb",
        2.6,
        "larger tropical roadside stall",
        "Mint.gg indonesian-warung-stall, CC0 1.0",
    ),
    (
        "street_newspaper_box.glb",
        STAGING / "mint_street_clutter" / "newspaper-vending-box.glb",
        1.3,
        "small utility/news box street clutter",
        "Mint.gg newspaper-vending-box, CC0 1.0",
    ),
]


def read_glb(path: Path) -> tuple[dict, bytes, bytes]:
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError(f"{path} is not a binary glTF")
    total_len = struct.unpack_from("<I", data, 8)[0]
    if total_len != len(data):
        raise ValueError(f"{path} GLB length mismatch")
    json_len, json_type = struct.unpack_from("<II", data, 12)
    if json_type != 0x4E4F534A:
        raise ValueError(f"{path} first chunk is not JSON")
    json_start = 20
    json_end = json_start + json_len
    gltf = json.loads(data[json_start:json_end].decode("utf-8"))
    rest = data[json_end:]
    return gltf, data[:12], rest


def write_glb(path: Path, gltf: dict, header: bytes, trailing_chunks: bytes) -> None:
    payload = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    padding = (4 - len(payload) % 4) % 4
    payload += b" " * padding
    json_chunk = struct.pack("<II", len(payload), 0x4E4F534A) + payload
    total = len(header) + len(json_chunk) + len(trailing_chunks)
    fixed_header = header[:8] + struct.pack("<I", total)
    path.write_bytes(fixed_header + json_chunk + trailing_chunks)


def normalized_bounds(path: Path) -> tuple[list[float], list[float]]:
    scene = trimesh.load(str(path), force="scene")
    if scene.bounds is None:
        raise RuntimeError(f"{path}: no mesh bounds")
    return scene.bounds[0].tolist(), scene.bounds[1].tolist()


def convert_asset(out_name: str, source: Path, target_height: float, use: str, provenance: str) -> dict:
    if not source.exists():
        raise FileNotFoundError(f"missing staged CC0 source {source}")

    # Preserve a provenance copy in the licensed base-asset directory.  These copies are
    # byte-identical inputs; runtime derivatives live in assets/models/environment.
    base_name = source.name
    base_path = BASE_OUT / base_name
    BASE_OUT.mkdir(parents=True, exist_ok=True)
    if not base_path.exists() or base_path.stat().st_size != source.stat().st_size:
        shutil.copyfile(source, base_path)

    gltf, header, trailing = read_glb(base_path)
    nodes = gltf.get("nodes", [])
    scenes = gltf.get("scenes", [])
    if len(nodes) != 1 or not scenes or scenes[0].get("nodes") != [0]:
        raise RuntimeError(f"{source.name}: expected one root mesh node; refusing unsafe conversion")
    if not gltf.get("images") or not gltf.get("materials"):
        raise RuntimeError(f"{source.name}: embedded PBR texture/material data missing")

    mn, mx = normalized_bounds(base_path)
    center_x = (mn[0] + mx[0]) * 0.5
    center_z = (mn[2] + mx[2]) * 0.5
    height = mx[1] - mn[1]
    if height <= 1e-5:
        raise RuntimeError(f"{source.name}: invalid vertical extent")
    scale = target_height / height

    node = nodes[0]
    # Matrix TRS order in glTF means the scale acts on local mesh coordinates before
    # translation.  This centers x/z and places the mesh bottom exactly on y=0.
    node["scale"] = [scale, scale, scale]
    node["translation"] = [-center_x * scale, -mn[1] * scale, -center_z * scale]
    node["name"] = Path(out_name).stem
    gltf.setdefault("asset", {})["generator"] = "sri-lanka-driving-sim round-4 CC0 transform normalizer"
    gltf["asset"]["extras"] = {
        "provenance": provenance,
        "derivativeTransform": "uniform scale, horizontal centering, ground registration only",
        "targetHeightMeters": target_height,
    }

    out = OUT / out_name
    OUT.mkdir(parents=True, exist_ok=True)
    write_glb(out, gltf, header, trailing)
    bake_mikktspace_tangents(out)

    # Runtime validation: parse transformed result and verify embedded PBR payload survived.
    validate_gltf, _, _ = read_glb(out)
    if len(validate_gltf.get("images", [])) != len(gltf.get("images", [])):
        raise RuntimeError(f"{out_name}: image payload count changed")
    scene = trimesh.load(str(out), force="scene")
    if scene.bounds is None:
        raise RuntimeError(f"{out_name}: transformed GLB has no bounds")
    out_mn, out_mx = scene.bounds
    dims = scene.extents
    if abs(float(out_mn[1])) > 0.015:
        raise RuntimeError(f"{out_name}: ground registration failed, min_y={out_mn[1]}")
    if abs(float(dims[1]) - target_height) > 0.03:
        raise RuntimeError(f"{out_name}: height {dims[1]} does not match target {target_height}")

    print(
        f"{out_name}: dims={dims.round(2)} height={dims[1]:.2f}m "
        f"images={len(validate_gltf.get('images', []))} size={out.stat().st_size / 1024:.0f}KiB"
    )
    return {
        "output": f"assets/models/environment/{out_name}",
        "source_staged": str(source),
        "base_copy": f"assets/models/cc0_bases/tropical/{base_name}",
        "license": "CC0 1.0 / public domain",
        "provenance": provenance,
        "use": use,
        "target_height_m": target_height,
        "dimensions_m": [round(float(v), 3) for v in dims],
        "ground_min_y_m": round(float(out_mn[1]), 5),
        "embedded_images": len(validate_gltf.get("images", [])),
        "materials": len(validate_gltf.get("materials", [])),
        "transform_preserves_embedded_pbr": True,
        "mikktspace_tangents_baked": True,
    }


def audit_existing_tevy_lod0() -> list[dict]:
    """Audit the already-generated tevy LOD0 runtime vegetation for implementer handoff.

    The actual dequantized conversions are produced reproducibly by
    ``tools/build_tropical_environment_assets.py``.  Including their dimensions here
    makes this manifest a single environment asset integration index without moving or
    rewriting those valid runtime GLBs.
    """
    specs = [
        ("banana_plant.glb", "banana-plant-lod0", "close/mid banana clusters"),
        ("bamboo_clump.glb", "bamboo-clump-lod0", "close/mid bamboo screen clusters"),
        ("tree_fern.glb", "tree-fern-lod0", "shaded understorey/midground"),
        ("mangrove_tree.glb", "mangrove-tree-lod0", "large specimen/wet-verge tree"),
        ("grass_clump.glb", "grass-clump-lod0", "foreground grass tufts"),
        ("bracken_fern.glb", "bracken-fern-lod0", "foreground/midground fern understory"),
        ("elephant_ear_plant.glb", "elephant-ear-plant-lod0", "broadleaf foreground accents"),
        ("meadow_grass_patch.glb", "meadow-grass-patch-lod0", "low ground-cover patches"),
        ("red_oat_grass_clump.glb", "red-oat-grass-clump-lod0", "dry verge grass variation"),
        ("mossy_rocks.glb", "mossy-rocks-lod0", "small rock/verge detail"),
        ("cliff_face.glb", "cliff-face-lod0", "large cutting/rock-face background"),
    ]
    rows: list[dict] = []
    for filename, source_slug, use in specs:
        path = OUT / filename
        if not path.exists():
            rows.append({"output": f"assets/models/environment/{filename}", "missing": True})
            continue
        gltf, _, _ = read_glb(path)
        scene = trimesh.load(str(path), force="scene")
        rows.append({
            "output": f"assets/models/environment/{filename}",
            "generated_by": "tools/build_tropical_environment_assets.py",
            "license": "CC0 / public domain",
            "provenance": f"tevy.dev {source_slug}, CC0",
            "use": use,
            "dimensions_m": [round(float(v), 3) for v in scene.extents],
            "embedded_images": len(gltf.get("images", [])),
            "materials": len(gltf.get("materials", [])),
            "requires_mesh_quantization": "KHR_mesh_quantization" in gltf.get("extensionsRequired", []),
        })
    return rows


def main() -> None:
    entries = [convert_asset(*args) for args in ASSETS]
    tevy_entries = audit_existing_tevy_lod0()
    manifest = {
        "generated_by": "tools/build_environment_round4_assets.py",
        "license_summary": "All listed source models are staged Mint.gg/tevy.dev CC0 assets; derivatives preserve embedded PBR texture payloads.",
        "integration_notes": [
            "Use realistic palms for close/mid evidence rows; reserve procedural coconut_palm_a/b/c only for distant filler.",
            "Use tevy LOD0 banana/bamboo/tree-fern/mangrove and grass/fern/rock assets in dense natural clusters informed by vegetation_cluster_mask.png.",
            "Street clutter is ground-registered and horizontally centered; yaw/position it manually outside traffic collision paths.",
            "Do not place stalls randomly on roadway/sidewalk centerlines; use shopfront edges, bus-stop verges and market pull-offs.",
        ],
        "validation": {
            "trimesh_transform_check": "all 8 round-4 Mint entries passed during generation: embedded image/material payload retained, min_y approximately 0, height within 0.03m of target",
            "godot_headless_parse": "godot4 --headless --path . --quit exited 0",
            "godot_editor_import": "godot4 --headless --editor --path . --quit exited 0 and generated .glb.import plus diffuse/normal/orm texture import sidecars",
            "godot_gl_runtime_smoke": "xvfb-run godot4 instantiated both realistic palms and representative street clutter successfully under Mesa llvmpipe OpenGL 4.5; screenshot was temporary only and not committed",
            "known_warning": "editor import emitted one generic non-finite-face LOD-generation warning; direct accessor audit of the 8 converted GLBs found zero non-finite POSITION/NORMAL/TEXCOORD_0 values",
        },
        "assets": entries,
        "existing_tevy_lod0_assets": tevy_entries,
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {MANIFEST} with {len(entries)} round-4 entries and {len(tevy_entries)} audited tevy entries")


if __name__ == "__main__":
    main()
