#!/usr/bin/env python3
"""Hybrid upright-boxy Mint.gg CC0 bus shell for the rigged playable fleet.

The staged Mint bus scan is a single fused textured mesh.  This module bakes
precise independent X/Y/Z normalization, the project's forward -Z orientation,
grounding, wheel-aperture alignment and selective shell openings while preserving
its embedded baseColor/ORM/normal textures.  It deliberately does **not** create
Wheel_* or Door_* nodes itself: callers overlay the shell on the proven rigged
bus scene so wheel spin/steering, sliding doors, cockpit interior and physics
contracts remain intact.

Round 7 user correction: the visible donor is exclusively the upright
Indian-state-transport shell because its flat front, split windscreen, rectangular
grille, round lamps and repeated window rhythm are close to the requested Sri
Lankan Lanka Ashok Leyland/Viking design language.  The curved intercity/tourist
coach scans evaluated in round 6 are intentionally no longer used for playable
custom buses.

License/provenance: Mint.gg free models are distributed as CC0 1.0/public-domain
assets (commercial use allowed, no attribution required).  Source filenames and
hashes are returned for the generated manifest.  No reference-game asset is used.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFilter
from trimesh.visual.texture import TextureVisuals

STAGING = Path("/home/ubuntu/cc0_graphics_staging/mint_buses")

# All three playable themes now share the same upright regional-state-transport
# scan.  That is intentional: it is the only staged CC0 donor with the upright
# Ashok/Viking-like silhouette requested by the user.  Theme separation comes
# from tightly masked paint regrades plus the original procedural Sri Lankan
# livery, signage, lamp/grille and decoration layers in build_custom_buses.py.
# The round-6 curved blue-intercity and indian-tourist shells are retired from
# the playable fleet rather than polished further.
_STATE_TRANSPORT = {
    "file": "indian-state-transport-bus.glb",
    "slug": "indian-state-transport-bus",
    "sha256": "bbc9a83ee9ee33d3ecbdf89524f6b01e3b0a2c17a6e121539a594f8d226be884",
}
THEME_SHELLS = {
    "silver_arrow_bus": _STATE_TRANSPORT,
    "emerald_express_bus": _STATE_TRANSPORT,
    "crimson_royal_bus": _STATE_TRANSPORT,
}

TARGET_LENGTH = 10.30
TARGET_WIDTH = 2.44
TARGET_HEIGHT = 3.15
FRONT_AXLE_Z = -3.15
REAR_AXLE_Z = 2.45


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _baked_mesh(scene: trimesh.Scene) -> trimesh.Trimesh:
    meshes: list[trimesh.Trimesh] = []
    for node in scene.graph.nodes_geometry:
        xf, geom_name = scene.graph[node]
        mesh = scene.geometry[geom_name].copy()
        mesh.apply_transform(np.asarray(xf))
        meshes.append(mesh)
    if len(meshes) == 1:
        return meshes[0]
    return trimesh.util.concatenate(meshes)


def _submesh_from_faces(mesh: trimesh.Trimesh, face_indices: np.ndarray) -> trimesh.Trimesh:
    faces = mesh.faces[face_indices]
    unique, inverse = np.unique(faces.reshape(-1), return_inverse=True)
    out = trimesh.Trimesh(
        vertices=mesh.vertices[unique].copy(),
        faces=inverse.reshape((-1, 3)).astype(np.int64),
        process=False,
    )
    if isinstance(mesh.visual, TextureVisuals):
        out.visual = TextureVisuals(uv=mesh.visual.uv[unique].copy(), material=mesh.visual.material)
    return out


def _rotate_y(mesh: trimesh.Trimesh, degrees: float) -> None:
    a = np.deg2rad(degrees)
    mesh.apply_transform(np.array([
        [math.cos(a), 0.0, math.sin(a), 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [-math.sin(a), 0.0, math.cos(a), 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]))


def _piecewise_axle_warp(mesh: trimesh.Trimesh) -> dict[str, float]:
    """Align scanned axle apertures with the proven heavy-bus rig positions.

    The Mint scans are normalized display models rather than dimensionally true
    buses.  After exact endpoint normalization their rear axle is already close
    to the project contract, while the front axle sits about 0.35–0.55 m too far
    aft.  A piecewise-linear longitudinal warp keeps both bumpers and the rear
    axle fixed, moves only the front axle region forward, and avoids the large
    proportional distortion warned about in the staging notes.  The measured
    normalized scan positions are consistent across the three selected shells.
    """
    z_min, z_max = -TARGET_LENGTH * 0.5, TARGET_LENGTH * 0.5
    measured_front = -2.72
    measured_rear = 2.42
    z = mesh.vertices[:, 2].copy()
    out = z.copy()

    # Front segment: endpoint and rear axle fixed, measured front axle moved to
    # the contract position.  Interpolate linearly in the two adjoining spans.
    front_mask = z < measured_rear
    first = (z >= z_min) & (z <= measured_front)
    second = (z > measured_front) & (z < measured_rear)
    if np.any(first):
        t = (z[first] - z_min) / max(1e-6, measured_front - z_min)
        out[first] = z_min + t * (FRONT_AXLE_Z - z_min)
    if np.any(second):
        t = (z[second] - measured_front) / max(1e-6, measured_rear - measured_front)
        out[second] = FRONT_AXLE_Z + t * (measured_rear - FRONT_AXLE_Z)
    # Rear segment is essentially already aligned; still pin it exactly with a
    # tiny linear correction so wheel openings and rigid wheel pivots register.
    rear_mask = z >= measured_rear
    if np.any(rear_mask):
        t = (z[rear_mask] - measured_rear) / max(1e-6, z_max - measured_rear)
        out[rear_mask] = REAR_AXLE_Z + t * (z_max - REAR_AXLE_Z)
    mesh.vertices[:, 2] = out
    return {
        "measured_front_z": measured_front,
        "target_front_z": FRONT_AXLE_Z,
        "measured_rear_z": measured_rear,
        "target_rear_z": REAR_AXLE_Z,
        "front_correction_m": FRONT_AXLE_Z - measured_front,
        "rear_correction_m": REAR_AXLE_Z - measured_rear,
    }


def _weather_and_theme_shell_material(mesh: trimesh.Trimesh, theme_key: str) -> None:
    """Theme-grade the upright scan albedo while preserving baked shading.

    The donor's 2048px atlas is dominated by saturated red body paint and a
    saturated yellow waist stripe, while its glazing, rubber, lamps, brown
    upholstery/cargo and interior greys are much less saturated or occupy a
    different hue.  Round 7 therefore uses a tight HSV paint mask rather than a
    flat whole-material replacement: red/yellow paint is converted into the
    requested white-blue Lanka Ashok, red SLTB-style, or colorful private-bus
    families, but panel shading, seams, grime, glass reflections and non-paint
    details survive in the CC0 texture.
    """
    material = getattr(mesh.visual, "material", None)
    base = getattr(material, "baseColorTexture", None) if material is not None else None
    if base is None:
        return
    rng = np.random.default_rng(6200 + sum(ord(c) for c in theme_key))
    img = base.convert("RGB")
    arr = np.asarray(img).astype(np.float32)
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    diff = mx - mn
    saturation = diff / np.maximum(mx, 1.0)
    hue = np.zeros_like(mx)
    valid = diff > 1.0
    rmax = valid & (mx == r)
    gmax = valid & (mx == g) & ~rmax
    bmax = valid & ~(rmax | gmax)
    hue[rmax] = ((g[rmax] - b[rmax]) / diff[rmax]) % 6.0
    hue[gmax] = ((b[gmax] - r[gmax]) / diff[gmax]) + 2.0
    hue[bmax] = ((r[bmax] - g[bmax]) / diff[bmax]) + 4.0
    hue /= 6.0

    # Validated normalized-RGB gates from the round-7 recolor prototype.  They
    # are intentionally tighter than a hue-only paint test: brown/orange cargo,
    # upholstery, amber lenses and wood tones retain their scan color while the
    # donor's clean red body and yellow waist stripe are rethemed.
    red_paint = (r > g * 1.25) & (r > b * 1.25) & (saturation > .52) & (mx > .16 * 255.0)
    yellow_paint = (r > .34 * 255.0) & (g > .24 * 255.0) & (b < .28 * 255.0) & (np.abs(r - g) < .28 * 255.0) & (saturation > .42)

    if theme_key == "silver_arrow_bus":
        # White/blue Lanka Ashok-style service livery.  The white target is
        # intentionally below paper-white so golden-hour exposure does not clip.
        red_target = np.array((205, 214, 222), dtype=np.float32)
        yellow_target = np.array((22, 94, 190), dtype=np.float32)
    elif theme_key == "crimson_royal_bus":
        # Waxed but service-worn SLTB-style red with a restrained cream/gold waistband.
        red_target = np.array((150, 20, 24), dtype=np.float32)
        yellow_target = np.array((232, 170, 35), dtype=np.float32)
    else:
        # Decorated private-bus family: deep emerald body plus saturated gold/orange
        # waistband, serving as a substrate for the original procedural ornaments.
        red_target = np.array((22, 120, 70), dtype=np.float32)
        yellow_target = np.array((238, 180, 35), dtype=np.float32)

    luma = arr[:, :, 0] * .2126 + arr[:, :, 1] * .7152 + arr[:, :, 2] * .0722
    for mask, target in ((red_paint, red_target), (yellow_paint, yellow_target)):
        if not np.any(mask):
            continue
        median_luma = float(np.median(luma[mask]))
        shade = np.clip(luma / max(median_luma, 1.0), .45, 1.45)
        # Softly compress only extreme highlights rather than flattening the
        # baked scan shading into a vector fill.
        shade = np.where(shade > 1.18, 1.18 + (shade - 1.18) * .62, shade)
        arr[mask] = target[None, :] * shade[mask][:, None]

    w, h = img.size
    coarse = rng.normal(0.0, 1.0, (72, 72)).astype(np.float32)
    coarse_img = Image.fromarray(np.clip(coarse * 30 + 128, 0, 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR)
    broad = (np.asarray(coarse_img).astype(np.float32) - 128.0) / 30.0
    fine = rng.normal(0.0, 1.0, (h, w)).astype(np.float32)
    original_mean = arr.mean(axis=(0, 1), keepdims=True)
    arr += broad[:, :, None] * 5.8 + fine[:, :, None] * 1.35
    # Coherent rain-wash and horizontal clearcoat brushing belong to painted
    # sheet metal, not upholstery/glazing.  Unlike pixel noise, this survives
    # 720p mipmapping as the restrained orange-peel/edge-wear variation the
    # critic still reads as missing from the upright Lanka service shells.
    yy_img = np.arange(h, dtype=np.float32)[:, None]
    xx_img = np.arange(w, dtype=np.float32)[None, :]
    paint_union = (red_paint | yellow_paint).astype(np.float32)
    rain_columns = np.sin(xx_img * .031 + broad * .8) * .5 + np.sin(xx_img * .011 - .7) * .5
    vertical_weight = np.clip((yy_img / max(1.0, h - 1.0) - .18) / .82, 0.0, 1.0)
    brushed = np.sin(yy_img * .17 + broad * .55) * .5
    paint_wash = (rain_columns * vertical_weight * 4.2 + brushed * 2.2) * paint_union
    arr += paint_wash[:, :, None]
    arr -= arr.mean(axis=(0, 1), keepdims=True) - original_mean
    # Exposure-safe scan albedo: the photogrammetry stores several window/glass
    # reflections as nearly paper-white neutral rectangles, which otherwise read
    # as clipped featureless slots under the game's golden-hour sun.  Compress
    # only very bright low-saturation pixels; colored paint, warm upholstery,
    # rubber, lamps and midtone metal shading are untouched.
    out_luma = arr[:, :, 0] * .2126 + arr[:, :, 1] * .7152 + arr[:, :, 2] * .0722
    out_range = arr.max(axis=2) - arr.min(axis=2)
    clipped_neutral = (out_luma > 222.0) & (out_range < 32.0)
    arr[clipped_neutral] *= .86
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    material.baseColorTexture = out.filter(ImageFilter.UnsharpMask(radius=1.2, percent=20, threshold=4))

    # Strengthen micro-normal response very slightly; the scans already carry
    # panel normal detail, so only fine paint orange-peel is added.
    nrm = getattr(material, "normalTexture", None)
    if nrm is not None:
        ni = nrm.convert("RGB")
        na = np.asarray(ni).astype(np.float32)
        noise = rng.normal(0.0, 1.0, na.shape[:2]).astype(np.float32)
        na[:, :, 0] += noise * 1.45
        na[:, :, 1] += noise * 1.15
        material.normalTexture = Image.fromarray(np.clip(na, 0, 255).astype(np.uint8), "RGB")

    # Round-8 material integration: break the scan's broad uniformly smooth
    # clearcoat into physically plausible texel-level occlusion/roughness
    # variation.  The Mint ORM atlas already separates rubber/glass/paint at a
    # coarse level; this pass adds only mean-preserving micro weathering and
    # does not flatten or multiply the corrected albedo.  Occlusion is gently
    # deepened in the same crevice/noise pattern so panel seams and rubber
    # reads remain grounded in GL Compatibility's weak contact-shadow model.
    mr_tex = getattr(material, "metallicRoughnessTexture", None)
    if mr_tex is not None:
        mi = mr_tex.convert("RGB")
        mw, mh = mi.size
        ma = np.asarray(mi).astype(np.float32)
        small = rng.normal(0.0, 1.0, (96, 96)).astype(np.float32)
        broad_img = Image.fromarray(np.clip(small * 10.0 + 128.0, 0, 255).astype(np.uint8), "L").resize((mw, mh), Image.Resampling.BILINEAR)
        broad = (np.asarray(broad_img).astype(np.float32) - 128.0) / 10.0
        fine = rng.normal(0.0, 1.0, (mh, mw)).astype(np.float32)
        rough_delta = broad * 9.5 + fine * 2.8
        ma[:, :, 1] += rough_delta
        positive_wear = np.clip(rough_delta, 0.0, None)
        ma[:, :, 0] -= positive_wear * .18
        # Keep metallic response essentially unchanged but avoid a perfectly
        # uniform scan-metal sheet; variation is tiny because this channel also
        # includes rubber/glass regions.
        ma[:, :, 2] += np.clip(broad, -1.0, 1.0) * 1.4
        material.metallicRoughnessTexture = Image.fromarray(np.clip(ma, 0, 255).astype(np.uint8), "RGB")


def _retheme_upper_sidewall_scan_artifacts(mesh: trimesh.Trimesh, theme_key: str) -> int:
    """Regrade only UV texels used by the pale upper-sidewall scan strips.

    The upright donor atlas contains several low-saturation grey primer/metal
    rectangles.  Broadly recolouring all neutral texels would destroy seats,
    window reflections and interior metal, but final-mesh triangle centroids
    identify exactly which UV islands are used by the narrow exterior strip
    above the side-window band.  Rasterizing those triangles lets us remove the
    repeating pale UV/overlay patches on the red/private buses while preserving
    baked seams, rivets, grime and all unrelated interior/detail texels.
    Returns the number of regraded texels for manifest diagnostics.
    """
    visual = getattr(mesh, "visual", None)
    material = getattr(visual, "material", None) if visual is not None else None
    base = getattr(material, "baseColorTexture", None) if material is not None else None
    uv = getattr(visual, "uv", None) if visual is not None else None
    if base is None or uv is None or len(uv) != len(mesh.vertices):
        return 0
    img = base.convert("RGB")
    w, h = img.size
    centers = mesh.triangles_center
    selected = (
        (centers[:, 1] > 2.42)
        & (centers[:, 1] < 2.72)
        & (np.abs(centers[:, 0]) > .72)
        & (np.abs(centers[:, 0]) < 1.35)
        & (centers[:, 2] > -4.50)
        & (centers[:, 2] < 4.50)
    )
    if not np.any(selected):
        return 0

    mask_img = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask_img)
    for face in mesh.faces[selected]:
        pts: list[tuple[float, float]] = []
        for vertex_index in face:
            u, v = uv[int(vertex_index)]
            # trimesh exposes texture V in its internal bottom-up convention;
            # PIL image rows are top-down, hence the vertical inversion.
            pts.append((float(u) * (w - 1), float(1.0 - v) * (h - 1)))
        # Skip rare UV seams rather than painting a huge false quad across the atlas.
        if max(p[0] for p in pts) - min(p[0] for p in pts) > w * .5:
            continue
        if max(p[1] for p in pts) - min(p[1] for p in pts) > h * .5:
            continue
        draw.polygon(pts, fill=255)
    # One texel of dilation covers rasterization seams without bleeding into
    # neighbouring window/seat islands in any visually meaningful way.
    mask = np.asarray(mask_img.filter(ImageFilter.MaxFilter(3))) > 0

    arr = np.asarray(img, dtype=np.float32)
    luma = arr[:, :, 0] * .2126 + arr[:, :, 1] * .7152 + arr[:, :, 2] * .0722
    chroma = arr.max(axis=2) - arr.min(axis=2)
    red_channel, green_channel, blue_channel = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    red_paint = (red_channel > green_channel * 1.12) & (red_channel > blue_channel * 1.12)
    yellow_paint = (red_channel > blue_channel * 1.28) & (green_channel > blue_channel * 1.18)
    # Round-10 audit of the actual sidewall UV islands: the previous pass only
    # caught low-chroma primer texels.  The donor's upper wall alternates those
    # primer rectangles with very bright red/yellow scan paint, so even after
    # hue binding it mipmapped into repeating pale vertical bands in Godot.
    # Treat every bright paint/primer texel in this narrow above-window strip
    # as manufactured outer paint, while excluding genuinely dark rubber,
    # pillar shadow and mechanical detail.  This is intentionally stronger than
    # the old pale-only test but still tightly constrained by the rasterized
    # sidewall triangles; seats/glazing/interior atlas regions are unaffected.
    paint_or_primer = mask & (luma > 56.0) & ((chroma < 118.0) | red_paint | yellow_paint)
    count = int(np.count_nonzero(paint_or_primer))
    if count < 32:
        return 0

    if theme_key == "silver_arrow_bus":
        # Exposure-safe blue-grey service white: bright enough to read as the
        # white/blue Lanka Ashok family, but never paper-white primer.
        target = np.array((162.0, 178.0, 190.0), dtype=np.float32)
    elif theme_key == "crimson_royal_bus":
        target = np.array((118.0, 16.0, 20.0), dtype=np.float32)
    else:
        target = np.array((18.0, 91.0, 56.0), dtype=np.float32)
    median_luma = max(1.0, float(np.median(luma[paint_or_primer])))
    # Compress the scan's harsh white/paint luminance ratio instead of carrying
    # it into the recolor.  A 0.68-1.12 range preserves seams, rivets and wash
    # shading but cannot recreate the rejected pale bands at evidence distance.
    shade = np.clip(.88 + .44 * (luma / median_luma - 1.0), .68, 1.12)
    # Bind hue strongly to service paint while retaining a small amount of the
    # original texel for dirt/chroma irregularity.  The result is a continuous
    # manufactured sidewall, not sidecar-like pasted ribbons or scan primer.
    arr[paint_or_primer] = arr[paint_or_primer] * .10 + target[None, :] * shade[paint_or_primer][:, None] * .90
    material.baseColorTexture = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    return count


def prepare_regional_shell(theme_key: str) -> tuple[trimesh.Trimesh, dict[str, object]]:
    """Return a normalized upright regional shell with rig conflict areas opened.

    The shell retains painted body, upright glazing surrounds, mirrors, panel
    seams, lights and texture-derived PBR detail.  Faces are removed where the
    existing rigged implementation must remain functional or visible, and the
    scan's fused luggage/rack roof zone is replaced by the clean procedural
    Lanka service-bus crown.
    """
    spec = THEME_SHELLS[theme_key]
    src = STAGING / str(spec["file"])
    scene = trimesh.load(str(src), force="scene")
    mesh = _baked_mesh(scene)
    _weather_and_theme_shell_material(mesh, theme_key)
    source_extents = mesh.bounds[1] - mesh.bounds[0]

    # Remove the donor's tall loose suitcases/cargo pile **before** dimensional
    # normalization.  Round-7 inspection showed that the cargo had been included
    # in the source height used for scaling, making the actual bus shell only
    # about 2.55 m tall and leaving the rejected curved-coach roof/upper glass
    # visible above it.  In this fixed-hash scan the dense roof sheet ends at
    # roughly the 78th height percentile; sparse suitcase vertices continue
    # upward from there.  Remove only clearly central high cargo, retaining the
    # roof sheet and outer rails.
    src_centers = mesh.triangles_center
    src_min_y = float(mesh.bounds[0, 1])
    roof_sheet_source_y = float(np.percentile(mesh.vertices[:, 1], 78.0))
    cargo_floor_y = roof_sheet_source_y + 0.012
    roof_cargo_src = (
        (src_centers[:, 1] > cargo_floor_y)
        & (np.abs(src_centers[:, 0]) < .36)
        & (np.abs(src_centers[:, 2]) < .74)
    )
    roof_cargo_faces_removed = int(np.count_nonzero(roof_cargo_src))
    if roof_cargo_faces_removed:
        mesh = _submesh_from_faces(mesh, np.flatnonzero(~roof_cargo_src))

    # Independent-axis dimensional correction is intentional.  Width/length use
    # the full scan envelope, while height uses the cargo-free roof sheet rather
    # than the temporary luggage stack.  This restores the gameplay 10.30 x
    # 2.44 x 3.15 m upright-bus envelope without squashing the body.
    sx = TARGET_WIDTH / float(source_extents[0])
    body_source_height = max(1e-6, roof_sheet_source_y - src_min_y)
    sy = TARGET_HEIGHT / body_source_height
    sz = TARGET_LENGTH / float(source_extents[2])
    mesh.apply_transform(np.diag([sx, sy, sz, 1.0]))

    # Mint bus fronts point +Z (mirrors/windscreen are at the positive end).
    # The project contract is forward -Z.
    _rotate_y(mesh, 180.0)
    bounds = mesh.bounds
    center_xz = (bounds[0] + bounds[1]) * 0.5
    mesh.apply_translation([-center_xz[0], -bounds[0, 1], -center_xz[2]])
    warp = _piecewise_axle_warp(mesh)

    centers = mesh.triangles_center
    remove = np.zeros(len(mesh.faces), dtype=bool)

    # Catch lower suitcase/blanket faces that straddled the conservative source-
    # space cargo floor.  After body-height normalization the true roof sheet is
    # at the 3.15 m contract height; central geometry significantly above that
    # cannot be roof sheet and is residual Indian-state luggage, not a Lanka
    # Ashok service-bus feature.
    face_max_y = mesh.vertices[:, 1][mesh.faces].max(axis=1)
    residual_roof_cargo = (
        (face_max_y > 3.18)
        & (np.abs(centers[:, 0]) < .90)
        & (centers[:, 2] > -4.28)
        & (centers[:, 2] < 4.05)
    )
    remove |= residual_roof_cargo
    roof_cargo_faces_removed += int(np.count_nonzero(residual_roof_cargo))

    # Remove the scan's roof/upper cant-rail zone as well.  Its fused suitcase
    # bottoms, ropes and white metal rack tubes cannot be separated cleanly
    # because the scan is one photogrammetric mesh.  The first conservative
    # 2.92 m cut still left disconnected white longitudinal tubes floating over
    # the procedural crown in the round-8 preview; Lanka Ashok/Viking service
    # buses have clean non-AC roofs, not luggage scaffolding.  Cutting just
    # above the rectangular window band preserves the upright sidewall texture
    # while the manufactured crowned cap and rolled edge close the small upper
    # gap.  Retaining the scan on sidewalls/front/rear preserves the useful
    # upright panel detail without reintroducing the rejected roof rails.
    central_roof_deck = (
        (face_max_y > 2.70)
        & (centers[:, 2] > -5.02)
        & (centers[:, 2] < 5.02)
    )
    remove |= central_roof_deck
    roof_cargo_faces_removed += int(np.count_nonzero(central_roof_deck))

    # Donor tires/rims are fragmented into dozens of small disconnected vertex
    # components.  A purely spatial cylindrical cut leaves crescent-shaped black
    # shards around the aperture, so first delete complete compact components
    # whose centers lie in either wheel envelope.  Large body panels span far
    # beyond 1.3 m in Y/Z and are deliberately excluded here; the smaller spatial
    # cut below opens the sheet metal arches themselves.
    from scipy import sparse
    from scipy.sparse.csgraph import connected_components

    rows: list[int] = []
    cols: list[int] = []
    for face in mesh.faces:
        a, b, c = (int(v) for v in face)
        rows.extend((a, b, b, c, c, a))
        cols.extend((b, a, c, b, a, c))
    graph = sparse.csr_matrix(
        (np.ones(len(rows), dtype=np.uint8), (rows, cols)),
        shape=(len(mesh.vertices), len(mesh.vertices)),
    )
    component_count, labels = connected_components(graph, directed=False)
    face_component = labels[mesh.faces[:, 0]]
    component_faces_removed = 0
    for component in range(component_count):
        vertex_indices = np.flatnonzero(labels == component)
        if len(vertex_indices) < 4:
            continue
        verts = mesh.vertices[vertex_indices]
        if float(np.max(np.ptp(verts[:, 1:3], axis=0))) > 1.30:
            continue
        centroid = verts.mean(axis=0)
        if centroid[1] > 1.18:
            continue
        for wz in (FRONT_AXLE_Z, REAR_AXLE_Z):
            radial = math.hypot(float(centroid[1] - 0.50), float(centroid[2] - wz))
            if radial < 0.82:
                faces = np.flatnonzero(face_component == component)
                remove[faces] = True
                component_faces_removed += len(faces)
                break

    # Open the surrounding sheet-metal arches as well.  Rigged 0.50 m wheels,
    # black inner tubs and rubber moldings underneath cover the edge of this cut.
    wheel_radius = 0.66
    for wz in (FRONT_AXLE_Z, REAR_AXLE_Z):
        radial = np.sqrt((centers[:, 1] - 0.50) ** 2 + (centers[:, 2] - wz) ** 2)
        remove |= (radial < wheel_radius) & (centers[:, 1] < 1.15)

    # Working left-side sliding door apertures.  These openings exactly match
    # the proven Door_Front/Door_Rear panel positions; the rigged panels close
    # them normally and reveal a genuine hole rather than a painted closed door
    # when animated open.
    left_outer = centers[:, 0] < -0.90
    door_y = (centers[:, 1] > 0.52) & (centers[:, 1] < 2.55)
    front_door = (centers[:, 2] > -4.60) & (centers[:, 2] < -3.70)
    rear_door = (centers[:, 2] > 0.52) & (centers[:, 2] < 1.45)
    remove |= left_outer & door_y & (front_door | rear_door)

    # Windscreen must be a real opening for the cockpit camera.  The shell's
    # textured black outer surround remains in place; the existing transparent
    # windscreen/interior underneath supplies glazing depth.  Avoid the upper
    # destination-board brow by limiting the cut to the main glazed band.
    windscreen = (
        (centers[:, 2] < -4.31)
        & (centers[:, 1] > 1.28)
        & (centers[:, 1] < 2.50)
        & (np.abs(centers[:, 0]) < 1.04)
        # Preserve the scan's strong center pillar/rubber mullion.  Only the two
        # glass apertures are opened for cockpit visibility; this is a defining
        # Lanka Ashok/Viking front cue and must not be swallowed by the generic
        # underlying donor glazing.
        & (np.abs(centers[:, 0]) > .070)
    )
    remove |= windscreen

    # Round-8 glazing-depth correction: open the repeated rectangular side
    # windows as well.  Round 7 retained the donor's attractive upright outer
    # skin, but its window glass was only baked into the opaque photogrammetry
    # surface, so seats/passengers could never produce the interior parallax the
    # critic correctly called out.  The underlying rigged city bus already has
    # transparent glazing, seats, poles, passengers, rubber gaskets and center
    # mullions sitting a few centimetres inboard.  The first round-8 cut used a
    # face-normal test to avoid disturbing the painted skin, but crumpled scan
    # glass fragments are rotated enough that their normals fail that test;
    # they appeared as jagged white lightning-like shards across several sashes.
    # Inside the tightly bounded sash rectangles those fragments have no useful
    # exterior-panel role, so remove every scan triangle whose centre lies in
    # the opening volume regardless of normal direction.  Endpoint/height
    # margins retain the donor's strong vertical pillar rhythm, top rail and
    # lower sill rather than turning the side into one continuous glass cage.
    side_window_spans = [
        (-3.62, -2.72), (-2.42, -1.52), (-1.22, -0.32),
        (0.02, 0.92), (1.55, 2.48), (2.82, 4.34),
    ]
    # The scan also contains pleated curtain/cracked-plastic fragments attached
    # at sash edges and pillar boundaries.  Their centres often fall in the
    # deliberate endpoint margins, where they render as repeating white
    # lightning/zigzag teeth.  Those fragments have no structural role: the
    # procedural bus already supplies black pillar covers, rubber gaskets,
    # centre mullions, transparent glazing, seats and occupants.  Open the full
    # continuous rectangular window band on both sides; the added manufactured
    # pillar geometry preserves the correct rhythm without torn-scan artifacts.
    side_window_openings = (
        (np.abs(centers[:, 0]) > .58)
        & (centers[:, 1] > 1.48)
        & (centers[:, 1] < 2.44)
        & (centers[:, 2] > -4.42)
        & (centers[:, 2] < 4.48)
    )
    side_window_faces_removed = int(np.count_nonzero(side_window_openings & ~remove))
    remove |= side_window_openings

    # Round-11 front-corner scar excision.  The donor photogrammetry is folded
    # and self-intersecting where the left front service door, first sash and
    # curved nose meet.  Centroid-based window/door cuts necessarily leave some
    # of those crumpled triangles behind; they render as large cream zigzag
    # flakes wrapped around the corner.  This area is already rebuilt by the
    # rigged sliding door, outer vinyl, manufactured sash/pillar layer, upper
    # cant rail and procedural fascia, so the corrupt scan triangles have no
    # useful role.  Remove the bounded scar volume on the passenger/left side
    # only; the clean right-side driver window scan detail is retained.
    front_left_scar = (
        (centers[:, 0] < -.18)
        & (centers[:, 2] > -5.12)
        & (centers[:, 2] < -2.70)
        & (centers[:, 1] > .25)
        & (centers[:, 1] < 2.78)
    )
    front_left_scar_faces_removed = int(np.count_nonzero(front_left_scar & ~remove))
    remove |= front_left_scar

    # Likewise, the scan's cut roof/cant-rail boundary is not a flat clean
    # sheet: triangles surviving the cargo/roof deletion drape downward as
    # blue-white triangular ribbons floating above the upper sidewall.  The
    # round-11 manufactured cant rail and rolled crown now close this exact
    # volume, so remove all high outer scan fragments rather than trying to
    # preserve unusable torn photogrammetry.
    upper_cant_scar = (
        (np.abs(centers[:, 0]) > .52)
        & (centers[:, 1] > 2.42)
        & (centers[:, 2] > -4.78)
        & (centers[:, 2] < 4.78)
    )
    upper_cant_scar_faces_removed = int(np.count_nonzero(upper_cant_scar & ~remove))
    remove |= upper_cant_scar

    # The procedural Lanka fascia already supplies the upright flat front,
    # split windscreen rubber, grille, lamps, valance, wordmark and destination
    # pod.  Scan triangles on the curved nose cap z<-4.75 are therefore not a
    # useful authored layer: they are the remaining source of grey crumpled
    # fragments and blue triangular shards around the front-door corner.  Cut
    # the whole scan nose cap in the body band.  The side scan begins behind
    # this plane and continues to provide useful upright panel/weathering
    # detail along the rest of the bus.
    front_cap_scar = (
        (centers[:, 2] < -4.75)
        & (centers[:, 1] > .25)
        & (centers[:, 1] < 2.78)
    )
    front_cap_scar_faces_removed = int(np.count_nonzero(front_cap_scar & ~remove))
    remove |= front_cap_scar

    kept = _submesh_from_faces(mesh, np.flatnonzero(~remove))
    upper_sidewall_pale_texels_rethemed = _retheme_upper_sidewall_scan_artifacts(kept, theme_key)
    removed_faces = int(np.count_nonzero(remove))
    bounds = kept.bounds
    info: dict[str, object] = {
        "source_file": spec["file"],
        "source_url": f"https://mint.gg/free-3d-models/{spec['slug']}",
        "license": "CC0 1.0/public domain (Mint.gg)",
        "source_sha256_expected": spec["sha256"],
        "source_sha256": sha256(src),
        "source_extents_xyz": [round(float(v), 5) for v in source_extents],
        "independent_scale_xyz": [round(float(v), 5) for v in (sx, sy, sz)],
        "coordinate_contract": "forward -Z, up +Y, X/Z centered, lowest donor wheel vertex grounded before wheel removal",
        "axle_alignment": warp,
        "openings": {
            "wheel_faces_removed_at_contract_axles": True,
            "left_door_apertures": [[-4.60, -3.70], [0.52, 1.45]],
            "windscreen_opening_for_cockpit": True,
            "side_window_openings_for_interior_parallax": side_window_spans,
            "side_window_faces_removed": side_window_faces_removed,
            "front_left_crumpled_scan_scar_faces_removed": front_left_scar_faces_removed,
            "upper_cant_rail_crumpled_scan_faces_removed": upper_cant_scar_faces_removed,
            "front_cap_crumpled_scan_faces_removed": front_cap_scar_faces_removed,
            "removed_face_count": removed_faces,
            "wheel_component_face_removals": component_faces_removed,
            "roof_cargo_faces_removed_for_lanka_service_silhouette": roof_cargo_faces_removed,
        },
        "verification": {
            "upper_sidewall_pale_texels_rethemed": upper_sidewall_pale_texels_rethemed,
            "extents_xyz": [round(float(v), 4) for v in (bounds[1] - bounds[0])],
            "min_y": round(float(bounds[0, 1]), 5),
            "faces": int(len(kept.faces)),
        },
    }
    if sha256(src) != spec["sha256"]:
        raise RuntimeError(f"staged shell hash mismatch for {src}")
    return kept, info
