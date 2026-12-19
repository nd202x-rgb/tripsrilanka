#!/usr/bin/env python3
"""Procedural 3D Vehicle & Texture Generator: Iconic Red SLTB / CTB Bus.

Generates:
    assets/textures/vehicles/sltb_bus/
        sltb_livery_albedo.png
        sltb_destination_board.png
        sltb_license_plate_front.png
        sltb_license_plate_rear.png
        sltb_dashboard_gauges.png
        sltb_seat_vinyl.png
    assets/models/vehicles/sltb_red_bus.glb

Exact Coordinate System & Proportions:
    - Length: 10.00 m (Z from -5.00 front bumper to +5.00 rear bumper)
    - Width:  2.44 m  (X from -1.22 to +1.22 including side mirrors)
    - Height: 3.15 m  (Y from 0.00 tire contact patch to 3.15 roof vent crown)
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
TEX_DIR = REPO_ROOT / "assets" / "textures" / "vehicles" / "sltb_bus"
MODEL_PATH = REPO_ROOT / "assets" / "models" / "vehicles" / "sltb_red_bus.glb"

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
# 1. PROCEDURAL SLTB / CTB BUS TEXTURES
# =============================================================================


def generate_sltb_livery_texture() -> Image.Image:
    """2048x1024 iconic Sri Lanka Transport Board crimson red livery with yellow/white belt stripes."""
    w, h = 2048, 1024
    # Deep SLTB crimson red (#B81D24) with subtle vertical shading & metallic/weathered patina
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    r = 178.0 + 18.0 * (1.0 - y) - 10.0 * (y ** 2) + 4.0 * np.sin(x * math.pi)
    g = 24.0 + 10.0 * (1.0 - y) + 0.0 * x
    b = 30.0 + 12.0 * (1.0 - y) + 0.0 * x
    base = np.stack([r, g, b], axis=-1)

    rng = np.random.default_rng(240)
    grain = rng.normal(0.0, 2.8, (h, w, 1)).astype(np.float32)
    base = np.clip(base + grain, 0, 255).astype(np.uint8)

    img = Image.fromarray(base, mode="RGB")
    draw = ImageDraw.Draw(img)

    # Upper cream/off-white roof header band (y = 0..172)
    draw.rectangle([0, 0, w, 155], fill=(240, 236, 226))
    draw.rectangle([0, 155, w, 174], fill=(242, 194, 48))  # golden-yellow trim
    draw.rectangle([0, 174, w, 186], fill=(138, 18, 24))   # dark crimson accent

    # Crisp SLTB horizontal belt stripes below window sill (y = 518..610)
    draw.rectangle([0, 514, w, 524], fill=(120, 16, 20))   # shadow pinstripe
    draw.rectangle([0, 524, w, 558], fill=(245, 245, 240)) # crisp off-white stripe
    draw.rectangle([0, 558, w, 566], fill=(184, 29, 36))   # thin crimson divider
    draw.rectangle([0, 566, w, 616], fill=(242, 194, 48))  # iconic golden-yellow belt stripe
    draw.rectangle([0, 616, w, 626], fill=(120, 16, 20))   # lower shadow edge

    # Lower secondary thin gold pinstripe near skirt
    draw.rectangle([0, 862, w, 878], fill=(242, 194, 48))

    # Rugged charcoal-maroon lower rocker skirt (y = 890..h)
    draw.rectangle([0, 890, w, h], fill=(56, 26, 28))
    draw.rectangle([0, 886, w, 894], fill=(32, 28, 30))

    # Realistic riveted body panel seams
    for sx in range(256, w, 256):
        draw.line([sx, 500, sx, 980], fill=(112, 18, 22), width=2)
        draw.line([sx + 2, 500, sx + 2, 980], fill=(210, 52, 58), width=1)
        for ry in range(528, 880, 28):
            draw.ellipse([sx - 5, ry - 2, sx - 1, ry + 2], fill=(135, 22, 26))
            draw.ellipse([sx + 4, ry - 2, sx + 8, ry + 2], fill=(135, 22, 26))

    # Authentic SLTB / CTB Crest Medallion & Depot Markings on flanks
    f_title = load_font(FONT_SANS_BOLD, 56)
    f_sub = load_font(FONT_SANS_BOLD, 34)
    f_si = load_font(FONT_INDIC_BOLD, 34)
    f_crest = load_font(FONT_SANS_BOLD, 32)
    f_num = load_font(FONT_SANS_BOLD, 64)

    # Central SLTB flank branding
    draw_centered_text(draw, 1024, 688, "SLTB  •  COLOMBO DEPOT", f_title, (245, 245, 240), 3, (96, 12, 16))
    draw_centered_text(draw, 1024, 756, "ශ්‍රී ලංකා ගමනාගමන මණ්ඩලය  •  කොළඹ ඩිපෝව", f_si, (242, 194, 48), 2, (96, 12, 16))
    draw_centered_text(draw, 1024, 816, "SRI LANKA TRANSPORT BOARD  •  STATE SERVICE", f_sub, (245, 232, 210), 2, (90, 12, 16))

    # Iconic golden/crimson SLTB circular crest medallions near front & rear
    for bx in (380, 1668):
        draw.ellipse([bx - 82, 650, bx + 82, 814], fill=(242, 194, 48), outline=(245, 245, 240), width=6)
        draw.ellipse([bx - 66, 666, bx + 66, 798], fill=(154, 18, 24), outline=(242, 194, 48), width=4)
        draw_centered_text(draw, bx, 712, "SLTB", f_crest, (245, 245, 240))
        draw_centered_text(draw, bx, 756, "CTB", load_font(FONT_SANS_BOLD, 24), (242, 194, 48))

    # Route 240 depot stencil near front door & rear corner
    for rx in (190, 1860):
        draw.rounded_rectangle([rx - 78, 682, rx + 78, 774], radius=12, fill=(32, 16, 18), outline=(242, 194, 48), width=4)
        draw_centered_text(draw, rx, 728, "240", f_num, (242, 194, 48))

    img.save(TEX_DIR / "sltb_livery_albedo.png", format="PNG", optimize=True)
    return img


def generate_destination_board_texture() -> Image.Image:
    """1024x256 classic backlit SLTB destination board: 240 COLOMBO - NEGOMBO | SLTB."""
    w, h = 1024, 256
    img = Image.new("RGB", (w, h), (16, 10, 12))
    draw = ImageDraw.Draw(img)

    # Outer dark steel bezel + crimson trim
    draw.rectangle([4, 4, w - 4, h - 4], outline=(168, 26, 32), width=8)
    draw.rectangle([14, 14, w - 14, h - 14], outline=(242, 194, 48), width=3)

    # Left yellow route number box: 240
    draw.rounded_rectangle([24, 24, 242, h - 24], radius=10, fill=(242, 194, 48), outline=(245, 245, 240), width=4)
    draw_centered_text(draw, 133, h // 2 - 4, "240", load_font(FONT_SANS_BOLD, 96), (22, 12, 14))

    # Main English & Sinhala route lettering
    draw_centered_text(draw, 626, 84, "COLOMBO - NEGOMBO  |  SLTB", load_font(FONT_SANS_BOLD, 40), (255, 246, 210), 2, (120, 18, 22))
    draw_centered_text(draw, 626, 178, "කොළඹ - මීගමුව  |  ශ්‍රී ලංගම", load_font(FONT_INDIC_BOLD, 40), (255, 206, 62))

    # Subtle fluorescent backlight vignette
    arr = np.asarray(img, dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    vig = 0.88 + 0.12 * np.sin((xx / w) * math.pi) * np.sin((yy / h) * math.pi)
    arr = np.clip(arr * vig[:, :, None], 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB")

    img.save(TEX_DIR / "sltb_destination_board.png", format="PNG", optimize=True)
    return img


def generate_license_plate_texture(rear: bool) -> Image.Image:
    """512x128 authentic Sri Lankan Western Province license plate: WP NA-3104."""
    w, h = 512, 128
    bg = (244, 196, 26) if rear else (246, 248, 250)
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle([4, 4, w - 4, h - 4], radius=12, fill=bg, outline=(18, 20, 24), width=6)
    draw.rectangle([14, 14, 92, h - 14], fill=(154, 24, 42))
    draw_centered_text(draw, 53, 44, "WP", load_font(FONT_SANS_BOLD, 34), (255, 224, 68))
    draw_centered_text(draw, 53, 86, "SL", load_font(FONT_SANS_BOLD, 24), (255, 255, 255))
    draw_centered_text(draw, 298, h // 2, "NA-3104", load_font(FONT_SANS_BOLD, 74), (16, 18, 22))

    fname = "sltb_license_plate_rear.png" if rear else "sltb_license_plate_front.png"
    img.save(TEX_DIR / fname, format="PNG", optimize=True)
    return img


def generate_dashboard_gauges_texture() -> Image.Image:
    """1024x512 classic rugged SLTB analog instrument cluster (amber-backlit)."""
    w, h = 1024, 512
    img = Image.new("RGB", (w, h), (22, 20, 20))
    draw = ImageDraw.Draw(img)

    # Painted dark hammered-steel SLTB dash plate
    draw.rounded_rectangle([14, 14, w - 14, h - 14], radius=20, fill=(30, 28, 28), outline=(92, 86, 82), width=6)

    def draw_dial(cx: int, cy: int, radius: int, title: str, unit: str, max_val: int, ticks: int, needle_frac: float, red_start: float = 0.8) -> None:
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=(14, 14, 12), outline=(168, 162, 152), width=6)
        draw.ellipse([cx - radius + 8, cy - radius + 8, cx + radius - 8, cy + radius - 8], outline=(232, 168, 48), width=2)
        start_deg = 135.0
        span_deg = 270.0
        for i in range(ticks + 1):
            frac = i / ticks
            ang = math.radians(start_deg + frac * span_deg)
            c = (238, 54, 42) if frac >= red_start else (246, 232, 192)
            r0 = radius - 26
            r1 = radius - 10
            draw.line([cx + r0 * math.cos(ang), cy + r0 * math.sin(ang), cx + r1 * math.cos(ang), cy + r1 * math.sin(ang)], fill=c, width=4)
            if radius >= 105 and i % 2 == 0:
                rl = radius - 46
                val = int(round(frac * max_val))
                draw_centered_text(draw, int(cx + rl * math.cos(ang)), int(cy + rl * math.sin(ang)), str(val), load_font(FONT_MONO_BOLD, 18), c)
        draw_centered_text(draw, cx, cy + radius // 3, title, load_font(FONT_SANS_BOLD, 17 if radius >= 105 else 13), (242, 194, 72))
        draw_centered_text(draw, cx, cy + radius // 2 + 6, unit, load_font(FONT_SANS, 13), (218, 206, 182))
        n_ang = math.radians(start_deg + needle_frac * span_deg)
        draw.line([cx, cy, cx + (radius - 26) * math.cos(n_ang), cy + (radius - 26) * math.sin(n_ang)], fill=(255, 86, 36), width=5)
        draw.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], fill=(182, 176, 168), outline=(36, 34, 34), width=2)

    # Speedometer (0-100 km/h) & Tachometer (0-26 x100 RPM)
    draw_dial(245, 224, 146, "SPEED", "km/h", 100, 10, 0.30, red_start=0.80)
    draw_dial(779, 224, 146, "RPM x100", "SLTB DIESEL", 26, 13, 0.36, red_start=0.82)

    # Dual Air-Brake Pressure gauges + Temp + Fuel
    draw_dial(462, 138, 72, "AIR F", "PSI", 120, 6, 0.85, red_start=0.95)
    draw_dial(562, 138, 72, "AIR R", "PSI", 120, 6, 0.84, red_start=0.95)
    draw_dial(462, 326, 66, "TEMP", "°C", 120, 6, 0.56, red_start=0.82)
    draw_dial(562, 326, 66, "FUEL", "DIESEL", 100, 5, 0.72, red_start=1.10)

    # Bottom warning lamps
    icons = [
        ("◄", (64, 214, 92)),
        ("BEAM", (92, 176, 255)),
        ("AIR OK", (64, 214, 92)),
        ("OIL", (245, 186, 42)),
        ("PARK", (236, 56, 48)),
        ("►", (64, 214, 92)),
    ]
    for idx, (label, col) in enumerate(icons):
        ix = 136 + idx * 150
        draw.rounded_rectangle([ix - 54, 434, ix + 54, 478], radius=8, fill=(18, 16, 16), outline=col, width=3)
        draw_centered_text(draw, ix, 456, label, load_font(FONT_SANS_BOLD, 19), col)

    img.save(TEX_DIR / "sltb_dashboard_gauges.png", format="PNG", optimize=True)
    return img


def generate_seat_vinyl_texture() -> Image.Image:
    """512x512 classic SLTB brown/maroon stitched vinyl upholstery."""
    size = 512
    # Deep maroon-brown vinyl base
    img = Image.new("RGB", (size, size), (108, 38, 32))
    draw = ImageDraw.Draw(img)

    # Classic stitched vertical rib channels with subtle piping
    for x in range(0, size, 64):
        draw.rectangle([x, 0, x + 6, size], fill=(76, 24, 20))
        draw.rectangle([x + 6, 0, x + 10, size], fill=(134, 52, 42))
        for y in range(8, size, 16):
            draw.line([x + 3, y, x + 3, y + 8], fill=(188, 146, 98), width=2)

    # Subtle horizontal seam across middle
    draw.rectangle([0, 252, size, 260], fill=(70, 22, 18))
    for x in range(8, size, 16):
        draw.line([x, 256, x + 8, 256], fill=(188, 146, 98), width=2)

    # Leatherette vinyl pebble grain
    rng = np.random.default_rng(244)
    arr = np.asarray(img, dtype=np.float32)
    arr = np.clip(arr + rng.normal(0.0, 5.5, (size, size, 1)), 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB")
    img.save(TEX_DIR / "sltb_seat_vinyl.png", format="PNG", optimize=True)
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
    z_min: float = -4.96,
    z_max: float = 4.96,
    y_min: float = 0.48,
    y_max: float = 3.00,
    flip_u: bool = False,
    u_const: float | None = None,
) -> trimesh.Trimesh:
    verts = mesh.vertices
    if u_const is not None:
        u = np.full(len(verts), float(u_const), dtype=np.float32)
    else:
        u = np.clip((verts[:, 2] - z_min) / (z_max - z_min), 0.0, 1.0)
        if flip_u:
            u = 1.0 - u
    v = np.clip((verts[:, 1] - y_min) / (y_max - y_min), 0.0, 1.0)
    uv = np.stack([u, v], axis=-1).astype(np.float32)
    mesh.visual = TextureVisuals(uv=uv, material=mat)
    return mesh


def apply_front_back_uv(
    mesh: trimesh.Trimesh,
    mat: PBRMaterial,
    x_min: float,
    x_max: float,
    y_min: float,
    y_max: float,
    flip_u: bool = False,
) -> trimesh.Trimesh:
    verts = mesh.vertices
    u = np.clip((verts[:, 0] - x_min) / max(x_max - x_min, 1e-6), 0.0, 1.0)
    if flip_u:
        u = 1.0 - u
    v = np.clip((verts[:, 1] - y_min) / max(y_max - y_min, 1e-6), 0.0, 1.0)
    uv = np.stack([u, v], axis=-1).astype(np.float32)
    mesh.visual = TextureVisuals(uv=uv, material=mat)
    return mesh


def make_quad(p0: list[float], p1: list[float], p2: list[float], p3: list[float]) -> trimesh.Trimesh:
    verts = np.array([p0, p1, p2, p3], dtype=np.float64)
    faces = np.array([[0, 1, 2], [0, 2, 3]], dtype=np.int64)
    return trimesh.Trimesh(vertices=verts, faces=faces, process=False)


def make_box(cx: float, cy: float, cz: float, sx: float, sy: float, sz: float) -> trimesh.Trimesh:
    m = trimesh.creation.box(extents=[sx, sy, sz])
    m.apply_translation([cx, cy, cz])
    return m


def make_chamfered_box(cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, bevel: float = 0.04) -> trimesh.Trimesh:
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
        c0 = verts[:n_ring].mean(axis=0)
        idx0 = len(verts)
        verts = np.vstack([verts, c0])
        for i in range(n_ring):
            j = (i + 1) % n_ring
            faces.append([idx0, j, i])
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
    radius: float = 0.48,
    width: float = 0.28,
    dual: bool = False,
    outer_sign: float = -1.0,
) -> list[tuple[trimesh.Trimesh, str]]:
    """Build a sculpted cylindrical heavy SLTB bus wheel assembly centered at local (0,0,0)."""
    parts: list[tuple[trimesh.Trimesh, str]] = []
    offsets = [outer_sign * 0.135, -outer_sign * 0.135] if dual else [0.0]
    w_each = 0.235 if dual else width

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
        r_in = 0.265
        r_shoulder = radius - 0.020
        r_out = radius
        hw = w_each * 0.5
        prof = [
            (x_off - hw * 0.90, r_in),
            (x_off - hw * 1.02, r_in + 0.052),
            (x_off - hw * 1.02, r_shoulder),
            (x_off - hw * 0.86, r_out),
            (x_off + hw * 0.86, r_out),
            (x_off + hw * 1.02, r_shoulder),
            (x_off + hw * 1.02, r_in + 0.052),
            (x_off + hw * 0.90, r_in),
        ]
        return apply_solid_mat(build_revolved_x(prof, n_ang=36), tire_mat)

    tires = [build_single_tire(xo) for xo in offsets]
    parts.append((trimesh.util.concatenate(tires), "tire"))

    # Deep-dish steel rim
    outer_face_x = outer_sign * (0.242 if dual else w_each * 0.44)
    inner_face_x = -outer_sign * (0.232 if dual else w_each * 0.38)
    dish_x = outer_face_x - outer_sign * (0.110 if dual else 0.070)
    rim_prof = [
        (outer_face_x, 0.280),
        (outer_face_x, 0.254),
        (dish_x, 0.220),
        (dish_x, 0.105),
        (dish_x - outer_sign * 0.022, 0.105),
        (dish_x - outer_sign * 0.022, 0.240),
        (inner_face_x, 0.248),
        (inner_face_x, 0.275),
    ]
    parts.append((apply_solid_mat(build_revolved_x(rim_prof, n_ang=32), rim_mat), "rim"))

    # Cast-iron brake drum + vent holes
    drum_w = 0.20 if dual else 0.13
    drum = trimesh.creation.cylinder(radius=0.215, height=drum_w, sections=24)
    drum.apply_transform(trimesh.transformations.rotation_matrix(math.pi * 0.5, [0, 1, 0]))
    drum.apply_translation([dish_x - outer_sign * (drum_w * 0.5 + 0.015), 0.0, 0.0])
    drum_parts = [drum]
    for k in range(8):
        ang = k * (2.0 * math.pi / 8.0)
        vent = trimesh.creation.cylinder(radius=0.022, height=0.015, sections=10)
        vent.apply_transform(trimesh.transformations.rotation_matrix(math.pi * 0.5, [0, 1, 0]))
        vent.apply_translation([dish_x + outer_sign * 0.004, 0.205 * math.cos(ang), 0.205 * math.sin(ang)])
        drum_parts.append(vent)
    parts.append((apply_solid_mat(trimesh.util.concatenate(drum_parts), drum_mat), "drum"))

    # SLTB crimson-painted central axle hub cap
    hub_base = trimesh.creation.cylinder(radius=0.112, height=0.070, sections=20)
    hub_base.apply_transform(trimesh.transformations.rotation_matrix(math.pi * 0.5, [0, 1, 0]))
    hub_base.apply_translation([dish_x + outer_sign * 0.030, 0.0, 0.0])
    hub_cap = trimesh.creation.cylinder(radius=0.068, height=0.050, sections=18)
    hub_cap.apply_transform(trimesh.transformations.rotation_matrix(math.pi * 0.5, [0, 1, 0]))
    hub_cap.apply_translation([dish_x + outer_sign * 0.068, 0.0, 0.0])
    parts.append((apply_solid_mat(trimesh.util.concatenate([hub_base, hub_cap]), hub_mat), "hub"))

    # 10 lug nuts
    lug_meshes = []
    for k in range(10):
        ang = k * (2.0 * math.pi / 10.0)
        lug = trimesh.creation.cylinder(radius=0.016, height=0.044, sections=6)
        lug.apply_transform(trimesh.transformations.rotation_matrix(math.pi * 0.5, [0, 1, 0]))
        lug.apply_translation([dish_x + outer_sign * 0.020, 0.154 * math.cos(ang), 0.154 * math.sin(ang)])
        lug_meshes.append(lug)
    parts.append((apply_solid_mat(trimesh.util.concatenate(lug_meshes), chrome_mat), "lugs"))
    return parts


def make_wheel_arch_trim(x_side: float, z_center: float, radius: float = 0.545, width: float = 0.058) -> trimesh.Trimesh:
    n_seg = 18
    angles = np.linspace(0.0, math.pi, n_seg)
    r_in = radius
    r_out = radius + 0.058
    sections = []
    for ang in angles:
        cz = z_center + math.cos(ang) * r_in
        cy = 0.50 + math.sin(ang) * r_in
        cz2 = z_center + math.cos(ang) * r_out
        cy2 = 0.50 + math.sin(ang) * r_out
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
# 3. ASSEMBLE THE RED SLTB / CTB BUS
# =============================================================================


def build_sltb_bus() -> None:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)

    print("[build_sltb_bus] Generating authentic SLTB / CTB PBR textures...")
    livery_img = generate_sltb_livery_texture()
    dest_img = generate_destination_board_texture()
    gauges_img = generate_dashboard_gauges_texture()
    seat_img = generate_seat_vinyl_texture()
    plate_front_img = generate_license_plate_texture(rear=False)
    plate_rear_img = generate_license_plate_texture(rear=True)

    # Materials
    mat_livery = make_pbr_mat("SLTBLivery", image=livery_img, metallic=0.28, roughness=0.30)
    mat_roof_cream = make_pbr_mat("SLTBRoofCream", rgba=(236, 232, 222, 255), metallic=0.10, roughness=0.38)
    mat_chrome = make_pbr_mat("Chrome", rgba=(224, 230, 236, 255), metallic=0.90, roughness=0.16)
    mat_alu = make_pbr_mat("BrushedAluminum", rgba=(186, 192, 198, 255), metallic=0.75, roughness=0.34)
    mat_black_steel = make_pbr_mat("BlackSteelBumper", rgba=(30, 32, 36, 255), metallic=0.45, roughness=0.58)
    mat_black_rubber = make_pbr_mat("BlackRubber", rgba=(24, 26, 30, 255), metallic=0.04, roughness=0.86)
    mat_chassis = make_pbr_mat("ChassisDark", rgba=(32, 34, 38, 255), metallic=0.38, roughness=0.74)
    mat_glass = make_pbr_mat("TintedGlass", rgba=(178, 212, 220, 46), metallic=0.06, roughness=0.07, alpha_mode="BLEND", double_sided=True)
    mat_headlight = make_pbr_mat("HeadlightEmissive", rgba=(255, 246, 212, 255), metallic=0.10, roughness=0.12, emissive_factor=[0.95, 0.88, 0.68])
    mat_amber = make_pbr_mat("AmberLamp", rgba=(255, 166, 18, 255), metallic=0.10, roughness=0.22, emissive_factor=[0.85, 0.45, 0.04])
    mat_taillight = make_pbr_mat("RedTaillight", rgba=(228, 26, 30, 255), metallic=0.10, roughness=0.20, emissive_factor=[0.85, 0.08, 0.06])
    mat_reverse = make_pbr_mat("WhiteReverse", rgba=(240, 244, 250, 255), metallic=0.10, roughness=0.20)
    mat_dest = make_pbr_mat("SLTBDestinationBoard", image=dest_img, emissive_image=dest_img, emissive_factor=[0.85, 0.85, 0.85], metallic=0.0, roughness=0.28)
    mat_gauges = make_pbr_mat("SLTBDashboardGauges", image=gauges_img, emissive_image=gauges_img, emissive_factor=[0.80, 0.78, 0.72], metallic=0.05, roughness=0.30)
    mat_seat = make_pbr_mat("SLTBSeatVinyl", image=seat_img, metallic=0.04, roughness=0.58)
    mat_plate_f = make_pbr_mat("LicensePlateFront", image=plate_front_img, metallic=0.15, roughness=0.35)
    mat_plate_r = make_pbr_mat("LicensePlateRear", image=plate_rear_img, metallic=0.15, roughness=0.35)
    mat_dash = make_pbr_mat("DashboardSteel", rgba=(38, 36, 38, 255), metallic=0.22, roughness=0.62)
    mat_interior_wall = make_pbr_mat("InteriorCream", rgba=(228, 224, 212, 255), metallic=0.04, roughness=0.62)
    mat_floor = make_pbr_mat("CabinFloorRubber", rgba=(42, 44, 48, 255), metallic=0.05, roughness=0.88)
    mat_dome_light = make_pbr_mat("WarmDomeLight", rgba=(255, 240, 204, 255), metallic=0.0, roughness=0.25, emissive_factor=[0.90, 0.82, 0.62])
    mat_tire = make_pbr_mat("TireRubber", rgba=(26, 28, 32, 255), metallic=0.04, roughness=0.86)
    mat_rim = make_pbr_mat("WheelRimSilver", rgba=(198, 204, 212, 255), metallic=0.82, roughness=0.28)
    mat_hub = make_pbr_mat("WheelHubCrimson", rgba=(168, 24, 30, 255), metallic=0.55, roughness=0.34)
    mat_brake_drum = make_pbr_mat("BrakeDrumIron", rgba=(44, 46, 52, 255), metallic=0.55, roughness=0.68)

    scene = trimesh.Scene()

    print("[build_sltb_bus] Sculpting 10.0m x 2.44m x 3.15m Red SLTB Bus body shell...")
    # Main sculpted body half-width = 1.13m (total body 2.26m; wing mirrors reach ±1.22m => 2.44m exact!)
    BW = 1.13

    # -------------------------------------------------------------------------
    # A. CHASSIS UNDERFRAME & FLOOR DECK (Y = 0.56 .. 0.90)
    # -------------------------------------------------------------------------
    chassis_parts = [
        make_box(-0.45, 0.66, 0.0, 0.14, 0.22, 9.20),
        make_box(+0.45, 0.66, 0.0, 0.14, 0.22, 9.20),
        make_box(0.0, 0.66, -3.02, 1.38, 0.18, 0.24),
        make_box(0.0, 0.66, +2.35, 1.34, 0.20, 0.28),
        make_box(+0.60, 0.60, -0.50, 0.40, 0.32, 1.30),  # diesel tank
        # Inner wheel-well housings
        make_box(-0.86, 0.86, -3.02, 0.44, 0.50, 1.14),
        make_box(+0.86, 0.86, -3.02, 0.44, 0.50, 1.14),
        make_box(-0.80, 0.86, +2.35, 0.56, 0.52, 1.20),
        make_box(+0.80, 0.86, +2.35, 0.56, 0.52, 1.20),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(chassis_parts), mat_chassis), node_name="Chassis_Underframe")

    floor_mesh = make_box(0.0, 0.89, 0.04, BW * 2.0 - 0.12, 0.06, 9.42)
    scene.add_geometry(apply_solid_mat(floor_mesh, mat_floor), node_name="Cabin_Floor")

    # -------------------------------------------------------------------------
    # B. SCULPTED BODY SHELL (LIVERY-MAPPED LEFT / RIGHT / FRONT / REAR)
    # -------------------------------------------------------------------------
    livery_left: list[trimesh.Trimesh] = []
    livery_right: list[trimesh.Trimesh] = []
    livery_front: list[trimesh.Trimesh] = []
    livery_rear: list[trimesh.Trimesh] = []

    def add_sculpted_side_panel(side: float, z0: float, z1: float, y0: float = 0.54, y1: float = 1.68) -> None:
        x_in = side * (BW - 0.07)
        x_out = side * BW
        x_bot = side * (BW - 0.035)
        ring0 = np.array([
            [x_in, y0, z0],
            [x_bot, y0 + 0.04, z0],
            [x_out, y0 + 0.24, z0],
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

    # Right side (+X, driver side — cutouts at front [-3.56..-2.48] & rear [+1.80..+2.90] wheel arches)
    add_sculpted_side_panel(+1.0, -4.76, -3.56, 0.54, 1.68)
    add_sculpted_side_panel(+1.0, -3.56, -2.48, 1.08, 1.68)
    add_sculpted_side_panel(+1.0, -2.48, +1.80, 0.54, 1.68)
    add_sculpted_side_panel(+1.0, +1.80, +2.90, 1.08, 1.68)
    add_sculpted_side_panel(+1.0, +2.90, +4.88, 0.54, 1.68)

    # Left side (-X, passenger side — cutouts for front door [-4.44..-3.68] & rear door [+0.54..+1.30] + wheel arches)
    add_sculpted_side_panel(-1.0, -4.76, -4.44, 0.54, 1.68)
    add_sculpted_side_panel(-1.0, -3.68, -3.56, 0.54, 1.68)
    add_sculpted_side_panel(-1.0, -3.56, -2.48, 1.08, 1.68)
    add_sculpted_side_panel(-1.0, -2.48, +0.54, 0.54, 1.68)
    add_sculpted_side_panel(-1.0, +1.30, +1.80, 0.54, 1.68)
    add_sculpted_side_panel(-1.0, +1.80, +2.90, 1.08, 1.68)
    add_sculpted_side_panel(-1.0, +2.90, +4.88, 0.54, 1.68)

    # Utilitarian slightly-raked SLTB front nose (Z = -4.93..-4.72, Y = 0.54..1.66)
    nose_secs = []
    for t in np.linspace(0.0, 1.0, 5):
        yy = 0.54 + t * (1.66 - 0.54)
        z_front = -4.93 + 0.06 * (t ** 1.3)
        w_cur = BW - 0.03 * (1.0 - math.sin(t * math.pi * 0.6))
        ring = np.array([
            [-w_cur + 0.12, yy, z_front],
            [+w_cur - 0.12, yy, z_front],
            [+w_cur, yy, z_front + 0.12],
            [+w_cur, yy, -4.72],
            [-w_cur, yy, -4.72],
            [-w_cur, yy, z_front + 0.12],
        ])
        nose_secs.append(ring)
    livery_front.append(make_loft_profile(nose_secs, close_ends=True))

    # Rear body panel (Z = +4.78..+4.94, Y = 0.54..2.80)
    livery_rear.append(make_chamfered_box(0.0, 1.16, +4.86, BW * 2.0, 1.24, 0.16, bevel=0.04))
    livery_rear.append(make_chamfered_box(-0.96, 2.26, +4.86, 0.34, 1.08, 0.16, bevel=0.04))
    livery_rear.append(make_chamfered_box(+0.96, 2.26, +4.86, 0.34, 1.08, 0.16, bevel=0.04))
    livery_rear.append(make_chamfered_box(0.0, 2.74, +4.85, BW * 2.0, 0.22, 0.18, bevel=0.04))

    # Upper window cant-rails & vertical pillars (Y = 1.68..2.82)
    pillar_zs = [-4.68, -3.62, -2.44, -1.28, -0.12, +1.04, +2.20, +3.36, +4.76]
    for side in (-1.0, +1.0):
        target = livery_left if side < 0.0 else livery_right
        target.append(make_chamfered_box(side * (BW - 0.04), 2.76, 0.08, 0.09, 0.18, 9.60, bevel=0.02))
        for idx, pz in enumerate(pillar_zs):
            if idx == 0:
                p_bot = np.array([side * (BW - 0.04), 1.64, -4.83])
                p_top = np.array([side * (BW - 0.04), 2.80, -4.64])
                target.append(make_cylinder_between(p_bot, p_top, 0.050, sections=10))
            else:
                use_z = +1.34 if (side < 0 and abs(pz - 1.04) < 0.1) else pz
                target.append(make_chamfered_box(side * (BW - 0.03), 2.20, use_z, 0.08, 1.04, 0.10, bevel=0.015))

    # Front header brow over destination board
    brow_secs = []
    for t in np.linspace(0.0, 1.0, 4):
        yy = 2.72 + t * 0.20
        z_f = -4.76 - 0.10 * math.sin(t * math.pi * 0.7)
        ring = np.array([
            [-BW + 0.10, yy, z_f],
            [+BW - 0.10, yy, z_f],
            [+BW, yy, z_f + 0.10],
            [+BW, yy, -4.56],
            [-BW, yy, -4.56],
            [-BW, yy, z_f + 0.10],
        ])
        brow_secs.append(ring)
    livery_front.append(make_loft_profile(brow_secs, close_ends=True))

    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(livery_left), mat_livery, flip_u=False), node_name="Body_Livery_Left")
    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(livery_right), mat_livery, flip_u=True), node_name="Body_Livery_Right")
    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(livery_front), mat_livery, u_const=0.02), node_name="Body_Livery_Front")
    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(livery_rear), mat_livery, u_const=0.98), node_name="Body_Livery_Rear")

    # -------------------------------------------------------------------------
    # C. SCULPTED ROOF CROWN, 3 VENTILATION HATCHES & RAIN-DRIP RAILS (Y = 2.82..3.15)
    # -------------------------------------------------------------------------
    roof_secs = []
    for rz in [-4.68, -4.40, -1.8, +1.8, +4.65, +4.90]:
        inset = 0.07 if abs(rz) > 4.75 else 0.0
        xs = np.linspace(-(BW - inset), +(BW - inset), 7)
        top_pts = []
        for xv in xs:
            arch = 0.15 * (1.0 - (xv / BW) ** 2)
            top_pts.append([xv, 2.84 + arch, rz])
        bot_pts = [[+(BW - inset - 0.05), 2.80, rz], [-(BW - inset - 0.05), 2.80, rz]]
        roof_secs.append(np.array(top_pts + bot_pts))
    roof_crown = make_loft_profile(roof_secs, close_ends=True)

    # 3 classic SLTB raised roof ventilation hatches/scoops (crown reaches exact Y = 3.15 m!)
    vent1 = make_chamfered_box(0.0, 3.07, -2.50, 0.84, 0.16, 0.78, bevel=0.04)
    vent2 = make_chamfered_box(0.0, 3.07, +0.20, 0.84, 0.16, 0.78, bevel=0.04)
    vent3 = make_chamfered_box(0.0, 3.07, +2.80, 0.84, 0.16, 0.78, bevel=0.04)
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([roof_crown, vent1, vent2, vent3]), mat_roof_cream), node_name="Roof_Crown")

    # Side aluminum rain-drip rails along roof eaves
    drip_rails = [
        make_box(-BW - 0.008, 2.84, 0.10, 0.025, 0.03, 9.52),
        make_box(+BW + 0.008, 2.84, 0.10, 0.025, 0.03, 9.52),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(drip_rails), mat_alu), node_name="Roof_Drip_Rails")

    # -------------------------------------------------------------------------
    # D. RUGGED BLACK STEEL BUMPERS, CHROME SLATTED GRILLE, TWIN ROUND HEADLIGHTS,
    #    MIRRORS, REAR LOUVERS & PLATES
    # -------------------------------------------------------------------------
    # Heavy-duty black steel front & rear bumpers (Z from -5.00 to +5.00 exact!)
    bumper_parts = [
        make_chamfered_box(0.0, 0.58, -4.93, 2.26, 0.22, 0.14, bevel=0.03),  # front steel bumper (-5.00 front face!)
        make_chamfered_box(-0.78, 0.58, -4.96, 0.10, 0.24, 0.08, bevel=0.02),  # left rubber overrider
        make_chamfered_box(+0.78, 0.58, -4.96, 0.10, 0.24, 0.08, bevel=0.02),  # right rubber overrider
        make_chamfered_box(0.0, 0.58, +4.93, 2.24, 0.22, 0.14, bevel=0.03),  # rear steel bumper (+5.00 rear face!)
        # Tow hooks under front bumper
        make_box(-0.56, 0.44, -4.90, 0.06, 0.08, 0.12),
        make_box(+0.56, 0.44, -4.90, 0.06, 0.08, 0.12),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(bumper_parts), mat_black_steel), node_name="Steel_Bumpers")

    # Recessed black grille backing, wheel-arch trims, wipers & rear engine louvers
    black_trim = [
        make_box(0.0, 1.00, -4.91, 1.18, 0.52, 0.07),  # grille recess
        make_wheel_arch_trim(-BW + 0.02, -3.02),
        make_wheel_arch_trim(+BW - 0.02, -3.02),
        make_wheel_arch_trim(-BW + 0.02, +2.35),
        make_wheel_arch_trim(+BW - 0.02, +2.35),
        # Dual wipers parked low along windshield sill
        make_cylinder_between(np.array([-0.70, 1.66, -4.85]), np.array([-0.40, 1.72, -4.83]), 0.007, 8),
        make_cylinder_between(np.array([-0.40, 1.72, -4.83]), np.array([-0.82, 1.74, -4.83]), 0.008, 8),
        make_cylinder_between(np.array([+0.20, 1.66, -4.85]), np.array([+0.50, 1.72, -4.83]), 0.007, 8),
        make_cylinder_between(np.array([+0.50, 1.72, -4.83]), np.array([+0.08, 1.74, -4.83]), 0.008, 8),
        # Rear engine bay cooling louver slats
        *[make_box(0.0, 0.86 + k * 0.065, +4.95, 1.32, 0.024, 0.03) for k in range(6)],
        # Extended wing mirror housings (reach X = ±1.22m => exact 2.44m width!)
        make_chamfered_box(-1.19, 2.02, -4.80, 0.06, 0.34, 0.14, bevel=0.015),
        make_chamfered_box(+1.19, 2.02, -4.80, 0.06, 0.34, 0.14, bevel=0.015),
        # Rear mudflaps behind dual rear wheels
        make_box(-0.88, 0.28, +3.00, 0.50, 0.38, 0.025),
        make_box(+0.88, 0.28, +3.00, 0.50, 0.38, 0.025),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(black_trim), mat_black_rubber), node_name="Exterior_Black_Trim")

    # Chrome horizontal slatted radiator grille, twin round headlight bezels, SLTB front emblem & mirror stalks
    chrome_parts = [
        *[make_box(0.0, 0.80 + k * 0.075, -4.935, 1.12, 0.026, 0.032) for k in range(6)],
        # Central SLTB chrome grille medallion
        make_chamfered_box(0.0, 1.02, -4.948, 0.32, 0.12, 0.025, bevel=0.012),
        # Steel-stalk RHD wing mirrors
        make_cylinder_between(np.array([-BW, 2.24, -4.74]), np.array([-1.19, 2.18, -4.80]), 0.013, 8),
        make_cylinder_between(np.array([-BW, 1.76, -4.78]), np.array([-1.19, 1.86, -4.80]), 0.013, 8),
        make_cylinder_between(np.array([+BW, 2.24, -4.74]), np.array([+1.19, 2.18, -4.80]), 0.013, 8),
        make_cylinder_between(np.array([+BW, 1.76, -4.78]), np.array([+1.19, 1.86, -4.80]), 0.013, 8),
    ]
    # Twin round headlight chrome bezels (2 per side = iconic classic SLTB quad-round look!)
    hl_positions = [(-0.92, 0.96), (-0.72, 0.96), (+0.72, 0.96), (+0.92, 0.96)]
    for hx, hy in hl_positions:
        bezel = trimesh.creation.torus(major_radius=0.088, minor_radius=0.015, major_sections=24, minor_sections=10)
        bezel.apply_translation([hx, hy, -4.935])
        chrome_parts.append(bezel)
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(chrome_parts), mat_chrome), node_name="Chrome_Front_Grille_And_Mirrors")

    # Iconic round twin headlights (Headlights node)
    hl_meshes = []
    for hx, hy in hl_positions:
        lamp = trimesh.creation.cylinder(radius=0.080, height=0.04, sections=24)
        lamp.apply_translation([hx, hy, -4.932])
        hl_meshes.append(lamp)
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(hl_meshes), mat_headlight), node_name="Headlights")

    # Amber turn-signal indicators & roof clearance markers (Amber_Indicators node)
    amber_meshes = [
        # Front flanking round/oval amber turn signals above outer headlights
        make_chamfered_box(-0.96, 1.15, -4.92, 0.14, 0.08, 0.06, bevel=0.015),
        make_chamfered_box(+0.96, 1.15, -4.92, 0.14, 0.08, 0.06, bevel=0.015),
        # Roof clearance marker lamps
        make_chamfered_box(-0.86, 2.88, -4.78, 0.11, 0.045, 0.05, bevel=0.01),
        make_chamfered_box(+0.86, 2.88, -4.78, 0.11, 0.045, 0.05, bevel=0.01),
        make_chamfered_box(0.0, 2.91, -4.80, 0.09, 0.045, 0.05, bevel=0.01),
        # Rear amber indicators
        make_chamfered_box(-0.96, 1.18, +4.95, 0.15, 0.13, 0.05, bevel=0.015),
        make_chamfered_box(+0.96, 1.18, +4.95, 0.15, 0.13, 0.05, bevel=0.015),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(amber_meshes), mat_amber), node_name="Amber_Indicators")

    # Rear stacked red brake/taillights (Rear_Taillights node) & white reverse lights
    tail_meshes = [
        make_chamfered_box(-0.96, 0.98, +4.95, 0.15, 0.22, 0.05, bevel=0.015),
        make_chamfered_box(+0.96, 0.98, +4.95, 0.15, 0.22, 0.05, bevel=0.015),
        make_chamfered_box(0.0, 2.72, +4.95, 0.38, 0.055, 0.04, bevel=0.01),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(tail_meshes), mat_taillight), node_name="Rear_Taillights")

    rev_meshes = [
        make_chamfered_box(-0.96, 0.80, +4.95, 0.15, 0.09, 0.05, bevel=0.01),
        make_chamfered_box(+0.96, 0.80, +4.95, 0.15, 0.09, 0.05, bevel=0.01),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(rev_meshes), mat_reverse), node_name="Rear_Reverse_Lights")

    # Front & Rear Western Province License Plates: WP NA-3104
    pf = make_box(0.0, 0.58, -5.002, 0.52, 0.13, 0.012)
    scene.add_geometry(apply_front_back_uv(pf, mat_plate_f, -0.26, +0.26, 0.515, 0.645, flip_u=True), node_name="License_Plate_Front")
    pr = make_box(0.0, 0.78, +4.962, 0.56, 0.14, 0.012)
    scene.add_geometry(apply_front_back_uv(pr, mat_plate_r, -0.28, +0.28, 0.71, 0.85, flip_u=False), node_name="License_Plate_Rear")

    # -------------------------------------------------------------------------
    # E. RECESSED SLIDING WINDOWS, GLASS & LEFT-SIDE PASSENGER DOORS
    # -------------------------------------------------------------------------
    alu_frames = []
    glass_panes = []

    # Split panoramic front windshield (clean single-sheet quad)
    glass_panes.append(make_quad(
        [-BW + 0.08, 1.66, -4.83],
        [+BW - 0.08, 1.66, -4.83],
        [+BW - 0.08, 2.48, -4.68],
        [-BW + 0.08, 2.48, -4.68],
    ))
    alu_frames.append(make_cylinder_between(np.array([0.0, 1.66, -4.825]), np.array([0.0, 2.48, -4.675]), 0.018, 8))
    alu_frames.append(make_box(0.0, 2.48, -4.68, BW * 2.0 - 0.14, 0.035, 0.04))

    # Rear observation window
    glass_panes.append(make_quad(
        [-0.78, 1.78, +4.88],
        [+0.78, 1.78, +4.88],
        [+0.78, 2.64, +4.88],
        [-0.78, 2.64, +4.88],
    ))
    alu_frames.append(make_box(0.0, 2.64, +4.89, 1.62, 0.04, 0.04))
    alu_frames.append(make_box(0.0, 1.78, +4.89, 1.62, 0.04, 0.04))

    # Side sliding windows with classic horizontal sliding sashes
    win_spans_right = [(-4.62, -3.68), (-3.56, -2.50), (-2.38, -1.34), (-1.22, -0.18), (-0.06, +0.98), (+1.10, +2.14), (+2.26, +3.30), (+3.42, +4.70)]
    win_spans_left = [(-3.56, -2.50), (-2.38, -1.34), (-1.22, -0.18), (-0.06, +0.50), (+1.40, +2.14), (+2.26, +3.30), (+3.42, +4.70)]

    for side, spans in [(+1.0, win_spans_right), (-1.0, win_spans_left)]:
        wx = side * (BW - 0.045)
        fx = side * (BW - 0.03)
        for z0, z1 in spans:
            zc = 0.5 * (z0 + z1)
            zl = z1 - z0
            glass_panes.append(make_quad(
                [wx, 1.70, z0],
                [wx, 1.70, z1],
                [wx, 2.66, z1],
                [wx, 2.66, z0],
            ))
            alu_frames.append(make_box(fx, 1.69, zc, 0.045, 0.04, zl + 0.02))
            alu_frames.append(make_box(fx, 2.67, zc, 0.045, 0.04, zl + 0.02))
            if not (side > 0.0 and z0 < -3.8):
                # Classic SLTB horizontal sliding sash rail + vertical sliding mullion
                alu_frames.append(make_box(fx, 2.34, zc, 0.038, 0.03, zl))
                alu_frames.append(make_box(fx, 2.02, zc, 0.036, 0.62, 0.024))

    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(alu_frames), mat_alu), node_name="Window_Aluminum_Frames")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(glass_panes), mat_glass), node_name="Tinted_Windows")

    # Left-side (-X) Front & Rear Passenger Doors (Door_Front, Door_Rear)
    for door_name, z0, z1 in [("Door_Front", -4.42, -3.70), ("Door_Rear", +0.56, +1.28)]:
        zc = 0.5 * (z0 + z1)
        zl = z1 - z0
        d_lower = make_chamfered_box(-BW + 0.03, 1.12, zc, 0.06, 1.12, zl - 0.02, bevel=0.015)
        d_frame_l = make_box(-BW + 0.03, 2.18, z0 + 0.03, 0.06, 1.00, 0.06)
        d_frame_r = make_box(-BW + 0.03, 2.18, z1 - 0.03, 0.06, 1.00, 0.06)
        d_frame_t = make_box(-BW + 0.03, 2.66, zc, 0.06, 0.06, zl)
        door_solid = trimesh.util.concatenate([d_lower, d_frame_l, d_frame_r, d_frame_t])
        scene.add_geometry(apply_side_livery_uv(door_solid, mat_livery, flip_u=False), node_name=door_name)
        step1 = make_box(-BW + 0.16, 0.56, zc, 0.24, 0.05, zl - 0.06)
        step2 = make_box(-BW + 0.34, 0.72, zc, 0.24, 0.05, zl - 0.06)
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([step1, step2]), mat_floor), node_name=f"{door_name}_Steps")

    # -------------------------------------------------------------------------
    # F. BACKLIT SLTB DESTINATION BOARD (240 COLOMBO - NEGOMBO | SLTB)
    # -------------------------------------------------------------------------
    dest_housing = make_box(0.0, 2.62, -4.66, BW * 2.0 - 0.16, 0.28, 0.10)
    scene.add_geometry(apply_solid_mat(dest_housing, mat_dash), node_name="Destination_Board_Housing")
    dest_face = make_box(0.0, 2.61, -4.718, 1.62, 0.23, 0.012)
    scene.add_geometry(apply_front_back_uv(dest_face, mat_dest, -0.81, +0.81, 2.495, 2.725, flip_u=True), node_name="Destination_Board")

    # -------------------------------------------------------------------------
    # G. DETAILED RIGHT-HAND DRIVE (RHD) COCKPIT & PASSENGER CABIN
    # -------------------------------------------------------------------------
    print("[build_sltb_bus] Building RHD SLTB cockpit, brown vinyl seats, grab poles & dome lights...")

    int_walls = [
        make_box(-BW + 0.08, 1.30, 0.16, 0.03, 0.74, 9.00),
        make_box(+BW - 0.08, 1.30, 0.16, 0.03, 0.74, 9.00),
        make_box(0.0, 2.78, 0.08, BW * 2.0 - 0.20, 0.03, 9.24),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(int_walls), mat_interior_wall), node_name="Interior_Cabin_Trim")

    # RHD Steel Dashboard, Instrument Binnacle, Steering Column, Long Gear Lever & Handbrake
    dash_parts = [
        make_chamfered_box(0.0, 1.64, -4.64, BW * 2.0 - 0.16, 0.08, 0.34, bevel=0.02),
        make_chamfered_box(+0.56, 1.26, -4.60, 0.94, 0.66, 0.38, bevel=0.04),
        make_chamfered_box(+0.70, 1.80, -4.44, 0.64, 0.07, 0.30, bevel=0.025),
        make_box(+0.40, 1.67, -4.42, 0.04, 0.24, 0.26),
        make_box(+1.00, 1.67, -4.42, 0.04, 0.24, 0.26),
        # Engine doghouse cover on left of driver (classic front-engine SLTB!)
        make_chamfered_box(-0.28, 1.22, -4.56, 0.86, 0.62, 0.54, bevel=0.05),
        # Interior A-pillar cladding
        make_cylinder_between(np.array([+BW - 0.075, 1.66, -4.80]), np.array([+BW - 0.075, 2.74, -4.62]), 0.040, 10),
        make_cylinder_between(np.array([-BW + 0.075, 1.66, -4.80]), np.array([-BW + 0.075, 2.74, -4.62]), 0.040, 10),
        # Steering column
        make_cylinder_between(np.array([+0.70, 1.16, -4.46]), np.array([+0.70, 1.61, -4.24]), 0.044, 12),
        # Long floor-mounted steel gear lever + handbrake stalk
        make_cylinder_between(np.array([+0.32, 0.92, -4.08]), np.array([+0.35, 1.50, -4.02]), 0.015, 8),
        make_cylinder_between(np.array([+0.98, 0.92, -3.96]), np.array([+0.98, 1.34, -4.00]), 0.012, 8),
    ]
    knob = trimesh.creation.icosphere(radius=0.032, subdivisions=2)
    knob.apply_translation([+0.35, 1.52, -4.02])
    dash_parts.append(knob)
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(dash_parts), mat_dash), node_name="RHD_Dashboard")

    # Backlit Analog SLTB Gauge Cluster tilted -18 deg toward driver (100% unobstructed)
    gauge_local = make_box(0.0, 0.0, 0.0, 0.52, 0.23, 0.015)
    gauge_local = apply_front_back_uv(gauge_local, mat_gauges, -0.26, +0.26, -0.115, +0.115, flip_u=False)
    gauge_xf = trimesh.transformations.translation_matrix([+0.70, 1.65, -4.34]) @ trimesh.transformations.rotation_matrix(math.radians(-18.0), [1, 0, 0])
    scene.add_geometry(gauge_local, node_name="Dashboard_Gauge_Cluster", transform=gauge_xf)

    # Large-diameter 3-spoke SLTB Bus Steering Wheel (SteeringWheel node, tilted -32 deg)
    wheel_ring = trimesh.creation.torus(major_radius=0.225, minor_radius=0.020, major_sections=36, minor_sections=16)
    wheel_hub = trimesh.creation.cylinder(radius=0.062, height=0.052, sections=20)
    horn_pad = trimesh.creation.cylinder(radius=0.048, height=0.018, sections=20)
    horn_pad.apply_translation([0.0, 0.0, 0.026])
    spokes = []
    for ang_deg in (270.0, 195.0, 345.0):
        rad = math.radians(ang_deg)
        spokes.append(make_cylinder_between(np.array([0.0, 0.0, 0.0]), np.array([0.218 * math.cos(rad), 0.218 * math.sin(rad), 0.0]), 0.015, 10))
    sw_mesh = trimesh.util.concatenate([wheel_ring, wheel_hub, horn_pad] + spokes)
    sw_xf = trimesh.transformations.translation_matrix([+0.70, 1.62, -4.22]) @ trimesh.transformations.rotation_matrix(math.radians(-32.0), [1, 0, 0])
    scene.add_geometry(apply_solid_mat(sw_mesh, mat_black_rubber), node_name="SteeringWheel", transform=sw_xf)
    sw_emblem = trimesh.creation.torus(major_radius=0.030, minor_radius=0.004, major_sections=20, minor_sections=8)
    sw_emblem.apply_translation([0.0, 0.0, 0.037])
    scene.add_geometry(apply_solid_mat(sw_emblem, mat_chrome), node_name="SteeringWheel_Emblem", parent_node_name="SteeringWheel")

    # Classic SLTB 2+2 brown/maroon vinyl seats + 5-across rear bench
    seat_vinyl_parts: list[trimesh.Trimesh] = []
    seat_frame_parts: list[trimesh.Trimesh] = []

    def add_seat(cx: float, cz: float, width: float = 0.39) -> None:
        seat_vinyl_parts.append(make_chamfered_box(cx, 1.35, cz, width, 0.10, 0.42, bevel=0.022))
        back = make_chamfered_box(0.0, 0.0, 0.0, width, 0.60, 0.09, bevel=0.022)
        back.apply_transform(trimesh.transformations.rotation_matrix(math.radians(-9.0), [1, 0, 0]))
        back.apply_translation([cx, 1.68, cz + 0.20])
        seat_vinyl_parts.append(back)
        # Tubular steel frame & top grab bar on seatback
        seat_frame_parts.append(make_cylinder_between(np.array([cx - width * 0.36, 0.92, cz - 0.14]), np.array([cx - width * 0.36, 1.31, cz - 0.14]), 0.015, 6))
        seat_frame_parts.append(make_cylinder_between(np.array([cx + width * 0.36, 0.92, cz + 0.14]), np.array([cx + width * 0.36, 1.31, cz + 0.14]), 0.015, 6))
        seat_frame_parts.append(make_cylinder_between(np.array([cx - width * 0.44, 2.00, cz + 0.25]), np.array([cx + width * 0.44, 2.00, cz + 0.25]), 0.012, 6))

    # Driver seat (RHD +X)
    add_seat(+0.70, -3.82, width=0.46)

    # Right side (+X): 8 rows of 2 seats
    for rz in [-2.80, -1.90, -1.00, -0.10, +0.80, +1.70, +2.60, +3.50]:
        add_seat(+0.84, rz, width=0.39)
        add_seat(+0.41, rz, width=0.39)

    # Left side (-X): 6 rows of 2 seats (doorways open)
    for rz in [-2.80, -1.90, -1.00, -0.10, +2.00, +2.90, +3.75]:
        add_seat(-0.84, rz, width=0.39)
        add_seat(-0.41, rz, width=0.39)

    # Rearmost 5-across bench seat
    for bx in (-0.82, -0.41, 0.0, +0.41, +0.82):
        add_seat(bx, +4.42, width=0.38)

    seats_mesh = trimesh.util.concatenate(seat_vinyl_parts)
    sv = seats_mesh.vertices
    suv = np.stack([(sv[:, 0] + sv[:, 2]) * 1.5, sv[:, 1] * 1.5], axis=-1).astype(np.float32)
    seats_mesh.visual = TextureVisuals(uv=suv, material=mat_seat)
    scene.add_geometry(seats_mesh, node_name="Passenger_And_Driver_Seats")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(seat_frame_parts), mat_chassis), node_name="Seat_Frames")

    # Brushed-steel stanchion grab poles, overhead rails & commuter straps
    grab_poles = []
    for side in (-1.0, +1.0):
        px = side * 0.23
        grab_poles.append(make_cylinder_between(np.array([px, 2.58, -3.40]), np.array([px, 2.58, +4.10]), 0.017, 8))
        for pz in (-3.35, -1.40, +0.45, +2.35, +4.05):
            grab_poles.append(make_cylinder_between(np.array([px, 0.92, pz]), np.array([px, 2.77, pz]), 0.017, 8))
        for sz in np.linspace(-2.9, +3.5, 10):
            grab_poles.append(make_cylinder_between(np.array([px, 2.58, sz]), np.array([px, 2.34, sz]), 0.009, 6))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(grab_poles), mat_alu), node_name="Steel_Grab_Poles")

    # Warm incandescent dome ceiling lights along centerline
    dome_lights = [
        make_chamfered_box(0.0, 2.75, dz, 0.18, 0.04, 0.32, bevel=0.012)
        for dz in (-3.2, -1.1, +1.0, +3.1)
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(dome_lights), mat_dome_light), node_name="Cabin_Dome_Lights")

    # -------------------------------------------------------------------------
    # H. 6 CYLINDRICAL WHEELS (DUAL REAR TIRES) UNDER 4 REQUIRED NODES
    # -------------------------------------------------------------------------
    print("[build_sltb_bus] Building 6 cylindrical wheels (Wheel_FL, Wheel_FR, Wheel_RL, Wheel_RR)...")
    wheel_configs = [
        ("Wheel_FL", (-0.98, 0.48, -3.02), False, -1.0),
        ("Wheel_FR", (+0.98, 0.48, -3.02), False, +1.0),
        ("Wheel_RL", (-0.85, 0.48, +2.35), True,  -1.0),
        ("Wheel_RR", (+0.85, 0.48, +2.35), True,  +1.0),
    ]
    for w_name, (wx, wy, wz), is_dual, outer_sign in wheel_configs:
        parts = make_sculpted_tire_and_rim(
            mat_tire, mat_rim, mat_hub, mat_brake_drum, mat_chrome,
            radius=0.48, width=0.28, dual=is_dual, outer_sign=outer_sign,
        )
        xf = trimesh.transformations.translation_matrix([wx, wy, wz])
        tire_mesh, _ = parts[0]
        scene.add_geometry(tire_mesh, node_name=w_name, geom_name=f"{w_name}_Tire", transform=xf)
        for sub_mesh, suffix in parts[1:]:
            scene.add_geometry(sub_mesh, node_name=f"{w_name}_{suffix}", geom_name=f"{w_name}_{suffix}", parent_node_name=w_name)

    # Export GLB
    print(f"[build_sltb_bus] Exporting {MODEL_PATH} ...")
    scene.export(str(MODEL_PATH), file_type="glb")

    # Post-verify/patch GLB materials via pygltflib
    gltf = pygltflib.GLTF2().load(str(MODEL_PATH))
    for mat in gltf.materials:
        if mat.name == "TintedGlass":
            mat.alphaMode = "BLEND"
            mat.doubleSided = True
        elif mat.name in ("SLTBDestinationBoard", "SLTBDashboardGauges", "WarmDomeLight", "HeadlightEmissive", "AmberLamp", "RedTaillight"):
            if not mat.emissiveFactor or mat.emissiveFactor == [0.0, 0.0, 0.0]:
                if mat.name == "SLTBDestinationBoard":
                    mat.emissiveFactor = [0.85, 0.85, 0.85]
                elif mat.name == "SLTBDashboardGauges":
                    mat.emissiveFactor = [0.80, 0.78, 0.72]
                elif mat.name == "WarmDomeLight":
                    mat.emissiveFactor = [0.90, 0.82, 0.62]
                elif mat.name == "HeadlightEmissive":
                    mat.emissiveFactor = [0.95, 0.88, 0.68]
                elif mat.name == "AmberLamp":
                    mat.emissiveFactor = [0.85, 0.45, 0.04]
                elif mat.name == "RedTaillight":
                    mat.emissiveFactor = [0.85, 0.08, 0.06]
    gltf.save(str(MODEL_PATH))
    print("[build_sltb_bus] Done! Exported Red SLTB Bus GLB + 6 textures.")


if __name__ == "__main__":
    build_sltb_bus()
