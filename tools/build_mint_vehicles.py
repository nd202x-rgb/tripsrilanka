#!/usr/bin/env python3
"""Build runtime vehicle/pedestrian derivatives from staged Mint.gg CC0 GLBs.

License/provenance: the source GLBs in /home/ubuntu/cc0_graphics_staging are
Mint.gg free models explicitly distributed as CC0 1.0 (public domain;
commercial use allowed; no attribution required).  Source slugs/URLs and the
normalization contract are recorded in the generated JSON manifests.  No
reference-game or otherwise restricted asset is used here.

Runtime contract: forward -Z, up +Y, X/Z centered on the origin, lowest vertex
at Y=0.  Embedded baseColor/normal/metallicRoughness textures are preserved as
1024px WebP for AI/runtime use (a deliberate 1280x720 evidence-quality vs
memory/bandwidth tradeoff). Geometry simplification is disabled. Static AI/pedestrian
shells bake their source hierarchy into a single visual mesh; rigged gameplay
assets are handled separately so required nodes/clips survive.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pygltflib
import trimesh

REPO_ROOT = Path(__file__).resolve().parent.parent
STAGING = Path("/home/ubuntu/cc0_graphics_staging")
SOURCE_COPY_DIR = REPO_ROOT / "assets" / "models" / "cc0_bases" / "mint"
TRAFFIC_DIR = REPO_ROOT / "assets" / "models" / "traffic"
VEHICLE_DIR = REPO_ROOT / "assets" / "models" / "vehicles"
PASSENGER_DIR = REPO_ROOT / "assets" / "models" / "passengers"

# output, source, target length/height, width, height (vehicles).  All three
# target dimensions are baked exactly.  Mint fronts point +Z, so vehicles are
# yawed 180° into the project's forward -Z contract.
VEHICLE_SPECS = [
    {
        "output": "toyota_prius.glb",
        "source": "mint_silver_sedan.glb",
        "slug": "silver-sedan-car",
        "out_dir": TRAFFIC_DIR,
        "length": 4.48,
        "width": 1.76,
        "height": 1.48,
        "kind": "traffic sedan",
    },
    {
        "output": "suzuki_alto.glb",
        "source": "mint_compact_hatchback.glb",
        "slug": "teal-compact-hatchback",
        "out_dir": TRAFFIC_DIR,
        "length": 3.40,
        "width": 1.48,
        "height": 1.47,
        "kind": "traffic hatchback",
    },
    {
        "output": "toyota_hiace.glb",
        "source": "mint_delivery_van.glb",
        "slug": "white-delivery-van",
        "out_dir": TRAFFIC_DIR,
        "length": 4.70,
        "width": 1.70,
        "height": 1.98,
        "kind": "traffic van",
    },
    {
        "output": "lorry_truck.glb",
        "source": "mint_decorated_truck.glb",
        "slug": "pakistani-decorated-truck",
        "out_dir": TRAFFIC_DIR,
        "length": 6.20,
        "width": 2.15,
        "height": 2.95,
        "kind": "decorated South Asian lorry",
    },
    {
        "output": "motorcycle.glb",
        "source": "mint_commuter_motorcycle.glb",
        "slug": "red-commuter-motorcycle",
        "out_dir": TRAFFIC_DIR,
        "length": 2.05,
        "width": 0.72,
        "height": 1.15,
        "kind": "commuter motorcycle",
    },
    {
        # Detailed modern transit bus for AI traffic.  The legacy playable
        # sltb_red_bus.glb remains untouched for fleet compatibility; this
        # realistic static shell is only a traffic visual and is normalized to
        # the exact AI collision footprint below.
        "output": "sltb_city_bus.glb",
        "source": "mint_city_transit_bus.glb",
        "slug": "city-transit-bus",
        "out_dir": TRAFFIC_DIR,
        "length": 9.75,
        "width": 2.38,
        "height": 3.05,
        "kind": "city transit bus",
    },
    {
        # Runtime-ready realistic rickshaw replacement.  The legacy playable
        # Bajaj GLB is intentionally not overwritten because it has rigged
        # wheel nodes; integration can select this static mesh for AI traffic.
        "output": "mint_auto_rickshaw.glb",
        "source": "mint_auto_rickshaw.glb",
        "slug": "auto-rickshaw",
        "out_dir": VEHICLE_DIR,
        "length": 2.54,
        "width": 1.38,
        "height": 1.74,
        "kind": "auto rickshaw",
    },
]

PEDESTRIAN_SPECS = [
    {
        "output": "waiting_pedestrian_man.glb",
        "source": "mint_pedestrian_man.glb",
        "slug": "walking-pedestrian-man",
        "height": 1.78,
        "kind": "waiting pedestrian man",
    },
    {
        "output": "waiting_pedestrian_woman.glb",
        "source": "mint_pedestrian_woman.glb",
        "slug": "walking-pedestrian-woman",
        "height": 1.70,
        "kind": "waiting pedestrian woman",
    },
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def baked_mesh(scene: trimesh.Scene) -> trimesh.Trimesh:
    meshes: list[trimesh.Trimesh] = []
    for node in scene.graph.nodes_geometry:
        xf, geom_name = scene.graph[node]
        mesh = scene.geometry[geom_name].copy()
        mesh.apply_transform(np.asarray(xf))
        meshes.append(mesh)
    if len(meshes) == 1:
        return meshes[0]
    return trimesh.util.concatenate(meshes)


def rotate_y_mesh(mesh: trimesh.Trimesh, degrees: float) -> None:
    a = np.deg2rad(degrees)
    rot = np.array([
        [np.cos(a), 0.0, np.sin(a), 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [-np.sin(a), 0.0, np.cos(a), 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ])
    mesh.apply_transform(rot)


def normalize_vehicle(src: Path, raw_out: Path, length: float, width: float, height: float) -> dict[str, float | list[float]]:
    scene = trimesh.load(str(src), force="scene")
    mesh = baked_mesh(scene)
    extents = mesh.bounds[1] - mesh.bounds[0]

    # Bake the real-world dimension contract exactly on all three axes.  Mint
    # source GLBs are normalized display models rather than dimensionally true
    # vehicles, so independent axis correction is required; length/width in
    # particular must agree with the gameplay collision specification.
    sx = width / float(extents[0])
    sy = height / float(extents[1])
    sz = length / float(extents[2])
    mesh.apply_transform(np.diag([sx, sy, sz, 1.0]))

    # Mint vehicle fronts point toward +Z (most obvious on the single-front-
    # wheel auto rickshaw).  Project contract is forward -Z.
    rotate_y_mesh(mesh, 180.0)

    bounds = mesh.bounds
    center_xz = (bounds[0] + bounds[1]) * 0.5
    mesh.apply_translation([-center_xz[0], -bounds[0, 1], -center_xz[2]])
    raw_out.parent.mkdir(parents=True, exist_ok=True)
    mesh.export(str(raw_out))
    final_extents = mesh.bounds[1] - mesh.bounds[0]
    return {
        "source_extents_xyz": [float(v) for v in extents],
        "scale_xyz": [float(sx), float(sy), float(sz)],
        "normalized_extents_xyz": [float(v) for v in final_extents],
        "min_y": float(mesh.bounds[0, 1]),
        "yaw_degrees": 180.0,
    }


def normalize_pedestrian(src: Path, raw_out: Path, height: float) -> dict[str, float | list[float]]:
    scene = trimesh.load(str(src), force="scene")
    mesh = baked_mesh(scene)
    extents = mesh.bounds[1] - mesh.bounds[0]
    scale = height / float(extents[1])
    mesh.apply_transform(trimesh.transformations.scale_matrix(scale))
    bounds = mesh.bounds
    center_xz = (bounds[0] + bounds[1]) * 0.5
    mesh.apply_translation([-center_xz[0], -bounds[0, 1], -center_xz[2]])
    raw_out.parent.mkdir(parents=True, exist_ok=True)
    mesh.export(str(raw_out))
    return {
        "source_extents_xyz": [float(v) for v in extents],
        "scale_xyz": [float(scale), float(scale), float(scale)],
        "normalized_extents_xyz": [float(v) for v in (mesh.bounds[1] - mesh.bounds[0])],
        "min_y": float(mesh.bounds[0, 1]),
        "yaw_degrees": 0.0,
    }


def optimize_glb(raw: Path, final: Path) -> None:
    final.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "npx", "--yes", "@gltf-transform/cli", "optimize", str(raw), str(final),
        "--compress", "false",
        "--texture-compress", "webp",
        "--texture-size", "1024",
        "--simplify", "false",
        "--flatten", "false",
        "--join", "false",
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def verify_glb(path: Path) -> dict[str, object]:
    scene = trimesh.load(str(path), force="scene")
    extents = scene.bounds[1] - scene.bounds[0]
    return {
        "bytes": path.stat().st_size,
        "extents_xyz": [round(float(v), 4) for v in extents],
        "min_y": round(float(scene.bounds[0, 1]), 5),
        "geometry_count": len(scene.geometry),
    }



def prepare_animated_walker(final: Path) -> dict[str, object]:
    """Copy the rigged tevy CC0 casual walker and normalize its root transform.

    Direct glTF patching is essential here: trimesh would discard the skeleton
    and the idle/walk/wave animation clips.  The source is normalized to 2m;
    scale the single root to a Sri Lankan-street-appropriate 1.75m and ground
    the scaled -1..1 vertical source bounds at Y=0.  KTX2 textures, skinning
    and all four clips are preserved byte-for-byte.
    """
    src = Path("/home/ubuntu/cc0_graphics_staging/dequantized/casual-walker-lod0.dequant.glb")
    gltf = pygltflib.GLTF2().load(str(src))
    if len(gltf.scenes[0].nodes) != 1:
        raise RuntimeError("casual walker does not have the expected single-root scene")
    root = gltf.nodes[int(gltf.scenes[0].nodes[0])]
    scale = 1.75 / 2.0
    root.scale = [scale, scale, scale]
    root.translation = [0.0, scale, 0.0]
    final.parent.mkdir(parents=True, exist_ok=True)
    gltf.save(str(final))
    return {
        "method": "single-root scale/ground translation patched; skeleton, idle/look_around/walk/wave clips and KTX2 textures preserved",
        "source": "casual-walker-lod0.dequant.glb",
        "source_url": "https://tevy.dev/models/casual-walker/v1/lod0.glb",
        "license": "CC0/public domain (tevy.dev)",
        "target_height_m": 1.75,
        "animations": [a.name for a in gltf.animations],
    }

def copy_sources() -> dict[str, dict[str, str]]:
    SOURCE_COPY_DIR.mkdir(parents=True, exist_ok=True)
    copied: dict[str, dict[str, str]] = {}
    for spec in VEHICLE_SPECS + PEDESTRIAN_SPECS:
        src = STAGING / spec["source"]
        dst = SOURCE_COPY_DIR / spec["source"]
        if not dst.exists() or sha256(src) != sha256(dst):
            shutil.copy2(src, dst)
        copied[spec["source"]] = {
            "sha256": sha256(src),
            "source_url": f"https://mint.gg/free-3d-models/{spec['slug']}",
            "license": "CC0 1.0 (public domain; commercial use allowed; no attribution required)",
        }
    return copied


def main() -> None:
    copied = copy_sources()
    manifest: dict[str, object] = {
        "generator": "tools/build_mint_vehicles.py",
        "coordinate_contract": "forward -Z, up +Y, X/Z centered, lowest vertex at Y=0",
        "license_summary": "All inputs are Mint.gg CC0 1.0 GLBs with embedded PBR textures.",
        "sources": copied,
        "outputs": {},
    }
    with tempfile.TemporaryDirectory(prefix="mint_normalize_") as td:
        temp = Path(td)
        for spec in VEHICLE_SPECS:
            src = STAGING / spec["source"]
            raw = temp / spec["output"]
            norm = normalize_vehicle(src, raw, float(spec["length"]), float(spec["width"]), float(spec["height"]))
            final = spec["out_dir"] / spec["output"]  # type: ignore[operator]
            optimize_glb(raw, final)
            verification = verify_glb(final)
            print(f"[mint] {spec['output']}: {verification['extents_xyz']} minY={verification['min_y']} {verification['bytes']/1024:.0f}KiB")
            manifest["outputs"][str(final.relative_to(REPO_ROOT))] = {  # type: ignore[index]
                "kind": spec["kind"], "source": spec["source"], "normalization": norm, "verification": verification,
            }
        for spec in PEDESTRIAN_SPECS:
            src = STAGING / spec["source"]
            raw = temp / spec["output"]
            norm = normalize_pedestrian(src, raw, float(spec["height"]))
            final = PASSENGER_DIR / spec["output"]
            optimize_glb(raw, final)
            verification = verify_glb(final)
            print(f"[mint] {spec['output']}: {verification['extents_xyz']} minY={verification['min_y']} {verification['bytes']/1024:.0f}KiB")
            manifest["outputs"][str(final.relative_to(REPO_ROOT))] = {  # type: ignore[index]
                "kind": spec["kind"], "source": spec["source"], "normalization": norm, "verification": verification,
            }

    animated = PASSENGER_DIR / "casual_walker_animated.glb"
    anim_info = prepare_animated_walker(animated)
    anim_scene = trimesh.load(str(animated), force="scene")
    anim_verify = {
        "bytes": animated.stat().st_size,
        "extents_xyz": [round(float(v), 4) for v in (anim_scene.bounds[1] - anim_scene.bounds[0])],
        "min_y": round(float(anim_scene.bounds[0, 1]), 5),
    }
    print(f"[mint] casual_walker_animated.glb: {anim_verify['extents_xyz']} minY={anim_verify['min_y']} {anim_verify['bytes']/1024:.0f}KiB")
    manifest["outputs"][str(animated.relative_to(REPO_ROOT))] = {  # type: ignore[index]
        "kind": "rigged animated pedestrian", "normalization": anim_info, "verification": anim_verify,
    }

    manifest_path = SOURCE_COPY_DIR / "mint_asset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"[mint] wrote {manifest_path}")


if __name__ == "__main__":
    main()
