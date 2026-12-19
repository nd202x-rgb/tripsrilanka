#!/usr/bin/env python3
"""Procedural 3D Vehicle & Texture Generator: Sri Lankan Ashok Leyland Viking Private Bus.

Generates:
    assets/textures/vehicles/private_bus/
        bus_livery_albedo.png
        led_board_emissive.png
        dashboard_gauges.png
        seat_fabric.png
        license_plate_front.png
        license_plate_rear.png
    assets/models/vehicles/ashok_leyland_viking.glb

Exact Coordinate System & Proportions:
    - Length: 10.40 m (Z from -5.20 front bumper to +5.20 rear bumper)
    - Width:  2.48 m  (X from -1.24 to +1.24)
    - Height: 3.25 m  (Y from 0.00 tire contact patch to 3.25 roof spoiler/rack crown)
    - Forward = -Z, Up = +Y, Right = +X (Right-Hand Drive)
    - 6 cylindrical tires (dual rear tires) grouped under exact node names:
        Wheel_FL, Wheel_FR, Wheel_RL, Wheel_RR

Dependencies: trimesh (MIT), pygltflib (MIT), numpy (BSD-3), Pillow (HPND/MIT-CMU).
"""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pygltflib
import trimesh
from PIL import Image, ImageDraw, ImageFont
from trimesh.visual.material import PBRMaterial
from trimesh.visual.texture import TextureVisuals

REPO_ROOT = Path(__file__).resolve().parent.parent
TEX_DIR = REPO_ROOT / "assets" / "textures" / "vehicles" / "private_bus"
MODEL_PATH = REPO_ROOT / "assets" / "models" / "vehicles" / "ashok_leyland_viking.glb"

FONT_SANS_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_MONO_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"
FONT_INDIC_BOLD = str(Path(__file__).resolve().parent / "fonts" / "NotoSansSinhala-Bold.ttf")


def load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def draw_centered_text(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int],
    stroke_width: int = 0,
    stroke_fill: tuple[int, int, int] = (0, 0, 0),
) -> None:
    bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    draw.text(
        (cx - tw // 2, cy - th // 2 - bbox[1]),
        text,
        font=font,
        fill=fill,
        stroke_width=stroke_width,
        stroke_fill=stroke_fill,
    )


# =============================================================================
# 1. PROCEDURAL BUS TEXTURES
# =============================================================================


def generate_bus_livery_texture() -> Image.Image:
    """2048x1024 vibrant metallic blue/gold/magenta Sri Lankan private bus livery."""
    w, h = 2048, 1024
    # Vertical royal-to-deep metallic blue gradient
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    r = 18.0 + 22.0 * (1.0 - y) + 8.0 * np.sin(x * math.pi)
    g = 62.0 + 48.0 * (1.0 - y) + 10.0 * np.sin(x * math.pi)
    b = 158.0 + 52.0 * (1.0 - y) + 12.0 * np.sin(x * math.pi)
    base = np.stack([r, g, b], axis=-1)
    # Fine metallic flake shimmer
    rng = np.random.default_rng(701)
    flake = rng.normal(0.0, 3.2, (h, w, 1)).astype(np.float32)
    base = np.clip(base + flake, 0, 255).astype(np.uint8)

    img = Image.fromarray(base, mode="RGB")
    draw = ImageDraw.Draw(img)

    # Top roof band: pearl-white with blue/gold pinstripe
    draw.rectangle([0, 0, w, 180], fill=(242, 246, 252))
    draw.rectangle([0, 180, w, 202], fill=(245, 184, 46))
    draw.rectangle([0, 202, w, 218], fill=(224, 26, 123))

    # Sweeping dynamic Sri Lankan private bus swooshes across the body side (y = 480..920)
    # Electric magenta lower dynamic wave
    pts_mag = []
    for i in range(0, w + 1, 32):
        u = i / w
        yy = int(760 - 140 * math.sin(u * math.pi * 1.35 - 0.25) - 65 * u)
        pts_mag.append((i, yy))
    pts_mag_poly = pts_mag + [(w, 920), (0, 920)]
    draw.polygon(pts_mag_poly, fill=(224, 26, 123))

    # Bright metallic gold sweeping ribbon above magenta
    pts_gold_top = []
    pts_gold_bot = []
    for i in range(0, w + 1, 32):
        u = i / w
        y_center = 695 - 155 * math.sin(u * math.pi * 1.35 - 0.25) - 55 * u
        thickness = 46 + 26 * math.sin(u * math.pi)
        pts_gold_top.append((i, int(y_center - thickness * 0.5)))
        pts_gold_bot.append((i, int(y_center + thickness * 0.5)))
    draw.polygon(pts_gold_top + list(reversed(pts_gold_bot)), fill=(245, 184, 46))

    # Crisp white dynamic speed pinstripe
    pts_w_top = [(px, py - 14) for (px, py) in pts_gold_top]
    pts_w_bot = [(px, py - 4) for (px, py) in pts_gold_top]
    draw.polygon(pts_w_top + list(reversed(pts_w_bot)), fill=(250, 252, 255))

    # Cyan lightning accent stripe below magenta
    pts_cy_top = [(px, py + 72) for (px, py) in pts_gold_bot]
    pts_cy_bot = [(px, py + 92) for (px, py) in pts_gold_bot]
    draw.polygon(pts_cy_top + list(reversed(pts_cy_bot)), fill=(0, 208, 255))

    # Deep navy lower rocker skirt
    draw.rectangle([0, 910, w, h], fill=(16, 36, 86))
    draw.rectangle([0, 902, w, 914], fill=(245, 184, 46))

    # Subtle body panel seam lines
    for sx in range(256, w, 256):
        draw.line([sx, 500, sx, 980], fill=(14, 34, 78), width=2)

    # Western Province Private Express lettering & Route 187 badge
    f_title = load_font(FONT_SANS_BOLD, 66)
    f_sub = load_font(FONT_SANS_BOLD, 34)
    f_num = load_font(FONT_SANS_BOLD, 82)

    draw_centered_text(draw, 1024, 598, "LANKA SUPER LINE", f_title, (255, 255, 255), 4, (14, 34, 88))
    draw_centered_text(draw, 1024, 658, "COLOMBO  •  KATUNAYAKE  •  NEGOMBO  EXPRESS", f_sub, (255, 232, 118), 2, (20, 24, 60))

    # Route 187 golden shield near front & rear
    for bx in (320, 1720):
        draw.rounded_rectangle([bx - 105, 555, bx + 105, 675], radius=22, fill=(245, 184, 46), outline=(255, 255, 255), width=6)
        draw_centered_text(draw, bx, 615, "187", f_num, (18, 32, 86))

    img.save(TEX_DIR / "bus_livery_albedo.png", format="PNG", optimize=True)
    return img


def generate_led_board_texture() -> Image.Image:
    """1024x256 bright, high-contrast glowing dot-matrix LED destination board texture."""
    w, h = 1024, 256
    img = Image.new("RGB", (w, h), (4, 6, 10))
    draw = ImageDraw.Draw(img)

    # Dark metallic LED housing border
    draw.rectangle([3, 3, w - 3, h - 3], outline=(38, 44, 54), width=6)

    # Route 187 glowing electric-cyan box on left
    draw.rounded_rectangle([18, 18, 240, h - 18], radius=14, fill=(8, 16, 26), outline=(0, 240, 255), width=6)
    draw_centered_text(draw, 129, h // 2, "187", load_font(FONT_SANS_BOLD, 104), (0, 250, 255), 2, (0, 175, 225))

    # Main destination text in bright Sri Lankan amber-gold LED color
    draw_centered_text(draw, 628, 82, "COLOMBO - NEGOMBO", load_font(FONT_SANS_BOLD, 58), (255, 214, 34), 2, (240, 145, 0))
    draw_centered_text(draw, 628, 182, "කොළඹ  -  මීගමුව", load_font(FONT_INDIC_BOLD, 46), (255, 145, 225))

    # Crisp dot-matrix LED grid mask that preserves high emissive brightness
    arr = np.asarray(img, dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    dot_mask = (((xx % 6) < 4) & ((yy % 6) < 4)).astype(np.float32)[:, :, None]
    arr = arr * (0.62 + 0.38 * dot_mask)
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")

    img.save(TEX_DIR / "led_board_emissive.png", format="PNG", optimize=True)
    return img


def generate_dashboard_gauges_texture() -> Image.Image:
    """1024x512 backlit bus instrument gauge cluster texture."""
    w, h = 1024, 512
    img = Image.new("RGB", (w, h), (18, 22, 28))
    draw = ImageDraw.Draw(img)

    # Brushed dark bezel panel
    draw.rounded_rectangle([14, 14, w - 14, h - 14], radius=24, fill=(24, 28, 36), outline=(68, 76, 88), width=6)

    def draw_dial(cx: int, cy: int, radius: int, title: str, unit: str, max_val: int, ticks: int, needle_frac: float, red_start: float = 0.8) -> None:
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=(10, 14, 20), outline=(145, 156, 170), width=6)
        draw.ellipse([cx - radius + 8, cy - radius + 8, cx + radius - 8, cy + radius - 8], outline=(0, 180, 220), width=2)
        start_deg = 135.0
        span_deg = 270.0
        for i in range(ticks + 1):
            frac = i / ticks
            ang = math.radians(start_deg + frac * span_deg)
            c = (240, 56, 48) if frac >= red_start else (230, 244, 255)
            r0 = radius - 26
            r1 = radius - 10
            draw.line([cx + r0 * math.cos(ang), cy + r0 * math.sin(ang), cx + r1 * math.cos(ang), cy + r1 * math.sin(ang)], fill=c, width=4)
            if radius >= 110 and i % 2 == 0:
                rl = radius - 48
                val = int(round(frac * max_val))
                draw_centered_text(draw, int(cx + rl * math.cos(ang)), int(cy + rl * math.sin(ang)), str(val), load_font(FONT_MONO_BOLD, 18), c)
        draw_centered_text(draw, cx, cy + radius // 3, title, load_font(FONT_SANS_BOLD, 18 if radius >= 110 else 14), (168, 212, 236))
        draw_centered_text(draw, cx, cy + radius // 2 + 6, unit, load_font(FONT_SANS, 14), (245, 184, 46))
        # Glowing orange-red needle
        n_ang = math.radians(start_deg + needle_frac * span_deg)
        draw.line([cx, cy, cx + (radius - 28) * math.cos(n_ang), cy + (radius - 28) * math.sin(n_ang)], fill=(255, 78, 36), width=5)
        draw.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], fill=(196, 204, 212), outline=(36, 40, 48), width=2)

    # Large Speedometer & Tachometer
    draw_dial(260, 230, 150, "SPEED", "km/h", 120, 12, 0.35, red_start=0.82)
    draw_dial(764, 230, 150, "RPM x100", "DIESEL", 30, 10, 0.42, red_start=0.80)

    # Center small auxiliary gauges: Air Brake PSI, Coolant Temp, Fuel
    draw_dial(512, 140, 82, "AIR PSI", "115 PSI", 140, 7, 0.80, red_start=0.92)
    draw_dial(448, 345, 68, "TEMP", "°C", 120, 6, 0.55, red_start=0.80)
    draw_dial(576, 345, 68, "FUEL", "DIESEL", 100, 5, 0.78, red_start=1.10)

    # Bottom telltale warning / status lights strip
    icons = [
        ("◄", (46, 218, 96)),
        ("HEAD", (62, 168, 255)),
        ("DOOR", (248, 198, 34)),
        ("AIR OK", (46, 218, 96)),
        ("PARK", (236, 54, 48)),
        ("►", (46, 218, 96)),
    ]
    for idx, (label, col) in enumerate(icons):
        ix = 136 + idx * 150
        draw.rounded_rectangle([ix - 56, 434, ix + 56, 478], radius=8, fill=(14, 18, 24), outline=col, width=3)
        draw_centered_text(draw, ix, 456, label, load_font(FONT_SANS_BOLD, 20), col)

    img.save(TEX_DIR / "dashboard_gauges.png", format="PNG", optimize=True)
    return img


def generate_seat_fabric_texture() -> Image.Image:
    """512x512 authentic Sri Lankan colorful patterned bus seat upholstery."""
    size = 512
    img = Image.new("RGB", (size, size), (28, 56, 134))
    draw = ImageDraw.Draw(img)

    # Vibrant geometric Sri Lankan private bus seat pattern (royal blue, magenta, gold, cyan)
    step = 64
    for y in range(0, size, step):
        for x in range(0, size, step):
            cx, cy = x + step // 2, y + step // 2
            draw.polygon([(cx, y + 6), (x + step - 6, cy), (cx, y + step - 6), (x + 6, cy)], fill=(198, 28, 118))
            draw.polygon([(cx, y + 16), (x + step - 16, cy), (cx, y + step - 16), (x + 16, cy)], fill=(242, 186, 42))
            draw.ellipse([cx - 8, cy - 8, cx + 8, cy + 8], fill=(0, 198, 236))

    # Subtle woven fabric grain
    rng = np.random.default_rng(704)
    arr = np.asarray(img, dtype=np.float32)
    yy, xx = np.mgrid[0:size, 0:size]
    weave = (((xx % 4) < 2) ^ ((yy % 4) < 2)).astype(np.float32)[:, :, None] * 14.0 - 7.0
    arr = np.clip(arr + weave + rng.normal(0.0, 5.0, (size, size, 1)), 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB")
    img.save(TEX_DIR / "seat_fabric.png", format="PNG", optimize=True)
    return img


def generate_license_plate_texture(rear: bool) -> Image.Image:
    """512x128 authentic Sri Lankan Western Province license plate: WP ND-4821."""
    w, h = 512, 128
    bg = (244, 196, 26) if rear else (246, 248, 250)
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle([4, 4, w - 4, h - 4], radius=12, fill=bg, outline=(18, 20, 24), width=6)
    # Left Sri Lanka provincial emblem & WP vertical code
    draw.rectangle([14, 14, 92, h - 14], fill=(154, 24, 42))
    draw_centered_text(draw, 53, 44, "WP", load_font(FONT_SANS_BOLD, 34), (255, 224, 68))
    draw_centered_text(draw, 53, 86, "SL", load_font(FONT_SANS_BOLD, 24), (255, 255, 255))

    # Main embossed registration number
    draw_centered_text(draw, 298, h // 2, "ND-4821", load_font(FONT_SANS_BOLD, 74), (16, 18, 22))

    fname = "license_plate_rear.png" if rear else "license_plate_front.png"
    img.save(TEX_DIR / fname, format="PNG", optimize=True)
    return img


# =============================================================================
# 2. SCULPTED 3D MESH HELPERS
# =============================================================================


def make_pbr_mat(
    name: str,
    rgba: tuple[int, int, int, int] = (200, 200, 200, 255),
    metallic: float = 0.0,
    roughness: float = 0.5,
    image: Image.Image | None = None,
    emissive_image: Image.Image | None = None,
    emissive_factor: list[float] | None = None,
    alpha_mode: str = "OPAQUE",
    double_sided: bool = False,
) -> PBRMaterial:
    kwargs: dict = {
        "name": name,
        "metallicFactor": float(metallic),
        "roughnessFactor": float(roughness),
        "alphaMode": alpha_mode,
        "doubleSided": double_sided,
    }
    if image is not None:
        kwargs["baseColorTexture"] = image
        kwargs["baseColorFactor"] = [1.0, 1.0, 1.0, rgba[3] / 255.0]
    else:
        kwargs["baseColorFactor"] = [c / 255.0 for c in rgba]
    if emissive_image is not None:
        kwargs["emissiveTexture"] = emissive_image
        kwargs["emissiveFactor"] = emissive_factor or [1.0, 1.0, 1.0]
    elif emissive_factor is not None:
        kwargs["emissiveFactor"] = emissive_factor
    return PBRMaterial(**kwargs)


def apply_solid_mat(mesh: trimesh.Trimesh, mat: PBRMaterial) -> trimesh.Trimesh:
    uv = np.zeros((len(mesh.vertices), 2), dtype=np.float32)
    mesh.visual = TextureVisuals(uv=uv, material=mat)
    return mesh


def apply_side_livery_uv(
    mesh: trimesh.Trimesh,
    mat: PBRMaterial,
    z_min: float = -5.18,
    z_max: float = 5.18,
    y_min: float = 0.45,
    y_max: float = 3.12,
    flip_u: bool = False,
    u_const: float | None = None,
) -> trimesh.Trimesh:
    """Planar UV projection along the bus length (Z -> U, Y -> V).

    flip_u=False for left (-X) side so viewer looking +X sees front (-Z) on left (u=0) -> rear (+Z) on right (u=1).
    flip_u=True  for right (+X) side so viewer looking -X sees rear (+Z) on left (u=0) -> front (-Z) on right (u=1).
    u_const      locks U to a clean non-text vertical band for front/rear fascia wrapping.
    """
    verts = mesh.vertices
    if u_const is not None:
        u = np.full(len(verts), float(u_const), dtype=np.float32)
    else:
        u = np.clip((verts[:, 2] - z_min) / (z_max - z_min), 0.0, 1.0)
        if flip_u:
            u = 1.0 - u
    # PIL/glTF V=1 at top, V=0 at bottom in trimesh TextureVisuals
    v = np.clip((verts[:, 1] - y_min) / (y_max - y_min), 0.0, 1.0)
    uv = np.stack([u, v], axis=-1).astype(np.float32)
    mesh.visual = TextureVisuals(uv=uv, material=mat)
    return mesh


def make_quad(p0: list[float], p1: list[float], p2: list[float], p3: list[float]) -> trimesh.Trimesh:
    """Build a clean single-sheet planar quad (2 triangles, uniform normal) for glass panes."""
    verts = np.array([p0, p1, p2, p3], dtype=np.float64)
    faces = np.array([[0, 1, 2], [0, 2, 3]], dtype=np.int64)
    return trimesh.Trimesh(vertices=verts, faces=faces, process=False)


def apply_front_back_uv(mesh: trimesh.Trimesh, mat: PBRMaterial, x_min: float, x_max: float, y_min: float, y_max: float, flip_u: bool = False) -> trimesh.Trimesh:
    """Planar UV projection onto XY plane (for signs, LED board, license plates, gauges)."""
    verts = mesh.vertices
    u = np.clip((verts[:, 0] - x_min) / max(x_max - x_min, 1e-6), 0.0, 1.0)
    if flip_u:
        u = 1.0 - u
    v = np.clip((verts[:, 1] - y_min) / max(y_max - y_min, 1e-6), 0.0, 1.0)
    uv = np.stack([u, v], axis=-1).astype(np.float32)
    mesh.visual = TextureVisuals(uv=uv, material=mat)
    return mesh


def make_box(cx: float, cy: float, cz: float, sx: float, sy: float, sz: float) -> trimesh.Trimesh:
    m = trimesh.creation.box(extents=[sx, sy, sz])
    m.apply_translation([cx, cy, cz])
    return m


def make_chamfered_box(cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, bevel: float = 0.04) -> trimesh.Trimesh:
    """Sculpted beveled/chamfered block via convex hull of inset face quads."""
    hx, hy, hz = sx * 0.5, sy * 0.5, sz * 0.5
    bx, by, bz = min(bevel, hx * 0.45), min(bevel, hy * 0.45), min(bevel, hz * 0.45)
    pts = []
    for sx_s in (-1.0, 1.0):
        for sy_s in (-1.0, 1.0):
            for sz_s in (-1.0, 1.0):
                pts.append([sx_s * (hx - bx), sy_s * hy, sz_s * (hz - bz)])
                pts.append([sx_s * hx, sy_s * (hy - by), sz_s * (hz - bz)])
                pts.append([sx_s * (hx - bx), sy_s * (hy - by), sz_s * hz])
    m = trimesh.convex.convex_hull(np.array(pts, dtype=np.float64))
    m.apply_translation([cx, cy, cz])
    return m


def make_loft_profile(sections: list[np.ndarray], close_ends: bool = True) -> trimesh.Trimesh:
    """Build a watertight sculpted loft mesh from ordered 3D cross-section rings (same vertex count)."""
    n_sec = len(sections)
    n_ring = len(sections[0])
    verts = np.vstack(sections)
    faces = []
    for s in range(n_sec - 1):
        base0 = s * n_ring
        base1 = (s + 1) * n_ring
        for i in range(n_ring):
            j = (i + 1) % n_ring
            faces.append([base0 + i, base1 + i, base1 + j])
            faces.append([base0 + i, base1 + j, base0 + j])
    if close_ends:
        # Cap start
        c0 = verts[:n_ring].mean(axis=0)
        idx0 = len(verts)
        verts = np.vstack([verts, c0])
        for i in range(n_ring):
            j = (i + 1) % n_ring
            faces.append([idx0, j, i])
        # Cap end
        c1 = verts[(n_sec - 1) * n_ring : n_sec * n_ring].mean(axis=0)
        idx1 = len(verts)
        verts = np.vstack([verts, c1])
        base_last = (n_sec - 1) * n_ring
        for i in range(n_ring):
            j = (i + 1) % n_ring
            faces.append([idx1, base_last + i, base_last + j])
    mesh = trimesh.Trimesh(vertices=verts, faces=np.array(faces, dtype=np.int64), process=True)
    if mesh.volume < 0.0:
        mesh.invert()
    return mesh


def make_cylinder_between(p0: np.ndarray, p1: np.ndarray, radius: float, sections: int = 12) -> trimesh.Trimesh:
    p0 = np.asarray(p0, dtype=np.float64)
    p1 = np.asarray(p1, dtype=np.float64)
    vec = p1 - p0
    length = float(np.linalg.norm(vec))
    if length < 1e-6:
        return trimesh.creation.icosphere(radius=radius, subdivisions=1)
    cyl = trimesh.creation.cylinder(radius=radius, height=length, sections=sections)
    direction = vec / length
    z_axis = np.array([0.0, 0.0, 1.0])
    rot = trimesh.geometry.align_vectors(z_axis, direction)
    cyl.apply_transform(rot)
    cyl.apply_translation((p0 + p1) * 0.5)
    return cyl


def make_sculpted_tire_and_rim(
    tire_mat: PBRMaterial,
    rim_mat: PBRMaterial,
    hub_mat: PBRMaterial,
    drum_mat: PBRMaterial,
    chrome_mat: PBRMaterial,
    radius: float = 0.50,
    width: float = 0.30,
    dual: bool = False,
    outer_sign: float = -1.0,
) -> list[tuple[trimesh.Trimesh, str]]:
    """Build a sculpted cylindrical heavy truck/bus wheel assembly centered at local (0,0,0).

    Features fuller heavy-duty tires, recessed deep-dish steel rim, inner brake drum,
    sculpted axle hub, and 10 prominent chrome lug nuts.
    Axis of rotation is the X axis so tire bottoms touch local Y = -radius (world Y = 0.00).
    """
    parts: list[tuple[trimesh.Trimesh, str]] = []
    offsets = [outer_sign * 0.142, -outer_sign * 0.142] if dual else [0.0]
    w_each = 0.245 if dual else width

    def build_revolved_x(prof: list[tuple[float, float]], n_ang: int = 32) -> trimesh.Trimesh:
        angles = np.linspace(0.0, 2.0 * math.pi, n_ang, endpoint=False)
        sections = []
        for x_p, r_p in prof:
            ring = np.column_stack([
                np.full(n_ang, x_p),
                r_p * np.cos(angles),
                r_p * np.sin(angles),
            ])
            sections.append(ring)
        n_p = len(prof)
        verts = np.vstack(sections)
        faces = []
        for p in range(n_p):
            p_next = (p + 1) % n_p
            b0 = p * n_ang
            b1 = p_next * n_ang
            for i in range(n_ang):
                j = (i + 1) % n_ang
                faces.append([b0 + i, b1 + i, b1 + j])
                faces.append([b0 + i, b1 + j, b0 + j])
        m = trimesh.Trimesh(vertices=verts, faces=np.array(faces, dtype=np.int64), process=True)
        if m.volume < 0.0:
            m.invert()
        return m

    def build_single_tire(x_off: float) -> trimesh.Trimesh:
        r_in = 0.280
        r_shoulder = radius - 0.020
        r_out = radius
        hw = w_each * 0.5
        prof = [
            (x_off - hw * 0.90, r_in),
            (x_off - hw * 1.02, r_in + 0.055),
            (x_off - hw * 1.02, r_shoulder),
            (x_off - hw * 0.86, r_out),
            (x_off + hw * 0.86, r_out),
            (x_off + hw * 1.02, r_shoulder),
            (x_off + hw * 1.02, r_in + 0.055),
            (x_off + hw * 0.90, r_in),
        ]
        return apply_solid_mat(build_revolved_x(prof, n_ang=36), tire_mat)

    tires = [build_single_tire(xo) for xo in offsets]
    parts.append((trimesh.util.concatenate(tires), "tire"))

    # Sculpted deep-dish metallic steel rim with outer lip, recessed dish & inner barrel
    outer_face_x = outer_sign * (0.255 if dual else w_each * 0.44)
    inner_face_x = -outer_sign * (0.245 if dual else w_each * 0.38)
    dish_x = outer_face_x - outer_sign * (0.115 if dual else 0.075)
    rim_prof = [
        (outer_face_x, 0.295),
        (outer_face_x, 0.268),
        (dish_x, 0.232),
        (dish_x, 0.110),
        (dish_x - outer_sign * 0.022, 0.110),
        (dish_x - outer_sign * 0.022, 0.252),
        (inner_face_x, 0.262),
        (inner_face_x, 0.290),
    ]
    rim_mesh = build_revolved_x(rim_prof, n_ang=32)
    parts.append((apply_solid_mat(rim_mesh, rim_mat), "rim"))

    # Dark cast-iron inner brake drum + ventilation pocket ring for deep wheel realism
    drum_w = 0.22 if dual else 0.14
    drum = trimesh.creation.cylinder(radius=0.225, height=drum_w, sections=24)
    drum.apply_transform(trimesh.transformations.rotation_matrix(math.pi * 0.5, [0, 1, 0]))
    drum.apply_translation([dish_x - outer_sign * (drum_w * 0.5 + 0.015), 0.0, 0.0])
    drum_parts = [drum]
    for k in range(8):
        ang = k * (2.0 * math.pi / 8.0)
        vent = trimesh.creation.cylinder(radius=0.024, height=0.016, sections=10)
        vent.apply_transform(trimesh.transformations.rotation_matrix(math.pi * 0.5, [0, 1, 0]))
        vent.apply_translation([dish_x + outer_sign * 0.004, 0.215 * math.cos(ang), 0.215 * math.sin(ang)])
        drum_parts.append(vent)
    parts.append((apply_solid_mat(trimesh.util.concatenate(drum_parts), drum_mat), "drum"))

    # Sculpted heavy-duty central axle hub cap (painted steel blue)
    hub_base = trimesh.creation.cylinder(radius=0.118, height=0.075, sections=20)
    hub_base.apply_transform(trimesh.transformations.rotation_matrix(math.pi * 0.5, [0, 1, 0]))
    hub_base.apply_translation([dish_x + outer_sign * 0.032, 0.0, 0.0])
    hub_cap = trimesh.creation.cylinder(radius=0.072, height=0.055, sections=18)
    hub_cap.apply_transform(trimesh.transformations.rotation_matrix(math.pi * 0.5, [0, 1, 0]))
    hub_cap.apply_translation([dish_x + outer_sign * 0.072, 0.0, 0.0])
    parts.append((apply_solid_mat(trimesh.util.concatenate([hub_base, hub_cap]), hub_mat), "hub"))

    # 10 prominent chrome lug nuts on the bolt circle + outer rim trim ring
    lug_meshes = []
    for k in range(10):
        ang = k * (2.0 * math.pi / 10.0)
        lug = trimesh.creation.cylinder(radius=0.017, height=0.048, sections=6)
        lug.apply_transform(trimesh.transformations.rotation_matrix(math.pi * 0.5, [0, 1, 0]))
        lug.apply_translation([dish_x + outer_sign * 0.022, 0.162 * math.cos(ang), 0.162 * math.sin(ang)])
        lug_meshes.append(lug)
    parts.append((apply_solid_mat(trimesh.util.concatenate(lug_meshes), chrome_mat), "lugs"))
    return parts


def make_wheel_arch_trim(x_side: float, z_center: float, radius: float = 0.565, width: float = 0.065) -> trimesh.Trimesh:
    """Curved semicircular rubber/painted wheel-arch eyebrow molding."""
    n_seg = 18
    angles = np.linspace(0.0, math.pi, n_seg)
    r_in = radius
    r_out = radius + 0.065
    sections = []
    for ang in angles:
        cz = z_center + math.cos(ang) * r_in
        cy = 0.52 + math.sin(ang) * r_in
        cz2 = z_center + math.cos(ang) * r_out
        cy2 = 0.52 + math.sin(ang) * r_out
        x0 = x_side
        x1 = x_side + math.copysign(width, x_side)
        ring = np.array([
            [x0, cy, cz],
            [x1, cy, cz],
            [x1, cy2, cz2],
            [x0, cy2, cz2],
        ])
        sections.append(ring)
    return make_loft_profile(sections, close_ends=True)


# =============================================================================
# 3. ASSEMBLE THE ASHOK LEYLAND VIKING PRIVATE BUS
# =============================================================================


def build_bus() -> None:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)

    print("[build_private_bus] Generating PBR & emissive bus textures...")
    livery_img = generate_bus_livery_texture()
    led_img = generate_led_board_texture()
    gauges_img = generate_dashboard_gauges_texture()
    seat_img = generate_seat_fabric_texture()
    plate_front_img = generate_license_plate_texture(rear=False)
    plate_rear_img = generate_license_plate_texture(rear=True)

    # Materials
    mat_livery = make_pbr_mat("BusLivery", image=livery_img, metallic=0.32, roughness=0.26)
    mat_roof_white = make_pbr_mat("RoofWhite", rgba=(240, 244, 250, 255), metallic=0.15, roughness=0.32)
    mat_chrome = make_pbr_mat("Chrome", rgba=(228, 234, 242, 255), metallic=0.92, roughness=0.14)
    mat_alu = make_pbr_mat("BrushedAluminum", rgba=(192, 198, 206, 255), metallic=0.78, roughness=0.30)
    mat_black_rubber = make_pbr_mat("BlackRubber", rgba=(26, 28, 32, 255), metallic=0.05, roughness=0.84)
    mat_chassis = make_pbr_mat("ChassisDark", rgba=(32, 36, 42, 255), metallic=0.35, roughness=0.72)
    mat_glass = make_pbr_mat("TintedGlass", rgba=(188, 224, 236, 38), metallic=0.06, roughness=0.06, alpha_mode="BLEND", double_sided=True)
    mat_headlight = make_pbr_mat("HeadlightEmissive", rgba=(255, 250, 224, 255), metallic=0.1, roughness=0.12, emissive_factor=[0.95, 0.90, 0.72])
    mat_amber = make_pbr_mat("AmberLamp", rgba=(255, 166, 18, 255), metallic=0.1, roughness=0.22, emissive_factor=[0.85, 0.45, 0.04])
    mat_taillight = make_pbr_mat("RedTaillight", rgba=(228, 26, 30, 255), metallic=0.1, roughness=0.20, emissive_factor=[0.85, 0.08, 0.06])
    mat_reverse = make_pbr_mat("WhiteReverse", rgba=(240, 244, 250, 255), metallic=0.1, roughness=0.20)
    mat_led = make_pbr_mat("LEDDestinationBoard", image=led_img, emissive_image=led_img, emissive_factor=[1.0, 1.0, 1.0], metallic=0.0, roughness=0.25)
    mat_gauges = make_pbr_mat("DashboardGauges", image=gauges_img, emissive_image=gauges_img, emissive_factor=[0.85, 0.85, 0.85], metallic=0.05, roughness=0.28)
    mat_seat = make_pbr_mat("SeatFabric", image=seat_img, metallic=0.0, roughness=0.82)
    mat_plate_f = make_pbr_mat("LicensePlateFront", image=plate_front_img, metallic=0.15, roughness=0.35)
    mat_plate_r = make_pbr_mat("LicensePlateRear", image=plate_rear_img, metallic=0.15, roughness=0.35)
    mat_dash = make_pbr_mat("DashboardPlastic", rgba=(36, 40, 48, 255), metallic=0.08, roughness=0.62)
    mat_interior_wall = make_pbr_mat("InteriorTrim", rgba=(214, 222, 232, 255), metallic=0.05, roughness=0.60)
    mat_floor = make_pbr_mat("CabinFloorRubber", rgba=(44, 48, 54, 255), metallic=0.05, roughness=0.88)
    mat_neon_cyan = make_pbr_mat("NeonCyan", rgba=(0, 224, 255, 255), metallic=0.0, roughness=0.2, emissive_factor=[0.0, 0.92, 1.0])
    mat_neon_magenta = make_pbr_mat("NeonMagenta", rgba=(255, 42, 157, 255), metallic=0.0, roughness=0.2, emissive_factor=[1.0, 0.16, 0.62])
    mat_tire = make_pbr_mat("TireRubber", rgba=(26, 28, 32, 255), metallic=0.04, roughness=0.86)
    mat_rim = make_pbr_mat("WheelRimSilver", rgba=(206, 214, 222, 255), metallic=0.84, roughness=0.24)
    mat_hub = make_pbr_mat("WheelHubBlue", rgba=(30, 74, 154, 255), metallic=0.65, roughness=0.30)
    mat_brake_drum = make_pbr_mat("BrakeDrumIron", rgba=(44, 46, 52, 255), metallic=0.55, roughness=0.68)

    scene = trimesh.Scene()

    print("[build_private_bus] Sculpting Ashok Leyland Viking exterior body shell...")
    # Bus half-width of main sculpted body = 1.15m (total body 2.30m; side mirrors reach ±1.24m => 2.48m exact!)
    BW = 1.15

    # -------------------------------------------------------------------------
    # A. CHASSIS UNDERFRAME & FLOOR DECK (Y = 0.56 .. 0.92)
    # -------------------------------------------------------------------------
    chassis_parts = [
        # Main longitudinal ladder frame rails
        make_box(-0.46, 0.68, 0.0, 0.14, 0.22, 9.60),
        make_box(+0.46, 0.68, 0.0, 0.14, 0.22, 9.60),
        # Crossmembers & fuel tank
        make_box(0.0, 0.68, -3.15, 1.40, 0.18, 0.24),
        make_box(0.0, 0.68, +2.45, 1.36, 0.20, 0.28),
        make_box(+0.62, 0.62, -0.60, 0.42, 0.34, 1.35),  # diesel fuel tank
        # Front & rear inner wheel-well housings (dark shadow behind tires)
        make_box(-0.88, 0.88, -3.15, 0.44, 0.52, 1.18),
        make_box(+0.88, 0.88, -3.15, 0.44, 0.52, 1.18),
        make_box(-0.82, 0.88, +2.45, 0.58, 0.54, 1.24),
        make_box(+0.82, 0.88, +2.45, 0.58, 0.54, 1.24),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(chassis_parts), mat_chassis), node_name="Chassis_Underframe")

    # Cabin floor deck (Y = 0.88 .. 0.94)
    floor_mesh = make_box(0.0, 0.91, 0.06, BW * 2.0 - 0.12, 0.06, 9.80)
    scene.add_geometry(apply_solid_mat(floor_mesh, mat_floor), node_name="Cabin_Floor")

    # -------------------------------------------------------------------------
    # B. SCULPTED LOWER SIDE SKIRTS (livery-mapped, with wheel arch & door cutouts)
    # -------------------------------------------------------------------------
    # Separate Left (-X), Right (+X), Front, and Rear livery meshes so both sides
    # read cleanly left-to-right (forward) with zero mirrored text!
    livery_left: list[trimesh.Trimesh] = []
    livery_right: list[trimesh.Trimesh] = []
    livery_front: list[trimesh.Trimesh] = []
    livery_rear: list[trimesh.Trimesh] = []

    def add_sculpted_side_panel(side: float, z0: float, z1: float, y0: float = 0.56, y1: float = 1.72) -> None:
        """Curved tumblehome lower body side wall segment."""
        x_in = side * (BW - 0.07)
        x_out = side * BW
        x_bot = side * (BW - 0.04)
        # 6-point cross-section extruded from z0 to z1
        ring0 = np.array([
            [x_in, y0, z0],
            [x_bot, y0 + 0.04, z0],
            [x_out, y0 + 0.28, z0],
            [x_out, y1, z0],
            [x_in, y1, z0],
            [x_in, y0 + 0.12, z0],
        ])
        ring1 = ring0.copy()
        ring1[:, 2] = z1
        m = make_loft_profile([ring0, ring1], close_ends=True)
        if side < 0.0:
            livery_left.append(m)
        else:
            livery_right.append(m)

    # Right side (+X, driver side — no passenger doors, cutouts only at front & rear wheel wells)
    add_sculpted_side_panel(+1.0, -4.96, -3.70, 0.56, 1.72)   # front overhang
    add_sculpted_side_panel(+1.0, -3.70, -2.60, 1.12, 1.72)   # over front wheel arch
    add_sculpted_side_panel(+1.0, -2.60, +1.88, 0.56, 1.72)   # mid wheelbase skirt
    add_sculpted_side_panel(+1.0, +1.88, +3.02, 1.12, 1.72)   # over rear wheel arch
    add_sculpted_side_panel(+1.0, +3.02, +5.08, 0.56, 1.72)   # rear overhang

    # Left side (-X, passenger side — cutouts for front door [-4.62..-3.82] & rear door [+0.56..+1.36] + wheel arches)
    add_sculpted_side_panel(-1.0, -4.96, -4.62, 0.56, 1.72)   # front corner
    add_sculpted_side_panel(-1.0, -3.82, -3.70, 0.56, 1.72)   # narrow pillar behind front door
    add_sculpted_side_panel(-1.0, -3.70, -2.60, 1.12, 1.72)   # over front wheel arch
    add_sculpted_side_panel(-1.0, -2.60, +0.56, 0.56, 1.72)   # mid skirt
    add_sculpted_side_panel(-1.0, +1.36, +1.88, 0.56, 1.72)   # behind rear door
    add_sculpted_side_panel(-1.0, +1.88, +3.02, 1.12, 1.72)   # over rear wheel arch
    add_sculpted_side_panel(-1.0, +3.02, +5.08, 0.56, 1.72)   # rear overhang

    # Sculpted curved front nose fascia (below windshield, Z = -5.14..-4.92, Y = 0.56..1.68)
    nose_secs = []
    for t in np.linspace(0.0, 1.0, 5):
        yy = 0.56 + t * (1.68 - 0.56)
        # Gentle aerodynamic rake & nose curve
        z_front = -5.14 + 0.08 * (t ** 1.4)
        w_cur = BW - 0.04 * (1.0 - math.sin(t * math.pi * 0.6))
        ring = np.array([
            [-w_cur + 0.14, yy, z_front],
            [+w_cur - 0.14, yy, z_front],
            [+w_cur, yy, z_front + 0.14],
            [+w_cur, yy, -4.92],
            [-w_cur, yy, -4.92],
            [-w_cur, yy, z_front + 0.14],
        ])
        nose_secs.append(ring)
    livery_front.append(make_loft_profile(nose_secs, close_ends=True))

    # Sculpted rear body panel (Z = +4.96..+5.14, Y = 0.56..2.86, with rear window cutout)
    livery_rear.append(make_chamfered_box(0.0, 1.18, +5.06, BW * 2.0, 1.24, 0.18, bevel=0.05))  # lower rear
    livery_rear.append(make_chamfered_box(-0.98, 2.30, +5.06, 0.34, 1.12, 0.16, bevel=0.04))  # rear left corner
    livery_rear.append(make_chamfered_box(+0.98, 2.30, +5.06, 0.34, 1.12, 0.16, bevel=0.04))  # rear right corner
    livery_rear.append(make_chamfered_box(0.0, 2.78, +5.05, BW * 2.0, 0.22, 0.18, bevel=0.04))  # rear header

    # Upper window cant-rails & sculpted A/B/C/D/E/F/G window pillars (Y = 1.72..2.86)
    pillar_zs = [-4.86, -3.76, -2.56, -1.36, -0.16, +1.04, +2.24, +3.44, +4.96]
    for side in (-1.0, +1.0):
        target = livery_left if side < 0.0 else livery_right
        # Upper longitudinal header beam above windows
        target.append(make_chamfered_box(side * (BW - 0.04), 2.81, 0.10, 0.09, 0.18, 9.96, bevel=0.02))
        for idx, pz in enumerate(pillar_zs):
            if idx == 0:
                # Raked sculpted A-pillar connecting front nose to roof brow
                p_bot = np.array([side * (BW - 0.04), 1.66, -5.02])
                p_top = np.array([side * (BW - 0.04), 2.84, -4.80])
                target.append(make_cylinder_between(p_bot, p_top, 0.052, sections=10))
            else:
                # Skip pillar right in middle of rear left door (+1.04 on -X side -> shift to +1.40)
                use_z = +1.40 if (side < 0 and abs(pz - 1.04) < 0.1) else pz
                target.append(make_chamfered_box(side * (BW - 0.03), 2.24, use_z, 0.08, 1.06, 0.11, bevel=0.015))

    # Swept aerodynamic front brow visor over windshield & LED board
    brow_secs = []
    for t in np.linspace(0.0, 1.0, 4):
        yy = 2.76 + t * 0.22
        z_f = -4.92 - 0.15 * math.sin(t * math.pi * 0.7)
        ring = np.array([
            [-BW + 0.12, yy, z_f],
            [+BW - 0.12, yy, z_f],
            [+BW, yy, z_f + 0.12],
            [+BW, yy, -4.72],
            [-BW, yy, -4.72],
            [-BW, yy, z_f + 0.12],
        ])
        brow_secs.append(ring)
    livery_front.append(make_loft_profile(brow_secs, close_ends=True))

    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(livery_left), mat_livery, flip_u=False), node_name="Body_Livery_Left")
    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(livery_right), mat_livery, flip_u=True), node_name="Body_Livery_Right")
    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(livery_front), mat_livery, u_const=0.02), node_name="Body_Livery_Front")
    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(livery_rear), mat_livery, u_const=0.98), node_name="Body_Livery_Rear")

    # -------------------------------------------------------------------------
    # C. SCULPTED CURVED ROOF CROWN, SPOILER, LUGGAGE RAILS & VENTS (Y = 2.86..3.25)
    # -------------------------------------------------------------------------
    roof_secs = []
    for rz in [-4.86, -4.55, -2.0, +2.0, +4.85, +5.10]:
        inset = 0.08 if abs(rz) > 4.95 else 0.0
        # 9-point cambered curved roof arch cross-section
        xs = np.linspace(-(BW - inset), +(BW - inset), 7)
        top_pts = []
        for xv in xs:
            arch = 0.16 * (1.0 - (xv / BW) ** 2)
            top_pts.append([xv, 2.88 + arch, rz])
        bot_pts = [[+(BW - inset - 0.05), 2.84, rz], [-(BW - inset - 0.05), 2.84, rz]]
        roof_secs.append(np.array(top_pts + bot_pts))
    roof_crown = make_loft_profile(roof_secs, close_ends=True)

    # Aerodynamic front roof spoiler (reaches exact Y = 3.25 m!)
    spoiler = make_chamfered_box(0.0, 3.14, -4.40, 2.08, 0.22, 0.72, bevel=0.06)
    # 2 raised roof ventilation hatches
    hatch1 = make_chamfered_box(0.0, 3.09, -1.60, 0.88, 0.11, 0.88, bevel=0.03)
    hatch2 = make_chamfered_box(0.0, 3.09, +2.10, 0.88, 0.11, 0.88, bevel=0.03)
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([roof_crown, spoiler, hatch1, hatch2]), mat_roof_white), node_name="Roof_Crown")

    # Chrome roof luggage rails along left & right roof edges (Y = 3.04..3.22)
    rail_parts = []
    for side in (-1.0, +1.0):
        rx = side * 0.96
        rail_parts.append(make_cylinder_between(np.array([rx, 3.19, -3.60]), np.array([rx, 3.19, +4.65]), 0.022, sections=10))
        rail_parts.append(make_cylinder_between(np.array([rx, 3.10, -3.60]), np.array([rx, 3.10, +4.65]), 0.016, sections=8))
        for pz in np.linspace(-3.55, +4.60, 8):
            rail_parts.append(make_cylinder_between(np.array([rx, 2.96, pz]), np.array([rx, 3.20, pz]), 0.018, sections=8))
    # Rear luggage ladder rungs & roof crossbars
    for cz in (-3.55, -1.0, +1.5, +4.60):
        rail_parts.append(make_cylinder_between(np.array([-0.96, 3.19, cz]), np.array([+0.96, 3.19, cz]), 0.018, sections=8))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(rail_parts), mat_chrome), node_name="Roof_Luggage_Rails")

    # -------------------------------------------------------------------------
    # D. FRONT GRILLE, HEADLIGHTS, INDICATORS, BULLBAR BUMPER, PLATES & REAR VENTS
    # -------------------------------------------------------------------------
    # Recessed black grille housing + wheel arch eyebrows + rubber window gaskets + parked low wipers
    black_trim = [
        make_box(0.0, 1.02, -5.11, 1.24, 0.56, 0.08),   # grille dark recess
        make_wheel_arch_trim(-BW + 0.02, -3.15),
        make_wheel_arch_trim(+BW - 0.02, -3.15),
        make_wheel_arch_trim(-BW + 0.02, +2.45),
        make_wheel_arch_trim(+BW - 0.02, +2.45),
        # Dual windshield wipers parked cleanly along bottom glass sill (out of driver sightline!)
        make_cylinder_between(np.array([-0.72, 1.69, -5.04]), np.array([-0.42, 1.76, -5.02]), 0.007, 8),
        make_cylinder_between(np.array([-0.68, 1.76, -5.02]), np.array([-0.14, 1.76, -5.02]), 0.008, 8),
        make_cylinder_between(np.array([+0.12, 1.69, -5.04]), np.array([+0.44, 1.76, -5.02]), 0.007, 8),
        make_cylinder_between(np.array([+0.18, 1.76, -5.02]), np.array([+0.78, 1.76, -5.02]), 0.008, 8),
        # Rear bumper dark rubber trim (lowered slightly so rear license plate sits cleanly above!)
        make_chamfered_box(0.0, 0.52, +5.14, BW * 2.0, 0.20, 0.12, bevel=0.03),
        # Rear license plate black mounting bezel above bumper
        make_box(0.0, 0.80, +5.162, 0.62, 0.175, 0.022),
        # Rear engine vent recess (raised cleanly above rear plate)
        make_box(0.0, 1.28, +5.13, 1.38, 0.52, 0.05),
    ]
    # Extended side mirror stalks & black housings (reaching exact X = ±1.24!)
    for side in (-1.0, +1.0):
        # Upper & lower curved tubular stalks from A-pillar
        black_trim.append(make_cylinder_between(np.array([side * 1.12, 2.54, -4.84]), np.array([side * 1.21, 2.48, -5.08]), 0.016, 8))
        black_trim.append(make_cylinder_between(np.array([side * 1.12, 2.10, -4.92]), np.array([side * 1.21, 2.16, -5.08]), 0.016, 8))
        black_trim.append(make_chamfered_box(side * 1.205, 2.32, -5.08, 0.07, 0.36, 0.11, bevel=0.015))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(black_trim), mat_black_rubber), node_name="Exterior_Black_Trim")

    # Chrome grille slats, badge, heavy front bullbar bumper, rear louvers & mirror glass
    chrome_parts = []
    for gy in np.linspace(0.79, 1.25, 6):
        chrome_parts.append(make_box(0.0, gy, -5.15, 1.16, 0.028, 0.035))
    # Ashok Leyland central grille emblem bar
    chrome_parts.append(make_chamfered_box(0.0, 1.02, -5.16, 0.24, 0.12, 0.03, bevel=0.01))
    # Heavy tubular front bullbar bumper (frontmost tip at exact Z = -5.20!)
    chrome_parts.append(make_chamfered_box(0.0, 0.56, -5.15, BW * 2.0, 0.20, 0.10, bevel=0.03))
    chrome_parts.append(make_cylinder_between(np.array([-1.06, 0.72, -5.18]), np.array([+1.06, 0.72, -5.18]), 0.022, 10))
    chrome_parts.append(make_cylinder_between(np.array([-0.68, 0.92, -5.18]), np.array([+0.68, 0.92, -5.18]), 0.020, 10))
    for bx in (-0.68, -0.34, +0.34, +0.68):
        chrome_parts.append(make_cylinder_between(np.array([bx, 0.54, -5.18]), np.array([bx, 0.92, -5.18]), 0.020, 8))
    # Rear engine ventilation louver slats (aligned with raised engine vent recess Y=1.04..1.52)
    for ry in np.linspace(1.06, 1.50, 7):
        chrome_parts.append(make_box(0.0, ry, +5.155, 1.30, 0.024, 0.025))
    # Rear chrome bumper bar (rearmost tip at exact Z = +5.20!)
    chrome_parts.append(make_cylinder_between(np.array([-1.08, 0.52, +5.18]), np.array([+1.08, 0.52, +5.18]), 0.020, 10))
    # Mirror reflective glass faces
    for side in (-1.0, +1.0):
        chrome_parts.append(make_box(side * 1.20, 2.32, -5.02, 0.05, 0.32, 0.015))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(chrome_parts), mat_chrome), node_name="Chrome_Grille_And_Bullbar")

    # Headlights (twin sculpted pods)
    hl_meshes = [
        make_chamfered_box(-0.84, 0.98, -5.14, 0.28, 0.18, 0.06, bevel=0.02),
        make_chamfered_box(+0.84, 0.98, -5.14, 0.28, 0.18, 0.06, bevel=0.02),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(hl_meshes), mat_headlight), node_name="Headlights")

    # Amber front turn signals, side repeaters, roof clearance markers & rear amber turn lenses
    amber_meshes = [
        make_chamfered_box(-1.04, 0.98, -5.11, 0.12, 0.16, 0.07, bevel=0.015),
        make_chamfered_box(+1.04, 0.98, -5.11, 0.12, 0.16, 0.07, bevel=0.015),
        # Roof clearance marker lamps
        make_chamfered_box(-0.88, 2.94, -4.96, 0.12, 0.05, 0.06, bevel=0.01),
        make_chamfered_box(+0.88, 2.94, -4.96, 0.12, 0.05, 0.06, bevel=0.01),
        make_chamfered_box(0.0, 2.97, -4.98, 0.10, 0.045, 0.05, bevel=0.01),
        # Rear amber indicators
        make_chamfered_box(-0.98, 1.18, +5.14, 0.16, 0.14, 0.05, bevel=0.015),
        make_chamfered_box(+0.98, 1.18, +5.14, 0.16, 0.14, 0.05, bevel=0.015),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(amber_meshes), mat_amber), node_name="Amber_Indicators")

    # Rear red brake/taillights & white reverse lamps
    tail_meshes = [
        make_chamfered_box(-0.98, 0.98, +5.14, 0.16, 0.22, 0.05, bevel=0.015),
        make_chamfered_box(+0.98, 0.98, +5.14, 0.16, 0.22, 0.05, bevel=0.015),
        # High-mount brake bar
        make_chamfered_box(0.0, 2.76, +5.14, 0.42, 0.06, 0.04, bevel=0.01),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(tail_meshes), mat_taillight), node_name="Rear_Taillights")

    rev_meshes = [
        make_chamfered_box(-0.98, 0.80, +5.14, 0.16, 0.10, 0.05, bevel=0.01),
        make_chamfered_box(+0.98, 0.80, +5.14, 0.16, 0.10, 0.05, bevel=0.01),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(rev_meshes), mat_reverse), node_name="Rear_Reverse_Lights")

    # Front & Rear Sri Lankan License Plates (WP ND-4821) — cleanly unclipped!
    pf = make_box(0.0, 0.56, -5.202, 0.52, 0.13, 0.012)
    scene.add_geometry(apply_front_back_uv(pf, mat_plate_f, -0.26, +0.26, 0.495, 0.625, flip_u=True), node_name="License_Plate_Front")
    pr = make_box(0.0, 0.80, +5.178, 0.58, 0.145, 0.012)
    scene.add_geometry(apply_front_back_uv(pr, mat_plate_r, -0.29, +0.29, 0.7275, 0.8725, flip_u=False), node_name="License_Plate_Rear")

    # -------------------------------------------------------------------------
    # E. RECESSED ALUMINUM WINDOW FRAMES, CLEAR LIGHT-TINT GLASS & LEFT DOORS
    # -------------------------------------------------------------------------
    alu_frames = []
    glass_panes = []

    # Raked front panoramic windshield as clean single-sheet quad (Y=1.68..2.52, cleanly below LED board!)
    glass_panes.append(make_quad(
        [-BW + 0.08, 1.68, -5.02],
        [+BW - 0.08, 1.68, -5.02],
        [+BW - 0.08, 2.52, -4.85],
        [-BW + 0.08, 2.52, -4.85],
    ))
    # Center windshield divider mullion (stops cleanly below LED destination board at Y=2.52)
    alu_frames.append(make_cylinder_between(np.array([0.0, 1.68, -5.015]), np.array([0.0, 2.52, -4.845]), 0.016, 8))
    # Horizontal aluminum transom bar separating windshield from upper LED destination board
    alu_frames.append(make_box(0.0, 2.52, -4.85, BW * 2.0 - 0.14, 0.032, 0.04))

    # Rear observation window glass (single-sheet quad) + aluminum frame
    glass_panes.append(make_quad(
        [-0.82, 1.80, +5.07],
        [+0.82, 1.80, +5.07],
        [+0.82, 2.68, +5.07],
        [-0.82, 2.68, +5.07],
    ))
    alu_frames.append(make_box(0.0, 2.68, +5.08, 1.68, 0.04, 0.04))
    alu_frames.append(make_box(0.0, 1.80, +5.08, 1.68, 0.04, 0.04))

    # Side recessed passenger windows (single-sheet quads -> zero double-pass darkening or faceted striping!)
    win_spans_right = [(-4.80, -3.82), (-3.70, -2.62), (-2.50, -1.42), (-1.30, -0.22), (-0.10, +0.98), (+1.10, +2.18), (+2.30, +3.38), (+3.50, +4.90)]
    win_spans_left = [(-3.70, -2.62), (-2.50, -1.42), (-1.30, -0.22), (-0.10, +0.52), (+1.46, +2.18), (+2.30, +3.38), (+3.50, +4.90)]

    for side, spans in [(+1.0, win_spans_right), (-1.0, win_spans_left)]:
        wx = side * (BW - 0.045)
        fx = side * (BW - 0.03)
        for z0, z1 in spans:
            zc = 0.5 * (z0 + z1)
            zl = z1 - z0
            glass_panes.append(make_quad(
                [wx, 1.74, z0],
                [wx, 1.74, z1],
                [wx, 2.70, z1],
                [wx, 2.70, z0],
            ))
            # Top/bottom aluminum sill + horizontal sliding window transom bar (skip on front-right driver cab window for clear mirror sightline)
            alu_frames.append(make_box(fx, 1.73, zc, 0.045, 0.04, zl + 0.02))
            alu_frames.append(make_box(fx, 2.71, zc, 0.045, 0.04, zl + 0.02))
            if not (side > 0.0 and z0 < -4.0):
                alu_frames.append(make_box(fx, 2.42, zc, 0.038, 0.03, zl))

    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(alu_frames), mat_alu), node_name="Window_Aluminum_Frames")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(glass_panes), mat_glass), node_name="Tinted_Windows")

    # Left-side (-X) Front & Rear Passenger Doors (separately named nodes for Godot animation!)
    for door_name, z0, z1 in [("Door_Front", -4.60, -3.84), ("Door_Rear", +0.58, +1.34)]:
        zc = 0.5 * (z0 + z1)
        zl = z1 - z0
        d_lower = make_chamfered_box(-BW + 0.03, 1.15, zc, 0.06, 1.14, zl - 0.02, bevel=0.015)
        d_frame_l = make_box(-BW + 0.03, 2.22, z0 + 0.03, 0.06, 1.02, 0.06)
        d_frame_r = make_box(-BW + 0.03, 2.22, z1 - 0.03, 0.06, 1.02, 0.06)
        d_frame_t = make_box(-BW + 0.03, 2.70, zc, 0.06, 0.06, zl)
        door_solid = trimesh.util.concatenate([d_lower, d_frame_l, d_frame_r, d_frame_t])
        scene.add_geometry(apply_side_livery_uv(door_solid, mat_livery, flip_u=False), node_name=door_name)
        # Door recessed entry steps
        step1 = make_box(-BW + 0.16, 0.58, zc, 0.24, 0.05, zl - 0.06)
        step2 = make_box(-BW + 0.34, 0.74, zc, 0.24, 0.05, zl - 0.06)
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([step1, step2]), mat_floor), node_name=f"{door_name}_Steps")

    # -------------------------------------------------------------------------
    # F. GLOWING LED DESTINATION BOARD (unobstructed in upper front brow header!)
    # -------------------------------------------------------------------------
    # Full-width dark interior header fascia so cockpit top edge looks continuous & sleek
    led_housing = make_box(0.0, 2.66, -4.83, BW * 2.0 - 0.16, 0.28, 0.10)
    scene.add_geometry(apply_solid_mat(led_housing, mat_dash), node_name="LED_Board_Housing")
    led_face = make_box(0.0, 2.65, -4.888, 1.66, 0.23, 0.012)
    scene.add_geometry(apply_front_back_uv(led_face, mat_led, -0.83, +0.83, 2.535, 2.765, flip_u=True), node_name="LED_Destination_Board")

    # -------------------------------------------------------------------------
    # G. DETAILED RIGHT-HAND DRIVE (RHD) INTERIOR
    # -------------------------------------------------------------------------
    print("[build_private_bus] Building detailed RHD cockpit, 2+2 seats, grab poles & neon strips...")

    # Interior side wall lining panels & ceiling panel
    int_walls = [
        make_box(-BW + 0.08, 1.32, 0.20, 0.03, 0.76, 9.40),
        make_box(+BW - 0.08, 1.32, 0.20, 0.03, 0.76, 9.40),
        make_box(0.0, 2.83, 0.10, BW * 2.0 - 0.20, 0.03, 9.60),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(int_walls), mat_interior_wall), node_name="Interior_Cabin_Trim")

    # RHD Sculpted Wraparound Dashboard + Full-Width Matte Cowl Deck + Dark Interior A-Pillar Trim
    dash_parts = [
        # Full-width dark matte vinyl upper dashboard cowl deck covering exterior nose top
        make_chamfered_box(0.0, 1.67, -4.76, BW * 2.0 - 0.16, 0.08, 0.44, bevel=0.02),
        # Driver right-side console body
        make_chamfered_box(+0.58, 1.28, -4.74, 0.96, 0.68, 0.44, bevel=0.05),
        # Sculpted raised instrument binnacle hood shielding the tilted gauge cluster
        make_chamfered_box(+0.72, 1.78, -4.64, 0.64, 0.10, 0.30, bevel=0.03),
        # Side binnacle cheeks
        make_box(+0.41, 1.68, -4.62, 0.04, 0.20, 0.24),
        make_box(+1.03, 1.68, -4.62, 0.04, 0.20, 0.24),
        # Front-left engine doghouse / parcel console
        make_chamfered_box(-0.38, 1.24, -4.80, 0.96, 0.56, 0.34, bevel=0.04),
        # Dark matte interior A-pillar cladding (hides raw blue fiberglass inside cockpit)
        make_cylinder_between(np.array([+BW - 0.075, 1.68, -4.98]), np.array([+BW - 0.075, 2.78, -4.78]), 0.042, 10),
        make_cylinder_between(np.array([-BW + 0.075, 1.68, -4.98]), np.array([-BW + 0.075, 2.78, -4.78]), 0.042, 10),
        # Steering column housing angled cleanly towards RHD driver
        make_cylinder_between(np.array([+0.72, 1.18, -4.62]), np.array([+0.72, 1.64, -4.40]), 0.046, 12),
        # Gearshift lever + handbrake stalk beside driver
        make_cylinder_between(np.array([+0.34, 0.94, -4.22]), np.array([+0.36, 1.48, -4.18]), 0.014, 8),
        make_cylinder_between(np.array([+1.00, 0.94, -4.12]), np.array([+1.00, 1.36, -4.16]), 0.012, 8),
    ]
    knob = trimesh.creation.icosphere(radius=0.032, subdivisions=2)
    knob.apply_translation([+0.36, 1.50, -4.18])
    dash_parts.append(knob)
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(dash_parts), mat_dash), node_name="RHD_Dashboard")

    # Dashboard console accent trim (brushed aluminum strip + AC vent louvers)
    dash_trim = [
        make_box(+0.05, 1.58, -4.54, 0.62, 0.025, 0.02),
        make_box(+0.18, 1.48, -4.54, 0.16, 0.10, 0.02),
        make_box(-0.08, 1.48, -4.54, 0.16, 0.10, 0.02),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(dash_trim), mat_alu), node_name="Dashboard_Console_Trim")

    # Backlit Gauge Cluster Panel raised & tilted -20 deg upward directly toward the RHD driver's eyes!
    gauge_local = make_box(0.0, 0.0, 0.0, 0.54, 0.24, 0.015)
    gauge_local = apply_front_back_uv(gauge_local, mat_gauges, -0.27, +0.27, -0.12, +0.12, flip_u=False)
    gauge_xf = trimesh.transformations.translation_matrix([+0.72, 1.66, -4.54]) @ trimesh.transformations.rotation_matrix(math.radians(-20.0), [1, 0, 0])
    scene.add_geometry(gauge_local, node_name="Dashboard_Gauge_Cluster", transform=gauge_xf)

    # Tilted Heavy Bus 3-Spoke Steering Wheel (named 'SteeringWheel', local origin at hub center!)
    # Spokes at 270° (bottom), 195° (lower-left), 345° (lower-right) -> wide-open top arc for clear gauge visibility!
    wheel_ring = trimesh.creation.torus(major_radius=0.220, minor_radius=0.021, major_sections=36, minor_sections=16)
    wheel_hub = trimesh.creation.cylinder(radius=0.064, height=0.055, sections=20)
    horn_pad = trimesh.creation.cylinder(radius=0.050, height=0.018, sections=20)
    horn_pad.apply_translation([0.0, 0.0, 0.028])
    spokes = []
    for ang_deg in (270.0, 195.0, 345.0):
        rad = math.radians(ang_deg)
        spokes.append(make_cylinder_between(np.array([0.0, 0.0, 0.0]), np.array([0.212 * math.cos(rad), 0.212 * math.sin(rad), 0.0]), 0.016, 10))
    sw_mesh = trimesh.util.concatenate([wheel_ring, wheel_hub, horn_pad] + spokes)
    # Tilt steering wheel cleanly (-32 deg) so driver sees full speedometer/tachometer through the top arc
    sw_xf = trimesh.transformations.translation_matrix([+0.72, 1.65, -4.38]) @ trimesh.transformations.rotation_matrix(math.radians(-32.0), [1, 0, 0])
    scene.add_geometry(apply_solid_mat(sw_mesh, mat_black_rubber), node_name="SteeringWheel", transform=sw_xf)
    # Subtle chrome emblem ring on steering wheel center cap
    sw_emblem = trimesh.creation.torus(major_radius=0.032, minor_radius=0.004, major_sections=20, minor_sections=8)
    sw_emblem.apply_translation([0.0, 0.0, 0.039])
    scene.add_geometry(apply_solid_mat(sw_emblem, mat_chrome), node_name="SteeringWheel_Emblem", parent_node_name="SteeringWheel")

    # Sculpted Driver Seat (+X) & 2+2 Passenger Seat Rows
    seat_fabric_parts: list[trimesh.Trimesh] = []
    seat_frame_parts: list[trimesh.Trimesh] = []

    def add_seat(cx: float, cz: float, width: float = 0.40) -> None:
        # Cushioned base + sculpted reclined backrest + headrest bolster
        seat_fabric_parts.append(make_chamfered_box(cx, 1.38, cz, width, 0.11, 0.44, bevel=0.025))
        back = make_chamfered_box(0.0, 0.0, 0.0, width, 0.64, 0.10, bevel=0.025)
        back.apply_transform(trimesh.transformations.rotation_matrix(math.radians(-10.0), [1, 0, 0]))
        back.apply_translation([cx, 1.72, cz + 0.21])
        seat_fabric_parts.append(back)
        seat_fabric_parts.append(make_chamfered_box(cx, 2.08, cz + 0.25, width * 0.78, 0.14, 0.10, bevel=0.025))
        # Steel legs & side armrests
        seat_frame_parts.append(make_cylinder_between(np.array([cx - width * 0.36, 0.94, cz - 0.14]), np.array([cx - width * 0.36, 1.34, cz - 0.14]), 0.016, 6))
        seat_frame_parts.append(make_cylinder_between(np.array([cx + width * 0.36, 0.94, cz + 0.14]), np.array([cx + width * 0.36, 1.34, cz + 0.14]), 0.016, 6))

    # Driver seat (RHD +X)
    add_seat(+0.72, -3.96, width=0.48)

    # Right side (+X): 8 rows of 2 seats (2+2 layout)
    right_row_zs = [-2.90, -1.96, -1.02, -0.08, +0.86, +1.80, +2.74, +3.68]
    for rz in right_row_zs:
        add_seat(+0.86, rz, width=0.40)
        add_seat(+0.42, rz, width=0.40)

    # Left side (-X): 6 rows of 2 seats (leaving front & rear door stairwells open)
    left_row_zs = [-2.90, -1.96, -1.02, -0.08, +2.10, +3.04, +3.98]
    for rz in left_row_zs:
        add_seat(-0.86, rz, width=0.40)
        add_seat(-0.42, rz, width=0.40)

    # Rearmost 5-across bench seat at Z = +4.64
    for bx in (-0.84, -0.42, 0.0, +0.42, +0.84):
        add_seat(bx, +4.58, width=0.39)

    seats_mesh = trimesh.util.concatenate(seat_fabric_parts)
    # Planar box/tile UV for colorful seat fabric
    sv = seats_mesh.vertices
    suv = np.stack([(sv[:, 0] + sv[:, 2]) * 1.4, sv[:, 1] * 1.4], axis=-1).astype(np.float32)
    seats_mesh.visual = TextureVisuals(uv=suv, material=mat_seat)
    scene.add_geometry(seats_mesh, node_name="Passenger_And_Driver_Seats")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(seat_frame_parts), mat_chassis), node_name="Seat_Frames")

    # Chrome vertical stanchion grab poles & overhead aisle handrails
    grab_poles = []
    for side in (-1.0, +1.0):
        px = side * 0.24
        # Full-length overhead horizontal handrail bar
        grab_poles.append(make_cylinder_between(np.array([px, 2.62, -3.55]), np.array([px, 2.62, +4.25]), 0.018, 8))
        # Vertical floor-to-ceiling stanchions
        for pz in (-3.50, -1.45, +0.45, +2.45, +4.20):
            grab_poles.append(make_cylinder_between(np.array([px, 0.94, pz]), np.array([px, 2.82, pz]), 0.018, 8))
        # Hanging grab straps along overhead rails
        for sz in np.linspace(-3.0, +3.6, 10):
            grab_poles.append(make_cylinder_between(np.array([px, 2.62, sz]), np.array([px, 2.38, sz]), 0.009, 6))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(grab_poles), mat_chrome), node_name="Chrome_Grab_Poles")

    # Signature Sri Lankan Private Bus Glowing Cyan & Magenta Neon Ceiling Strips!
    neon_cyan = trimesh.util.concatenate([
        make_cylinder_between(np.array([-0.96, 2.79, -4.45]), np.array([-0.96, 2.79, +4.75]), 0.020, 8),
        make_cylinder_between(np.array([+0.96, 2.79, -4.45]), np.array([+0.96, 2.79, +4.75]), 0.020, 8),
    ])
    neon_magenta = trimesh.util.concatenate([
        make_cylinder_between(np.array([-0.48, 2.81, -4.35]), np.array([-0.48, 2.81, +4.65]), 0.018, 8),
        make_cylinder_between(np.array([+0.48, 2.81, -4.35]), np.array([+0.48, 2.81, +4.65]), 0.018, 8),
    ])
    scene.add_geometry(apply_solid_mat(neon_cyan, mat_neon_cyan), node_name="Neon_Strip_Cyan")
    scene.add_geometry(apply_solid_mat(neon_magenta, mat_neon_magenta), node_name="Neon_Strip_Magenta")

    # -------------------------------------------------------------------------
    # H. 6 PROPER CYLINDRICAL WHEELS (DUAL REAR TIRES) UNDER 4 REQUIRED NODES
    # -------------------------------------------------------------------------
    print("[build_private_bus] Building 6 cylindrical wheels (Wheel_FL, Wheel_FR, Wheel_RL, Wheel_RR)...")
    wheel_configs = [
        ("Wheel_FL", (-1.01, 0.50, -3.15), False, -1.0),
        ("Wheel_FR", (+1.01, 0.50, -3.15), False, +1.0),
        ("Wheel_RL", (-0.88, 0.50, +2.45), True,  -1.0),
        ("Wheel_RR", (+0.88, 0.50, +2.45), True,  +1.0),
    ]
    for w_name, (wx, wy, wz), is_dual, outer_sign in wheel_configs:
        parts = make_sculpted_tire_and_rim(
            mat_tire, mat_rim, mat_hub, mat_brake_drum, mat_chrome,
            radius=0.50, width=0.30, dual=is_dual, outer_sign=outer_sign,
        )
        # Create parent node transform at exact wheel hub center (wx, wy, wz)
        xf = trimesh.transformations.translation_matrix([wx, wy, wz])
        # Attach main tire mesh directly under the exact required node name (Wheel_FL etc.)
        # and rim/drum/hub/lugs as children so rotating Wheel_FL in Godot spins the entire wheel assembly!
        tire_mesh, _ = parts[0]
        scene.add_geometry(tire_mesh, node_name=w_name, geom_name=f"{w_name}_Tire", transform=xf)
        for sub_mesh, suffix in parts[1:]:
            scene.add_geometry(sub_mesh, node_name=f"{w_name}_{suffix}", geom_name=f"{w_name}_{suffix}", parent_node_name=w_name)

    # Export GLB
    print(f"[build_private_bus] Exporting {MODEL_PATH} ...")
    scene.export(str(MODEL_PATH), file_type="glb")

    # Post-verify/patch GLB materials with pygltflib to guarantee emissiveFactor & alphaMode
    gltf = pygltflib.GLTF2().load(str(MODEL_PATH))
    for mat in gltf.materials:
        if mat.name == "TintedGlass":
            mat.alphaMode = "BLEND"
            mat.doubleSided = True
        elif mat.name in ("LEDDestinationBoard", "NeonCyan", "NeonMagenta", "HeadlightEmissive", "AmberLamp", "RedTaillight"):
            if not mat.emissiveFactor or mat.emissiveFactor == [0.0, 0.0, 0.0]:
                if mat.name == "LEDDestinationBoard":
                    mat.emissiveFactor = [1.0, 1.0, 1.0]
                elif mat.name == "NeonCyan":
                    mat.emissiveFactor = [0.0, 0.92, 1.0]
                elif mat.name == "NeonMagenta":
                    mat.emissiveFactor = [1.0, 0.16, 0.62]
                elif mat.name == "HeadlightEmissive":
                    mat.emissiveFactor = [0.95, 0.90, 0.72]
                elif mat.name == "AmberLamp":
                    mat.emissiveFactor = [0.85, 0.45, 0.04]
                elif mat.name == "RedTaillight":
                    mat.emissiveFactor = [0.85, 0.08, 0.06]
    gltf.save(str(MODEL_PATH))
    print("[build_private_bus] Done! Exported Ashok Leyland Viking private bus GLB + 6 textures.")


if __name__ == "__main__":
    build_bus()
