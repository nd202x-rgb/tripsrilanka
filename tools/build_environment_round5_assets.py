#!/usr/bin/env python3
"""Round-5 environment conversion: CC0 tropical streetscape/railway architecture.

The staged Mint.gg architecture GLBs are normalized around the origin with a longest
side of roughly 1.9m.  This script performs a narrow runtime-derivative transform only:
uniform scaling to plausible Sri Lankan building dimensions, x/z centering, and ground
registration at y=0.  Binary mesh buffers and embedded baseColor/normal/ORM texture
payloads are preserved byte-for-byte; no reference-game or copyrighted content is used.

The converted rows/stations are intended as midground/background architecture.  Their
photogrammetry carries real columns, shutters, canopies, roof clutter and weathering,
but close edges can be smeared, so the integration pass should compose them at plausible
setbacks rather than using them as macro hero meshes.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import struct
from pathlib import Path

import trimesh

from build_tropical_environment_assets import bake_mikktspace_tangents

REPO_ROOT = Path(__file__).resolve().parent.parent
STAGING = Path("/home/ubuntu/cc0_graphics_staging")
ARCH_STAGING = STAGING / "mint_architecture"
BASE_OUT = REPO_ROOT / "assets" / "models" / "cc0_bases" / "tropical"
OUT = REPO_ROOT / "assets" / "models" / "environment"
MANIFEST = OUT / "environment_round5_asset_manifest.json"

# output, source, sha256, target height, use note
ARCHITECTURE = [
    (
        "streetscape_asian_shophouse_row.glb",
        "asian-shophouse-row.glb",
        "72c382927f03999c60799188d13eb2542f5864619a0c10788dc19de05d7622c5",
        7.2,
        "two-storey Colombo/Katunayake shophouse frontage; genuine columns, shutters, stained clay roofs and deep arcades",
    ),
    (
        "streetscape_indian_market_row.glb",
        "indian-market-shop-row.glb",
        "c97de1c9d96e3bbcd375232216d7a869cc4c47d97e02edc6d0f0992f284ef86f",
        5.6,
        "lower market/shop row variation for midground streetscape breaks and imperfect rooflines",
    ),
    (
        "railway_station_indian.glb",
        "indian-railway-station.glb",
        "1452a7468c8c70f7de9b987737017668b566b948d2f7be8be25d7fccb098adf5",
        5.4,
        "small railway wayside station/platform canopy context near Ja-Ela",
    ),
    (
        "railway_station_brick.glb",
        "brick-train-station.glb",
        "887f22c36f02e2e6e95b138974c87bfe46414acc1bf8c833f65869a773b13a12",
        6.8,
        "brick railway station with canopy/chimney/roof detail for distant or oblique midground views",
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
    return gltf, data[:12], data[json_end:]


def write_glb(path: Path, gltf: dict, header: bytes, trailing_chunks: bytes) -> None:
    payload = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    payload += b" " * ((4 - len(payload) % 4) % 4)
    json_chunk = struct.pack("<II", len(payload), 0x4E4F534A) + payload
    total = len(header) + len(json_chunk) + len(trailing_chunks)
    path.write_bytes(header[:8] + struct.pack("<I", total) + json_chunk + trailing_chunks)


def bounds(path: Path) -> tuple[list[float], list[float], list[float]]:
    scene = trimesh.load(str(path), force="scene")
    if scene.bounds is None:
        raise RuntimeError(f"{path}: no mesh bounds")
    return scene.bounds[0].tolist(), scene.bounds[1].tolist(), scene.extents.tolist()


def convert_architecture(out_name: str, source_name: str, expected_sha256: str, target_height: float, use: str) -> dict:
    source = ARCH_STAGING / source_name
    if not source.exists():
        raise FileNotFoundError(f"missing staged CC0 architecture source {source}")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest != expected_sha256:
        raise RuntimeError(f"{source_name}: sha256 mismatch ({digest}); refusing unverified asset")

    BASE_OUT.mkdir(parents=True, exist_ok=True)
    base = BASE_OUT / source_name
    if not base.exists() or base.stat().st_size != source.stat().st_size:
        shutil.copyfile(source, base)

    gltf, header, trailing = read_glb(base)
    nodes = gltf.get("nodes", [])
    scenes = gltf.get("scenes", [])
    if len(nodes) != 1 or not scenes or scenes[0].get("nodes") != [0]:
        raise RuntimeError(f"{source_name}: expected a single root mesh node; refusing unsafe conversion")
    if len(gltf.get("images", [])) < 3 or not gltf.get("materials"):
        raise RuntimeError(f"{source_name}: embedded baseColor/ORM/normal payload missing")

    mn, mx, _ = bounds(base)
    height = mx[1] - mn[1]
    if height <= 1e-5:
        raise RuntimeError(f"{source_name}: invalid vertical extent")
    scale = target_height / height
    center_x = (mn[0] + mx[0]) * 0.5
    center_z = (mn[2] + mx[2]) * 0.5

    node = nodes[0]
    node["name"] = Path(out_name).stem
    node["scale"] = [scale, scale, scale]
    node["translation"] = [-center_x * scale, -mn[1] * scale, -center_z * scale]
    node.pop("rotation", None)

    # Mint already supplies scanned baseColor plus metallic/roughness and normal data.
    # Preserve those material response bytes/factors exactly: exposure and sunset grading
    # are integration concerns, not something to bake destructively into the asset handoff.

    gltf.setdefault("asset", {})["generator"] = "sri-lanka-driving-sim round-5 CC0 architecture normalizer"
    gltf["asset"]["extras"] = {
        "provenance": f"Mint.gg {source_name.removesuffix('.glb')}, CC0 1.0",
        "source_sha256": digest,
        "derivativeTransform": "uniform scale, horizontal centering, ground registration; embedded PBR payload preserved",
        "recommendedUse": "midground/background architecture; avoid macro hero closeups because photogrammetry edges can smear",
        "targetHeightMeters": target_height,
    }

    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / out_name
    write_glb(out, gltf, header, trailing)
    bake_mikktspace_tangents(out)

    parsed, _, _ = read_glb(out)
    if len(parsed.get("images", [])) != len(gltf.get("images", [])):
        raise RuntimeError(f"{out_name}: embedded image count changed")
    out_mn, _out_mx, dims = bounds(out)
    if abs(out_mn[1]) > 0.02:
        raise RuntimeError(f"{out_name}: ground registration failed, min_y={out_mn[1]}")
    if abs(dims[1] - target_height) > 0.04:
        raise RuntimeError(f"{out_name}: height {dims[1]} does not match target {target_height}")

    print(
        f"{out_name}: dims={[round(v,2) for v in dims]} height={dims[1]:.2f}m "
        f"images={len(parsed.get('images', []))} size={out.stat().st_size/1024:.0f}KiB"
    )
    return {
        "output": f"assets/models/environment/{out_name}",
        "base_copy": f"assets/models/cc0_bases/tropical/{source_name}",
        "source_staged": str(source),
        "source_sha256": digest,
        "license": "CC0 1.0 / public domain",
        "provenance": f"Mint.gg {source_name.removesuffix('.glb')}, CC0 1.0",
        "use": use,
        "recommended_distance": "midground/background, oblique or partially occluded framing",
        "front_direction_local": "+Z (validated visually; yaw the node so +Z faces the street/platform viewer)",
        "target_height_m": target_height,
        "dimensions_m": [round(float(v), 3) for v in dims],
        "ground_min_y_m": round(float(out_mn[1]), 5),
        "embedded_images": len(parsed.get("images", [])),
        "materials": len(parsed.get("materials", [])),
        "transform_preserves_embedded_pbr": True,
        "mikktspace_tangents_baked": True,
    }


def audit_key_round5_surfaces() -> list[dict]:
    """Index the implementation-ready PBR texture families generated by texture_gen.py."""
    rows = []
    for prefix, use in [
        ("asphalt", "marking-free ambientCG Asphalt030 road tile, no baked lane paint"),
        ("asphalt_variant", "weathered secondary asphalt splat tile"),
        ("concrete_sidewalk", "matte photogrammetric sidewalk/paved concrete"),
        ("concrete_curb", "darker matte curb/gutter/crossing concrete variant"),
        ("grass_tropical", "photogrammetric tropical grass with dry patches/soil breaks"),
        ("laterite_soil", "red granular kabook/laterite verge soil"),
        ("rock_ground", "weathered tropical rock/cutting texture"),
        ("ballast_stones", "individual-stone railway ballast texture"),
        ("leaf_litter", "organic litter for vegetation bases"),
    ]:
        names = [f"{prefix}_albedo.png", f"{prefix}_normal.png", f"{prefix}_roughness.png", f"{prefix}_ao.png"]
        present = {name: (OUT.parent.parent / "textures" / "world" / name).exists() for name in names}
        rows.append({"texture_prefix": prefix, "use": use, "required_maps_present": present})
    return rows


def audit_lod0_vegetation() -> list[dict]:
    rows = []
    for filename, use in [
        ("banana_plant.glb", "close/midground banana clusters"),
        ("bamboo_clump.glb", "dense bamboo screens"),
        ("tree_fern.glb", "shaded tropical understorey"),
        ("mangrove_tree.glb", "large specimen/canopy tree"),
        ("grass_clump.glb", "foreground grass tufts"),
        ("meadow_grass_patch.glb", "low ground-cover patches"),
        ("bracken_fern.glb", "fern understory"),
        ("elephant_ear_plant.glb", "broadleaf foreground accents"),
    ]:
        path = OUT / filename
        if not path.exists():
            rows.append({"output": f"assets/models/environment/{filename}", "missing": True})
            continue
        gltf, _, _ = read_glb(path)
        _mn, _mx, dims = bounds(path)
        rows.append({
            "output": f"assets/models/environment/{filename}",
            "generated_by": "tools/build_tropical_environment_assets.py",
            "license": "CC0 / public domain",
            "use": use,
            "dimensions_m": [round(float(v), 3) for v in dims],
            "embedded_images": len(gltf.get("images", [])),
            "materials": len(gltf.get("materials", [])),
            "alpha_masked_foliage": any(m.get("alphaMode") == "MASK" for m in gltf.get("materials", [])),
        })
    return rows


def main() -> None:
    entries = [convert_architecture(*args) for args in ARCHITECTURE]
    manifest = {
        "generated_by": "tools/build_environment_round5_assets.py",
        "license_summary": "Architecture derivatives are staged Mint.gg CC0 models; vegetation listed here is tevy.dev CC0; surface textures are ambientCG CC0 derivatives plus procedural noise/decals.",
        "integration_notes": [
            "Use the shophouse/market rows as varied midground streetscape masses with real columns/shutters/arcades; do not tile one obvious clone continuously.",
            "Use railway station assets as Ja-Ela railway context at plausible setbacks; close photogrammetry edges can be smeared, so favor oblique/midground framing.",
            "Continue using close/mid tevy LOD0 vegetation and realistic Mint palms; procedural foliage should remain distant filler only.",
            "Concrete materials generated in round 5 are deliberately matte; do not reuse the old raw Concrete034 roughness response that made the railway strip read wet/mirror-like.",
        ],
        "validation": {
            "sha256_verified": True,
            "trimesh_transform_check": "all architecture outputs passed embedded-texture, ground-registration and target-height checks during generation",
            "godot_headless_resource_load": "Godot 4.3 loaded all four architecture GLBs plus representative tevy LOD0 vegetation and round-5 textures with non-null meshes/textures",
            "godot_gl_runtime_smoke": "xvfb Mesa llvmpipe OpenGL 4.5 probe rendered the architecture/vegetation/surface set successfully; temporary screenshot was not committed",
            "front_orientation": "visual probes confirmed detailed street/platform facades face local +Z in the unrotated runtime GLBs",
        },
        "architecture_assets": entries,
        "lod0_tropical_vegetation": audit_lod0_vegetation(),
        "surface_texture_sets": audit_key_round5_surfaces(),
        "wear_grime_and_transition_maps": [
            "assets/textures/world/road_wear_grime.png",
            "assets/textures/world/road_wheel_tracks_decal.png",
            "assets/textures/world/road_wheel_polish_roughness.png",
            "assets/textures/world/road_tar_seams_decal.png",
            "assets/textures/world/road_crack_decal.png",
            "assets/textures/world/road_patch_repair_decal.png",
            "assets/textures/world/road_oil_stains_decal.png",
            "assets/textures/world/road_edge_dust_decal.png",
            "assets/textures/world/road_puddle_decal.png",
            "assets/textures/world/asphalt_macro_blend.png",
            "assets/textures/world/grass_macro_blend.png",
            "assets/textures/world/verge_relief_height.png",
            "assets/textures/world/soil_shoulder_transition_decal.png",
            "assets/textures/world/curb_edge_chip_decal.png",
            "assets/textures/world/laterite_soil_height.png",
            "assets/textures/world/vegetation_cluster_mask.png",
            "assets/textures/world/exposed_roots_decal.png",
        ],
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {MANIFEST} with {len(entries)} round-5 architecture entries")


if __name__ == "__main__":
    main()
