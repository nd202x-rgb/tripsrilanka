#!/usr/bin/env python3
"""Round-12 environment asset preparation.

Strictly asset-only post-cap critic response.  This pass prepares independent
scan-palm material variants with nonuniform olive foliage, physically useful
road/rail/verge foreground detail, utility-pole leading lines, architecture depth
pieces, and smaller pressure-point contact occlusion for GL Compatibility.  It does
not touch world/gameplay integration and does not use any reference-image pixels or
copyrighted artwork.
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
import build_environment_round9_assets as env9  # noqa: E402
import build_environment_round10_assets as env10  # noqa: E402
import build_environment_round11_assets as env11  # noqa: E402
from build_tropical_environment_assets import glb_json  # noqa: E402

OUT = REPO_ROOT / "assets" / "models" / "environment"
WORLD_TEX = REPO_ROOT / "assets" / "textures" / "world"
MANIFEST = OUT / "environment_round12_asset_manifest.json"


def _tex(name: str) -> Image.Image:
    return env7._load_rgba(name)


def _jpeg_bytes(img: Image.Image, quality: int = 88) -> bytes:
    bio = BytesIO()
    img.convert("RGB").save(bio, format="JPEG", quality=quality, optimize=True, subsampling=1)
    return bio.getvalue()


def _rect_noise(width: int, height: int, seed: int) -> np.ndarray:
    """Rectangular tileable noise, evaluated at 512px then smoothly resampled."""
    base = texture_gen.tileable_fbm(512, [(4, 0.48), (17, 0.34), (61, 0.18)], seed=seed)
    img = Image.fromarray((base * 255).astype(np.uint8), mode="L").resize((width, height), Image.Resampling.BILINEAR)
    return np.asarray(img, dtype=np.float32) / 255.0


# ---------------------------------------------------------------------------
# Independent round-12 scan-palm material variants
# ---------------------------------------------------------------------------

def _round12_leaf_grade(img: Image.Image, *, family: str, trunk_uv_mask: np.ndarray,
                        strict_trunk_uv_mask: np.ndarray) -> Image.Image:
    """Break the remaining uniform-olive scan foliage appearance without cards.

    Round-11 already solved the worst black backlighting and incorrect pale trunks.
    Round-12 starts from that independent original-scan grade, then adds restrained
    multi-scale hue/value variation constrained to green foliage texels.  In the UV
    atlas this variation lands differently on separate leaflets rather than forming a
    visible printed pattern at tree scale.  Trunk pixels remain protected by hue and
    the strict geometry-derived remap inside the round-11 grade.
    """
    corrected = env11._round11_leaf_grade(
        img, family=family, trunk_uv_mask=trunk_uv_mask, strict_trunk_uv_mask=strict_trunk_uv_mask
    )
    hsv = np.asarray(corrected.convert("HSV"), dtype=np.float32)
    hh, ss, vv = np.moveaxis(hsv, -1, 0)
    h, w = vv.shape
    leaf = ((hh >= 31.0) & (hh <= 118.0) & (ss > 20.0)).astype(np.float32)
    weight = leaf * np.clip((ss - 20.0) / 94.0, 0.0, 1.0)

    coarse = _rect_noise(w, h, 12101 + len(family))
    meso = _rect_noise(w, h, 12131 + len(family) * 7)
    # Species-specific amplitude.  Coconut fronds benefit from visible olive/yellow
    # separation; fan/foxtail scans need less hue movement because their leaf shape
    # already carries more silhouette complexity.
    hue_amp = {"coconut": 6.2, "date": 5.0, "fan": 3.4, "foxtail": 3.0}.get(family, 4.0)
    val_amp = {"coconut": 9.5, "date": 8.0, "fan": 6.0, "foxtail": 5.5}.get(family, 7.0)
    hh += (coarse - 0.5) * hue_amp * weight
    ss *= 1.0 + (meso - 0.5) * 0.16 * weight
    vv += (meso - 0.5) * val_amp * weight
    # Slight value compression in the most lime-like pixels keeps variation olive and
    # translucent rather than fluorescent under the warm low sun.
    lime = np.clip((hh - 48.0) / 35.0, 0.0, 1.0) * np.clip((100.0 - hh) / 45.0, 0.0, 1.0) * weight
    vv *= 1.0 - lime * 0.035
    rgb = np.asarray(Image.fromarray(
        np.stack([np.clip(hh, 0, 255), np.clip(ss, 0, 255), np.clip(vv, 0, 255)], axis=-1).astype(np.uint8),
        mode="HSV",
    ).convert("RGB"), dtype=np.float32)

    # Reinstate scan-derived vein/fiber high frequency after color operations.  This
    # is zero-mean local detail from the corrected scan itself, not synthetic speckle.
    lum = rgb.mean(axis=2)
    low = np.asarray(Image.fromarray(np.clip(lum, 0, 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(1.0)), dtype=np.float32)
    high = np.clip((lum - low) / 9.0, -0.32, 0.36)
    rgb += high[:, :, None] * np.array([3.0, 4.2, 1.3], dtype=np.float32)[None, None, :] * weight[:, :, None]
    out = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB")
    return ImageEnhance.Contrast(out).enhance(1.012).filter(ImageFilter.UnsharpMask(radius=0.55, percent=13, threshold=4))


def build_scan_palm_round12_variant(source_name: str, out_name: str, family: str,
                                    crown_center_y: float, use: str, recommended_range: str) -> dict:
    """Write an original-scan-derived round-12 palm variant, preserving tangents."""
    src = OUT / source_name
    if not src.exists():
        raise FileNotFoundError(f"missing original realistic scan palm {src}")
    gltf, blob = env8.read_glb(src)
    replacements: dict[int, bytes] = {}
    original_diffuse: Image.Image | None = None
    for image in gltf.get("images", []):
        if image.get("name") != "diffuse":
            continue
        view_index = int(image["bufferView"])
        view = gltf["bufferViews"][view_index]
        off = int(view.get("byteOffset", 0))
        original_diffuse = Image.open(BytesIO(blob[off:off + int(view["byteLength"])])).convert("RGB")
    if original_diffuse is None:
        raise RuntimeError(f"{source_name}: diffuse payload missing")
    trunk_uv_mask = env10._scan_trunk_uv_mask(src, original_diffuse.size)
    strict_trunk_uv_mask = env11._strict_scan_trunk_uv_mask(src, original_diffuse.size)
    if float(trunk_uv_mask.mean()) < 0.00002 or float(strict_trunk_uv_mask.mean()) < 0.00001:
        raise RuntimeError(f"{source_name}: geometric trunk UV mask is empty")

    for image in gltf.get("images", []):
        name = image.get("name")
        if name not in {"diffuse", "normal", "orm"}:
            continue
        view_index = int(image["bufferView"])
        view = gltf["bufferViews"][view_index]
        off = int(view.get("byteOffset", 0))
        decoded = Image.open(BytesIO(blob[off:off + int(view["byteLength"])])).convert("RGB")
        if name == "diffuse":
            processed = _round12_leaf_grade(
                decoded, family=family, trunk_uv_mask=trunk_uv_mask, strict_trunk_uv_mask=strict_trunk_uv_mask
            )
        elif name == "normal":
            processed = env11._round11_scan_normal_grade(decoded, strict_trunk_uv_mask)
        else:
            processed = env10._round10_foliage_orm(decoded, original_diffuse)
        replacements[view_index] = _jpeg_bytes(processed, quality=88 if name == "diffuse" else 90)

    scatter = [0.007, 0.011, 0.0035] if family == "coconut" else [0.0055, 0.0085, 0.003]
    for material in gltf.get("materials", []):
        material["doubleSided"] = True
        # Lower than round 11 so the thin leaves do not look uniformly self-lit/flat;
        # the albedo shadow lift remains baked in and scan normals still shape light.
        material["emissiveFactor"] = scatter

    gltf.setdefault("asset", {})["generator"] = "sri-lanka-driving-sim round-12 scan palm material variant"
    gltf["asset"]["extras"] = {
        "round12Derivative": "nonuniform olive foliage hue/value breakup over round11 shadow/translucency and strict trunk correction, scan vein preservation, ORM cavity/roughness floor, reduced anti-silhouette scatter, doubleSided",
        "sourceAsset": source_name,
        "sourceSha256": hashlib.sha256(src.read_bytes()).hexdigest(),
        "correctionStacking": "independent derivative from original scan; never combine with round8/round10/round11 variants or runtime albedo multipliers",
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
# Road/rail/foreground physical detail
# ---------------------------------------------------------------------------

def build_asphalt_repair_overlay(filename: str, seed: int, *, flip: bool = False) -> dict:
    """4m hero asphalt overlay with cracks, tar seams, patch scars and small debris."""
    scene = trimesh.Scene()
    mat = env7._pbr_material(_tex("asphalt_patchwork_round12_decal.png"), alpha_mode="BLEND",
                             double_sided=True, roughness=1.0, metallic=0.0)
    card = env7._quad_mesh(4.0, 3.6, mat, horizontal=True)
    if flip:
        uv = np.asarray(card.visual.uv).copy()
        uv[:, 0] = 1.0 - uv[:, 0]
        card.visual.uv = uv
        card.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [0, 1, 0]))
    card.apply_translation((0.0, 0.006, 0.0))
    scene.add_geometry(card, geom_name="feathered_crack_tar_patch_repair_receiver")

    # Tiny grounded rubber/mineral debris supplies actual close-range silhouette where
    # the reference road has tactile roughness.  It remains sparse enough not to look
    # like gravel scattered across the lane.
    rng = np.random.default_rng(seed)
    rubber_mat = env7._pbr_material(env7._noise_texture(seed + 1, (25, 24, 22)), roughness=0.98, metallic=0.0)
    mineral_mat = env7._pbr_material(env7._noise_texture(seed + 2, (91, 82, 67)), roughness=0.96, metallic=0.0)
    debris = []
    for i in range(22):
        x = float(rng.uniform(-1.92, 1.92))
        z = float(rng.uniform(-1.70, 1.70))
        sc = float(rng.uniform(0.008, 0.026))
        mat_i = rubber_mat if rng.random() < 0.48 else mineral_mat
        # Use angular low-poly fragments rather than 320-face smoothed icospheres:
        # these are millimetric/centimetric debris, so silhouette breakup matters more
        # than smooth curvature and the module may be repeated along hero corridors.
        debris.append(env10._angular_ballast_rock(seed + 20 + i, (sc * 1.8, sc * 0.48, sc), (x, 0.002, z), mat_i))
    scene.add_geometry(trimesh.util.concatenate(debris), geom_name="sparse_tire_rubber_and_mineral_debris")
    row = env7._export_scene(scene, filename)
    row.update({
        "use": "close hero asphalt crack/patch/tar repair overlay plus tactile debris; local X follows road direction",
        "integration_note": "float 4-8mm above asphalt and use only in selected foreground/midground modules; alternate A/B and small yaw offsets to avoid a printed repeat",
        "alpha_behavior": "feathered BLEND crack/patch receiver over opaque asphalt; debris is opaque geometry",
    })
    return row


def _verge_relief_mesh(width: float, depth: float, material, seed: int) -> trimesh.Trimesh:
    rng = np.random.default_rng(seed)
    nx, nz = 18, 9
    verts, uvs, faces = [], [], []
    for iz in range(nz + 1):
        z = -depth / 2 + depth * iz / nz
        for ix in range(nx + 1):
            x = -width / 2 + width * ix / nx
            # Gentle outer rise and small irregular clod relief; no sharp procedural ridges.
            cross = (z + depth / 2) / depth
            bump = math.sin(ix * 1.37 + iz * 0.71 + seed) * 0.005 + math.sin(ix * 0.43 - iz * 1.19) * 0.004
            y = 0.006 + cross * 0.035 + bump + float(rng.uniform(-0.0025, 0.0025))
            verts.append([x, y, z])
            uvs.append([ix / nx * 1.85, iz / nz])
    rowlen = nx + 1
    for iz in range(nz):
        for ix in range(nx):
            a = iz * rowlen + ix
            # Upward-facing winding: cross(+Z tangent, +X/Z diagonal) yields +Y in
            # Godot/trimesh right-handed coordinates.  The reverse order would make
            # the receiving surface shade like a dark underside even when double-sided.
            faces.extend([[a, a + rowlen, a + rowlen + 1], [a, a + rowlen + 1, a + 1]])
    mesh = trimesh.Trimesh(vertices=np.asarray(verts), faces=np.asarray(faces), process=False)
    mesh.visual = trimesh.visual.TextureVisuals(uv=np.asarray(uvs), material=material)
    return mesh


def build_rail_verge_macro_mat(filename: str, seed: int, *, flip: bool = False) -> dict:
    """4m railway verge strip: angular ballast shoulder, transition soil, opaque weeds,
    leaf litter, stones and exposed roots.  Designed to replace flat verge/card rows.
    """
    rng = np.random.default_rng(seed)
    scene = trimesh.Scene()
    base_mat = env7._pbr_material(_tex("rail_verge_transition_round12.png"), alpha_mode="BLEND",
                                  double_sided=True, roughness=0.98, metallic=0.0)
    base = _verge_relief_mesh(4.0, 2.05, base_mat, seed + 1)
    if flip:
        uv = np.asarray(base.visual.uv).copy()
        uv[:, 0] = 1.0 - uv[:, 0]
        base.visual.uv = uv
    scene.add_geometry(base, geom_name="continuous_rail_verge_crossfall_skin")

    # Angular ballast stones concentrate on the rail-side half (local -Z), while the
    # outer verge transitions into soil/roots/weeds rather than a flat concrete edge.
    stone_mats = [
        env7._pbr_material(_tex("rail_ballast_close_round12_albedo.png"), roughness=0.98, metallic=0.0),
        env7._pbr_material(env7._noise_texture(seed + 5, (74, 70, 62)), roughness=0.98, metallic=0.0),
        env7._pbr_material(env7._noise_texture(seed + 6, (52, 50, 45)), roughness=0.99, metallic=0.0),
    ]
    stones = []
    for i in range(128):
        zbias = float(rng.normal(-0.56, 0.26))
        z = float(np.clip(zbias, -0.96, 0.18))
        x = float(rng.uniform(-1.95, 1.95))
        size = float(rng.uniform(0.011, 0.036))
        mat = stone_mats[int(rng.integers(0, len(stone_mats)))]
        stones.append(env10._angular_ballast_rock(
            seed + 40 + i,
            (size * float(rng.uniform(1.2, 1.9)), size * float(rng.uniform(0.45, 0.72)), size * float(rng.uniform(0.85, 1.3))),
            (x, -0.006, z), mat,
        ))
    scene.add_geometry(trimesh.util.concatenate(stones), geom_name="embedded_angular_ballast_shoulder")

    centers = []
    for i in range(10):
        centers.append((float(rng.uniform(-1.80, 1.80)), 0.032, float(rng.uniform(0.18, 0.90))))
    grass = env11._solid_grass_batch(seed + 80, centers, dry_fraction=0.52, radius=0.22, count_per_center=27)
    scene.add_geometry(grass, geom_name="opaque_outer_verge_weed_blades")

    root_mat = env7._pbr_material(_tex("root_bark_round11.png"), roughness=0.93, metallic=0.0)
    for ri in range(4):
        sx = float(rng.uniform(-1.65, 1.65))
        sz = float(rng.uniform(0.20, 0.82))
        ang = float(rng.uniform(-0.45, 0.45)) + (math.pi if rng.random() < 0.5 else 0.0)
        pts = [
            np.array([sx, 0.055, sz]),
            np.array([sx + math.cos(ang) * 0.32, 0.072, sz + math.sin(ang) * 0.32]),
            np.array([sx + math.cos(ang + 0.22) * 0.72, 0.026, sz + math.sin(ang + 0.22) * 0.72]),
        ]
        scene.add_geometry(env7._tube(pts, float(rng.uniform(0.012, 0.024)), root_mat), geom_name=f"embedded_verge_root_{ri}")

    litter_mat = env7._pbr_material(_tex("wet_coconut_litter_round12.png"), alpha_mode="MASK", alpha_cutoff=0.15,
                                    double_sided=True, roughness=0.97, metallic=0.0)
    for li in range(5):
        litter = env7._irregular_patch(float(rng.uniform(0.24, 0.48)), float(rng.uniform(0.14, 0.30)), litter_mat,
                                       seed + 120 + li, segments=20)
        litter.apply_transform(trimesh.transformations.rotation_matrix(float(rng.uniform(0, math.tau)), [0, 1, 0]))
        litter.apply_translation((float(rng.uniform(-1.72, 1.72)), 0.045 + li * 0.0008, float(rng.uniform(-0.05, 0.86))))
        scene.add_geometry(litter, geom_name=f"small_coconut_leaf_litter_{li}")

    row = env7._export_scene(scene, filename)
    row.update({
        "use": "4m close railway verge strip with angular ballast shoulder, transition soil, opaque weeds, roots and coconut litter",
        "orientation": "local X follows rail; local -Z is ballast/rail side and +Z is outer vegetated verge",
        "integration_note": "use A/B variants end-to-end only at crossing/hero distances; overlap or mirror irregularly so grass does not repeat as isolated spiky clumps",
        "alpha_behavior": "weeds are opaque tapered geometry; alpha MASK is limited to small litter fragments",
    })
    return row


def _tapered_concrete_pole(height: float, material) -> trimesh.Trimesh:
    sides = 12
    rings = 7
    verts, uvs, faces = [], [], []
    for ri in range(rings + 1):
        t = ri / rings
        y = height * t
        radius = 0.145 * (1.0 - t) + 0.082 * t
        for si in range(sides):
            a = math.tau * si / sides
            verts.append([math.cos(a) * radius, y, math.sin(a) * radius])
            uvs.append([si / sides, t * 5.0])
    for ri in range(rings):
        for si in range(sides):
            a = ri * sides + si
            b = ri * sides + (si + 1) % sides
            c = (ri + 1) * sides + (si + 1) % sides
            d = (ri + 1) * sides + si
            # Outward-facing cylindrical winding.  At angle zero the positive-Z
            # angular direction crossed into the rising edge otherwise points inward;
            # reverse it so warm sky/key light shapes the concrete rather than
            # rendering the pole as a dark inside-out silhouette.
            faces.extend([[a, c, b], [a, d, c]])
    # Cap top and bottom.
    bottom_center = len(verts); verts.append([0, 0, 0]); uvs.append([0.5, 0])
    top_center = len(verts); verts.append([0, height, 0]); uvs.append([0.5, 1])
    for si in range(sides):
        faces.append([bottom_center, si, (si + 1) % sides])
        a = rings * sides + si; b = rings * sides + (si + 1) % sides
        faces.append([top_center, b, a])
    mesh = trimesh.Trimesh(vertices=np.asarray(verts), faces=np.asarray(faces), process=False)
    mesh.visual = trimesh.visual.TextureVisuals(uv=np.asarray(uvs), material=material)
    return mesh


def build_utility_pole_wire_round12() -> dict:
    """Concrete roadside utility pole with crossarms, insulators and sagging wires."""
    scene = trimesh.Scene()
    concrete = env7._pbr_material(_tex("utility_concrete_round12.png"), roughness=0.91, metallic=0.0)
    dark = env7._pbr_material(env7._noise_texture(12210, (29, 30, 28)), roughness=0.72, metallic=0.18)
    ceramic = env7._pbr_material(None, roughness=0.38, metallic=0.0, base_color=(174, 164, 139, 255))
    pole = _tapered_concrete_pole(7.35, concrete)
    scene.add_geometry(pole, geom_name="tapered_weathered_concrete_utility_pole")

    # Steel crossarms and ceramic pin insulators.  Local X is the road/wire direction;
    # crossarms extend across Z.
    for ai, (y, length) in enumerate(((6.34, 1.22), (7.02, 1.48))):
        arm = env7._uv_box((0.105, 0.115, length), (0.0, y, 0.0), dark)
        scene.add_geometry(arm, geom_name=f"steel_crossarm_{ai}")
        for zi in (-length * 0.40, 0.0, length * 0.40) if ai else (-length * 0.40, length * 0.40):
            ins = env10._cylinder_between(np.array([0.0, y + 0.045, zi]), np.array([0.0, y + 0.135, zi]), 0.031, ceramic, sections=10)
            scene.add_geometry(ins, geom_name=f"ceramic_insulator_{ai}_{zi:+.2f}")
            # Sagging spans are physical catenary-like tubes rather than floating straight lines.
            pts = []
            for k in range(13):
                t = k / 12.0
                x = -4.1 + 8.2 * t
                sag = math.sin(math.pi * t) * (0.19 if ai else 0.15)
                pts.append(np.array([x, y + 0.13 - sag, zi]))
            scene.add_geometry(env7._tube(pts, 0.0075 if zi else 0.0065, dark), geom_name=f"sagging_service_wire_{ai}_{zi:+.2f}")

    # Pole base weeds, small laterite clods and a restrained dark contact receiver make
    # the vertical occluder physically grounded in close compositions.
    grass = env11._solid_grass_batch(12230, [(0.10, 0.0, 0.10), (-0.12, 0.0, -0.03)], dry_fraction=0.55,
                                     radius=0.20, count_per_center=25)
    scene.add_geometry(grass, geom_name="pole_base_opaque_weeds")
    grime_mat = env7._pbr_material(_tex("curb_grime_feather_round11.png"), alpha_mode="BLEND", double_sided=True, roughness=1.0)
    grime = env7._quad_mesh(0.9, 0.9, grime_mat, horizontal=True)
    grime.apply_translation((0.0, 0.006, 0.0))
    scene.add_geometry(grime, geom_name="broken_pole_base_contact_receiver")
    row = env7._export_scene(scene, "utility_pole_wire_round12.glb")
    row.update({
        "use": "roadside vertical/horizontal leading-line occluder and Sri Lankan street infrastructure detail",
        "dimensions_nominal": "7.35m concrete utility pole with 8.2m wire span for chaining between poles",
        "integration_note": "place outside collision paths; chain modules end-to-end with modest yaw/height jitter and use sparingly in foreground/midground compositions",
    })
    return row


def build_architecture_depth_detail_round12() -> dict:
    """4m scan-facade overlay: narrow open shutter leaves, gutter/downpipe, service
    wires, junction hardware and edge grime.  It is dressing for photogrammetry,
    not a replacement procedural building mass and must never cover a scan opening.
    """
    scene = trimesh.Scene()
    # Lift the round-10 corrugated metal into exposure-safe painted/galvanized
    # shutter metal.  The unmodified source is useful for rusty awning undersides but
    # reads almost black when used on vertical shutter slats in GL Compatibility.
    shutter_tex = ImageEnhance.Brightness(_tex("corrugated_awning_metal_round10.png").convert("RGB")).enhance(1.52)
    shutter_tex = ImageEnhance.Contrast(shutter_tex).enhance(0.91).convert("RGBA")
    galvanized = env7._pbr_material(shutter_tex, roughness=0.56, metallic=0.26, double_sided=True)
    dark = env7._pbr_material(env7._noise_texture(12300, (45, 47, 44)), roughness=0.78, metallic=0.22)
    plastic = env7._pbr_material(env7._noise_texture(12301, (32, 35, 32)), roughness=0.86, metallic=0.0)

    # Narrow side-hinged shutter leaves create depth at the edges of an opening
    # without covering the scan storefront itself.  The earlier full-width roller
    # curtain approach read as two large dark procedural rectangles in GL probes,
    # directly undermining the scan-dominant requirement.  These leaves are only
    # 0.38m wide and angled outward, so photogrammetry remains the visible subject.
    def _rotated_about_center(mesh: trimesh.Trimesh, center: tuple[float, float, float], yaw: float) -> trimesh.Trimesh:
        c = np.array(center, dtype=np.float64)
        mesh.apply_translation(-c)
        mesh.apply_transform(trimesh.transformations.rotation_matrix(yaw, [0, 1, 0]))
        mesh.apply_translation(c)
        return mesh

    for side, cx, yaw in (("left", -0.90, -0.34), ("right", 1.26, 0.31)):
        for i in range(17):
            y = 0.47 + i * 0.078
            center = (cx + math.sin(i * 1.91) * 0.004, y, 0.008)
            slat = env7._uv_box((0.38, 0.052, 0.032), center, galvanized)
            scene.add_geometry(_rotated_about_center(slat, center, yaw), geom_name=f"{side}_open_shutter_leaf_slat_{i:02d}")
        # Thin outer hinge stile and a small bottom shoe make the leaf read as
        # hardware rather than as a painted facade stripe.
        stile_center = (cx - (0.19 if side == "left" else -0.19), 1.08, 0.012)
        stile = env7._uv_box((0.045, 1.42, 0.052), stile_center, dark)
        scene.add_geometry(_rotated_about_center(stile, stile_center, yaw), geom_name=f"{side}_shutter_hinge_stile")
    for x in (-1.14, 1.50):
        scene.add_geometry(env7._uv_box((0.070, 1.62, 0.055), (x, 1.12, -0.002), dark), geom_name=f"opening_side_guide_{x:+.2f}")

    # Continuous gutter and downpipe.  Cylinders have real silhouette unlike flat
    # painted scan streaks and help sell scan scale at the street edge.
    scene.add_geometry(env7._tube([np.array([-2.0, 2.72, -0.02]), np.array([2.0, 2.72, -0.02])], 0.035, galvanized), geom_name="half_round_roof_gutter")
    scene.add_geometry(env7._tube([np.array([-1.72, 2.70, -0.02]), np.array([-1.72, 0.10, -0.02])], 0.027, galvanized), geom_name="vertical_rain_downpipe")
    for y in (0.55, 1.35, 2.15):
        scene.add_geometry(env7._uv_box((0.11, 0.025, 0.055), (-1.72, y, -0.018), dark), geom_name=f"downpipe_bracket_{y:.2f}")

    # Service/junction box, conduit and several small sagging facade wires.
    scene.add_geometry(env7._uv_box((0.24, 0.32, 0.095), (1.62, 1.86, -0.035), plastic), geom_name="electrical_junction_box")
    scene.add_geometry(env7._tube([np.array([1.62, 1.70, -0.03]), np.array([1.62, 0.72, -0.03])], 0.012, plastic), geom_name="junction_box_conduit")
    for wi, y0 in enumerate((2.34, 2.48, 2.58)):
        pts = []
        for k in range(11):
            t = k / 10.0
            pts.append(np.array([-2.0 + 4.0 * t, y0 - math.sin(math.pi * t) * (0.035 + wi * 0.018), -0.055 - wi * 0.008]))
        scene.add_geometry(env7._tube(pts, 0.0028, dark), geom_name=f"irregular_facade_service_wire_{wi}")

    grime_mat = env7._pbr_material(_tex("facade_edge_grime_round12.png"), alpha_mode="BLEND", double_sided=True, roughness=1.0)
    grime = env7._vertical_card(4.0, 2.55, 0.0, (0.0, 0.0, -0.085), grime_mat)
    scene.add_geometry(grime, geom_name="streaked_threshold_and_shutter_edge_grime")
    row = env7._export_scene(scene, "architecture_depth_detail_round12.glb")
    row.update({
        "use": "physical street-level depth/grime overlay for scan-dominant storefront, market and station facades",
        "orientation": "local X follows facade; detail faces local -Z; narrow open shutter leaves occupy only the sides around x=-1.1..1.5 and y=0.43..1.9",
        "integration_note": "use at most once per close scan composition and align gutters/wires/grime to real scan features; never tile uniformly across every bay, never cover scan openings, and do not use it to resurrect flat procedural shop rows",
    })
    return row


def build_coconut_litter_cluster_round12() -> dict:
    """Small irregular dry/wet coconut leaflet litter for palm bases and verge edges."""
    scene = trimesh.Scene()
    mat = env7._pbr_material(_tex("wet_coconut_litter_round12.png"), alpha_mode="MASK", alpha_cutoff=0.14,
                             double_sided=True, roughness=0.97, metallic=0.0)
    rng = np.random.default_rng(12400)
    for i in range(8):
        patch = env7._irregular_patch(float(rng.uniform(0.25, 0.48)), float(rng.uniform(0.16, 0.34)), mat, 12410 + i, segments=22)
        patch.apply_transform(trimesh.transformations.rotation_matrix(float(rng.uniform(0, math.tau)), [0, 1, 0]))
        patch.apply_translation((float(rng.uniform(-0.82, 0.82)), 0.012 + i * 0.0007, float(rng.uniform(-0.72, 0.72))))
        scene.add_geometry(patch, geom_name=f"coconut_leaflet_litter_patch_{i}")
    row = env7._export_scene(scene, "coconut_litter_cluster_round12.glb")
    row.update({
        "use": "small-scale organic leaf litter at scan palm bases, railway verges and foreground road edges",
        "alpha_behavior": "alpha MASK only on small leaf pieces; no broad fan/ribbon foliage construction",
    })
    return row


def build_round12_contact_cards() -> list[dict]:
    specs = [
        ("tire_pressure_contact_card_round12.glb", 2.85, 1.48, "tire_pressure_contact_round12.png",
         "separated tire-pressure contact occlusion for cars/buses/tuk-tuks in GL Compatibility",
         "dominant alpha is restricted to four pressure patches; there is intentionally almost no broad body-sized rectangle"),
        ("pedestrian_pressure_contact_card_round12.glb", 0.64, 0.64, "pedestrian_pressure_contact_round12.png",
         "heel/forefoot pressure contact occlusion for waiting and alighting passengers",
         "separate heel/forefoot pads avoid doll-like floating feet without painting a large dark disk"),
        ("stall_point_contact_card_round12.glb", 1.38, 1.16, "stall_point_contact_round12.png",
         "small multi-point contact occlusion for tea stalls, carts, market furniture and vendor equipment",
         "multiple leg/counter pressure points ground street clutter while preserving surrounding asphalt grain"),
        ("train_rail_pressure_contact_card_round12.glb", 4.25, 1.05, "train_rail_pressure_contact_round12.png",
         "localized wheel/rail pressure and oily contact occlusion for locomotive/passenger-car bogies",
         "continuous rail-seat alpha is very weak; discrete wheel contact patches dominate instead of a black strip"),
        ("architecture_base_contact_card_round12.glb", 4.0, 0.72, "architecture_base_contact_round12.png",
         "irregular foundation/threshold contact grime for scanned storefronts, stalls and station architecture",
         "uneven receiver-grain alpha breaks the hard scan/ground intersection without hiding facade texture"),
    ]
    rows = []
    for filename, width, depth, texture, use, note in specs:
        row = env7._ground_card(filename, width, depth, texture, use)
        row["round12_note"] = note
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Wrapper scenes for integration (no duplicated scan payloads)
# ---------------------------------------------------------------------------

def build_wrapper_scenes() -> list[dict]:
    rows = []
    rows.append(env11.write_wrapper_scene(
        "hero_scan_palm_ecology_round12.tscn",
        "close hero palm replacement composition: round12 scan coconut, sparse solid crown reinforcement, dense opaque undergrowth, litter and grounding",
        [
            ("Round12ScanCoconut", "coconut_palm_realistic_a_round12_varied.glb", 1.0, 0.0, 0.0, 0.0, 0.0),
            ("SparseCrownReinforcement", "scan_palm_crown_reinforcement_round12_a.glb", 0.88, 0.40, 0.0, 8.58, 0.0),
            ("PalmBaseContact", "palm_base_contact_card_round10.glb", 1.0, 0.2, 0.0, 0.006, 0.0),
            ("CoconutLitter", "coconut_litter_cluster_round12.glb", 1.0, -0.25, 0.03, 0.012, -0.01),
            ("VergeMat", "verge_foreground_mat_round11_a.glb", 0.82, 0.72, 1.22, 0.0, -0.48),
            ("BananaUndergrowth", "banana_plant_round9_matte.glb", 0.78, -0.55, -1.10, 0.0, 0.64),
            ("FernAccent", "bracken_fern.glb", 0.58, 0.85, -0.78, 0.0, -0.82),
            ("RockRootDetail", "rock_root_cluster_round7.glb", 0.58, -0.55, 0.82, 0.0, 0.48),
        ],
        "the scan palm remains dominant; reinforcement/undergrowth only close the silhouette and ground-plane gaps so procedural fan palms can remain out of close/mid corridors",
    ))
    rows.append(env11.write_wrapper_scene(
        "scan_architecture_hero_terrace_round12.tscn",
        "scan-dominant nonuniform storefront terrace reference composition with varied corrected photogrammetry, physical depth detail and contact grounding",
        [
            ("AsianShophouseScan", "streetscape_asian_shophouse_row_round9_corrected.glb", 1.0, math.pi + 0.02, -6.0, 0.0, 0.20),
            ("CornerGroceryScan", "streetscape_corner_grocery_round10_corrected.glb", 1.0, math.pi - 0.035, 0.05, 0.0, -0.04),
            ("SmallRetailScan", "streetscape_small_retail_round10_corrected.glb", 0.99, math.pi + 0.025, 5.15, 0.0, 0.13),
            ("GroceryDepthDetail", "architecture_depth_detail_round12.glb", 0.82, -0.035, 0.15, 0.0, -2.48),
            ("ShophouseThreshold", "architecture_threshold_grime_card_round11.glb", 1.0, 0.02, -5.95, 0.008, -3.82),
            ("GroceryThreshold", "architecture_threshold_grime_card_round11.glb", 1.0, -0.035, 0.05, 0.008, -2.62),
            ("RetailThreshold", "architecture_threshold_grime_card_round11.glb", 1.0, 0.025, 5.15, 0.008, -2.78),
            ("StreetLitter", "coconut_litter_cluster_round12.glb", 0.88, 0.7, -0.4, 0.0, -2.12),
        ],
        "component scans/details may be rearranged end-to-end; scans are yaw-rotated because validated frontage is local +Z, and the key rule is that varied photogrammetry and street-level occlusion dominate while procedural rectangular masses are pushed back or hidden",
    ))
    rows.append(env11.write_wrapper_scene(
        "railway_verge_hero_round12.tscn",
        "railway crossing verge reference composition with round12 ballast/transition mats, scan undergrowth, utility infrastructure and grounded litter",
        [
            ("RailVergeA", "rail_verge_macro_mat_round12_a.glb", 1.0, 0.0, -2.0, 0.0, 0.0),
            ("RailVergeB", "rail_verge_macro_mat_round12_b.glb", 1.0, 0.0, 2.0, 0.0, 0.06),
            ("UtilityPole", "utility_pole_wire_round12.glb", 1.0, 0.04, 2.9, 0.0, 1.24),
            ("BambooMidground", "bamboo_clump.glb", 0.72, -0.35, -1.15, 0.0, 1.55),
            ("GrassAccent", "grass_clump.glb", 0.82, 0.3, 1.25, 0.0, 1.18),
            ("LitterAccent", "coconut_litter_cluster_round12.glb", 0.9, -0.5, 0.0, 0.0, 0.72),
        ],
        "composition assumes rail direction local X; integration should align the ballast side to the track and avoid placing the pole or vegetation in collision/gauge clearance",
    ))
    return rows


# ---------------------------------------------------------------------------
# Manifest / validation
# ---------------------------------------------------------------------------

def configure_round12_import_sidecars() -> None:
    for path in OUT.glob("*round12*.glb.import"):
        text = path.read_text(encoding="utf-8")
        updated = text.replace("meshes/generate_lods=true", "meshes/generate_lods=false")
        if updated != text:
            path.write_text(updated, encoding="utf-8")


def validate_round12_textures() -> list[dict]:
    names = [
        "asphalt_hero_micro_round12_albedo.png", "asphalt_hero_micro_round12_normal.png",
        "asphalt_hero_micro_round12_roughness.png", "asphalt_hero_micro_round12_ao.png",
        "wheel_polish_lane_round12_roughness.png", "asphalt_patchwork_round12_decal.png",
        "rail_ballast_close_round12_albedo.png", "rail_ballast_close_round12_normal.png",
        "rail_ballast_close_round12_roughness.png", "rail_ballast_close_round12_ao.png",
        "rail_verge_transition_round12.png", "facade_edge_grime_round12.png",
        "tire_pressure_contact_round12.png", "pedestrian_pressure_contact_round12.png",
        "train_rail_pressure_contact_round12.png", "stall_point_contact_round12.png",
        "architecture_base_contact_round12.png", "utility_concrete_round12.png", "wet_coconut_litter_round12.png",
    ]
    rows = []
    for name in names:
        path = WORLD_TEX / name
        if not path.exists():
            raise FileNotFoundError(f"round-12 texture missing: {path}")
        img = Image.open(path)
        arr = np.asarray(img.convert("RGBA"), dtype=np.uint8)
        rows.append({
            "output": f"assets/textures/world/{name}",
            "size": list(img.size),
            "alpha_mean": round(float(arr[:, :, 3].mean() / 255.0), 4),
            "license": "original procedural or ambientCG CC0 scan derivative",
        })
    return rows


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    WORLD_TEX.mkdir(parents=True, exist_ok=True)
    # Round-12 input generation is idempotent and does not overwrite round-11 assets.
    texture_gen.generate_round12_environment_inputs(1024)

    palm_rows = [
        build_scan_palm_round12_variant(
            "coconut_palm_realistic_a.glb", "coconut_palm_realistic_a_round12_varied.glb", "coconut", 9.30,
            "primary close/mid 11m coconut scan palm replacement with nonuniform olive foliage and preserved photogrammetric tangents/PBR",
            "approved close hero candidate; pair with at most one sparse crown reinforcement only in the closest camera corridor",
        ),
        build_scan_palm_round12_variant(
            "coconut_palm_realistic_b.glb", "coconut_palm_realistic_b_round12_varied.glb", "coconut", 7.55,
            "secondary shorter coconut scan palm variant for non-repetitive close/mid rows without procedural ribbon palms",
            "close/mid diversity when partially occluded; otherwise midrange layered vegetation",
        ),
        build_scan_palm_round12_variant(
            "date_palm_realistic.glb", "date_palm_realistic_round12_varied.glb", "date", 6.15,
            "species-diverse date palm scan variant for occasional midground silhouette variation, not a coconut substitute everywhere",
            "sparse midground species accent, especially behind road-edge vegetation",
        ),
        build_scan_palm_round12_variant(
            "fan_palm_realistic.glb", "fan_palm_realistic_round12_varied.glb", "fan", 4.65,
            "lower fan-palm scan variant for layered foreground/midground occluders where coconut height would be repetitive",
            "infrequent foreground/midground species accent, never as a dominant row",
        ),
        build_scan_palm_round12_variant(
            "foxtail_palm_midground.glb", "foxtail_palm_midground_round12_varied.glb", "foxtail", 5.65,
            "smoother foxtail scan variant reserved for midground diversity behind textured undergrowth",
            "mid/background only because smoother scan geometry is less convincing in macro foreground",
        ),
    ]

    crown_a = env10.build_scan_crown_reinforcement("scan_palm_crown_reinforcement_round12_a.glb", 12710, 2.34, 11)
    crown_b = env10.build_scan_crown_reinforcement("scan_palm_crown_reinforcement_round12_b.glb", 12711, 2.02, 10)
    crown_a["round12_note"] = "finer/denser subordinate opaque-leaflet overlay for the closest scan coconut crowns only; never a standalone procedural palm"
    crown_b["round12_note"] = "alternate smaller opaque-leaflet overlay for species/scale variety; omit outside macro close views"
    entries: list[dict] = [
        crown_a,
        crown_b,
        build_asphalt_repair_overlay("asphalt_repair_overlay_round12_a.glb", 12510, flip=False),
        build_asphalt_repair_overlay("asphalt_repair_overlay_round12_b.glb", 12511, flip=True),
        build_rail_verge_macro_mat("rail_verge_macro_mat_round12_a.glb", 12610, flip=False),
        build_rail_verge_macro_mat("rail_verge_macro_mat_round12_b.glb", 12611, flip=True),
        build_utility_pole_wire_round12(),
        build_architecture_depth_detail_round12(),
        build_coconut_litter_cluster_round12(),
    ]
    entries.extend(build_round12_contact_cards())
    wrappers = build_wrapper_scenes()
    configure_round12_import_sidecars()
    textures = validate_round12_textures()

    manifest = {
        "generated_by": "tools/build_environment_round12_assets.py",
        "license_summary": "Round-12 scan palm variants are independent embedded-payload derivatives of original staged Mint.gg CC0 GLBs. Asphalt/ballast inputs are ambientCG CC0 scan derivatives; all other procedural geometry/textures are original project-generated/CC0-compatible. No reference-image pixels, copyrighted artwork, non-commercial assets or runtime albedo multipliers are used.",
        "round12_scan_palms": palm_rows,
        "round12_assets": entries,
        "round12_wrapper_scenes": wrappers,
        "texture_inputs": textures,
        "integration_priorities": [
            "Use round12 scan palms as the close/mid palm family and remove procedural fan/ribbon coconut palms from camera-visible hero corridors. Do not stack round8/round10/round11/round12 lineages or runtime albedo multipliers; choose exactly one derivative per placement.",
            "The reduced scatter floor is intentional: foliage shape should come from scan normals/albedo variation rather than uniform self-lighting. If silhouettes still go black, solve lighting/fill globally rather than raising emissive foliage.",
            "hero_scan_palm_ecology_round12.tscn demonstrates correct close composition: scan palm dominant, at most one sparse solid crown reinforcement, opaque undergrowth and small litter. Mid/far rows should omit reinforcements and vary species/yaw/scale.",
            "asphalt_hero_micro_round12_* is a photometrically anchored scan-derived micro-PBR tile. asphalt_repair_overlay_round12_* adds separate cracks/tar/patch scars and debris so lane paint remains separate geometry and repair detail does not tile uniformly.",
            "rail_verge_macro_mat_round12_* and railway_verge_hero_round12.tscn target flat railway verges: angular ballast, oily transition soil, opaque weeds, roots and coconut litter. Align local -Z toward track/ballast and use A/B irregularly.",
            "utility_pole_wire_round12 supplies reference-like vertical and sagging-wire leading lines; use it outside collision paths as a foreground/midground occluder rather than randomly in the roadway.",
            "architecture_depth_detail_round12 is physical overlay dressing for corrected scans: shutter slats, gutters/downpipes, service wires, junction hardware and grime. scan_architecture_hero_terrace_round12.tscn shows varied scan-dominant massing; procedural rectangular rows should be pushed back or occluded.",
            "The round12 contact-card family is deliberately pressure-point dominant: tire patches, passenger heel/forefoot pads, stall-leg points, train wheel/rail contacts and irregular architecture base grime. Use these instead of broad rectangular blanket contact shadows, with millimetric offsets and restrained opacity.",
        ],
        "validation": {
            "scan_payload_integrity": "geometry/accessor bytes and TANGENT attributes preserved; only embedded diffuse/normal/ORM images and declarative material factors changed",
            "grounding": "generated procedural GLBs checked non-empty and min_y >= -0.015m by the shared exporter",
            "alpha": "close weeds/grass are opaque narrow geometry; alpha MASK is limited to small leaf litter; contact/grime/asphalt repair cards use feathered BLEND alpha",
            "embedded_pbr": "procedural GLBs embed generated textures; scan variants retain diffuse/normal/ORM embedded payloads",
            "import_sidecars": "round12 GLB sidecars disable automatic LOD generation when present so authored close detail is not collapsed; placement/visibility range remains an integration responsibility",
        },
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"manifest written: {MANIFEST} ({len(entries)} GLB assets, {len(palm_rows)} scan palms, {len(wrappers)} wrapper scenes)")


if __name__ == "__main__":
    main()
