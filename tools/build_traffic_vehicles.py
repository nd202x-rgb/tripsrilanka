#!/usr/bin/env python3
"""Generate five sculpted, correctly proportioned Sri Lankan AI traffic vehicles.

Prius/Alto/Hiace derivatives normalize verified CC0 high-detail vehicle cores
and customize them with original Sri Lankan colors/plates; the lorry and
motorcycle are original procedural multi-part sculptures because their painted
wooden cargo bed/canvas arch and helmeted rider are locally specific.  All
authoring uses permissive Python libraries.  Coordinate contract: forward -Z,
up +Y, tire bottoms at Y=0.  Meshes are intentionally multi-part: body shell,
glazing, cabin cues, lights, plates, trim and cylindrical wheel assemblies.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
import pygltflib
import trimesh
from PIL import Image, ImageDraw
from trimesh.visual.texture import TextureVisuals

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_private_bus import (  # noqa: E402
    FONT_SANS_BOLD,
    apply_front_back_uv,
    apply_solid_mat,
    draw_centered_text,
    load_font,
    make_box,
    make_chamfered_box,
    make_cylinder_between,
    make_loft_profile,
    make_pbr_mat,
    make_quad,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "assets" / "models" / "traffic"
TEX_DIR = REPO_ROOT / "assets" / "textures" / "traffic"


def plate_texture(text: str, rear: bool = False) -> Image.Image:
    w, h = 512, 128
    bg = (244, 196, 26) if rear else (246, 248, 250)
    img = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([4, 4, w - 4, h - 4], radius=12, fill=bg, outline=(15, 17, 20), width=6)
    d.rectangle([14, 14, 90, h - 14], fill=(154, 24, 42))
    draw_centered_text(d, 52, 45, "WP", load_font(FONT_SANS_BOLD, 34), (255, 224, 68))
    draw_centered_text(d, 52, 86, "SL", load_font(FONT_SANS_BOLD, 23), (255, 255, 255))
    draw_centered_text(d, 300, h // 2, text, load_font(FONT_SANS_BOLD, 70), (12, 14, 18))
    return img


def wood_texture() -> Image.Image:
    w, h = 512, 512
    rng = np.random.default_rng(620)
    y = np.linspace(0, 1, h)[:, None]
    x = np.linspace(0, 1, w)[None, :]
    grain = 18 * np.sin((x * 19 + 0.8 * np.sin(y * 15)) * math.pi) + rng.normal(0, 5, (h, w))
    arr = np.zeros((h, w, 3))
    arr[:, :, 0] = 112 + grain
    arr[:, :, 1] = 61 + grain * .45
    arr[:, :, 2] = 28 + grain * .25
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    d = ImageDraw.Draw(img)
    for xx in range(0, w, 86):
        d.line([xx, 0, xx, h], fill=(46, 24, 12), width=3)
    return img


def canvas_texture() -> Image.Image:
    size = 512
    arr = np.zeros((size, size, 3), dtype=np.float32)
    yy, xx = np.mgrid[:size, :size]
    weave = (((xx % 5) < 2).astype(float) + ((yy % 5) < 2).astype(float)) * 8
    arr[:, :] = np.array([142, 124, 84]) + weave[:, :, None]
    arr += np.random.default_rng(44).normal(0, 3, (size, size, 1))
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def basic_materials() -> dict[str, object]:
    return {
        "glass": make_pbr_mat("TrafficTintedGlass", rgba=(112, 158, 184, 72), metallic=.04, roughness=.08, alpha_mode="BLEND", double_sided=True),
        "black": make_pbr_mat("BlackTrimRubber", rgba=(22, 24, 28, 255), roughness=.82),
        "tire": make_pbr_mat("TireRubber", rgba=(20, 22, 25, 255), roughness=.88),
        "rim": make_pbr_mat("AlloyRim", rgba=(204, 211, 218, 255), metallic=.82, roughness=.24),
        "steel": make_pbr_mat("Steel", rgba=(125, 134, 142, 255), metallic=.7, roughness=.36),
        "chrome": make_pbr_mat("Chrome", rgba=(230, 235, 240, 255), metallic=.92, roughness=.14),
        "head": make_pbr_mat("HeadlampEmissive", rgba=(255, 250, 222, 255), roughness=.15, emissive_factor=[.95, .88, .62]),
        "tail": make_pbr_mat("TailLampEmissive", rgba=(230, 16, 24, 255), roughness=.2, emissive_factor=[.9, .04, .03]),
        "amber": make_pbr_mat("AmberLamp", rgba=(255, 150, 16, 255), roughness=.2, emissive_factor=[.85, .34, .02]),
        "interior": make_pbr_mat("DarkInterior", rgba=(38, 42, 48, 255), roughness=.74),
        "seat": make_pbr_mat("SeatVinyl", rgba=(52, 55, 62, 255), roughness=.82),
    }


def loft_body(profiles: list[tuple[float, float, float, float, float]]) -> trimesh.Trimesh:
    """Sculpted closed shell from z, half-width, lower/belt/roof heights."""
    sections = []
    for z, hw, y0, yb, yr in profiles:
        sections.append(np.array([
            [-hw * .72, y0, z], [hw * .72, y0, z], [hw, y0 + .10, z], [hw, yb, z],
            [hw * .82, yr - .10, z], [hw * .36, yr, z], [-hw * .36, yr, z], [-hw * .82, yr - .10, z],
            [-hw, yb, z], [-hw, y0 + .10, z],
        ]))
    return make_loft_profile(sections, close_ends=True)


def simple_wheel(radius: float, width: float, mats: dict[str, object], heavy: bool = False) -> list[tuple[trimesh.Trimesh, str]]:
    """Circular wheel assembly about X axis, centered at local origin."""
    tire = trimesh.creation.torus(major_radius=radius * .70, minor_radius=radius * .30, major_sections=28, minor_sections=10)
    tire.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 1, 0]))
    rim = trimesh.creation.cylinder(radius=radius * .52, height=width * .82, sections=24)
    rim.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 1, 0]))
    hub = trimesh.creation.cylinder(radius=radius * .18, height=width * .98, sections=16)
    hub.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 1, 0]))
    spokes = []
    for k in range(5 if not heavy else 8):
        a = 2 * math.pi * k / (5 if not heavy else 8)
        spokes.append(make_cylinder_between(np.array([width * .43, 0, 0]), np.array([width * .43, radius * .43 * math.cos(a), radius * .43 * math.sin(a)]), radius * .035, 6))
    return [
        (apply_solid_mat(tire, mats["tire"]), "Tire"),
        (apply_solid_mat(rim, mats["rim"]), "Rim"),
        (apply_solid_mat(hub, mats["steel"]), "Hub"),
        (apply_solid_mat(trimesh.util.concatenate(spokes), mats["rim"]), "Spokes"),
    ]


def add_wheel(scene: trimesh.Scene, name: str, pos: tuple[float, float, float], radius: float, width: float, mats: dict[str, object], heavy: bool = False) -> None:
    parts = simple_wheel(radius, width, mats, heavy)
    xf = trimesh.transformations.translation_matrix(pos)
    scene.add_geometry(parts[0][0], node_name=name, geom_name=f"{name}_Tire", transform=xf)
    for mesh, suffix in parts[1:]:
        scene.add_geometry(mesh, node_name=f"{name}_{suffix}", geom_name=f"{name}_{suffix}", parent_node_name=name)


def add_plate(scene: trimesh.Scene, name: str, x: float, y: float, z: float, width: float, height: float, mat: object, front: bool) -> None:
    plate = make_box(x, y, z, width, height, .012)
    uv = apply_front_back_uv(plate, mat, x - width / 2, x + width / 2, y - height / 2, y + height / 2, flip_u=front)
    scene.add_geometry(uv, node_name=name)


def add_common_car_details(scene: trimesh.Scene, mats: dict[str, object], length: float, width: float, height: float,
                            wheel_zf: float, wheel_zr: float, wheel_x: float, wheel_r: float,
                            plate_mat_f: object, plate_mat_r: object, van: bool = False) -> None:
    """Shared lights, mirrors, arches, handles, seams, interior and wheels."""
    lf, lr = -length / 2, length / 2
    # Wheel arch eyebrows: short curved-looking segmented trim tubes.
    arch_parts = []
    for side in (-1, 1):
        for wz in (wheel_zf, wheel_zr):
            pts = []
            for k in range(9):
                a = math.pi * k / 8
                pts.append(np.array([side * (wheel_x + .095), wheel_r + .04 + math.sin(a) * (wheel_r + .045), wz + math.cos(a) * (wheel_r + .055)]))
            for a, b in zip(pts[:-1], pts[1:]):
                arch_parts.append(make_cylinder_between(a, b, .018, 6))
        # mirrors reach the exact specification width
        mirror_y = height * (.60 if not van else .67)
        mirror_z = lf + length * .29
        arch_parts.append(make_cylinder_between(np.array([side * (width / 2 - .13), mirror_y, mirror_z]), np.array([side * (width / 2 - .01), mirror_y + .025, mirror_z - .04]), .012, 6))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(arch_parts), mats["black"]), node_name="WheelArches_MirrorStalks")

    mirrors = []
    for side in (-1, 1):
        mirror_y = height * (.60 if not van else .67)
        mirror_z = lf + length * .29
        mirrors.append(make_chamfered_box(side * (width / 2 - .0225), mirror_y, mirror_z - .045, .045, .12, .09, .015))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(mirrors), mats["black"]), node_name="Side_Mirrors")

    # Door seams/handles and side character lines.
    trim = []
    for side in (-1, 1):
        sx = side * (width / 2 - .09)
        for z in (-.42, .38) if not van else (-.55, .30, 1.12):
            trim.append(make_box(sx, height * .46, z, .018, .028, .18))
        # two vertical door shut lines
        for z in (-.22, .58) if not van else (-.30, .62, 1.42):
            trim.append(make_box(sx, height * .43, z, .014, height * .42, .015))
        trim.append(make_cylinder_between(np.array([sx, height * .40, lf + .55]), np.array([sx, height * .47, lr - .45]), .010, 6))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(trim), mats["black"]), node_name="Door_Seams_Handles")

    # Lights. Front is negative Z.
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([
        make_chamfered_box(-width * .31, height * .43, lf + .0225, width * .20, height * .075, .045, .018),
        make_chamfered_box(width * .31, height * .43, lf + .0225, width * .20, height * .075, .045, .018),
    ]), mats["head"]), node_name="Headlights")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([
        make_chamfered_box(-width * .34, height * .45, lr - .0225, width * .14, height * .11, .045, .016),
        make_chamfered_box(width * .34, height * .45, lr - .0225, width * .14, height * .11, .045, .016),
    ]), mats["tail"]), node_name="Taillights")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([
        make_chamfered_box(-width * .42, height * .42, lf + .020, width * .07, height * .055, .04, .012),
        make_chamfered_box(width * .42, height * .42, lf + .020, width * .07, height * .055, .04, .012),
    ]), mats["amber"]), node_name="TurnSignals")

    # Front/rear bumper bars establish exact length.
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([
        make_chamfered_box(0, height * .25, lf + .035, width * .86, height * .11, .07, .025),
        make_chamfered_box(0, height * .25, lr - .035, width * .86, height * .11, .07, .025),
    ]), mats["black"]), node_name="Bumpers")

    # Interior silhouettes: dashboard and seats.
    interior = [make_chamfered_box(0, height * .53, lf + length * .27, width * .62, height * .12, .34, .035)]
    for x in (-width * .20, width * .20):
        interior.append(make_chamfered_box(x, height * .43, -.12, width * .16, height * .10, .35, .025))
        interior.append(make_chamfered_box(x, height * .60, .08, width * .16, height * .30, .10, .025))
    if van:
        for z in (.72, 1.28):
            for x in (-width * .21, width * .21):
                interior.append(make_chamfered_box(x, height * .39, z, width * .17, height * .09, .32, .02))
                interior.append(make_chamfered_box(x, height * .55, z + .12, width * .17, height * .25, .09, .02))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(interior), mats["seat"]), node_name="Interior_Seats_Dashboard")

    # Plates and wheels.
    add_plate(scene, "License_Plate_Front", 0, height * .25, lf + .006, .43, .11, plate_mat_f, True)
    add_plate(scene, "License_Plate_Rear", 0, height * .30, lr - .006, .43, .11, plate_mat_r, False)
    for name, x, z in (("Wheel_FL", -wheel_x, wheel_zf), ("Wheel_FR", wheel_x, wheel_zf), ("Wheel_RL", -wheel_x, wheel_zr), ("Wheel_RR", wheel_x, wheel_zr)):
        add_wheel(scene, name, (x, wheel_r, z), wheel_r, .20 if wheel_r < .35 else .24, mats)


def add_glass_car(scene: trimesh.Scene, mats: dict[str, object], length: float, width: float, height: float, upright: bool = False) -> None:
    lf = -length / 2
    # Sharply/raked windshield and rear glass.
    wz0 = lf + length * (.29 if not upright else .25)
    wz1 = lf + length * (.47 if not upright else .43)
    wy0 = height * .53
    wy1 = height * (.91 if not upright else .90)
    ww = width * .37
    panes = [make_quad([-ww, wy0, wz0], [ww, wy0, wz0], [ww * .86, wy1, wz1], [-ww * .86, wy1, wz1])]
    rz0 = length / 2 - length * (.28 if not upright else .22)
    rz1 = length / 2 - length * (.14 if not upright else .10)
    panes.append(make_quad([-ww * .88, wy0 + .03, rz0], [ww * .88, wy0 + .03, rz0], [ww * .72, wy1 - .08, rz1], [-ww * .72, wy1 - .08, rz1]))
    # Side glazing panels (front/rear).
    sx = width / 2 - .075
    for side in (-1, 1):
        x = side * sx
        panes += [
            make_quad([x, height * .50, -.58], [x, height * .50, .12], [x, height * .82, .05], [x, height * .82, -.48]),
            make_quad([x, height * .50, .18], [x, height * .50, .94], [x, height * .80, .80], [x, height * .80, .20]),
        ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(panes), mats["glass"]), node_name="Windows_Glass")


def build_hatchback(kind: str) -> None:
    mats = basic_materials()
    if kind == "toyota_prius":
        length, width, height = 4.48, 1.76, 1.48
        paint = make_pbr_mat("PearlWhiteHybridPaint", rgba=(232, 236, 238, 255), metallic=.34, roughness=.24)
        plate_txt = "CB-2745"
        profiles = [
            (-2.24, .68, .22, .62, .73), (-2.02, .84, .20, .70, .82), (-1.36, .88, .19, .76, 1.12),
            (-.55, .88, .18, .82, 1.46), (.35, .87, .18, .83, 1.48), (1.15, .82, .20, .78, 1.25),
            (1.82, .74, .22, .70, .88), (2.24, .61, .24, .61, .72),
        ]
        wheel_r, wheel_x, zf, zr = .31, .72, -1.43, 1.34
    else:
        length, width, height = 3.40, 1.48, 1.47
        paint = make_pbr_mat("BrightSriLankanBluePaint", rgba=(0, 112, 230, 255), metallic=.28, roughness=.24)
        plate_txt = "KY-5608"
        profiles = [
            (-1.70, .56, .22, .68, .78), (-1.48, .71, .20, .78, .91), (-.82, .74, .18, .90, 1.33),
            (-.05, .74, .18, .93, 1.47), (.72, .72, .20, .90, 1.47), (1.35, .66, .22, .78, 1.03), (1.70, .55, .24, .66, .78),
        ]
        wheel_r, wheel_x, zf, zr = .27, .59, -1.02, .96

    scene = trimesh.Scene()
    body = loft_body(profiles)
    scene.add_geometry(apply_solid_mat(body, paint), node_name="Sculpted_Body_Shell")
    # Sculpted hood/roof highlight panel and lower side skirts.
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([
        make_chamfered_box(0, height * .49, -length * .35, width * .68, .035, length * .22, .025),
        make_chamfered_box(-width * .44, .25, 0, .07, .12, length * .62, .025),
        make_chamfered_box(width * .44, .25, 0, .07, .12, length * .62, .025),
    ]), paint), node_name="Hood_And_SideSkirts")
    add_glass_car(scene, mats, length, width, height, upright=(kind == "suzuki_alto"))

    # Grille and windshield wipers.
    detail = [make_box(0, height * .36, -length / 2 + .0125, width * .36, height * .055, .025)]
    for x in (-.28, .28):
        detail.append(make_cylinder_between(np.array([x, height * .55, -length * .30]), np.array([x + .20, height * .59, -length * .25]), .006, 6))
    # Roof antenna makes exact roofline detail without exceeding target height.
    detail.append(make_cylinder_between(np.array([.25, height - .07, .70]), np.array([.25, height - .012, .58]), .006, 6))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(detail), mats["black"]), node_name="Grille_Wipers_Antenna")

    TEX_DIR.mkdir(parents=True, exist_ok=True)
    pf = plate_texture(plate_txt, False); pr = plate_texture(plate_txt, True)
    pf.save(TEX_DIR / f"{kind}_plate_front.png"); pr.save(TEX_DIR / f"{kind}_plate_rear.png")
    add_common_car_details(scene, mats, length, width, height, zf, zr, wheel_x, wheel_r,
                           make_pbr_mat("PlateFront", image=pf, roughness=.35), make_pbr_mat("PlateRear", image=pr, roughness=.35))
    scene.export(str(OUT_DIR / f"{kind}.glb"), file_type="glb")


def build_hiace() -> None:
    mats = basic_materials()
    length, width, height = 4.70, 1.70, 1.98
    paint = make_pbr_mat("CommuterVanPearlWhite", rgba=(238, 240, 240, 255), metallic=.18, roughness=.32)
    profiles = [
        (-2.35, .67, .25, .84, 1.02), (-2.08, .82, .22, 1.02, 1.22), (-1.62, .85, .20, 1.25, 1.84),
        (-.70, .85, .18, 1.32, 1.98), (.80, .85, .18, 1.32, 1.98), (1.90, .82, .20, 1.25, 1.89), (2.35, .74, .23, 1.02, 1.65),
    ]
    scene = trimesh.Scene()
    scene.add_geometry(apply_solid_mat(loft_body(profiles), paint), node_name="Sculpted_Van_Body")
    # Windshield, long side windows and rear glass.
    glass = [make_quad([-.60, 1.12, -1.72], [.60, 1.12, -1.72], [.55, 1.78, -1.24], [-.55, 1.78, -1.24]),
             make_quad([-.58, 1.15, 2.34], [.58, 1.15, 2.34], [.58, 1.72, 2.34], [-.58, 1.72, 2.34])]
    sx = width / 2 - .07
    for side in (-1, 1):
        x = side * sx
        for z0, z1 in ((-1.12, -.40), (-.28, .55), (.70, 1.56)):
            glass.append(make_quad([x, 1.12, z0], [x, 1.12, z1], [x, 1.72, z1], [x, 1.72, z0]))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(glass), mats["glass"]), node_name="Windows_Glass")
    # Sliding door rail, roof edge trim and Sri Lankan commuter side stripe.
    stripe_mat = make_pbr_mat("VanBlueStripe", rgba=(0, 92, 168, 255), metallic=.15, roughness=.34)
    trim = []
    stripes = []
    for side in (-1, 1):
        x_trim = side * (width / 2 - .0125)
        x_stripe = side * (width / 2 - .009)
        trim.append(make_box(x_trim, 1.02, .52, .018, .025, 2.42))
        trim.append(make_box(x_trim, 1.90, .12, .025, .045, 4.12))
        stripes.append(make_box(x_stripe, .86, .25, .018, .11, 3.45))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(trim), mats["black"]), node_name="SlidingDoor_RoofTrim")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(stripes), stripe_mat), node_name="Commuter_Side_Stripes")
    # Front hire/destination sign behind windshield.
    sign_img = Image.new("RGB", (512, 128), (250, 246, 206))
    d = ImageDraw.Draw(sign_img); d.rectangle([5, 5, 507, 123], outline=(20, 70, 130), width=5)
    draw_centered_text(d, 256, 64, "COLOMBO - NEGOMBO", load_font(FONT_SANS_BOLD, 42), (18, 52, 118))
    sign_img.save(TEX_DIR / "hiace_destination_sign.png")
    sign_mat = make_pbr_mat("HireSign", image=sign_img, roughness=.4)
    sign = make_box(0, 1.28, -1.73, .72, .18, .012)
    scene.add_geometry(apply_front_back_uv(sign, sign_mat, -.36, .36, 1.19, 1.37, True), node_name="Front_Hire_Sign")

    pf = plate_texture("PB-6317", False); pr = plate_texture("PB-6317", True)
    pf.save(TEX_DIR / "hiace_plate_front.png"); pr.save(TEX_DIR / "hiace_plate_rear.png")
    add_common_car_details(scene, mats, length, width, height, -1.48, 1.38, .68, .32,
                           make_pbr_mat("PlateFront", image=pf, roughness=.35), make_pbr_mat("PlateRear", image=pr, roughness=.35), van=True)
    scene.export(str(OUT_DIR / "toyota_hiace.glb"), file_type="glb")


def build_lorry() -> None:
    mats = basic_materials()
    OUT_DIR.mkdir(parents=True, exist_ok=True); TEX_DIR.mkdir(parents=True, exist_ok=True)
    length, width, height = 6.20, 2.15, 2.75
    scene = trimesh.Scene()
    cab_paint = make_pbr_mat("LorryCabPaint", rgba=(24, 112, 160, 255), metallic=.22, roughness=.3)
    wood_img = wood_texture(); wood_img.save(TEX_DIR / "lorry_painted_wood.png")
    canvas_img = canvas_texture(); canvas_img.save(TEX_DIR / "lorry_canvas.png")
    wood_mat = make_pbr_mat("PaintedWoodenBed", image=wood_img, roughness=.68)
    canvas_mat = make_pbr_mat("CanvasTarpaulin", image=canvas_img, roughness=.86, double_sided=True)
    # Cab-over sculpted cab shell, tall and upright but with sloped nose.
    cab_profiles = [(-3.10, .88, .32, 1.05, 1.32), (-2.92, 1.02, .28, 1.36, 1.68), (-2.48, 1.06, .26, 1.62, 2.43), (-1.72, 1.06, .28, 1.64, 2.48), (-1.18, 1.00, .30, 1.54, 2.36)]
    scene.add_geometry(apply_solid_mat(loft_body(cab_profiles), cab_paint), node_name="CabOver_Sculpted_Cab")
    # Chassis rails, fuel tank, exhaust, mudflaps.
    chassis = [make_box(-.48, .52, .60, .14, .20, 4.55), make_box(.48, .52, .60, .14, .20, 4.55), make_box(.72, .62, -.72, .38, .40, .72),
               make_cylinder_between(np.array([-.78, .55, -1.35]), np.array([-.78, 2.25, -1.35]), .045, 12),
               make_box(-.92, .30, 2.58, .30, .48, .035), make_box(.92, .30, 2.58, .30, .48, .035)]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(chassis), mats["black"]), node_name="Lorry_Chassis_Fuel_Exhaust")
    # Painted wooden cargo bed: floor plus separate plank rails and colorful trim.
    bed_parts = [make_box(0, .78, 1.12, 1.94, .16, 3.78)]
    for side in (-1, 1):
        x = side * .98
        for y in (1.02, 1.28, 1.54):
            bed_parts.append(make_box(x, y, 1.12, .08, .12, 3.86))
        for z in np.linspace(-.72, 2.96, 7):
            bed_parts.append(make_box(x, 1.28, z, .10, 1.08, .08))
    for z in (-.86, 3.10):
        bed_parts.append(make_box(0, 1.28, z if z < 3.0 else 3.06, 1.96, 1.04, .08))
    bed = trimesh.util.concatenate(bed_parts)
    bv = bed.vertices
    bed.visual = TextureVisuals(uv=np.stack([(bv[:, 2] + bv[:, 0]) * .35, bv[:, 1] * .55], axis=1).astype(np.float32), material=wood_mat)
    scene.add_geometry(bed, node_name="Painted_Wooden_Cargo_Bed")
    # Curved canvas arch: repeated ribs plus cloth sheet strips.
    ribs = []
    cloth_verts, cloth_faces = [], []
    rib_zs = np.linspace(-.65, 2.95, 7)
    for zi, z in enumerate(rib_zs):
        last = None
        for k in range(13):
            a = math.pi * k / 12
            x = math.cos(a) * .96
            y = 1.56 + math.sin(a) * 1.12
            p = np.array([x, y, z])
            if last is not None: ribs.append(make_cylinder_between(last, p, .025, 8))
            last = p
    # Longitudinal canvas surface over half-cylinder.
    nz, na = 12, 17
    for iz in range(nz):
        z = -.65 + (2.95 + .65) * iz / (nz - 1)
        for ia in range(na):
            a = math.pi * ia / (na - 1)
            cloth_verts.append([math.cos(a) * 1.00, 1.56 + math.sin(a) * 1.15, z])
    for iz in range(nz - 1):
        for ia in range(na - 1):
            a = iz * na + ia; b = a + 1; c = a + na; d = c + 1
            cloth_faces += [[a, c, b], [b, c, d]]
    canvas = trimesh.Trimesh(np.array(cloth_verts), np.array(cloth_faces), process=False)
    cv = canvas.vertices
    canvas.visual = TextureVisuals(uv=np.stack([cv[:, 2] * .5, np.arctan2(cv[:, 1] - 1.56, cv[:, 0])], axis=1).astype(np.float32), material=canvas_mat)
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(ribs), mats["steel"]), node_name="Canvas_Arch_Ribs")
    scene.add_geometry(canvas, node_name="Canvas_Tarpaulin_Arch")
    # Cab glazing.
    glass = [make_quad([-.72, 1.35, -2.92], [.72, 1.35, -2.92], [.68, 2.25, -2.52], [-.68, 2.25, -2.52])]
    for side in (-1, 1):
        x = side * .995
        glass.append(make_quad([x, 1.35, -2.42], [x, 1.35, -1.56], [x, 2.18, -1.56], [x, 2.18, -2.42]))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(glass), mats["glass"]), node_name="Lorry_Cab_Glass")
    # Grille, wipers, mirrors, door seams and colorful pinstripe lettering panel.
    trim = [make_box(0, .92, -3.075, 1.20, .42, .05), make_box(0, 1.18, -3.085, 1.40, .035, .03), make_box(0, .76, -3.085, 1.40, .035, .03)]
    for x in (-.40, .40): trim.append(make_cylinder_between(np.array([x, 1.36, -2.94]), np.array([x + .28, 1.49, -2.87]), .009, 6))
    for side in (-1, 1):
        trim += [make_cylinder_between(np.array([side * .96, 2.02, -2.55]), np.array([side * 1.045, 2.00, -2.77]), .016, 8), make_chamfered_box(side * 1.045, 2.00, -2.79, .06, .24, .13, .015), make_box(side * 1.01, 1.35, -1.94, .018, 1.25, .022)]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(trim), mats["black"]), node_name="Lorry_Grilles_Mirrors_Wipers")
    # Decorative painted cargo lettering/pinstripes, procedurally generated.
    sign = Image.new("RGB", (1024, 256), (24, 112, 160))
    d = ImageDraw.Draw(sign)
    d.rectangle([0, 190, 1024, 256], fill=(244, 178, 28))
    d.rectangle([0, 0, 1024, 22], fill=(244, 178, 28))
    draw_centered_text(d, 512, 92, "LANKA CARGO  •  COLOMBO", load_font(FONT_SANS_BOLD, 76), (255, 244, 190), 4, (20, 36, 70))
    draw_centered_text(d, 512, 218, "A3  TRANSPORT", load_font(FONT_SANS_BOLD, 48), (115, 12, 28))
    sign.save(TEX_DIR / "lorry_cargo_artwork.png")
    art_mat = make_pbr_mat("LorryCargoArtwork", image=sign, roughness=.48)
    for side in (-1, 1):
        panel = make_box(side * 1.025, 1.28, 1.10, .018, .78, 3.45)
        # project length in Z into U, height in Y into V
        vv = panel.vertices
        uv = np.stack([(vv[:, 2] + .625) / 3.45, (vv[:, 1] - .89) / .78], axis=1).astype(np.float32)
        panel.visual = TextureVisuals(uv=uv, material=art_mat)
        scene.add_geometry(panel, node_name=f"Cargo_Painted_Artwork_{'L' if side < 0 else 'R'}")
    # Lights, plates, bumpers, wheels (six visual assemblies).
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([make_chamfered_box(-.72, .82, -3.0725, .30, .18, .055, .025), make_chamfered_box(.72, .82, -3.0725, .30, .18, .055, .025)]), mats["head"]), node_name="Headlights")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([make_chamfered_box(-.82, .86, 3.075, .18, .28, .05, .018), make_chamfered_box(.82, .86, 3.075, .18, .28, .05, .018)]), mats["tail"]), node_name="Taillights")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([make_chamfered_box(0, .42, -3.06, 1.92, .18, .08, .03), make_chamfered_box(0, .42, 3.06, 1.92, .18, .08, .03)]), mats["steel"]), node_name="Lorry_Bumpers")
    pf = plate_texture("NL-4528", False); pr = plate_texture("NL-4528", True)
    pf.save(TEX_DIR / "lorry_plate_front.png"); pr.save(TEX_DIR / "lorry_plate_rear.png")
    add_plate(scene, "License_Plate_Front", 0, .43, -3.094, .45, .11, make_pbr_mat("PlateFront", image=pf, roughness=.35), True)
    add_plate(scene, "License_Plate_Rear", 0, .76, 3.094, .45, .11, make_pbr_mat("PlateRear", image=pr, roughness=.35), False)
    for name, x, z in (("Wheel_FL", -.86, -2.12), ("Wheel_FR", .86, -2.12), ("Wheel_RL1", -.86, 1.55), ("Wheel_RR1", .86, 1.55), ("Wheel_RL2", -.86, 2.28), ("Wheel_RR2", .86, 2.28)):
        add_wheel(scene, name, (x, .43, z), .43, .28, mats, heavy=True)
    # Tiny roof marker establishes exact top Y=2.75.
    scene.add_geometry(apply_solid_mat(make_box(0, height - .025, -2.42, .18, .05, .08), mats["amber"]), node_name="Roof_Clearance_Marker")
    scene.export(str(OUT_DIR / "lorry_truck.glb"), file_type="glb")


def build_motorcycle() -> None:
    mats = basic_materials()
    length, width, height = 2.05, .72, 1.15
    scene = trimesh.Scene()
    red = make_pbr_mat("CommuterBikeRedPaint", rgba=(210, 20, 34, 255), metallic=.32, roughness=.24)
    rubber = mats["black"]
    # Two in-line wheels.  Wheel axis is X; slim width.
    add_wheel(scene, "Wheel_Front", (0, .31, -.715), .31, .12, mats)
    add_wheel(scene, "Wheel_Rear", (0, .31, .715), .31, .14, mats)
    # Front fork, frame tubes, swingarm, handlebars and exhaust.
    frame_parts = [
        make_cylinder_between(np.array([-.055, .34, -.715]), np.array([-.055, .94, -.62]), .018, 8),
        make_cylinder_between(np.array([.055, .34, -.715]), np.array([.055, .94, -.62]), .018, 8),
        make_cylinder_between(np.array([0, .72, -.45]), np.array([0, .52, .40]), .035, 10),
        make_cylinder_between(np.array([0, .72, -.45]), np.array([0, .88, .05]), .032, 10),
        make_cylinder_between(np.array([-.08, .35, .715]), np.array([-.05, .62, .10]), .022, 8),
        make_cylinder_between(np.array([.08, .35, .715]), np.array([.05, .62, .10]), .022, 8),
        make_cylinder_between(np.array([-.34, 1.00, -.58]), np.array([.34, 1.00, -.58]), .018, 10),
        make_cylinder_between(np.array([-.34, 1.00, -.58]), np.array([-.18, .94, -.56]), .014, 8),
        make_cylinder_between(np.array([.34, 1.00, -.58]), np.array([.18, .94, -.56]), .014, 8),
        make_cylinder_between(np.array([.15, .38, .05]), np.array([.18, .43, .88]), .040, 12),
    ]
    # Mirrors reach exact overall width ±0.36.
    frame_parts += [make_cylinder_between(np.array([-.18, 1.01, -.58]), np.array([-.345, 1.10, -.55]), .009, 6), make_cylinder_between(np.array([.18, 1.01, -.58]), np.array([.345, 1.10, -.55]), .009, 6)]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(frame_parts), mats["steel"]), node_name="Motorcycle_Frame_Forks_Handlebars")
    mirrors = trimesh.util.concatenate([make_chamfered_box(-.3425, 1.105, -.55, .035, .07, .11, .012), make_chamfered_box(.3425, 1.105, -.55, .035, .07, .11, .012)])
    scene.add_geometry(apply_solid_mat(mirrors, rubber), node_name="Motorcycle_Mirrors")
    # Sculpted tank, side panels, seat, fenders and rear rack.
    tank = trimesh.creation.icosphere(radius=.22, subdivisions=3)
    tank.apply_scale([.72, .58, 1.18]); tank.apply_translation([0, .77, -.20])
    panels = [tank, make_chamfered_box(0, .70, .35, .24, .12, .72, .05), make_chamfered_box(0, .84, .28, .23, .09, .70, .035),
              make_chamfered_box(0, .47, -.78, .18, .055, .48, .025), make_chamfered_box(0, .47, .70, .19, .055, .46, .025), make_box(0, .73, .88, .26, .035, .26)]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(panels), red), node_name="FuelTank_Seat_Fenders")
    # Headlight, tail lamp, plate.
    scene.add_geometry(apply_solid_mat(make_chamfered_box(0, .84, -.91, .18, .15, .07, .035), mats["head"]), node_name="Headlights")
    scene.add_geometry(apply_solid_mat(make_chamfered_box(0, .61, .995, .14, .08, .05, .018), mats["tail"]), node_name="Taillights")
    pf = plate_texture("BEL-7382", True); pf.save(TEX_DIR / "motorcycle_plate.png")
    add_plate(scene, "License_Plate_Rear", 0, .52, 1.015, .24, .07, make_pbr_mat("MotorcyclePlate", image=pf, roughness=.35), False)
    # Low-poly articulated helmeted commuter rider.  Bright shirt, dark trousers,
    # bent arms to grips and bent legs to pegs.
    shirt = make_pbr_mat("RiderShirt", rgba=(255, 118, 18, 255), roughness=.64)
    pants = make_pbr_mat("RiderTrousers", rgba=(25, 55, 96, 255), roughness=.7)
    skin = make_pbr_mat("RiderSkin", rgba=(132, 78, 48, 255), roughness=.6)
    helmet_mat = make_pbr_mat("RiderHelmet", rgba=(245, 226, 40, 255), metallic=.18, roughness=.26)
    torso = make_chamfered_box(0, .87, .05, .30, .34, .20, .07)
    torso.apply_transform(trimesh.transformations.rotation_matrix(math.radians(-12), [1, 0, 0]))
    scene.add_geometry(apply_solid_mat(torso, shirt), node_name="Rider_Torso")
    helmet = trimesh.creation.icosphere(radius=.105, subdivisions=2); helmet.apply_scale([.92, 1.0, 1.0]); helmet.apply_translation([0, 1.04, -.04])
    visor = make_chamfered_box(0, 1.035, -.135, .15, .06, .025, .012)
    scene.add_geometry(apply_solid_mat(helmet, helmet_mat), node_name="Rider_Helmet")
    scene.add_geometry(apply_solid_mat(visor, mats["black"]), node_name="Rider_Helmet_Visor")
    limbs_shirt, limbs_pants = [], []
    for side in (-1, 1):
        shoulder = np.array([side * .15, .98, -.01]); elbow = np.array([side * .25, .91, -.30]); hand = np.array([side * .28, .94, -.57])
        limbs_shirt += [make_cylinder_between(shoulder, elbow, .043, 8), make_cylinder_between(elbow, hand, .036, 8)]
        hip = np.array([side * .10, .73, .20]); knee = np.array([side * .18, .54, .02]); foot = np.array([side * .17, .42, -.16])
        limbs_pants += [make_cylinder_between(hip, knee, .055, 8), make_cylinder_between(knee, foot, .047, 8)]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(limbs_shirt), shirt), node_name="Rider_Arms")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(limbs_pants), pants), node_name="Rider_Legs")
    # Small hands/shoes.
    skin_parts, shoe_parts = [], []
    for side in (-1, 1):
        hand = trimesh.creation.icosphere(radius=.045, subdivisions=1); hand.apply_translation([side * .28, .94, -.57]); skin_parts.append(hand)
        shoe_parts.append(make_chamfered_box(side * .17, .40, -.18, .09, .055, .18, .018))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(skin_parts), skin), node_name="Rider_Hands")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(shoe_parts), mats["black"]), node_name="Rider_Shoes")
    # Exact forward tip/height details.
    scene.add_geometry(apply_solid_mat(make_box(0, 1.13, -.70, .05, .04, .08), mats["black"]), node_name="Front_Numberplate_Bracket")
    scene.export(str(OUT_DIR / "motorcycle.glb"), file_type="glb")


def patch_gltf_materials(path: Path) -> None:
    gltf = pygltflib.GLTF2().load(str(path))
    for mat in gltf.materials:
        if mat.name == "TrafficTintedGlass":
            mat.alphaMode = "BLEND"; mat.doubleSided = True
        elif mat.name == "HeadlampEmissive" and (not mat.emissiveFactor or mat.emissiveFactor == [0, 0, 0]):
            mat.emissiveFactor = [.95, .88, .62]
        elif mat.name == "TailLampEmissive" and (not mat.emissiveFactor or mat.emissiveFactor == [0, 0, 0]):
            mat.emissiveFactor = [.9, .04, .03]
    gltf.save(str(path))


def add_cc0_identity_plates(kind: str, plate_text: str, front_y: float, rear_y: float) -> None:
    """Add original Sri Lankan number plates to the normalized CC0 derivatives."""
    path = OUT_DIR / f"{kind}.glb"
    scene = trimesh.load(str(path))
    pf = plate_texture(plate_text, False)
    pr = plate_texture(plate_text, True)
    pf.save(TEX_DIR / f"{kind}_plate_front.png")
    pr.save(TEX_DIR / f"{kind}_plate_rear.png")
    # Keep plates visually proud of the bumper while adding only about a
    # millimetre to each extremity, preserving the exact vehicle size contract.
    zf = scene.bounds[0][2] + .007
    zr = scene.bounds[1][2] - .007
    add_plate(scene, "License_Plate_Front", 0, front_y, zf, .43, .11,
              make_pbr_mat("PlateFront", image=pf, roughness=.35), True)
    add_plate(scene, "License_Plate_Rear", 0, rear_y, zr, .43, .11,
              make_pbr_mat("PlateRear", image=pr, roughness=.35), False)
    scene.export(str(path), file_type="glb")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    TEX_DIR.mkdir(parents=True, exist_ok=True)

    # Round-2 graphics escalation: use the verified CC0 high-detail bases for
    # the three suitable road vehicles rather than replacing them with low-
    # complexity procedural shells.  The normalization helper decodes quantized
    # vertices correctly, rotates forward to -Z, grounds tires and matches the
    # exact Sri Lankan traffic dimensions before glossy paint customization.
    from build_cc0_traffic import customize_paint, normalize, verify  # local, permissive in-repo tooling

    cc0_specs = [
        ("toyota_prius", "family-sedan.lod1", (4.48, 1.76, 1.48), (232, 235, 240), .55, .22, "CB-2745", .48, .57),
        ("suzuki_alto", "hatchback.lod1", (3.40, 1.48, 1.47), (16, 88, 232), .45, .25, "KY-5608", .45, .54),
        ("toyota_hiace", "delivery-van.lod1", (4.70, 1.70, 1.98), (238, 238, 234), .35, .30, "PB-6317", .69, .86),
    ]
    for name, base, dims, rgb, metallic, roughness, plate, fy, ry in cc0_specs:
        out = normalize(name, base, dims)
        customize_paint(out, rgb, metallic, roughness)
        add_cc0_identity_plates(name, plate, fy, ry)
        verify(out, dims[0])

    # No verified CC0 base provides the required painted wooden cargo bed +
    # canvas arch or an articulated helmeted Sri Lankan rider; those two remain
    # original sculpted multi-part procedural vehicles.
    build_lorry()
    build_motorcycle()
    for path in sorted(OUT_DIR.glob("*.glb")):
        patch_gltf_materials(path)
        print(f"{path}: {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
