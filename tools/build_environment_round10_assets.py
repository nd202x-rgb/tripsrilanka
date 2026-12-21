#!/usr/bin/env python3
"""Round-10 environment asset preparation.

Strictly asset-only critic-response work.  Round 10 follows the steering that close
and mid hero vegetation should be scan-realistic rather than procedural ribbon palms:
this pass bakes exposure/backlight/roughness corrections into the embedded payloads
of the CC0 scan palms and supplements them with denser solid-geometry verge ecology.
It also prepares close asphalt/ballast PBR variants, broken-edge contact shadows,
curb/shoulder transition detail, and physical facade-depth pieces for the integration
stage.  No gameplay/world scripts are changed and no reference-image pixels or
copyrighted artwork are used.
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
import build_environment_round9_assets as env9  # noqa: E402
from build_tropical_environment_assets import glb_json  # noqa: E402

OUT = REPO_ROOT / "assets" / "models" / "environment"
WORLD_TEX = REPO_ROOT / "assets" / "textures" / "world"
MANIFEST = OUT / "environment_round10_asset_manifest.json"


def _tex(name: str) -> Image.Image:
    path = WORLD_TEX / name
    if not path.exists():
        raise FileNotFoundError(f"required round-10 texture missing: {path}")
    return Image.open(path).convert("RGBA").copy()


def _jpeg_bytes(img: Image.Image, quality: int = 88) -> bytes:
    bio = BytesIO()
    img.save(bio, format="JPEG", quality=quality, optimize=True, subsampling=1)
    return bio.getvalue()


def _scan_trunk_uv_mask(source: Path, texture_size: tuple[int, int]) -> np.ndarray:
    """Rasterize the UV footprint of geometric trunk triangles in a scan palm.

    The Mint scans use scene-node scaling around normalized fused mesh vertices.
    Color-only bark detection is unreliable: the pale trunk
    and bright leaf padding share similar HSV values.  Geometry gives a much better
    mask -- coconut/fan/date trunks stay close to the central axis below the crown.
    A small amount of crown-sheaf contamination is acceptable because those pixels
    are also brown fibrous plant material; saturated green leaf UVs are rejected
    later by the color gate.
    """
    scene = trimesh.load(str(source), force="scene")
    if scene.bounds is None or not scene.geometry:
        raise RuntimeError(f"{source}: cannot derive trunk UV mask")
    dumped = scene.dump()
    geoms = dumped if isinstance(dumped, list) else [dumped]
    mesh = trimesh.util.concatenate([g for g in geoms if isinstance(g, trimesh.Trimesh)])
    if not hasattr(mesh.visual, "uv") or mesh.visual.uv is None:
        raise RuntimeError(f"{source}: no UVs for trunk mask")
    pos = np.asarray(mesh.vertices, dtype=np.float32)
    uv = np.asarray(mesh.visual.uv, dtype=np.float32)
    radial = np.linalg.norm(pos[:, [0, 2]], axis=1)
    height = float(max(pos[:, 1].max(), 1e-4))
    # Work in scene-transformed metres, not normalized GLB node units.  Species and
    # scan reconstruction quality determine the plausible fibrous trunk radius.
    lname = source.name.lower()
    if "date" in lname:
        radial_limit = 0.56
    elif "fan" in lname:
        radial_limit = 0.39
    elif "foxtail" in lname:
        radial_limit = 0.34
    else:
        radial_limit = 0.43
    # Crown leaflets often droop through the central axis, but saturated green texels
    # are rejected later.  Dead brown sheaths inside this footprint are acceptable
    # fibrous plant material even when corrected with the trunk.
    trunk_vert = (radial < radial_limit) & (pos[:, 1] < height * 0.74)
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
            draw.polygon(pts, fill=210)
            # glTF and image-row conventions are easy to invert through toolchain
            # round-trips.  Mirror the sparse trunk footprint as a lower-strength
            # supplement so both atlas orientations correct the same physical bark;
            # saturated green foliage remains protected by the later color gate.
            mirrored = [(x, (h - 1) - y) for x, y in pts]
            draw.polygon(mirrored, fill=150)
    # Dilate across texture gutters/interpolation borders, then feather slightly.
    mask_img = mask_img.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(1.1))
    return np.asarray(mask_img, dtype=np.float32) / 255.0


def _round10_foliage_grade(img: Image.Image, *, family: str, trunk_uv_mask: np.ndarray | None = None) -> Image.Image:
    """Exposure/backlight-safe foliage grade for embedded scan diffuse textures.

    Round-8 correctly removed fluorescent green, but some close palms then read too
    dark whenever their thin leaves faced away from the sun.  This correction keeps
    the olive scan color, lifts only foliage shadow midtones, compresses hot scan
    highlights, and retains vein/fiber microcontrast.  It is baked into the CC0
    source derivative -- not a runtime multiplier or emissive cheat.
    """
    rgb = img.convert("RGB")
    hsv = np.asarray(rgb.convert("HSV"), dtype=np.float32)
    h, s, v = np.moveaxis(hsv, -1, 0)

    sat_reduce = {
        "coconut": 0.34,
        "date": 0.43,
        "fan": 0.48,
        "foxtail": 0.62,
    }.get(family, 0.32)
    hue_shift = {
        "coconut": 7.0,
        "date": 7.0,
        "fan": 9.0,
        "foxtail": 13.0,
    }.get(family, 6.0)

    # Broad leaf/foliage chroma mask.  Brown trunks/coconuts and grey padding are
    # mostly excluded; low-saturation edges are protected.
    leaf_mask = ((h >= 35.0) & (h <= 118.0) & (s > 24.0)).astype(np.float32)
    leaf_weight = np.clip((s - 24.0) / 105.0, 0.0, 1.0) * leaf_mask
    h = h - hue_shift * leaf_weight
    s = s * (1.0 - sat_reduce * leaf_weight)

    # Shadow-lift only genuinely dark foliage midtones.  This approximates tropical
    # sky fill/leaf translucency without washing the scan into fluorescent lime.
    shadow = np.clip((112.0 - v) / 64.0, 0.0, 1.0) * leaf_weight
    v = v + (112.0 - v) * 0.15 * shadow
    # Compress only genuinely hot scan highlights; foxtail in particular clips to
    # acid green without this knee.  The species-specific residual scale keeps
    # foliage olive rather than neon under a warm key.
    hot = np.clip((v - 160.0) / 78.0, 0.0, 1.0) * leaf_weight
    v = v * (1.0 - 0.38 * hot)
    v *= 1.0 - leaf_weight * {"coconut": 0.075, "date": 0.12, "fan": 0.14, "foxtail": 0.18}.get(family, 0.10)

    # Geometry-derived trunk UV footprint plus a color gate.  This avoids the two
    # failure modes seen in probes: hue-only correction missed chalky grey-blue
    # foxtail/fan trunks, while global low-saturation correction browned the whole
    # leaf atlas.  Strongly saturated green leaf texels stay protected even if a
    # crown triangle crosses the central-axis trunk selection.  The rasterized UV
    # footprint is mirrored at lower strength because glTF/image row conventions
    # differ across toolchain round-trips; both possible bark-strip orientations
    # therefore receive the same physical correction.
    if trunk_uv_mask is not None:
        geom_mask = np.asarray(Image.fromarray((np.clip(trunk_uv_mask, 0, 1) * 255).astype(np.uint8), mode="L").resize((v.shape[1], v.shape[0]), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    else:
        yy = np.linspace(0.0, 1.0, v.shape[0], dtype=np.float32)[:, None]
        geom_mask = np.clip((yy - 0.79) / 0.17, 0.0, 1.0) * 0.35
    pale_fibrous = ((v > 96.0) & (s < 128.0)).astype(np.float32)
    warm_bark = ((h >= 8.0) & (h <= 46.0) & (s > 28.0) & (v > 82.0)).astype(np.float32)
    strong_green_leaf = ((h >= 43.0) & (h <= 112.0) & (s > 104.0)).astype(np.float32)
    eligible = np.maximum(pale_fibrous, warm_bark) * (1.0 - strong_green_leaf * 0.88)
    bark_weight = geom_mask * eligible * 0.96
    # Several scan trunks (most visibly foxtail) use long pale horizontal fiber
    # strips at the lower edge of the photogrammetry atlas.  Those strips are not
    # always recovered from the fused/leaning geometry selection, so add a narrow
    # spatially constrained supplement: only bright, low-saturation pixels in the
    # bottom atlas band.  Green leaf strips and the rest of the foliage atlas remain
    # protected, while unused padding can be corrected harmlessly.
    yy = np.linspace(0.0, 1.0, v.shape[0], dtype=np.float32)[:, None]
    lower_band = np.clip((yy - 0.80) / 0.16, 0.0, 1.0)
    pale_strip = ((v > 108.0) & (s < 105.0)).astype(np.float32)
    bark_weight = np.maximum(bark_weight, lower_band * pale_strip * 0.90)
    bark_weight = np.clip(bark_weight, 0.0, 0.95)
    # Remap rather than merely darken: the scan's luminance fiber contrast survives,
    # but the hue/value become grey-brown coconut bark instead of pale plastic.
    bark_target_v = 58.0 + np.clip(v - 95.0, 0.0, 95.0) * 0.22
    v = v * (1.0 - bark_weight) + bark_target_v * bark_weight
    h = h * (1.0 - bark_weight * 0.88) + 25.0 * bark_weight * 0.88
    s = s * (1.0 - bark_weight * 0.35) + 64.0 * bark_weight * 0.35

    corrected = Image.fromarray(
        np.stack([np.clip(h, 0, 255), np.clip(s, 0, 255), np.clip(v, 0, 255)], axis=-1).astype(np.uint8),
        mode="HSV",
    ).convert("RGB")

    # Preserve real scan vein/fiber detail while adding a minute warm/highlit edge
    # response.  The high-pass is scan-derived; it is not synthetic speckle.
    arr = np.asarray(corrected, dtype=np.float32)
    lum = arr.mean(axis=2)
    low = np.asarray(Image.fromarray(lum.astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(1.4)), dtype=np.float32)
    high = lum - low
    arr += np.clip(high / 10.0, -0.25, 0.42)[:, :, None] * np.array([5.0, 6.0, 2.0], dtype=np.float32)[None, None, :]
    corrected = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    corrected = ImageEnhance.Contrast(corrected).enhance(1.045)
    return corrected.filter(ImageFilter.UnsharpMask(radius=0.9, percent=25, threshold=3))


def _round10_foliage_orm(orm: Image.Image, diffuse: Image.Image) -> Image.Image:
    """Cavity/roughness-correct scan ORM for foliage in GL Compatibility."""
    arr = np.asarray(orm.convert("RGB"), dtype=np.float32)
    diff = np.asarray(diffuse.convert("L").resize(orm.size, Image.Resampling.BILINEAR), dtype=np.float32)
    low = np.asarray(Image.fromarray(diff.astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(1.8)), dtype=np.float32)
    cavity = np.clip((low - diff) * 0.28, 0.0, 22.0)
    arr[:, :, 0] = np.minimum(arr[:, :, 0], 255.0 - cavity)
    arr[:, :, 1] = np.maximum(arr[:, :, 1], 232.0)  # matte leaf fiber, not glossy plastic
    arr[:, :, 2] = np.minimum(arr[:, :, 2], 3.0)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")


def build_scan_palm_round10_variant(source_name: str, out_name: str, family: str, use: str,
                                    recommended_range: str) -> dict:
    src = OUT / source_name
    if not src.exists():
        raise FileNotFoundError(f"missing realistic scan palm {src}")
    gltf, blob = env8.read_glb(src)
    replacements: dict[int, bytes] = {}
    original_diffuse: Image.Image | None = None

    for image in gltf.get("images", []):
        if image.get("name") != "diffuse":
            continue
        view_index = int(image["bufferView"])
        view = gltf["bufferViews"][view_index]
        off = view.get("byteOffset", 0)
        original_diffuse = Image.open(BytesIO(blob[off:off + int(view["byteLength"])])).convert("RGB")
    if original_diffuse is None:
        raise RuntimeError(f"{source_name}: diffuse payload missing")

    trunk_uv_mask = _scan_trunk_uv_mask(src, original_diffuse.size)
    if float(trunk_uv_mask.mean()) < 0.00002:
        raise RuntimeError(f"{source_name}: geometric trunk UV mask is empty")

    corrected_diffuse: Image.Image | None = None
    for image in gltf.get("images", []):
        name = image.get("name")
        if name not in {"diffuse", "orm"}:
            continue
        view_index = int(image["bufferView"])
        view = gltf["bufferViews"][view_index]
        off = view.get("byteOffset", 0)
        decoded = Image.open(BytesIO(blob[off:off + int(view["byteLength"])])).convert("RGB")
        if name == "diffuse":
            corrected_diffuse = _round10_foliage_grade(decoded, family=family, trunk_uv_mask=trunk_uv_mask)
            replacements[view_index] = _jpeg_bytes(corrected_diffuse, quality=88)
        else:
            processed = _round10_foliage_orm(decoded, original_diffuse)
            replacements[view_index] = _jpeg_bytes(processed, quality=90)

    for material in gltf.get("materials", []):
        material["doubleSided"] = True
        # A tiny non-textured leaf-scatter floor prevents thin scan leaflets from
        # turning into pure black shapes when seen against the warm key.  It is far
        # below bloom/emissive-sign intensity and is explicitly not a glow effect.
        material["emissiveFactor"] = [0.010, 0.015, 0.004]

    gltf.setdefault("asset", {})["generator"] = "sri-lanka-driving-sim round-10 scan palm material variant"
    gltf["asset"]["extras"] = {
        "round10Derivative": "olive scan preservation, foliage shadow/translucency lift, hot highlight knee, bark exposure correction, ORM cavity/roughness floor, doubleSided, 1-1.5% leaf scatter floor",
        "sourceAsset": source_name,
        "sourceSha256": hashlib.sha256(src.read_bytes()).hexdigest(),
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
        "dimensions_m": [round(float(v), 3) for v in dims],
        "embedded_images": len(parsed.get("images", [])),
        "materials": len(parsed.get("materials", [])),
        "license": "CC0 1.0 / public domain (Mint.gg scan derivative)",
        "validation": {
            "tangent_attributes_preserved": True,
            "ground_min_y_m": round(min_y, 5),
            "material_scatter_floor": material.get("emissiveFactor"),
            "runtime_albedo_multiplier": "not required; do not stack with round-8 runtime or material corrections",
        },
    }
    (OUT / (Path(out_name).stem + ".variant.json")).write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"{out_name}: dims={[round(float(v), 2) for v in dims]} images={metadata['embedded_images']} tangents=yes size={out.stat().st_size/1024:.0f}KiB")
    return metadata


# ---------------------------------------------------------------------------
# Solid geometry ecology helpers (not broad alpha cards)
# ---------------------------------------------------------------------------

class _RibbonBatch:
    def __init__(self, material):
        self.material = material
        self.verts: list[list[float]] = []
        self.faces: list[list[int]] = []
        self.uvs: list[list[float]] = []

    def add_blade(self, base: tuple[float, float, float], yaw: float, height: float,
                  lean: float, curve: float, width: float, rng: np.random.Generator) -> None:
        stations = 5
        out = np.array([math.cos(yaw), 0.0, math.sin(yaw)], dtype=np.float64)
        side = np.array([-math.sin(yaw), 0.0, math.cos(yaw)], dtype=np.float64)
        base_v = np.asarray(base, dtype=np.float64)
        idx = len(self.verts)
        phase = float(rng.uniform(-0.5, 0.5))
        for i in range(stations + 1):
            t = i / stations
            horizontal = out * (lean * (t ** 1.35) + curve * math.sin(math.pi * t + phase) * 0.28)
            center = base_v + horizontal + np.array([0.0, height * t, 0.0])
            # Strong base taper and pointed tip.  Width is real geometry, so mipmaps
            # cannot collapse blades into black rectangular cards.
            half = width * max((1.0 - t) ** 0.82, 0.025) * 0.5
            self.verts.extend([(center - side * half).tolist(), (center + side * half).tolist()])
            self.uvs.extend([[0.0, t], [1.0, t]])
        for i in range(stations):
            a = idx + i * 2
            self.faces.extend([[a, a + 2, a + 3], [a, a + 3, a + 1]])

    def build(self) -> trimesh.Trimesh:
        mesh = trimesh.Trimesh(
            vertices=np.asarray(self.verts, dtype=np.float64),
            faces=np.asarray(self.faces, dtype=np.int64),
            process=False,
        )
        mesh.visual = trimesh.visual.TextureVisuals(uv=np.asarray(self.uvs, dtype=np.float64), material=self.material)
        return mesh


def _cylinder_between(a: np.ndarray, b: np.ndarray, radius: float, material, sections: int = 7) -> trimesh.Trimesh:
    seg = b - a
    length = float(np.linalg.norm(seg))
    if length < 1e-5:
        raise ValueError("zero-length cylinder")
    cyl = trimesh.creation.cylinder(radius=radius, height=length, sections=sections)
    direction = seg / length
    zaxis = np.array([0.0, 0.0, 1.0])
    axis = np.cross(zaxis, direction)
    if np.linalg.norm(axis) > 1e-5:
        angle = math.acos(float(np.clip(np.dot(zaxis, direction), -1.0, 1.0)))
        cyl.apply_transform(trimesh.transformations.rotation_matrix(angle, axis))
    elif np.dot(zaxis, direction) < 0:
        cyl.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [1, 0, 0]))
    cyl.apply_translation((a + b) / 2.0)
    cyl.visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(cyl.vertices), 2)), material=material)
    return cyl


def _leaf_litter_patch(x: float, z: float, yaw: float, width: float, material, seed: int) -> trimesh.Trimesh:
    patch = env7._irregular_patch(width * 0.55, width * 0.36, material, seed, segments=24)
    patch.apply_transform(trimesh.transformations.rotation_matrix(yaw, [0, 1, 0]))
    patch.apply_translation((x, 0.012, z))
    return patch


def build_dense_verge_ecology_strip(filename: str, seed: int, *, rail: bool = False) -> dict:
    """4m close verge strip with continuous skin, solid grass geometry, litter,
    stones and roots.  Unlike repeated billboard tufts, grass is hundreds of real
    narrow tapered ribbons with organic spacing/height/species variation.
    """
    rng = np.random.default_rng(seed)
    scene = trimesh.Scene()

    skin_tex = "rail_oil_grime_round10.png" if rail else "verge_ground_blend_round10.png"
    skin_mat = env7._pbr_material(_tex(skin_tex), alpha_mode="BLEND", double_sided=True, roughness=0.98)
    skin = env7._quad_mesh(4.0, 1.45 if not rail else 1.55, skin_mat, horizontal=True)
    skin.apply_translation((0.0, 0.006, 0.0))
    scene.add_geometry(skin, geom_name="continuous_irregular_ground_skin")

    green_mat = env7._pbr_material(_tex("grass_blade_geometry_round10.png"), double_sided=True, roughness=0.91)
    dry_mat = env7._pbr_material(_tex("dry_grass_blade_geometry_round10.png"), double_sided=True, roughness=0.95)
    green = _RibbonBatch(green_mat)
    dry = _RibbonBatch(dry_mat)
    # Dense clumped turf rather than isolated vertical reeds.  Approximately a
    # thousand low, broad ribbons per 4m module overlap visually; their centers are
    # clustered into irregular tussocks while the continuous stained soil/litter
    # skin fills the gaps.  Height stays mostly ankle-height so silhouettes do not
    # read as reeds at road level.
    green_count = 900 if not rail else 620
    dry_count = 330 if not rail else 240
    clump_count = 24 if not rail else 18
    clumps = []
    for ci in range(clump_count):
        cx = -1.9 + 3.8 * (ci + float(rng.uniform(0.10, 0.90))) / clump_count
        cz = float(np.clip(rng.normal(0.20 if not rail else 0.30, 0.28), -0.55, 0.62))
        clumps.append((cx, cz, float(rng.uniform(0.11, 0.22))))

    def _blade_center(outer_bias: float) -> tuple[float, float, float]:
        # Mostly clumped, with a minority of connector blades so coverage remains
        # continuous rather than a row of separated pom-poms.
        if rng.random() < 0.82:
            cx, cz, spread = clumps[int(rng.integers(0, len(clumps)))]
            x = float(np.clip(cx + rng.normal(0.0, spread * 1.55), -1.96, 1.96))
            z = float(np.clip(cz + rng.normal(0.0, spread), -0.67, 0.67))
        else:
            x = float(rng.uniform(-1.96, 1.96))
            z = float(np.clip(rng.normal(outer_bias, 0.35), -0.67, 0.67))
        return x, 0.0, z

    for i in range(green_count):
        base = _blade_center(0.18 if not rail else 0.28)
        z = base[2]
        height = float(rng.uniform(0.075, 0.31)) * (1.0 + max(z, 0.0) * 0.24)
        yaw = float(rng.uniform(0, math.tau))
        lean = float(rng.uniform(0.06, 0.34))
        curve = float(rng.uniform(-0.20, 0.20))
        width = float(rng.uniform(0.024, 0.052))
        green.add_blade(base, yaw, height, lean, curve, width, rng)
    for i in range(dry_count):
        base = _blade_center(0.24)
        height = float(rng.uniform(0.10, 0.37))
        dry.add_blade(base, float(rng.uniform(0, math.tau)), height,
                      float(rng.uniform(0.08, 0.38)), float(rng.uniform(-0.20, 0.20)),
                      float(rng.uniform(0.014, 0.031)), rng)
    green_mesh = green.build()
    dry_mesh = dry.build()
    scene.add_geometry(green_mesh, geom_name="solid_green_grass_blades")
    scene.add_geometry(dry_mesh, geom_name="solid_dry_grass_blades")

    litter_mat = env7._pbr_material(_tex("leaf_litter_pieces_round10.png"), alpha_mode="MASK", alpha_cutoff=0.16,
                                    double_sided=True, roughness=0.97)
    for i in range(5 if not rail else 3):
        patch = _leaf_litter_patch(float(rng.uniform(-1.7, 1.7)), float(rng.uniform(-0.48, 0.52)),
                                   float(rng.uniform(0, math.tau)), float(rng.uniform(0.45, 0.78)), litter_mat, seed + 20 + i)
        scene.add_geometry(patch, geom_name=f"irregular_leaf_litter_{i}")

    stone_mat = env7._pbr_material(env7._noise_texture(seed + 40, (78 if not rail else 70, 70 if not rail else 68, 60)), roughness=0.98)
    stone_count = 18 if not rail else 54
    for i in range(stone_count):
        x = float(rng.uniform(-1.94, 1.94))
        z = float(rng.uniform(-0.62, 0.64))
        size = float(rng.uniform(0.012, 0.052 if not rail else 0.075))
        rock = env8._small_rock(seed + 100 + i, (size * float(rng.uniform(1.2, 1.8)), size * 0.62, size),
                                (x, 0.0, z), stone_mat)
        scene.add_geometry(rock, geom_name=f"grounded_edge_stone_{i:02d}")

    root_mat = env7._pbr_material(_tex("palm_trunk_rings_round9.png"), roughness=0.95)
    # A few shallow root/branch segments make the verge read physically continuous
    # rather than a clean red plane.  They sit partly embedded in the ground skin.
    for i in range(3):
        sx = float(rng.uniform(-1.6, 1.6))
        sz = float(rng.uniform(0.12, 0.54))
        pts = []
        yaw = float(rng.uniform(0, math.tau))
        length = float(rng.uniform(0.45, 0.9))
        for k in range(4):
            t = k / 3.0
            wig = math.sin(t * math.pi * 1.4 + seed) * 0.08
            pts.append(np.array([sx + math.cos(yaw) * length * t - math.sin(yaw) * wig,
                                 0.018 + 0.018 * math.sin(math.pi * t),
                                 sz + math.sin(yaw) * length * t + math.cos(yaw) * wig]))
        for k in range(3):
            scene.add_geometry(_cylinder_between(pts[k], pts[k + 1], float(rng.uniform(0.014, 0.026)), root_mat, sections=7),
                               geom_name=f"exposed_root_{i}_{k}")

    row = env7._export_scene(scene, filename)
    row.update({
        "use": ("4m rail embankment ecology/ballast-edge strip" if rail else
                "4m dense continuous road verge ecology strip for close/mid hero corridors"),
        "integration_note": "tile continuously end-to-end and slightly overlap/stagger rows in close corridors; alternate yaw-180 flips and small lateral offsets so isolated-strip sparsity never shows; visual-only geometry, no collision",
        "alpha_behavior": "solid opaque ribbon blades avoid the black alpha-card/mipmap artifact; only the irregular litter patches use alpha MASK",
    })
    return row


def _angular_ballast_rock(seed: int, radius_xyz: tuple[float, float, float],
                          center: tuple[float, float, float], material) -> trimesh.Trimesh:
    """Small faceted crushed-stone mesh.  Unlike the round-8 organic pebble helper,
    vertices are duplicated per face so GL lighting exposes crisp angular fracture
    planes rather than smooth cobblestone normals.
    """
    rng = np.random.default_rng(seed)
    base = trimesh.creation.icosphere(subdivisions=1, radius=1.0)
    verts = np.asarray(base.vertices, dtype=np.float32).copy()
    verts *= rng.uniform(0.72, 1.24, size=(len(verts), 1)).astype(np.float32)
    # A few directional shear terms create broken, non-ellipsoidal silhouettes.
    verts[:, 0] += verts[:, 1] * float(rng.uniform(-0.20, 0.20))
    verts[:, 2] += verts[:, 1] * float(rng.uniform(-0.18, 0.18))
    verts[:, 0] *= radius_xyz[0]
    verts[:, 1] *= radius_xyz[1]
    verts[:, 2] *= radius_xyz[2]
    verts[:, 1] -= float(verts[:, 1].min())
    faces = np.asarray(base.faces, dtype=np.int64)
    flat_faces = []
    flat_verts = []
    for tri in faces:
        start = len(flat_verts)
        flat_verts.extend(verts[tri].tolist())
        flat_faces.append([start, start + 1, start + 2])
    mesh = trimesh.Trimesh(vertices=np.asarray(flat_verts, dtype=np.float32),
                           faces=np.asarray(flat_faces, dtype=np.int64), process=False)
    mesh.apply_translation(center)
    uv = np.column_stack([
        np.mod(mesh.vertices[:, 0] / max(radius_xyz[0] * 2.0, 1e-5), 1.0),
        np.mod(mesh.vertices[:, 2] / max(radius_xyz[2] * 2.0, 1e-5), 1.0),
    ])
    mesh.visual = trimesh.visual.TextureVisuals(uv=uv, material=material)
    return mesh


def build_rail_ballast_macro_strip() -> dict:
    rng = np.random.default_rng(10420)
    scene = trimesh.Scene()
    oil_mat = env7._pbr_material(_tex("rail_oil_grime_round10.png"), alpha_mode="BLEND", double_sided=True, roughness=1.0)
    oil = env7._quad_mesh(4.0, 1.34, oil_mat, horizontal=True)
    oil.apply_translation((0.0, 0.004, 0.0))
    scene.add_geometry(oil, geom_name="oil_grime_feather")
    stone_mats = [
        env7._pbr_material(env7._noise_texture(10421, (68, 65, 58)), roughness=0.98),
        env7._pbr_material(env7._noise_texture(10422, (84, 80, 70)), roughness=0.97),
        env7._pbr_material(env7._noise_texture(10423, (51, 49, 45)), roughness=0.99),
    ]
    # Low irregular continuous ballast bed: stones below are partly embedded rather
    # than pebbles floating on a smooth plane.  The scan-derived macro texture carries
    # fine grain while the mesh supplies broad 1-3cm relief visible at road level.
    bed_mat = env7._pbr_material(_tex("rail_ballast_round10_albedo.png"), roughness=0.98)
    nx, nz = 18, 8
    verts = []
    uvs = []
    for iz in range(nz + 1):
        z = -0.67 + 1.34 * iz / nz
        for ix in range(nx + 1):
            x = -2.0 + 4.0 * ix / nx
            bump = (math.sin(ix * 1.73 + iz * 0.61) * 0.5 + math.sin(ix * 0.47 - iz * 1.19) * 0.5)
            jitter = float(rng.uniform(-0.004, 0.004))
            y = 0.012 + 0.010 * bump + jitter
            verts.append([x, y, z])
            uvs.append([ix / nx * 2.0, iz / nz])
    faces = []
    rowlen = nx + 1
    for iz in range(nz):
        for ix in range(nx):
            a = iz * rowlen + ix
            faces.extend([[a, a + rowlen + 1, a + rowlen], [a, a + 1, a + rowlen + 1]])
    bed = trimesh.Trimesh(vertices=np.asarray(verts), faces=np.asarray(faces), process=False)
    bed.visual = trimesh.visual.TextureVisuals(uv=np.asarray(uvs), material=bed_mat)
    scene.add_geometry(bed, geom_name="continuous_irregular_ballast_bed")

    # Larger foreground stones plus smaller filler.  Individual angular silhouettes
    # are deliberately visible at road level, with their bases slightly embedded.
    for i in range(188):
        x = float(rng.uniform(-1.96, 1.96))
        z = float(rng.uniform(-0.61, 0.61))
        # Crushed railway ballast is only a few centimetres across.  These values
        # are semi-axis radii; using the older organic helper's inputs as radii
        # made 20-30cm cobbles rather than dense angular aggregate.
        size = float(rng.uniform(0.012, 0.034))
        mat = stone_mats[int(rng.integers(0, len(stone_mats)))]
        rock = _angular_ballast_rock(10430 + i,
                                     (size * float(rng.uniform(1.15, 1.75)),
                                      size * float(rng.uniform(0.48, 0.76)),
                                      size * float(rng.uniform(0.85, 1.25))),
                                     (x, -0.006, z), mat)
        scene.add_geometry(rock, geom_name=f"angular_ballast_{i:02d}")
    # Sparse dry weeds along the outer edge rather than a repeated grass row.
    dry_mat = env7._pbr_material(_tex("dry_grass_blade_geometry_round10.png"), double_sided=True, roughness=0.95)
    batch = _RibbonBatch(dry_mat)
    for i in range(46):
        batch.add_blade((float(rng.uniform(-1.9, 1.9)), 0.0, float(rng.uniform(0.38, 0.67))),
                        float(rng.uniform(0, math.tau)), float(rng.uniform(0.15, 0.42)),
                        float(rng.uniform(0.04, 0.24)), float(rng.uniform(-0.12, 0.12)),
                        float(rng.uniform(0.010, 0.021)), rng)
    scene.add_geometry(batch.build(), geom_name="sparse_ballast_edge_weeds")
    row = env7._export_scene(scene, "rail_ballast_macro_detail_strip_round10.glb")
    row.update({
        "use": "4m close railway ballast strip with angular stones, oil grime and sparse weeds; pairs with rail_ballast_round10 PBR texture",
        "integration_note": "use only at hero/crossing distances; alternate flipped strips to hide repetition",
    })
    return row


def build_shoulder_curb_transition_strip() -> dict:
    """Chipped curb/shoulder transition module with irregular concrete segments,
    dust feather and grass invasion -- targets the abrupt geometric road/sidewalk
    transition critic finding.
    """
    rng = np.random.default_rng(10500)
    scene = trimesh.Scene()
    concrete = env7._pbr_material(_tex("curb_chipped_concrete_round10.png"), roughness=0.94)
    x = -1.95
    idx = 0
    while x < 1.92:
        length = float(rng.uniform(0.38, 0.56))
        height = float(rng.uniform(0.13, 0.17))
        depth = float(rng.uniform(0.16, 0.20))
        block = env7._uv_box((length, height, depth), (x + length * 0.5, height * 0.5, 0.0), concrete)
        block.apply_transform(trimesh.transformations.rotation_matrix(float(rng.uniform(-0.018, 0.018)), [0, 1, 0]))
        # Small vertical registration errors are deliberate weathered curb settling,
        # but stay within millimetres so integration remains clean.
        block.apply_translation((0.0, float(rng.uniform(-0.004, 0.006)), float(rng.uniform(-0.006, 0.006))))
        scene.add_geometry(block, geom_name=f"settled_curb_block_{idx:02d}")
        x += length + float(rng.uniform(0.006, 0.018))
        idx += 1
    shoulder_mat = env7._pbr_material(_tex("shoulder_transition_round10.png"), alpha_mode="BLEND", double_sided=True, roughness=1.0)
    shoulder = env7._quad_mesh(4.0, 0.72, shoulder_mat, horizontal=True)
    shoulder.apply_translation((0.0, 0.006, -0.48))
    scene.add_geometry(shoulder, geom_name="dusty_asphalt_shoulder_feather")
    green_mat = env7._pbr_material(_tex("grass_blade_geometry_round10.png"), double_sided=True, roughness=0.92)
    dry_mat = env7._pbr_material(_tex("dry_grass_blade_geometry_round10.png"), double_sided=True, roughness=0.95)
    green = _RibbonBatch(green_mat)
    dry = _RibbonBatch(dry_mat)
    for i in range(58):
        bx = float(rng.uniform(-1.95, 1.95))
        bz = float(rng.uniform(0.07, 0.25))
        batch = green if rng.random() < 0.68 else dry
        batch.add_blade((bx, 0.0, bz), float(rng.uniform(0, math.tau)), float(rng.uniform(0.10, 0.34)),
                        float(rng.uniform(0.02, 0.18)), float(rng.uniform(-0.08, 0.08)),
                        float(rng.uniform(0.011, 0.021)), rng)
    scene.add_geometry(green.build(), geom_name="curb_crack_green_blades")
    scene.add_geometry(dry.build(), geom_name="curb_crack_dry_blades")
    row = env7._export_scene(scene, "curb_shoulder_transition_strip_round10.glb")
    row.update({
        "use": "4m chipped curb and dusty shoulder transition module for close road-level frames",
        "integration_note": "align local X along curb; shoulder feather extends toward local -Z asphalt and grass toward +Z verge/sidewalk",
    })
    return row


# ---------------------------------------------------------------------------
# Scan-palm crown reinforcement overlays
# ---------------------------------------------------------------------------

def build_scan_crown_reinforcement(filename: str, seed: int, crown_size: float,
                                   frond_count: int) -> dict:
    """Small opaque pinnate-leaflet crown overlay for close scan palms.

    The scans remain the primary hero vegetation.  This module is deliberately only
    a partial crown (fewer/shorter fronds than the standalone round-9 palm): it fills
    the sparse central silhouettes visible in fused photogrammetry without turning
    the tree back into a fully procedural palm.  Narrow folded geometry cannot mip
    into a black fan card.
    """
    rng = np.random.default_rng(seed)
    leaf_mat = env7._pbr_material(env9._tex("palm_leaflet_vein_round9.png"),
                                  double_sided=True, roughness=0.93, metallic=0.0)
    dead_mat = env7._pbr_material(env9._tex("palm_leaflet_dead_round9.png"),
                                  double_sided=True, roughness=0.96, metallic=0.0)
    leaf_builder = env9._MeshBuilder(leaf_mat)
    dead_builder = env9._MeshBuilder(dead_mat)
    origin = np.array([0.0, 0.0, 0.0])
    yaw_offset = float(rng.uniform(0.0, math.tau))
    for fi in range(frond_count):
        frac = fi / frond_count
        yaw = yaw_offset + frac * math.tau + float(rng.uniform(-0.22, 0.22))
        layer = (fi % 3) / 2.0
        pitch = math.radians(float(rng.uniform(5.0, 22.0)) + layer * float(rng.uniform(15.0, 34.0)))
        length = crown_size * float(rng.uniform(0.72, 0.96)) * (1.0 - layer * 0.10)
        droop = float(rng.uniform(1.05, 1.58)) - layer * 0.24
        local_origin = origin + np.array([
            float(rng.uniform(-0.045, 0.045)),
            float(rng.uniform(-0.015, 0.075)),
            float(rng.uniform(-0.045, 0.045)),
        ])
        pts, tan = env9._frond_curve(local_origin, yaw, pitch, length, droop, stations=15)
        env9._add_rachis(leaf_builder, pts, tan, base_width=float(rng.uniform(0.015, 0.021)))
        env9._add_leaflets(leaf_builder, pts, tan, rng, dead=False,
                           density=float(rng.uniform(0.64, 0.80)),
                           leaflet_len_scale=float(rng.uniform(0.62, 0.82)))
    # One sparse brown under-frond supplies the occlusion/color transition seen at
    # real coconut crowns, without hiding the scan's existing trunk or nuts.
    yaw = float(rng.uniform(0.0, math.tau))
    pts, tan = env9._frond_curve(origin + np.array([0.0, -0.035, 0.0]), yaw,
                                 math.radians(-5.0), crown_size * 0.58, 2.25, stations=10)
    env9._add_rachis(dead_builder, pts, tan, base_width=0.014)
    env9._add_leaflets(dead_builder, pts, tan, rng, dead=True,
                       density=0.42, leaflet_len_scale=0.62)

    meshes = [leaf_builder.build(), dead_builder.build()]
    min_y = min(float(m.vertices[:, 1].min()) for m in meshes)
    lift = max(0.0, -min_y)
    for mesh in meshes:
        mesh.vertices[:, 1] += lift
        _ = mesh.vertex_normals
    scene = trimesh.Scene()
    scene.add_geometry(meshes[0], geom_name="sparse_live_pinnate_reinforcement")
    scene.add_geometry(meshes[1], geom_name="single_dead_transition_frond")
    row = env7._export_scene(scene, filename)
    row.update({
        "use": "optional sparse solid-leaflet crown reinforcement overlay for round10_backlit scan palms in close hero frames",
        "crown_center_local_y_m": round(lift, 3),
        "integration_note": "align local crown center (0,crown_center_local_y,0) with the scan palm crown; use at most one overlay per close palm, vary yaw/scale 0.75-1.05, omit in mid/far views where scans already read adequately",
        "alpha_behavior": "opaque narrow folded leaflet geometry; no alpha fan cards or black mipmap silhouette",
    })
    return row


# ---------------------------------------------------------------------------
# Contact/grime cards
# ---------------------------------------------------------------------------

def build_contact_cards() -> list[dict]:
    specs = [
        ("vehicle_contact_shadow_card_round10.glb", 2.8, 1.45, "vehicle_contact_shadow_round10.png",
         "irregular broken-edge vehicle underside contact occlusion; tire pressure points dominate"),
        ("pedestrian_contact_shadow_card_round10.glb", 0.62, 0.62, "pedestrian_contact_shadow_round10.png",
         "small two-foot pedestrian contact occlusion for walkers/waiting passengers"),
        ("train_bogie_contact_shadow_card_round10.glb", 4.2, 1.05, "train_bogie_contact_shadow_round10.png",
         "long rail/bogie contact occlusion with localized wheel pressure points"),
        ("architecture_base_grime_card_round10.glb", 4.0, 0.72, "architecture_base_grime_round10.png",
         "vertical/horizontal base grime card for scan architecture foundations and curb lines"),
        ("palm_base_contact_card_round10.glb", 1.7, 1.7, "palm_base_contact_round10.png",
         "irregular palm-base contact/organic accumulation ring for scan palms"),
    ]
    rows = []
    for filename, width, depth, texture, use in specs:
        # Architecture grime is often vertical, but export it horizontal as a thin
        # receiver-neutral card; integration can rotate upright when needed.
        row = env7._ground_card(filename, width, depth, texture, use)
        row["round10_note"] = "broken-edge erosion/noise modulation; use restrained opacity and millimetre offsets to avoid pasted decal edges"
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Physical facade-depth pieces
# ---------------------------------------------------------------------------

def _corrugated_panel(width: float, projection: float, high_y: float, drop: float, material) -> trimesh.Trimesh:
    nx = 32
    verts = []
    uvs = []
    for ix in range(nx + 1):
        x = -width / 2 + width * ix / nx
        rib = math.sin(ix / nx * math.tau * 18.0) * 0.012
        for iz in range(2):
            z = projection * iz
            y = high_y - drop * iz + rib
            verts.append([x, y, z])
            uvs.append([ix / nx * width / 0.55, iz])
    faces = []
    for ix in range(nx):
        a = ix * 2
        faces.extend([[a, a + 2, a + 3], [a, a + 3, a + 1]])
    mesh = trimesh.Trimesh(vertices=np.asarray(verts), faces=np.asarray(faces), process=False)
    mesh.visual = trimesh.visual.TextureVisuals(uv=np.asarray(uvs), material=material)
    return mesh


def build_corrugated_awning() -> dict:
    scene = trimesh.Scene()
    metal = env7._pbr_material(_tex("corrugated_awning_metal_round10.png"), double_sided=True, roughness=0.62, metallic=0.32)
    dark_metal = env7._pbr_material(env7._noise_texture(10610, (54, 56, 52), rust=True), roughness=0.72, metallic=0.45)
    panel = _corrugated_panel(2.65, 0.86, 2.48, 0.27, metal)
    scene.add_geometry(panel, geom_name="corrugated_sloped_sheet")
    fascia = env7._uv_box((2.70, 0.12, 0.045), (0.0, 2.19, 0.87), dark_metal)
    scene.add_geometry(fascia, geom_name="rusted_front_fascia")
    rear = env7._uv_box((2.68, 0.075, 0.04), (0.0, 2.48, 0.015), dark_metal)
    scene.add_geometry(rear, geom_name="wall_attachment_flashing")
    # Simple triangular-looking support rods beneath both ends.
    for side in (-1, 1):
        x = side * 1.08
        scene.add_geometry(_cylinder_between(np.array([x, 2.16, 0.79]), np.array([x, 1.84, 0.08]), 0.018, dark_metal, sections=8),
                           geom_name=f"diagonal_support_{side}")
        scene.add_geometry(_cylinder_between(np.array([x, 1.84, 0.08]), np.array([x, 2.43, 0.08]), 0.016, dark_metal, sections=8),
                           geom_name=f"wall_brace_{side}")
    row = env7._export_scene(scene, "corrugated_shop_awning_round10.glb")
    row.update({
        "use": "physical corrugated metal shop awning for scan/procedural facades; adds depth, shadow rhythm and tropical wear",
        "integration_note": "wall plane is local z=0, projection extends toward +Z; scale width modestly per shop bay and overlap adjacent modules",
    })
    return row


def build_wire_bundle() -> dict:
    scene = trimesh.Scene()
    metal = env7._pbr_material(env7._noise_texture(10640, (38, 40, 39)), roughness=0.66, metallic=0.45)
    ceramic = env7._pbr_material(env7._noise_texture(10641, (172, 164, 145)), roughness=0.82)
    boxmat = env7._pbr_material(env7._noise_texture(10642, (76, 82, 76), rust=True), roughness=0.72, metallic=0.28)
    # Three catenary spans across 7m with subtly different sag and height.
    parts = []
    for wi, (sag, zoff, ybase) in enumerate(((0.34, 0.0, 5.35), (0.48, 0.055, 5.22), (0.27, -0.045, 5.52))):
        samples = 26
        pts = []
        for i in range(samples + 1):
            t = i / samples
            pts.append(np.array([-3.5 + 7.0 * t, ybase - sag * math.sin(math.pi * t), zoff]))
        for i in range(samples):
            parts.append(_cylinder_between(pts[i], pts[i + 1], 0.010 if wi != 1 else 0.013, metal, sections=6))
    # Vertical service drops and a small weathered junction box near the right end.
    for x, z, top, bottom in ((2.85, 0.0, 5.28, 3.65), (3.12, 0.04, 5.40, 3.82)):
        parts.append(_cylinder_between(np.array([x, top, z]), np.array([x + 0.04, bottom, z]), 0.010, metal, sections=6))
    junction = env7._uv_box((0.25, 0.34, 0.10), (3.16, 3.70, 0.03), boxmat)
    parts.append(junction)
    for x in (-3.45, 3.45):
        for z in (0.0, 0.055, -0.045):
            ins = trimesh.creation.cylinder(radius=0.035, height=0.075, sections=10)
            ins.apply_transform(trimesh.transformations.rotation_matrix(math.pi * 0.5, [1, 0, 0]))
            ins.apply_translation((x, 5.34, z))
            ins.visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(ins.vertices), 2)), material=ceramic)
            parts.append(ins)
    scene.add_geometry(trimesh.util.concatenate(parts), geom_name="service_wire_bundle")
    row = env7._export_scene(scene, "facade_service_wire_bundle_round10.glb")
    row.update({
        "use": "7m sagging service-wire bundle with drops, insulators and junction box for shallow streetscape depth",
        "integration_note": "span across shopfronts/poles at 5.2-5.5m; scale X modestly per span and avoid crossing the driving lane at low height",
    })
    return row


# ---------------------------------------------------------------------------
# Exposure-safe additional scan architecture variants
# ---------------------------------------------------------------------------

def build_architecture_round10_variant(source_name: str, out_name: str, use: str,
                                       warmth: float, contrast: float) -> dict:
    """Create a scan-architecture variation with clipping/cavity correction and a
    slight deterministic color-family shift so repeated rows do not read as clones.
    Geometry/accessors/tangents remain bit-identical.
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
            hot = np.clip((lum - 172.0) / 83.0, 0.0, 1.0)
            arr *= (1.0 - hot * 0.28)[:, :, None]
            # Tiny warm/cool family shift breaks obvious scan repetition without
            # repainting the asset into a new/implausible building.
            arr[:, :, 0] *= 1.0 + warmth * 0.025
            arr[:, :, 2] *= 1.0 - warmth * 0.018
            corrected = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
            corrected = ImageEnhance.Contrast(corrected).enhance(contrast)
            corrected = corrected.filter(ImageFilter.UnsharpMask(radius=1.0, percent=24, threshold=3))
            replacements[view_index] = _jpeg_bytes(corrected, quality=88)
        else:
            if diffuse_lum is not None and diffuse_size == decoded.size:
                lum8 = diffuse_lum.astype(np.uint8)
                low = np.asarray(Image.fromarray(lum8, mode="L").filter(ImageFilter.GaussianBlur(2.2)), dtype=np.float32)
                cavity = np.clip((low - diffuse_lum) * 0.24, 0.0, 20.0)
                arr[:, :, 0] = np.minimum(arr[:, :, 0], 255.0 - cavity)
            arr[:, :, 1] = np.maximum(arr[:, :, 1], 218.0)
            arr[:, :, 2] = np.minimum(arr[:, :, 2], 4.0)
            bio = BytesIO()
            Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB").save(bio, format="JPEG", quality=90, optimize=True)
            replacements[view_index] = bio.getvalue()
    gltf.setdefault("asset", {})["generator"] = "sri-lanka-driving-sim round-10 architecture scan variation"
    gltf["asset"]["extras"] = {
        "round10Derivative": "white-clip knee compression, scan cavity, roughness floor, subtle color-family variation",
        "sourceAsset": source_name,
        "sourceSha256": hashlib.sha256(src.read_bytes()).hexdigest(),
        "license": "CC0 1.0 / public domain (Mint.gg scan derivative)",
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
# Manifest / validation
# ---------------------------------------------------------------------------

def validate_round10_textures() -> list[dict]:
    names = [
        "asphalt_macro_round10_albedo.png", "asphalt_macro_round10_normal.png",
        "asphalt_macro_round10_roughness.png", "asphalt_macro_round10_ao.png",
        "wheel_polish_macro_roughness_round10.png",
        "rail_ballast_round10_albedo.png", "rail_ballast_round10_normal.png",
        "rail_ballast_round10_roughness.png", "rail_ballast_round10_ao.png",
        "rail_oil_grime_round10.png", "verge_ground_blend_round10.png",
        "shoulder_transition_round10.png", "grass_blade_geometry_round10.png",
        "dry_grass_blade_geometry_round10.png", "leaf_litter_pieces_round10.png",
        "curb_chipped_concrete_round10.png", "corrugated_awning_metal_round10.png",
        "corrugated_awning_metal_round10_normal.png", "vehicle_contact_shadow_round10.png",
        "pedestrian_contact_shadow_round10.png", "train_bogie_contact_shadow_round10.png",
        "architecture_base_grime_round10.png", "palm_base_contact_round10.png",
    ]
    rows = []
    for name in names:
        path = WORLD_TEX / name
        if not path.exists():
            raise FileNotFoundError(f"round-10 texture missing: {path}")
        img = Image.open(path)
        arr = np.asarray(img.convert("RGBA"), dtype=np.uint8)
        rows.append({
            "output": f"assets/textures/world/{name}",
            "size": list(img.size),
            "alpha_mean": round(float(arr[:, :, 3].mean() / 255.0), 4),
            "license": "procedural or ambientCG-CC0 scan-derived project texture",
        })
    return rows


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    WORLD_TEX.mkdir(parents=True, exist_ok=True)
    texture_gen.generate_round10_environment_inputs(1024)

    palm_rows = []
    for source, out_name, family, use, recommended_range in (
        ("coconut_palm_realistic_a.glb", "coconut_palm_realistic_a_round10_backlit.glb", "coconut",
         "primary close/mid 11m coconut scan palm with foliage shadow/translucency-safe material correction",
         "close hero approved in the xvfb probe, especially with one sparse crown-reinforcement overlay"),
        ("coconut_palm_realistic_b.glb", "coconut_palm_realistic_b_round10_backlit.glb", "coconut",
         "secondary coconut scan palm variant with corrected backlight and roughness response",
         "selective close use only when reinforced/occluded; otherwise midrange diversity"),
        ("date_palm_realistic.glb", "date_palm_realistic_round10_backlit.glb", "date",
         "date-palm scan diversity for tropical rows without procedural ribbon silhouettes",
         "mid/deep layered vegetation; not a close hero replacement because the fused fronds remain broad"),
        ("fan_palm_realistic.glb", "fan_palm_realistic_round10_backlit.glb", "fan",
         "fan-palm scan variant for lower canopy layering; corrected to avoid black backlit fans",
         "mid/deep understory or occluded use only; fused fan blades remain too broad for clean close hero framing"),
        ("foxtail_palm_midground.glb", "foxtail_palm_midground_round10_backlit.glb", "foxtail",
         "midground foxtail palm scan variant with stronger fluorescent-green correction",
         "mid/deep vegetation only; smooth pale scan trunk and broad fused leaf pads remain visible at close range"),
    ):
        palm_rows.append(build_scan_palm_round10_variant(source, out_name, family, use, recommended_range))

    entries: list[dict] = []
    entries.append(build_dense_verge_ecology_strip("verge_ecology_dense_strip_round10_a.glb", 10310, rail=False))
    entries.append(build_dense_verge_ecology_strip("verge_ecology_dense_strip_round10_b.glb", 10311, rail=False))
    entries.append(build_dense_verge_ecology_strip("rail_embankment_ecology_strip_round10.glb", 10312, rail=True))
    entries.append(build_rail_ballast_macro_strip())
    entries.append(build_shoulder_curb_transition_strip())
    entries.extend(build_contact_cards())
    entries.append(build_corrugated_awning())
    entries.append(build_wire_bundle())
    entries.append(build_scan_crown_reinforcement("scan_palm_crown_reinforcement_round10_a.glb", 10710, 2.15, 8))
    entries.append(build_scan_crown_reinforcement("scan_palm_crown_reinforcement_round10_b.glb", 10711, 1.78, 7))

    architecture_rows = []
    for source, out_name, use, warmth, contrast in (
        ("streetscape_corner_grocery_store.glb", "streetscape_corner_grocery_round10_corrected.glb",
         "exposure-safe corner grocery scan variation for dominant Pettah/shopfront hero frontage", 0.6, 1.055),
        ("streetscape_small_retail_shop.glb", "streetscape_small_retail_round10_corrected.glb",
         "small retail scan variation with clipping/cavity correction for street-level diversity", -0.3, 1.045),
        ("streetscape_roadside_dhaba.glb", "streetscape_dhaba_round10_corrected.glb",
         "roadside food/tea architecture scan variation suited to Sri Lankan verges", 0.9, 1.05),
        ("streetscape_downtown_storefront_row.glb", "streetscape_downtown_row_round10_corrected.glb",
         "long storefront scan variation for midground/background rows without clone repetition", -0.6, 1.06),
        ("streetscape_open_air_market.glb", "streetscape_open_market_round10_corrected.glb",
         "open market scan variation for Ja-Ela/Pettah midground market density", 0.2, 1.04),
    ):
        try:
            architecture_rows.append(build_architecture_round10_variant(source, out_name, use, warmth, contrast))
        except FileNotFoundError as exc:
            print(f"skip architecture variant: {exc}")

    textures = validate_round10_textures()

    manifest = {
        "generated_by": "tools/build_environment_round10_assets.py",
        "license_summary": "Round-10 procedural meshes/textures are original project-generated/CC0-compatible; scan palm and architecture variants are embedded-payload derivatives of staged Mint.gg CC0 GLBs. Asphalt/ballast variants derive from ambientCG CC0 scan textures already used by the project. No reference-image pixels, copyrighted artwork, non-commercial assets, or runtime albedo multipliers.",
        "round10_scan_palms": palm_rows,
        "round10_assets": entries,
        "round10_architecture_variants": architecture_rows,
        "texture_inputs": textures,
        "integration_priorities": [
            "Use coconut_palm_realistic_a_round10_backlit as the validated close hero scan palm (optionally with one crown reinforcement). Coconut B is selective close/mid only when reinforced or occluded; date/fan/foxtail round10 variants are explicitly mid/deep layered vegetation because their fused broad-frond scan geometry still shows at close range. Procedural fan/ribbon palms should remain distant silhouettes only.",
            "Do not stack these scan variants with round-8 olive variants or any runtime albedo multiplier. Choose one source derivative per placement family.",
            "scan_palm_crown_reinforcement_round10_* is an optional sparse opaque-leaflet overlay for close scan crowns only: align its marked crown-center height with the scan crown, use one per hero palm at most, and omit it in mid/far views so photogrammetry remains dominant.",
            "verge_ecology_dense_strip_round10_* uses solid narrow ribbon grass geometry, not alpha-card tufts, so blades cannot mip into black rectangles. Tile/flipped-jitter it along close hero road edges, with scan banana/bamboo/fern undergrowth behind it.",
            "rail_embankment_ecology_strip_round10 plus rail_ballast_macro_detail_strip_round10 and rail_ballast_round10_* PBR textures target the smooth railway/verge critic finding; keep them near the crossing/hero railway view only.",
            "asphalt_macro_round10_* is a full replacement close-range asphalt PBR family with stronger aggregate normal/roughness and sparse cracking. wheel_polish_macro_roughness_round10 is a directional integration blend map, not baked lane paint.",
            "vehicle/pedestrian/train/palm/architecture contact cards are broken-edge local occlusion, not broad blob shadows. Use millimetre offsets and restrained opacity; they are especially important because GL Compatibility lacks SSAO.",
            "curb_shoulder_transition_strip_round10 supplies chipped curb geometry plus dusty shoulder/grass invasion to soften abrupt road/sidewalk transitions.",
            "corrugated_shop_awning_round10 and facade_service_wire_bundle_round10 are physical depth pieces to layer on scan-dominant storefront rows; combine with existing round9 shutters/drainpipes rather than wallpapering more flat facade textures.",
            "round10 architecture scan variants add subtle color-family/exposure variation while preserving geometry. Prefer scans in hero views and push procedural rectangular rows behind/occluded.",
        ],
        "validation": {
            "scan_payload_integrity": "geometry/accessor bytes and TANGENT attributes preserved; only embedded diffuse/ORM image bytes and material flags/factors changed",
            "grounding": "generated procedural GLBs checked non-empty and min_y >= -0.015m by the shared exporter",
            "alpha": "close grass blades are opaque geometry; alpha MASK limited to litter; contact/grime cards use feathered BLEND alpha",
            "embedded_pbr": "all procedural GLBs embed generated textures; scan variants retain diffuse/normal/ORM embedded payloads",
        },
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"manifest written: {MANIFEST} ({len(entries)} assets, {len(palm_rows)} scan palms, {len(architecture_rows)} architecture variants)")


if __name__ == "__main__":
    main()
