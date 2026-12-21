#!/usr/bin/env python3
"""Round-11 environment asset preparation.

Asset-only response to the post-cap critic.  The pass does not touch world/gameplay
integration.  It prepares (1) independent round-11 material variants of the CC0 scan
palms so procedural ribbon palms can be removed from close/mid hero corridors,
(2) road-level foreground occluders and tactile verge/curb/shoulder detail, and
(3) broken-edge contact/grime receivers for GL Compatibility.  Scan derivatives are
embedded-payload material corrections of Mint.gg CC0 sources; all other meshes and
textures are deterministic original procedural/CC0-compatible project assets.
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
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS = REPO_ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import texture_gen  # noqa: E402
import build_environment_round7_assets as env7  # noqa: E402
import build_environment_round8_assets as env8  # noqa: E402
import build_environment_round10_assets as env10  # noqa: E402
from build_tropical_environment_assets import glb_json  # noqa: E402

OUT = REPO_ROOT / "assets" / "models" / "environment"
WORLD_TEX = REPO_ROOT / "assets" / "textures" / "world"
MANIFEST = OUT / "environment_round11_asset_manifest.json"


def _tex(name: str) -> Image.Image:
    return env7._load_rgba(name)


def _jpeg_bytes(img: Image.Image, quality: int = 88) -> bytes:
    bio = BytesIO()
    img.convert("RGB").save(bio, format="JPEG", quality=quality, optimize=True, subsampling=1)
    return bio.getvalue()


# ---------------------------------------------------------------------------
# Scan-palm round-11 material variants (source originals, never stacked variants)
# ---------------------------------------------------------------------------

def _strict_scan_trunk_uv_mask(source: Path, texture_size: tuple[int, int]) -> np.ndarray:
    """Rasterize a conservative true-trunk UV footprint for scan palms.

    Round-10 deliberately included a broad central-axis footprint to catch pale bark,
    but inspection of the round-11 probe showed coconut trunk triangles concentrated
    in narrow scan-atlas strips that still contained green photogrammetry spill.  This
    stricter mask uses a smaller radius and lower height so genuine long-trunk surface
    triangles dominate.  Both image-row orientations are represented because glTF UV
    and texture row conventions differ across the conversion chain.
    """
    scene = trimesh.load(str(source), force="scene")
    if scene.bounds is None or not scene.geometry:
        raise RuntimeError(f"{source}: cannot derive strict trunk UV mask")
    dumped = scene.dump()
    geoms = dumped if isinstance(dumped, list) else [dumped]
    mesh = trimesh.util.concatenate([g for g in geoms if isinstance(g, trimesh.Trimesh)])
    if not hasattr(mesh.visual, "uv") or mesh.visual.uv is None:
        raise RuntimeError(f"{source}: no UVs for strict trunk mask")
    pos = np.asarray(mesh.vertices, dtype=np.float32)
    uv = np.asarray(mesh.visual.uv, dtype=np.float32)
    radial = np.linalg.norm(pos[:, [0, 2]], axis=1)
    height = float(max(pos[:, 1].max(), 1e-4))
    lname = source.name.lower()
    if "date" in lname:
        radial_limit = 0.42
    elif "fan" in lname:
        radial_limit = 0.29
    elif "foxtail" in lname:
        radial_limit = 0.27
    else:
        radial_limit = 0.30
    trunk_vert = (radial < radial_limit) & (pos[:, 1] < height * 0.69)
    faces = np.asarray(mesh.faces, dtype=np.int64)
    selected = np.all(trunk_vert[faces], axis=1)
    mask_img = Image.new("L", texture_size, 0)
    draw = ImageDraw.Draw(mask_img)
    w, h = texture_size
    for tri in faces[selected]:
        pts = []
        valid = True
        for vi in tri:
            u, vv = float(uv[vi, 0]), float(uv[vi, 1])
            if not (0.0 <= u <= 1.0 and 0.0 <= vv <= 1.0):
                valid = False
                break
            pts.append((u * (w - 1), vv * (h - 1)))
        if valid:
            draw.polygon(pts, fill=238)
            draw.polygon([(x, (h - 1) - y) for x, y in pts], fill=192)
    mask_img = mask_img.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(0.55))
    return np.asarray(mask_img, dtype=np.float32) / 255.0


def _round11_leaf_grade(img: Image.Image, *, family: str, trunk_uv_mask: np.ndarray,
                        strict_trunk_uv_mask: np.ndarray) -> Image.Image:
    """Independent scan diffuse grade for leaf translucency without black fans.

    Round-10 already corrected fluorescent green and bark exposure.  Round-11 keeps
    that physically restrained grade but adds a very small chromatic shadow lift only
    in genuinely dark leaf texels.  This approximates tropical sky fill and leaf-to-
    leaf transmission, addressing the critic's black backlit-silhouette finding while
    preserving scan veins, olive color and roughness response.  It is baked into the
    CC0 derivative, not a runtime multiplier.
    """
    corrected = env10._round10_foliage_grade(img, family=family, trunk_uv_mask=trunk_uv_mask)
    arr = np.asarray(corrected.convert("RGB"), dtype=np.float32)
    lum = arr.mean(axis=2)
    # Restrict the lift to leaf chroma and shadow; bark and pale padding are protected.
    green_dominance = np.clip((arr[:, :, 1] - arr[:, :, 0]) / 24.0, 0.0, 1.0)
    blue_separation = np.clip((arr[:, :, 1] - arr[:, :, 2]) / 18.0, 0.0, 1.0)
    dark_leaf = np.clip((126.0 - lum) / 82.0, 0.0, 1.0) * green_dominance * blue_separation
    # Slightly green/warm lift, stronger in the least-lit texels.  A small red term
    # prevents a cyan cast under the peach sky while remaining far below emissive signage.
    arr[:, :, 0] += dark_leaf * 4.0
    arr[:, :, 1] += dark_leaf * 10.0
    arr[:, :, 2] += dark_leaf * 2.0
    # Preserve high-frequency scan veins by applying a gentle local-contrast curve after
    # the shadow lift rather than uniformly brightening the entire atlas.
    low = np.asarray(Image.fromarray(np.clip(lum, 0, 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32)
    high = lum - low
    arr += np.clip(high / 10.0, -0.28, 0.34)[:, :, None] * np.array([3.2, 4.0, 1.2], dtype=np.float32)[None, None, :]

    # Move scan foliage slightly further from pale lime toward olive.  The lift above
    # remains, so this does not re-create black backlighting; it only prevents thin
    # leaves from reading as plastic/fluorescent in warm low sun.
    hsv = np.asarray(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB").convert("HSV"), dtype=np.float32)
    hh, ss, vv = np.moveaxis(hsv, -1, 0)
    leaf_weight = ((hh >= 34.0) & (hh <= 118.0) & (ss > 24.0)).astype(np.float32) * np.clip((ss - 24.0) / 105.0, 0.0, 1.0)
    hh -= 4.0 * leaf_weight
    ss *= 1.0 - 0.10 * leaf_weight
    vv *= 1.0 - 0.035 * leaf_weight
    arr = np.asarray(Image.fromarray(
        np.stack([np.clip(hh, 0, 255), np.clip(ss, 0, 255), np.clip(vv, 0, 255)], axis=-1).astype(np.uint8),
        mode="HSV",
    ).convert("RGB"), dtype=np.float32)

    # Conservative geometry-derived trunk remap.  The strict footprint is based on
    # actual long central trunk triangles, so even green photogrammetry spill inside
    # that footprint is bark/leaf-sheath surface rather than foliage.  Preserve scan
    # luminance fiber detail while remapping hue/value to exposure-safe grey-brown.
    strict = strict_trunk_uv_mask
    if strict.shape != lum.shape:
        strict = np.asarray(
            Image.fromarray((np.clip(strict, 0, 1) * 255).astype(np.uint8), mode="L").resize((lum.shape[1], lum.shape[0]), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
    lum = arr.mean(axis=2)
    low = np.asarray(Image.fromarray(np.clip(lum, 0, 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(1.35)), dtype=np.float32)
    fiber_detail = np.clip((lum - low) / 8.0, -1.0, 1.0) * 10.0
    target_v = 91.0 + np.clip(lum - 70.0, 0.0, 85.0) * 0.24
    target = np.zeros_like(arr)
    target[:, :, 0] = target_v * 1.08 + fiber_detail
    target[:, :, 1] = target_v * 0.91 + fiber_detail * 0.75
    target[:, :, 2] = target_v * 0.68 + fiber_detail * 0.45
    # Coconut leaf-scar rings are compressed into the scan's narrow horizontal trunk
    # strips.  Add a restrained ring-frequency tonal component inside the strict trunk
    # footprint only; the matching normal-map perturbation is written separately.
    yy = np.linspace(0.0, 1.0, arr.shape[0], dtype=np.float32)[:, None]
    ring = (0.5 + 0.5 * np.sin(yy * math.tau * 220.0)) ** 5
    target *= (1.0 - ring[:, :, None] * 0.055)
    mix = np.clip(strict, 0.0, 1.0) * 0.94
    arr = arr * (1.0 - mix[:, :, None]) + target * mix[:, :, None]

    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    return ImageEnhance.Contrast(out).enhance(1.018).filter(ImageFilter.UnsharpMask(radius=0.7, percent=16, threshold=4))


def _round11_scan_normal_grade(normal_img: Image.Image, strict_trunk_uv_mask: np.ndarray) -> Image.Image:
    """Add restrained coconut leaf-scar/fiber relief inside strict trunk UVs.

    The scan normal map and TANGENT accessors remain intact outside this footprint.
    Inside it, the original photogrammetry is often too smooth for close road-level
    views, so a low-amplitude horizontal ring term and finer fiber term are blended
    into tangent space and the vector is re-normalized.  This is geometrically aligned
    with the narrow horizontal trunk strips rather than a global noise overlay.
    """
    arr = np.asarray(normal_img.convert("RGB"), dtype=np.float32)
    xyz = arr / 127.5 - 1.0
    mask = strict_trunk_uv_mask
    if mask.shape != arr.shape[:2]:
        mask = np.asarray(
            Image.fromarray((np.clip(mask, 0, 1) * 255).astype(np.uint8), mode="L").resize((arr.shape[1], arr.shape[0]), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0
    yy, xx = np.mgrid[0:arr.shape[0], 0:arr.shape[1]].astype(np.float32)
    yn = yy / max(arr.shape[0] - 1, 1)
    xn = xx / max(arr.shape[1] - 1, 1)
    # Narrow raised scar lines plus much finer long fiber variation.  Signs are not
    # physically critical because the perturbation is symmetric/subtle and renormalized.
    ring = np.sin(yn * math.tau * 220.0)
    fiber = np.sin(xn * math.tau * 95.0 + yn * math.tau * 7.0)
    weight = np.clip(mask, 0.0, 1.0)
    xyz[:, :, 0] += fiber * 0.045 * weight
    xyz[:, :, 1] += ring * 0.16 * weight
    length = np.linalg.norm(xyz, axis=2, keepdims=True)
    xyz /= np.maximum(length, 1e-5)
    out = np.clip((xyz + 1.0) * 127.5, 0, 255).astype(np.uint8)
    return Image.fromarray(out, mode="RGB")


def build_scan_palm_round11_variant(source_name: str, out_name: str, family: str,
                                    crown_center_y: float, use: str, recommended_range: str) -> dict:
    """Write a round-11 embedded-payload scan palm derivative.

    Geometry, UVs and TANGENT accessors are bit-preserved.  Only diffuse/ORM image
    payloads and declarative material factors are corrected.  The source is always
    the original normalized scan GLB, never round-8/round-10 output, so corrections
    cannot stack.
    """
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
    strict_trunk_uv_mask = _strict_scan_trunk_uv_mask(src, original_diffuse.size)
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
            processed = _round11_leaf_grade(decoded, family=family, trunk_uv_mask=trunk_uv_mask,
                                            strict_trunk_uv_mask=strict_trunk_uv_mask)
        elif name == "normal":
            processed = _round11_scan_normal_grade(decoded, strict_trunk_uv_mask)
        else:
            processed = env10._round10_foliage_orm(decoded, original_diffuse)
        replacements[view_index] = _jpeg_bytes(processed, quality=88 if name == "diffuse" else 90)

    scatter = [0.016, 0.023, 0.007] if family == "coconut" else [0.013, 0.019, 0.006]
    for material in gltf.get("materials", []):
        material["doubleSided"] = True
        # Tiny leaf-transmission floor.  It is deliberately only 1.6-2.3% so thin
        # foliage does not become a black silhouette, but cannot read as self-lit.
        material["emissiveFactor"] = scatter

    gltf.setdefault("asset", {})["generator"] = "sri-lanka-driving-sim round-11 scan palm material variant"
    gltf["asset"]["extras"] = {
        "round11Derivative": "scan-preserving olive foliage grade, leaf-only translucency shadow lift, strict geometry-derived grey-brown trunk/fiber remap plus restrained leaf-scar normal relief, ORM cavity/roughness floor, doubleSided, restrained leaf scatter",
        "sourceAsset": source_name,
        "sourceSha256": hashlib.sha256(src.read_bytes()).hexdigest(),
        "correctionStacking": "independent derivative from original scan; do not combine with round8/round10 material or runtime albedo corrections",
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
            "runtime_albedo_multiplier": "forbidden; correction is baked once in this CC0 derivative",
        },
    }
    (OUT / (Path(out_name).stem + ".variant.json")).write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"{out_name}: dims={[round(float(v), 2) for v in dims]} images={metadata['embedded_images']} tangents=yes size={out.stat().st_size/1024:.0f}KiB")
    return metadata


# ---------------------------------------------------------------------------
# Road-level foreground occluders and tactile verge detail
# ---------------------------------------------------------------------------

def _solid_grass_batch(seed: int, centers: list[tuple[float, float, float]], *, dry_fraction: float = 0.35,
                       radius: float = 0.22, count_per_center: int = 34) -> trimesh.Trimesh:
    """Hundreds of narrow tapered solid blades, not alpha cards."""
    rng = np.random.default_rng(seed)
    green_mat = env7._pbr_material(_tex("grass_blade_round11_green.png"), double_sided=True, roughness=0.91, metallic=0.0)
    dry_mat = env7._pbr_material(_tex("grass_blade_round11_dry.png"), double_sided=True, roughness=0.94, metallic=0.0)
    green = env10._RibbonBatch(green_mat)
    dry = env10._RibbonBatch(dry_mat)
    for cx, cy, cz in centers:
        for _i in range(count_per_center):
            a = float(rng.uniform(0.0, math.tau))
            rr = radius * math.sqrt(float(rng.uniform(0.0, 1.0)))
            base = (cx + math.cos(a) * rr, cy, cz + math.sin(a) * rr)
            yaw = a + float(rng.uniform(-0.9, 0.9))
            height = float(rng.uniform(0.16, 0.54))
            lean = float(rng.uniform(0.025, 0.19))
            curve = float(rng.uniform(-0.06, 0.10))
            width = float(rng.uniform(0.010, 0.022))
            batch = dry if rng.random() < dry_fraction else green
            batch.add_blade(base, yaw, height, lean, curve, width, rng)
    meshes = []
    for batch in (green, dry):
        if batch.faces:
            meshes.append(batch.build())
    if not meshes:
        raise RuntimeError("solid grass batch is empty")
    return trimesh.util.concatenate(meshes) if len(meshes) > 1 else meshes[0]


def build_guardrail_occluder_round11() -> dict:
    """Longer close foreground guardrail bay with galvanic material, fasteners,
    reflectors, post-base weeds and small grounded clutter.
    """
    scene = trimesh.Scene()
    metal = env7._pbr_material(_tex("guardrail_galvanized_round11.png"), double_sided=True, roughness=0.42, metallic=0.36)
    metal.normalTexture = _tex("guardrail_galvanized_round11_normal.png").convert("RGB")
    dark_metal = env7._pbr_material(env7._noise_texture(11210, (58, 65, 64), rust=True), roughness=0.66, metallic=0.42, double_sided=True)
    red = env7._pbr_material(None, roughness=0.34, metallic=0.02, base_color=(170, 19, 13, 255))
    rubber = env7._pbr_material(env7._noise_texture(11211, (29, 28, 25)), roughness=0.9, metallic=0.0)
    length = 7.62
    beam = env7._guardrail_beam(length, metal, terminal=False)
    scene.add_geometry(beam, geom_name="continuous_weathered_w_beam")

    post_xs = (-2.86, -0.95, 0.95, 2.86)
    for idx, x in enumerate(post_xs):
        scene.add_geometry(env7._uv_box((0.15, 0.79, 0.12), (x, 0.395, 0.108), dark_metal), geom_name=f"steel_post_{idx}")
        scene.add_geometry(env7._uv_box((0.16, 0.28, 0.13), (x, 0.625, 0.026), dark_metal), geom_name=f"post_blockout_{idx}")
        # Recessed black washer/backing and small red rectangular reflector.
        scene.add_geometry(env7._uv_box((0.128, 0.080, 0.012), (x, 0.685, -0.073), rubber), geom_name=f"reflector_backing_{idx}")
        scene.add_geometry(env7._uv_box((0.104, 0.056, 0.008), (x, 0.685, -0.081), red), geom_name=f"red_reflector_{idx}")

    # Physical bolt heads along the traffic-facing corrugation.  Cylinders are Z-axis
    # aligned, which is the beam-depth direction in this local asset.
    bolt_mat = env7._pbr_material(env7._noise_texture(11212, (91, 99, 98)), roughness=0.46, metallic=0.55)
    bolts = []
    for x in post_xs + (-1.90, 0.0, 1.90):
        for y in (0.64, 0.735):
            bolt = trimesh.creation.cylinder(radius=0.022, height=0.018, sections=10)
            bolt.apply_translation((x + float(np.sin(x * 7.1)) * 0.012, y, -0.102))
            bolt.visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(bolt.vertices), 2)), material=bolt_mat)
            bolts.append(bolt)
    scene.add_geometry(trimesh.util.concatenate(bolts), geom_name="galvanized_bolt_heads")

    # Post-base grass is real narrow geometry.  It supplies the close occlusion and
    # rooted density the critic found missing without reintroducing crossed cards.
    grass = _solid_grass_batch(11220, [(x, 0.0, 0.18) for x in post_xs], dry_fraction=0.42,
                               radius=0.22, count_per_center=32)
    scene.add_geometry(grass, geom_name="rooted_post_base_grass_geometry")

    # A few small stones and litter fragments make the foreground module useful even
    # at a road-level lens, while remaining subordinate to the galvanized rail.
    stone_mat = env7._pbr_material(env7._noise_texture(11221, (88, 78, 62)), roughness=0.96, metallic=0.0)
    rng = np.random.default_rng(11222)
    stones = []
    for i in range(13):
        x = float(rng.uniform(-3.5, 3.5))
        z = float(rng.uniform(0.05, 0.38))
        sc = float(rng.uniform(0.025, 0.07))
        stones.append(env7._rock_mesh(11230 + i, (sc * 1.45, sc * 0.72, sc), (x, 0.0, z), stone_mat))
    scene.add_geometry(trimesh.util.concatenate(stones), geom_name="shoulder_pebble_accumulation")

    row = env7._export_scene(scene, "guardrail_foreground_detail_round11.glb")
    row.update({
        "use": "close road-edge foreground occluder/leading line for lower cinematic compositions; local X follows road, traffic face is local -Z",
        "dimensions_nominal": "7.62m two-bay W-beam guardrail with four grounded posts",
        "materials": "round11 galvanized zinc base texture plus matching normal texture available separately; grass is opaque solid geometry",
        "integration_note": "use sparingly in foreground/midground layers outside collision paths; vary yaw/curvature by chaining or rotating modules rather than tiling one perfectly straight run",
    })
    return row


def build_verge_foreground_mat(filename: str, seed: int, *, dry: bool = False) -> dict:
    """Dense 4m verge skin with opaque grass geometry, exposed roots, rocks and litter.

    The broad base is intentionally low and irregular; close detail comes from real
    narrow blades/tubes/stones instead of alpha-card grass sitting on a flat plane.
    """
    rng = np.random.default_rng(seed)
    scene = trimesh.Scene()
    base_mat = env7._pbr_material(_tex("verge_ground_blend_round10.png"), alpha_mode="BLEND", double_sided=True, roughness=0.98, metallic=0.0)
    patch = env7._irregular_patch(2.0, 1.05, base_mat, seed + 1, segments=42)
    scene.add_geometry(patch, geom_name="continuous_irregular_verge_skin")

    grass_centers = []
    for i in range(9):
        grass_centers.append((float(rng.uniform(-1.75, 1.75)), 0.012, float(rng.uniform(-0.74, 0.78))))
    grass = _solid_grass_batch(seed + 2, grass_centers, dry_fraction=0.58 if dry else 0.30,
                               radius=0.24, count_per_center=29)
    scene.add_geometry(grass, geom_name="opaque_tapered_grass_blades")

    root_mat = env7._pbr_material(_tex("root_bark_round11.png"), roughness=0.91, metallic=0.0)
    for ri in range(5):
        base_x = float(rng.uniform(-1.5, 1.5))
        base_z = float(rng.uniform(-0.58, 0.58))
        ang = float(rng.uniform(0.0, math.tau))
        pts = [
            np.array([base_x, 0.035, base_z]),
            np.array([base_x + math.cos(ang) * 0.32, 0.055, base_z + math.sin(ang) * 0.32]),
            np.array([base_x + math.cos(ang + 0.24) * 0.72, 0.018, base_z + math.sin(ang + 0.24) * 0.72]),
        ]
        scene.add_geometry(env7._tube(pts, float(rng.uniform(0.013, 0.027)), root_mat), geom_name=f"fibrous_exposed_root_{ri}")

    stone_mat = env7._pbr_material(env7._noise_texture(seed + 20, (91, 79, 62)), roughness=0.96, metallic=0.0)
    stones = []
    for i in range(18):
        x = float(rng.uniform(-1.85, 1.85))
        z = float(rng.uniform(-0.86, 0.86))
        sc = float(rng.uniform(0.018, 0.065))
        stones.append(env7._rock_mesh(seed + 30 + i, (sc * float(rng.uniform(1.1, 1.8)), sc * 0.72, sc), (x, 0.006, z), stone_mat))
    scene.add_geometry(trimesh.util.concatenate(stones), geom_name="laterite_pebble_and_clod_scatter")

    litter_mat = env7._pbr_material(_tex("wet_leaf_litter_round11.png"), alpha_mode="MASK", alpha_cutoff=0.13,
                                    double_sided=True, roughness=0.97, metallic=0.0)
    for li in range(4):
        litter = env7._irregular_patch(float(rng.uniform(0.30, 0.54)), float(rng.uniform(0.18, 0.36)), litter_mat,
                                       seed + 60 + li, segments=22)
        litter.apply_transform(trimesh.transformations.rotation_matrix(float(rng.uniform(0, math.tau)), [0, 1, 0]))
        litter.apply_translation((float(rng.uniform(-1.55, 1.55)), 0.021 + li * 0.001, float(rng.uniform(-0.68, 0.68))))
        scene.add_geometry(litter, geom_name=f"wet_leaf_litter_patch_{li}")

    row = env7._export_scene(scene, filename)
    row.update({
        "use": "continuous close verge foreground mat with rooted density, litter, stones and exposed roots for road-level camera edges",
        "alpha_behavior": "broad grass is opaque solid geometry; alpha MASK is limited to small leaf-litter pieces",
        "integration_note": "tile no more than every 3.5-4.0m with yaw/mirror/scale jitter; blend into scan banana/bamboo/fern undergrowth rather than using as isolated flat patches",
    })
    return row


def build_curb_transition_detail_round11() -> dict:
    """Four-metre chipped curb/shoulder edge with physical grass invasion and grime."""
    scene = trimesh.Scene()
    curb_mat = env7._pbr_material(_tex("curb_chipped_concrete_round10.png"), roughness=0.91, metallic=0.0)
    dark_mat = env7._pbr_material(env7._noise_texture(11310, (68, 61, 51)), roughness=0.98, metallic=0.0)
    rng = np.random.default_rng(11311)
    # Four subtly mismatched curb stones rather than one perfectly clean extrusion.
    x = -1.5
    for i in range(4):
        length = 0.96 + float(rng.uniform(-0.025, 0.025))
        height = 0.145 + float(rng.uniform(-0.009, 0.006))
        stone = env7._uv_box((length, height, 0.23), (x + length / 2, height / 2, 0.0), curb_mat)
        # Tiny end chips/bevel-like irregularity using rotation and offset, not floating fragments.
        stone.apply_transform(trimesh.transformations.rotation_matrix(float(rng.uniform(-0.006, 0.006)), [0, 1, 0]),
                              )
        scene.add_geometry(stone, geom_name=f"chipped_curb_stone_{i}")
        if i:
            joint = env7._uv_box((0.012, 0.118, 0.015), (x, 0.058, -0.119), dark_mat)
            scene.add_geometry(joint, geom_name=f"dark_curb_joint_{i}")
        x += length + 0.012

    grime_mat = env7._pbr_material(_tex("curb_grime_feather_round11.png"), alpha_mode="BLEND", double_sided=True, roughness=1.0)
    grime = env7._quad_mesh(4.05, 0.62, grime_mat, horizontal=True)
    grime.apply_translation((0.0, 0.017, -0.39))
    scene.add_geometry(grime, geom_name="broken_edge_curb_grime_receiver")
    shoulder_mat = env7._pbr_material(_tex("shoulder_transition_round11.png"), alpha_mode="BLEND", double_sided=True, roughness=1.0)
    shoulder = env7._quad_mesh(4.05, 0.72, shoulder_mat, horizontal=True)
    shoulder.apply_translation((0.0, 0.013, 0.48))
    scene.add_geometry(shoulder, geom_name="granular_shoulder_transition_receiver")

    grass = _solid_grass_batch(11320, [(-1.55, 0.008, 0.20), (-0.50, 0.008, 0.21), (0.62, 0.008, 0.20), (1.55, 0.008, 0.19)],
                               dry_fraction=0.47, radius=0.20, count_per_center=27)
    scene.add_geometry(grass, geom_name="curb_line_grass_invasion_geometry")
    row = env7._export_scene(scene, "curb_transition_detail_round11.glb")
    row.update({
        "use": "physical chipped curb, granular shoulder transition, grime receiver and grass invasion for close road/sidewalk edges",
        "integration_note": "orient local -Z toward carriageway; use as a sparse hero-corridor overlay and vary mirroring/yaw so joints do not visibly repeat",
    })
    return row


# ---------------------------------------------------------------------------
# Round-11 contact/grime receiver cards
# ---------------------------------------------------------------------------

def build_round11_contact_cards() -> list[dict]:
    specs = [
        ("vehicle_contact_shadow_card_round11.glb", 2.8, 1.45, "vehicle_contact_shadow_round11.png",
         "broken tire-pressure contact occlusion for cars/buses/tuk-tuks in GL Compatibility"),
        ("pedestrian_contact_shadow_card_round11.glb", 0.62, 0.62, "pedestrian_contact_shadow_round11.png",
         "small two-foot contact occlusion for waiting/alighting passengers"),
        ("stall_leg_contact_shadow_card_round11.glb", 1.35, 1.15, "stall_leg_contact_shadow_round11.png",
         "multiple small leg/counter pressure shadows for tea stalls, carts and market furniture"),
        ("train_wheel_contact_shadow_card_round11.glb", 4.2, 1.05, "train_wheel_contact_shadow_round11.png",
         "localized wheel/rail contact and oily occlusion strip for train bogies"),
        ("architecture_threshold_grime_card_round11.glb", 4.0, 0.72, "architecture_threshold_grime_round11.png",
         "irregular foundation/threshold grime for scanned storefronts, stalls and station architecture"),
    ]
    rows = []
    for filename, width, depth, texture, use in specs:
        row = env7._ground_card(filename, width, depth, texture, use)
        row["round11_note"] = "receiver-grain alpha breakup with pressure-point dominance; use millimetre offsets and restrained opacity, never as a broad blob shadow"
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Ready-made scan-dominant/palm replacement wrapper scenes
# ---------------------------------------------------------------------------

def _transform_line(scale: float, yaw: float, x: float, y: float, z: float) -> str:
    return env7._transform_line(scale, yaw, x, y, z)


def write_wrapper_scene(filename: str, use: str, nodes: list[tuple[str, str, float, float, float, float, float]], note: str) -> dict:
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
    return {
        "output": f"assets/models/environment/{filename}",
        "use": use,
        "license": "wrapper composition only; referenced scan derivatives remain CC0 and procedural detail is project-generated",
        "source_assets": sorted({rel for _n, rel, _s, _yaw, _x, _y, _z in nodes}),
        "scan_payload_duplicated": False,
        "composition_note": note,
    }


def build_wrapper_scenes() -> list[dict]:
    rows = []
    rows.append(write_wrapper_scene(
        "hero_scan_palm_cluster_round11.tscn",
        "drop-in close hero-corridor palm replacement: round11 scan coconut, sparse solid crown reinforcement, rooted base ecology and contact/litter grounding",
        [
            ("Round11ScanPalm", "coconut_palm_realistic_a_round11_translucent.glb", 1.0, 0.0, 0.0, 0.0, 0.0),
            ("CrownReinforcement", "scan_palm_crown_reinforcement_round11_a.glb", 0.92, 0.40, 0.0, 8.58, 0.0),
            ("PalmBaseContact", "palm_base_contact_card_round10.glb", 1.0, 0.2, 0.0, 0.006, 0.0),
            ("BaseLitter", "palm_base_litter_ring_round7.glb", 1.05, -0.35, 0.03, 0.012, -0.02),
            ("VergeMatA", "verge_foreground_mat_round11_a.glb", 0.84, 0.75, 1.35, 0.0, -0.48),
            ("RockRootDetail", "rock_root_cluster_round7.glb", 0.62, -0.55, -0.82, 0.0, 0.58),
            ("ScanGrassAccent", "grass_clump.glb", 0.92, 0.28, -1.10, 0.025, -0.72),
        ],
        "use at most one crown reinforcement per close palm; for mid/deep rows omit the reinforcement and vary the scan species/yaw/scale so the CC0 photogrammetry remains dominant",
    ))
    rows.append(write_wrapper_scene(
        "scan_storefront_edge_round11.tscn",
        "scan-dominant storefront edge using corrected photogrammetry, physical awning/wires and round11 threshold/contact grounding",
        [
            ("CornerGroceryScan", "streetscape_corner_grocery_round10_corrected.glb", 1.0, 0.02, -3.35, 0.0, 0.0),
            ("SmallRetailScan", "streetscape_small_retail_round10_corrected.glb", 0.98, -0.04, 3.65, 0.0, 0.18),
            ("GroceryContact", "architecture_threshold_grime_card_round11.glb", 1.0, 0.02, -3.35, 0.008, -2.55),
            ("RetailContact", "architecture_threshold_grime_card_round11.glb", 1.0, -0.04, 3.65, 0.008, -2.48),
            ("AwningDepth", "corrugated_shop_awning_round10.glb", 1.0, 0.02, -3.10, 0.0, -2.60),
            ("ServiceWires", "facade_service_wire_bundle_round10.glb", 1.0, 0.0, 0.10, 0.0, -2.85),
            ("LeafLitter", "verge_foreground_mat_round11_b.glb", 0.58, 1.1, 0.15, 0.0, -2.05),
        ],
        "orientation is a starting composition, not a mandatory clone: integration may use the component corrected scans directly, but procedural rectangular rows should be behind/occluded rather than dominant",
    ))
    rows.append(write_wrapper_scene(
        "scan_market_station_edge_round11.tscn",
        "scan-dominant market/station edge with open market and dhaba scans plus physically grounded verge clutter",
        [
            ("OpenMarketScan", "streetscape_open_market_round10_corrected.glb", 0.98, 0.04, -3.55, 0.0, 0.1),
            ("DhabaScan", "streetscape_dhaba_round10_corrected.glb", 0.96, -0.08, 3.70, 0.0, 0.25),
            ("MarketThreshold", "architecture_threshold_grime_card_round11.glb", 1.0, 0.04, -3.55, 0.008, -2.70),
            ("DhabaThreshold", "architecture_threshold_grime_card_round11.glb", 1.0, -0.08, 3.70, 0.008, -2.55),
            ("StallContactA", "stall_leg_contact_shadow_card_round11.glb", 1.0, 0.25, -0.40, 0.006, -2.25),
            ("VergeDensity", "verge_foreground_mat_round11_a.glb", 0.72, -0.65, 0.8, 0.0, -2.0),
        ],
        "intended for Ja-Ela/Pettah midground and terminal edges; irregular scan massing, clutter and grounding should occlude retired procedural box rows rather than sitting in front of them as isolated props",
    ))
    return rows


# ---------------------------------------------------------------------------
# Texture validation / manifest
# ---------------------------------------------------------------------------

def configure_round11_import_sidecars() -> None:
    """Keep close-detail round-11 meshes at full authored fidelity when sidecars exist.

    Automatic LOD generation is useful for ordinary meshes but harmful for these thin
    grass ribbons, contact cards and fused scan palms; it also emits non-finite-normal
    warnings on a few degenerate photogrammetry source triangles.  Integration should
    control these close-corridor assets with placement/visibility range instead.
    """
    for path in OUT.glob("*round11*.glb.import"):
        text = path.read_text(encoding="utf-8")
        updated = text.replace("meshes/generate_lods=true", "meshes/generate_lods=false")
        if updated != text:
            path.write_text(updated, encoding="utf-8")


def validate_round11_textures() -> list[dict]:
    names = [
        "guardrail_galvanized_round11.png", "guardrail_galvanized_round11_normal.png",
        "root_bark_round11.png", "grass_blade_round11_green.png", "grass_blade_round11_dry.png",
        "wet_leaf_litter_round11.png", "curb_grime_feather_round11.png", "shoulder_transition_round11.png",
        "vehicle_contact_shadow_round11.png", "pedestrian_contact_shadow_round11.png",
        "stall_leg_contact_shadow_round11.png", "train_wheel_contact_shadow_round11.png",
        "architecture_threshold_grime_round11.png",
    ]
    rows = []
    for name in names:
        path = WORLD_TEX / name
        if not path.exists():
            raise FileNotFoundError(f"round-11 texture missing: {path}")
        img = Image.open(path)
        arr = np.asarray(img.convert("RGBA"), dtype=np.uint8)
        rows.append({
            "output": f"assets/textures/world/{name}",
            "size": list(img.size),
            "alpha_mean": round(float(arr[:, :, 3].mean() / 255.0), 4),
            "license": "original procedural project texture / CC0-compatible",
        })
    return rows


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    WORLD_TEX.mkdir(parents=True, exist_ok=True)
    texture_gen.generate_round11_environment_inputs(1024)

    palm_rows = [
        build_scan_palm_round11_variant(
            "coconut_palm_realistic_a.glb", "coconut_palm_realistic_a_round11_translucent.glb", "coconut", 9.30,
            "primary close/mid 11m coconut scan palm replacement with baked leaf-only translucency and preserved photogrammetric tangents/PBR",
            "approved close hero candidate; optionally pair with at most one sparse round11 crown reinforcement in the closest camera corridor",
        ),
        build_scan_palm_round11_variant(
            "coconut_palm_realistic_b.glb", "coconut_palm_realistic_b_round11_translucent.glb", "coconut", 7.55,
            "secondary shorter coconut scan palm variant for non-repetitive close/mid rows without procedural ribbon palms",
            "close/mid diversity when partially occluded or reinforced; otherwise midrange layered vegetation",
        ),
    ]

    entries: list[dict] = []
    # Crown overlays remain sparse solid geometry subordinate to scan palms; they are
    # not standalone procedural palms and contain no broad fan/ribbon cards.
    entries.append(env10.build_scan_crown_reinforcement("scan_palm_crown_reinforcement_round11_a.glb", 11710, 2.28, 9))
    entries.append(env10.build_scan_crown_reinforcement("scan_palm_crown_reinforcement_round11_b.glb", 11711, 1.92, 8))
    entries[-2]["round11_note"] = "subordinate sparse overlay for scan crowns only; never use as a procedural palm substitute"
    entries[-1]["round11_note"] = "subordinate sparse overlay for scan crowns only; never use as a procedural palm substitute"

    entries.append(build_guardrail_occluder_round11())
    entries.append(build_verge_foreground_mat("verge_foreground_mat_round11_a.glb", 11410, dry=False))
    entries.append(build_verge_foreground_mat("verge_foreground_mat_round11_b.glb", 11411, dry=True))
    entries.append(build_curb_transition_detail_round11())
    entries.extend(build_round11_contact_cards())
    wrappers = build_wrapper_scenes()
    configure_round11_import_sidecars()
    textures = validate_round11_textures()

    manifest = {
        "generated_by": "tools/build_environment_round11_assets.py",
        "license_summary": "Round-11 scan palm variants are embedded-payload derivatives of original staged Mint.gg CC0 GLBs. All new procedural geometry/textures are original project-generated/CC0-compatible. No reference-image pixels, copyrighted artwork, non-commercial assets, runtime albedo multipliers, or bus-direction assets are used.",
        "round11_scan_palms": palm_rows,
        "round11_assets": entries,
        "round11_wrapper_scenes": wrappers,
        "texture_inputs": textures,
        "integration_priorities": [
            "Use coconut_palm_realistic_a_round11_translucent or hero_scan_palm_cluster_round11.tscn as the close hero replacement family; remove procedural fan/ribbon coconut palms from camera-visible close/mid corridors and reserve them only for distant silhouettes.",
            "The round11 palm variants are independent derivatives from original scans. Do not stack them with round8/round10 variants or runtime albedo multipliers; choose exactly one material lineage per placement.",
            "scan_palm_crown_reinforcement_round11_* is sparse opaque folded-leaflet geometry subordinate to scan photogrammetry. Align crown_center_local_y with the scan crown and omit it in mid/far views.",
            "guardrail_foreground_detail_round11 supplies the reference-like close foreground occluder/leading line missing from prototype-like compositions. Place it outside collision paths at road edges and vary/mirror modules.",
            "verge_foreground_mat_round11_* uses continuous skin plus solid tapered grass geometry, fibrous roots, stones and wet litter. It directly addresses isolated alpha-card tufts and empty road-level foreground verges.",
            "curb_transition_detail_round11 combines chipped curb geometry with granular shoulder/grime receivers and real grass invasion; use it selectively at hero road/sidewalk transitions rather than tiling uniformly.",
            "vehicle/pedestrian/stall/train/architecture round11 contact cards use receiver-grain breakup and pressure-point-dominant alpha. They are essential because GL Compatibility lacks SSAO, but must remain millimetric and restrained.",
            "scan_storefront_edge_round11.tscn and scan_market_station_edge_round11.tscn are reference compositions only: corrected photogrammetry should dominate visually while procedural rectangular rows are pushed back or occluded.",
        ],
        "validation": {
            "scan_payload_integrity": "geometry/accessor bytes and TANGENT attributes preserved; only embedded diffuse/normal/ORM images and declarative material factors changed",
            "grounding": "generated procedural GLBs checked non-empty and min_y >= -0.015m by the shared exporter",
            "alpha": "close grass blades are opaque narrow geometry; alpha MASK is limited to leaf litter; contact/grime cards use feathered BLEND alpha",
            "embedded_pbr": "procedural GLBs embed generated textures; scan variants retain diffuse/normal/ORM embedded payloads",
            "import_sidecars": "round11 GLB sidecars disable automatic LOD generation so thin authored close detail is not collapsed; visibility range/placement remains an integration responsibility",
        },
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"manifest written: {MANIFEST} ({len(entries)} GLB assets, {len(palm_rows)} scan palms, {len(wrappers)} wrapper scenes)")


if __name__ == "__main__":
    main()
