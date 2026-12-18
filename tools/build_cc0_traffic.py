#!/usr/bin/env python3
"""Normalize + customize verified CC0 1.0 tevy.dev vehicle bases into the
Sri Lankan AI traffic fleet.

Source license: every base GLB in ``assets/models/cc0_bases/`` is CC0 1.0
(public domain) from tevy.dev — see ``docs/asset_licenses.md``.  CC0 is
commercially permissive; the Sri Lankan paint customization added here is
original work.

Contract: forward -Z, up +Y, tire bottoms at Y=0, dimensions matched closely
to the Phase 3 spec.
"""
from __future__ import annotations

import copy
from pathlib import Path

import numpy as np
import pygltflib
import trimesh

REPO_ROOT = Path(__file__).resolve().parent.parent
BASE_DIR = REPO_ROOT / "assets" / "models" / "cc0_bases"
OUT_DIR = REPO_ROOT / "assets" / "models" / "traffic"

# target dims (length z, width x, height y) plus the pearl/bright Sri Lankan
# paint color and glossy clearcoat-like PBR tuning applied to the body paint.
VEHICLES = [
    # output, cc0 base, len, width, height, paint rgb, metallic, roughness
    ("toyota_prius", "family-sedan.lod1", 4.48, 1.76, 1.48, (232, 235, 240), 0.55, 0.22),   # pearl white hybrid
    ("suzuki_alto", "hatchback.lod1", 3.40, 1.48, 1.47, (16, 88, 232), 0.45, 0.25),         # bright Sri Lankan blue
    ("toyota_hiace", "delivery-van.lod1", 4.70, 1.70, 1.98, (238, 238, 234), 0.35, 0.30),   # classic white commuter van
]

PAINT_MAT_HINTS = ("paint", "body_paint", "carpaint", "paint_body")


def repair_quantized_mesh(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """Decode KHR_mesh_quantization-style positions/normals for trimesh.

    The normalized tevy GLBs are spec-compliant quantized assets.  trimesh
    exposes their signed-normalized integer positions as large floating-point
    integers (±32767) without applying the normalized-integer conversion.
    Node transforms are already in metres, so failing to divide by 32767 makes
    wheels collapse near the origin and inflates shells by four orders of
    magnitude.  Positions in these assets are the only attributes with that
    unmistakable magnitude; decode them here before baking node transforms.
    """
    if len(mesh.vertices) and float(np.max(np.abs(mesh.vertices))) > 50.0:
        mesh.vertices = (mesh.vertices / 32767.0).astype(np.float64)
    # Quantized normals likewise arrive with very large magnitudes.  Normalize
    # them to unit length so exported derivatives shade correctly in Godot.
    try:
        normals = mesh.vertex_normals
        if normals is not None and len(normals) and float(np.max(np.linalg.norm(normals, axis=1))) > 2.0:
            if float(np.max(np.abs(normals))) > 50.0:
                normals = normals / 32767.0
            lengths = np.linalg.norm(normals, axis=1)
            lengths[lengths == 0] = 1.0
            mesh.vertex_normals = normals / lengths[:, None]
    except Exception:
        pass
    return mesh


def bake_scene(src: trimesh.Scene) -> list[tuple[str, trimesh.Trimesh]]:
    """Return [(node_name, world-space mesh copy)] with transforms baked in."""
    out = []
    for node in src.graph.nodes_geometry:
        xf, geom_name = src.graph[node]
        mesh = repair_quantized_mesh(src.geometry[geom_name].copy())
        mesh.apply_transform(np.asarray(xf))
        out.append((node, mesh))
    return out


def is_wheel_node(node_name: str) -> bool:
    n = node_name.lower()
    if "steer" in n:
        return False
    return ("wheel" in n and "mesh" in n) or "caliper" in n or n.startswith("tyre") or "brake_disc" in n


def normalize(name: str, base: str, dims_target: tuple[float, float, float]) -> Path:
    src = trimesh.load(str(BASE_DIR / f"{base}.norm.glb"))
    parts = bake_scene(src)
    # Overall bounds (tevy node transforms bake real-world proportions).
    mins, maxs = [], []
    for _, mesh in parts:
        mins.append(mesh.bounds[0]); maxs.append(mesh.bounds[1])
    bmin = np.min(np.array(mins), axis=0)
    bmax = np.max(np.array(maxs), axis=0)
    raw = bmax - bmin
    tlen, twid, thgt = dims_target
    s = tlen / float(raw[2])
    # Non-uniform correction factors so the vehicle matches spec width/height
    # exactly; wheels are counter-scaled afterwards so tires stay circular.
    sx = twid / (float(raw[0]) * s)
    sy = thgt / (float(raw[1]) * s)

    rot = trimesh.transformations.rotation_matrix(np.pi, [0, 1, 0])  # tevy forward +Z -> -Z
    xf = trimesh.transformations.scale_matrix(s) @ rot

    scene = trimesh.Scene()
    baked = []
    for node_name, mesh in parts:
        m2 = mesh.copy()
        m2.apply_transform(xf)
        # Width/height correction about the vehicle center plane.
        if abs(sx - 1) > 1e-3 or abs(sy - 1) > 1e-3:
            m2.vertices[:, 0] *= sx
            m2.vertices[:, 1] *= sy
            if is_wheel_node(node_name):
                # Counter-scale the wheel about its own center so tires/rims stay
                # perfectly circular while the body shell matches spec height.
                center = (m2.bounds[0] + m2.bounds[1]) / 2
                m2.vertices[:, 0] = center[0] + (m2.vertices[:, 0] - center[0]) / sx
                m2.vertices[:, 1] = center[1] + (m2.vertices[:, 1] - center[1]) / sy
        baked.append((node_name, m2))
    # Re-measure, center x/z on origin and drop tire bottoms to Y=0.
    mins, maxs = [], []
    for _, mesh in baked:
        mins.append(mesh.bounds[0]); maxs.append(mesh.bounds[1])
    bmin = np.min(np.array(mins), axis=0)
    bmax = np.max(np.array(maxs), axis=0)
    cx = float((bmin[0] + bmax[0]) / 2)
    cz = float((bmin[2] + bmax[2]) / 2)
    ty = float(bmin[1])
    for node_name, mesh in baked:
        mesh.apply_translation([-cx, -ty, -cz])
    # Counter-scaling wheels preserves circular tires but can lower the roof
    # envelope by a few percent.  Make the final height contract exact by
    # gently adjusting only non-wheel body/interior geometry about ground
    # plane Y=0; tires remain perfectly circular and grounded.
    mins, maxs = [], []
    for _, mesh in baked:
        mins.append(mesh.bounds[0]); maxs.append(mesh.bounds[1])
    current_h = float(np.max(np.array(maxs), axis=0)[1] - np.min(np.array(mins), axis=0)[1])
    if current_h > 1e-6 and abs(current_h - thgt) > 1e-4:
        height_fix = thgt / current_h
        for node_name, mesh in baked:
            if not is_wheel_node(node_name):
                mesh.vertices[:, 1] *= height_fix
    for node_name, mesh in baked:
        scene.add_geometry(mesh, node_name=node_name, geom_name=node_name)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out = OUT_DIR / f"{name}.glb"
    scene.export(str(out), file_type="glb")
    return out


def customize_paint(path: Path, rgb: tuple[int, int, int], metallic: float, roughness: float) -> None:
    """Recolor the CC0 body paint into an original Sri Lankan livery color and
    tune glossy/clearcoat-like PBR response."""
    gltf = pygltflib.GLTF2().load(str(path))
    factor = [rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, 1.0]
    painted = 0
    for mat in gltf.materials:
        mname = (mat.name or "").lower()
        if any(h in mname for h in PAINT_MAT_HINTS) and "rim" not in mname and "roof" not in mname:
            if mat.pbrMetallicRoughness is None:
                mat.pbrMetallicRoughness = pygltflib.PbrMetallicRoughness()
            mat.pbrMetallicRoughness.baseColorFactor = list(factor)
            mat.pbrMetallicRoughness.metallicFactor = metallic
            mat.pbrMetallicRoughness.roughnessFactor = roughness
            # Drop any base color texture tint interference on the paint.
            mat.pbrMetallicRoughness.baseColorTexture = None
            painted += 1
        elif "glass" in mname:
            if mat.pbrMetallicRoughness is not None:
                mat.pbrMetallicRoughness.roughnessFactor = 0.08
                mat.pbrMetallicRoughness.metallicFactor = 0.1
    gltf.save(str(path))
    print(f"  paint customized on {painted} material(s) in {path.name}")


def verify(path: Path, target_len: float) -> None:
    s = trimesh.load(str(path))
    dims = s.bounds[1] - s.bounds[0]
    print(f"  {path.name}: dims Lz={dims[2]:.2f} Wx={dims[0]:.2f} Hy={dims[1]:.2f} "
          f"minY={s.bounds[0][1]:.3f} geoms={len(s.geometry)} target_len={target_len}")


def main() -> None:
    for name, base, tlen, twid, thgt, rgb, metal, rough in VEHICLES:
        print(f"[cc0 traffic] normalizing {base} -> {name}")
        out = normalize(name, base, (tlen, twid, thgt))
        customize_paint(out, rgb, metal, rough)
        verify(out, tlen)
    print("[cc0 traffic] done. lorry_truck.glb and motorcycle.glb intentionally remain")
    print("procedural: the spec demands a painted wooden cargo bed + canvas arch and a")
    print("helmeted Sri Lankan rider, which no verified CC0 base provides.")


if __name__ == "__main__":
    main()
