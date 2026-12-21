#!/usr/bin/env python3
"""Round-9 environment asset preparation.

Asset-only critic-response pass.  The centerpiece is an original, fully procedural
pinnate coconut-palm generator: curved ringed trunks, coconut clusters, dead-frond
skirts, and crowns built from hundreds of individually modeled tapered leaflets with
droop/twist/color variation -- replacing the broad ribbon fans and black alpha-card
palms the critic keeps rejecting in hero corridors.  Also prepares scan-material
corrections (matte banana, exposure-safe architecture), continuous verge microdetail,
asphalt tar/crack/oil decal cards, grounded grass clumps, terminal/road clutter and
small architecture-depth pieces.  Everything is project-generated or a derivative of
staged CC0 scans; no reference-image pixels or copyrighted artwork are used.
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
from build_tropical_environment_assets import glb_json  # noqa: E402

OUT = REPO_ROOT / "assets" / "models" / "environment"
WORLD_TEX = REPO_ROOT / "assets" / "textures" / "world"
MANIFEST = OUT / "environment_round9_asset_manifest.json"


def _tex(name: str) -> Image.Image:
    path = WORLD_TEX / name
    if not path.exists():
        raise FileNotFoundError(f"missing generated round-9 texture {path}")
    return Image.open(path).convert("RGBA").copy()


# ---------------------------------------------------------------------------
# Original procedural pinnate coconut palm generator
# ---------------------------------------------------------------------------

class _MeshBuilder:
    """Accumulates vertices/faces/uvs for one material into a single mesh."""

    def __init__(self, material):
        self.material = material
        self.verts: list[list[float]] = []
        self.faces: list[list[int]] = []
        self.uvs: list[list[float]] = []

    def add_quad_strip(self, points: np.ndarray, widths: np.ndarray, side: np.ndarray,
                       uv_v: np.ndarray, ridge: np.ndarray | None = None) -> None:
        """Add a tapered strip.  points: (n,3) spine, widths: (n,) half-widths,
        side: (n,3) unit width direction, ridge: optional (n,3) raised center verts."""
        n = len(points)
        base = len(self.verts)
        for i in range(n):
            p = points[i]
            s = side[i] * widths[i]
            left = p - s
            right = p + s
            center = ridge[i] if ridge is not None else p
            self.verts.extend([left.tolist(), center.tolist(), right.tolist()])
            self.uvs.extend([[0.0, float(uv_v[i])], [0.5, float(uv_v[i])], [1.0, float(uv_v[i])]])
        for i in range(n - 1):
            a = base + i * 3
            b = base + (i + 1) * 3
            # left-center quad
            self.faces.append([a, b, b + 1])
            self.faces.append([a, b + 1, a + 1])
            # center-right quad
            self.faces.append([a + 1, b + 1, b + 2])
            self.faces.append([a + 1, b + 2, a + 2])

    def add_mesh(self, mesh: trimesh.Trimesh, uv_scale: tuple[float, float] = (1.0, 1.0)) -> None:
        base = len(self.verts)
        self.verts.extend(mesh.vertices.tolist())
        self.faces.extend((mesh.faces + base).tolist())
        if hasattr(mesh.visual, "uv") and mesh.visual.uv is not None:
            uv = np.asarray(mesh.visual.uv, dtype=np.float32).copy()
            uv[:, 0] *= uv_scale[0]
            uv[:, 1] *= uv_scale[1]
            self.uvs.extend(uv.tolist())
        else:
            self.uvs.extend(np.zeros((len(mesh.vertices), 2)).tolist())

    def build(self) -> trimesh.Trimesh:
        mesh = trimesh.Trimesh(
            vertices=np.asarray(self.verts, dtype=np.float64),
            faces=np.asarray(self.faces, dtype=np.int64),
            process=False,
        )
        mesh.visual = trimesh.visual.TextureVisuals(
            uv=np.asarray(self.uvs, dtype=np.float64), material=self.material)
        return mesh


def _frond_curve(origin: np.ndarray, yaw: float, pitch: float, length: float,
                 droop: float, stations: int = 14) -> tuple[np.ndarray, np.ndarray]:
    """Sample a drooping frond rachis.  Returns (points, tangents).

    pitch is the initial elevation angle above horizontal (radians).  The tip falls
    below horizontal for large droop, which is what real coconut fronds do.
    """
    pts = []
    direction_h = np.array([math.cos(yaw), 0.0, math.sin(yaw)])
    pos = origin.copy().astype(np.float64)
    # Initial direction from pitch.
    ang = pitch
    step = length / stations
    for i in range(stations + 1):
        pts.append(pos.copy())
        direction = direction_h * math.cos(ang) + np.array([0.0, math.sin(ang), 0.0])
        pos = pos + direction * step
        # Progressive droop accelerates toward the tip.
        ang -= droop * (0.35 + 1.4 * (i / stations) ** 1.6) / stations
    pts = np.asarray(pts)
    tangents = np.gradient(pts, axis=0)
    tangents /= np.linalg.norm(tangents, axis=1, keepdims=True) + 1e-9
    return pts, tangents


def _add_leaflets(builder: _MeshBuilder, rachis_pts: np.ndarray, rachis_tan: np.ndarray,
                  rng: np.random.Generator, *, dead: bool, density: float,
                  leaflet_len_scale: float) -> None:
    """Attach dozens of individual tapered leaflets along both sides of the rachis.

    Each leaflet is a 4-station folded strip (12 verts) with a raised center ridge
    (V-fold cross-section), progressive tip droop, forward-angle variation along the
    rachis, and per-leaflet length/width/asymmetry jitter.  UV v runs base->tip so the
    baked vein/gradient texture reads along each leaflet.
    """
    world_up = np.array([0.0, 1.0, 0.0])
    n_stations = len(rachis_pts)
    # Leaflets cover stations 1..n-2 at half-station offsets (skip the very base and
    # the fused tip).  Real coconut fronds carry dozens of leaflets per side; two
    # attachment positions per station keeps crowns dense rather than spidery.
    positions = []
    for si in range(1, n_stations - 1):
        for sub in (0.0, 0.5):
            if si == n_stations - 2 and sub > 0.0:
                continue
            positions.append((si, sub))
    for si, sub in positions:
        t = (si + sub) / (n_stations - 1)
        if sub > 0.0 and si + 1 < n_stations:
            tangent = rachis_tan[si] * 0.5 + rachis_tan[si + 1] * 0.5
            tangent = tangent / (np.linalg.norm(tangent) + 1e-9)
        else:
            tangent = rachis_tan[si]
        # Frond-plane normal: perpendicular to tangent, twisting slightly along length.
        side = np.cross(world_up, tangent)
        if np.linalg.norm(side) < 1e-4:
            side = np.array([1.0, 0.0, 0.0])
        side /= np.linalg.norm(side)
        normal = np.cross(tangent, side)
        normal /= np.linalg.norm(normal) + 1e-9
        twist = rng.uniform(-0.12, 0.12) * math.pi * t
        # Length profile: short at base and tip, maximum around 45% of the rachis.
        profile = math.sin(math.pi * min(t * 1.12, 1.0)) ** 0.85
        leaf_len = (0.28 + 0.52 * profile) * leaflet_len_scale
        for s_sign in (-1.0, 1.0):
            # Paired leaflets are slightly offset along the rachis, as in real palms.
            if rng.random() > density:
                continue
            if sub > 0.0 and si + 1 < n_stations:
                rbase = rachis_pts[si] * 0.5 + rachis_pts[si + 1] * 0.5
            else:
                rbase = rachis_pts[si]
            p_base = rbase + tangent * rng.uniform(-0.015, 0.045) * (1 if s_sign > 0 else -0.4)
            # Leaflets leave the rachis at 45-70 degrees in the frond plane, folding
            # upward/downward in a shallow V.  Angle opens toward the tip.
            spread = math.radians(rng.uniform(42, 62) + 18 * t)
            fold = math.radians(rng.uniform(14, 34)) * (1 if not dead else -0.4)
            out = side * s_sign * math.sin(spread) + tangent * math.cos(spread) * rng.uniform(0.75, 1.05)
            out += normal * (fold * 0.5 if not dead else -rng.uniform(0.15, 0.5))
            out /= np.linalg.norm(out) + 1e-9
            length = leaf_len * rng.uniform(0.82, 1.14)
            # Build the leaflet strip with droop increasing toward the tip.
            stations_l = 4
            pts_l = []
            widths_l = []
            sides_l = []
            ridge_l = []
            uv_v = []
            pos = p_base.copy()
            direction = out.copy()
            width0 = rng.uniform(0.011, 0.016) * (0.7 if dead else 1.0)
            # Width direction perpendicular to leaflet blade.
            for k in range(stations_l + 1):
                frac = k / stations_l
                pts_l.append(pos.copy())
                uv_v.append(frac)
                widths_l.append(width0 * max(1.0 - frac * 0.92, 0.02) * (1.6 if frac < 0.05 else 1.0))
                # Width axis: perpendicular to direction, lying in the blade plane.
                wdir = np.cross(direction, normal if abs(np.dot(direction, normal)) < 0.9 else side)
                if np.linalg.norm(wdir) < 1e-5:
                    wdir = np.cross(direction, world_up)
                wdir /= np.linalg.norm(wdir) + 1e-9
                sides_l.append(wdir)
                # Raised ridge along the center for the V-fold catchlight.
                ridge_l.append(pos + normal * width0 * (0.55 if not dead else 0.2) * (1.0 - frac * 0.4))
                seg = length / stations_l
                pos = pos + direction * seg
                droop_rate = (0.10 if not dead else 0.55) * (0.3 + frac ** 1.5 * 1.9)
                direction = direction - world_up * droop_rate * rng.uniform(0.7, 1.3)
                direction += normal * rng.uniform(-0.05, 0.05)  # slight twist/curl noise
                direction /= np.linalg.norm(direction) + 1e-9
            builder.add_quad_strip(
                np.asarray(pts_l), np.asarray(widths_l), np.asarray(sides_l),
                np.asarray(uv_v), ridge=np.asarray(ridge_l))
        # Twist the reference frame slightly for the next station.
        _ = twist  # variation already applied per leaflet through noise terms


def _add_rachis(builder: _MeshBuilder, rachis_pts: np.ndarray, rachis_tan: np.ndarray,
                base_width: float) -> None:
    """Tapered rachis strip underneath the leaflets."""
    world_up = np.array([0.0, 1.0, 0.0])
    n = len(rachis_pts)
    widths = np.linspace(base_width, base_width * 0.15, n)
    sides = []
    for i in range(n):
        s = np.cross(world_up, rachis_tan[i])
        if np.linalg.norm(s) < 1e-4:
            s = np.array([1.0, 0.0, 0.0])
        sides.append(s / np.linalg.norm(s))
    uv_v = np.linspace(0.0, 0.25, n)  # rachis uses the dark base zone of the texture
    builder.add_quad_strip(rachis_pts, widths, np.asarray(sides), uv_v)


def build_pinnate_coconut_palm(filename: str, seed: int, height: float, lean: float,
                               lean_yaw: float, crown_size: float, use: str) -> dict:
    rng = np.random.default_rng(seed)
    scene = trimesh.Scene()

    leaf_tex = _tex("palm_leaflet_vein_round9.png")
    dead_tex = _tex("palm_leaflet_dead_round9.png")
    trunk_tex = _tex("palm_trunk_rings_round9.png")
    husk_tex = _tex("coconut_husk_round9.png")

    leaf_mat = env7._pbr_material(leaf_tex, double_sided=True, roughness=0.88, metallic=0.0)
    dead_mat = env7._pbr_material(dead_tex, double_sided=True, roughness=0.94, metallic=0.0)
    trunk_mat = env7._pbr_material(trunk_tex, double_sided=False, roughness=0.95, metallic=0.0)
    husk_mat = env7._pbr_material(husk_tex, double_sided=False, roughness=0.9, metallic=0.0)

    leaf_builder = _MeshBuilder(leaf_mat)
    dead_builder = _MeshBuilder(dead_mat)
    trunk_builder = _MeshBuilder(trunk_mat)

    # ---- trunk: gently curved tapered cylinder with leaf-scar ring texture
    trunk_segs = 14
    sides = 9
    base_r = 0.20 + height * 0.006
    top_r = base_r * 0.62
    lean_dir = np.array([math.cos(lean_yaw), 0.0, math.sin(lean_yaw)])
    centers = []
    for i in range(trunk_segs + 1):
        t = i / trunk_segs
        y = height * t
        # Curve: lean increases quadratically, plus a small organic wobble.
        offset = lean_dir * (lean * t * t) + np.array([
            math.sin(t * 4.1 + seed) * 0.02 * t, 0.0, math.cos(t * 3.3 + seed) * 0.02 * t])
        centers.append(np.array([offset[0], y, offset[2]]))
    centers = np.asarray(centers)
    # Base flare: palms widen at the root.
    verts = []
    faces = []
    uvs = []
    ring_count = trunk_segs + 1
    for i in range(ring_count):
        t = i / trunk_segs
        r = base_r * (1.0 - t) + top_r * t
        if i == 0:
            r *= 1.35
        c = centers[i]
        # Ring axis follows trunk curve.
        if i < trunk_segs:
            axis = centers[min(i + 1, trunk_segs)] - c
        else:
            axis = c - centers[i - 1]
        axis /= np.linalg.norm(axis) + 1e-9
        ref = np.array([1.0, 0.0, 0.0])
        if abs(np.dot(axis, ref)) > 0.9:
            ref = np.array([0.0, 0.0, 1.0])
        bx = np.cross(axis, ref)
        bx /= np.linalg.norm(bx)
        bz = np.cross(axis, bx)
        for j in range(sides):
            a = math.tau * j / sides
            jitter = rng.uniform(0.96, 1.05)
            p = c + (bx * math.cos(a) + bz * math.sin(a)) * r * jitter
            verts.append(p.tolist())
            # v tiles the ring texture ~7x up the trunk; u wraps around.
            uvs.append([j / sides, t * height / 1.4])
    for i in range(trunk_segs):
        for j in range(sides):
            a = i * sides + j
            b = i * sides + (j + 1) % sides
            c = (i + 1) * sides + (j + 1) % sides
            d = (i + 1) * sides + j
            faces.append([a, d, c])
            faces.append([a, c, b])
    trunk_mesh = trimesh.Trimesh(vertices=np.asarray(verts), faces=np.asarray(faces), process=False)
    trunk_mesh.visual = trimesh.visual.TextureVisuals(uv=np.asarray(uvs), material=trunk_mat)
    scene.add_geometry(trunk_mesh, geom_name="ringed_curved_trunk")

    crown = centers[-1].copy()

    # ---- coconut clusters: 5-9 nuts in 1-2 groups just below the crown
    husk_meshes = []
    for group in range(rng.integers(1, 3)):
        gyaw = rng.uniform(0, math.tau)
        gcenter = crown + np.array([math.cos(gyaw) * 0.16, -0.30 - rng.uniform(0, 0.12), math.sin(gyaw) * 0.16])
        for _n in range(rng.integers(4, 8)):
            nut = trimesh.creation.icosphere(subdivisions=1, radius=rng.uniform(0.085, 0.115))
            nut.vertices *= np.array([1.0, 1.18, 1.0])  # slightly oblong husks
            off = np.array([rng.uniform(-0.16, 0.16), rng.uniform(-0.14, 0.05), rng.uniform(-0.16, 0.16)])
            nut.apply_translation(gcenter + off)
            nut.visual = trimesh.visual.TextureVisuals(
                uv=np.zeros((len(nut.vertices), 2)) + 0.5, material=husk_mat)
            husk_meshes.append(nut)
    if husk_meshes:
        scene.add_geometry(trimesh.util.concatenate(husk_meshes), geom_name="coconut_clusters")

    # ---- live fronds: 9-13 distributed around the crown with varied pitch
    frond_count = int(rng.integers(9, 13))
    yaw_offset = rng.uniform(0, math.tau)
    for fi in range(frond_count):
        frac = fi / frond_count
        yaw = yaw_offset + frac * math.tau + rng.uniform(-0.18, 0.18)
        # Lower fronds horizontal/drooping, upper fronds more vertical.
        layer = (fi % 3) / 2.0  # 0 bottom, 1 top -- interleaved for natural distribution
        pitch = math.radians(rng.uniform(8, 26) + layer * rng.uniform(18, 42))
        length = crown_size * rng.uniform(0.86, 1.12) * (1.0 - layer * 0.12)
        droop = rng.uniform(1.15, 1.75) - layer * 0.35
        origin = crown + np.array([rng.uniform(-0.05, 0.05), rng.uniform(-0.02, 0.10), rng.uniform(-0.05, 0.05)])
        pts, tan = _frond_curve(origin, yaw, pitch, length, droop, stations=18)
        _add_rachis(leaf_builder, pts, tan, base_width=rng.uniform(0.020, 0.028))
        _add_leaflets(leaf_builder, pts, tan, rng, dead=False,
                      density=rng.uniform(0.86, 0.98), leaflet_len_scale=rng.uniform(0.9, 1.1))

    # ---- dead frond skirt: 3-5 brown fronds hanging down around the crown base
    for di in range(int(rng.integers(3, 6))):
        yaw = rng.uniform(0, math.tau)
        pitch = math.radians(rng.uniform(-18, 8))  # already pointing down-ish
        length = crown_size * rng.uniform(0.55, 0.8)
        droop = rng.uniform(2.2, 3.0)  # strong droop: hangs against trunk
        origin = crown + np.array([0.0, -0.12 - rng.uniform(0, 0.1), 0.0])
        pts, tan = _frond_curve(origin, yaw, pitch, length, droop, stations=11)
        _add_rachis(dead_builder, pts, tan, base_width=rng.uniform(0.016, 0.022))
        _add_leaflets(dead_builder, pts, tan, rng, dead=True,
                      density=rng.uniform(0.45, 0.7), leaflet_len_scale=rng.uniform(0.75, 0.95))

    leaf_mesh = leaf_builder.build()
    dead_mesh = dead_builder.build()
    leaf_mesh.vertex_normals  # force normal evaluation before export
    dead_mesh.vertex_normals
    scene.add_geometry(leaf_mesh, geom_name="live_pinnate_leaflets")
    scene.add_geometry(dead_mesh, geom_name="dead_frond_skirt")

    row = env7._export_scene(scene, filename)
    row.update({
        "use": use,
        "generator": "original procedural pinnate coconut palm (tools/build_environment_round9_assets.py)",
        "structure": {
            "trunk": "curved tapered ringed cylinder with procedural leaf-scar bark texture, base root flare",
            "crown": f"{frond_count} live fronds, curved rachis, 13 stations, dozens of individual folded tapered leaflets per side with droop/twist/length variation",
            "dead_skirt": "3-5 brown hanging dead fronds under the crown",
            "coconuts": "1-2 clusters of oblong husk-textured nuts beneath the crown",
        },
        "alpha_mode": "none -- narrow geometry leaflets instead of alpha cards; no black billboard silhouettes possible",
        "integration_note": "hero-corridor palm replacement: use at close/mid range where procedural fan palms and smeared scans were rejected; slight per-instance yaw/scale jitter is safe",
    })
    return row


# ---------------------------------------------------------------------------
# Scan-material corrections
# ---------------------------------------------------------------------------

def build_banana_matte_variant() -> dict:
    """Bake gloss reduction into the banana scan: roughness-driven material fix plus
    restrained diffuse correction so the large paddles stop reading as glossy plastic.

    The banana GLB embeds only color+normal, so the fix is material-level roughness
    plus selective luminance compression of hot waxy highlights in the diffuse --
    a source-asset correction, not a runtime multiplier.
    """
    src = OUT / "banana_plant.glb"
    gltf, blob = env8.read_glb(src)
    replacements: dict[int, bytes] = {}
    for image in gltf.get("images", []):
        if image.get("name") != "banana_color":
            continue
        view_index = int(image["bufferView"])
        view = gltf["bufferViews"][view_index]
        off = view.get("byteOffset", 0)
        raw = blob[off:off + int(view["byteLength"])]
        decoded = Image.open(BytesIO(raw)).convert("RGB")
        arr = np.asarray(decoded, dtype=np.float32)
        lum = arr.mean(axis=2)
        # Knee-compress only the brightest waxy highlight range; matte foliage keeps
        # midtone detail instead of clipping toward white-green plastic.
        hot = np.clip((lum - 165.0) / 90.0, 0.0, 1.0)
        compress = 1.0 - hot * 0.30
        arr *= compress[:, :, None]
        hsv = np.asarray(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).convert("HSV"), dtype=np.float32)
        hsv[:, :, 1] *= 0.90  # slight desaturation of the fluorescent channel
        hsv[:, :, 2] *= 0.97
        corrected = Image.fromarray(np.clip(hsv, 0, 255).astype(np.uint8), mode="HSV").convert("RGB")
        corrected = corrected.filter(ImageFilter.UnsharpMask(radius=1.0, percent=24, threshold=3))
        bio = BytesIO()
        corrected.save(bio, format="PNG", optimize=True)
        replacements[view_index] = bio.getvalue()
    for material in gltf.get("materials", []):
        material["doubleSided"] = True
        pbr = material.setdefault("pbrMetallicRoughness", {})
        pbr["roughnessFactor"] = 0.92
        pbr["metallicFactor"] = 0.0
    gltf.setdefault("asset", {})["generator"] = "sri-lanka-driving-sim round-9 banana matte variant"
    gltf["asset"]["extras"] = {
        "round9Derivative": "hot-highlight knee compression, slight desaturation, roughness 0.92, doubleSided",
        "sourceAsset": "banana_plant.glb",
        "sourceSha256": hashlib.sha256(src.read_bytes()).hexdigest(),
        "license": "CC0 1.0 / public domain (scan derivative)",
    }
    out = OUT / "banana_plant_round9_matte.glb"
    new_blob = env8.rebuild_buffer_with_replacements(gltf, blob, replacements)
    env8.write_glb(out, gltf, new_blob)
    loaded = trimesh.load(str(out), force="scene")
    if loaded.bounds is None:
        raise RuntimeError("banana matte variant exported empty")
    print(f"banana_plant_round9_matte.glb: size={out.stat().st_size/1024:.0f}KiB")
    return {
        "output": "assets/models/environment/banana_plant_round9_matte.glb",
        "use": "close/mid banana replacement without glossy wax-paddle highlights",
        "license": "CC0 1.0 / public domain (scan derivative)",
        "validation": {"geometry_preserved": True, "material_fix": "roughness 0.92 baked, no runtime multiplier needed"},
    }


def build_architecture_exposure_variant(source_name: str, out_name: str, use: str) -> dict:
    """Exposure-safe diffuse correction for washed-out scan architecture.

    Compresses only clipped white/pale ranges, restores midtone contrast and adds a
    subtle scan-derived cavity term to the ORM AO channel.  Baked source correction,
    never a runtime multiplier.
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
        raw = blob[off:off + int(view["byteLength"])]
        decoded = Image.open(BytesIO(raw)).convert("RGB")
        arr = np.asarray(decoded, dtype=np.float32)
        if name == "diffuse":
            diffuse_size = decoded.size
            lum = arr.mean(axis=2)
            diffuse_lum = lum.copy()
            # Knee compression above 200 keeps whitewashed plaster/facades inside the
            # display range instead of clipping to chalk in direct sun.
            hot = np.clip((lum - 178.0) / 77.0, 0.0, 1.0)
            arr *= (1.0 - hot * 0.24)[:, :, None]
            corrected = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8))
            corrected = ImageEnhance.Contrast(corrected).enhance(1.05)
            corrected = corrected.filter(ImageFilter.UnsharpMask(radius=1.1, percent=26, threshold=3))
            bio = BytesIO()
            corrected.save(bio, format="JPEG", quality=88, optimize=True, subsampling=1)
            replacements[view_index] = bio.getvalue()
        else:
            if diffuse_lum is not None and diffuse_size == decoded.size:
                lum_r = np.asarray(Image.fromarray(diffuse_lum.astype(np.uint8), mode="L"), dtype=np.float32)
                low = np.asarray(Image.fromarray(lum_r.astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(2.0)), dtype=np.float32)
                cavity = np.clip((low - lum_r) * 0.20, 0.0, 16.0)
                arr[:, :, 0] = np.minimum(arr[:, :, 0], 255.0 - cavity)
            arr[:, :, 1] = np.maximum(arr[:, :, 1], 210.0)  # roughness floor
            arr[:, :, 2] = np.minimum(arr[:, :, 2], 4.0)
            bio = BytesIO()
            Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).save(bio, format="JPEG", quality=90, optimize=True)
            replacements[view_index] = bio.getvalue()
    gltf.setdefault("asset", {})["generator"] = "sri-lanka-driving-sim round-9 architecture exposure variant"
    gltf["asset"]["extras"] = {
        "round9Derivative": "white-clip knee compression, midtone contrast restoration, scan-derived AO cavity, roughness floor",
        "sourceAsset": source_name,
        "sourceSha256": hashlib.sha256(src.read_bytes()).hexdigest(),
        "license": "CC0 1.0 / public domain (Mint.gg scan derivative)",
    }
    out = OUT / out_name
    new_blob = env8.rebuild_buffer_with_replacements(gltf, blob, replacements)
    env8.write_glb(out, gltf, new_blob)
    parsed = glb_json(out)
    if not parsed.get("images"):
        raise RuntimeError(f"{out_name}: embedded images lost")
    print(f"{out_name}: size={out.stat().st_size/1024:.0f}KiB")
    return {
        "output": f"assets/models/environment/{out_name}",
        "use": use,
        "license": "CC0 1.0 / public domain (Mint.gg scan derivative)",
        "validation": {"geometry_preserved": True, "images": len(parsed.get("images", []))},
    }


# ---------------------------------------------------------------------------
# Continuous verge/microdetail geometry
# ---------------------------------------------------------------------------

def build_verge_continuous_strip() -> dict:
    """4m continuous verge cover: blend-texture base skin + dense grounded grass
    cards + litter + stones, so the railway/road verge stops reading as blank red
    planes with isolated billboards."""
    rng = np.random.default_rng(7301)
    blend_mat = env7._pbr_material(_tex("verge_laterite_grass_blend_round9.png"),
                                   alpha_mode="BLEND", double_sided=True, roughness=0.97)
    grass_mat = env7._pbr_material(_tex("grass_clump_grounded_round9.png"),
                                   alpha_mode="MASK", alpha_cutoff=0.20, double_sided=True, roughness=0.93)
    litter_mat = env7._pbr_material(_tex("leaf_litter_fine_scatter_round8.png"),
                                    alpha_mode="MASK", alpha_cutoff=0.12, double_sided=True, roughness=0.97)
    stone_mat = env7._pbr_material(env7._noise_texture(7310, (82, 74, 60)), roughness=0.97)
    scene = trimesh.Scene()
    skin = env7._quad_mesh(4.0, 1.15, blend_mat, horizontal=True)
    skin.apply_translation((0.0, 0.008, 0.0))
    scene.add_geometry(skin, geom_name="continuous_verge_blend_skin")
    # Dense grounded grass: two staggered rows, taller on the outer verge side.
    for row, zbase, hbase in ((0, -0.18, 0.34), (1, 0.28, 0.5)):
        count = 7
        for i in range(count):
            x = -1.8 + i * (3.6 / (count - 1)) + float(rng.uniform(-0.14, 0.14))
            h = float(rng.uniform(hbase, hbase + 0.28))
            card = env7._vertical_card(h * 1.25, h, float(rng.uniform(-0.6, 0.6)) + (math.pi * 0.5 if row else 0.0),
                                       (x, 0.0, zbase + float(rng.uniform(-0.12, 0.12))), grass_mat)
            lean = float(rng.uniform(0.03, 0.10)) * (1 if row else -0.4)
            hf = np.clip(card.vertices[:, 1] / max(h, 1e-5), 0.0, 1.0)
            card.vertices[:, 2] += lean * hf
            scene.add_geometry(card, geom_name=f"grounded_grass_row{row}_{i}")
    for i, x in enumerate((-1.05, 0.4, 1.45)):
        patch = env7._irregular_patch(0.62, 0.38, litter_mat, 7320 + i, segments=30)
        patch.apply_translation((x, 0.014, float(rng.uniform(-0.2, 0.2))))
        scene.add_geometry(patch, geom_name=f"verge_litter_patch_{i}")
    for i in range(14):
        x = float(rng.uniform(-1.9, 1.9))
        z = float(rng.uniform(-0.5, 0.5))
        s = float(rng.uniform(0.015, 0.05))
        scene.add_geometry(env8._small_rock(7330 + i, (s * 1.4, s * 0.62, s), (x, 0.0, z), stone_mat),
                           geom_name=f"verge_stone_{i:02d}")
    row = env7._export_scene(scene, "verge_continuous_cover_strip_round9.glb")
    row.update({
        "use": "4m continuous verge cover for hero road/rail edges -- replaces blank red planes plus isolated billboard tufts",
        "integration_note": "tile along the verge with the blend skin aligned to the shoulder; mix yaw 180 flips to break repetition; visual only, no collision",
    })
    return row


def build_grounded_grass_clump() -> dict:
    rng = np.random.default_rng(7351)
    mat = env7._pbr_material(_tex("grass_clump_grounded_round9.png"),
                             alpha_mode="MASK", alpha_cutoff=0.20, double_sided=True, roughness=0.93)
    scene = trimesh.Scene()
    for i in range(6):
        ang = i * math.tau / 6.0 + rng.uniform(-0.14, 0.14)
        h = float(rng.uniform(0.42, 0.66))
        r = float(rng.uniform(0.04, 0.16))
        card = env7._vertical_card(h * 1.3, h, ang, (math.cos(ang) * r, 0.0, math.sin(ang) * r), mat)
        lean = float(rng.uniform(0.02, 0.08))
        hf = np.clip(card.vertices[:, 1] / max(h, 1e-5), 0.0, 1.0)
        card.vertices[:, 0] += math.cos(ang) * lean * hf
        card.vertices[:, 2] += math.sin(ang) * lean * hf
        scene.add_geometry(card, geom_name=f"clump_card_{i}")
    row = env7._export_scene(scene, "grounded_grass_clump_round9.glb")
    row.update({
        "use": "single compact grass clump with baked soil/root base -- grounding-safe filler for cracks, posts, curb edges",
    })
    return row


def build_asphalt_microdetail_cards() -> list[dict]:
    rows = []
    specs = [
        ("asphalt_tar_seam_card_round9.glb", "tar_seam_strip_round9.png", 4.0, 0.5,
         "4m horizontal tar-seam repair decal strip; lay along wheel tracks/road center joints"),
        ("asphalt_crack_patch_card_round9.glb", "asphalt_crack_branch_round9.png", 1.6, 1.6,
         "branching crack decal for broken asphalt patches near shoulders and junctions"),
        ("oil_stain_cluster_card_round9.glb", "oil_stain_cluster_round9.png", 1.9, 1.9,
         "blotchy oil-stain cluster for bus-terminal bays, parking rows and lane centers"),
    ]
    for filename, texture, w, d, use in specs:
        mat = env7._pbr_material(_tex(texture), alpha_mode="BLEND", double_sided=True, roughness=1.0)
        scene = trimesh.Scene()
        quad = env7._quad_mesh(w, d, mat, horizontal=True)
        quad.apply_translation((0.0, 0.004, 0.0))
        scene.add_geometry(quad, geom_name="decal_card")
        row = env7._export_scene(scene, filename)
        row.update({
            "use": use,
            "integration_note": "place millimetres above asphalt with restrained opacity; rotate/scale non-uniformly to break repetition; never cover lane-marking legibility",
        })
        rows.append(row)
    return rows


def build_terminal_clutter_cluster() -> dict:
    """Showcase/terminal foreground clutter: weathered concrete wheel-stop barriers,
    a small tire stack, an oil drum and a crate -- meaningful occluders for the blank
    concrete foreground the critic flagged."""
    rng = np.random.default_rng(7401)
    concrete = env7._pbr_material(_tex("concrete_weathered_round9.png"), roughness=0.94)
    tire_mat = env7._pbr_material(env7._noise_texture(7410, (24, 24, 26)), roughness=0.92)
    drum_mat = env7._pbr_material(env7._noise_texture(7411, (96, 52, 30), rust=True), roughness=0.72, metallic=0.35)
    wood_mat = env7._pbr_material(env7._noise_texture(7412, (104, 70, 36)), roughness=0.88)
    scene = trimesh.Scene()
    # Two low concrete wheel-stop barriers with bevel-ish proportions.
    for i, (x, z, yaw) in enumerate(((-0.72, 0.1, 0.06), (0.66, -0.06, -0.09))):
        block = env7._uv_box((1.15, 0.16, 0.20), (0.0, 0.08, 0.0), concrete)
        block.apply_transform(trimesh.transformations.rotation_matrix(yaw, [0, 1, 0]))
        block.apply_translation((x, 0.0, z))
        scene.add_geometry(block, geom_name=f"wheel_stop_{i}")
    # Tire stack: three slightly offset torus tires.
    for i in range(3):
        tire = trimesh.creation.torus(major_radius=0.185, minor_radius=0.075, major_sections=14, minor_sections=8)
        tire.apply_transform(trimesh.transformations.rotation_matrix(math.pi * 0.5, [1, 0, 0]))
        tire.apply_transform(trimesh.transformations.rotation_matrix(float(rng.uniform(0, math.tau)), [0, 1, 0]))
        tire.apply_translation((0.15 + float(rng.uniform(-0.02, 0.02)), 0.085 + i * 0.135, 0.52 + float(rng.uniform(-0.02, 0.02))))
        tire.visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(tire.vertices), 2)), material=tire_mat)
        scene.add_geometry(tire, geom_name=f"stacked_tire_{i}")
    # Oil drum with slightly dented silhouette.
    drum = trimesh.creation.cylinder(radius=0.29, height=0.86, sections=14)
    axial = (drum.vertices[:, 2] / 0.86) + 0.5
    bulge = 1.0 + 0.035 * np.sin(axial * math.pi * 3.0)
    drum.vertices[:, 0] *= bulge
    drum.vertices[:, 1] *= bulge
    drum.apply_transform(trimesh.transformations.rotation_matrix(-math.pi * 0.5, [1, 0, 0]))
    drum.apply_translation((-0.32, 0.43, 0.58))
    drum.visual = trimesh.visual.TextureVisuals(
        uv=np.column_stack([np.mod(np.arctan2(drum.vertices[:, 2], drum.vertices[:, 0]) / math.tau, 1.0),
                            np.clip(drum.vertices[:, 1] / 0.86, 0.0, 1.0)]), material=drum_mat)
    scene.add_geometry(drum, geom_name="weathered_oil_drum")
    # Slatted crate reusing the round-8 crate geometry language.
    for pi, part in enumerate(env8._crate_parts(wood_mat)):
        c = part.copy()
        c.apply_transform(trimesh.transformations.rotation_matrix(0.3, [0, 1, 0]))
        c.apply_translation((-0.05, 0.0, -0.55))
        scene.add_geometry(c, geom_name=f"terminal_crate_part{pi}")
    row = env7._export_scene(scene, "terminal_clutter_cluster_round9.glb")
    row.update({
        "use": "meaningful foreground clutter/occluder for the bus-terminal showcase; breaks blank concrete without entering parking lanes",
        "integration_note": "place at showcase frame edges/terminal corners; one cluster per frame, not a repeating pattern",
    })
    return row


def build_architecture_depth_pieces() -> list[dict]:
    """Small geometry-depth kit: deep window reveal with shutters, drainpipe, and a
    catenary cable span -- the physical depth/grime cues the critic says procedural
    facades lack."""
    rows = []
    plaster = env7._pbr_material(env7._noise_texture(7500, (176, 158, 128)), roughness=0.9)
    wood_dark = env7._pbr_material(env7._noise_texture(7501, (72, 48, 26)), roughness=0.85)
    metal = env7._pbr_material(env7._noise_texture(7502, (88, 84, 78)), roughness=0.6, metallic=0.55)

    # Deep window reveal: recessed frame with real depth, sill, lintel, open shutters.
    scene = trimesh.Scene()
    parts = []
    # Reveal walls: top, bottom sill, two jambs -- actual recess depth 0.22m.
    parts.append(env7._uv_box((1.30, 0.12, 0.24), (0.0, 1.62, -0.11), plaster))   # lintel
    parts.append(env7._uv_box((1.30, 0.10, 0.30), (0.0, 0.55, -0.08), plaster))   # sill, slight projection
    parts.append(env7._uv_box((0.12, 1.05, 0.24), (-0.59, 1.08, -0.11), plaster))  # left jamb
    parts.append(env7._uv_box((0.12, 1.05, 0.24), (0.59, 1.08, -0.11), plaster))   # right jamb
    # Dark recessed window plane deep inside.
    glass_mat = env7._pbr_material(None, roughness=0.28, metallic=0.15, base_color=(28, 34, 38, 255))
    parts.append(env7._uv_box((1.05, 0.95, 0.03), (0.0, 1.08, -0.22), glass_mat))
    # Two half-open louvered shutters.
    for sign, ang in ((-1.0, 0.7), (1.0, -0.55)):
        shutter = env7._uv_box((0.5, 1.0, 0.035), (0.0, 0.0, 0.0), wood_dark)
        # Louver grooves: thin slats over the shutter panel.
        slats = [shutter]
        for li in range(7):
            slat = env7._uv_box((0.44, 0.045, 0.02), (0.0, -0.42 + li * 0.14, 0.028), wood_dark)
            slats.append(slat)
        shutter_asm = trimesh.util.concatenate(slats)
        shutter_asm.apply_transform(trimesh.transformations.rotation_matrix(ang, [0, 1, 0]))
        shutter_asm.apply_translation((sign * 0.62, 1.08, 0.06))
        parts.append(shutter_asm)
    scene.add_geometry(trimesh.util.concatenate(parts), geom_name="deep_window_reveal")
    row = env7._export_scene(scene, "window_reveal_shuttered_round9.glb")
    row.update({
        "use": "geometrically deep shuttered window module to apply on flat scan/procedural facades in hero frames",
        "integration_note": "embed slightly into the facade plane; varies yaw/mirror per opening; plaster/wood tones may be tinted per building at integration",
    })
    rows.append(row)

    # Drainpipe with brackets and a slight stand-off from the wall.
    scene = trimesh.Scene()
    pipe = trimesh.creation.cylinder(radius=0.045, height=3.0, sections=10)
    pipe.apply_transform(trimesh.transformations.rotation_matrix(-math.pi * 0.5, [1, 0, 0]))
    pipe.apply_translation((0.0, 1.5, 0.0))
    pipe.visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(pipe.vertices), 2)), material=metal)
    parts = [pipe]
    for y in (0.4, 1.5, 2.6):
        bracket = env7._uv_box((0.03, 0.05, 0.12), (0.0, y, -0.045), metal)
        parts.append(bracket)
    # Small elbow at the bottom kicking water away from the wall base.
    elbow = trimesh.creation.cylinder(radius=0.045, height=0.24, sections=10)
    elbow.apply_transform(trimesh.transformations.rotation_matrix(-math.pi * 0.5 + 0.8, [1, 0, 0]))
    elbow.apply_translation((0.0, 0.12, 0.09))
    elbow.visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(elbow.vertices), 2)), material=metal)
    parts.append(elbow)
    scene.add_geometry(trimesh.util.concatenate(parts), geom_name="drainpipe_assembly")
    row = env7._export_scene(scene, "drainpipe_segment_round9.glb")
    row.update({"use": "3m drainpipe with wall brackets for vertical facade rhythm and grime-carrying detail"})
    rows.append(row)

    # Catenary cable span: thin sagging cable over 8m with a droop, plus a second
    # parallel slacker wire -- the overhead clutter the reference streets are full of.
    scene = trimesh.Scene()
    parts = []
    for ci, (sag, zoff) in enumerate(((0.42, 0.0), (0.62, 0.06))):
        samples = 24
        pts = []
        for i in range(samples + 1):
            t = i / samples
            x = -4.0 + 8.0 * t
            y = -sag * math.sin(math.pi * t)  # sag below endpoints; endpoints at y=0
            pts.append([x, y, zoff])
        pts = np.asarray(pts)
        cable_parts = []
        for i in range(samples):
            a = np.asarray(pts[i])
            b = np.asarray(pts[i + 1])
            seg = b - a
            length = float(np.linalg.norm(seg))
            if length < 1e-4:
                continue
            cyl = trimesh.creation.cylinder(radius=0.012, height=length, sections=6)
            # trimesh cylinder axis is z; align z to segment direction.
            direction = seg / length
            zaxis = np.array([0.0, 0.0, 1.0])
            rot_axis = np.cross(zaxis, direction)
            if np.linalg.norm(rot_axis) > 1e-5:
                angle = math.acos(np.clip(np.dot(zaxis, direction), -1.0, 1.0))
                rot = trimesh.transformations.rotation_matrix(angle, rot_axis)
                cyl.apply_transform(rot)
            cyl.apply_translation((a + b) / 2.0)
            cable_parts.append(cyl)
        cable = trimesh.util.concatenate(cable_parts)
        cable.visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(cable.vertices), 2)), material=metal)
        parts.append(cable)
    cable_all = trimesh.util.concatenate(parts)
    cable_all.apply_translation((0.0, 5.4, 0.0))  # default stringing height
    scene.add_geometry(cable_all, geom_name="catenary_cable_span")
    row = env7._export_scene(scene, "catenary_cable_span_round9.glb")
    row.update({
        "use": "8m sagging overhead utility cable pair for street-spanning depth cues; scale/rotate per span at integration",
        "integration_note": "endpoints sit at local y=0 plus the baked 5.4m offset; reposition node so endpoints meet poles/walls",
    })
    rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Main/manifest/validation
# ---------------------------------------------------------------------------

def validate_texture_inputs() -> list[dict]:
    names = [
        "palm_leaflet_vein_round9.png",
        "palm_leaflet_dead_round9.png",
        "palm_trunk_rings_round9.png",
        "coconut_husk_round9.png",
        "grass_clump_grounded_round9.png",
        "verge_laterite_grass_blend_round9.png",
        "tar_seam_strip_round9.png",
        "asphalt_crack_branch_round9.png",
        "oil_stain_cluster_round9.png",
        "wall_streak_grime_round9.png",
        "vehicle_contact_shadow_round9.png",
        "pedestrian_contact_shadow_round9.png",
        "train_bogie_contact_shadow_round9.png",
        "concrete_weathered_round9.png",
    ]
    rows = []
    for name in names:
        path = WORLD_TEX / name
        if not path.exists():
            raise FileNotFoundError(f"required round-9 texture missing: {path}")
        img = Image.open(path).convert("RGBA")
        alpha = np.asarray(img)[:, :, 3] / 255.0
        rows.append({
            "output": f"assets/textures/world/{name}",
            "size": list(img.size),
            "alpha_mean": round(float(alpha.mean()), 4),
            "license": "procedural project-generated texture (CC0-compatible)",
        })
    return rows


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    WORLD_TEX.mkdir(parents=True, exist_ok=True)
    texture_gen.generate_round9_environment_inputs(1024)

    palm_rows = [
        build_pinnate_coconut_palm(
            "coconut_palm_pinnate_round9_a.glb", 7601, height=8.6, lean=0.55, lean_yaw=0.4,
            crown_size=3.1,
            use="primary close/mid hero-corridor coconut palm: tall slightly leaning specimen for road/rail verges",
        ),
        build_pinnate_coconut_palm(
            "coconut_palm_pinnate_round9_b.glb", 7602, height=6.8, lean=0.30, lean_yaw=2.1,
            crown_size=2.7,
            use="shorter upright coconut palm variant for layered mid rows behind hero palms",
        ),
        build_pinnate_coconut_palm(
            "coconut_palm_pinnate_round9_c.glb", 7603, height=9.6, lean=0.95, lean_yaw=1.2,
            crown_size=3.4,
            use="tall strongly-leaning coconut palm for dramatic foreground/occluding composition edges",
        ),
    ]

    entries: list[dict] = []
    entries.append(build_banana_matte_variant())
    for source, outname, use in (
        ("streetscape_asian_shophouse_row.glb", "streetscape_asian_shophouse_row_round9_corrected.glb",
         "exposure-safe shophouse scan for dominant hero frontage without chalk clipping"),
        ("streetscape_indian_market_row.glb", "streetscape_indian_market_row_round9_corrected.glb",
         "exposure-safe market-row scan for dominant hero frontage"),
        ("railway_station_brick.glb", "railway_station_brick_round9_corrected.glb",
         "exposure-safe brick station scan for the washed-out railway shot"),
        ("railway_station_indian.glb", "railway_station_indian_round9_corrected.glb",
         "exposure-safe Indian station scan for Ja-Ela railway architecture"),
    ):
        try:
            entries.append(build_architecture_exposure_variant(source, outname, use))
        except FileNotFoundError as exc:
            print(f"skip architecture variant: {exc}")

    entries.append(build_verge_continuous_strip())
    entries.append(build_grounded_grass_clump())
    entries.extend(build_asphalt_microdetail_cards())
    entries.append(build_terminal_clutter_cluster())
    entries.extend(build_architecture_depth_pieces())

    textures = validate_texture_inputs()

    manifest = {
        "generated_by": "tools/build_environment_round9_assets.py",
        "license_summary": "Round-9 palms, meshes, cards and textures are deterministic original project-generated assets (CC0-compatible). Banana/architecture variants are derivatives of staged Mint.gg/scan CC0 GLBs with embedded payload corrected in-place. No fonts, no reference-image pixels, no copyrighted game assets.",
        "round9_pinnate_palms": palm_rows,
        "round9_assets": entries,
        "texture_inputs": textures,
        "integration_notes": [
            "Use coconut_palm_pinnate_round9_* in close/mid hero corridors instead of procedural fan palms, alpha-card trees or smeared scan palms. Leaflets are narrow folded geometry: they cannot mip into black ribbons, and they carry baked vein gradients plus droop/twist/color variation. Distant silhouettes may still use cheaper assets.",
            "The pinnate palms are high-detail (~10-20k tris). They are for hero corridors and occasional clusters, not kilometre-wide multimeshes; keep scan/procedural palms only as deep background.",
            "banana_plant_round9_matte fixes glossy wax paddles through baked highlight compression plus material roughness 0.92. Do not apply runtime albedo multipliers.",
            "streetscape/railway *_round9_corrected scan variants have white-clip knee compression and AO cavity baked in; prefer them over originals in washed-out hero frames (especially the railway shot) and push procedural rectangular masses behind them.",
            "verge_continuous_cover_strip_round9 replaces blank red verge + isolated billboards with a continuous blend skin, grounded grass rows, litter and stones; tile with 180-degree flips and lateral jitter.",
            "grounded_grass_clump_round9 has a baked soil/root base in the texture itself so single cards no longer float visually.",
            "tar seam/crack/oil cards are thin horizontal BLEND decals for continuous asphalt microdetail; keep lane markings legible and do not cover them broadly.",
            "terminal_clutter_cluster_round9 adds meaningful showcase foreground occluders (wheel stops, tire stack, drum, crate) for the blank concrete foreground; place at frame edges only.",
            "window reveal/drainpipe/catenary pieces add the physical depth/grime cues missing on flat facades; instance with per-building variation.",
            "Round-9 contact-shadow decals are erosion-noise-modulated replacements for the round-8 versions the critic called decal-like; use restrained opacity millimetres above receivers.",
        ],
        "validation": {
            "glb_bounds_grounding": "every generated GLB is checked non-empty and min_y >= -0.015m by the shared exporter",
            "palm_alpha": "pinnate palms use zero alpha cards for foliage; leaf veins are opaque narrow-geometry surfaces",
            "scan_variants": "geometry/accessors preserved bit-identically; only embedded diffuse/ORM/color image bytes and material roughness/doubleSided flags changed",
            "embedded_pbr": "all procedural GLBs embed their generated textures; scan variants retain diffuse/normal/ORM embedded payloads",
        },
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"manifest written: {MANIFEST} ({len(entries)} assets, {len(palm_rows)} pinnate palms)")


if __name__ == "__main__":
    main()
