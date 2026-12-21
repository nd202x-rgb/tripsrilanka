#!/usr/bin/env python3
"""Round-13 environment asset preparation.

Strictly asset-only post-cap critic response targeting systemic blockers rather
than isolated variants:

* continuous close vegetation (verge runs, dense undergrowth thickets, palm-base
  skirts) so separated spiky alpha-card grass and bare palm bases disappear from
  camera-visible corridors;
* tightly conforming asphalt shoulder/wear/trackbed detail embedded in the
  surface rather than floating black squiggles;
* deep veranda/zinc occluder pieces that sit in front of scan-dominant
  architecture and push repetitive procedural rectangular rows into the
  background;
* eroded contact occlusion and a restrained warm luminous haze card.

No reference-image pixels, copyrighted artwork, non-commercial assets or runtime
albedo multipliers are used.  Everything is original procedural generation or a
derivative of staged CC0 scan inputs.  This script does not touch world/gameplay
integration and does not commit anything.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np
import trimesh

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS = REPO_ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import texture_gen  # noqa: E402
import build_environment_round7_assets as env7  # noqa: E402
import build_environment_round10_assets as env10  # noqa: E402
import build_environment_round11_assets as env11  # noqa: E402
import build_environment_round12_assets as env12  # noqa: E402

OUT = REPO_ROOT / "assets" / "models" / "environment"
WORLD_TEX = REPO_ROOT / "assets" / "textures" / "world"
MANIFEST = OUT / "environment_round13_asset_manifest.json"


def _tex(name: str) -> "object":
    return env7._load_rgba(name)


def _rect_noise(width: int, height: int, seed: int) -> np.ndarray:
    return env12._rect_noise(width, height, seed)


# ---------------------------------------------------------------------------
# Continuous verge grass runs (replace spiky isolated alpha tufts)
# ---------------------------------------------------------------------------

def build_grass_verge_run(filename: str, seed: int, *, flip: bool = False) -> dict:
    """8m continuous dense grass verge strip with crossfall relief, opaque blade
    fringe and embedded stones.  Designed to end the 'separated spiky card' look:
    the surface itself is a continuous vegetated skin, blades only break the
    silhouette edges.
    """
    rng = np.random.default_rng(seed)
    scene = trimesh.Scene()
    width, depth = 8.0, 1.75
    grass_mat = env7._pbr_material(_tex("verge_grass_continuous_round13_albedo.png"),
                                   double_sided=True, roughness=0.94, metallic=0.0)
    # Reuse the round-12 relief-mesh approach at larger scale with denser sampling.
    nx, nz = 40, 10
    verts, uvs, faces = [], [], []
    for iz in range(nz + 1):
        z = -depth / 2 + depth * iz / nz
        for ix in range(nx + 1):
            x = -width / 2 + width * ix / nx
            cross = (z + depth / 2) / depth
            bump = (math.sin(ix * 0.83 + iz * 1.31 + seed) * 0.011
                    + math.sin(ix * 0.29 - iz * 0.53 + seed * 0.7) * 0.014
                    + float(rng.uniform(-0.004, 0.004)))
            y = max(0.002, 0.004 + cross * 0.055 + bump)
            verts.append([x, y, z])
            uvs.append([ix / nx * 3.6, iz / nz * 1.0])
    rowlen = nx + 1
    for iz in range(nz):
        for ix in range(nx):
            a = iz * rowlen + ix
            faces.extend([[a, a + rowlen, a + rowlen + 1], [a, a + rowlen + 1, a + 1]])
    skin = trimesh.Trimesh(vertices=np.asarray(verts), faces=np.asarray(faces), process=False)
    skin.visual = trimesh.visual.TextureVisuals(uv=np.asarray(uvs), material=grass_mat)
    if flip:
        uv = np.asarray(skin.visual.uv).copy()
        uv[:, 0] = 1.0 - uv[:, 0]
        skin.visual.uv = uv
    scene.add_geometry(skin, geom_name="continuous_olive_grass_verge_skin")

    # Opaque blade fringe concentrated at the outer (vegetated) edge and in interior
    # clumps, avoiding the uniform combed look.  Blades lean outward/downhill.
    centers = []
    for i in range(26):
        x = float(rng.uniform(-3.9, 3.9))
        z = float(rng.uniform(0.05, 0.80))
        centers.append((x, 0.045 + z * 0.06, z))
    for i in range(9):
        centers.append((float(rng.uniform(-3.85, 3.85)), 0.05, float(rng.uniform(-0.75, 0.0))))
    grass = env11._solid_grass_batch(seed + 40, centers, dry_fraction=0.46, radius=0.20, count_per_center=22)
    scene.add_geometry(grass, geom_name="continuous_opaque_verge_blade_fringe")

    # A few embedded stones and laterite clods along the inner (road-side) edge.
    stone_mats = [
        env7._pbr_material(env7._noise_texture(seed + 5, (96, 88, 74)), roughness=0.97, metallic=0.0),
        env7._pbr_material(env7._noise_texture(seed + 6, (118, 84, 55)), roughness=0.96, metallic=0.0),
    ]
    stones = []
    for i in range(16):
        x = float(rng.uniform(-3.9, 3.9))
        z = float(rng.uniform(-0.82, -0.28))
        sc = float(rng.uniform(0.012, 0.042))
        stones.append(env10._angular_ballast_rock(seed + 90 + i,
                      (sc * float(rng.uniform(1.2, 1.9)), sc * 0.5, sc), (x, -0.004, z),
                      stone_mats[int(rng.integers(0, len(stone_mats)))]))
    scene.add_geometry(trimesh.util.concatenate(stones), geom_name="embedded_verge_edge_stones")

    row = env7._export_scene(scene, filename)
    row.update({
        "use": "8m continuous dense grass verge run for road/rail edges in close/mid corridors; replaces isolated spiky alpha tufts",
        "orientation": "local X follows the road/rail; local -Z is the road side and +Z the outer vegetated shoulder",
        "integration_note": "chain A/B variants end-to-end with small yaw/height jitter and overlap 0.2-0.4m so no seam or repeat reads; do not use as a floating plane — butt the -Z edge into the shoulder dust strip",
        "alpha_behavior": "fully opaque geometry skin and blades; no alpha cards anywhere in this asset",
    })
    return row


# ---------------------------------------------------------------------------
# Dense continuous undergrowth thickets
# ---------------------------------------------------------------------------

def _atlas_card(width: float, height: float, cell: int, material) -> trimesh.Trimesh:
    """Vertical alpha-MASK card mapped to one cell of the 2x2 undergrowth atlas."""
    verts = np.array([
        [-width / 2, 0.0, 0.0],
        [width / 2, 0.0, 0.0],
        [width / 2, height, 0.0],
        [-width / 2, height, 0.0],
    ], dtype=np.float64)
    faces = np.array([[0, 1, 2], [0, 2, 3]], dtype=np.int64)
    u0 = 0.5 * (cell % 2)
    v0 = 0.5 * (cell // 2)
    inset = 0.012
    uvs = np.array([
        [u0 + inset, v0 + inset],
        [u0 + 0.5 - inset, v0 + inset],
        [u0 + 0.5 - inset, v0 + 0.5 - inset],
        [u0 + inset, v0 + 0.5 - inset],
    ], dtype=np.float64)
    mesh = trimesh.Trimesh(vertices=verts, faces=faces, process=False)
    mesh.visual = trimesh.visual.TextureVisuals(uv=uvs, material=material)
    return mesh


def build_undergrowth_thicket(filename: str, seed: int) -> dict:
    """3.4m continuous dense thicket volume: layered alpha-MASK broadleaf atlas
    cards in front/mid/back planes plus an opaque blade core.  Cards overlap and
    interleave so the mass reads as continuous vegetation rather than separated
    spiky tufts, and large leaf shapes avoid the noisy far sparkle of thin grass.
    """
    rng = np.random.default_rng(seed)
    scene = trimesh.Scene()
    atlas_mat = env7._pbr_material(_tex("undergrowth_atlas_round13.png"), alpha_mode="MASK", alpha_cutoff=0.38,
                                   double_sided=True, roughness=0.92, metallic=0.0)
    width, height, depth = 3.4, 1.45, 1.15

    # Three staggered depth layers of overlapping cards with varied cells/yaw.
    layers = [(-depth * 0.42, 5, 1.30), (0.0, 6, 1.45), (depth * 0.42, 5, 1.22)]
    card_i = 0
    for li, (zoff, count, hscale) in enumerate(layers):
        spacing = width / count
        for i in range(count):
            x = -width / 2 + spacing * (i + 0.5) + float(rng.uniform(-0.14, 0.14))
            cw = spacing * float(rng.uniform(1.45, 1.85))  # heavy overlap = continuity
            ch = height * hscale / 1.45 * float(rng.uniform(0.86, 1.04))
            cell = int(rng.integers(0, 4))
            card = _atlas_card(cw, ch, cell, atlas_mat)
            yaw = float(rng.uniform(-0.38, 0.38)) + (math.pi / 2 if rng.random() < 0.22 else 0.0)
            card.apply_transform(trimesh.transformations.rotation_matrix(yaw, [0, 1, 0]))
            card.apply_translation((x, 0.0, zoff + float(rng.uniform(-0.08, 0.08))))
            scene.add_geometry(card, geom_name=f"overlapping_broadleaf_card_{li}_{card_i}")
            card_i += 1

    # Opaque blade/grass core at the base hides card bottom edges and trunk/ground
    # intersection lines — the most common 'floating cardboard' giveaway.
    centers = []
    for i in range(16):
        centers.append((float(rng.uniform(-1.6, 1.6)), 0.02, float(rng.uniform(-0.5, 0.5))))
    grass = env11._solid_grass_batch(seed + 70, centers, dry_fraction=0.34, radius=0.24, count_per_center=24)
    scene.add_geometry(grass, geom_name="opaque_thicket_base_core")

    # Grounding litter and eroded contact at the base.
    litter_mat = env7._pbr_material(_tex("wet_coconut_litter_round12.png"), alpha_mode="MASK", alpha_cutoff=0.15,
                                    double_sided=True, roughness=0.97, metallic=0.0)
    for li in range(4):
        patch = env7._irregular_patch(float(rng.uniform(0.3, 0.55)), float(rng.uniform(0.2, 0.36)), litter_mat,
                                      seed + 150 + li, segments=20)
        patch.apply_transform(trimesh.transformations.rotation_matrix(float(rng.uniform(0, math.tau)), [0, 1, 0]))
        patch.apply_translation((float(rng.uniform(-1.4, 1.4)), 0.014 + li * 0.0008, float(rng.uniform(-0.5, 0.5))))
        scene.add_geometry(patch, geom_name=f"thicket_base_litter_{li}")
    contact_mat = env7._pbr_material(_tex("eroded_contact_shadow_round13.png"), alpha_mode="BLEND",
                                     double_sided=True, roughness=1.0, metallic=0.0)
    contact = env7._quad_mesh(width * 0.94, depth * 1.35, contact_mat, horizontal=True)
    contact.apply_translation((0.0, 0.004, 0.0))
    scene.add_geometry(contact, geom_name="eroded_thicket_ground_contact")

    row = env7._export_scene(scene, filename)
    row.update({
        "use": "continuous dense broadleaf undergrowth volume for verge/midground layering, palm-base occlusion and hiding procedural rows' ground lines",
        "integration_note": "chain A/B or mirror with 0.3-0.6m overlap for continuous belts; never place as isolated single clumps in hero view — continuity is the point",
        "alpha_behavior": "alpha MASK broadleaf cards with 0.38 cutoff (no semi-transparent sorting issues in GL Compatibility); base core and litter are opaque geometry",
    })
    return row


# ---------------------------------------------------------------------------
# Tightly conforming road/rail surface strips
# ---------------------------------------------------------------------------

def _conformed_strip(width: float, depth: float, material, seed: int, *,
                     crossfall: float = 0.012, edge_taper: bool = True) -> trimesh.Trimesh:
    """Shallow relief skin that sits within millimetres of the host surface.

    Edges taper back down to the host plane so the strip reads as part of the
    surface rather than a floating decal plane; 5-10mm mid-height only.
    """
    rng = np.random.default_rng(seed)
    nx, nz = 26, 8
    verts, uvs, faces = [], [], []
    for iz in range(nz + 1):
        z = -depth / 2 + depth * iz / nz
        for ix in range(nx + 1):
            x = -width / 2 + width * ix / nx
            cross = (z + depth / 2) / depth
            edge_x = min(1.0, min(ix, nx - ix) / 3.0)
            edge_z = min(1.0, min(iz, nz - iz) / 2.0)
            taper = min(edge_x, edge_z) if edge_taper else 1.0
            bump = math.sin(ix * 1.1 + iz * 0.7 + seed) * 0.0022 + float(rng.uniform(-0.0009, 0.0009))
            y = (0.0025 + cross * crossfall + bump + 0.0045) * taper + 0.0012
            verts.append([x, y, z])
            uvs.append([ix / nx, iz / nz])
    rowlen = nx + 1
    for iz in range(nz):
        for ix in range(nx):
            a = iz * rowlen + ix
            faces.extend([[a, a + rowlen, a + rowlen + 1], [a, a + rowlen + 1, a + 1]])
    mesh = trimesh.Trimesh(vertices=np.asarray(verts), faces=np.asarray(faces), process=False)
    mesh.visual = trimesh.visual.TextureVisuals(uv=np.asarray(uvs), material=material)
    return mesh


def build_shoulder_dust_strip(filename: str, seed: int, *, flip: bool = False) -> dict:
    """8m x 1.1m conformed shoulder edge strip blending asphalt into the dusty
    verge.  Embedded irregular laterite accumulation replaces both over-clean
    lane edges and floating squiggle decals.
    """
    scene = trimesh.Scene()
    mat = env7._pbr_material(_tex("shoulder_dust_accumulation_round13.png"), alpha_mode="BLEND",
                             double_sided=True, roughness=0.99, metallic=0.0)
    strip = _conformed_strip(8.0, 1.1, mat, seed, crossfall=0.02)
    if flip:
        uv = np.asarray(strip.visual.uv).copy()
        uv[:, 0] = 1.0 - uv[:, 0]
        strip.visual.uv = uv
    scene.add_geometry(strip, geom_name="conformed_shoulder_dust_accumulation")
    row = env7._export_scene(scene, filename)
    row.update({
        "use": "tightly conformed road-edge dust/shoulder transition; kills over-clean lane edges without floating decals",
        "orientation": "local X follows the road; V=0 edge is asphalt side, V=1 shoulder side — align to actual lane edge",
        "integration_note": "float only 1-7mm above asphalt, chain with 0.2m overlaps and use A/B flip irregularly; pair with grass verge run butted to its outer edge",
    })
    return row


def build_embedded_wear_overlay(filename: str, seed: int, *, flip: bool = False) -> dict:
    """4m lane-width conformed overlay with wheel-path polish, soft tar snakes and
    dust film.  Alpha is edge-feathered and low so repairs read embedded in the
    binder rather than as hard black squiggles.
    """
    scene = trimesh.Scene()
    mat = env7._pbr_material(_tex("embedded_asphalt_wear_round13.png"), alpha_mode="BLEND",
                             double_sided=True, roughness=0.97, metallic=0.0)
    strip = _conformed_strip(3.6, 4.0, mat, seed, crossfall=0.008)
    if flip:
        uv = np.asarray(strip.visual.uv).copy()
        uv[:, 0] = 1.0 - uv[:, 0]
        strip.visual.uv = uv
        strip.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [0, 1, 0]))
    scene.add_geometry(strip, geom_name="embedded_wheel_wear_tar_receiver")
    row = env7._export_scene(scene, filename)
    row.update({
        "use": "lane-scale embedded wheel-track polish and crack-repair receiver for hero asphalt; aligns wheel bands to actual traffic wheel paths",
        "orientation": "local X across the lane, local Z along travel; wheel bands at +/-0.9m of lane center when X spans the lane",
        "integration_note": "use sparingly on the closest 2-3 asphalt modules only, alternating A/B; never stack with round-12 repair overlays on the same module — choose one per patch",
    })
    return row


def build_trackbed_oil_strip() -> dict:
    """8m oily trackbed center strip with relief: granular ballast tones darkening
    to petroleum-stained center, tightly conformed between the rails.
    """
    scene = trimesh.Scene()
    mat = env7._pbr_material(_tex("trackbed_oily_round13_albedo.png"), double_sided=True, roughness=0.9, metallic=0.0)
    strip = _conformed_strip(8.0, 1.35, mat, 13310, crossfall=0.0, edge_taper=True)
    # U should tile along the rail direction several times for granular density.
    uv = np.asarray(strip.visual.uv).copy()
    uv[:, 0] *= 2.6
    strip.visual.uv = uv
    scene.add_geometry(strip, geom_name="oily_trackbed_center_strip")
    row = env7._export_scene(scene, "trackbed_oil_strip_round13.glb")
    row.update({
        "use": "oily granular trackbed variation strip between/around rails; breaks the clean monolithic rail corridor look",
        "orientation": "local X follows the rails; center band is the oily accumulation zone",
        "integration_note": "conform within millimetres of the ballast top and repeat end-to-end; combine with round-12 verge mats rather than duplicating their shoulder detail",
    })
    return row


# ---------------------------------------------------------------------------
# Deep veranda occluder for scan-dominant street architecture
# ---------------------------------------------------------------------------

def build_veranda_occluder() -> dict:
    """4m deep veranda/arcade frontage piece: masonry columns, fascia, sloped
    weathered-zinc overhang with visible dark warm undercroft, brackets and
    hanging service wires.  Creates real parallax and deep shade in front of
    scan facades so repetitive procedural rectangular rows can recede.  Not a
    building mass itself — a foreground depth occluder.
    """
    scene = trimesh.Scene()
    plaster = env7._pbr_material(_tex("utility_concrete_round12.png"), roughness=0.88, metallic=0.0)
    zinc = env7._pbr_material(_tex("weathered_zinc_round13.png"), roughness=0.55, metallic=0.32, double_sided=True)
    undercroft = env7._pbr_material(_tex("veranda_undercroft_round13.png"), roughness=0.94, metallic=0.0, double_sided=True)
    dark = env7._pbr_material(env7._noise_texture(13410, (38, 36, 33)), roughness=0.72, metallic=0.25)
    timber = env7._pbr_material(_tex("root_bark_round11.png"), roughness=0.9, metallic=0.0)

    # Detail faces local -Z (street side); local X follows the facade line.
    # Three masonry columns with simple capitals and base plinths.
    for ci, cx in enumerate((-1.72, 0.0, 1.72)):
        col = env7._uv_box((0.24, 2.55, 0.24), (cx, 1.275, -1.15), plaster)
        scene.add_geometry(col, geom_name=f"veranda_masonry_column_{ci}")
        cap = env7._uv_box((0.34, 0.12, 0.34), (cx, 2.62, -1.15), plaster)
        scene.add_geometry(cap, geom_name=f"veranda_column_capital_{ci}")
        plinth = env7._uv_box((0.32, 0.20, 0.32), (cx, 0.10, -1.15), plaster)
        scene.add_geometry(plinth, geom_name=f"veranda_column_plinth_{ci}")

    # Fascia beam spanning the columns.
    scene.add_geometry(env7._uv_box((4.0, 0.30, 0.14), (0.0, 2.85, -1.15), timber), geom_name="veranda_fascia_beam")

    # Sloped zinc roof: rotates a thin wide box around its fascia hinge.
    def sloped_panel(width: float, proj: float, center_y: float, z_hinge: float,
                     slope: float, material, name: str, uv_repeat: float = 2.2) -> trimesh.Trimesh:
        panel = env7._uv_box((width, 0.035, proj), (0.0, 0.0, 0.0), material)
        uv = np.asarray(panel.visual.uv).copy()
        uv[:, 0] *= uv_repeat
        uv[:, 1] *= proj / 0.6
        panel.visual.uv = uv
        panel.apply_transform(trimesh.transformations.rotation_matrix(slope, [1, 0, 0]))
        panel.apply_translation((0.0, center_y, z_hinge + proj / 2.0 * math.cos(slope)))
        return panel

    roof = sloped_panel(4.0, 1.5, 3.02, -1.22, 0.22, zinc, "sloped_weathered_zinc_veranda_roof")
    # Move roof toward street: zinc top surface.
    roof.apply_translation((0.0, 0.0, 0.55))
    scene.add_geometry(roof, geom_name="sloped_weathered_zinc_veranda_roof")
    # Undercroft ceiling beneath the roof, slightly inset, warm-dark not black.
    ceiling = sloped_panel(4.0, 1.42, 2.94, -1.18, 0.22, undercroft, "warm_undercroft_ceiling")
    ceiling.apply_translation((0.0, -0.045, 0.55))
    scene.add_geometry(ceiling, geom_name="warm_undercroft_ceiling")

    # Timber rafter tails visible at the street edge.
    for ri in range(9):
        x = -1.9 + ri * 0.475
        rafter = env7._uv_box((0.07, 0.09, 1.35), (x, 2.90, -0.42), timber)
        rafter.apply_transform(trimesh.transformations.rotation_matrix(0.22, [1, 0, 0], point=[x, 2.90, -1.1]))
        scene.add_geometry(rafter, geom_name=f"rafter_tail_{ri}")

    # Gutter at the roof lip plus one downpipe.
    scene.add_geometry(env7._tube([np.array([-2.0, 2.76, 0.26]), np.array([2.0, 2.76, 0.26])], 0.032, zinc), geom_name="veranda_lip_gutter")
    scene.add_geometry(env7._tube([np.array([1.86, 2.76, 0.22]), np.array([1.86, 0.12, 0.22]),
                                   np.array([1.86, 0.06, 0.34])], 0.026, zinc), geom_name="veranda_downpipe")

    # Angle brackets under fascia at each column and a hanging sign hook.
    for ci, cx in enumerate((-1.72, 0.0, 1.72)):
        pts = [np.array([cx, 2.68, -1.15]), np.array([cx, 2.42, -0.92])]
        scene.add_geometry(env7._tube(pts, 0.023, dark), geom_name=f"fascia_angle_bracket_{ci}")
    scene.add_geometry(env7._tube([np.array([0.55, 2.70, -1.12]), np.array([0.55, 2.52, -1.02]),
                                   np.array([0.55, 2.46, -1.06])], 0.011, dark), geom_name="hanging_sign_hook")

    # Irregular sagging service wires beneath the undercroft.
    for wi, y0 in enumerate((2.42, 2.56)):
        pts = []
        for k in range(11):
            t = k / 10.0
            pts.append(np.array([-1.95 + 3.9 * t, y0 - math.sin(math.pi * t) * (0.05 + wi * 0.03), -0.85 - wi * 0.12]))
        scene.add_geometry(env7._tube(pts, 0.0028, dark), geom_name=f"veranda_service_wire_{wi}")

    # Eroded contact occlusion card at column bases and threshold grime.
    contact_mat = env7._pbr_material(_tex("eroded_contact_shadow_round13.png"), alpha_mode="BLEND",
                                     double_sided=True, roughness=1.0, metallic=0.0)
    for ci, cx in enumerate((-1.72, 0.0, 1.72)):
        card = env7._quad_mesh(0.62, 0.62, contact_mat, horizontal=True)
        card.apply_translation((cx, 0.005, -1.15))
        scene.add_geometry(card, geom_name=f"column_base_contact_{ci}")

    row = env7._export_scene(scene, "veranda_occluder_round13.glb")
    row.update({
        "use": "deep veranda/arcade foreground occluder producing real parallax, deep warm shade and street-edge silhouette in front of scan-dominant facades",
        "orientation": "local X follows the facade; detail and overhang project toward local -Z (street); place the fascia line along the scan facade frontage",
        "integration_note": "use at most once per hero street composition aligned to a real scan bay rhythm; never tile uniformly on every building and never use it to decorate procedural rectangular rows back into dominance",
    })
    return row


# ---------------------------------------------------------------------------
# Palm base skirt — hide smooth trunk bottoms and ground intersections
# ---------------------------------------------------------------------------

def build_palm_base_skirt() -> dict:
    """Ring of dense undergrowth cards, opaque blades, exposed roots and litter
    around a scan palm trunk base (inner radius ~0.28m).  Hides the smooth
    cylindrical trunk/ground intersection that makes scan palms read as stuck-in
    props, without covering the trunk's textured upper shaft.
    """
    scene = trimesh.Scene()
    rng = np.random.default_rng(13450)
    atlas_mat = env7._pbr_material(_tex("undergrowth_atlas_round13.png"), alpha_mode="MASK", alpha_cutoff=0.38,
                                   double_sided=True, roughness=0.92, metallic=0.0)
    # Ring of short overlapping broadleaf cards, gapped irregularly.
    count = 8
    for i in range(count):
        if rng.random() < 0.12:
            continue  # irregular gaps keep it organic
        ang = math.tau * i / count + float(rng.uniform(-0.1, 0.1))
        r = float(rng.uniform(0.42, 0.58))
        card = _atlas_card(float(rng.uniform(0.65, 0.9)), float(rng.uniform(0.5, 0.78)),
                           int(rng.integers(0, 4)), atlas_mat)
        yaw = -ang + math.pi / 2 + float(rng.uniform(-0.3, 0.3))
        card.apply_transform(trimesh.transformations.rotation_matrix(yaw, [0, 1, 0]))
        card.apply_translation((math.cos(ang) * r, 0.0, math.sin(ang) * r))
        scene.add_geometry(card, geom_name=f"skirt_broadleaf_card_{i}")

    centers = []
    for i in range(10):
        ang = math.tau * i / 10 + float(rng.uniform(-0.2, 0.2))
        r = float(rng.uniform(0.3, 0.62))
        centers.append((math.cos(ang) * r, 0.0, math.sin(ang) * r))
    grass = env11._solid_grass_batch(13460, centers, dry_fraction=0.5, radius=0.18, count_per_center=20)
    scene.add_geometry(grass, geom_name="skirt_opaque_blades")

    root_mat = env7._pbr_material(_tex("root_bark_round11.png"), roughness=0.93, metallic=0.0)
    for ri in range(5):
        ang = math.tau * ri / 5 + float(rng.uniform(-0.3, 0.3))
        pts = [
            np.array([math.cos(ang) * 0.13, 0.16, math.sin(ang) * 0.13]),
            np.array([math.cos(ang + 0.1) * 0.4, 0.05, math.sin(ang + 0.1) * 0.4]),
            np.array([math.cos(ang + 0.18) * 0.78, 0.012, math.sin(ang + 0.18) * 0.78]),
        ]
        scene.add_geometry(env7._tube(pts, float(rng.uniform(0.016, 0.028)), root_mat), geom_name=f"exposed_palm_root_{ri}")

    litter_mat = env7._pbr_material(_tex("wet_coconut_litter_round12.png"), alpha_mode="MASK", alpha_cutoff=0.15,
                                    double_sided=True, roughness=0.97, metallic=0.0)
    for li in range(5):
        patch = env7._irregular_patch(float(rng.uniform(0.28, 0.5)), float(rng.uniform(0.18, 0.32)), litter_mat,
                                      13470 + li, segments=18)
        patch.apply_transform(trimesh.transformations.rotation_matrix(float(rng.uniform(0, math.tau)), [0, 1, 0]))
        ang = float(rng.uniform(0, math.tau))
        rr = float(rng.uniform(0.15, 0.62))
        patch.apply_translation((math.cos(ang) * rr, 0.012 + li * 0.0008, math.sin(ang) * rr))
        scene.add_geometry(patch, geom_name=f"skirt_litter_{li}")

    contact_mat = env7._pbr_material(_tex("eroded_contact_shadow_round13.png"), alpha_mode="BLEND",
                                     double_sided=True, roughness=1.0, metallic=0.0)
    contact = env7._quad_mesh(1.6, 1.6, contact_mat, horizontal=True)
    contact.apply_translation((0.0, 0.004, 0.0))
    scene.add_geometry(contact, geom_name="eroded_palm_base_contact")

    row = env7._export_scene(scene, "palm_base_skirt_round13.glb")
    row.update({
        "use": "dense organic skirt for scan palm trunk bases; hides smooth trunk/ground intersections in close hero corridors",
        "integration_note": "center exactly on the scan palm trunk at ground level; rotate/scale modestly per instance and omit on distant palms",
    })
    return row


# ---------------------------------------------------------------------------
# Small utility cards
# ---------------------------------------------------------------------------

def build_contact_and_litter_cards() -> list[dict]:
    rows = []
    for filename, width, depth, tex, use in (
        ("eroded_contact_card_large_round13.glb", 3.2, 2.2, "eroded_contact_shadow_round13.png",
         "large eroded irregular contact occlusion for buses, trains, stalls and scan architecture bases"),
        ("eroded_contact_card_small_round13.glb", 1.1, 1.1, "eroded_contact_shadow_round13.png",
         "small eroded contact occlusion for pedestrians, poles, columns, signposts and clutter"),
        ("stone_litter_decal_round13.glb", 2.2, 2.2, "stone_litter_ground_round13.png",
         "small mineral/leaf litter scatter for road edges, verges, thresholds and foreground texture breaks"),
    ):
        row = env7._ground_card(filename, width, depth, tex, use)
        rows.append(row)
    # Warm haze depth card: very large vertical BLEND card for distant layered
    # aerial perspective.  Placed behind midground vegetation/architecture lines.
    scene = trimesh.Scene()
    mat = env7._pbr_material(_tex("warm_haze_card_round13.png"), alpha_mode="BLEND",
                             double_sided=True, roughness=1.0, metallic=0.0)
    card = env7._vertical_card(60.0, 9.0, 0.0, (0.0, 0.0, 0.0), mat)
    # _vertical_card signature varies; construct manually if needed.
    if card is None or not isinstance(card, trimesh.Trimesh):
        card = env7._quad_mesh(60.0, 9.0, mat, horizontal=False)
    scene.add_geometry(card, geom_name="warm_luminous_haze_depth_card")
    row = env7._export_scene(scene, "warm_haze_card_round13.glb")
    row.update({
        "use": "restrained warm luminous haze layer for distant road/vegetation horizons; preserves readable mid/background detail instead of dark murk",
        "integration_note": "place far down corridors behind real geometry, keep opacity low (the texture alpha is already <=0.32), never stack multiple cards in one sightline and never place in front of hero subjects",
    })
    rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Wrapper scenes demonstrating correct integration
# ---------------------------------------------------------------------------

def build_wrapper_scenes() -> list[dict]:
    rows = []
    rows.append(env11.write_wrapper_scene(
        "verge_shoulder_hero_round13.tscn",
        "continuous road-edge reference composition: verge grass run, conformed shoulder dust, embedded wear overlay, thicket belt and litter",
        [
            ("VergeRunA", "grass_verge_run_round13_a.glb", 1.0, 0.0, -2.0, 0.0, 1.05),
            ("VergeRunB", "grass_verge_run_round13_b.glb", 1.0, 0.02, 2.0, 0.0, 1.02),
            ("ShoulderDust", "shoulder_dust_strip_round13_a.glb", 1.0, 0.0, 0.4, 0.0, 0.28),
            ("WearOverlay", "embedded_wear_overlay_round13_a.glb", 1.0, 0.0, 0.0, 0.0, -1.85),
            ("ThicketBelt", "undergrowth_thicket_round13_a.glb", 1.0, -0.06, 0.6, 0.0, 2.6),
            ("LitterBreak", "stone_litter_decal_round13.glb", 1.0, 0.4, -0.8, 0.0, 0.05),
        ],
        "verge skins overlap slightly and the dust strip bridges asphalt into the vegetated edge so no clean procedural lane edge or floating squiggle remains; thicket belts continue rather than appearing as isolated tufts",
    ))
    rows.append(env11.write_wrapper_scene(
        "scan_veranda_street_round13.tscn",
        "scan-dominant street reference composition: corrected photogrammetry frontage with a deep veranda occluder, contact grounding and litter",
        [
            ("CornerGroceryScan", "streetscape_corner_grocery_round10_corrected.glb", 1.0, math.pi - 0.03, 0.05, 0.0, -0.02),
            ("VerandaOccluder", "veranda_occluder_round13.glb", 1.0, 0.02, 0.1, 0.0, -2.15),
            ("ThresholdContact", "eroded_contact_card_large_round13.glb", 1.0, 0.0, 0.0, 0.006, -2.3),
            ("StreetLitter", "stone_litter_decal_round13.glb", 0.9, 0.7, -1.1, 0.004, -2.5),
            ("ShophouseScan", "streetscape_asian_shophouse_row_round9_corrected.glb", 1.0, math.pi + 0.02, -6.1, 0.0, 0.25),
        ],
        "the scan and veranda create layered real parallax; procedural shop/colonial rows must be absent, pushed back or fully occluded in this composition",
    ))
    rows.append(env11.write_wrapper_scene(
        "palm_thicket_ecology_round13.tscn",
        "close palm reference composition: round12 scan coconut dominant with organic base skirt, continuous thicket backdrop and verge foreground",
        [
            ("ScanCoconut", "coconut_palm_realistic_a_round12_varied.glb", 1.0, 0.0, 0.0, 0.0, 0.0),
            ("BaseSkirt", "palm_base_skirt_round13.glb", 1.0, 0.25, 0.0, 0.0, 0.0),
            ("ThicketBackdrop", "undergrowth_thicket_round13_b.glb", 1.05, 0.15, -0.6, 0.0, -1.9),
            ("VergeForeground", "grass_verge_run_round13_a.glb", 0.6, 0.35, 0.8, 0.0, 1.7),
        ],
        "the scan palm trunk base disappears into continuous vegetation rather than meeting bare ground; no procedural fan/ribbon palm is needed anywhere in this composition",
    ))
    return rows


# ---------------------------------------------------------------------------
# Manifest / validation
# ---------------------------------------------------------------------------

def configure_round13_import_sidecars() -> None:
    for path in OUT.glob("*round13*.glb.import"):
        text = path.read_text(encoding="utf-8")
        updated = text.replace("meshes/generate_lods=true", "meshes/generate_lods=false")
        if updated != text:
            path.write_text(updated, encoding="utf-8")


def validate_round13_textures() -> list[dict]:
    from PIL import Image
    names = [
        "verge_grass_continuous_round13_albedo.png", "verge_grass_continuous_round13_normal.png",
        "verge_grass_continuous_round13_roughness.png", "undergrowth_atlas_round13.png",
        "shoulder_dust_accumulation_round13.png", "embedded_asphalt_wear_round13.png",
        "trackbed_oily_round13_albedo.png", "trackbed_oily_round13_normal.png",
        "trackbed_oily_round13_roughness.png", "eroded_contact_shadow_round13.png",
        "veranda_undercroft_round13.png", "weathered_zinc_round13.png",
        "weathered_zinc_round13_normal.png", "stone_litter_ground_round13.png",
        "warm_haze_card_round13.png",
    ]
    rows = []
    for name in names:
        path = WORLD_TEX / name
        if not path.exists():
            raise FileNotFoundError(f"round-13 texture missing: {path}")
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
    texture_gen.generate_round13_environment_inputs(1024)

    entries: list[dict] = [
        build_grass_verge_run("grass_verge_run_round13_a.glb", 13110, flip=False),
        build_grass_verge_run("grass_verge_run_round13_b.glb", 13111, flip=True),
        build_undergrowth_thicket("undergrowth_thicket_round13_a.glb", 13210),
        build_undergrowth_thicket("undergrowth_thicket_round13_b.glb", 13211),
        build_shoulder_dust_strip("shoulder_dust_strip_round13_a.glb", 13300, flip=False),
        build_shoulder_dust_strip("shoulder_dust_strip_round13_b.glb", 13301, flip=True),
        build_embedded_wear_overlay("embedded_wear_overlay_round13_a.glb", 13320, flip=False),
        build_embedded_wear_overlay("embedded_wear_overlay_round13_b.glb", 13321, flip=True),
        build_trackbed_oil_strip(),
        build_veranda_occluder(),
        build_palm_base_skirt(),
    ]
    entries.extend(build_contact_and_litter_cards())
    wrappers = build_wrapper_scenes()
    configure_round13_import_sidecars()
    textures = validate_round13_textures()

    manifest = {
        "generated_by": "tools/build_environment_round13_assets.py",
        "license_summary": "All round-13 assets are original procedural generation or derivatives of staged ambientCG/Mint.gg CC0 inputs. No reference-image pixels, copyrighted artwork, non-commercial assets or runtime albedo multipliers are used.",
        "round13_assets": entries,
        "round13_wrapper_scenes": wrappers,
        "texture_inputs": textures,
        "integration_priorities": [
            "Use grass_verge_run_round13 chains as continuous vegetated edge skins in every camera-visible corridor; retire isolated spiky alpha grass tufts from close/mid views and reserve them for distance only.",
            "undergrowth_thicket_round13 belts must overlap into continuous masses at palm bases, scan architecture ground lines and verge backs — they exist to hide the procedural-scan ground intersections and bare trunk bases that still read prototype-like.",
            "palm_base_skirt_round13 belongs centered on every close scan palm so smooth cylindrical trunk bottoms never meet bare ground; combine with round12 scan palm variants rather than any procedural fan/ribbon palm.",
            "shoulder_dust_strip_round13 and embedded_wear_overlay_round13 are conformed surface detail, floating only millimetres above asphalt with tapered edges; they replace both over-clean lane edges and floating black tire squiggles. Do not stack them on the same patch as round-12 repair overlays — choose one system per asphalt module.",
            "trackbed_oil_strip_round13 adds the oily granular variation the clean rail corridor lacks; align the center band to the rail line and combine with round-12 verge mats.",
            "veranda_occluder_round13 creates real parallax/deep shade in front of scan-dominant facades; use it once per hero composition aligned to scan bays so procedural rectangular rows can be pushed back, occluded or retired — never use it as wallpaper on procedural rows.",
            "eroded contact cards replace hard ellipse/blob shadows under vehicles, pedestrians, columns and clutter; keep millimetric offsets and restrained opacity.",
            "warm_haze_card_round13 is a distant-depth tool only: place far down corridors behind real geometry at low opacity for warm luminous aerial perspective; never in front of hero subjects and never stacked.",
        ],
        "validation": {
            "grounding": "all GLBs checked non-empty and min_y >= -0.015m by the shared exporter",
            "alpha": "vegetation uses alpha MASK at 0.38 cutoff or fully opaque geometry; BLEND is restricted to low-alpha dust/wear/contact/haze receivers",
            "embedded_pbr": "procedural GLBs embed generated textures with real-world scale; normals forced for deterministic GL Compatibility shading",
            "import_sidecars": "round13 GLB sidecars disable automatic LOD generation when present so authored close detail is not collapsed",
        },
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"manifest written: {MANIFEST} ({len(entries)} GLB assets, {len(wrappers)} wrapper scenes)")


if __name__ == "__main__":
    main()
