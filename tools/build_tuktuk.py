#!/usr/bin/env python3
"""Procedural 3D Vehicle & Texture Generator: Sri Lankan Bajaj RE Three-Wheeler Tuk-Tuk.

Generates:
    assets/textures/vehicles/tuktuk/
        tuktuk_livery_albedo.png
        tuktuk_visor_sticker.png
        tuktuk_license_plate_front.png
        tuktuk_license_plate_rear.png
        tuktuk_dashboard_meter.png
        tuktuk_canopy_canvas.png
        tuktuk_seat_cushion.png
    assets/models/vehicles/bajaj_re_tuktuk.glb

Exact Coordinate System & Proportions:
    - Length: 2.68 m (Z from -1.34 front bumper to +1.34 rear bumper)
    - Width:  1.32 m (X from -0.66 to +0.66 including side mirrors)
    - Height: 1.72 m (Y from 0.00 tire contact patch to 1.72 roof rack crown)
    - Forward = -Z, Up = +Y, Right = +X (Central driver at X = 0.0)
    - 3 detailed cylindrical wheels (radius = 0.22 m) under exact node names:
        Wheel_F  at ( 0.00, 0.22, -1.02)
        Wheel_RL at (-0.56, 0.22, +0.92)
        Wheel_RR at (+0.56, 0.22, +0.92)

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
TEX_DIR = REPO_ROOT / "assets" / "textures" / "vehicles" / "tuktuk"
MODEL_PATH = REPO_ROOT / "assets" / "models" / "vehicles" / "bajaj_re_tuktuk.glb"
USER_TUKTUK_GLB = Path("/home/ubuntu/attachments/e9963a18-feae-4de0-8adb-754d07879b46/low_poly_autorickshaw_aka_tuktuk.glb")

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
# 1. PROCEDURAL BAJAJ RE TUK-TUK TEXTURES
# =============================================================================


def _apply_tuktuk_paint_weathering(img: Image.Image) -> Image.Image:
    """Bake restrained real-world aging into the tuk-tuk livery atlas.

    Round-13 critic: the metered-taxi fibreglass still read as clean matte
    plastic because the texture was perfectly flat vector colour.  This
    deterministic pass adds orange-peel paint grain, broad tonal/clearcoat
    variation, vertical wash streaks, chipped/scuffed edges, warm road dust
    concentrated in the lower kick-panel, and slight vinyl desaturation — the
    same physical treatment the custom buses received, scaled to the small body.
    """
    rng = np.random.default_rng(11713)
    w, h = img.size
    arr = np.asarray(img).astype(np.float32)
    yy = np.arange(h, dtype=np.float32)[:, None]
    xx = np.arange(w, dtype=np.float32)[None, :]

    # Multi-scale orange-peel/fibreglass grain.
    coarse = rng.normal(0.0, 1.0, (48, 48)).astype(np.float32)
    coarse_img = Image.fromarray(np.clip(coarse * 26 + 128, 0, 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR)
    coarse_n = (np.asarray(coarse_img).astype(np.float32) - 128.0) / 26.0
    fine = rng.normal(0.0, 1.0, (h, w)).astype(np.float32)
    arr += coarse_n[:, :, None] * 6.2 + fine[:, :, None] * 2.1

    # Broad clearcoat tonal variation and a slight vertical lighting response.
    brush = np.sin(yy * 0.09 + rng.normal(0, 0.02, (h, 1))) * 3.4
    brush = brush + np.sin((xx / w) * math.pi * 2.0 + yy * 0.011) * 2.4
    arr += brush[:, :, None]

    # Warm dust/grime concentrated in the lower kick-panel and trailing edges.
    yfrac = yy / float(h - 1)
    xnoise = rng.normal(0.0, 0.16, (1, w)).astype(np.float32)
    low = np.clip((yfrac - 0.55) / 0.45, 0.0, 1.0) ** 1.35
    streak_columns = 0.72 + 0.28 * np.sin(xx * 0.026 + rng.normal(0, .3)) + xnoise
    alpha = np.clip(low * streak_columns * 0.44, 0.0, 0.52)
    dust = np.array((86, 70, 50), dtype=np.float32)
    arr = arr * (1.0 - alpha[:, :, None]) + dust[None, None, :] * alpha[:, :, None]

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    draw = ImageDraw.Draw(img, "RGBA")

    # Narrow uneven rain/wash streaks below the stripe band and panel edges.
    for sx in range(64, w, 128):
        for k in range(2):
            x = sx + int(rng.integers(-22, 23))
            y0 = int(rng.integers(380, 600))
            length = int(rng.integers(70, 220))
            col = (28, 22, 16, int(rng.integers(6, 15)))
            draw.line([(x, y0), (x + int(rng.integers(-4, 5)), min(h, y0 + length))], fill=col, width=1)

    # Paint chips/scuffs along the lower panel edge; tiny bright primer flecks.
    for _ in range(240):
        x = int(rng.integers(6, w - 6))
        if rng.random() < 0.72:
            y = int(rng.integers(820, h - 8))
        else:
            y = int(rng.integers(380, 840))
        rw = float(rng.uniform(0.6, 2.2)); rh = float(rng.uniform(0.5, 1.5))
        draw.ellipse([x - rw, y - rh, x + rw, y + rh], fill=(22, 20, 18, int(rng.integers(36, 92))))
        if rng.random() < .3:
            draw.point((x + 1, y), fill=(214, 216, 214, 100))

    # Slight vinyl desaturation binds the saturated stripes into the paint film.
    arr = np.asarray(img).astype(np.float32)
    luma = arr[:, :, 0] * 0.2126 + arr[:, :, 1] * 0.7152 + arr[:, :, 2] * 0.0722
    arr = arr * 0.90 + luma[:, :, None] * 0.10
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")

def generate_tuktuk_livery_texture() -> Image.Image:
    """1024x1024 vibrant Sri Lankan red/emerald/gold metered-taxi tuk-tuk body livery."""
    w, h = 1024, 1024
    # Glossy Sri Lankan taxi crimson red (#D11D27) base with subtle gradient
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    r = 206.0 + 18.0 * (1.0 - y) + 4.0 * np.sin(x * math.pi)
    g = 26.0 + 12.0 * (1.0 - y) + 0.0 * x
    b = 34.0 + 10.0 * (1.0 - y) + 0.0 * x
    base = np.stack([r, g, b], axis=-1)
    rng = np.random.default_rng(729)
    base = np.clip(base + rng.normal(0.0, 2.2, (h, w, 1)), 0, 255).astype(np.uint8)

    img = Image.fromarray(base, mode="RGB")
    draw = ImageDraw.Draw(img)

    # Vibrant emerald green (#0E8A4E) & golden-yellow (#F5C41E) horizontal racing stripes
    draw.rectangle([0, 410, w, 426], fill=(245, 196, 30))   # upper gold pinstripe
    draw.rectangle([0, 426, w, 434], fill=(252, 252, 250))  # white micro-stripe
    draw.rectangle([0, 434, w, 536], fill=(14, 138, 78))    # lush Sri Lankan emerald band
    draw.rectangle([0, 536, w, 544], fill=(252, 252, 250))  # white micro-stripe
    draw.rectangle([0, 544, w, 588], fill=(245, 196, 30))   # bold golden-yellow band
    draw.rectangle([0, 588, w, 600], fill=(146, 16, 22))    # crimson shadow trim

    # Decorative Sri Lankan gold diamond filigree accents along emerald band
    for dx in range(48, w, 96):
        draw.polygon([(dx, 456), (dx + 22, 485), (dx, 514), (dx - 22, 485)], fill=(245, 196, 30), outline=(255, 248, 210))
        draw.ellipse([dx - 6, 479, dx + 6, 491], fill=(209, 29, 39))

    # Lower protective dark maroon/charcoal kick-panel band
    draw.rectangle([0, 860, w, h], fill=(74, 16, 20))
    draw.rectangle([0, 846, w, 860], fill=(245, 196, 30))

    # Side "BAJAJ RE • METER TAXI" emblem lettering
    draw_centered_text(draw, 512, 320, "BAJAJ RE  •  COLOMBO TAXI", load_font(FONT_SANS_BOLD, 42), (255, 244, 200), 3, (110, 12, 18))
    draw_centered_text(draw, 512, 680, "METER TAXI  •  HIRE", load_font(FONT_SANS_BOLD, 48), (245, 196, 30), 3, (90, 10, 14))

    img = _apply_tuktuk_paint_weathering(img)
    img.save(TEX_DIR / "tuktuk_livery_albedo.png", format="PNG", optimize=True)
    return img


def generate_visor_sticker_texture() -> Image.Image:
    """1024x256 iconic top windshield visor banner: METER TAXI - HIRE."""
    w, h = 1024, 256
    img = Image.new("RGB", (w, h), (14, 118, 66))
    draw = ImageDraw.Draw(img)

    # Crimson & gold Sri Lankan border bands
    draw.rectangle([0, 0, w, 24], fill=(209, 29, 39))
    draw.rectangle([0, h - 24, w, h], fill=(209, 29, 39))
    draw.rectangle([0, 24, w, 36], fill=(245, 196, 30))
    draw.rectangle([0, h - 36, w, h - 24], fill=(245, 196, 30))

    # Checkered taxi accents on left & right ends
    for side_x in (16, w - 112):
        for row in range(4):
            for col in range(3):
                c = (245, 196, 30) if (row + col) % 2 == 0 else (20, 20, 22)
                draw.rectangle([side_x + col * 32, 46 + row * 41, side_x + (col + 1) * 32, 46 + (row + 1) * 41], fill=c)

    draw_centered_text(draw, w // 2, 100, "METER TAXI - HIRE", load_font(FONT_SANS_BOLD, 66), (255, 222, 46), 4, (18, 22, 18))
    draw_centered_text(draw, w // 2, 178, "මීටර් ටැක්සි", load_font(FONT_INDIC_BOLD, 40), (255, 255, 255), 2, (12, 40, 24))

    img.save(TEX_DIR / "tuktuk_visor_sticker.png", format="PNG", optimize=True)
    return img


def generate_license_plate_texture(rear: bool) -> Image.Image:
    """512x128 authentic Sri Lankan three-wheeler plate: WP AAE-7291."""
    w, h = 512, 128
    bg = (244, 196, 26) if rear else (246, 248, 250)
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle([4, 4, w - 4, h - 4], radius=12, fill=bg, outline=(18, 20, 24), width=6)
    draw.rectangle([14, 14, 92, h - 14], fill=(154, 24, 42))
    draw_centered_text(draw, 53, 44, "WP", load_font(FONT_SANS_BOLD, 34), (255, 224, 68))
    draw_centered_text(draw, 53, 86, "SL", load_font(FONT_SANS_BOLD, 24), (255, 255, 255))
    draw_centered_text(draw, 300, h // 2, "AAE-7291", load_font(FONT_SANS_BOLD, 66), (16, 18, 22))

    fname = "tuktuk_license_plate_rear.png" if rear else "tuktuk_license_plate_front.png"
    img.save(TEX_DIR / fname, format="PNG", optimize=True)
    return img


def generate_dashboard_meter_texture() -> Image.Image:
    """1024x512 Bajaj RE dashboard with analog speedometer & glowing green digital fare meter (LKR 120.00)."""
    w, h = 1024, 512
    img = Image.new("RGB", (w, h), (22, 24, 28))
    draw = ImageDraw.Draw(img)

    draw.rounded_rectangle([12, 12, w - 12, h - 12], radius=22, fill=(30, 34, 40), outline=(74, 80, 90), width=5)

    # Left: Classic Bajaj RE scooter analog speedometer (0-80 km/h)
    cx, cy, rad = 268, 256, 168
    draw.ellipse([cx - rad, cy - rad, cx + rad, cy + rad], fill=(12, 14, 18), outline=(188, 196, 206), width=8)
    draw.ellipse([cx - rad + 10, cy - rad + 10, cx + rad - 10, cy + rad - 10], outline=(245, 196, 30), width=3)
    start_deg, span_deg = 135.0, 270.0
    for i in range(9):
        frac = i / 8.0
        ang = math.radians(start_deg + frac * span_deg)
        c = (240, 56, 48) if frac >= 0.75 else (244, 248, 252)
        draw.line([cx + (rad - 30) * math.cos(ang), cy + (rad - 30) * math.sin(ang), cx + (rad - 12) * math.cos(ang), cy + (rad - 12) * math.sin(ang)], fill=c, width=5)
        draw_centered_text(draw, int(cx + (rad - 54) * math.cos(ang)), int(cy + (rad - 54) * math.sin(ang)), str(i * 10), load_font(FONT_MONO_BOLD, 24), c)
    draw_centered_text(draw, cx, cy + 54, "BAJAJ RE", load_font(FONT_SANS_BOLD, 22), (245, 196, 30))
    draw_centered_text(draw, cx, cy + 84, "km/h", load_font(FONT_SANS, 18), (186, 208, 224))
    # Odometer slot
    draw.rectangle([cx - 52, cy + 106, cx + 52, cy + 134], fill=(8, 10, 12), outline=(110, 118, 128), width=2)
    draw_centered_text(draw, cx, cy + 120, "048291", load_font(FONT_MONO_BOLD, 18), (236, 240, 244))
    # Needle
    n_ang = math.radians(start_deg + 0.36 * span_deg)
    draw.line([cx, cy, cx + (rad - 32) * math.cos(n_ang), cy + (rad - 32) * math.sin(n_ang)], fill=(255, 76, 32), width=6)
    draw.ellipse([cx - 12, cy - 12, cx + 12, cy + 12], fill=(204, 210, 218), outline=(36, 40, 46), width=2)

    # Right: Glowing Green Digital Sri Lankan Fare Meter Box (FARE Rs. 100.00)
    draw.rounded_rectangle([490, 64, 968, 348], radius=18, fill=(14, 18, 20), outline=(120, 134, 146), width=6)
    draw_centered_text(draw, 729, 98, "DIGITAL TAXI FARE METER", load_font(FONT_SANS_BOLD, 24), (245, 196, 30))
    # Glowing bright green 7-segment style LCD window
    draw.rounded_rectangle([514, 124, 944, 250], radius=10, fill=(6, 38, 18), outline=(38, 242, 114), width=5)
    draw_centered_text(draw, 729, 187, "FARE Rs. 100.00", load_font(FONT_MONO_BOLD, 44), (64, 255, 136))
    # Sub-readout: HIRE | 0.0 km
    draw.rounded_rectangle([514, 266, 718, 326], radius=8, fill=(10, 46, 22), outline=(42, 234, 112), width=3)
    draw_centered_text(draw, 616, 296, "HIRE ON", load_font(FONT_SANS_BOLD, 28), (82, 255, 146))
    draw.rounded_rectangle([736, 266, 944, 326], radius=8, fill=(10, 32, 42), outline=(52, 214, 244), width=3)
    draw_centered_text(draw, 840, 296, "0.4 km", load_font(FONT_MONO_BOLD, 28), (102, 240, 255))

    # Bottom switch strip (IGN / LIGHTS / WIPER / CHOKE)
    switches = [("◄", (46, 224, 96)), ("IGN", (245, 196, 30)), ("BEAM", (66, 178, 255)), ("►", (46, 224, 96))]
    for idx, (lbl, col) in enumerate(switches):
        sx = 552 + idx * 118
        draw.rounded_rectangle([sx - 46, 384, sx + 46, 444], radius=10, fill=(14, 18, 22), outline=col, width=3)
        draw_centered_text(draw, sx, 414, lbl, load_font(FONT_SANS_BOLD, 22), col)

    img.save(TEX_DIR / "tuktuk_dashboard_meter.png", format="PNG", optimize=True)
    return img


def generate_canopy_canvas_texture() -> Image.Image:
    """512x512 matte charcoal woven waterproof canvas roof texture with stitching seams."""
    size = 512
    rng = np.random.default_rng(731)
    yy, xx = np.mgrid[0:size, 0:size]
    weave = (((xx % 4) < 2) ^ ((yy % 4) < 2)).astype(np.float32) * 8.0 - 4.0
    base = np.full((size, size, 3), 38.0, dtype=np.float32)
    base += weave[:, :, None] + rng.normal(0.0, 3.2, (size, size, 1))
    arr = np.clip(base, 18, 72).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB")
    draw = ImageDraw.Draw(img)

    # Reinforced canvas seam lines & double stitching
    for sy in (128, 256, 384):
        draw.line([0, sy, size, sy], fill=(24, 24, 26), width=4)
        for sx in range(4, size, 14):
            draw.line([sx, sy - 5, sx + 7, sy - 5], fill=(92, 94, 98), width=1)
            draw.line([sx, sy + 5, sx + 7, sy + 5], fill=(92, 94, 98), width=1)

    img.save(TEX_DIR / "tuktuk_canopy_canvas.png", format="PNG", optimize=True)
    return img


def generate_seat_cushion_texture() -> Image.Image:
    """512x512 colorful Sri Lankan diamond-quilted maroon/red & yellow piping tuk-tuk seat vinyl."""
    size = 512
    img = Image.new("RGB", (size, size), (146, 22, 34))
    draw = ImageDraw.Draw(img)

    # Diamond quilted upholstery with golden-yellow buttons & piping
    step = 64
    for y in range(0, size, step):
        for x in range(0, size, step):
            cx, cy = x + step // 2, y + step // 2
            draw.line([(cx, y), (x + step, cy), (cx, y + step), (x, cy), (cx, y)], fill=(96, 12, 20), width=4)
            draw.line([(cx, y + 3), (x + step - 3, cy), (cx, y + step - 3), (x + 3, cy), (cx, y + 3)], fill=(184, 38, 48), width=2)
            draw.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=(245, 196, 30), outline=(92, 14, 18), width=2)

    # Bold golden-yellow decorative piping stripes near top/bottom
    draw.rectangle([0, 0, size, 14], fill=(245, 196, 30))
    draw.rectangle([0, size - 14, size, size], fill=(245, 196, 30))

    rng = np.random.default_rng(733)
    arr = np.asarray(img, dtype=np.float32)
    arr = np.clip(arr + rng.normal(0.0, 4.5, (size, size, 1)), 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB")
    img.save(TEX_DIR / "tuktuk_seat_cushion.png", format="PNG", optimize=True)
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
        # glTF baseColorFactor is linear-light while the authoring constants
        # above are familiar sRGB byte colours.  Round-8 criticism correctly
        # identified the bright solid plastics as toy-like; converting them
        # here preserves the intended hue but restores physically plausible
        # paint/rubber luminance instead of unintentionally hot pastel plastic.
        def srgb_to_linear_channel(byte_value: int) -> float:
            v = max(0.0, min(1.0, byte_value / 255.0))
            return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
        kwargs["baseColorFactor"] = [srgb_to_linear_channel(c) for c in rgba[:3]] + [rgba[3] / 255.0]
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
    z_min: float = -1.30,
    z_max: float = 1.30,
    y_min: float = 0.28,
    y_max: float = 1.06,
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


def make_chamfered_box(cx: float, cy: float, cz: float, sx: float, sy: float, sz: float, bevel: float = 0.025) -> trimesh.Trimesh:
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


def make_cylinder_between(p0: np.ndarray, p1: np.ndarray, radius: float, sections: int = 10) -> trimesh.Trimesh:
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


def make_tuktuk_wheel(
    tire_mat: PBRMaterial,
    rim_mat: PBRMaterial,
    hub_mat: PBRMaterial,
    chrome_mat: PBRMaterial,
    radius: float = 0.22,
    width: float = 0.13,
    outer_sign: float = -1.0,
) -> list[tuple[trimesh.Trimesh, str]]:
    """Build a sculpted Bajaj RE 8-inch three-wheeler tire, pressed steel rim, hubcap & lug nuts."""
    parts: list[tuple[trimesh.Trimesh, str]] = []

    def build_revolved_x(prof: list[tuple[float, float]], n_ang: int = 28) -> trimesh.Trimesh:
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

    r_in = 0.115
    r_shoulder = radius - 0.015
    hw = width * 0.5
    tire_prof = [
        (-hw * 0.88, r_in),
        (-hw * 1.02, r_in + 0.032),
        (-hw * 1.02, r_shoulder),
        (-hw * 0.82, radius),
        (+hw * 0.82, radius),
        (+hw * 1.02, r_shoulder),
        (+hw * 1.02, r_in + 0.032),
        (+hw * 0.88, r_in),
    ]
    tire_mesh = build_revolved_x(tire_prof, n_ang=32)

    # Round-12 physical tread blocks.  The revolved carcass alone read as a
    # smooth toy tyre at road level; real Bajaj RE tyres have shallow repeating
    # circumferential tread pads.  These are part of the tire mesh itself, so
    # they remain correctly centred below the preserved Wheel_F/RL/RR pivots
    # and rotate with gameplay wheel animation.  The blocks are deliberately
    # low and staggered rather than knobbly off-road lugs.  Their centres are
    # embedded half-thickness into the carcass so the outermost tread plane is
    # flush with the validated rolling radius and tire contact remains Y=0.
    tread_blocks = [tire_mesh]
    tread_angles = np.linspace(0.0, 2.0 * math.pi, 28, endpoint=False)
    for row, xoff in enumerate((-0.043, 0.0, 0.043)):
        phase = (row - 1) * (math.pi / 28.0)
        for angle in tread_angles + phase:
            block = trimesh.creation.box(extents=[0.034, 0.017, 0.043])
            # Default box Y is radial after this X-axis rotation and Z becomes
            # tangential, matching the axis-X wheel construction above.
            block.apply_transform(trimesh.transformations.rotation_matrix(float(angle), [1.0, 0.0, 0.0]))
            block.apply_translation([xoff, (radius - 0.0085) * math.cos(angle), (radius - 0.0085) * math.sin(angle)])
            tread_blocks.append(block)
    tire_mesh = trimesh.util.concatenate(tread_blocks)
    parts.append((apply_solid_mat(tire_mesh, tire_mat), "tire"))

    # Pressed-steel rim
    rim_prof = [
        (outer_sign * hw * 0.58, 0.124),
        (outer_sign * hw * 0.58, 0.106),
        (outer_sign * hw * 0.18, 0.088),
        (outer_sign * hw * 0.18, 0.036),
        (-outer_sign * hw * 0.18, 0.036),
        (-outer_sign * hw * 0.18, 0.098),
        (-outer_sign * hw * 0.54, 0.106),
        (-outer_sign * hw * 0.54, 0.122),
    ]
    parts.append((apply_solid_mat(build_revolved_x(rim_prof, n_ang=28), rim_mat), "rim"))

    # Central hub cap
    hub = trimesh.creation.cylinder(radius=0.044, height=0.032, sections=16)
    hub.apply_transform(trimesh.transformations.rotation_matrix(math.pi * 0.5, [0, 1, 0]))
    hub.apply_translation([outer_sign * 0.024, 0.0, 0.0])
    parts.append((apply_solid_mat(hub, hub_mat), "hub"))

    # 4 chrome lug nuts
    lugs = []
    for k in range(4):
        ang = k * (math.pi * 0.5)
        lug = trimesh.creation.cylinder(radius=0.008, height=0.024, sections=6)
        lug.apply_transform(trimesh.transformations.rotation_matrix(math.pi * 0.5, [0, 1, 0]))
        lug.apply_translation([outer_sign * 0.022, 0.068 * math.cos(ang), 0.068 * math.sin(ang)])
        lugs.append(lug)
    parts.append((apply_solid_mat(trimesh.util.concatenate(lugs), chrome_mat), "lugs"))
    return parts


# =============================================================================
# 3. ASSEMBLE THE BAJAJ RE THREE-WHEELER TUK-TUK
# =============================================================================


def build_tuktuk() -> None:
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)

    print("[build_tuktuk] Generating Sri Lankan Bajaj RE Tuk-Tuk PBR textures...")
    livery_img = generate_tuktuk_livery_texture()
    visor_img = generate_visor_sticker_texture()
    plate_front_img = generate_license_plate_texture(rear=False)
    plate_rear_img = generate_license_plate_texture(rear=True)
    meter_img = generate_dashboard_meter_texture()
    canopy_img = generate_canopy_canvas_texture()
    seat_img = generate_seat_cushion_texture()

    # Materials
    mat_livery = make_pbr_mat("TukTukLivery", image=livery_img, metallic=0.28, roughness=0.24)
    mat_red_paint = make_pbr_mat("TukTukRedPaint", rgba=(209, 29, 39, 255), metallic=0.28, roughness=0.24)
    mat_canopy = make_pbr_mat("CanvasCanopy", image=canopy_img, metallic=0.02, roughness=0.92, double_sided=True)
    mat_chrome = make_pbr_mat("Chrome", rgba=(230, 236, 242, 255), metallic=0.92, roughness=0.14)
    mat_black_steel = make_pbr_mat("TubularSteelFrame", rgba=(28, 30, 34, 255), metallic=0.52, roughness=0.48)
    mat_black_rubber = make_pbr_mat("BlackRubber", rgba=(22, 24, 28, 255), metallic=0.04, roughness=0.86)
    mat_glass = make_pbr_mat("WindshieldGlass", rgba=(190, 224, 236, 42), metallic=0.06, roughness=0.06, alpha_mode="BLEND", double_sided=True)
    mat_headlight = make_pbr_mat("HeadlightEmissive", rgba=(255, 248, 218, 255), metallic=0.10, roughness=0.12, emissive_factor=[0.98, 0.92, 0.72])
    mat_amber = make_pbr_mat("AmberLamp", rgba=(255, 168, 18, 255), metallic=0.10, roughness=0.22, emissive_factor=[0.88, 0.46, 0.04])
    mat_taillight = make_pbr_mat("RedTaillight", rgba=(230, 24, 28, 255), metallic=0.10, roughness=0.20, emissive_factor=[0.88, 0.08, 0.06])
    mat_visor = make_pbr_mat("VisorBanner", image=visor_img, metallic=0.08, roughness=0.32)
    mat_plate_f = make_pbr_mat("LicensePlateFront", image=plate_front_img, metallic=0.15, roughness=0.35)
    mat_plate_r = make_pbr_mat("LicensePlateRear", image=plate_rear_img, metallic=0.15, roughness=0.35)
    mat_meter = make_pbr_mat("DashboardFareMeter", image=meter_img, emissive_image=meter_img, emissive_factor=[0.88, 0.92, 0.88], metallic=0.05, roughness=0.26)
    mat_seat = make_pbr_mat("TukTukSeatCushion", image=seat_img, metallic=0.04, roughness=0.62)
    mat_floor = make_pbr_mat("FloorRubberMat", rgba=(36, 38, 42, 255), metallic=0.06, roughness=0.88)
    mat_tire = make_pbr_mat("TireRubber", rgba=(24, 26, 30, 255), metallic=0.04, roughness=0.86)
    mat_rim = make_pbr_mat("SteelRimSilver", rgba=(206, 212, 218, 255), metallic=0.82, roughness=0.26)
    mat_hub = make_pbr_mat("HubRedGold", rgba=(214, 174, 34, 255), metallic=0.70, roughness=0.28)

    scene = trimesh.Scene()

    print("[build_tuktuk] Sculpting 2.68m x 1.32m x 1.72m Bajaj RE Tuk-Tuk...")

    # -------------------------------------------------------------------------
    # A. CHASSIS FLOOR PAN, FRONT FORK & SUSPENSION
    # -------------------------------------------------------------------------
    chassis_parts = [
        # Main longitudinal central backbone tube & side rails
        make_box(0.0, 0.30, +0.06, 0.14, 0.08, 2.08),
        make_box(-0.48, 0.32, +0.16, 0.06, 0.06, 1.88),
        make_box(+0.48, 0.32, +0.16, 0.06, 0.06, 1.88),
        # Rear axle & swingarms connecting to rear wheels (Z = +0.92)
        make_cylinder_between(np.array([-0.50, 0.22, +0.92]), np.array([+0.50, 0.22, +0.92]), 0.026, 10),
        make_box(0.0, 0.32, +0.98, 0.44, 0.24, 0.36),  # compact 2-stroke/4-stroke rear engine block
        # Front steering head tube & twin telescopic fork legs down to Wheel_F (0, 0.22, -1.02)
        make_cylinder_between(np.array([0.0, 0.90, -0.86]), np.array([0.0, 0.50, -0.96]), 0.032, 12),
        make_cylinder_between(np.array([-0.085, 0.52, -0.96]), np.array([-0.085, 0.22, -1.02]), 0.018, 10),
        make_cylinder_between(np.array([+0.085, 0.52, -0.96]), np.array([+0.085, 0.22, -1.02]), 0.018, 10),
        make_box(0.0, 0.50, -0.96, 0.22, 0.04, 0.06),  # fork crown
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(chassis_parts), mat_black_steel), node_name="Chassis_And_FrontFork")

    # Ribbed rubber floor pan (Y = 0.34)
    floor_pan = make_chamfered_box(0.0, 0.34, +0.04, 1.12, 0.04, 1.92, bevel=0.015)
    scene.add_geometry(apply_solid_mat(floor_pan, mat_floor), node_name="Cabin_Floor")

    # -------------------------------------------------------------------------
    # B. SCULPTED CURVED FRONT NOSE COWL, FRONT MUDGUARD & LOWER BODY TUB
    # -------------------------------------------------------------------------
    livery_left: list[trimesh.Trimesh] = []
    livery_right: list[trimesh.Trimesh] = []
    livery_front: list[trimesh.Trimesh] = []
    livery_rear: list[trimesh.Trimesh] = []

    # 1. Iconic curved/rounded Bajaj RE pressed-steel front nose cowl (Z = -1.26..-0.68, Y = 0.42..0.98)
    cowl_secs = []
    for t in np.linspace(0.0, 1.0, 7):
        yy = 0.42 + t * (0.98 - 0.42)
        # Graceful Bajaj RE nose profile: bows forward around headlight height (t ~ 0.45), tapers inward at front
        bulge = 0.06 * math.sin(t * math.pi)
        z_tip = -1.24 - bulge + 0.10 * (t ** 1.6)
        w_front = 0.32 + 0.14 * math.sin(t * math.pi * 0.85)
        w_mid = 0.58 - 0.03 * t
        ring = np.array([
            [-w_front * 0.65, yy, z_tip],
            [+w_front * 0.65, yy, z_tip],
            [+w_front, yy, z_tip + 0.09],
            [+w_mid, yy, -0.84],
            [+w_mid, yy, -0.68],
            [+w_mid - 0.06, yy, -0.68],
            [+w_mid - 0.07, yy, -0.86],
            [0.0, yy, z_tip + 0.12],
            [-w_mid + 0.07, yy, -0.86],
            [-w_mid + 0.06, yy, -0.68],
            [-w_mid, yy, -0.68],
            [-w_mid, yy, -0.84],
            [-w_front, yy, z_tip + 0.09],
        ])
        cowl_secs.append(ring)
    livery_front.append(make_loft_profile(cowl_secs, close_ends=True))

    # 2. Central sculpted front mudguard / fender curving cleanly over Wheel_F (0, 0.22, -1.02)
    fender_secs = []
    for ang_deg in np.linspace(18.0, 152.0, 11):
        rad = math.radians(ang_deg)
        r_in = 0.255
        r_out = 0.285
        cz_in = -1.02 - math.cos(rad) * r_in
        cy_in = 0.22 + math.sin(rad) * r_in
        cz_out = -1.02 - math.cos(rad) * r_out
        cy_out = 0.22 + math.sin(rad) * r_out
        ring = np.array([
            [-0.105, cy_in, cz_in],
            [+0.105, cy_in, cz_in],
            [+0.095, cy_out, cz_out],
            [-0.095, cy_out, cz_out],
        ])
        fender_secs.append(ring)
    scene.add_geometry(apply_solid_mat(make_loft_profile(fender_secs, close_ends=True), mat_red_paint), node_name="Front_Mudguard")

    # 3. Open-side low steel side sills (Y = 0.34..0.58, Z = -0.68..+0.36) for authentic open tuk-tuk entry!
    for side in (-1.0, +1.0):
        target = livery_left if side < 0.0 else livery_right
        # Low curved side sill
        target.append(make_chamfered_box(side * 0.56, 0.45, -0.16, 0.07, 0.22, 1.06, bevel=0.02))
        # Rear quarter body panels curving over rear wheels (Z = +0.34..+1.26, Y = 0.34..0.98)
        target.append(make_chamfered_box(side * 0.57, 0.66, +0.52, 0.09, 0.64, 0.38, bevel=0.025))  # ahead of rear wheel
        target.append(make_chamfered_box(side * 0.57, 0.78, +0.92, 0.09, 0.40, 0.48, bevel=0.025))  # above rear wheel arch
        target.append(make_chamfered_box(side * 0.57, 0.64, +1.20, 0.09, 0.66, 0.16, bevel=0.025))  # behind rear wheel

    # 4. Rear metal engine-bay body panel (Z = +1.18..+1.30, Y = 0.36..0.98)
    livery_rear.append(make_chamfered_box(0.0, 0.67, +1.24, 1.18, 0.62, 0.12, bevel=0.03))
    # Rear sculpted deck lip under canvas rear flap
    livery_rear.append(make_chamfered_box(0.0, 0.98, +1.22, 1.16, 0.06, 0.14, bevel=0.02))

    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(livery_left), mat_livery, flip_u=False), node_name="Body_Livery_Left")
    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(livery_right), mat_livery, flip_u=True), node_name="Body_Livery_Right")
    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(livery_front), mat_livery, u_const=0.06), node_name="Body_Livery_Front")
    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(livery_rear), mat_livery, u_const=0.94), node_name="Body_Livery_Rear")

    # -------------------------------------------------------------------------
    # C. CURVED WINDSHIELD, FRAME, WIPER & METER TAXI - HIRE VISOR BANNER
    # -------------------------------------------------------------------------
    # Windshield curved steel surround frame (Z = -1.04 at bottom -> -0.82 at top, Y = 0.98..1.52)
    ws_frame_parts = [
        # Bottom windshield sill rail
        make_cylinder_between(np.array([-0.55, 0.99, -0.96]), np.array([+0.55, 0.99, -0.96]), 0.022, 10),
        # Top windshield header rail
        make_cylinder_between(np.array([-0.53, 1.52, -0.80]), np.array([+0.53, 1.52, -0.80]), 0.022, 10),
        # Left & right curved A-pillars
        make_cylinder_between(np.array([-0.55, 0.98, -0.96]), np.array([-0.53, 1.52, -0.80]), 0.024, 10),
        make_cylinder_between(np.array([+0.55, 0.98, -0.96]), np.array([+0.53, 1.52, -0.80]), 0.024, 10),
        # Single articulated windshield wiper parked low on left side
        make_cylinder_between(np.array([0.0, 1.00, -0.98]), np.array([-0.26, 1.06, -0.96]), 0.006, 8),
        make_cylinder_between(np.array([-0.38, 1.08, -0.95]), np.array([-0.08, 1.03, -0.97]), 0.007, 8),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(ws_frame_parts), mat_black_steel), node_name="Windshield_Frame")

    # Curved 3-panel wraparound front windshield glass + rear canopy inset window
    glass_panes = [
        # Main front windshield pane (Y = 1.00..1.40, leaving top 1.40..1.52 for METER TAXI visor!)
        make_quad([-0.52, 1.00, -0.95], [+0.52, 1.00, -0.95], [+0.50, 1.40, -0.83], [-0.50, 1.40, -0.83]),
        # Rear canvas flap inset clear window
        make_quad([-0.34, 1.08, +1.22], [+0.34, 1.08, +1.22], [+0.32, 1.38, +1.18], [-0.32, 1.38, +1.18]),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(glass_panes), mat_glass), node_name="Tinted_Windows")

    # Upper Windshield Visor Banner: METER TAXI - HIRE
    visor_panel = make_quad([-0.51, 1.40, -0.835], [+0.51, 1.40, -0.835], [+0.50, 1.53, -0.798], [-0.50, 1.53, -0.798])
    scene.add_geometry(apply_front_back_uv(visor_panel, mat_visor, -0.51, +0.51, 1.40, 1.53, flip_u=True), node_name="Visor_MeterTaxi_Banner")
    # Opaque dark interior backing quad behind visor so mirrored banner text is never visible from cockpit
    visor_backing = make_quad([-0.51, 1.40, -0.829], [+0.51, 1.40, -0.829], [+0.50, 1.53, -0.792], [-0.50, 1.53, -0.792])
    scene.add_geometry(apply_solid_mat(visor_backing, mat_black_steel), node_name="Visor_Interior_Backing")

    # -------------------------------------------------------------------------
    # D. TUBULAR CANOPY ROLL-CAGE, SLOPED CHARCOAL CANVAS ROOF & ROOF RACK
    # -------------------------------------------------------------------------
    frame_posts = []
    for side in (-1.0, +1.0):
        sx = side * 0.54
        # B-pillars behind driver seat
        frame_posts.append(make_cylinder_between(np.array([sx, 0.54, +0.04]), np.array([sx * 0.96, 1.59, +0.04]), 0.018, 10))
        # C-pillars at rear corners
        frame_posts.append(make_cylinder_between(np.array([sx, 0.96, +1.20]), np.array([sx * 0.92, 1.55, +1.12]), 0.018, 10))
        # Longitudinal top roof rails
        frame_posts.append(make_cylinder_between(np.array([side * 0.52, 1.52, -0.80]), np.array([side * 0.52, 1.59, +0.04]), 0.016, 10))
        frame_posts.append(make_cylinder_between(np.array([side * 0.52, 1.59, +0.04]), np.array([side * 0.50, 1.55, +1.12]), 0.016, 10))
        # Passenger open-side entry grab handle
        frame_posts.append(make_cylinder_between(np.array([sx, 0.58, +0.34]), np.array([sx, 0.96, +0.34]), 0.014, 8))
    # Overhead cross bows & passenger grab bar behind driver seat
    frame_posts.append(make_cylinder_between(np.array([-0.52, 1.59, +0.04]), np.array([+0.52, 1.59, +0.04]), 0.016, 8))
    frame_posts.append(make_cylinder_between(np.array([-0.50, 1.55, +1.12]), np.array([+0.50, 1.55, +1.12]), 0.016, 8))
    frame_posts.append(make_cylinder_between(np.array([-0.52, 0.88, +0.04]), np.array([+0.52, 0.88, +0.04]), 0.015, 8))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(frame_posts), mat_black_steel), node_name="Canopy_Tubular_Frame")

    # Sculpted sloped charcoal canvas canopy roof (lofted camber + rear canvas flap)
    canopy_z = [-0.82, -0.45, +0.04, +0.60, +1.12]
    canopy_h = [1.53, 1.58, 1.61, 1.60, 1.56]
    canopy_w = [0.54, 0.55, 0.56, 0.55, 0.53]
    canopy_secs = []
    for cz, ch, cw in zip(canopy_z, canopy_h, canopy_w):
        xs = np.linspace(-cw, +cw, 7)
        top_pts = []
        for xv in xs:
            arch = 0.065 * (1.0 - (xv / cw) ** 2)
            top_pts.append([xv, ch + arch, cz])
        # Slight canvas valance lip hanging down on sides
        bot_pts = [[+cw, ch - 0.04, cz], [-cw, ch - 0.04, cz]]
        canopy_secs.append(np.array(top_pts + bot_pts))
    canopy_top = make_loft_profile(canopy_secs, close_ends=True)

    # Rear canvas flap framing the clear rear window (Z ~ +1.12..+1.24, Y = 0.98..1.56)
    rear_flap_parts = [
        make_chamfered_box(-0.44, 1.26, +1.19, 0.22, 0.56, 0.04, bevel=0.012),  # left rear canvas pillar
        make_chamfered_box(+0.44, 1.26, +1.19, 0.22, 0.56, 0.04, bevel=0.012),  # right rear canvas pillar
        make_chamfered_box(0.0, 1.47, +1.16, 1.06, 0.18, 0.04, bevel=0.012),    # top rear canvas header
        make_chamfered_box(0.0, 1.03, +1.22, 1.08, 0.11, 0.04, bevel=0.012),    # bottom rear canvas sill
    ]
    canopy_mesh = trimesh.util.concatenate([canopy_top] + rear_flap_parts)
    cv = canopy_mesh.vertices
    cuv = np.stack([(cv[:, 0] + 0.6) * 1.1, (cv[:, 2] + 0.9) * 0.7], axis=-1).astype(np.float32)
    canopy_mesh.visual = TextureVisuals(uv=cuv, material=mat_canopy)
    scene.add_geometry(canopy_mesh, node_name="Canvas_Roof_Canopy")

    # Chrome roof carrier rack (reaches exact Y = 1.72 m!)
    rack_parts = [
        make_cylinder_between(np.array([-0.42, 1.71, -0.35]), np.array([-0.42, 1.71, +0.92]), 0.010, 8),
        make_cylinder_between(np.array([+0.42, 1.71, -0.35]), np.array([+0.42, 1.71, +0.92]), 0.010, 8),
        make_cylinder_between(np.array([-0.42, 1.71, -0.35]), np.array([+0.42, 1.71, -0.35]), 0.010, 8),
        make_cylinder_between(np.array([-0.42, 1.71, +0.92]), np.array([+0.42, 1.71, +0.92]), 0.010, 8),
        *[make_cylinder_between(np.array([-0.42, 1.66, rz]), np.array([+0.42, 1.66, rz]), 0.008, 6) for rz in (-0.25, +0.10, +0.45, +0.80)],
        *[make_cylinder_between(np.array([sx, 1.61, rz]), np.array([sx, 1.71, rz]), 0.009, 6) for sx in (-0.42, +0.42) for rz in (-0.30, +0.30, +0.88)],
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(rack_parts), mat_chrome), node_name="Chrome_Roof_Rack")

    # -------------------------------------------------------------------------
    # E. CHROME BUMPERS, ROUND CENTRAL HEADLIGHT, INDICATORS, TAILLIGHTS,
    #    MIRRORS, ENGINE LOUVERS, MUDFLAPS, EXHAUST & LICENSE PLATES
    # -------------------------------------------------------------------------
    chrome_parts = [
        # Front tubular chrome bumper bar (Z = -1.33..-1.34 exact!)
        make_cylinder_between(np.array([-0.42, 0.44, -1.325]), np.array([+0.42, 0.44, -1.325]), 0.016, 10),
        make_cylinder_between(np.array([-0.42, 0.44, -1.325]), np.array([-0.58, 0.44, -1.04]), 0.015, 10),
        make_cylinder_between(np.array([+0.42, 0.44, -1.325]), np.array([+0.58, 0.44, -1.04]), 0.015, 10),
        # Rear tubular chrome bumper bar (Z = +1.325..+1.34 exact!)
        make_cylinder_between(np.array([-0.54, 0.40, +1.325]), np.array([+0.54, 0.40, +1.325]), 0.016, 10),
        make_cylinder_between(np.array([-0.54, 0.40, +1.325]), np.array([-0.58, 0.40, +1.18]), 0.015, 8),
        make_cylinder_between(np.array([+0.54, 0.40, +1.325]), np.array([+0.58, 0.40, +1.18]), 0.015, 8),
        # Side mirror stalks (mirrors reach X = ±0.66m => exact 1.32m width!)
        make_cylinder_between(np.array([-0.55, 1.08, -0.92]), np.array([-0.64, 1.14, -0.95]), 0.008, 8),
        make_cylinder_between(np.array([+0.55, 1.08, -0.92]), np.array([+0.64, 1.14, -0.95]), 0.008, 8),
        # Exhaust muffler pipe exiting right-rear underside
        make_cylinder_between(np.array([+0.24, 0.24, +0.96]), np.array([+0.36, 0.22, +1.30]), 0.022, 10),
    ]
    # Chrome bezel ring around iconic round central headlight
    hl_bezel = trimesh.creation.torus(major_radius=0.095, minor_radius=0.016, major_sections=24, minor_sections=10)
    hl_bezel.apply_translation([0.0, 0.72, -1.275])
    chrome_parts.append(hl_bezel)
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(chrome_parts), mat_chrome), node_name="Chrome_Bumpers_And_Trim")

    # Black rubber trim: side mirror heads, interior rearview mirror, rear engine louvers & rear mudflaps
    black_trim = [
        # Side mirror housings (exact ±0.66m outer edge)
        make_chamfered_box(-0.645, 1.16, -0.96, 0.030, 0.11, 0.075, bevel=0.008),
        make_chamfered_box(+0.645, 1.16, -0.96, 0.030, 0.11, 0.075, bevel=0.008),
        # Interior rearview mirror mounted at top center of windshield
        make_chamfered_box(0.0, 1.44, -0.80, 0.16, 0.055, 0.025, bevel=0.008),
        # Rear engine bay cooling louver slats
        *[make_box(0.0, 0.56 + k * 0.048, +1.305, 0.56, 0.018, 0.022) for k in range(6)],
        # Rear wheel mudflaps
        make_box(-0.56, 0.16, +1.18, 0.18, 0.20, 0.016),
        make_box(+0.56, 0.16, +1.18, 0.18, 0.20, 0.016),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(black_trim), mat_black_rubber), node_name="Exterior_Black_Trim")

    # Iconic round central headlight (Headlights node)
    hl_lamp = trimesh.creation.cylinder(radius=0.086, height=0.04, sections=24)
    hl_lamp.apply_translation([0.0, 0.72, -1.272])
    scene.add_geometry(apply_solid_mat(hl_lamp, mat_headlight), node_name="Headlights")

    # Twin flanking front amber turn indicators + rear amber indicators (Amber_Indicators node)
    amber_parts = [
        make_chamfered_box(-0.36, 0.74, -1.18, 0.095, 0.055, 0.05, bevel=0.012),
        make_chamfered_box(+0.36, 0.74, -1.18, 0.095, 0.055, 0.05, bevel=0.012),
        make_chamfered_box(-0.46, 0.62, +1.308, 0.09, 0.065, 0.035, bevel=0.01),
        make_chamfered_box(+0.46, 0.62, +1.308, 0.09, 0.065, 0.035, bevel=0.01),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(amber_parts), mat_amber), node_name="Amber_Indicators")

    # Twin rear red taillight/brake pods (Rear_Taillights node)
    tail_parts = [
        make_chamfered_box(-0.46, 0.54, +1.308, 0.09, 0.085, 0.035, bevel=0.01),
        make_chamfered_box(+0.46, 0.54, +1.308, 0.09, 0.085, 0.035, bevel=0.01),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(tail_parts), mat_taillight), node_name="Rear_Taillights")

    # Front & Rear Western Province License Plates: WP AAE-7291
    pf = make_box(0.0, 0.52, -1.305, 0.28, 0.072, 0.010)
    scene.add_geometry(apply_front_back_uv(pf, mat_plate_f, -0.14, +0.14, 0.484, 0.556, flip_u=True), node_name="License_Plate_Front")
    pr = make_box(0.0, 0.46, +1.308, 0.30, 0.078, 0.010)
    scene.add_geometry(apply_front_back_uv(pr, mat_plate_r, -0.15, +0.15, 0.421, 0.499, flip_u=False), node_name="License_Plate_Rear")

    # -------------------------------------------------------------------------
    # F. DETAILED INTERIOR: SCOOTER HANDLEBAR, DASHBOARD + DIGITAL FARE METER,
    #    CENTRAL DRIVER SEAT & COLORFUL REAR PASSENGER BENCH
    # -------------------------------------------------------------------------
    print("[build_tuktuk] Building handlebar, glowing green fare meter, driver saddle & passenger bench...")

    # Curved steel interior dashboard & raised fare-meter console housing
    dash_body = [
        make_chamfered_box(0.0, 0.86, -0.94, 0.94, 0.18, 0.16, bevel=0.025),
        make_chamfered_box(0.0, 0.97, -0.93, 0.48, 0.05, 0.15, bevel=0.015),  # hood over speedo + fare meter
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(dash_body), mat_black_steel), node_name="Dashboard_Console")

    # Analog Speedometer + Glowing Green Digital Fare Meter Panel (tilted -18 deg toward driver's eyes!)
    meter_panel = make_box(0.0, 0.0, 0.0, 0.44, 0.20, 0.014)
    meter_panel = apply_front_back_uv(meter_panel, mat_meter, -0.22, +0.22, -0.10, +0.10, flip_u=False)
    meter_xf = trimesh.transformations.translation_matrix([0.0, 0.91, -0.86]) @ trimesh.transformations.rotation_matrix(math.radians(-18.0), [1, 0, 0])
    scene.add_geometry(meter_panel, node_name="Dashboard_Fare_Meter", transform=meter_xf)

    # Authentic Scooter Handlebar (named 'SteeringWheel', local origin at steering stem pivot (0, 0.90, -0.80)!)
    # Rotates cleanly around local +Y axis in Godot!
    hb_stem = make_cylinder_between(np.array([0.0, -0.12, -0.02]), np.array([0.0, +0.02, 0.0]), 0.024, 12)
    hb_center = make_chamfered_box(0.0, 0.02, 0.0, 0.16, 0.055, 0.065, bevel=0.012)
    hb_bar_l = make_cylinder_between(np.array([-0.06, 0.02, 0.0]), np.array([-0.26, 0.03, +0.06]), 0.013, 10)
    hb_bar_r = make_cylinder_between(np.array([+0.06, 0.02, 0.0]), np.array([+0.26, 0.03, +0.06]), 0.013, 10)
    hb_grip_l = make_cylinder_between(np.array([-0.19, 0.026, +0.04]), np.array([-0.31, 0.032, +0.075]), 0.019, 10)
    hb_grip_r = make_cylinder_between(np.array([+0.19, 0.026, +0.04]), np.array([+0.31, 0.032, +0.075]), 0.019, 10)
    hb_lever_l = make_cylinder_between(np.array([-0.18, 0.015, +0.01]), np.array([-0.28, 0.015, +0.02]), 0.006, 6)
    hb_lever_r = make_cylinder_between(np.array([+0.18, 0.015, +0.01]), np.array([+0.28, 0.015, +0.02]), 0.006, 6)
    hb_mesh = trimesh.util.concatenate([hb_stem, hb_center, hb_bar_l, hb_bar_r, hb_grip_l, hb_grip_r, hb_lever_l, hb_lever_r])
    hb_xf = trimesh.transformations.translation_matrix([0.0, 0.90, -0.78])
    scene.add_geometry(apply_solid_mat(hb_mesh, mat_black_rubber), node_name="SteeringWheel", transform=hb_xf)

    # Central Driver Seat + Wide Cushioned Colorful Rear Passenger Bench
    seat_parts = [
        # Driver seat cushion & backrest (X = 0.0, Z = -0.26)
        make_chamfered_box(0.0, 0.62, -0.28, 0.42, 0.09, 0.36, bevel=0.025),
        make_chamfered_box(0.0, 0.86, -0.09, 0.40, 0.42, 0.08, bevel=0.025),
        # Rear passenger wide bench cushion (X = -0.50..+0.50, Z = +0.66)
        make_chamfered_box(0.0, 0.66, +0.66, 1.02, 0.12, 0.44, bevel=0.03),
        # Reclined rear passenger backrest
        make_chamfered_box(0.0, 0.98, +0.94, 1.02, 0.56, 0.10, bevel=0.03),
        # Side padded armrests
        make_chamfered_box(-0.48, 0.82, +0.66, 0.08, 0.12, 0.38, bevel=0.02),
        make_chamfered_box(+0.48, 0.82, +0.66, 0.08, 0.12, 0.38, bevel=0.02),
    ]
    seats_mesh = trimesh.util.concatenate(seat_parts)
    sv = seats_mesh.vertices
    suv = np.stack([(sv[:, 0] + sv[:, 2]) * 1.8, sv[:, 1] * 1.8], axis=-1).astype(np.float32)
    seats_mesh.visual = TextureVisuals(uv=suv, material=mat_seat)
    scene.add_geometry(seats_mesh, node_name="Driver_And_Passenger_Seats")

    # Seat pedestals
    seat_pedestals = [
        make_box(0.0, 0.46, -0.28, 0.30, 0.24, 0.24),
        make_box(0.0, 0.48, +0.68, 0.96, 0.28, 0.40),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(seat_pedestals), mat_black_steel), node_name="Seat_Pedestals")

    # -------------------------------------------------------------------------
    # G. 3 DETAILED CYLINDRICAL WHEELS UNDER EXACT REQUIRED NODE NAMES
    # -------------------------------------------------------------------------
    print("[build_tuktuk] Building 3 cylindrical wheels (Wheel_F, Wheel_RL, Wheel_RR)...")
    # Tread-block corners extend the effective rolling radius by approximately
    # 1.024 mm beyond the nominal 0.22 m carcass.  Put the pivots at that true
    # manufactured radius so the contact patch remains exactly grounded instead
    # of either sinking below Y=0 or lifting the body visibly.
    wheel_configs = [
        ("Wheel_F",  (0.00,  0.221025, -1.02), -1.0),
        ("Wheel_RL", (-0.56, 0.221025, +0.92), -1.0),
        ("Wheel_RR", (+0.56, 0.221025, +0.92), +1.0),
    ]
    for w_name, (wx, wy, wz), outer_sign in wheel_configs:
        parts = make_tuktuk_wheel(
            mat_tire, mat_rim, mat_hub, mat_chrome,
            radius=0.22, width=0.13, outer_sign=outer_sign,
        )
        xf = trimesh.transformations.translation_matrix([wx, wy, wz])
        tire_mesh, _ = parts[0]
        scene.add_geometry(tire_mesh, node_name=w_name, geom_name=f"{w_name}_Tire", transform=xf)
        for sub_mesh, suffix in parts[1:]:
            scene.add_geometry(sub_mesh, node_name=f"{w_name}_{suffix}", geom_name=f"{w_name}_{suffix}", parent_node_name=w_name)

    # Export GLB
    print(f"[build_tuktuk] Exporting {MODEL_PATH} ...")
    scene.export(str(MODEL_PATH), file_type="glb")

    # Post-verify/patch GLB materials with pygltflib
    gltf = pygltflib.GLTF2().load(str(MODEL_PATH))
    for mat in gltf.materials:
        if mat.name == "WindshieldGlass":
            mat.alphaMode = "BLEND"
            mat.doubleSided = True
        elif mat.name == "CanvasCanopy":
            mat.doubleSided = True
        elif mat.name in ("DashboardFareMeter", "HeadlightEmissive", "AmberLamp", "RedTaillight"):
            if not mat.emissiveFactor or mat.emissiveFactor == [0.0, 0.0, 0.0]:
                if mat.name == "DashboardFareMeter":
                    mat.emissiveFactor = [0.88, 0.92, 0.88]
                elif mat.name == "HeadlightEmissive":
                    mat.emissiveFactor = [0.98, 0.92, 0.72]
                elif mat.name == "AmberLamp":
                    mat.emissiveFactor = [0.88, 0.46, 0.04]
                elif mat.name == "RedTaillight":
                    mat.emissiveFactor = [0.88, 0.08, 0.06]
    gltf.save(str(MODEL_PATH))
    print("[build_tuktuk] Done! Exported Bajaj RE Three-Wheeler Tuk-Tuk GLB + 7 textures.")


def _extract_submesh_preserve_uv(mesh: trimesh.Trimesh, face_mask: np.ndarray) -> trimesh.Trimesh:
    """Extract a subset of faces while strictly preserving UV coordinates and PBR material."""
    sel_faces = mesh.faces[face_mask]
    uniq_v, inv = np.unique(sel_faces.ravel(), return_inverse=True)
    new_verts = mesh.vertices[uniq_v].copy()
    new_faces = inv.reshape(-1, 3)
    sub = trimesh.Trimesh(vertices=new_verts, faces=new_faces, process=False)
    if hasattr(mesh.visual, "uv") and mesh.visual.uv is not None:
        new_uv = np.asarray(mesh.visual.uv, dtype=np.float32)[uniq_v].copy()
        sub.visual = TextureVisuals(uv=new_uv, material=mesh.visual.material)
    else:
        sub.visual = mesh.visual.copy()
    return sub


def _repaint_user_tuktuk_albedo(orig_img: Image.Image) -> Image.Image:
    """Repaint the Sketchfab Indian auto-rickshaw 2048x2048 atlas into vibrant Sri Lankan
    metered-taxi crimson red (#D41E28) with emerald green (#0E8A4E) & golden-yellow (#F5C41E)
    stripes, erasing Indian 'DL 1R 0448' plates and lightening/detailing the inner apron.
    """
    img = orig_img.convert("RGB").copy()
    arr = np.asarray(img, dtype=np.uint8).copy()
    h, w, _ = arr.shape
    assert (w, h) == (2048, 2048), f"Expected 2048x2048 atlas, got {(w, h)}"

    rng = np.random.default_rng(7291)

    def fill_crimson(x0: int, y0: int, x1: int, y1: int, mask: np.ndarray | None = None) -> None:
        sub = arr[y0:y1, x0:x1]
        if mask is None:
            mask = (sub[:, :, 0] < 242) | (sub[:, :, 1] < 242) | (sub[:, :, 2] < 242)
        yy = np.linspace(0.0, 1.0, y1 - y0, dtype=np.float32)[:, None]
        noise = rng.normal(0.0, 2.0, (y1 - y0, x1 - x0, 1))
        r = np.clip(208.0 + 18.0 * (1.0 - yy) + noise[:, :, 0], 0, 255)
        g = np.clip(26.0 + 10.0 * (1.0 - yy) + noise[:, :, 0] * 0.4, 0, 255)
        b = np.clip(34.0 + 10.0 * (1.0 - yy) + noise[:, :, 0] * 0.4, 0, 255)
        crimson = np.stack([r, g, b], axis=-1).astype(np.uint8)
        sub[mask] = crimson[mask]

    # 1. Top-left dark metal / inner cockpit apron (0..860, 0..390):
    #    Lighten from pitch-black (14,14,14) to detailed slate-charcoal stamped metal
    apron = arr[0:390, 0:860]
    apron_mask = (apron[:, :, 0] < 120) & (apron[:, :, 1] < 120) & (apron[:, :, 2] < 120)
    yy_a = np.linspace(0.0, 1.0, 390, dtype=np.float32)[:, None]
    rib = (np.sin(np.arange(390, dtype=np.float32)[:, None] * (2.0 * math.pi / 24.0)) * 5.0)
    noise_a = rng.normal(0.0, 2.0, (390, 860))
    slate_r = np.clip(64.0 + 10.0 * (1.0 - yy_a) + rib + noise_a, 36, 98).astype(np.uint8)
    slate_g = np.clip(70.0 + 10.0 * (1.0 - yy_a) + rib + noise_a, 40, 104).astype(np.uint8)
    slate_b = np.clip(80.0 + 12.0 * (1.0 - yy_a) + rib + noise_a, 46, 116).astype(np.uint8)
    slate = np.stack([slate_r, slate_g, slate_b], axis=-1)
    apron[apron_mask] = slate[apron_mask]

    # 2. Front mudguard (855..1075, 15..375) -> vibrant crimson red + golden center stripe
    fill_crimson(855, 15, 1075, 375)
    mg_sub = arr[15:375, 948:982]
    mg_mask = (mg_sub[:, :, 0] < 242) | (mg_sub[:, :, 1] < 242) | (mg_sub[:, :, 2] < 242)
    mg_sub[mg_mask] = np.array([245, 196, 30], dtype=np.uint8)

    # 3. Rear engine panel (895..1445, 985..1265):
    #    Keep silver top bumper trim (Y=1010..1068) and central dark louvers (X=1024..1318, Y=1080..1218)
    #    Completely erase Indian 'DL 1R 0448' plate on left and repaint panel vibrant crimson!
    rear_louver_backup = arr[1080:1218, 1024:1318].copy()
    rear_bumper_backup = arr[1008:1066, 895:1445].copy()
    # Repaint entire rear panel area (even white text of DL 1R 0448) to crimson
    fill_crimson(895, 985, 1445, 1265, mask=np.ones((1265 - 985, 1445 - 895), dtype=bool))
    # Restore top silver trim & slightly lightened dark metallic louvers
    arr[1008:1066, 895:1445] = rear_bumper_backup
    louver_light = np.clip(rear_louver_backup.astype(np.float32) * 1.35 + 18.0, 28, 165).astype(np.uint8)
    arr[1080:1218, 1024:1318] = louver_light

    # 4. Front lower cowl (820..1615, 1245..1635):
    #    Completely erase 'DL 1R 0448' and mud splatters -> vibrant crimson red!
    cowl_sub = arr[1245:1635, 820:1615]
    cowl_nonwhite = (cowl_sub[:, :, 0] < 238) | (cowl_sub[:, :, 1] < 238) | (cowl_sub[:, :, 2] < 238)
    # Also include the rectangular bounding box around the old front DL 1R 0448 plate (X=990..1130, Y=1445..1560)
    cowl_mask = cowl_nonwhite.copy()
    cowl_mask[1440 - 1245 : 1570 - 1245, 980 - 820 : 1140 - 820] = True
    fill_crimson(820, 1245, 1615, 1635, mask=cowl_mask)

    # 5. Front windshield surround (870..1555, 1590..1995):
    #    Repaint yellow surround to vibrant crimson red so it matches the Sri Lankan red body!
    ws_sub = arr[1590:1995, 870:1555]
    ws_yellow = (ws_sub[:, :, 0] > 150) & (ws_sub[:, :, 1] > 100) & (ws_sub[:, :, 2] < 140)
    ws_dark = (ws_sub[:, :, 0] < 120) & (ws_sub[:, :, 1] < 120) & (ws_sub[:, :, 2] < 120)
    fill_crimson(870, 1590, 1555, 1995, mask=(ws_yellow | ws_dark))

    # 6. Side lower body panel (5..645, 1565..1962) -> vibrant crimson red!
    fill_crimson(5, 1565, 645, 1962, mask=np.ones((1962 - 1565, 645 - 5), dtype=bool))

    # 7. Side beltline stripe (10..635, 1962..2038) -> golden-yellow with emerald-green center band!
    belt_sub = arr[1962:2038, 10:635]
    belt_mask = (belt_sub[:, :, 0] < 245) | (belt_sub[:, :, 1] < 245) | (belt_sub[:, :, 2] < 245)
    belt_colors = np.zeros_like(belt_sub)
    belt_colors[:, :] = (245, 196, 30)          # gold outer
    belt_colors[18:58, :] = (14, 138, 78)       # emerald center band
    belt_colors[14:18, :] = (252, 252, 250)     # white micro-pinstripe
    belt_colors[58:62, :] = (252, 252, 250)     # white micro-pinstripe
    belt_sub[belt_mask] = belt_colors[belt_mask]

    # 8. Roof front cap (665..810, 1600..2045) -> vibrant crimson red!
    rc_sub = arr[1600:2045, 665:810]
    rc_mask = (rc_sub[:, :, 0] > 140) & (rc_sub[:, :, 1] > 90) & (rc_sub[:, :, 2] < 140)
    fill_crimson(665, 1600, 810, 2045, mask=rc_mask)

    # 9. Side mirror backs (0..185, 690..1138) -> vibrant crimson red!
    mb_sub = arr[690:1138, 0:185]
    mb_mask = (mb_sub[:, :, 0] > 120) & (mb_sub[:, :, 1] > 80) & (mb_sub[:, :, 2] < 130)
    fill_crimson(0, 690, 185, 1138, mask=mb_mask)

    # 10. Draw crisp Sri Lankan emerald & gold taxi stripes + lettering onto side & front cowl
    out_img = Image.fromarray(arr, mode="RGB")
    draw = ImageDraw.Draw(out_img)

    # Side lower body emerald + gold racing stripes & symmetric Sri Lankan gold diamond filigree
    draw.rectangle([5, 1720, 645, 1732], fill=(245, 196, 30))   # gold upper pinstripe
    draw.rectangle([5, 1732, 645, 1738], fill=(252, 252, 250))  # white micro-stripe
    draw.rectangle([5, 1738, 645, 1796], fill=(14, 138, 78))    # lush Sri Lankan emerald band
    draw.rectangle([5, 1796, 645, 1802], fill=(252, 252, 250))  # white micro-stripe
    draw.rectangle([5, 1802, 645, 1824], fill=(245, 196, 30))   # gold lower band
    for dx in range(45, 620, 72):
        draw.polygon([(dx, 1748), (dx + 16, 1767), (dx, 1786), (dx - 16, 1767)], fill=(245, 196, 30), outline=(255, 248, 210))
        draw.ellipse([dx - 4, 1763, dx + 4, 1771], fill=(209, 29, 39))
    draw.rectangle([5, 1656, 645, 1666], fill=(245, 196, 30))   # upper gold trim line
    draw.rectangle([5, 1878, 645, 1888], fill=(245, 196, 30))   # lower gold trim line

    # Front lower cowl emerald + gold beltline accent near windshield base
    draw.rectangle([830, 1555, 1595, 1567], fill=(245, 196, 30))
    draw.rectangle([830, 1567, 1595, 1598], fill=(14, 138, 78))
    draw.rectangle([830, 1598, 1595, 1612], fill=(245, 196, 30))

    # Rear engine panel emerald + gold accent stripe below top trim
    draw.rectangle([895, 1228, 1445, 1244], fill=(14, 138, 78))
    draw.rectangle([895, 1244, 1445, 1256], fill=(245, 196, 30))

    out_img.save(TEX_DIR / "tuktuk_livery_albedo.png", format="PNG", optimize=True)
    return out_img


def import_user_tuktuk_glb(src_path: Path, scale: float = 0.88) -> dict[str, tuple[float, float, float]]:
    """Convert user-provided Sketchfab tuk-tuk GLB into game-ready Sri Lankan bajaj_re_tuktuk.glb.

    - Rotates 180 deg around Y so the single front wheel & headlight face -Z.
    - Centers X and Z around 0 and shifts tire bottoms to exact Y = 0.0.
    - Scales by `scale` (~0.88x) to match Bajaj RE proportions (~1.45m W x 1.74m H x 2.61m L).
    - Repaints body albedo from Indian Delhi green/black to vibrant Sri Lankan crimson/emerald/gold
      metered-taxi livery and lightens/details the inner cockpit apron.
    - Removes the two obtrusive vertical black windshield bars from Object_19.
    - Attaches sculpted front/rear 'WP AAE-7291' license plates, curved 'METER TAXI - HIRE'
      upper windshield visor banner, and raised glowing green digital fare meter housing.
    - Splits the 3 wheels into named axle-centered nodes: Wheel_F, Wheel_RL, Wheel_RR.
    - Names the handlebar node SteeringWheel centered at its steering pivot.
    """
    TEX_DIR.mkdir(parents=True, exist_ok=True)
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    print(f"[build_tuktuk] Importing & Sri-Lanka-localizing tuk-tuk GLB: {src_path}")

    # Generate crisp Sri Lankan detail textures
    visor_img = generate_visor_sticker_texture()
    plate_f_img = generate_license_plate_texture(rear=False)
    plate_r_img = generate_license_plate_texture(rear=True)
    meter_img = generate_dashboard_meter_texture()

    src_scene = trimesh.load(str(src_path))
    rot_y_180 = trimesh.transformations.rotation_matrix(math.pi, [0.0, 1.0, 0.0])

    # 1. Transform all geometries to world space + 180-deg Y rotation to compute global bounds
    world_meshes: dict[str, trimesh.Trimesh] = {}
    all_pts = []
    for node_name in src_scene.graph.nodes_geometry:
        xf, geom_name = src_scene.graph[node_name]
        g = src_scene.geometry[geom_name]
        m = trimesh.Trimesh(
            vertices=trimesh.transform_points(g.vertices, rot_y_180 @ xf),
            faces=g.faces.copy(),
            process=False,
        )
        if hasattr(g.visual, "uv") and g.visual.uv is not None:
            m.visual = TextureVisuals(
                uv=np.asarray(g.visual.uv, dtype=np.float32).copy(),
                material=g.visual.material,
            )
        else:
            m.visual = g.visual.copy()
        world_meshes[geom_name] = m
        all_pts.append(m.vertices)

    all_pts_arr = np.vstack(all_pts)
    x_mid = 0.5 * float(all_pts_arr[:, 0].min() + all_pts_arr[:, 0].max())
    y_min = float(all_pts_arr[:, 1].min())
    z_mid = 0.5 * float(all_pts_arr[:, 2].min() + all_pts_arr[:, 2].max())

    # Apply centering, floor alignment (Y=0.0), and gentle scaling
    for m in world_meshes.values():
        v = m.vertices.copy()
        v[:, 0] = (v[:, 0] - x_mid) * scale
        v[:, 1] = (v[:, 1] - y_min) * scale
        v[:, 2] = (v[:, 2] - z_mid) * scale
        m.vertices = v

    # 2. Extract original 2048x2048 atlas and repaint to vibrant Sri Lankan taxi livery
    orig_tex = None
    for m in world_meshes.values():
        mat = getattr(m.visual, "material", None)
        if mat is not None and getattr(mat, "baseColorTexture", None) is not None:
            orig_tex = mat.baseColorTexture
            break
    shared_tex = _repaint_user_tuktuk_albedo(orig_tex) if orig_tex is not None else None

    mat_map: dict[str, PBRMaterial] = {
        "body": PBRMaterial(
            name="body",
            baseColorTexture=shared_tex,
            baseColorFactor=[1.0, 1.0, 1.0, 1.0],
            metallicFactor=0.14,
            roughnessFactor=0.30,
            doubleSided=True,
        ),
        "tyre": PBRMaterial(
            name="tyre",
            baseColorTexture=shared_tex,
            baseColorFactor=[1.0, 1.0, 1.0, 1.0],
            metallicFactor=0.0,
            roughnessFactor=0.86,
            doubleSided=True,
        ),
        "cloth": PBRMaterial(
            name="cloth",
            baseColorTexture=shared_tex,
            baseColorFactor=[1.0, 1.0, 1.0, 1.0],
            metallicFactor=0.0,
            roughnessFactor=0.95,
            doubleSided=True,
        ),
        "glass": PBRMaterial(
            name="glass",
            baseColorFactor=[0.12, 0.18, 0.28, 0.20],
            metallicFactor=0.05,
            roughnessFactor=0.06,
            alphaMode="BLEND",
            doubleSided=True,
        ),
        "HeadlightEmissive": PBRMaterial(
            name="HeadlightEmissive",
            baseColorFactor=[0.98, 0.96, 0.88, 1.0],
            metallicFactor=0.05,
            roughnessFactor=0.10,
            emissiveFactor=[0.98, 0.92, 0.72],
            doubleSided=True,
        ),
        "RedTaillight": PBRMaterial(
            name="RedTaillight",
            baseColorFactor=[0.84, 0.10, 0.10, 1.0],
            metallicFactor=0.05,
            roughnessFactor=0.22,
            emissiveFactor=[0.88, 0.08, 0.06],
            doubleSided=True,
        ),
        "AmberLamp": PBRMaterial(
            name="AmberLamp",
            baseColorFactor=[0.96, 0.56, 0.08, 1.0],
            metallicFactor=0.05,
            roughnessFactor=0.22,
            emissiveFactor=[0.88, 0.46, 0.04],
            doubleSided=True,
        ),
    }

    # New Sri Lankan detail materials
    mat_visor = make_pbr_mat(
        "VisorSticker",
        image=visor_img,
        metallic=0.04,
        roughness=0.35,
        emissive_image=visor_img,
        emissive_factor=[0.30, 0.30, 0.30],
        double_sided=False,
    )
    mat_visor_back = make_pbr_mat("VisorBacking", rgba=(14, 72, 42, 255), metallic=0.04, roughness=0.62, double_sided=True)
    mat_plate_f = make_pbr_mat("LicensePlateFront", image=plate_f_img, metallic=0.08, roughness=0.34, double_sided=True)
    mat_plate_r = make_pbr_mat("LicensePlateRear", image=plate_r_img, metallic=0.08, roughness=0.34, double_sided=True)
    mat_meter = make_pbr_mat(
        "DashboardFareMeter",
        image=meter_img,
        metallic=0.05,
        roughness=0.24,
        emissive_image=meter_img,
        emissive_factor=[0.82, 0.98, 0.84],
        double_sided=True,
    )
    mat_housing = make_pbr_mat("MeterHousing", rgba=(46, 52, 60, 255), metallic=0.22, roughness=0.48, double_sided=True)
    mat_gold_trim = make_pbr_mat("MeterGoldTrim", rgba=(242, 194, 34, 255), metallic=0.35, roughness=0.32, double_sided=True)

    for m in world_meshes.values():
        old_mat = getattr(m.visual, "material", None)
        mname = getattr(old_mat, "name", None)
        if mname in mat_map:
            if hasattr(m.visual, "uv") and m.visual.uv is not None:
                m.visual = TextureVisuals(uv=m.visual.uv, material=mat_map[mname])
            else:
                m.visual = TextureVisuals(
                    uv=np.zeros((len(m.vertices), 2), dtype=np.float32),
                    material=mat_map[mname],
                )

    out_scene = trimesh.Scene()
    wheel_centers: dict[str, tuple[float, float, float]] = {}

    # 3. Split wheels (Object_5 = tires, Object_6 = rims) into Wheel_F, Wheel_RL, Wheel_RR
    tire_mesh = world_meshes.pop("Object_5")
    rim_mesh = world_meshes.pop("Object_6")
    tire_fc = tire_mesh.triangles_center
    rim_fc = rim_mesh.triangles_center

    wheel_masks = [
        ("Wheel_F",  tire_fc[:, 2] < 0.0,  rim_fc[:, 2] < 0.0),
        ("Wheel_RL", (tire_fc[:, 2] >= 0.0) & (tire_fc[:, 0] < 0.0), (rim_fc[:, 2] >= 0.0) & (rim_fc[:, 0] < 0.0)),
        ("Wheel_RR", (tire_fc[:, 2] >= 0.0) & (tire_fc[:, 0] >= 0.0), (rim_fc[:, 2] >= 0.0) & (rim_fc[:, 0] >= 0.0)),
    ]
    for w_name, t_mask, r_mask in wheel_masks:
        t_sub = _extract_submesh_preserve_uv(tire_mesh, t_mask)
        r_sub = _extract_submesh_preserve_uv(rim_mesh, r_mask)
        w_center = 0.5 * (t_sub.bounds[0] + t_sub.bounds[1])
        t_sub.vertices = t_sub.vertices - w_center
        r_sub.vertices = r_sub.vertices - w_center
        xf = trimesh.transformations.translation_matrix(w_center)
        out_scene.add_geometry(t_sub, node_name=w_name, geom_name=f"{w_name}_Tire", transform=xf)
        out_scene.add_geometry(r_sub, node_name=f"{w_name}_Rim", geom_name=f"{w_name}_Rim", parent_node_name=w_name)
        wheel_centers[w_name] = (float(w_center[0]), float(w_center[1]), float(w_center[2]))
        print(f"  -> {w_name}: center=({w_center[0]:+.3f}, {w_center[1]:+.3f}, {w_center[2]:+.3f}), ext={np.round(t_sub.extents, 3)}")

    # 4. Name handlebar (Object_10) as SteeringWheel pivoted at its center
    if "Object_10" in world_meshes:
        hb_mesh = world_meshes.pop("Object_10")
        hb_center = 0.5 * (hb_mesh.bounds[0] + hb_mesh.bounds[1])
        hb_mesh.vertices = hb_mesh.vertices - hb_center
        hb_xf = trimesh.transformations.translation_matrix(hb_center)
        out_scene.add_geometry(hb_mesh, node_name="SteeringWheel", geom_name="SteeringWheel", transform=hb_xf)
        print(f"  -> SteeringWheel: center=({hb_center[0]:+.3f}, {hb_center[1]:+.3f}, {hb_center[2]:+.3f})")

    # 4b. Extract bindable Headlights lens disc from Object_8 (front lamp lens at z ~ -1.213)
    if "Object_8" in world_meshes:
        obj8 = world_meshes["Object_8"]
        from scipy.sparse import csr_matrix
        from scipy.sparse.csgraph import connected_components

        edges8 = obj8.edges
        n8 = len(obj8.vertices)
        adj8 = csr_matrix((np.ones(len(edges8)), (edges8[:, 0], edges8[:, 1])), shape=(n8, n8))
        nc8, labels8 = connected_components(adj8, directed=False)
        hl_face_mask = np.zeros(len(obj8.faces), dtype=bool)
        for comp_i in range(nc8):
            v_mask = labels8 == comp_i
            pts = obj8.vertices[v_mask]
            if len(pts) < 3:
                continue
            bmin, bmax = pts.min(axis=0), pts.max(axis=0)
            ctr = 0.5 * (bmin + bmax)
            ext = bmax - bmin
            if ctr[2] < -1.20 and ctr[1] > 0.50 and ext[2] < 0.02:
                hl_face_mask |= v_mask[obj8.faces].all(axis=1)
        if hl_face_mask.any():
            hl_mesh = _extract_submesh_preserve_uv(obj8, hl_face_mask)
            apply_solid_mat(hl_mesh, mat_map["HeadlightEmissive"])
            out_scene.add_geometry(hl_mesh, node_name="Headlights", geom_name="Headlights")
            world_meshes["Object_8"] = _extract_submesh_preserve_uv(obj8, ~hl_face_mask)
            print(f"  -> Headlights: faces={int(hl_face_mask.sum())}, bounds={np.round(hl_mesh.bounds, 3).tolist()}")

    # 4c. Extract bindable Rear_Taillights (red lower rear pods) & Amber_Indicators (front + upper rear amber pods) from Object_14
    if "Object_14" in world_meshes:
        obj14 = world_meshes["Object_14"]
        fc14 = obj14.triangles_center
        rear_red_mask = (fc14[:, 2] > 1.25) & (fc14[:, 1] <= 0.70)
        amber_mask = (fc14[:, 2] < -0.75) | ((fc14[:, 2] > 1.25) & (fc14[:, 1] > 0.70))
        if rear_red_mask.any():
            tl_mesh = _extract_submesh_preserve_uv(obj14, rear_red_mask)
            apply_solid_mat(tl_mesh, mat_map["RedTaillight"])
            out_scene.add_geometry(tl_mesh, node_name="Rear_Taillights", geom_name="Rear_Taillights")
            print(f"  -> Rear_Taillights: faces={int(rear_red_mask.sum())}")
        if amber_mask.any():
            amb_mesh = _extract_submesh_preserve_uv(obj14, amber_mask)
            apply_solid_mat(amb_mesh, mat_map["AmberLamp"])
            out_scene.add_geometry(amb_mesh, node_name="Amber_Indicators", geom_name="Amber_Indicators")
            print(f"  -> Amber_Indicators: faces={int(amber_mask.sum())}")
        rem14_mask = ~(rear_red_mask | amber_mask)
        if rem14_mask.any():
            world_meshes["Object_14"] = _extract_submesh_preserve_uv(obj14, rem14_mask)
        else:
            world_meshes.pop("Object_14")

    # 4d. Remove the two obtrusive vertical black windshield bars from Object_19
    if "Object_19" in world_meshes:
        obj19 = world_meshes["Object_19"]
        from scipy.sparse import csr_matrix
        from scipy.sparse.csgraph import connected_components

        edges19 = obj19.edges
        n19 = len(obj19.vertices)
        adj19 = csr_matrix((np.ones(len(edges19)), (edges19[:, 0], edges19[:, 1])), shape=(n19, n19))
        nc19, labels19 = connected_components(adj19, directed=False)
        bar_face_mask = np.zeros(len(obj19.faces), dtype=bool)
        for comp_i in range(nc19):
            v_mask = labels19 == comp_i
            pts = obj19.vertices[v_mask]
            if len(pts) < 3:
                continue
            bmin, bmax = pts.min(axis=0), pts.max(axis=0)
            ctr = 0.5 * (bmin + bmax)
            ext = bmax - bmin
            # Vertical bars sit at |X| ~ 0.23, narrow in X (<0.12m), tall in Y (>0.35m)
            if 0.14 < abs(ctr[0]) < 0.32 and ext[0] < 0.12 and ext[1] > 0.35:
                bar_face_mask |= v_mask[obj19.faces].all(axis=1)
        if bar_face_mask.any():
            world_meshes["Object_19"] = _extract_submesh_preserve_uv(obj19, ~bar_face_mask)
            print(f"  -> Removed {int(bar_face_mask.sum())} vertical windshield bar faces from Object_19")

    # 4e. Attach sculpted Sri Lankan Western Province license plates ('WP AAE-7291')
    # Front white plate mounted on front nose cowl just above headlight
    pf_back = make_chamfered_box(0.0, 0.0, +0.006, 0.30, 0.082, 0.010, bevel=0.004)
    apply_solid_mat(pf_back, mat_housing)
    pf_face = make_box(0.0, 0.0, 0.0, 0.285, 0.072, 0.006)
    apply_front_back_uv(pf_face, mat_plate_f, -0.1425, +0.1425, -0.036, +0.036, flip_u=True)
    pf_xf = trimesh.transformations.translation_matrix([0.0, 0.80, -0.985]) @ trimesh.transformations.rotation_matrix(math.radians(-6.0), [1, 0, 0])
    out_scene.add_geometry(pf_back, node_name="License_Plate_Front_Frame", geom_name="License_Plate_Front_Frame", transform=pf_xf)
    out_scene.add_geometry(pf_face, node_name="License_Plate_Front", geom_name="License_Plate_Front", transform=pf_xf)

    # Rear yellow plate mounted prominently centered above rear silver bumper
    pr_back = make_chamfered_box(0.0, 0.0, -0.006, 0.355, 0.094, 0.010, bevel=0.004)
    apply_solid_mat(pr_back, mat_housing)
    pr_face = make_box(0.0, 0.0, 0.0, 0.34, 0.084, 0.006)
    apply_front_back_uv(pr_face, mat_plate_r, -0.17, +0.17, -0.042, +0.042, flip_u=False)
    pr_xf = trimesh.transformations.translation_matrix([0.0, 0.37, +1.282])
    out_scene.add_geometry(pr_back, node_name="License_Plate_Rear_Frame", geom_name="License_Plate_Rear_Frame", transform=pr_xf)
    out_scene.add_geometry(pr_face, node_name="License_Plate_Rear", geom_name="License_Plate_Rear", transform=pr_xf)

    # 4f. Attach curved upper windshield visor banner ('METER TAXI - HIRE' on exterior -Z face,
    #     clean dark-emerald sun-strip backing on interior +Z face so Cam 1 has no mirrored text)
    n_vseg = 12
    xs_v = np.linspace(-0.425, +0.425, n_vseg + 1)
    visor_verts = []
    visor_uvs = []
    visor_faces = []
    vback_verts = []
    vback_faces = []
    for i, vx in enumerate(xs_v):
        u_val = 1.0 - (i / n_vseg)  # reads left-to-right from front (-Z)
        curve_z = 0.028 * ((vx / 0.425) ** 2)
        y_top = 1.535 - 0.016 * ((vx / 0.425) ** 2)
        y_bot = y_top - 0.110
        z_top = -0.732 + curve_z
        z_bot = z_top - 0.042  # matches windshield ~22 deg rake, sits proud of glass & below roof brow
        visor_verts.append([vx, y_bot, z_bot])
        visor_verts.append([vx, y_top, z_top])
        visor_uvs.append([u_val, 0.0])
        visor_uvs.append([u_val, 1.0])
        vback_verts.append([vx, y_bot, z_bot + 0.004])
        vback_verts.append([vx, y_top, z_top + 0.004])
        if i < n_vseg:
            b = i * 2
            # Outward (-Z) winding for exterior visor sticker
            visor_faces.append([b, b + 3, b + 2])
            visor_faces.append([b, b + 1, b + 3])
            # Inward (+Z) backing strip
            vback_faces.append([b, b + 2, b + 3])
            vback_faces.append([b, b + 3, b + 1])
    visor_mesh = trimesh.Trimesh(
        vertices=np.array(visor_verts, dtype=np.float64),
        faces=np.array(visor_faces, dtype=np.int64),
        process=False,
    )
    visor_mesh.visual = TextureVisuals(uv=np.array(visor_uvs, dtype=np.float32), material=mat_visor)
    out_scene.add_geometry(visor_mesh, node_name="Windshield_Visor_Banner", geom_name="Windshield_Visor_Banner")
    vback_mesh = trimesh.Trimesh(
        vertices=np.array(vback_verts, dtype=np.float64),
        faces=np.array(vback_faces, dtype=np.int64),
        process=False,
    )
    apply_solid_mat(vback_mesh, mat_visor_back)
    out_scene.add_geometry(vback_mesh, node_name="Windshield_Visor_Backing", geom_name="Windshield_Visor_Backing")

    # 4g. Attach sculpted raised dashboard digital fare-meter housing + glowing green meter face
    # Positioned on the dash shelf right behind the handlebar (Z=-0.805, Y=1.095) tilted -14 deg toward Cam 1
    meter_xf = trimesh.transformations.translation_matrix([0.0, 1.095, -0.805]) @ trimesh.transformations.rotation_matrix(math.radians(-14.0), [1, 0, 0])
    meter_housing_parts = [
        make_chamfered_box(0.0, 0.0, -0.042, 0.43, 0.175, 0.088, bevel=0.014),  # main meter console box
        make_chamfered_box(0.0, +0.090, -0.025, 0.44, 0.018, 0.115, bevel=0.006),  # top anti-glare sun hood
        make_chamfered_box(0.0, -0.098, -0.040, 0.24, 0.036, 0.060, bevel=0.008),  # dash mounting pedestal
    ]
    meter_housing = apply_solid_mat(trimesh.util.concatenate(meter_housing_parts), mat_housing)
    out_scene.add_geometry(meter_housing, node_name="Dashboard_Console", geom_name="Dashboard_Console", transform=meter_xf)

    # Gold bezel trim around the fare meter display
    meter_bezel = apply_solid_mat(make_chamfered_box(0.0, 0.0, +0.001, 0.402, 0.154, 0.008, bevel=0.003), mat_gold_trim)
    out_scene.add_geometry(meter_bezel, node_name="Dashboard_Meter_Bezel", geom_name="Dashboard_Meter_Bezel", transform=meter_xf)

    # Glowing green digital fare meter + analog speedo face (+Z facing driver)
    meter_face = make_box(0.0, 0.0, +0.006, 0.386, 0.142, 0.004)
    apply_front_back_uv(meter_face, mat_meter, -0.193, +0.193, -0.071, +0.071, flip_u=False)
    out_scene.add_geometry(meter_face, node_name="Dashboard_Fare_Meter", geom_name="Dashboard_Fare_Meter", transform=meter_xf)

    # 5. Add all remaining body/canopy/windshield/interior meshes
    for gname, m in world_meshes.items():
        out_scene.add_geometry(m, node_name=gname, geom_name=gname)

    print(f"[build_tuktuk] Exporting Sri-Lankanized GLB -> {MODEL_PATH} ...")
    out_scene.export(str(MODEL_PATH), file_type="glb")

    # 6. Deduplicate identical embedded PNG images in GLB if trimesh exported multiple copies
    gltf = pygltflib.GLTF2().load(str(MODEL_PATH))
    if len(gltf.images) > 1:
        blob = gltf.binary_blob()
        img_hashes: dict[bytes, int] = {}
        remap: dict[int, int] = {}
        for idx, img in enumerate(gltf.images):
            bv = gltf.bufferViews[img.bufferView]
            data = blob[bv.byteOffset : bv.byteOffset + bv.byteLength]
            if data in img_hashes:
                remap[idx] = img_hashes[data]
            else:
                img_hashes[data] = idx
                remap[idx] = idx
        if len(img_hashes) < len(gltf.images):
            for tex in gltf.textures:
                if tex.source in remap:
                    tex.source = remap[tex.source]
            for idx, img in enumerate(gltf.images):
                target_idx = remap[idx]
                if idx != target_idx:
                    img.bufferView = gltf.images[target_idx].bufferView
    for mat in gltf.materials:
        mat.doubleSided = (mat.name != "VisorSticker")
        if mat.name == "glass":
            mat.alphaMode = "BLEND"
        elif mat.name == "VisorSticker":
            mat.emissiveFactor = [0.30, 0.30, 0.30]
        elif mat.name == "DashboardFareMeter":
            mat.emissiveFactor = [0.82, 0.98, 0.84]
        elif mat.name == "HeadlightEmissive":
            mat.emissiveFactor = [0.98, 0.92, 0.72]
        elif mat.name == "RedTaillight":
            mat.emissiveFactor = [0.88, 0.08, 0.06]
        elif mat.name == "AmberLamp":
            mat.emissiveFactor = [0.88, 0.46, 0.04]
    gltf.save(str(MODEL_PATH))
    print(f"[build_tuktuk] Done! Exported {MODEL_PATH.name} ({MODEL_PATH.stat().st_size / 1024:.1f} KB)")
    return wheel_centers


if __name__ == "__main__":
    if USER_TUKTUK_GLB.exists():
        import_user_tuktuk_glb(USER_TUKTUK_GLB, scale=0.88)
    else:
        build_tuktuk()
