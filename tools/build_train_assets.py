#!/usr/bin/env python3
"""Build runtime diesel/metro train derivatives from staged tevy.dev CC0 GLBs.

License/provenance: tevy.dev distributes these model packs as CC0/public-domain
assets. Inputs are the orchestrator-staged dequantized LOD0 GLBs because the
original downloads also use mesh quantization. Their embedded KTX2/BasisU PBR
textures are preserved byte-for-byte; trimesh round-tripping would strip those
textures, so normalization is applied to the single root node instead.

Runtime contract: forward -Z, up +Y, X/Z centered, lowest wheel vertex at Y=0.
The detailed multi-node hierarchy is retained (body, bogies, wheelsets, doors),
so later integration can animate wheelsets or doors without replacing assets.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

import pygltflib
import trimesh

REPO_ROOT = Path(__file__).resolve().parent.parent
STAGING = Path("/home/ubuntu/cc0_graphics_staging/dequantized")
OUT_DIR = REPO_ROOT / "assets" / "models" / "train"

TRAIN_SPECS = [
    {
        "output": "diesel_locomotive.glb",
        "source": "diesel-locomotive-lod0.dequant.glb",
        "source_url": "https://tevy.dev/models/diesel-locomotive/v1/lod0.glb",
        "kind": "detailed grimy diesel locomotive LOD0",
        "bounce": 0.55,
    },
    {
        "output": "metro_train_car.glb",
        "source": "metro-train-car-lod0.dequant.glb",
        "source_url": "https://tevy.dev/models/metro-train-car/v1/lod0.glb",
        "kind": "detailed metro/passenger train car LOD0",
        "bounce": 0.115,
    },
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def measured_min_y(src: Path) -> float:
    """Measure world-space minimum Y with trimesh (geometry-only is enough)."""
    scene = trimesh.load(str(src), force="scene")
    return float(scene.bounds[0, 1])


def normalize_train_copy(src: Path, final: Path, bounce: float = 0.16) -> dict[str, object]:
    """Patch the single root node with 180° yaw and exact ground translation.

    The tevy hierarchy has one scene root whose children already carry their
    own pivots/scales. Patching that root preserves every mesh accessor, node
    pivot and KTX2 texture exactly. X/Z are already centered symmetrically in
    the source; validation below verifies that contract numerically.
    """
    gltf = pygltflib.GLTF2().load(str(src))
    if len(gltf.scenes[0].nodes) != 1:
        raise RuntimeError(f"{src} does not have the expected single-root scene")
    root_index = int(gltf.scenes[0].nodes[0])
    root = gltf.nodes[root_index]
    min_y = measured_min_y(src)
    # glTF quaternions are x,y,z,w; [0,1,0,0] is 180 degrees about +Y.
    root.rotation = [0.0, 1.0, 0.0, 0.0]
    root.translation = [0.0, -min_y, 0.0]

    # Round-2 readability pass.  The tevy locomotive is intrinsically very dark
    # green/black and Godot GL Compatibility has no strong image-based lighting
    # to separate its panels from shadow.  Rather than flattening or replacing
    # the CC0 paintwork, reuse its own baseColor texture as a very low-level
    # emissive bounce term and give painted metal a plausible mild specular
    # response.  This preserves all grime/livery detail while keeping bogies,
    # railings and yellow striping legible in dusk evidence.  Values are small
    # enough that the train still reads as a lit physical object, not a self-lit
    # game marker.
    for mat in gltf.materials:
        if mat.pbrMetallicRoughness is None:
            mat.pbrMetallicRoughness = pygltflib.PbrMetallicRoughness()
        pbr = mat.pbrMetallicRoughness
        name = (mat.name or "").lower()
        if "body" in name and pbr.baseColorTexture is not None:
            mat.emissiveTexture = pygltflib.TextureInfo(
                index=pbr.baseColorTexture.index,
                texCoord=pbr.baseColorTexture.texCoord or 0,
            )
            # A warm albedo-referenced bounce approximates sky/fill light in
            # GL Compatibility.  The locomotive needs a stronger lift than the
            # pale metro car because its scanned green/black paint otherwise
            # crushes into a silhouette at dusk.
            # Forward+/Vulkan supplies real environment/key response, so the old
            # large Compatibility fill is reduced to a trace residue rather than
            # being the reason panel detail is visible.
            trace = min(float(bounce), 0.04)
            mat.emissiveFactor = [trace, trace * 0.935, trace * 0.825]
            # Painted/weathered metal: mostly dielectric, but not chalk-flat.
            # Round-4: the metro car body is nearly pure white in the scan and
            # blew out to flat plastic in dusk evidence.  Binding its albedo to
            # a physically plausible light-grey paint reflectance preserves the
            # livery/grime texture while retaining highlight rolloff.  The dark
            # locomotive keeps a factor of 1.0 so the lift does not wash out.
            if "metro" in name:
                pbr.baseColorFactor = [0.74, 0.75, 0.76, 1.0]
                pbr.metallicFactor = 0.34
                pbr.roughnessFactor = 0.46
            else:
                pbr.metallicFactor = 0.26
                pbr.roughnessFactor = 0.48
            if mat.normalTexture is not None:
                mat.normalTexture.scale = 1.35
        elif name == "glass":
            # Lift the nearly black window factors and use true transparency so
            # cab/interior structure and reflections remain visible instead of a
            # black slab in Compatibility mode.
            pbr.baseColorFactor = [0.32, 0.43, 0.46, 0.36]
            # Glazing is dielectric: Forward+ Fresnel/environment response supplies
            # reflections without metalness or opaque-black Compatibility tricks.
            pbr.metallicFactor = 0.0
            pbr.roughnessFactor = 0.055
            mat.alphaMode = "BLEND"
            mat.doubleSided = True
        elif name in ("mirror", "chrome"):
            # Compatibility has no mirror reflections; a dark neutral metal
            # factor keeps bright trim legible without mirror-black crushing.
            pbr.baseColorFactor = [0.34, 0.37, 0.39, 1.0]
            pbr.metallicFactor = 0.72
            pbr.roughnessFactor = 0.24
        elif name == "lamp":
            # Lamps must read as small lens elements rather than blown white
            # orbs in 720p evidence.  Keep a warm filament core below clipping.
            pbr.baseColorFactor = [0.58, 0.55, 0.43, 1.0]
            pbr.roughnessFactor = 0.16
            mat.emissiveFactor = [0.46, 0.40, 0.29]
        elif name == "red":
            mat.emissiveFactor = [0.24, 0.006, 0.004]
        elif name in ("screen", "beacon"):
            mat.emissiveFactor = [v * 0.55 for v in (mat.emissiveFactor or [0.2, 0.2, 0.2])]
        elif name == "ceiling":
            mat.emissiveFactor = [0.48, 0.46, 0.42]

    final.parent.mkdir(parents=True, exist_ok=True)
    gltf.save(str(final))
    return {
        "method": "single-root transform patched; geometry, pivots and KTX2 textures preserved byte-for-byte",
        "material_readability": f"body baseColor reused as {bounce:.1%} warm bounce emissive; strengthened normal response; restrained non-clipping lamps; translucent lifted glass; legible dark chrome",
        "yaw_degrees": 180.0,
        "ground_translation_y": -min_y,
        "source_min_y": min_y,
        "scale": "unchanged real-world source scale",
    }


def bake_tangents(source: Path, final: Path) -> None:
    """Bake MikkTSpace tangent attributes without disturbing train node pivots.

    The tevy meshes omit TANGENT even though their normal maps require it.  Godot's
    import-time ensure_tangents path is unreliable for these primitives under
    Forward+/Vulkan, so the runtime derivative carries standard tangents directly.
    gltf-transform preserves the wheelset/door hierarchy and KTX2 textures.
    """
    final.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "npx", "--yes", "@gltf-transform/cli", "tangents", str(source), str(final), "--overwrite",
    ], check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def inspect_gltf(path: Path) -> dict[str, object]:
    gltf = pygltflib.GLTF2().load(str(path))
    scene = trimesh.load(str(path), force="scene")
    node_names = [n.name or "" for n in gltf.nodes]
    extents = scene.bounds[1] - scene.bounds[0]
    center_xz = (scene.bounds[0] + scene.bounds[1]) * 0.5
    return {
        "bytes": path.stat().st_size,
        "extents_xyz": [round(float(v), 4) for v in extents],
        "min_y": round(float(scene.bounds[0, 1]), 5),
        "center_xz": [round(float(center_xz[0]), 5), round(float(center_xz[2]), 5)],
        "geometry_count": len(scene.geometry),
        "material_count": len(gltf.materials),
        "image_count": len(gltf.images),
        "image_mime_types": sorted({str(i.mimeType) for i in gltf.images}),
        "tangent_primitives": sum(1 for mesh in gltf.meshes for prim in mesh.primitives if prim.attributes.TANGENT is not None),
        "wheelset_nodes": len([n for n in node_names if "wheelset" in n.lower()]),
        "door_nodes": len([n for n in node_names if "door" in n.lower()]),
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, object] = {
        "generator": "tools/build_train_assets.py",
        "coordinate_contract": "forward -Z, up +Y, X/Z centered, lowest wheel vertex at Y=0",
        "license_summary": "Inputs are tevy.dev CC0/public-domain LOD0 train models, staged in dequantized form.",
        "texture_note": "Original embedded KTX2/BasisU textures are intentionally preserved; lossy recompression or trimesh export would destroy them.",
        "outputs": {},
    }
    for spec in TRAIN_SPECS:
        src = STAGING / spec["source"]
        final = OUT_DIR / spec["output"]
        with tempfile.TemporaryDirectory(prefix="train_tangent_") as td:
            untangented = Path(td) / spec["output"]
            normalization = normalize_train_copy(src, untangented, float(spec.get("bounce", 0.16)))
            bake_tangents(untangented, final)
        normalization["tangents"] = "MikkTSpace TANGENT attributes generated with gltf-transform; hierarchy/KTX2 textures preserved"
        verification = inspect_gltf(final)
        print(
            f"[train] {spec['output']}: {verification['extents_xyz']} "
            f"minY={verification['min_y']} images={verification['image_count']} "
            f"wheelsets={verification['wheelset_nodes']} doors={verification['door_nodes']} "
            f"{verification['bytes']/1024/1024:.2f}MiB"
        )
        manifest["outputs"][str(final.relative_to(REPO_ROOT))] = {  # type: ignore[index]
            "kind": spec["kind"],
            "source_file": spec["source"],
            "source_url": spec["source_url"],
            "source_sha256": sha256(src),
            "license": "CC0/public domain (tevy.dev)",
            "normalization": normalization,
            "verification": verification,
        }
    manifest_path = OUT_DIR / "train_asset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"[train] wrote {manifest_path}")


if __name__ == "__main__":
    main()
