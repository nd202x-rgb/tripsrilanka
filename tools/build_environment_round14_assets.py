#!/usr/bin/env python3
"""Round-14 environment asset preparation.

Strictly asset-only post-cap critic response.  This round prepares scan-derived
rock/shoulder foreground occluders, pressure-shaped contact receivers, thicker
streetfront depth/cable geometry, independent exposure-safe scan architecture
variants, independent olive scan-palm variants, and optimized Poly Haven CC0
photometric vegetation assets.  It does not touch world/gameplay integration,
vehicles, passengers, trains, documentation or recording scripts, and it does not
commit anything.

Poly Haven vegetation inputs are CC0 texture atlases staged in
``cc0_graphics_staging/polyhaven_vegetation``.  The heavy source GLTFs are not
imported; this script authors low-poly curved canopy/undergrowth geometry whose UVs
sample the correct atlas islands.  This keeps lavapipe/GL Compatibility cost bounded
while replacing graphic/procedural oval foliage with real leaf/fern/weed alpha,
normal and roughness information.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from io import BytesIO
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageEnhance, ImageFilter

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS = REPO_ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import texture_gen  # noqa: E402
import build_environment_round7_assets as env7  # noqa: E402
import build_environment_round8_assets as env8  # noqa: E402
import build_environment_round10_assets as env10  # noqa: E402
import build_environment_round11_assets as env11  # noqa: E402
import build_environment_round12_assets as env12  # noqa: E402
import build_environment_round13_assets as env13  # noqa: E402
from build_tropical_environment_assets import glb_json  # noqa: E402

OUT = REPO_ROOT / "assets" / "models" / "environment"
WORLD_TEX = REPO_ROOT / "assets" / "textures" / "world"
POLYHAVEN = Path("/home/ubuntu/cc0_graphics_staging/polyhaven_vegetation")
MANIFEST = OUT / "environment_round14_asset_manifest.json"


def _tex(name: str) -> Image.Image:
    return env7._load_rgba(name)


def _jpeg_bytes(img: Image.Image, quality: int = 88) -> bytes:
    bio = BytesIO()
    img.convert("RGB").save(bio, format="JPEG", quality=quality, optimize=True, subsampling=1)
    return bio.getvalue()


def _rect_noise(width: int, height: int, seed: int) -> np.ndarray:
    return env12._rect_noise(width, height, seed)


# ---------------------------------------------------------------------------
# Independent round-14 scan-palm material variants
# ---------------------------------------------------------------------------

def _round14_leaf_grade(img: Image.Image, *, family: str, trunk_uv_mask: np.ndarray,
                        strict_trunk_uv_mask: np.ndarray) -> Image.Image:
    """Independent original-scan grade with less uniform foliage color/value.

    Round 12 broke up hue but still left crowns reading as evenly lit masses in hero
    views.  Round 14 starts from the original scan through the round-12 correction
    math, then applies a restrained olive/dry-tip hierarchy and value compression.
    The geometric trunk masks continue to protect bark; no runtime multiplier is
    required or permitted.
    """
    corrected = env12._round12_leaf_grade(
        img, family=family, trunk_uv_mask=trunk_uv_mask, strict_trunk_uv_mask=strict_trunk_uv_mask
    )
    hsv = np.asarray(corrected.convert("HSV"), dtype=np.float32)
    hh, ss, vv = np.moveaxis(hsv, -1, 0)
    h, w = vv.shape
    leaf = ((hh >= 28.0) & (hh <= 122.0) & (ss > 18.0)).astype(np.float32)
    weight = leaf * np.clip((ss - 18.0) / 96.0, 0.0, 1.0)
    coarse = _rect_noise(w, h, 14201 + len(family) * 13)
    meso = _rect_noise(w, h, 14231 + len(family) * 17)
    fine = _rect_noise(w, h, 14261 + len(family) * 19)

    # Shift yellow-green scan foliage slightly toward olive while preserving warm
    # translucent edges.  Saturation reduction is patchy rather than a flat global grade.
    hue_shift = {"coconut": 4.5, "date": 4.0, "fan": 2.6, "foxtail": 2.5}.get(family, 3.5)
    hh += hue_shift * weight
    ss *= 1.0 - weight * (0.09 + coarse * 0.10)
    # Dry sunlit tips/older fronds remain visible in small patches, preventing the
    # uniform plastic green read without becoming yellow noise.
    dry = np.clip((coarse - 0.60) * 2.1, 0.0, 1.0) * np.clip((meso - 0.34) * 1.5, 0.0, 1.0) * weight
    hh += dry * 7.5
    ss *= 1.0 - dry * 0.10
    vv += dry * 8.0
    # Compress the brightest lime values and deepen interior cavities.  This creates
    # crown mass hierarchy even in GL Compatibility where true translucency/SSAO is limited.
    lime = np.clip((hh - 48.0) / 34.0, 0.0, 1.0) * np.clip((104.0 - hh) / 48.0, 0.0, 1.0) * weight
    vv *= 1.0 - lime * (0.055 + fine * 0.025)
    cavity = np.clip((0.50 - meso) * 1.5, 0.0, 1.0) * weight
    vv *= 1.0 - cavity * 0.075

    rgb = np.asarray(Image.fromarray(
        np.stack([np.clip(hh, 0, 255), np.clip(ss, 0, 255), np.clip(vv, 0, 255)], axis=-1).astype(np.uint8),
        mode="HSV",
    ).convert("RGB"), dtype=np.float32)
    # Restore scan vein high frequency after color operations; the source detail is CC0
    # scan data, not synthetic overlay noise.
    lum = rgb.mean(axis=2)
    low = np.asarray(Image.fromarray(np.clip(lum, 0, 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(0.85)), dtype=np.float32)
    high = np.clip((lum - low) / 8.5, -0.35, 0.38)
    rgb += high[:, :, None] * np.array([2.7, 4.0, 1.2], dtype=np.float32)[None, None, :] * weight[:, :, None]
    out = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB")
    return ImageEnhance.Contrast(out).enhance(1.018).filter(ImageFilter.UnsharpMask(radius=0.55, percent=15, threshold=4))


def build_scan_palm_round14_variant(source_name: str, out_name: str, family: str,
                                    crown_center_y: float, use: str, recommended_range: str) -> dict:
    """Write an independent original-scan-derived round-14 palm variant.

    Geometry and TANGENT attributes remain bit-identical; only embedded scan materials
    are corrected.  The derivative begins from the unmodified original scan rather
    than stacking round-8/10/11/12 outputs.
    """
    src = OUT / source_name
    if not src.exists():
        raise FileNotFoundError(f"missing original realistic scan palm {src}")
    gltf, blob = env8.read_glb(src)
    replacements: dict[int, bytes] = {}
    original_diffuse: Image.Image | None = None
    for image in gltf.get("images", []):
        if image.get("name") == "diffuse":
            view_index = int(image["bufferView"])
            view = gltf["bufferViews"][view_index]
            off = int(view.get("byteOffset", 0))
            original_diffuse = Image.open(BytesIO(blob[off:off + int(view["byteLength"])])).convert("RGB")
    if original_diffuse is None:
        raise RuntimeError(f"{source_name}: diffuse payload missing")
    trunk_uv_mask = env10._scan_trunk_uv_mask(src, original_diffuse.size)
    strict_trunk_uv_mask = env11._strict_scan_trunk_uv_mask(src, original_diffuse.size)

    for image in gltf.get("images", []):
        name = image.get("name")
        if name not in {"diffuse", "normal", "orm"}:
            continue
        view_index = int(image["bufferView"])
        view = gltf["bufferViews"][view_index]
        off = int(view.get("byteOffset", 0))
        decoded = Image.open(BytesIO(blob[off:off + int(view["byteLength"])])).convert("RGB")
        if name == "diffuse":
            processed = _round14_leaf_grade(
                decoded, family=family, trunk_uv_mask=trunk_uv_mask, strict_trunk_uv_mask=strict_trunk_uv_mask
            )
        elif name == "normal":
            processed = env11._round11_scan_normal_grade(decoded, strict_trunk_uv_mask)
        else:
            processed = env10._round10_foliage_orm(decoded, original_diffuse)
        replacements[view_index] = _jpeg_bytes(processed, quality=88 if name == "diffuse" else 90)

    scatter = {
        "coconut": [0.0045, 0.0072, 0.0025],
        "date": [0.0040, 0.0062, 0.0023],
        "fan": [0.0034, 0.0052, 0.0020],
        "foxtail": [0.0032, 0.0050, 0.0019],
    }.get(family, [0.004, 0.006, 0.002])
    for material in gltf.get("materials", []):
        material["doubleSided"] = True
        material["emissiveFactor"] = scatter
        pbr = material.setdefault("pbrMetallicRoughness", {})
        pbr["metallicFactor"] = 0.0
        pbr["roughnessFactor"] = 0.94

    gltf.setdefault("asset", {})["generator"] = "sri-lanka-driving-sim round-14 scan palm material variant"
    gltf["asset"]["extras"] = {
        "round14Derivative": "independent original-scan olive foliage hierarchy, dry-tip variation, cavity/value compression, scan vein preservation, strict trunk protection, ORM cavity/roughness floor, restrained anti-silhouette scatter, doubleSided",
        "sourceAsset": source_name,
        "sourceSha256": hashlib.sha256(src.read_bytes()).hexdigest(),
        "correctionStacking": "independent derivative from original scan; never combine with round8/round10/round11/round12 variants or runtime albedo multipliers",
        "tangentsPreserved": True,
        "license": "CC0 1.0 / public domain (Mint.gg scan derivative)",
    }
    out = OUT / out_name
    new_blob = env8.rebuild_buffer_with_replacements(gltf, blob, replacements)
    env8.write_glb(out, gltf, new_blob)

    parsed = glb_json(out)
    attrs = [set(pr.get("attributes", {}).keys()) for mesh in parsed.get("meshes", []) for pr in mesh.get("primitives", [])]
    if not attrs or not all("TANGENT" in a for a in attrs):
        raise RuntimeError(f"{out_name}: tangent attribute missing after material variant export")
    loaded = trimesh.load(str(out), force="scene")
    if loaded.bounds is None:
        raise RuntimeError(f"{out_name}: empty scene")
    min_y = float(loaded.bounds[0][1])
    if abs(min_y) > 0.025:
        raise RuntimeError(f"{out_name}: source ground registration changed, min_y={min_y}")
    dims = loaded.extents
    metadata = {
        "output": f"assets/models/environment/{out_name}",
        "source_asset": f"assets/models/environment/{source_name}",
        "use": use,
        "recommended_range": recommended_range,
        "family": family,
        "crown_center_y_m": crown_center_y,
        "dimensions_m": [round(float(v), 3) for v in dims],
        "embedded_images": len(parsed.get("images", [])),
        "materials": len(parsed.get("materials", [])),
        "license": "CC0 1.0 / public domain (Mint.gg scan derivative)",
        "validation": {
            "tangent_attributes_preserved": True,
            "ground_min_y_m": round(min_y, 5),
            "leaf_scatter_floor": scatter,
            "runtime_albedo_multiplier": "forbidden; correction is baked once in this independent CC0 derivative",
        },
    }
    (OUT / (Path(out_name).stem + ".variant.json")).write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"{out_name}: dims={[round(float(v), 2) for v in dims]} images={metadata['embedded_images']} tangents=yes size={out.stat().st_size/1024:.0f}KiB")
    return metadata


# ---------------------------------------------------------------------------
# Rocky roadside cutting and eroded shoulder foreground occluders
# ---------------------------------------------------------------------------

def _rock_wall_mesh(width: float, height: float, seed: int, material) -> trimesh.Trimesh:
    rng = np.random.default_rng(seed)
    nx, ny = 48, 13
    verts, uvs, faces = [], [], []
    for iy in range(ny + 1):
        v = iy / ny
        for ix in range(nx + 1):
            u = ix / nx
            x = -width / 2 + width * u
            # Undulating eroded crest avoids the rectangular extruded-slab silhouette
            # that otherwise betrays the module immediately against the sky.
            local_height = height * (0.90 + 0.055 * math.sin(u * math.tau * 2.15 + seed * 0.17)
                                     + 0.028 * math.sin(u * math.tau * 5.4 + seed * 0.43))
            y = local_height * v
            strata = math.sin((v * 7.2 + math.sin(u * math.tau * 2.1 + seed) * 0.18) * math.tau)
            coarse = math.sin(u * math.tau * 3.3 + seed * 0.31) * 0.11 + math.sin(u * math.tau * 8.0 + v * 4.1 + seed) * 0.045
            protrusion = max(0.0, math.sin(u * math.tau * 2.0 + seed * 0.7) * math.sin(v * math.pi * 2.6 + 0.4)) * 0.18
            jitter = float(rng.uniform(-0.018, 0.018))
            # Negative Z is the road-facing side; positive Z recedes into the hillside.
            z = 0.05 + v * 0.54 + coarse + strata * 0.045 - protrusion + jitter
            # Irregular eroded top and toe prevent a rectangular extruded-wall read.
            if iy == ny:
                z += math.sin(u * math.tau * 4.7 + seed) * 0.10
            if iy == 0:
                z -= 0.06 + math.sin(u * math.tau * 5.1 + seed) * 0.035
            verts.append([x, y, z])
            uvs.append([u * 2.2, v * 0.9])
    rowlen = nx + 1
    for iy in range(ny):
        for ix in range(nx):
            a = iy * rowlen + ix
            faces.extend([[a, a + 1, a + rowlen + 1], [a, a + rowlen + 1, a + rowlen]])
    mesh = trimesh.Trimesh(vertices=np.asarray(verts), faces=np.asarray(faces), process=False)
    mesh.visual = trimesh.visual.TextureVisuals(uv=np.asarray(uvs), material=material)
    return mesh


def build_rock_cutting(filename: str, seed: int, *, mirror: bool = False) -> dict:
    """8m irregular layered rock embankment with vegetation pockets and grounded talus."""
    rng = np.random.default_rng(seed)
    scene = trimesh.Scene()
    rock_mat = env7._pbr_material(_tex("round14_rock_cutting_albedo.png"), double_sided=True, roughness=0.91, metallic=0.0)
    rock_mat.normalTexture = _tex("round14_rock_cutting_normal.png").convert("RGB")
    wall = _rock_wall_mesh(8.0, 2.18, seed, rock_mat)
    if mirror:
        # Mirror across the vertical Y/Z plane without touching height/grounding.
        wall.vertices[:, 0] *= -1.0
    scene.add_geometry(wall, geom_name="irregular_stratified_rock_cutting_face")

    # Talus and protruding stones sit at the toe and in small ledges.  These are not
    # floating boulders: angular meshes are flattened/grounded by the shared helper.
    stone_mat = env7._pbr_material(_tex("round14_rock_cutting_albedo.png"), roughness=0.95, metallic=0.0)
    stone_mat.normalTexture = _tex("round14_rock_cutting_normal.png").convert("RGB")
    stones = []
    for i in range(24):
        x = float(rng.uniform(-3.8, 3.8))
        ledge = rng.random() < 0.22
        y = float(rng.uniform(0.35, 1.35)) if ledge else 0.0
        z = float(rng.uniform(-0.22, 0.18)) + (0.18 + y * 0.23 if ledge else 0.0)
        sc = float(rng.uniform(0.07, 0.24)) * (0.8 if ledge else 1.0)
        rock = env10._angular_ballast_rock(seed + 100 + i,
            (sc * float(rng.uniform(1.25, 1.9)), sc * float(rng.uniform(0.55, 0.95)), sc),
            (x, max(0.0, y - sc * 0.35), z), stone_mat)
        stones.append(rock)
    scene.add_geometry(trimesh.util.concatenate(stones), geom_name="grounded_talus_and_ledgerock")

    # Rooted grass in crevices and at the toe, using opaque tapered geometry rather
    # than spiky alpha cards.  Sparse broadleaf Poly Haven clumps can be layered by
    # integration, but this asset is already continuous at its base.
    centers = []
    for i in range(18):
        centers.append((float(rng.uniform(-3.85, 3.85)), 0.012, float(rng.uniform(-0.24, 0.10))))
    for i in range(6):
        centers.append((float(rng.uniform(-3.3, 3.3)), float(rng.uniform(0.46, 1.25)), float(rng.uniform(0.12, 0.45))))
    grass = env11._solid_grass_batch(seed + 200, centers, dry_fraction=0.50, radius=0.17, count_per_center=18)
    scene.add_geometry(grass, geom_name="crevice_and_toe_grass_geometry")

    litter_mat = env7._pbr_material(_tex("stone_litter_ground_round13.png"), alpha_mode="MASK", alpha_cutoff=0.14,
                                    double_sided=True, roughness=0.97, metallic=0.0)
    for li in range(3):
        patch = env7._irregular_patch(float(rng.uniform(0.42, 0.72)), float(rng.uniform(0.18, 0.30)), litter_mat,
                                      seed + 300 + li, segments=22)
        patch.apply_translation((float(rng.uniform(-3.2, 3.2)), 0.018 + li * 0.0008, float(rng.uniform(-0.30, -0.05))))
        scene.add_geometry(patch, geom_name=f"toe_litter_and_gravel_{li}")

    row = env7._export_scene(scene, filename)
    row.update({
        "use": "close/mid roadside rocky embankment occluder matching the reference's layered road-edge depth; local X follows road and road side is local -Z",
        "integration_note": "chain/mirror sparingly with small yaw/height offsets; pair with shoulder erosion aprons and continuous vegetation, never leave the toe floating over a blank verge",
        "materials_note": "ambientCG Rock035 CC0 scan-derived albedo/normal/roughness plus procedural moss/iron staining; opaque grass geometry",
    })
    return row


def build_shoulder_erosion_apron(filename: str, seed: int, *, flip: bool = False) -> dict:
    """8m physical shoulder transition skin with ruts, clods, grass invasion and tapered edges."""
    rng = np.random.default_rng(seed)
    scene = trimesh.Scene()
    mat = env7._pbr_material(_tex("round14_shoulder_erosion_albedo.png"), double_sided=True, roughness=0.96, metallic=0.0)
    mat.normalTexture = _tex("round14_shoulder_erosion_normal.png").convert("RGB")
    width, depth = 8.0, 1.48
    nx, nz = 42, 10
    verts, uvs, faces = [], [], []
    for iz in range(nz + 1):
        z = -depth / 2 + depth * iz / nz
        for ix in range(nx + 1):
            x = -width / 2 + width * ix / nx
            cross = (z + depth / 2) / depth
            edge_x = min(1.0, min(ix, nx - ix) / 3.0)
            edge_z = min(1.0, min(iz, nz - iz) / 2.0)
            rut = math.exp(-((cross - 0.42) / 0.12) ** 2) * -0.012 + math.exp(-((cross - 0.68) / 0.10) ** 2) * -0.008
            bump = math.sin(ix * 0.91 + iz * 1.23 + seed) * 0.007 + float(rng.uniform(-0.003, 0.003))
            y = (0.004 + cross * 0.047 + rut + bump) * min(edge_x, edge_z) + 0.0015
            verts.append([x, max(0.001, y), z])
            u = ix / nx * 2.4
            if flip:
                u = 2.4 - u
            uvs.append([u, iz / nz])
    rowlen = nx + 1
    for iz in range(nz):
        for ix in range(nx):
            a = iz * rowlen + ix
            faces.extend([[a, a + rowlen, a + rowlen + 1], [a, a + rowlen + 1, a + 1]])
    skin = trimesh.Trimesh(vertices=np.asarray(verts), faces=np.asarray(faces), process=False)
    skin.visual = trimesh.visual.TextureVisuals(uv=np.asarray(uvs), material=mat)
    scene.add_geometry(skin, geom_name="continuous_eroded_shoulder_skin")

    stone_mat = env7._pbr_material(_tex("round14_shoulder_erosion_albedo.png"), roughness=0.97, metallic=0.0)
    stones = []
    for i in range(22):
        x = float(rng.uniform(-3.85, 3.85))
        z = float(rng.uniform(-0.58, 0.62))
        sc = float(rng.uniform(0.018, 0.060))
        stones.append(env10._angular_ballast_rock(seed + 40 + i,
                      (sc * float(rng.uniform(1.1, 1.8)), sc * 0.55, sc), (x, -0.002, z), stone_mat))
    scene.add_geometry(trimesh.util.concatenate(stones), geom_name="embedded_shoulder_clods")

    centers = []
    for i in range(12):
        centers.append((float(rng.uniform(-3.8, 3.8)), 0.018, float(rng.uniform(0.05, 0.66))))
    grass = env11._solid_grass_batch(seed + 70, centers, dry_fraction=0.56, radius=0.18, count_per_center=19)
    scene.add_geometry(grass, geom_name="shoulder_grass_invasion_geometry")

    row = env7._export_scene(scene, filename)
    row.update({
        "use": "continuous physical road/shoulder edge transition with ruts, clods and grass invasion for empty foreground asphalt elimination",
        "orientation": "local X follows the carriageway; local -Z is asphalt side and +Z is the outer shoulder",
        "integration_note": "chain A/B variants end-to-end with 0.15-0.30m overlap; butt the -Z edge into asphalt rather than floating a visible border",
    })
    return row


# ---------------------------------------------------------------------------
# Curved guardrail leading line and delineator edge detail
# ---------------------------------------------------------------------------

def build_curved_guardrail() -> dict:
    """7.8m gently curved weathered W-beam run for road-level foreground leading lines."""
    scene = trimesh.Scene()
    metal = env7._pbr_material(_tex("guardrail_galvanized_round11.png"), double_sided=True, roughness=0.46, metallic=0.34)
    metal.normalTexture = _tex("guardrail_galvanized_round11_normal.png").convert("RGB")
    dark_metal = env7._pbr_material(env7._noise_texture(14310, (56, 63, 61), rust=True), roughness=0.68, metallic=0.42, double_sided=True)
    red = env7._pbr_material(None, roughness=0.30, metallic=0.02, base_color=(184, 20, 14, 255))
    rubber = env7._pbr_material(env7._noise_texture(14311, (28, 27, 24)), roughness=0.91, metallic=0.0)

    # Seven overlapping short beam chords follow a gentle 11-degree arc.  This avoids
    # the sterile perfectly straight parking-lot rail read and creates a cinematic
    # leading line even before integration rotates the module.
    seg_len, count = 1.22, 7
    angle_step = math.radians(1.85)
    pos = np.array([-3.55, 0.0, 0.0])
    tangent = np.array([1.0, 0.0, 0.0])
    post_positions = []
    for si in range(count):
        yaw = -angle_step * (si - (count - 1) / 2)
        center = pos + tangent * (seg_len * 0.5)
        beam = env7._guardrail_beam(seg_len + 0.07, metal, terminal=False)
        beam.apply_transform(trimesh.transformations.rotation_matrix(yaw, [0, 1, 0]))
        beam.apply_translation(center)
        scene.add_geometry(beam, geom_name=f"curved_w_beam_chord_{si}")
        if si in (0, 2, 4, 6):
            post_positions.append((center.copy(), yaw))
        step = np.array([math.cos(yaw), 0.0, -math.sin(yaw)]) * seg_len
        pos = pos + step * 0.94
        tangent = np.array([math.cos(yaw), 0.0, -math.sin(yaw)])

    for pi, (center, yaw) in enumerate(post_positions):
        for kind, size, local_center in (
            ("steel_post", (0.15, 0.79, 0.12), (0.0, 0.395, 0.108)),
            ("blockout", (0.16, 0.28, 0.13), (0.0, 0.625, 0.026)),
            ("reflector_backing", (0.128, 0.080, 0.012), (0.0, 0.685, -0.078)),
        ):
            mat = rubber if kind == "reflector_backing" else dark_metal
            obj = env7._uv_box(size, local_center, mat)
            obj.apply_transform(trimesh.transformations.rotation_matrix(yaw, [0, 1, 0]))
            obj.apply_translation((center[0], 0.0, center[2]))
            scene.add_geometry(obj, geom_name=f"{kind}_{pi}")
        refl = env7._uv_box((0.104, 0.056, 0.008), (0.0, 0.685, -0.087), red)
        refl.apply_transform(trimesh.transformations.rotation_matrix(yaw, [0, 1, 0]))
        refl.apply_translation((center[0], 0.0, center[2]))
        scene.add_geometry(refl, geom_name=f"red_rectangular_reflector_{pi}")

    grass = env11._solid_grass_batch(14320, [(float(p[0][0]), 0.0, float(p[0][2] + 0.18)) for p in post_positions],
                                     dry_fraction=0.48, radius=0.22, count_per_center=29)
    scene.add_geometry(grass, geom_name="curved_guardrail_post_base_grass")
    row = env7._export_scene(scene, "guardrail_curved_leading_line_round14.glb")
    row.update({
        "use": "close foreground/midground curved road-edge guardrail leading line, suitable for oblique road-level cinematic composition",
        "orientation": "local X approximately follows the carriageway and traffic face is local -Z; curve is subtle enough to chain/mirror",
        "integration_note": "use as a physical foreground occluder outside collision paths; do not flatten into a straight terminal parking-lot rail",
    })
    return row


def build_delineator_cluster() -> dict:
    """Three weathered red/white roadside delineator posts with grounded weeds."""
    scene = trimesh.Scene()
    stripe = env7._pbr_material(_tex("round14_delineator_stripes.png"), roughness=0.58, metallic=0.04)
    dark = env7._pbr_material(env7._noise_texture(14340, (46, 45, 39)), roughness=0.84, metallic=0.08)
    rng = np.random.default_rng(14341)
    centers = []
    for i, x in enumerate((-0.82, 0.0, 0.82)):
        z = float(rng.uniform(-0.06, 0.08))
        lean = float(rng.uniform(-0.045, 0.045))
        post = env7._uv_box((0.105, 0.86, 0.085), (x, 0.43, z), stripe)
        post.apply_transform(trimesh.transformations.rotation_matrix(lean, [0, 0, 1], point=[x, 0.0, z]))
        scene.add_geometry(post, geom_name=f"weathered_delineator_post_{i}")
        cap = env7._uv_box((0.112, 0.028, 0.091), (x, 0.865, z), dark)
        scene.add_geometry(cap, geom_name=f"delineator_dark_cap_{i}")
        centers.append((x, 0.0, z + 0.05))
    grass = env11._solid_grass_batch(14342, centers, dry_fraction=0.52, radius=0.18, count_per_center=24)
    scene.add_geometry(grass, geom_name="delineator_base_grass")
    row = env7._export_scene(scene, "roadside_delineator_cluster_round14.glb")
    row.update({
        "use": "small high-contrast right-edge foreground detail for curve/shoulder compositions, matching the reference's tactile road furniture scale",
        "integration_note": "use one cluster sparsely at hero curve edges; rotate/space in world rather than cloning as a rigid repeating row",
    })
    return row


# ---------------------------------------------------------------------------
# Pressure-shaped contact/grime receiver cards
# ---------------------------------------------------------------------------

def build_round14_contact_cards() -> list[dict]:
    specs = [
        ("vehicle_tire_pressure_contact_round14.glb", 11.8, 2.65, "round14_vehicle_tire_contact.png",
         "four pressure-shaped bus/lorry tire contact shadows with weak underside film for GL Compatibility"),
        ("pedestrian_foot_contact_round14.glb", 0.68, 0.68, "round14_pedestrian_foot_contact.png",
         "two-foot pressure contact occlusion for waiting/alighting passengers"),
        ("train_bogie_pressure_contact_round14.glb", 5.3, 1.45, "round14_train_bogie_contact.png",
         "localized train bogie wheel/rail contact and oily occlusion strip"),
        ("architecture_drip_contact_round14.glb", 4.2, 0.86, "round14_architecture_drip_contact.png",
         "foundation/drip-edge grime receiver for scanned storefront, station and stall bases"),
    ]
    rows = []
    for filename, width, depth, texture, use in specs:
        row = env7._ground_card(filename, width, depth, texture, use)
        row["round14_note"] = "low-alpha pressure-point receiver, not a broad blob shadow; use 2-8mm offsets and restrained opacity"
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Poly Haven CC0 photometric vegetation: materials and optimized geometry
# ---------------------------------------------------------------------------

def _polyhaven_rgba(stem: str) -> Image.Image:
    diff_path = POLYHAVEN / f"{stem}_diff_1k.png"
    if not diff_path.exists():
        raise FileNotFoundError(diff_path)
    diff = Image.open(diff_path).convert("RGBA")
    alpha_path = POLYHAVEN / f"{stem}_alpha_1k.png"
    if alpha_path.exists():
        alpha = Image.open(alpha_path).convert("L").resize(diff.size, Image.Resampling.LANCZOS)
        arr = np.asarray(diff, dtype=np.uint8).copy()
        a_sep = np.asarray(alpha, dtype=np.uint8)
        # Poly Haven diffuse RGBA often already carries the same cutout; using the
        # minimum prevents any RGB background halo from becoming opaque.
        arr[:, :, 3] = np.minimum(arr[:, :, 3], a_sep)
        diff = Image.fromarray(arr, mode="RGBA")
    return diff


def _poly_material(stem: str, *, cutoff: float = 0.34, roughness: float = 0.82,
                   dusty_close_range: bool = False):
    diffuse = _polyhaven_rgba(stem)
    if dusty_close_range:
        # Bake a restrained sunset/dust grade into the close hero leaf payload.
        # This is asset-generation color correction of the CC0 texture, not a
        # runtime albedo multiplier: it reduces the raw atlas' saturated yellow-
        # green while preserving hue variation, veins and alpha exactly.
        arr = np.asarray(diffuse, dtype=np.uint8).copy()
        rgb = arr[:, :, :3].astype(np.float32) / 255.0
        lum = (rgb[:, :, 0] * 0.30 + rgb[:, :, 1] * 0.57 + rgb[:, :, 2] * 0.13)[:, :, None]
        dusty = (rgb * 0.56 + lum * 0.44) * np.array([0.84, 0.79, 0.64], dtype=np.float32)
        arr[:, :, :3] = np.clip(dusty * 255.0, 0, 255).astype(np.uint8)
        diffuse = Image.fromarray(arr, mode="RGBA")
    mat = env7._pbr_material(diffuse, alpha_mode="MASK", alpha_cutoff=cutoff,
                             double_sided=True, roughness=roughness, metallic=0.0)
    normal_path = POLYHAVEN / f"{stem}_nor_gl_1k.png"
    if normal_path.exists():
        mat.normalTexture = Image.open(normal_path).convert("RGB")
    return mat


def _curved_uv_card(width: float, height: float, material, uv_rect: tuple[float, float, float, float],
                    *, bend: float = 0.05, nx: int = 4, ny: int = 5) -> trimesh.Trimesh:
    """Subdivided vertical UV card with slight physical curl.

    ``uv_rect`` is in the source atlas coordinate system.  Geometry remains low-poly
    but has enough vertices that card edges do not read as perfectly rigid planes.
    """
    u0, v0, u1, v1 = uv_rect
    inset_u = (u1 - u0) * 0.006
    inset_v = (v1 - v0) * 0.006
    verts, uvs, faces = [], [], []
    for iy in range(ny + 1):
        vv = iy / ny
        for ix in range(nx + 1):
            uu = ix / nx
            x = (uu - 0.5) * width
            y = vv * height
            z = math.sin(uu * math.pi) * bend + math.sin(vv * math.pi) * bend * 0.35
            verts.append([x, y, z])
            uvs.append([u0 + inset_u + uu * (u1 - u0 - inset_u * 2),
                        v0 + inset_v + vv * (v1 - v0 - inset_v * 2)])
    rowlen = nx + 1
    for iy in range(ny):
        for ix in range(nx):
            a = iy * rowlen + ix
            faces.extend([[a, a + 1, a + rowlen + 1], [a, a + rowlen + 1, a + rowlen]])
    mesh = trimesh.Trimesh(vertices=np.asarray(verts), faces=np.asarray(faces), process=False)
    mesh.visual = trimesh.visual.TextureVisuals(uv=np.asarray(uvs), material=material)
    return mesh


def _orient_card(card: trimesh.Trimesh, yaw: float, pitch: float, roll: float,
                 translation: tuple[float, float, float]) -> trimesh.Trimesh:
    # Rotate about the card base in X/Z/Y order.  This is sufficient for drooping leaf
    # orientation while preserving correct UVs and alpha islands.
    card.apply_transform(trimesh.transformations.rotation_matrix(pitch, [1, 0, 0]))
    card.apply_transform(trimesh.transformations.rotation_matrix(roll, [0, 0, 1]))
    card.apply_transform(trimesh.transformations.rotation_matrix(yaw, [0, 1, 0]))
    card.apply_translation(translation)
    return card


# Exact connected-component island rectangles measured from the staged CC0 atlas.
ISLAND_LEAF_RECTS = [
    (0.016, 0.020, 0.146, 0.511),
    (0.164, 0.020, 0.338, 0.393),
    (0.360, 0.030, 0.483, 0.361),
    (0.517, 0.049, 0.649, 0.363),
    (0.693, 0.020, 0.816, 0.414),
    (0.017, 0.629, 0.183, 1.000),
    (0.217, 0.576, 0.355, 1.000),
    (0.422, 0.603, 0.562, 1.000),
]


def build_polyhaven_island_tree(filename: str, seed: int, *, height: float = 6.2,
                                leaf_stem: str = "island_tree_01_leaves") -> dict:
    """Optimized broadleaf tropical tree authored around Poly Haven leaf islands.

    Trunk/branches are low-cost original geometry.  Every visible leaf card samples a
    measured leaf island from the CC0 photometric atlas rather than a painted oval.
    """
    rng = np.random.default_rng(seed)
    scene = trimesh.Scene()
    bark_mat = env7._pbr_material(_tex("root_bark_round11.png"), roughness=0.88, metallic=0.0)
    leaf_mat = _poly_material(leaf_stem, cutoff=0.33, roughness=0.80)

    # Slightly leaning multi-segment trunk and five primary branches.  Radius is
    # conservative enough to avoid aliasing while retaining physical silhouette.
    lean = float(rng.uniform(-0.18, 0.18))
    trunk_pts = [
        np.array([0.0, 0.0, 0.0]),
        np.array([lean * 0.25, height * 0.32, float(rng.uniform(-0.06, 0.06))]),
        np.array([lean * 0.65, height * 0.66, float(rng.uniform(-0.10, 0.10))]),
        np.array([lean, height * 0.90, float(rng.uniform(-0.12, 0.12))]),
    ]
    for si in range(len(trunk_pts) - 1):
        radius = 0.17 * (1.0 - si * 0.22)
        scene.add_geometry(env7._tube([trunk_pts[si], trunk_pts[si + 1]], radius, bark_mat), geom_name=f"tapered_trunk_segment_{si}")

    crown_center = trunk_pts[-1] + np.array([0.0, height * 0.04, 0.0])
    branch_ends = []
    for bi in range(6):
        az = bi / 6 * math.tau + float(rng.uniform(-0.25, 0.25))
        rr = height * float(rng.uniform(0.22, 0.38))
        end = crown_center + np.array([math.cos(az) * rr, float(rng.uniform(-0.25, 0.42)), math.sin(az) * rr])
        mid = crown_center + (end - crown_center) * 0.52 + np.array([0.0, height * 0.05, 0.0])
        scene.add_geometry(env7._tube([crown_center + np.array([0, -0.2, 0]), mid, end], height * 0.012, bark_mat), geom_name=f"primary_branch_{bi}")
        branch_ends.append(end)

    # 144 individually oriented photometric leaf cards grouped at branch ends.  The
    # leaves are deliberately small and deeply overlapped: sparse oversized cards were
    # rejected as game-like even though the source texture itself is photometric.
    cards = []
    for end in branch_ends:
        for li in range(24):
            rect = ISLAND_LEAF_RECTS[int(rng.integers(0, len(ISLAND_LEAF_RECTS)))]
            lw = float(rng.uniform(0.13, 0.22)) * height / 6.2
            aspect = (rect[3] - rect[1]) / max(rect[2] - rect[0], 1e-5)
            lh = lw * aspect * float(rng.uniform(0.78, 1.04))
            card = _curved_uv_card(lw, lh, leaf_mat, rect, bend=float(rng.uniform(0.012, 0.045)), nx=3, ny=4)
            az = float(rng.uniform(0, math.tau))
            dist = float(rng.uniform(0.02, height * 0.145))
            pos = end + np.array([math.cos(az) * dist, float(rng.uniform(-0.36, 0.24)), math.sin(az) * dist])
            yaw = az + math.pi * 0.5 + float(rng.uniform(-0.55, 0.55))
            pitch = float(rng.uniform(0.25, 0.92))  # droop outward/downward
            roll = float(rng.uniform(-0.42, 0.42))
            cards.append(_orient_card(card, yaw, pitch, roll, tuple(pos)))
    scene.add_geometry(trimesh.util.concatenate(cards), geom_name="photometric_island_leaf_cards")

    # Grounding contact/litter and opaque grass toe; prevents a bare cylinder-ground
    # intersection that otherwise immediately reads procedural.
    contact_mat = env7._pbr_material(_tex("eroded_contact_shadow_round13.png"), alpha_mode="BLEND", double_sided=True, roughness=1.0)
    contact = env7._quad_mesh(1.65, 1.45, contact_mat, horizontal=True)
    contact.apply_translation((0.0, 0.005, 0.0))
    scene.add_geometry(contact, geom_name="eroded_tree_base_contact")
    grass = env11._solid_grass_batch(seed + 80, [(0.28, 0.0, 0.12), (-0.22, 0.0, -0.08)], dry_fraction=0.46,
                                     radius=0.24, count_per_center=25)
    scene.add_geometry(grass, geom_name="tree_base_opaque_grass")

    row = env7._export_scene(scene, filename)
    row.update({
        "use": "optimized close/mid tropical broadleaf tree using Poly Haven CC0 photometric leaf alpha/normal on correctly UV-mapped curved low-poly cards",
        "license": f"Poly Haven {leaf_stem.replace('_leaves', '')} textures CC0; trunk/branches and arrangement are original procedural geometry",
        "integration_note": "densified but still use as a sparse midground/background accent behind scan vegetation or continuous undergrowth; do not make it the sole close-hero tree silhouette",
        "alpha_behavior": "alpha MASK leaf cards at 0.33 cutoff with embedded normal texture; no alpha BLEND foliage sorting dependence",
    })
    return row


TREE_SPRAY_RECTS = {
    # tree_small's atlas mixes foliage sprays with opaque bark calibration patches.
    # These hand-measured foliage-only windows avoid those opaque rectangles while
    # preserving complete leaf/twig groups rather than slicing individual leaves.
    "tree_small_02_leaves": [
        (0.000, 0.000, 0.220, 0.240),
        (0.180, 0.000, 0.390, 0.160),
        (0.000, 0.180, 0.240, 0.440),
        (0.200, 0.120, 0.420, 0.380),
        (0.000, 0.380, 0.240, 0.680),
        (0.180, 0.360, 0.440, 0.680),
    ],
    # Jacaranda consists of broad connected spray islands; subdividing those islands
    # into overlapping windows gives denser canopy cards without cutting across leaf
    # centers or introducing the opaque non-foliage portions seen in tree_small.
    "jacaranda_tree_leaves": [
        (0.160, 0.020, 0.450, 0.350),
        (0.400, 0.020, 0.700, 0.350),
        (0.650, 0.020, 0.990, 0.470),
        (0.000, 0.320, 0.430, 0.700),
        (0.240, 0.590, 0.650, 1.000),
        (0.600, 0.590, 1.000, 1.000),
    ],
}


def build_polyhaven_branch_spray_tree(filename: str, seed: int, *, leaf_stem: str,
                                      height: float, use: str) -> dict:
    """Optimized small/mid canopy tree using a complete Poly Haven branch-spray atlas.

    Cards use measured foliage-only windows from the CC0 atlas.  This is important
    because tree_small also contains opaque bark calibration patches; using the whole
    atlas as one card produced rectangular non-foliage reads in runtime validation.
    """
    rng = np.random.default_rng(seed)
    scene = trimesh.Scene()
    bark_mat = env7._pbr_material(_tex("root_bark_round11.png"), roughness=0.88, metallic=0.0)
    leaf_mat = _poly_material(leaf_stem, cutoff=0.32, roughness=0.82)

    lean = float(rng.uniform(-0.14, 0.14))
    top = np.array([lean, height * 0.78, float(rng.uniform(-0.08, 0.08))])
    trunk_pts = [np.array([0.0, 0.0, 0.0]), np.array([lean * 0.4, height * 0.38, 0.0]), top]
    for si in range(2):
        scene.add_geometry(env7._tube([trunk_pts[si], trunk_pts[si + 1]], 0.13 - si * 0.035, bark_mat),
                           geom_name=f"spray_tree_trunk_{si}")
    cards = []
    sprays = 24 if height < 5.0 else 28
    spray_rects = TREE_SPRAY_RECTS.get(leaf_stem, [(0.0, 0.0, 1.0, 1.0)])
    for si in range(sprays):
        az = si / sprays * math.tau + float(rng.uniform(-0.22, 0.22))
        layer = si % 3
        radius = height * (0.18 + layer * 0.075) * float(rng.uniform(0.75, 1.08))
        center = top + np.array([
            math.cos(az) * radius,
            height * float(rng.uniform(-0.08, 0.18)) - layer * height * 0.045,
            math.sin(az) * radius,
        ])
        # Foliage-only atlas window.  Card width/height are intentionally unequal
        # because the source windows contain asymmetric branching sprays rather than
        # a leaf rosette.
        cw = height * float(rng.uniform(0.13, 0.19))
        ch = cw * float(rng.uniform(0.68, 0.88))
        rect = spray_rects[int(rng.integers(0, len(spray_rects)))]
        card = _curved_uv_card(cw, ch, leaf_mat, rect,
                               bend=float(rng.uniform(0.025, 0.065)), nx=4, ny=4)
        oriented = _orient_card(card, az + math.pi * 0.5 + float(rng.uniform(-0.45, 0.45)),
                                float(rng.uniform(0.18, 0.72)), float(rng.uniform(-0.30, 0.30)),
                                tuple(center - np.array([0.0, ch * 0.45, 0.0])))
        min_y = float(oriented.vertices[:, 1].min())
        if min_y < 0.0:
            oriented.apply_translation((0.0, -min_y + 0.002, 0.0))
        cards.append(oriented)
    scene.add_geometry(trimesh.util.concatenate(cards), geom_name="complete_branch_spray_photometric_cards")

    contact_mat = env7._pbr_material(_tex("eroded_contact_shadow_round13.png"), alpha_mode="BLEND", double_sided=True, roughness=1.0)
    contact = env7._quad_mesh(1.35, 1.20, contact_mat, horizontal=True)
    contact.apply_translation((0.0, 0.005, 0.0))
    scene.add_geometry(contact, geom_name="branch_spray_tree_contact")
    grass = env11._solid_grass_batch(seed + 40, [(0.18, 0.0, 0.10), (-0.20, 0.0, -0.06)], dry_fraction=0.42,
                                     radius=0.20, count_per_center=22)
    scene.add_geometry(grass, geom_name="branch_spray_tree_base_grass")

    row = env7._export_scene(scene, filename)
    row.update({
        "use": use,
        "license": f"Poly Haven {leaf_stem.replace('_leaves', '')} textures CC0; trunk/branches and arrangement are original procedural geometry",
        "integration_note": "midground/deep vegetation mass only; continuous Poly Haven fern/weed undergrowth is the close hero layer and scan palms should provide near silhouettes",
        "alpha_behavior": "alpha MASK foliage-only photometric branch-spray cards at 0.32 cutoff with embedded normals; opaque bark atlas patches are excluded",
    })
    return row


FERN_RECTS = [
    (0.088, 0.111, 0.235, 0.949),
    (0.312, 0.024, 0.456, 0.764),
    (0.508, 0.026, 0.659, 0.501),
    (0.512, 0.510, 0.629, 0.966),
    (0.714, 0.108, 0.837, 0.896),
]


def build_polyhaven_undergrowth(filename: str, seed: int) -> dict:
    """3.6m continuous fern/weed undergrowth mass using Poly Haven CC0 atlases."""
    rng = np.random.default_rng(seed)
    scene = trimesh.Scene()
    fern_mat = _poly_material("fern_02", cutoff=0.31, roughness=0.88, dusty_close_range=True)
    weed_mat = _poly_material("weed_plant_02", cutoff=0.34, roughness=0.87, dusty_close_range=True)
    width = 3.6
    fern_cards = []
    weed_cards = []

    # Layered fern fronds use exact disconnected atlas islands.  Cards overlap heavily
    # in depth and height to create a continuous mass rather than isolated crossed tufts.
    for layer, zoff, count in ((0, -0.36, 7), (1, 0.0, 8), (2, 0.36, 7)):
        spacing = width / count
        for i in range(count):
            rect = FERN_RECTS[int(rng.integers(0, len(FERN_RECTS)))]
            aspect = (rect[3] - rect[1]) / max(rect[2] - rect[0], 1e-5)
            fw = spacing * float(rng.uniform(0.90, 1.16))
            fh = min(1.02, fw * aspect * 0.54) * float(rng.uniform(0.78, 1.00))
            x = -width / 2 + spacing * (i + 0.5) + float(rng.uniform(-0.13, 0.13))
            card = _curved_uv_card(fw, fh, fern_mat, rect, bend=float(rng.uniform(0.025, 0.070)), nx=3, ny=5)
            yaw = float(rng.uniform(-0.55, 0.55)) + (math.pi * 0.5 if rng.random() < 0.18 else 0.0)
            pitch = float(rng.uniform(0.36, 0.82))
            roll = float(rng.uniform(-0.34, 0.34))
            oriented = _orient_card(card, yaw, pitch, roll,
                                    (x, 0.0, zoff + float(rng.uniform(-0.08, 0.08))))
            min_y = float(oriented.vertices[:, 1].min())
            if min_y < 0.0:
                oriented.apply_translation((0.0, -min_y + 0.002, 0.0))
            fern_cards.append(oriented)

    # Broadleaf weed cards fill the middle/lower visual gaps.  The whole weed atlas is
    # a real leaf arrangement; cropping halves/quadrants would slice leaves, so UVs use
    # the full island layout and cards are kept small/rotated.
    for i in range(18):
        x = float(rng.uniform(-1.65, 1.65))
        z = float(rng.uniform(-0.42, 0.42))
        ww = float(rng.uniform(0.58, 0.92))
        wh = ww * float(rng.uniform(0.68, 0.90))
        card = _curved_uv_card(ww, wh, weed_mat, (0.0, 0.0, 1.0, 1.0), bend=float(rng.uniform(0.015, 0.045)), nx=3, ny=4)
        oriented = _orient_card(card, float(rng.uniform(0, math.tau)), float(rng.uniform(0.18, 0.55)),
                                float(rng.uniform(-0.30, 0.30)), (x, 0.0, z))
        min_y = float(oriented.vertices[:, 1].min())
        if min_y < 0.0:
            oriented.apply_translation((0.0, -min_y + 0.002, 0.0))
        weed_cards.append(oriented)
    # Keep the two source atlases in separate geometries/materials.  Concatenating
    # unlike TextureVisuals would atlas-pack them and strip alphaMode/cutoff in export.
    scene.add_geometry(trimesh.util.concatenate(fern_cards), geom_name="polyhaven_photometric_fern_mass")
    scene.add_geometry(trimesh.util.concatenate(weed_cards), geom_name="polyhaven_photometric_weed_fill")

    # Opaque fine grass/blade core and eroded base contact hide every card bottom edge.
    centers = [(float(rng.uniform(-1.70, 1.70)), 0.01, float(rng.uniform(-0.47, 0.47))) for _i in range(16)]
    grass = env11._solid_grass_batch(seed + 150, centers, dry_fraction=0.34, radius=0.20, count_per_center=20)
    # The opaque blade core otherwise remains much brighter than the photometric
    # fronds at sunset.  Bake a matching dusty/olive reduction into its copied
    # embedded texture; the shared round-11 source PNG and other assets are untouched.
    grass_visual = getattr(grass, "visual", None)
    grass_material = getattr(grass_visual, "material", None) if grass_visual is not None else None
    grass_texture = getattr(grass_material, "baseColorTexture", None) if grass_material is not None else None
    if grass_texture is not None:
        garr = np.asarray(grass_texture.convert("RGB"), dtype=np.uint8).copy()
        grgb = garr.astype(np.float32) / 255.0
        glum = (grgb[:, :, 0] * 0.30 + grgb[:, :, 1] * 0.57 + grgb[:, :, 2] * 0.13)[:, :, None]
        gdust = (grgb * 0.52 + glum * 0.48) * np.array([0.76, 0.72, 0.55], dtype=np.float32)
        grass_material.baseColorTexture = Image.fromarray(np.clip(gdust * 255.0, 0, 255).astype(np.uint8), mode="RGB")
    scene.add_geometry(grass, geom_name="opaque_undergrowth_base_core")
    contact_mat = env7._pbr_material(_tex("eroded_contact_shadow_round13.png"), alpha_mode="BLEND", double_sided=True, roughness=1.0)
    contact = env7._quad_mesh(3.45, 1.25, contact_mat, horizontal=True)
    contact.apply_translation((0.0, 0.004, 0.0))
    scene.add_geometry(contact, geom_name="eroded_undergrowth_contact")

    row = env7._export_scene(scene, filename)
    row.update({
        "use": "continuous close/mid tropical fern/weed ecology belt for verge backs, palm bases, rock cutting toes and scan architecture ground lines",
        "license": "Poly Haven fern_02 and weed_plant_02 textures CC0; arrangement/geometry is original procedural",
        "integration_note": "chain A/B with 0.35-0.65m overlap and mirror/yaw jitter to form continuous masses; do not use single isolated clumps in hero view",
        "alpha_behavior": "alpha MASK photometric fronds/leaves with embedded normals; opaque geometric base core; BLEND only on the low contact receiver",
    })
    return row


# ---------------------------------------------------------------------------
# Physical streetfront depth and thicker service cables
# ---------------------------------------------------------------------------

def build_balcony_occluder() -> dict:
    """6.2m irregular upper veranda/balcony frontage occluder with plants and depth."""
    scene = trimesh.Scene()
    plaster = env7._pbr_material(_tex("round14_balcony_grime_paint.png"), roughness=0.88, metallic=0.0)
    plaster.normalTexture = _tex("round14_balcony_grime_paint_normal.png").convert("RGB")
    zinc = env7._pbr_material(_tex("weathered_zinc_round13.png"), double_sided=True, roughness=0.62, metallic=0.28)
    zinc.normalTexture = _tex("weathered_zinc_round13_normal.png").convert("RGB")
    dark = env7._pbr_material(env7._noise_texture(14500, (55, 49, 40), rust=True), roughness=0.78, metallic=0.18)
    wood = env7._pbr_material(env7._noise_texture(14501, (83, 55, 32), rust=False), roughness=0.83, metallic=0.0)
    plant_mat = env7._pbr_material(_tex("round14_hanging_plants.png"), alpha_mode="MASK", alpha_cutoff=0.28,
                                   double_sided=True, roughness=0.86, metallic=0.0)

    # Wall plane is positive Z; projection extends toward negative Z/road.  Unequal
    # columns/rails and a patched sloped zinc edge intentionally break rectangular rows.
    scene.add_geometry(env7._uv_box((6.15, 0.16, 0.88), (0.0, 2.58, -0.40), plaster), geom_name="weathered_balcony_slab")
    scene.add_geometry(env7._uv_box((6.22, 0.13, 0.10), (0.0, 2.48, -0.84), dark), geom_name="dark_slab_front_edge")
    roof = env10._corrugated_panel(6.30, 0.92, 3.34, 0.24, zinc)
    roof.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [0, 1, 0]))
    roof.apply_translation((0.0, 0.0, 0.03))
    scene.add_geometry(roof, geom_name="patched_sloped_zinc_roof_edge")
    scene.add_geometry(env7._uv_box((6.28, 0.095, 0.045), (0.0, 3.08, -0.91), dark), geom_name="rusted_roof_fascia")

    xs = (-2.88, -1.48, 0.10, 1.55, 2.82)
    for i, x in enumerate(xs):
        h = 2.55 + float(np.sin(i * 1.7)) * 0.035
        post = env7._uv_box((0.105, h, 0.105), (x, h / 2, -0.77 + (i % 2) * 0.018), wood if i in (1, 3) else dark)
        scene.add_geometry(post, geom_name=f"irregular_veranda_post_{i}")
        rail = env7._uv_box((0.075, 0.64, 0.055), (x + 0.04, 2.02, -0.83), dark)
        scene.add_geometry(rail, geom_name=f"balcony_rail_post_{i}")
    # Two rail heights, slightly imperfect rather than one clean procedural extrusion.
    for ri, y in enumerate((2.04, 2.31)):
        rail = env7._uv_box((5.90, 0.060, 0.048), (0.02, y, -0.84), dark)
        rail.apply_transform(trimesh.transformations.rotation_matrix(0.004 * (-1 if ri else 1), [0, 0, 1]))
        scene.add_geometry(rail, geom_name=f"continuous_balcony_rail_{ri}")

    # Hanging photometric-style procedural plants and small pots create human-scale
    # irregularity.  Cards are alpha MASK and overlap the rail physically.
    pot_mat = env7._pbr_material(env7._noise_texture(14502, (102, 58, 35), rust=False), roughness=0.90)
    for i, x in enumerate((-2.25, -0.92, 0.55, 1.92)):
        pot = trimesh.creation.cylinder(radius=0.12, height=0.17, sections=10)
        pot.apply_translation((x, 2.43, -0.88))
        pot.visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(pot.vertices), 2)), material=pot_mat)
        scene.add_geometry(pot, geom_name=f"weathered_hanging_pot_{i}")
        plant = _curved_uv_card(0.58, 0.72, plant_mat, (0.0, 0.0, 1.0, 1.0), bend=0.035, nx=3, ny=5)
        plant.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [1, 0, 0]))
        plant.apply_transform(trimesh.transformations.rotation_matrix(float(np.sin(i) * 0.22), [0, 1, 0]))
        plant.apply_translation((x, 2.34, -0.91))
        scene.add_geometry(plant, geom_name=f"trailing_balcony_plant_{i}")

    # Underside shade receiver remains warm-brown rather than black.
    under = env7._pbr_material(_tex("veranda_undercroft_round13.png"), double_sided=True, roughness=0.94, metallic=0.0)
    ceiling = env7._quad_mesh(6.05, 0.82, under, horizontal=True)
    ceiling.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [1, 0, 0]))
    ceiling.apply_translation((0.0, 2.49, -0.42))
    scene.add_geometry(ceiling, geom_name="warm_detailed_balcony_underside")

    row = env7._export_scene(scene, "streetfront_balcony_occluder_round14.glb")
    row.update({
        "use": "irregular physical upper/frontage occluder for scan-dominant street corridors; breaks clean rectangular facade/awning repetition",
        "orientation": "wall attachment plane is local +Z; balcony projects toward local -Z/road",
        "integration_note": "align once per scan bay or span two bays with small yaw/height variation; do not wallpaper every procedural building with the identical module",
    })
    return row


def build_thick_service_cable_span() -> dict:
    """7m sagging cable span with anti-aliasing-friendly physical radii and drops."""
    scene = trimesh.Scene()
    cable_mat = env7._pbr_material(env7._noise_texture(14520, (42, 43, 39)), roughness=0.72, metallic=0.16)
    ceramic = env7._pbr_material(env7._noise_texture(14521, (166, 153, 130)), roughness=0.82)
    boxmat = env7._pbr_material(env7._noise_texture(14522, (72, 79, 72), rust=True), roughness=0.74, metallic=0.25)
    parts = []
    for wi, (sag, zoff, ybase, radius) in enumerate(((0.30, 0.0, 5.32, 0.018), (0.44, 0.065, 5.19, 0.021), (0.25, -0.052, 5.48, 0.016))):
        samples = 30
        pts = []
        for i in range(samples + 1):
            t = i / samples
            pts.append(np.array([-3.5 + 7.0 * t, ybase - sag * math.sin(math.pi * t), zoff + math.sin(t * math.pi * 2 + wi) * 0.012]))
        parts.append(env7._tube(pts, radius, cable_mat))
    for x, z, top, bottom in ((2.72, 0.0, 5.25, 3.72), (3.04, 0.04, 5.39, 3.86), (-2.95, -0.02, 5.36, 4.35)):
        parts.append(env7._tube([np.array([x, top, z]), np.array([x + 0.04, bottom, z])], 0.016, cable_mat))
    junction = env7._uv_box((0.27, 0.36, 0.11), (3.08, 3.72, 0.03), boxmat)
    parts.append(junction)
    for x in (-3.47, 3.47):
        for z in (0.0, 0.065, -0.052):
            ins = trimesh.creation.cylinder(radius=0.040, height=0.085, sections=10)
            ins.apply_transform(trimesh.transformations.rotation_matrix(math.pi * 0.5, [1, 0, 0]))
            ins.apply_translation((x, 5.34, z))
            ins.visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(ins.vertices), 2)), material=ceramic)
            parts.append(ins)
    scene.add_geometry(trimesh.util.concatenate(parts), geom_name="thick_service_cable_span")
    row = env7._export_scene(scene, "service_cable_span_round14.glb")
    row.update({
        "use": "7m sagging service-cable bundle with drops/insulators; radii deliberately thickened to reduce thin-wire shimmer at 720p",
        "integration_note": "span across shopfronts/poles at 5.1-5.5m and never across the driving lane at low height; fade or omit distant repetitions rather than adding more sub-pixel wires",
    })
    return row


# ---------------------------------------------------------------------------
# Independent scan architecture material variation
# ---------------------------------------------------------------------------

def build_architecture_round14_variant(source_name: str, out_name: str, use: str,
                                       warmth: float, contrast: float) -> dict:
    """Independent scan architecture variation with disciplined clipping/cavity response.

    Geometry/accessors/tangents are preserved.  The correction starts from the original
    scan asset rather than stacking prior round-9/10 derivatives.
    """
    src = OUT / source_name
    if not src.exists():
        raise FileNotFoundError(f"missing scan architecture {src}")
    gltf, blob = env8.read_glb(src)
    replacements: dict[int, bytes] = {}
    diffuse_lum: np.ndarray | None = None
    diffuse_size = None
    for image in gltf.get("images", []):
        name = image.get("name")
        if name not in {"diffuse", "orm"}:
            continue
        view_index = int(image["bufferView"])
        view = gltf["bufferViews"][view_index]
        off = view.get("byteOffset", 0)
        decoded = Image.open(BytesIO(blob[off:off + int(view["byteLength"])])).convert("RGB")
        arr = np.asarray(decoded, dtype=np.float32)
        if name == "diffuse":
            diffuse_size = decoded.size
            lum = arr.mean(axis=2)
            diffuse_lum = lum.copy()
            # Stronger highlight knee than round 10 while retaining signage/plaster detail.
            hot = np.clip((lum - 160.0) / 92.0, 0.0, 1.0)
            arr *= (1.0 - hot * 0.34)[:, :, None]
            # Scan-family hue/value variation avoids clone rows without repainting.
            arr[:, :, 0] *= 1.0 + warmth * 0.030
            arr[:, :, 1] *= 1.0 + warmth * 0.008
            arr[:, :, 2] *= 1.0 - warmth * 0.022
            # Microcontrast from the scan itself, then restrained contrast.
            low = np.asarray(Image.fromarray(np.clip(lum, 0, 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(1.4)), dtype=np.float32)
            high = np.clip((lum - low) / 8.0, -0.45, 0.45)
            arr += high[:, :, None] * 3.2
            corrected = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
            corrected = ImageEnhance.Contrast(corrected).enhance(contrast)
            corrected = corrected.filter(ImageFilter.UnsharpMask(radius=0.9, percent=22, threshold=4))
            replacements[view_index] = _jpeg_bytes(corrected, quality=88)
        else:
            if diffuse_lum is not None and diffuse_size == decoded.size:
                lum8 = diffuse_lum.astype(np.uint8)
                low = np.asarray(Image.fromarray(lum8, mode="L").filter(ImageFilter.GaussianBlur(2.0)), dtype=np.float32)
                cavity = np.clip((low - diffuse_lum) * 0.30, 0.0, 24.0)
                arr[:, :, 0] = np.minimum(arr[:, :, 0], 255.0 - cavity)
            arr[:, :, 1] = np.maximum(arr[:, :, 1], 224.0)
            arr[:, :, 2] = np.minimum(arr[:, :, 2], 3.0)
            bio = BytesIO()
            Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB").save(bio, format="JPEG", quality=90, optimize=True)
            replacements[view_index] = bio.getvalue()
    gltf.setdefault("asset", {})["generator"] = "sri-lanka-driving-sim round-14 architecture scan variation"
    gltf["asset"]["extras"] = {
        "round14Derivative": "independent highlight-knee compression, scan microcontrast/cavity retention, roughness floor, subtle noncloning color-family variation",
        "sourceAsset": source_name,
        "sourceSha256": hashlib.sha256(src.read_bytes()).hexdigest(),
        "license": "CC0 1.0 / public domain (Mint.gg scan derivative)",
        "correctionStacking": "independent derivative from original scan; do not combine with round9/round10 corrected variants",
    }
    out = OUT / out_name
    env8.write_glb(out, gltf, env8.rebuild_buffer_with_replacements(gltf, blob, replacements))
    parsed = glb_json(out)
    if not parsed.get("images"):
        raise RuntimeError(f"{out_name}: embedded images lost")
    row = {
        "output": f"assets/models/environment/{out_name}",
        "source_asset": f"assets/models/environment/{source_name}",
        "use": use,
        "license": "CC0 1.0 / public domain (Mint.gg scan derivative)",
        "validation": {"images": len(parsed.get("images", [])), "geometry_preserved": True},
    }
    print(f"{out_name}: images={row['validation']['images']} size={out.stat().st_size/1024:.0f}KiB")
    return row


# ---------------------------------------------------------------------------
# Wrapper scenes / validation / manifest
# ---------------------------------------------------------------------------

def build_wrapper_scenes() -> list[dict]:
    rows = []
    rows.append(env11.write_wrapper_scene(
        "reference_road_edge_layer_round14.tscn",
        "reference-inspired road-level foreground layer: curved guardrail leading line, eroded shoulder, rocky embankment, scan palm and continuous photometric undergrowth",
        [
            ("CurvedGuardrail", "guardrail_curved_leading_line_round14.glb", 1.0, 0.0, 0.0, 0.0, 0.0),
            ("ShoulderApron", "shoulder_erosion_apron_round14_a.glb", 1.0, 0.0, 0.0, 0.0, 0.72),
            ("RockCutting", "rock_cutting_embankment_round14_a.glb", 1.0, 0.0, 0.0, 0.0, 1.86),
            ("UndergrowthA", "polyhaven_undergrowth_round14_a.glb", 1.0, 0.08, -2.7, 0.0, 1.18),
            ("UndergrowthB", "polyhaven_undergrowth_round14_b.glb", 1.0, -0.05, 1.5, 0.0, 1.22),
            ("ScanCoconut", "coconut_palm_realistic_a_round14_olive.glb", 0.92, 0.35, 2.75, 0.0, 3.85),
        ],
        "composition template only: integration should use continuous near/mid/far variants and must not leave blank asphalt in front of the guardrail/verge",
    ))
    rows.append(env11.write_wrapper_scene(
        "scan_streetfront_depth_round14.tscn",
        "scan-dominant street frontage with physical balcony depth, thick service cables, pressure contact and continuous vegetation at ground line",
        [
            ("CornerGroceryScan", "streetscape_corner_grocery_round14_varied.glb", 1.0, math.pi - 0.02, 0.0, 0.0, 0.15),
            ("BalconyOccluder", "streetfront_balcony_occluder_round14.glb", 1.0, 0.0, 0.0, 0.0, -1.78),
            ("ServiceCables", "service_cable_span_round14.glb", 1.0, 0.0, 0.0, 0.0, -1.92),
            ("ThresholdContact", "architecture_drip_contact_round14.glb", 1.0, 0.0, 0.0, 0.008, -2.10),
            ("Undergrowth", "polyhaven_undergrowth_round14_b.glb", 0.78, 0.1, -2.6, 0.0, -1.84),
        ],
        "photogrammetry carries the facade; physical occluders provide parallax and hide clean scan/procedural ground intersections",
    ))
    rows.append(env11.write_wrapper_scene(
        "railway_verge_depth_round14.tscn",
        "railway verge depth layer: oily trackbed grounding, eroded shoulder, rock/talus edge and continuous Poly Haven undergrowth",
        [
            ("TrackbedOil", "trackbed_oil_strip_round13.glb", 1.0, 0.0, 0.0, 0.0, 0.0),
            ("ShoulderErosion", "shoulder_erosion_apron_round14_b.glb", 0.82, 0.0, 0.0, 0.0, 1.02),
            ("RockEdge", "rock_cutting_embankment_round14_b.glb", 0.72, 0.0, -1.2, 0.0, 2.10),
            ("FernMassA", "polyhaven_undergrowth_round14_a.glb", 0.92, 0.2, -2.2, 0.0, 1.30),
            ("FernMassB", "polyhaven_undergrowth_round14_b.glb", 0.88, -0.12, 1.5, 0.0, 1.36),
        ],
        "intended to remove the empty railway verge/road read while remaining outside track/gauge clearance",
    ))
    return rows


def configure_round14_import_sidecars() -> None:
    for path in OUT.glob("*round14*.glb.import"):
        text = path.read_text(encoding="utf-8")
        updated = text.replace("meshes/generate_lods=true", "meshes/generate_lods=false")
        if updated != text:
            path.write_text(updated, encoding="utf-8")


def validate_round14_textures() -> list[dict]:
    names = [
        "round14_rock_cutting_albedo.png", "round14_rock_cutting_normal.png", "round14_rock_cutting_roughness.png",
        "round14_shoulder_erosion_albedo.png", "round14_shoulder_erosion_normal.png", "round14_shoulder_erosion_roughness.png",
        "round14_vehicle_tire_contact.png", "round14_pedestrian_foot_contact.png", "round14_train_bogie_contact.png",
        "round14_architecture_drip_contact.png", "round14_balcony_grime_paint.png", "round14_balcony_grime_paint_normal.png",
        "round14_hanging_plants.png", "round14_delineator_stripes.png",
    ]
    rows = []
    for name in names:
        path = WORLD_TEX / name
        if not path.exists():
            raise FileNotFoundError(f"round-14 texture missing: {path}")
        img = Image.open(path)
        arr = np.asarray(img.convert("RGBA"), dtype=np.uint8)
        rows.append({
            "output": f"assets/textures/world/{name}",
            "size": list(img.size),
            "alpha_mean": round(float(arr[:, :, 3].mean() / 255.0), 4),
            "license": "original procedural or ambientCG CC0 scan derivative",
        })
    return rows


def validate_polyhaven_inputs() -> list[dict]:
    rows = []
    for stem, url in (
        ("island_tree_01_leaves", "https://polyhaven.com/a/island_tree_01"),
        ("island_tree_02_leaves", "https://polyhaven.com/a/island_tree_02"),
        ("island_tree_03_leaves", "https://polyhaven.com/a/island_tree_03"),
        ("tree_small_02_leaves", "https://polyhaven.com/a/tree_small_02"),
        ("jacaranda_tree_leaves", "https://polyhaven.com/a/jacaranda_tree"),
        ("fern_02", "https://polyhaven.com/a/fern_02"),
        ("weed_plant_02", "https://polyhaven.com/a/weed_plant_02"),
    ):
        diff = POLYHAVEN / f"{stem}_diff_1k.png"
        alpha = POLYHAVEN / f"{stem}_alpha_1k.png"
        normal = POLYHAVEN / f"{stem}_nor_gl_1k.png"
        for path in (diff, alpha, normal):
            if not path.exists():
                raise FileNotFoundError(f"Poly Haven input missing: {path}")
        rows.append({
            "source": str(diff),
            "license": "CC0 1.0 / public domain (Poly Haven)",
            "asset_url": url,
            "embedded_in_round14_assets": True,
            "heavy_source_gltf_imported": False,
        })
    return rows


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    WORLD_TEX.mkdir(parents=True, exist_ok=True)
    texture_gen.generate_round14_environment_inputs(1024)

    entries: list[dict] = [
        build_scan_palm_round14_variant(
            "coconut_palm_realistic_a.glb", "coconut_palm_realistic_a_round14_olive.glb", "coconut", 9.3,
            "close/mid hero corridor coconut palm replacement with independent olive crown hierarchy", "close to mid hero corridors"),
        build_scan_palm_round14_variant(
            "coconut_palm_realistic_b.glb", "coconut_palm_realistic_b_round14_olive.glb", "coconut", 7.55,
            "shorter close/mid coconut palm variation for noncloned tropical corridors", "close to mid hero corridors"),
        build_scan_palm_round14_variant(
            "date_palm_realistic.glb", "date_palm_realistic_round14_olive.glb", "date", 6.15,
            "midground date palm species variation with nonuniform olive crown", "midground corridors"),
        build_scan_palm_round14_variant(
            "fan_palm_realistic.glb", "fan_palm_realistic_round14_olive.glb", "fan", 4.65,
            "low fan palm species variation for verge/midground layering", "close verge to midground"),
        build_scan_palm_round14_variant(
            "foxtail_palm_midground.glb", "foxtail_palm_midground_round14_olive.glb", "foxtail", 5.65,
            "midground foxtail palm variation for species rhythm behind hero coconuts", "midground/deep corridors"),
        build_rock_cutting("rock_cutting_embankment_round14_a.glb", 14410, mirror=False),
        build_rock_cutting("rock_cutting_embankment_round14_b.glb", 14411, mirror=True),
        build_shoulder_erosion_apron("shoulder_erosion_apron_round14_a.glb", 14430, flip=False),
        build_shoulder_erosion_apron("shoulder_erosion_apron_round14_b.glb", 14431, flip=True),
        build_curved_guardrail(),
        build_delineator_cluster(),
        build_polyhaven_island_tree("polyhaven_island_tree_round14_a.glb", 14450, height=6.2,
                                    leaf_stem="island_tree_01_leaves"),
        build_polyhaven_island_tree("polyhaven_island_tree_round14_b.glb", 14451, height=5.35,
                                    leaf_stem="island_tree_02_leaves"),
        build_polyhaven_island_tree("polyhaven_island_tree_round14_c.glb", 14452, height=5.75,
                                    leaf_stem="island_tree_03_leaves"),
        build_polyhaven_branch_spray_tree("polyhaven_tree_small_round14.glb", 14453,
                                          leaf_stem="tree_small_02_leaves", height=4.35,
                                          use="small/mid broadleaf tree for continuous tropical corridor infill using complete tree_small_02 photometric sprays"),
        build_polyhaven_branch_spray_tree("polyhaven_jacaranda_round14.glb", 14454,
                                          leaf_stem="jacaranda_tree_leaves", height=6.8,
                                          use="larger midground flowering-canopy silhouette variation using complete jacaranda photometric sprays"),
        build_polyhaven_undergrowth("polyhaven_undergrowth_round14_a.glb", 14470),
        build_polyhaven_undergrowth("polyhaven_undergrowth_round14_b.glb", 14471),
        build_balcony_occluder(),
        build_thick_service_cable_span(),
        build_architecture_round14_variant(
            "streetscape_corner_grocery_store.glb", "streetscape_corner_grocery_round14_varied.glb",
            "scan-dominant corner grocery facade variation for closest Pettah/Fort compositions", 0.7, 1.055),
        build_architecture_round14_variant(
            "streetscape_open_air_market.glb", "streetscape_open_market_round14_varied.glb",
            "scan-dominant open market variation for Pettah/Ja-Ela hero frontage", -0.35, 1.045),
        build_architecture_round14_variant(
            "streetscape_downtown_storefront_row.glb", "streetscape_downtown_row_round14_varied.glb",
            "scan-dominant storefront row variation reducing repeated clean scan rows", 0.25, 1.06),
    ]
    entries.extend(build_round14_contact_cards())
    wrappers = build_wrapper_scenes()
    configure_round14_import_sidecars()
    textures = validate_round14_textures()
    polyhaven = validate_polyhaven_inputs()

    manifest = {
        "generated_by": "tools/build_environment_round14_assets.py",
        "license_summary": "Round-14 assets are original procedural generation or derivatives of staged ambientCG/Mint.gg/Poly Haven CC0 inputs. Poly Haven photometric leaf/fern/weed atlases are embedded only in optimized authored low-poly vegetation; heavy source GLTFs are not imported. No reference-image pixels, copyrighted artwork, non-commercial assets or runtime albedo multipliers are used.",
        "round14_assets": entries,
        "round14_wrapper_scenes": wrappers,
        "texture_inputs": textures,
        "polyhaven_inputs": polyhaven,
        "integration_priorities": [
            "Use round14 scan palm variants as independent close/mid replacements while removing procedural fan/ribbon coconut palms from every camera-visible hero corridor; do not stack them with round8/10/11/12 variants.",
            "Use Poly Haven undergrowth belts continuously at palm bases, rock toes, scan architecture ground lines and rail/road verges; single isolated clumps will still read game-like.",
            "Use Poly Haven island trees sparingly for broadleaf species diversity behind/around scan palms; they are optimized authored canopy assets, not heavy source-tree imports.",
            "Use rock_cutting_embankment_round14 plus shoulder_erosion_apron_round14 and curved guardrail/delineator modules to create reference-like near/mid/far road-level depth without adding vehicles.",
            "Use pressure-shaped contact cards with millimetric offsets under bus/car/tuk-tuk tires, pedestrian feet, train bogies and architecture/stall bases; they are subtle local receivers, not broad blob shadows.",
            "Use streetfront balcony occluder, thick service cable span and round14 scan architecture variants to make photogrammetry dominant while occluding or retiring repetitive procedural rectangular rows.",
        ],
        "validation": {
            "grounding": "all procedural GLBs checked non-empty and min_y >= -0.015m by the shared exporter; scan derivative ground registration is validated separately",
            "alpha": "photometric foliage uses alpha MASK with real leaf/fern/weed islands and embedded normal textures; BLEND is restricted to low-alpha contact receivers",
            "embedded_pbr": "scan palms preserve original embedded PBR plus TANGENT attributes; generated rock/shoulder assets embed scan-derived albedo/normal information",
            "import_sidecars": "round14 GLB sidecars disable automatic LOD generation when present so authored close detail is not collapsed",
        },
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"manifest written: {MANIFEST} ({len(entries)} GLB/variant assets, {len(wrappers)} wrapper scenes)")


if __name__ == "__main__":
    main()
