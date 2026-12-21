#!/usr/bin/env python3
"""Round-7 environment asset preparation: contact grounding, roadside occluders and palm-cluster wrappers.

This is deliberately asset-only.  It does not integrate anything into the world or
change gameplay.  All geometry and decal/card textures generated here are procedural;
palm/undergrowth wrapper scenes reference already-staged CC0 scan derivatives rather
than copying or altering their embedded PBR payloads.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageFilter

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS = REPO_ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import texture_gen  # noqa: E402
from build_tropical_environment_assets import glb_json  # noqa: E402

OUT = REPO_ROOT / "assets" / "models" / "environment"
WORLD_TEX = REPO_ROOT / "assets" / "textures" / "world"
MANIFEST = OUT / "environment_round7_asset_manifest.json"


# ---------------------------------------------------------------------------
# Generic texture/material/mesh helpers
# ---------------------------------------------------------------------------

def _load_rgba(name: str) -> Image.Image:
    path = WORLD_TEX / name
    if not path.exists():
        raise FileNotFoundError(f"required generated texture missing: {path}")
    img = Image.open(path).convert("RGBA")
    # Keep a separate in-memory copy because Pillow lazily references the file handle.
    return img.copy()


def _pbr_material(
    texture: Image.Image | None,
    *,
    alpha_mode: str | None = None,
    alpha_cutoff: float = 0.35,
    double_sided: bool = False,
    roughness: float = 0.9,
    metallic: float = 0.0,
    base_color: tuple[int, int, int, int] | None = None,
) -> trimesh.visual.material.PBRMaterial:
    kwargs = {
        "roughnessFactor": float(roughness),
        "metallicFactor": float(metallic),
        "doubleSided": bool(double_sided),
    }
    if texture is not None:
        kwargs["baseColorTexture"] = texture
    if base_color is not None:
        kwargs["baseColorFactor"] = np.array(base_color, dtype=np.uint8)
    if alpha_mode is not None:
        kwargs["alphaMode"] = alpha_mode
        if alpha_mode == "MASK":
            kwargs["alphaCutoff"] = float(alpha_cutoff)
    return trimesh.visual.material.PBRMaterial(**kwargs)


def _export_scene(scene: trimesh.Scene, filename: str) -> dict:
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / filename
    # trimesh only writes NORMAL attributes for procedurally constructed meshes after
    # the cached normals have been evaluated.  Force that evaluation so GL Compatibility
    # receives deterministic lit geometry rather than relying on importer regeneration.
    for geometry in scene.geometry.values():
        if isinstance(geometry, trimesh.Trimesh):
            _ = geometry.vertex_normals
    scene.export(str(path))
    data = glb_json(path)
    loaded = trimesh.load(str(path), force="scene")
    if loaded.bounds is None:
        raise RuntimeError(f"{filename}: exported empty scene")
    mn = loaded.bounds[0]
    dims = loaded.extents
    if float(mn[1]) < -0.015:
        raise RuntimeError(f"{filename}: geometry is not grounded, min_y={float(mn[1]):.4f}")
    images = len(data.get("images", []))
    materials = len(data.get("materials", []))
    if materials == 0:
        raise RuntimeError(f"{filename}: material data stripped")
    print(
        f"{filename}: dims={[round(float(v), 3) for v in dims]} geoms={len(loaded.geometry)} "
        f"images={images} materials={materials} size={path.stat().st_size / 1024:.1f}KiB"
    )
    return {
        "output": f"assets/models/environment/{filename}",
        "dimensions_m": [round(float(v), 3) for v in dims],
        "ground_min_y_m": round(float(mn[1]), 5),
        "embedded_images": images,
        "materials": materials,
        "license": "procedural / CC0-compatible project-generated asset",
    }


def _quad_mesh(
    width: float,
    depth: float,
    material: trimesh.visual.material.PBRMaterial,
    *,
    horizontal: bool = True,
) -> trimesh.Trimesh:
    if horizontal:
        verts = np.array([
            [-width / 2, 0.0, -depth / 2],
            [ width / 2, 0.0, -depth / 2],
            [ width / 2, 0.0,  depth / 2],
            [-width / 2, 0.0,  depth / 2],
        ], dtype=np.float64)
        # Upward-facing winding in right-handed X/Y/Z.
        faces = np.array([[0, 2, 1], [0, 3, 2]], dtype=np.int64)
    else:
        verts = np.array([
            [-width / 2, 0.0, 0.0],
            [ width / 2, 0.0, 0.0],
            [ width / 2, depth, 0.0],
            [-width / 2, depth, 0.0],
        ], dtype=np.float64)
        faces = np.array([[0, 1, 2], [0, 2, 3]], dtype=np.int64)
    uvs = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], dtype=np.float64)
    mesh = trimesh.Trimesh(vertices=verts, faces=faces, process=False)
    mesh.visual = trimesh.visual.TextureVisuals(uv=uvs, material=material)
    return mesh


def _ground_card(filename: str, width: float, depth: float, texture_name: str, use: str) -> dict:
    material = _pbr_material(
        _load_rgba(texture_name),
        alpha_mode="BLEND",
        double_sided=True,
        roughness=1.0,
        metallic=0.0,
    )
    scene = trimesh.Scene()
    scene.add_geometry(_quad_mesh(width, depth, material, horizontal=True), geom_name=Path(filename).stem)
    row = _export_scene(scene, filename)
    row.update({
        "use": use,
        "texture": f"assets/textures/world/{texture_name}",
        "integration_note": "place 4-12mm above receiving ground; alpha is local contact occlusion, not a fake cast shadow",
        "alpha_mode": "BLEND",
    })
    return row


def _vertical_card(
    width: float,
    height: float,
    yaw: float,
    center: tuple[float, float, float],
    material: trimesh.visual.material.PBRMaterial,
) -> trimesh.Trimesh:
    mesh = _quad_mesh(width, height, material, horizontal=False)
    rot = trimesh.transformations.rotation_matrix(yaw, [0, 1, 0])
    mesh.apply_transform(rot)
    mesh.apply_translation(center)
    return mesh


def _uv_box(size: tuple[float, float, float], center: tuple[float, float, float], material) -> trimesh.Trimesh:
    """Small UV-mapped cuboid helper with independent faces."""
    sx, sy, sz = [v * 0.5 for v in size]
    cx, cy, cz = center
    x0, x1 = cx - sx, cx + sx
    y0, y1 = cy - sy, cy + sy
    z0, z1 = cz - sz, cz + sz
    # Six faces, four vertices each.  Winding is sufficient for solid closed boxes;
    # normals are recalculated/exported by trimesh.
    quads = [
        [(x0,y0,z1),(x1,y0,z1),(x1,y1,z1),(x0,y1,z1)],
        [(x1,y0,z0),(x0,y0,z0),(x0,y1,z0),(x1,y1,z0)],
        [(x1,y0,z1),(x1,y0,z0),(x1,y1,z0),(x1,y1,z1)],
        [(x0,y0,z0),(x0,y0,z1),(x0,y1,z1),(x0,y1,z0)],
        [(x0,y1,z1),(x1,y1,z1),(x1,y1,z0),(x0,y1,z0)],
        [(x0,y0,z0),(x1,y0,z0),(x1,y0,z1),(x0,y0,z1)],
    ]
    verts = []
    faces = []
    uvs = []
    for q in quads:
        base = len(verts)
        verts.extend(q)
        faces.extend([[base, base+1, base+2], [base, base+2, base+3]])
        uvs.extend([[0,0],[1,0],[1,1],[0,1]])
    mesh = trimesh.Trimesh(vertices=np.array(verts), faces=np.array(faces), process=False)
    mesh.visual = trimesh.visual.TextureVisuals(uv=np.array(uvs), material=material)
    return mesh


def _noise_texture(seed: int, base: tuple[int, int, int], size: int = 256, rust: bool = False) -> Image.Image:
    noise = texture_gen.tileable_fbm(size, [(5, 0.45), (23, 0.34), (91, 0.21)], seed=seed)
    arr = np.zeros((size, size, 4), dtype=np.uint8)
    arr[:, :, 3] = 255
    for c in range(3):
        arr[:, :, c] = np.clip(base[c] * (0.78 + noise * 0.42), 0, 255).astype(np.uint8)
    if rust:
        rng = np.random.default_rng(seed + 40)
        for _ in range(55):
            x = int(rng.uniform(0, size))
            y = int(rng.uniform(0, size))
            w = int(rng.uniform(3, 18))
            h = int(rng.uniform(1, 6))
            arr[y:y+h, x:x+w, 0] = np.maximum(arr[y:y+h, x:x+w, 0], 104)
            arr[y:y+h, x:x+w, 1] = np.maximum(arr[y:y+h, x:x+w, 1], 58)
            arr[y:y+h, x:x+w, 2] = np.maximum(arr[y:y+h, x:x+w, 2], 28)
    return Image.fromarray(arr, mode="RGBA").filter(ImageFilter.GaussianBlur(0.25))


def _guardrail_metal_texture(seed: int, bright: bool) -> Image.Image:
    """Smooth galvanized-metal texture with restrained vertical weather streaks.

    The first probe showed generic high-frequency rust noise reading as chain-link at
    gameplay distance.  Guardrails need broad silver tonal continuity with only a few
    low-contrast streaks; geometric corrugation should carry the detail instead.
    """
    width, height = 512, 128
    noise = texture_gen.tileable_fbm(512, [(3, 0.55), (11, 0.30), (37, 0.15)], seed=seed)
    noise_img = Image.fromarray((noise * 255).astype(np.uint8), mode="L").resize((width, height), Image.Resampling.BILINEAR)
    noise2 = np.asarray(noise_img, dtype=np.float32) / 255.0
    base = 142.0 if bright else 84.0
    arr = np.zeros((height, width, 4), dtype=np.float32)
    arr[:, :, 3] = 255
    yy = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
    vertical_shade = 1.0 - 0.08 * np.abs(yy - 0.52) / 0.48
    for c, mul in enumerate((1.0, 1.025, 1.01) if bright else (0.92, 1.0, 0.96)):
        arr[:, :, c] = base * mul * (0.965 + noise2 * 0.06) * vertical_shade
    rng = np.random.default_rng(seed + 9)
    for _ in range(18 if bright else 12):
        x = int(rng.uniform(0, width))
        w = int(rng.uniform(1, 4))
        strength = float(rng.uniform(0.025, 0.075))
        rust = rng.random() < 0.35
        col = np.array([112.0, 68.0, 38.0]) if rust else np.array([72.0, 78.0, 76.0])
        x1 = min(width, x + w)
        arr[:, x:x1, :3] = arr[:, x:x1, :3] * (1.0 - strength) + col * strength
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGBA").filter(ImageFilter.GaussianBlur(0.18))


# ---------------------------------------------------------------------------
# Guardrail geometry
# ---------------------------------------------------------------------------

def _guardrail_beam(length: float, material, *, terminal: bool = False) -> trimesh.Trimesh:
    """Closed extruded W-beam profile aligned along local X.

    The negative-Z side is the traffic-facing corrugated face.  Terminal variants use
    several X rings so the final section genuinely curves down instead of being a
    single hard endpoint shear.
    """
    profile = [
        (0.795, -0.008),
        (0.735, -0.088),
        (0.640, -0.026),
        (0.545, -0.088),
        (0.485, -0.008),
    ]
    n = len(profile)
    # Slightly exaggerated sheet thickness prevents front/rear z-fighting shimmer in
    # GL Compatibility at road-level evidence distances while remaining visually thin.
    thickness = 0.032
    x_count = 9 if terminal else 2
    xs = np.linspace(-length / 2, length / 2, x_count)

    def sag_at(x: float) -> float:
        if not terminal:
            return 0.0
        t = x / length + 0.5
        return 0.30 * max(0.0, (t - 0.55) / 0.45) ** 1.6

    verts: list[list[float]] = []
    uvs: list[list[float]] = []
    for x in xs:
        sag = sag_at(float(x))
        for side in range(2):
            for y, z in profile:
                verts.append([float(x), y - sag, z + thickness * side])
                uvs.append([(float(x) + length / 2) / 1.2, (y - 0.48) / 0.32])

    def idx(ix: int, side: int, j: int) -> int:
        return (ix * 2 + side) * n + j

    faces: list[list[int]] = []
    # Front and rear corrugated sheets.
    for ix in range(x_count - 1):
        for j in range(n - 1):
            f00, f01 = idx(ix, 0, j), idx(ix, 0, j + 1)
            f11, f10 = idx(ix + 1, 0, j + 1), idx(ix + 1, 0, j)
            faces += [[f00, f01, f11], [f00, f11, f10]]
            b00, b01 = idx(ix, 1, j), idx(ix, 1, j + 1)
            b11, b10 = idx(ix + 1, 1, j + 1), idx(ix + 1, 1, j)
            faces += [[b00, b11, b01], [b00, b10, b11]]

    # Thin upper/lower perimeter strips joining front to back along the beam.
    for ix in range(x_count - 1):
        for j in (0, n - 1):
            f0, f1 = idx(ix, 0, j), idx(ix + 1, 0, j)
            b0, b1 = idx(ix, 1, j), idx(ix + 1, 1, j)
            faces += [[f0, b1, f1], [f0, b0, b1]]

    # End caps follow each segment of the W profile, closing the thin sheet metal.
    for ix in (0, x_count - 1):
        for j in range(n - 1):
            f0, f1 = idx(ix, 0, j), idx(ix, 0, j + 1)
            b0, b1 = idx(ix, 1, j), idx(ix, 1, j + 1)
            if ix == 0:
                faces += [[f0, f1, b1], [f0, b1, b0]]
            else:
                faces += [[f0, b1, f1], [f0, b0, b1]]

    mesh = trimesh.Trimesh(vertices=np.array(verts), faces=np.array(faces), process=False)
    mesh.visual = trimesh.visual.TextureVisuals(uv=np.array(uvs), material=material)
    # Crisp folded-sheet edges are essential.  Shared smooth normals averaged the
    # corrugation into a cross-hatched mesh-like highlight in the xvfb probe; unique
    # face vertices give deterministic flat folds without changing the silhouette.
    mesh.unmerge_vertices()
    return mesh


def build_guardrail(filename: str, *, terminal: bool = False) -> dict:
    metal = _pbr_material(_guardrail_metal_texture(3101, bright=True), roughness=0.48, metallic=0.08, double_sided=True)
    dark_metal = _pbr_material(_guardrail_metal_texture(3102, bright=False), roughness=0.62, metallic=0.07, double_sided=True)
    red = _pbr_material(None, roughness=0.32, metallic=0.05, base_color=(172, 20, 16, 255))
    length = 3.81
    scene = trimesh.Scene()
    beam = _guardrail_beam(length, metal, terminal=terminal)
    scene.add_geometry(beam, geom_name="w_beam_galvanized")
    # Posts are behind the traffic face and genuinely touch the ground.
    for idx, x in enumerate((-1.18, 1.18)):
        post = _uv_box((0.15, 0.78, 0.12), (x, 0.39, 0.105), dark_metal)
        scene.add_geometry(post, geom_name=f"steel_post_{idx}")
        block = _uv_box((0.16, 0.28, 0.13), (x, 0.62, 0.025), dark_metal)
        scene.add_geometry(block, geom_name=f"blockout_{idx}")
        refl = _uv_box((0.11, 0.065, 0.010), (x, 0.685, -0.064), red)
        scene.add_geometry(refl, geom_name=f"red_reflector_{idx}")
    row = _export_scene(scene, filename)
    row.update({
        "use": "road-edge foreground occluder/leading line; align local X along road, traffic face toward local -Z",
        "dimensions_nominal": "3.81m modular guardrail bay, 0.80m maximum height",
        "procedural_material": "weathered galvanized metal with subtle rust streaks; no scanned/reference imagery",
    })
    return row


# ---------------------------------------------------------------------------
# Foliage/litter/ground-detail geometry
# ---------------------------------------------------------------------------

def build_grass_cluster(filename: str, texture_name: str, seed: int, dry: bool) -> dict:
    rng = np.random.default_rng(seed)
    material = _pbr_material(
        _load_rgba(texture_name),
        alpha_mode="MASK",
        alpha_cutoff=0.20,
        double_sided=True,
        roughness=0.92,
    )
    scene = trimesh.Scene()
    for i in range(7):
        r = float(rng.uniform(0.02, 0.30))
        a = float(rng.uniform(0, 2 * math.pi))
        h = float(rng.uniform(0.43, 0.72 if not dry else 0.62))
        w = h * float(rng.uniform(0.72, 1.05))
        yaw = i * math.pi / 3.5 + float(rng.uniform(-0.20, 0.20))
        card = _vertical_card(w, h, yaw, (math.cos(a) * r, 0.0, math.sin(a) * r), material)
        # Shear each card outward with height so the cluster is a splayed tuft rather
        # than several upright rectangular billboards intersecting at the same base.
        outward_lean = float(rng.uniform(0.07, 0.17))
        height_factor = np.clip(card.vertices[:, 1] / max(h, 1e-5), 0.0, 1.0)
        card.vertices[:, 0] += math.cos(a) * outward_lean * height_factor
        card.vertices[:, 2] += math.sin(a) * outward_lean * height_factor
        scene.add_geometry(card, geom_name=f"tuft_card_{i}")
    row = _export_scene(scene, filename)
    row.update({
        "use": "close foreground grass tufts and verge-edge layering; alpha-masked separated blades",
        "texture": f"assets/textures/world/{texture_name}",
        "alpha_mode": "MASK",
    })
    return row


def _irregular_patch(radius_x: float, radius_z: float, material, seed: int, segments: int = 40) -> trimesh.Trimesh:
    rng = np.random.default_rng(seed)
    verts = [[0.0, 0.012, 0.0]]
    uvs = [[0.5, 0.5]]
    radii = []
    for i in range(segments):
        a = 2 * math.pi * i / segments
        rr = 0.78 + 0.20 * math.sin(a * 3.0 + seed) + float(rng.uniform(-0.07, 0.07))
        radii.append(rr)
        x = math.cos(a) * radius_x * rr
        z = math.sin(a) * radius_z * rr
        y = 0.006 + float(rng.uniform(0.0, 0.012))
        verts.append([x, y, z])
        uvs.append([0.5 + x / (radius_x * 2.15), 0.5 + z / (radius_z * 2.15)])
    faces = []
    for i in range(segments):
        faces.append([0, 1 + i, 1 + ((i + 1) % segments)])
    mesh = trimesh.Trimesh(vertices=np.array(verts), faces=np.array(faces), process=False)
    mesh.visual = trimesh.visual.TextureVisuals(uv=np.array(uvs), material=material)
    return mesh


def build_leaf_litter_patch() -> dict:
    material = _pbr_material(
        _load_rgba("leaf_litter_scatter_round7.png"),
        alpha_mode="MASK",
        alpha_cutoff=0.14,
        double_sided=True,
        roughness=0.96,
    )
    scene = trimesh.Scene()
    scene.add_geometry(_irregular_patch(0.88, 0.62, material, 4101), geom_name="irregular_leaf_litter_patch")
    row = _export_scene(scene, "leaf_litter_patch_round7.glb")
    row.update({
        "use": "irregular close-range leaf/grit accumulation at vegetation bases, curb edges and foreground verges",
        "texture": "assets/textures/world/leaf_litter_scatter_round7.png",
        "alpha_mode": "MASK",
    })
    return row


def _horizontal_strip(length: float, width: float, yaw: float, center: tuple[float, float, float], material) -> trimesh.Trimesh:
    mesh = _quad_mesh(length, width, material, horizontal=True)
    mesh.apply_transform(trimesh.transformations.rotation_matrix(yaw, [0, 1, 0]))
    mesh.apply_translation(center)
    return mesh


def build_palm_litter() -> dict:
    litter_mat = _pbr_material(
        _load_rgba("leaf_litter_scatter_round7.png"),
        alpha_mode="MASK", alpha_cutoff=0.14, double_sided=True, roughness=0.97,
    )
    frond_mat = _pbr_material(
        _load_rgba("palm_frond_litter_decal_round7.png"),
        alpha_mode="MASK", alpha_cutoff=0.18, double_sided=True, roughness=0.95,
    )
    contact_mat = _pbr_material(
        _load_rgba("palm_base_contact_shadow_round7.png"),
        alpha_mode="BLEND", double_sided=True, roughness=1.0,
    )
    scene = trimesh.Scene()
    contact = _quad_mesh(1.65, 1.65, contact_mat, horizontal=True)
    contact.apply_translation((0, 0.001, 0))
    scene.add_geometry(contact, geom_name="local_base_contact_occlusion")
    patch = _irregular_patch(0.95, 0.82, litter_mat, 4201)
    patch.apply_translation((0, 0.010, 0))
    scene.add_geometry(patch, geom_name="leaf_litter_ring")
    for i, yaw in enumerate((0.12, 1.62, 3.04, 4.38)):
        strip = _horizontal_strip(1.75, 0.48, yaw, (0.02, 0.022 + i * 0.001, -0.02), frond_mat)
        scene.add_geometry(strip, geom_name=f"fallen_frond_{i}")
    row = _export_scene(scene, "palm_base_litter_ring_round7.glb")
    row.update({
        "use": "grounding ring for close/mid realistic palms; combines subtle local occlusion, leaf litter and fallen fronds",
        "textures": [
            "assets/textures/world/palm_base_contact_shadow_round7.png",
            "assets/textures/world/leaf_litter_scatter_round7.png",
            "assets/textures/world/palm_frond_litter_decal_round7.png",
        ],
        "integration_note": "center at palm trunk and keep just above terrain; do not use as a large flat shadow substitute",
    })
    return row


def _rock_mesh(seed: int, scale: tuple[float, float, float], center: tuple[float, float, float], material) -> trimesh.Trimesh:
    rng = np.random.default_rng(seed)
    mesh = trimesh.creation.icosphere(subdivisions=2, radius=1.0)
    noise = rng.normal(1.0, 0.09, size=(len(mesh.vertices), 1))
    mesh.vertices *= noise
    mesh.vertices[:, 0] *= scale[0]
    mesh.vertices[:, 1] *= scale[1]
    mesh.vertices[:, 2] *= scale[2]
    # Flatten the underside slightly so rocks do not float or intersect uniformly.
    min_y = float(mesh.vertices[:, 1].min())
    mesh.vertices[:, 1] -= min_y
    mesh.vertices[:, 1] = np.where(mesh.vertices[:, 1] < scale[1] * 0.15, mesh.vertices[:, 1] * 0.68, mesh.vertices[:, 1])
    mesh.apply_translation(center)
    # Simple X/Z planar UVs are sufficient for small clods: they reveal the embedded
    # granular noise instead of sampling one flat texel, while remaining stable enough
    # at the pebble scale these assets occupy.
    uvs = np.column_stack([
        np.mod(mesh.vertices[:, 0] / max(scale[0] * 1.8, 1e-5), 1.0),
        np.mod(mesh.vertices[:, 2] / max(scale[2] * 1.8, 1e-5), 1.0),
    ])
    mesh.visual = trimesh.visual.TextureVisuals(uv=uvs, material=material)
    return mesh


def _tube(points: list[np.ndarray], radius: float, material) -> trimesh.Trimesh:
    parts = []
    for a, b in zip(points[:-1], points[1:]):
        vec = b - a
        length = float(np.linalg.norm(vec))
        if length < 1e-5:
            continue
        cyl = trimesh.creation.cylinder(radius=radius, height=length, sections=7)
        # trimesh cylinders are Z-axis aligned.
        rot = trimesh.geometry.align_vectors(np.array([0.0, 0.0, 1.0]), vec / length)
        if rot is not None:
            cyl.apply_transform(rot)
        cyl.apply_translation((a + b) * 0.5)
        parts.append(cyl)
    mesh = trimesh.util.concatenate(parts)
    mesh.visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(mesh.vertices), 2)), material=material)
    return mesh


def build_rock_root_cluster() -> dict:
    rock_mat = _pbr_material(_noise_texture(4300, (91, 82, 68)), roughness=0.91, metallic=0.0)
    root_mat = _pbr_material(_noise_texture(4310, (74, 48, 27)), roughness=0.88, metallic=0.0)
    scene = trimesh.Scene()
    specs = [
        (4301, (0.40, 0.25, 0.30), (-0.34, 0.0, 0.04)),
        (4302, (0.30, 0.18, 0.25), (0.18, 0.0, -0.18)),
        (4303, (0.22, 0.14, 0.20), (0.43, 0.0, 0.22)),
    ]
    for i, (seed, sc, cen) in enumerate(specs):
        scene.add_geometry(_rock_mesh(seed, sc, cen, rock_mat), geom_name=f"weathered_rock_{i}")
    for i in range(4):
        ang = i * 1.45 + 0.28
        pts = [
            np.array([0.0, 0.035, 0.0]),
            np.array([math.cos(ang) * 0.35, 0.050, math.sin(ang) * 0.35]),
            np.array([math.cos(ang + 0.2) * 0.72, 0.018, math.sin(ang + 0.2) * 0.72]),
        ]
        scene.add_geometry(_tube(pts, 0.018 if i else 0.024, root_mat), geom_name=f"exposed_root_{i}")
    row = _export_scene(scene, "rock_root_cluster_round7.glb")
    row.update({
        "use": "small tactile verge/embankment detail for foreground edges and palm/undergrowth bases",
        "procedural_material": "faceted but irregular weathered rock plus exposed woody roots; intended for close clutter, not cliff-scale hero rocks",
    })
    return row


def build_shoulder_gravel() -> dict:
    soil_mat = _pbr_material(_noise_texture(4400, (91, 68, 45)), roughness=0.98, metallic=0.0)
    stone_mat = _pbr_material(_noise_texture(4410, (82, 77, 66)), roughness=0.96, metallic=0.0)
    scene = trimesh.Scene()
    rng = np.random.default_rng(4401)
    # Low irregular soil ribbon, then individually varied pebble/clod geometry.
    ribbon = _irregular_patch(1.25, 0.38, soil_mat, 4402, segments=34)
    ribbon.apply_translation((0, 0.002, 0))
    scene.add_geometry(ribbon, geom_name="soil_ribbon")
    for i in range(42):
        x = float(rng.uniform(-1.15, 1.15))
        z = float(rng.uniform(-0.30, 0.30))
        size = float(rng.uniform(0.010, 0.034)) * (1.0 + 0.45 * (1.0 - abs(z) / 0.32))
        rock = _rock_mesh(4403 + i, (size * 1.4, size * 0.68, size), (x, 0.0, z), stone_mat)
        scene.add_geometry(rock, geom_name=f"gravel_clod_{i:02d}")
    row = _export_scene(scene, "shoulder_gravel_transition_round7.glb")
    row.update({
        "use": "2.5m modular ragged asphalt-to-soil shoulder transition with physical clods/grit",
        "integration_note": "tile sparingly end-to-end with yaw/scale variation; do not cover lane markings or create collision geometry",
    })
    return row


# ---------------------------------------------------------------------------
# Contact cards and architecture strip
# ---------------------------------------------------------------------------

def build_contact_cards() -> list[dict]:
    specs = [
        ("vehicle_contact_shadow_card_round7.glb", 4.70, 2.02, "vehicle_contact_shadow_round7.png", "generic car/van underside contact card; scale uniformly per vehicle footprint"),
        ("bus_contact_shadow_card_round7.glb", 11.85, 2.58, "vehicle_contact_shadow_round7.png", "long Lanka-bus/vehicle underside contact card; use subtly under buses and lorries"),
        ("pedestrian_contact_shadow_card_round7.glb", 0.66, 0.56, "pedestrian_contact_shadow_round7.png", "small pedestrian foot-contact card"),
        ("train_wheel_contact_shadow_strip_round7.glb", 12.0, 0.82, "train_wheel_contact_shadow_round7.png", "locomotive/passenger-car wheel and rail contact strip"),
        ("stall_contact_shadow_card_round7.glb", 2.45, 1.72, "stall_contact_shadow_round7.png", "tea-stall/cart support-foot contact card"),
        ("architecture_base_contact_strip_round7.glb", 4.0, 1.05, "architecture_base_contact_shadow_round7.png", "wall/foundation contact feather; align narrow edge with building base"),
        ("palm_base_contact_card_round7.glb", 1.70, 1.70, "palm_base_contact_shadow_round7.png", "standalone palm trunk/base contact card for use without full litter ring"),
    ]
    return [_ground_card(*spec) for spec in specs]


def build_curb_grime_strip() -> dict:
    material = _pbr_material(
        _load_rgba("curb_contact_grime_decal.png"),
        alpha_mode="BLEND",
        double_sided=True,
        roughness=1.0,
    )
    # A narrow vertical card with its base at y=0.  The source texture is x-tileable;
    # use it on the curb face rather than as a broad transparent wall.
    mesh = _quad_mesh(4.0, 0.30, material, horizontal=False)
    scene = trimesh.Scene()
    scene.add_geometry(mesh, geom_name="curb_vertical_grime_strip")
    row = _export_scene(scene, "curb_grime_strip_round7.glb")
    row.update({
        "use": "4m modular vertical curb-bottom staining/chip strip; align base exactly with pavement/curb seam",
        "texture": "assets/textures/world/curb_contact_grime_decal.png",
        "integration_note": "use low opacity in GL Compatibility and vary 4m segment phase/flip; do not stretch across an entire street",
    })
    return row


# ---------------------------------------------------------------------------
# Hero palm cluster wrapper scenes (no duplication of scan payloads)
# ---------------------------------------------------------------------------

def _transform_line(scale: float, yaw: float, x: float, y: float, z: float) -> str:
    c = math.cos(yaw) * scale
    s = math.sin(yaw) * scale
    # Godot Transform3D constructor is basis rows + origin in serialized text form.
    return f"Transform3D({c:.6f}, 0, {-s:.6f}, 0, {scale:.6f}, 0, {s:.6f}, 0, {c:.6f}, {x:.3f}, {y:.3f}, {z:.3f})"


def write_palm_cluster_scene(filename: str, palm_scene: str, palm_yaw: float, palm_scale: float, dry: bool) -> dict:
    grass = "dry_grass_tuft_cluster_round7.glb" if dry else "grass_tuft_cluster_round7.glb"
    lines = [
        "[gd_scene load_steps=9 format=3]",
        "",
        f"[ext_resource type=\"PackedScene\" path=\"res://assets/models/environment/{palm_scene}\" id=\"1_palm\"]",
        "[ext_resource type=\"PackedScene\" path=\"res://assets/models/environment/palm_base_litter_ring_round7.glb\" id=\"2_litter\"]",
        f"[ext_resource type=\"PackedScene\" path=\"res://assets/models/environment/{grass}\" id=\"3_grass\"]",
        "[ext_resource type=\"PackedScene\" path=\"res://assets/models/environment/leaf_litter_patch_round7.glb\" id=\"4_leaf\"]",
        "[ext_resource type=\"PackedScene\" path=\"res://assets/models/environment/rock_root_cluster_round7.glb\" id=\"5_rocks\"]",
        "[ext_resource type=\"PackedScene\" path=\"res://assets/models/environment/palm_base_contact_card_round7.glb\" id=\"6_contact\"]",
        "[ext_resource type=\"PackedScene\" path=\"res://assets/models/environment/grass_clump.glb\" id=\"7_scan_grass\"]",
        "[ext_resource type=\"PackedScene\" path=\"res://assets/models/environment/mossy_rocks.glb\" id=\"8_scan_rocks\"]",
        "",
        f"[node name=\"{Path(filename).stem}\" type=\"Node3D\"]",
        "",
        "[node name=\"ScanPalm\" parent=\".\" instance=ExtResource(\"1_palm\")]",
        f"transform = {_transform_line(palm_scale, palm_yaw, 0.0, 0.0, 0.0)}",
        "",
        "[node name=\"BaseContact\" parent=\".\" instance=ExtResource(\"6_contact\")]",
        f"transform = {_transform_line(1.0, palm_yaw * 0.31, 0.0, 0.006, 0.0)}",
        "",
        "[node name=\"PalmBaseLitter\" parent=\".\" instance=ExtResource(\"2_litter\")]",
        f"transform = {_transform_line(1.0, palm_yaw + 0.37, 0.03, 0.012, -0.02)}",
        "",
    ]
    placements = [
        ("ScanGrassA", "7_scan_grass", 1.20, 0.68, 0.040, 0.38),
        ("ScanGrassB", "7_scan_grass", 0.92, -0.58, 0.032, 0.30),
        ("ProceduralGrassAccent", "3_grass", 0.78, -0.70, 0.0, 0.56),
        ("LeafPatch", "4_leaf", 1.32, -0.38, 0.0, -0.48),
        ("ScanMossyRocks", "8_scan_rocks", 0.92, 0.55, 0.040, -0.62),
        ("ExposedRootDetail", "5_rocks", 0.58, -0.18, 0.0, -0.76),
    ]
    for idx, (name, res, sc, x, y, z) in enumerate(placements):
        yaw = palm_yaw + idx * 1.31
        lines += [
            f"[node name=\"{name}\" parent=\".\" instance=ExtResource(\"{res}\")]",
            f"transform = {_transform_line(sc, yaw, x, y, z)}",
            "",
        ]
    path = OUT / filename
    path.write_text("\n".join(lines), encoding="utf-8")
    return {
        "output": f"assets/models/environment/{filename}",
        "use": "drop-in close/mid hero-corridor palm replacement cluster using realistic scan palm, tevy scan undergrowth/rocks plus procedural grounding litter",
        "license": "wrapper composition only; referenced palm/undergrowth derivatives remain CC0 and procedural clutter is project-generated",
        "composition_note": "do not clone densely; rotate/vary spacing and mix with tevy banana/bamboo/fern species",
        "scan_payload_duplicated": False,
    }


# ---------------------------------------------------------------------------
# Scan-dominant architecture composition variants (reference-only wrappers)
# ---------------------------------------------------------------------------

def write_scan_architecture_scene(filename: str, use: str, nodes: list[tuple[str, str, float, float, float, float, float]]) -> dict:
    """Write a lightweight composition scene around existing CC0 scan architecture.

    The scan GLBs are instanced in-place rather than copied or re-exported.  These
    wrappers give the integration stage ready-made, non-repetitive street-edge
    compositions while leaving final orientation/parcel placement to world building.
    """
    resource_ids: dict[str, str] = {}
    for _name, rel_path, _scale, _yaw, _x, _y, _z in nodes:
        if rel_path not in resource_ids:
            stem = Path(rel_path).stem.lower().replace("-", "_")
            resource_ids[rel_path] = f"{len(resource_ids) + 1}_{stem[:24]}"
    lines = [f"[gd_scene load_steps={len(resource_ids) + 1} format=3]", ""]
    for rel_path, resource_id in resource_ids.items():
        lines.append(f"[ext_resource type=\"PackedScene\" path=\"res://assets/models/environment/{rel_path}\" id=\"{resource_id}\"]")
    lines += ["", f"[node name=\"{Path(filename).stem}\" type=\"Node3D\"]", ""]
    for name, rel_path, scale, yaw, x, y, z in nodes:
        lines += [
            f"[node name=\"{name}\" parent=\".\" instance=ExtResource(\"{resource_ids[rel_path]}\")]",
            f"transform = {_transform_line(scale, yaw, x, y, z)}",
            "",
        ]
    (OUT / filename).write_text("\n".join(lines), encoding="utf-8")
    scan_sources = sorted({rel for _n, rel, _s, _yaw, _x, _y, _z in nodes if not rel.endswith("_round7.glb")})
    return {
        "output": f"assets/models/environment/{filename}",
        "use": use,
        "license": "wrapper composition only; referenced architecture/vegetation scan derivatives remain CC0 and procedural clutter is project-generated",
        "source_scan_assets": scan_sources,
        "scan_payload_duplicated": False,
        "composition_note": "optional scan-dominant street-edge variant; integration may use the component scans directly or rotate/recompose rather than cloning this wrapper in a row",
    }


def write_scan_architecture_variants() -> list[dict]:
    return [
        write_scan_architecture_scene(
            "scan_shophouse_street_edge_a_round7.tscn",
            "small retail scan plus tea-stall edge activity and grounding clutter for close urban parcels",
            [
                ("MainRetailScan", "streetscape_small_retail_shop.glb", 1.0, 0.0, 0.0, 0.0, 0.0),
                ("TeaStallScan", "street_tea_stall.glb", 0.95, -0.42, 5.70, 0.0, 1.65),
                ("FacadeContactA", "architecture_base_contact_strip_round7.glb", 1.0, 0.0, -2.05, 0.008, -2.72),
                ("FacadeContactB", "architecture_base_contact_strip_round7.glb", 1.0, 0.0, 2.05, 0.008, -2.72),
                ("LeafEdge", "leaf_litter_patch_round7.glb", 1.10, 0.40, -3.25, 0.0, -2.05),
                ("ScanGrassCorner", "grass_clump.glb", 0.90, 0.20, 3.55, 0.032, -2.40),
                ("SmallRockAccent", "mossy_rocks.glb", 0.60, -0.80, -4.15, 0.028, 2.10),
            ],
        ),
        write_scan_architecture_scene(
            "scan_shophouse_street_edge_b_round7.tscn",
            "corner grocery and roadside-dhaba scan pairing for wider imperfect village/urban edges",
            [
                ("CornerGroceryScan", "streetscape_corner_grocery_store.glb", 1.0, 0.05, -4.20, 0.0, 0.0),
                ("RoadsideDhabaScan", "streetscape_roadside_dhaba.glb", 0.96, -0.10, 4.10, 0.0, 0.15),
                ("WarungStallScan", "street_warung_stall.glb", 0.92, 0.55, 0.40, 0.0, 4.90),
                ("GroceryBaseContact", "architecture_base_contact_strip_round7.glb", 1.0, 0.05, -4.20, 0.008, -2.46),
                ("DhabaBaseContact", "architecture_base_contact_strip_round7.glb", 1.0, -0.10, 4.10, 0.008, -2.62),
                ("StallContact", "stall_contact_shadow_card_round7.glb", 1.0, 0.55, 0.40, 0.006, 4.90),
                ("LeafLitterCorner", "leaf_litter_patch_round7.glb", 1.15, -0.70, 0.95, 0.0, -2.45),
                ("GrassSeam", "grass_clump.glb", 0.82, 1.15, 6.60, 0.032, -2.20),
            ],
        ),
        write_scan_architecture_scene(
            "scan_village_house_edge_round7.tscn",
            "paired residential scan variant with stall/vegetation breakup for non-repetitive village edges",
            [
                ("VillageHouseScan", "residential_bangladeshi_village_house.glb", 0.98, 0.12, -4.05, 0.0, 0.0),
                ("ColonialHouseScan", "residential_colonial_style_house.glb", 0.96, -0.08, 4.35, 0.0, 0.25),
                ("TeaStallScan", "street_tea_stall.glb", 0.90, 0.46, 0.10, 0.0, -3.85),
                ("VillageBaseContact", "architecture_base_contact_strip_round7.glb", 1.0, 0.12, -4.05, 0.008, -2.30),
                ("ColonialBaseContact", "architecture_base_contact_strip_round7.glb", 1.0, -0.08, 4.35, 0.008, -2.76),
                ("StallContact", "stall_contact_shadow_card_round7.glb", 1.0, 0.46, 0.10, 0.006, -3.85),
                ("BananaScanAccent", "banana_plant.glb", 0.95, -0.35, -7.55, 0.0, -1.20),
                ("GrassSeamA", "grass_clump.glb", 0.86, 0.70, -0.85, 0.032, -1.90),
                ("LeafLitterEdge", "leaf_litter_patch_round7.glb", 1.20, 1.05, 1.65, 0.0, -2.15),
            ],
        ),
    ]


# ---------------------------------------------------------------------------
# Material metadata variant for realistic palms (small JSON companion, no payload copy)
# ---------------------------------------------------------------------------

def write_palm_variant_metadata() -> list[dict]:
    rows = []
    variants = [
        (
            "coconut_palm_hero_a_round7.variant.json",
            "coconut_palm_realistic_a.glb",
            "primary 10-11m hero coconut palm; use close/mid rows instead of procedural fan palms",
            {"doubleSided": True, "normalTextureScale": 0.82, "occlusionStrength": 0.72, "roughnessBias": "keep authored scan response; no albedo multiplier"},
        ),
        (
            "coconut_palm_hero_b_round7.variant.json",
            "coconut_palm_realistic_b.glb",
            "shorter/ragged 8-9m coconut palm variation for imperfect tropical spacing",
            {"doubleSided": True, "normalTextureScale": 0.80, "occlusionStrength": 0.70, "roughnessBias": "keep authored scan response; no albedo multiplier"},
        ),
    ]
    for filename, source, use, material_notes in variants:
        source_path = OUT / source
        if not source_path.exists():
            raise FileNotFoundError(f"missing realistic palm scan derivative {source_path}")
        data = glb_json(source_path)
        payload = {
            "generated_by": "tools/build_environment_round7_assets.py",
            "source_asset": f"assets/models/environment/{source}",
            "license": "CC0 1.0 / public domain (Mint.gg scan derivative)",
            "use": use,
            "material_integration_recommendation": material_notes,
            "reason": "hero-corridor replacement for rejected procedural black fan/ribbon coconut palms; preserves embedded PBR scan payload",
            "embedded_images_preserved": len(data.get("images", [])),
            "transform_expectation": "grounded at min_y=0 with realistic real-world height; rotate/scale only modestly",
        }
        (OUT / filename).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        rows.append({"output": f"assets/models/environment/{filename}", **payload})
    return rows


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    WORLD_TEX.mkdir(parents=True, exist_ok=True)
    # Generate only the round-7 inputs.  This does not regenerate or overwrite the
    # unrelated signage/base surface texture outputs.
    texture_gen.generate_round7_contact_and_foliage_inputs(1024)

    entries = []
    entries.append(build_guardrail("guardrail_w_beam_segment_round7.glb", terminal=False))
    entries.append(build_guardrail("guardrail_w_beam_terminal_round7.glb", terminal=True))
    entries.append(build_grass_cluster("grass_tuft_cluster_round7.glb", "grass_tuft_card_round7.png", 4501, dry=False))
    entries.append(build_grass_cluster("dry_grass_tuft_cluster_round7.glb", "dry_grass_tuft_card_round7.png", 4502, dry=True))
    entries.append(build_leaf_litter_patch())
    entries.append(build_palm_litter())
    entries.append(build_rock_root_cluster())
    entries.append(build_shoulder_gravel())
    entries.extend(build_contact_cards())
    entries.append(build_curb_grime_strip())

    wrappers = [
        write_palm_cluster_scene("hero_coconut_palm_cluster_a_round7.tscn", "coconut_palm_realistic_a.glb", 0.15, 0.94, dry=False),
        write_palm_cluster_scene("hero_coconut_palm_cluster_b_round7.tscn", "coconut_palm_realistic_b.glb", 2.35, 1.0, dry=True),
    ]
    palm_variants = write_palm_variant_metadata()
    architecture_variants = write_scan_architecture_variants()

    manifest = {
        "generated_by": "tools/build_environment_round7_assets.py",
        "license_summary": "All new meshes/cards are deterministic procedural project-generated assets. Wrapper scenes reference existing CC0 scan derivatives in-place and do not duplicate their textures. Generated decal/card textures are procedural.",
        "round7_assets": entries,
        "hero_palm_cluster_wrappers": wrappers,
        "scan_architecture_variants": architecture_variants,
        "palm_material_variant_metadata": palm_variants,
        "texture_inputs": [
            {"output": f"assets/textures/world/{name}", "present": (WORLD_TEX / name).exists()}
            for name in [
                "vehicle_contact_shadow_round7.png",
                "pedestrian_contact_shadow_round7.png",
                "train_wheel_contact_shadow_round7.png",
                "stall_contact_shadow_round7.png",
                "architecture_base_contact_shadow_round7.png",
                "palm_base_contact_shadow_round7.png",
                "grass_tuft_card_round7.png",
                "dry_grass_tuft_card_round7.png",
                "leaf_litter_scatter_round7.png",
                "palm_frond_litter_decal_round7.png",
            ]
        ],
        "integration_notes": [
            "Use realistic scan-palm cluster wrappers in close/mid hero corridors and remove procedural coconut fan meshes there; keep procedural palms only as distant silhouettes if at all.",
            "Contact cards are local occlusion layers only: place millimetres above ground, use restrained opacity, and never stretch them into fake long shadows.",
            "Guardrail local X follows the road and traffic face is local -Z; use terminals only at plausible ends and keep out of collision lanes.",
            "Grass/leaf/palm litter uses alpha MASK with separated blades/leaves to avoid the solid triangular ribbon look criticised in round 6.",
            "Use scanned mossy_rocks/cliff assets for hero-scale rocks; the procedural rock/root cluster is only a small filler accent at palm bases and verges.",
            "Prefer the scan architecture variants or their individual component scans for close street edges so photogrammetry dominates over repetitive procedural boxes.",
            "Architecture base strips, curb grime, shoulder gravel and leaf litter should break the blank road/verge boundary without covering gameplay-critical lane markings.",
            "No runtime albedo multipliers are encoded or recommended against already-corrected scanned assets.",
        ],
        "validation": {
            "glb_bounds_grounding": "every generated GLB is checked non-empty and min_y >= -0.015m",
            "materials_embedded": "textured procedural GLBs embed their generated textures; wrapper scenes reference existing scan GLBs without payload duplication",
            "tangents": "new alpha-card/contact assets intentionally use non-normal-mapped materials, so MikkTSpace tangents are not required; existing scan payloads are not mutated",
        },
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {MANIFEST}")


if __name__ == "__main__":
    main()
