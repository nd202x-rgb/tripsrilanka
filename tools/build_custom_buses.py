#!/usr/bin/env python3
"""Generate three original, procedural modified Sri Lankan private buses.

Outputs high-detail sculpted GLB vehicles plus deterministic PBR/livery texture
sets.  The mesh construction intentionally follows the proven Ashok Leyland
Viking authoring contract in ``build_private_bus.py``: forward -Z, up +Y,
right-hand drive (+X), tire contact patches at Y=0, and bindable wheel/door /
light/steering node names.
"""
from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pygltflib
import trimesh
from PIL import Image, ImageDraw, ImageFilter
from trimesh.visual.texture import TextureVisuals

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_private_bus import (  # noqa: E402
    FONT_INDIC_BOLD,
    FONT_MONO_BOLD,
    FONT_SANS,
    FONT_SANS_BOLD,
    apply_front_back_uv,
    apply_side_livery_uv,
    apply_solid_mat,
    draw_centered_text,
    load_font,
    make_box,
    make_chamfered_box,
    make_cylinder_between,
    make_loft_profile,
    make_pbr_mat,
    make_quad,
    make_sculpted_tire_and_rim,
    make_wheel_arch_trim,
)

from build_mint_bus_hybrid import prepare_regional_shell  # noqa: E402

HYBRID_SHELL_METADATA: dict[str, dict[str, object]] = {}

# The upright Mint scan is normalized to a 2.42 m service-body width.  The
# legacy curved-city-bus donor underneath is narrower (its glass plane is only
# about 2.24 m wide), which is useful for recessed glazing but wrong for paint
# films lying on the outer scan sheet metal.  Exterior livery/stripe ribbons use
# this plane so they do not clip in and out of the photogrammetric upright shell.
LANKA_SCAN_PAINT_SIDE_X = 1.224

# glTF baseColorFactor values are linear-light multipliers, while the color
# tuples used to author these procedural materials are familiar sRGB values.
# The imported helper historically copied sRGB/255 directly, which made black
# rubber read as brown-grey and skin/plastic read unnaturally pale in Godot.
# Wrap it locally (without editing the shared legacy bus generator) so every
# procedural solid-color material in this file uses physically correct linear
# factors.  Texture-based materials are untouched because PNG/sRGB textures are
# already decoded correctly by the renderer.
_IMPORTED_MAKE_PBR_MAT = make_pbr_mat


def srgb01_to_linear(v: float) -> float:
    v = max(0.0, min(1.0, float(v)))
    return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4


def linear_rgb255(rgb: tuple[int, int, int] | list[int], alpha: float = 1.0) -> list[float]:
    return [srgb01_to_linear(c / 255.0) for c in rgb[:3]] + [alpha]


def make_pbr_mat(*args, **kwargs):  # type: ignore[no-untyped-def]
    mat = _IMPORTED_MAKE_PBR_MAT(*args, **kwargs)
    if getattr(mat, "baseColorTexture", None) is None and getattr(mat, "baseColorFactor", None) is not None:
        f = list(mat.baseColorFactor)
        # trimesh exposes solid PBR colours as uint8 (0..255), but as floats
        # (0..1) for a few already-patched materials.  Accept both conventions.
        srgb = [(float(c) / 255.0 if float(c) > 1.0 else float(c)) for c in f[:3]]
        alpha = (float(f[3]) / 255.0 if len(f) > 3 and float(f[3]) > 1.0 else (float(f[3]) if len(f) > 3 else 1.0))
        mat.baseColorFactor = [srgb01_to_linear(srgb[0]), srgb01_to_linear(srgb[1]), srgb01_to_linear(srgb[2]), alpha]
    return mat


REPO_ROOT = Path(__file__).resolve().parent.parent
VEHICLE_DIR = REPO_ROOT / "assets" / "models" / "vehicles"
TEXTURE_ROOT = REPO_ROOT / "assets" / "textures" / "vehicles" / "custom_buses"

# Noto Sans Tamil (OFL-1.1, commercially permissive — license copy in tools/fonts/)
# provides true Tamil Unicode glyphs for the trilingual LED destination boards.
FONT_TAMIL_BOLD = str(Path(__file__).resolve().parent / "fonts" / "NotoSansTamil-Bold.ttf")


def draw_trilingual_centered(draw: ImageDraw.ImageDraw, cx: float, cy: float,
                             sinhala_text: str, tamil_text: str,
                             fill: tuple[int, int, int], stroke_width: int,
                             stroke_fill: tuple[int, int, int], size: int = 34) -> None:
    """Draw centered mixed-script Sinhala+Tamil text with correct per-script fonts."""
    f_indic = load_font(FONT_INDIC_BOLD, size)
    f_tamil = load_font(FONT_TAMIL_BOLD, size)
    sep = "  |  "
    parts = [(sinhala_text, f_indic), (sep, f_indic), (tamil_text, f_tamil)]
    widths = [draw.textlength(t, font=f) for t, f in parts]
    x = cx - sum(widths) / 2.0
    for (t, f), w in zip(parts, widths):
        draw.text((x, cy), t, font=f, fill=fill, anchor="lm",
                  stroke_width=stroke_width, stroke_fill=stroke_fill)
        x += w


@dataclass(frozen=True)
class BusTheme:
    key: str
    title: str
    route_text: str
    sub_text: str
    sinhala_sub: str
    tamil_sub: str
    plate: str
    seed: int
    base_a: tuple[int, int, int]
    base_b: tuple[int, int, int]
    accent: tuple[int, int, int]
    accent2: tuple[int, int, int]
    accent3: tuple[int, int, int]
    roof: tuple[int, int, int]
    metallic: float
    roughness: float
    led_colors: tuple[tuple[int, int, int], tuple[int, int, int]]


THEMES = [
    BusTheme(
        key="silver_arrow_bus",
        title="LANKA ASHOK 187",
        route_text="187 COLOMBO - NEGOMBO",
        sub_text="කොළඹ - මීගමුව  |  கொழும்பு - நீர்கொழும்பு",
        sinhala_sub="කොළඹ - මීගමුව",
        tamil_sub="கொழும்பு - நீர்கொழும்பு",
        plate="SA-1871",
        seed=1871,
        # Exposure-safe warm off-white Lanka Ashok service paint over a deep
        # blue lower band.  The values are deliberately below paper white so
        # golden-hour highlights retain panel/rivet detail instead of clipping.
        base_a=(198, 208, 214),
        base_b=(18, 82, 154),
        accent=(22, 94, 190),
        accent2=(0, 142, 210),
        accent3=(238, 244, 246),
        roof=(190, 199, 205),
        # Real painted sheet metal is dielectric; round-11 uses low metallic
        # plus the glTF clearcoat extension instead of colored-metal plastic.
        metallic=0.035,
        roughness=0.30,
        led_colors=((255, 190, 34), (240, 244, 238)),
    ),
    BusTheme(
        key="emerald_express_bus",
        title="LANKA STAR EXPRESS",
        route_text="240 LANKA STAR EXPRESS",
        sub_text="කොළඹ - ගම්පහ  |  கொழும்பு - கம்பஹா",
        sinhala_sub="කොළඹ - ගම්පහ",
        tamil_sub="கொழும்பு - கம்பஹா",
        plate="ND-8652",
        seed=2408,
        base_a=(18, 122, 70),
        base_b=(3, 52, 38),
        accent=(238, 180, 35),
        accent2=(198, 32, 104),
        accent3=(0, 174, 196),
        roof=(12, 88, 56),
        metallic=0.045,
        roughness=0.22,
        led_colors=((108, 255, 52), (220, 60, 255)),
    ),
    BusTheme(
        key="crimson_royal_bus",
        title="S.L.T.B. SUPERIOR SERVICE",
        route_text="01 COLOMBO - NEGOMBO",
        sub_text="කොළඹ - මීගමුව  |  கொழும்பு - நீர்கொழும்பு",
        sinhala_sub="කොළඹ - මීගමුව",
        tamil_sub="கொழும்பு - நீர்கொழும்பு",
        plate="NC-9901",
        seed=9901,
        base_a=(154, 22, 27),
        base_b=(106, 12, 18),
        accent=(232, 170, 35),
        accent2=(238, 216, 150),
        accent3=(238, 238, 226),
        roof=(132, 16, 22),
        metallic=0.04,
        roughness=0.32,
        led_colors=((255, 190, 34), (255, 68, 28)),
    ),
]


def tube_polyline(points: list[np.ndarray], radius: float, sections: int = 8) -> trimesh.Trimesh:
    pieces = []
    for a, b in zip(points[:-1], points[1:]):
        pieces.append(make_cylinder_between(np.asarray(a), np.asarray(b), radius, sections))
    return trimesh.util.concatenate(pieces)


def composite_airbrush_polygon(img: Image.Image, points: list[tuple[float, float]], color: tuple[int, ...]) -> Image.Image:
    """Composite one glossy airbrush shape with a soft halo and gently feathered core.

    The halo avoids the hard vector-decal look called out in graphics review while
    retaining enough saturated core color for 720p gameplay legibility.  All art is
    procedural geometry drawn at build time.
    """
    rgba = img.convert("RGBA")
    col = color[:3] + ((color[3] if len(color) > 3 else 230),)
    halo_src = Image.new("RGBA", img.size, (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo_src)
    hd.polygon(points, fill=col[:3] + (min(150, col[3] // 2),))
    halo = halo_src.filter(ImageFilter.GaussianBlur(13))
    core_src = Image.new("RGBA", img.size, (0, 0, 0, 0))
    cd = ImageDraw.Draw(core_src)
    cd.polygon(points, fill=col)
    core = core_src.filter(ImageFilter.GaussianBlur(1.6))
    out = Image.alpha_composite(Image.alpha_composite(rgba, halo), core)
    return out.convert("RGB")



def apply_paint_weathering(img: Image.Image, theme: BusTheme) -> Image.Image:
    """Bake restrained real-world paint/vinyl aging into the livery atlas.

    The procedural artwork remains original, but this pass removes the clean
    vector-decal read: orange-peel paint grain, broad clearcoat tonal variation,
    vertical wash streaks at panel breaks, chipped edges, rubber/road grime near
    the skirt and slightly polished high points.  All noise is deterministic
    per theme and generated at build time.
    """
    rng = np.random.default_rng(theme.seed + 910)
    w, h = img.size
    arr = np.asarray(img).astype(np.float32)

    # Multi-scale orange-peel / metallic-flake grain.  The coarse octave is
    # deliberately subtle; it reads as painted sheet-metal tension rather than
    # television static.
    coarse = rng.normal(0.0, 1.0, (64, 128)).astype(np.float32)
    coarse_img = Image.fromarray(np.clip(coarse * 28 + 128, 0, 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR)
    coarse_n = (np.asarray(coarse_img).astype(np.float32) - 128.0) / 28.0
    fine = rng.normal(0.0, 1.0, (h, w)).astype(np.float32)
    arr += (coarse_n[:, :, None] * 5.4) + (fine[:, :, None] * 1.8)

    # Horizontal clearcoat/brush variation, stronger on the silver bus but
    # present in every paint film.
    yy = np.arange(h, dtype=np.float32)[:, None]
    xx = np.arange(w, dtype=np.float32)[None, :]
    brush_strength = 4.8 if theme.key == "silver_arrow_bus" else 2.8
    brush = np.sin(yy * 0.115 + rng.normal(0, 0.025, (h, 1))) * brush_strength
    brush = brush + np.sin((xx / w) * math.pi * 2.0 + yy * 0.009) * 2.1
    arr += brush[:, :, None]

    # Grime is physically concentrated at the lower skirt and trailing lower
    # edges.  Blend toward a warm road-dust color, never a uniform black wash.
    yfrac = yy / float(h - 1)
    xnoise = rng.normal(0.0, 0.14, (1, w)).astype(np.float32)
    low = np.clip((yfrac - 0.62) / 0.38, 0.0, 1.0) ** 1.45
    streak_columns = 0.72 + 0.28 * np.sin(xx * 0.021 + rng.normal(0, .3)) + xnoise
    alpha = np.clip(low * streak_columns * 0.38, 0.0, 0.46)
    dust = np.array((88, 72, 52), dtype=np.float32)
    arr = arr * (1.0 - alpha[:, :, None]) + dust[None, None, :] * alpha[:, :, None]

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    draw = ImageDraw.Draw(img, "RGBA")

    # Vertical rain/wash streaks beginning around the window bottoms and panel
    # seams.  They are narrow, translucent and uneven rather than graphic lines.
    for sx in range(256, w, 256):
        for k in range(7):
            x = sx + int(rng.integers(-34, 35))
            y0 = int(rng.integers(360, 590))
            length = int(rng.integers(90, 390))
            width = int(rng.integers(1, 3))
            col = (30, 25, 20, int(rng.integers(13, 30)))
            draw.line([(x, y0), (x + int(rng.integers(-5, 6)), min(h, y0 + length))], fill=col, width=width)
            if k % 3 == 0:
                draw.line([(x + 1, y0 + 12), (x + 1, min(h, y0 + length // 2))], fill=(160, 132, 82, 15), width=1)

    # Paint chips and pin scratches concentrate along the lower panel edge and
    # vertical seams; tiny bright metal flecks keep them readable at 720p.
    for _ in range(285):
        x = int(rng.integers(8, w - 8))
        if rng.random() < 0.68:
            y = int(rng.integers(812, h - 12))
        else:
            y = int(rng.integers(470, 930))
            x = int(round(x / 256.0) * 256 + rng.integers(-5, 6)) % w
        rw = float(rng.uniform(0.55, 1.85)); rh = float(rng.uniform(0.38, 1.25))
        dark = (35, 30, 24, int(rng.integers(24, 66)))
        draw.ellipse([x - rw, y - rh, x + rw, y + rh], fill=dark)
        if rng.random() < .34:
            draw.point((x + 1, y), fill=(210, 214, 214, 95))
    for _ in range(150):
        x = int(rng.integers(0, w - 45)); y = int(rng.integers(430, 930))
        ln = int(rng.integers(8, 46))
        draw.line([(x, y), (x + ln, y + int(rng.integers(-2, 3)))], fill=(230, 230, 220, int(rng.integers(9, 27))), width=1)

    # Very broad warm/cool painted-metal tonal variation; avoids the perfectly
    # flat digital gradient while preserving livery legibility.  Round-3 final
    # grading additionally compresses the clean vinyl highlights and very
    # slightly binds saturated graphics into the underlying silver/coloured
    # paint film.  This is deliberately a physical paint-response treatment —
    # not removal of the Sri Lankan livery artwork.
    arr = np.asarray(img).astype(np.float32)
    broad_x = np.sin((xx / w) * math.pi * 2.0 + .55) * 5.2
    broad_y = np.cos((yy / h) * math.pi * 1.5) * 3.1
    arr += (broad_x + broad_y)[:, :, None]
    # Slight controlled desaturation and lower-panel shading keep bright cyan,
    # red and green graphics legible without reading as floating vector decals
    # clipped independently of the body paint.
    luma = arr[:, :, 0] * 0.2126 + arr[:, :, 1] * 0.7152 + arr[:, :, 2] * 0.0722
    arr = arr * 0.91 + luma[:, :, None] * 0.09
    vertical_response = 0.88 + 0.08 * (1.0 - yfrac) - 0.045 * low
    arr *= vertical_response[:, :, None]
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def shield_polygon(cx: float, cy: float, w: float, h: float) -> list[tuple[float, float]]:
    return [(cx - w / 2, cy + h * 0.36), (cx - w * 0.44, cy + h / 2), (cx + w * 0.44, cy + h / 2),
            (cx + w / 2, cy + h * 0.32), (cx + w * 0.34, cy - h * 0.18), (cx, cy - h / 2),
            (cx - w * 0.34, cy - h * 0.18)]


def generate_livery(theme: BusTheme, out_dir: Path) -> Image.Image:
    """Create an original deterministic 2048x1024 side livery atlas."""
    rng = np.random.default_rng(theme.seed)
    w, h = 2048, 1024
    y = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    arr = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        arr[:, :, c] = theme.base_a[c] * (1 - y) + theme.base_b[c] * y
    if theme.key == "silver_arrow_bus":
        # Fine horizontal brushed-metal scratches and broad anisotropic tonal bands.
        scratches = rng.normal(0.0, 3.8, (h, 1)) + 2.2 * np.sin((y * h) * 0.31 + rng.normal(0, 0.03, (h, 1)))
        arr += scratches[:, :, None] + 9.0 * np.sin(x * math.pi * 2.0)[:, :, None]
    elif theme.key == "emerald_express_bus":
        # Glossy green depth with subtle pearl flake and vertical airbrush haze.
        arr += rng.normal(0.0, 2.6, (h, w, 1)) + 13.0 * np.sin(x * math.pi * 4.0 + y * 2.0)[:, :, None]
    else:
        # Black-red heat gradient with faint mottled ceramic paint depth.
        arr += rng.normal(0.0, 2.8, (h, w, 1)) + 6.0 * np.sin((x * 3.0 + y) * math.pi * 2.0)[:, :, None]
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    draw = ImageDraw.Draw(img, "RGBA")

    # Shared roof cap and lower skirt architecture.
    draw.rectangle([0, 0, w, 172], fill=theme.roof + (255,))
    draw.rectangle([0, 172, w, 194], fill=theme.accent + (255,))
    draw.rectangle([0, 914, w, h], fill=(10, 12, 16, 255) if theme.key != "silver_arrow_bus" else (72, 82, 94, 255))
    draw.rectangle([0, 902, w, 914], fill=theme.accent + (255,))

    if theme.key == "silver_arrow_bus":
        # Layered electric-blue lightning arrows.  Coordinates echo a bolt rising
        # from the front wheel area into sharp arrowheads toward the rear.
        bolt = [(130, 850), (420, 720), (355, 715), (700, 565), (1010, 590), (850, 630),
                (1240, 500), (1730, 610), (1630, 520), (1930, 545), (1615, 730), (1710, 710),
                (1300, 850), (910, 760), (1000, 820), (610, 800), (500, 870)]
        for scale, col, wd in [(1.16, (230, 242, 255, 210), 0), (1.0, theme.accent2 + (238,), 0), (0.78, theme.accent + (245,), 0)]:
            cx, cy = 1024, 665
            pts = [(cx + (px - cx) * scale, cy + (py - cy) * scale) for px, py in bolt]
            img = composite_airbrush_polygon(img, pts, col)
            draw = ImageDraw.Draw(img, "RGBA")
        # Cyan glow pinstripes following both upper and lower bolt edges.
        draw.line(bolt + [bolt[0]], fill=(95, 238, 255, 235), width=7, joint="curve")
        # Bold electric-blue chevrons near the texture edges so the front fascia
        # (u~0.02) and rear cap (u~0.98) read as saturated arrow artwork instead
        # of washed-out bare silver.
        for edge_x, flip in ((0, False), (2048, True)):
            for layer, (col, inset) in enumerate([((0, 78, 255, 240), 0), ((0, 200, 255, 245), 34), ((240, 250, 255, 235), 66)]):
                chev = []
                for yy in range(470, 905, 6):
                    t = (yy - 470) / 435
                    spread = 95 - inset
                    xx = edge_x + ((-1 if flip else 1) * (18 + inset * 0.7 + spread * math.sin(t * math.pi)))
                    chev.append((xx, yy))
                draw.line(chev, fill=col, width=max(6, 40 - layer * 12), joint="curve")
        # Deep-blue contrast band along the lower skirt edge for extra read at distance.
        draw.rectangle([0, 864, w, 902], fill=(0, 58, 200, 235))
        draw.rectangle([0, 856, w, 866], fill=(0, 220, 255, 245))
        # Original scrollwork: nested sine/Bezier-like silver flourishes around the window band.
        for row, ybase in enumerate((245, 830)):
            for phase in (0, math.pi):
                pts = []
                for xx in range(40, 2010, 10):
                    u = (xx - 40) / 1970
                    yy = ybase + 24 * math.sin(u * math.pi * 14 + phase) + 9 * math.sin(u * math.pi * 31)
                    pts.append((xx, yy))
                draw.line(pts, fill=(248, 252, 255, 175), width=4)
                pts2 = [(xx, yy + 10 * math.sin((xx / 70.0) + phase)) for xx, yy in pts]
                draw.line(pts2, fill=(0, 194, 255, 150), width=2)
        # Small original Sri Lankan flag-inspired badge: maroon field, gold border,
        # simplified upright lion silhouette and four bo-leaf circles (not copied art).
        for bx in (185, 1815):
            draw.rounded_rectangle([bx, 610, bx + 138, 728], radius=10, fill=(246, 184, 38, 255), outline=(255, 244, 190), width=3)
            draw.rectangle([bx + 12, 620, bx + 126, 716], fill=(128, 20, 38, 255))
            draw.rectangle([bx + 84, 620, bx + 126, 716], fill=(18, 118, 58, 255))
            draw.rectangle([bx + 96, 620, bx + 126, 716], fill=(224, 106, 22, 255))
            # Stylized original lion-like pose built from ellipses/polygons.
            draw.ellipse([bx + 38, 650, bx + 74, 684], fill=(238, 174, 42, 255))
            draw.polygon([(bx + 63, 645), (bx + 80, 654), (bx + 69, 670), (bx + 56, 664)], fill=(238, 174, 42, 255))
            draw.line([bx + 68, 646, bx + 89, 626], fill=(238, 174, 42, 255), width=5)
            for lx, ly in ((18, 626), (18, 704), (80, 626), (80, 704)):
                draw.ellipse([bx + lx - 5, ly - 5, bx + lx + 5, ly + 5], outline=(238, 174, 42, 255), width=2)
        text_col = (20, 42, 66)
        shadow_col = (0, 210, 255)
    elif theme.key == "emerald_express_bus":
        # Feathered magenta/purple/cyan airbrush speed ribbons.
        for idx, (col, y0, amp, thick) in enumerate([
            ((214, 154, 38, 150), 720, 115, 82),
            ((178, 48, 42, 132), 655, 95, 58),
            ((0, 148, 166, 150), 785, 72, 27),
            ((255, 255, 255, 88), 615, 70, 13),
        ]):
            top, bot = [], []
            for xx in range(0, w + 1, 28):
                u = xx / w
                yy = y0 - amp * math.sin(u * math.pi * (1.25 + idx * 0.16) - 0.30 * idx) - 48 * u
                tt = thick * (0.55 + 0.45 * math.sin(u * math.pi))
                top.append((xx, yy - tt * 0.5))
                bot.append((xx, yy + tt * 0.5))
            img = composite_airbrush_polygon(img, top + list(reversed(bot)), col)
            draw = ImageDraw.Draw(img, "RGBA")
        # Halftone splatter dots clustered along the ribbons.
        for xx in range(170, 1970, 34):
            u = xx / w
            base_y = 685 - 80 * math.sin(u * math.pi * 1.4)
            for k in range(4):
                radius = 2 + ((xx + k * 11) % 17) * 0.35
                yy = base_y + (k - 1.5) * 24 + 14 * math.sin(xx * 0.021 + k)
                col = (218, 154, 44, 135) if k % 2 else (0, 154, 176, 135)
                draw.ellipse([xx - radius, yy - radius, xx + radius, yy + radius], fill=col)
        # Purple/black lower contrast skirt and grille-color strips.
        draw.rectangle([0, 850, w, 940], fill=(0, 48, 38, 220))
        draw.rectangle([0, 840, w, 852], fill=(0, 235, 255, 235))
        text_col = (4, 42, 20)
        shadow_col = (218, 154, 44)
    else:
        # Original layered gold/orange flame livery, sweeping backward into black.
        flame_bases = [(235, 820), (310, 725), (430, 795), (520, 665), (650, 748), (790, 610), (940, 710),
                       (1115, 594), (1265, 690), (1435, 560), (1600, 660), (1795, 540), (1935, 610)]
        for inset, col in [(0, (18, 8, 6, 230)), (16, theme.accent + (238,)), (34, theme.accent2 + (230,)), (52, (255, 230, 112, 215))]:
            poly = []
            for i, (px, py) in enumerate(flame_bases):
                poly.append((px, py + inset + 28 * math.sin(i * 1.7)))
                if i < len(flame_bases) - 1:
                    nx, ny = flame_bases[i + 1]
                    poly.append(((px + nx) / 2, min(py, ny) - 96 + inset * 0.55))
            poly += [(w, 930), (0, 930)]
            img = composite_airbrush_polygon(img, poly, col)
            draw = ImageDraw.Draw(img, "RGBA")
        # Gold pinstripe rails around windows and bottom edge.
        for yy in (230, 286, 878):
            draw.line([(0, yy), (w, yy)], fill=(255, 211, 70, 255), width=9)
            draw.line([(0, yy + 10), (w, yy + 10)], fill=(95, 38, 8, 180), width=3)
        # Stylized flame feathers on black lower rear.
        for xx in range(1260, 1990, 92):
            draw.polygon([(xx, 900), (xx + 66, 860), (xx + 46, 902), (xx + 84, 882), (xx + 60, 936)],
                         fill=(255, 100, 12, 180))
        text_col = (255, 222, 82)
        shadow_col = (30, 0, 0)

    # Round-7 corrective pass: the visible bus families are Sri Lankan Lanka
    # Ashok service/private buses, not fantasy curved coaches.  Repaint the
    # lower side atlas regions that previously carried lightning/flame vector
    # graphics, then draw restrained original service bands.  The later
    # weathering pass binds these bands into the paint film with grain, chips,
    # wash streaks and tonal variation.
    if theme.key == "silver_arrow_bus":
        draw.rectangle([0, 430, w, 914], fill=(198, 208, 214, 255))
        # Blue lower panel and two crisp but restrained horizontal stripes.
        draw.rectangle([0, 736, w, 914], fill=(22, 94, 190, 255))
        draw.rectangle([0, 704, w, 724], fill=(22, 94, 190, 255))
        draw.rectangle([0, 690, w, 698], fill=(0, 142, 210, 255))
        draw.rectangle([0, 724, w, 731], fill=(226, 232, 235, 230))
        # Slight front/rear vertical blue cab/end treatment typical of the
        # white-blue Lanka Ashok layout, without copying any photograph.
        draw.rectangle([0, 470, 72, 900], fill=(22, 94, 190, 235))
        draw.rectangle([1976, 470, w, 900], fill=(22, 94, 190, 235))
        text_col = (15, 42, 72)
        shadow_col = (218, 232, 238)
    elif theme.key == "crimson_royal_bus":
        # Even red service paint with cream/gold horizontal waist stripes and a
        # darker lower skirt.  No royal flames, crowns, shields or tiger stripes.
        draw.rectangle([0, 430, w, 914], fill=(132, 16, 22, 255))
        draw.rectangle([0, 598, w, 648], fill=(238, 216, 150, 255))
        draw.rectangle([0, 648, w, 660], fill=(232, 170, 35, 255))
        draw.rectangle([0, 586, w, 594], fill=(232, 170, 35, 255))
        draw.rectangle([0, 800, w, 914], fill=(88, 9, 14, 255))
        # Thin faded blue-grey service flash seen on many Sri Lankan public buses;
        # deliberately muted and weathered rather than a poster-like decal.
        draw.rectangle([0, 675, w, 688], fill=(68, 112, 154, 165))
        text_col = (238, 216, 150)
        shadow_col = (68, 4, 8)
    elif theme.key == "emerald_express_bus":
        # Add original geometric/private-bus corner flourishes over the existing
        # colorful ribbons.  Small repeated diamonds/circles evoke Sri Lankan
        # decorative sticker rhythm without reproducing any copyrighted artwork.
        for xx in range(90, 1980, 145):
            cy = 514 + 20 * math.sin(xx * .013)
            col = theme.accent if (xx // 145) % 2 else theme.accent2
            draw.polygon([(xx, cy - 17), (xx + 18, cy), (xx, cy + 17), (xx - 18, cy)], fill=col + (190,))
            draw.ellipse([xx - 6, cy - 6, xx + 6, cy + 6], fill=theme.accent3 + (210,))

    # Original lettering and route shields.
    f_title = load_font(FONT_SANS_BOLD, 68)
    f_sub = load_font(FONT_SANS_BOLD, 31)
    f_num = load_font(FONT_SANS_BOLD, 82)
    draw_centered_text(draw, 1024, 565, theme.title, f_title, text_col, 5, shadow_col)
    draw_centered_text(draw, 1024, 628, "COLOMBO  •  A3 EXPRESS  •  NEGOMBO", f_sub, theme.accent3 if theme.key != "crimson_royal_bus" else (255, 210, 86), 2, (8, 10, 16))
    number = "187" if "silver" in theme.key else ("240" if "emerald" in theme.key else "01")
    for bx in (332, 1716):
        draw.rounded_rectangle([bx - 105, 500, bx + 105, 618], radius=22, fill=theme.accent + (232,), outline=(255, 255, 255, 220), width=5)
        draw_centered_text(draw, bx, 559, number, f_num, (18, 22, 34) if theme.key != "crimson_royal_bus" else (80, 4, 10))

    # Fine original panel seams / rivet dots.
    for sx in range(256, w, 256):
        # Round-13: at 720p the round-12 hairline seams disappeared entirely,
        # leaving large flat vinyl planes.  Double the seam width and raise both
        # the shadow alpha and the bright rivet/pressed-metal catch-light while
        # keeping them physically narrow manufactured breaks.
        draw.line([sx, 470, sx, 980], fill=(0, 0, 0, 58), width=2)
        draw.line([sx + 2, 470, sx + 2, 980], fill=(228, 224, 214, 30), width=1)
        for yy in range(520, 960, 54):
            draw.ellipse([sx - 1, yy - 1, sx + 2, yy + 2], fill=(198, 192, 178, 62))

    img = apply_paint_weathering(img, theme)
    path = out_dir / "livery_albedo.png"
    img.save(path, optimize=True)
    return img


def generate_livery_pbr_maps(theme: BusTheme, out_dir: Path) -> tuple[Image.Image, Image.Image]:
    """Generate matching roughness/metallic and micro-normal maps for the livery.

    The albedo atlas alone inevitably reads as a flat printed vector decal in GL
    Compatibility.  These deterministic companion maps keep the artwork intact
    but make the paint film respond like layered vinyl/clearcoat: polished high
    panels, rougher dust accumulation near the skirt, slightly raised chrome /
    fluorescent vinyl strokes, and very shallow grooves at manufactured panel
    breaks.  The normal perturbation is deliberately small enough not to produce
    shimmering or cartoon embossing at gameplay distance.
    """
    rng = np.random.default_rng(theme.seed + 1204)
    # Half-resolution companion maps: UV scaling makes them cover the same
    # side panel while adding only about 2 MiB GPU memory per map instead of
    # duplicating the full 2048px albedo memory footprint.
    w, h = 1024, 512
    yy = np.arange(h, dtype=np.float32)[:, None]
    xx = np.arange(w, dtype=np.float32)[None, :]

    # Multi-scale non-repetitive roughness variation.  Low-frequency blotchiness
    # is important at road-level distance; pixel noise alone disappears in mipmaps.
    coarse = np.asarray(Image.fromarray(rng.normal(128, 42, (64, 128)).clip(0, 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32) - 128.0
    medium = np.asarray(Image.fromarray(rng.normal(128, 30, (256, 512)).clip(0, 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32) - 128.0
    fine = rng.normal(0.0, 7.0, (h, w)).astype(np.float32)
    rough01 = np.full((h, w), theme.roughness, dtype=np.float32)
    rough01 += coarse / 255.0 * .155 + medium / 255.0 * .095 + fine / 255.0 * .06
    # Road dust and rubbed lower edges are rougher and less metallic; upper
    # pressed panels retain a clearer coat.  This follows the same vertical UV
    # layout as the albedo rather than object-space height.
    vfrac = yy / float(h - 1)
    lower = np.clip((vfrac - .60) / .40, 0.0, 1.0)
    rough01 += lower * (.21 + .06 * np.sin(xx * .017))
    rough01 -= (1.0 - lower) * .035
    metal01 = np.full((h, w), theme.metallic, dtype=np.float32)
    metal01 *= (1.0 - lower * .62)
    metal01 += np.clip(medium / 255.0, -.08, .08) * .12
    # Fine washed/polished horizontal clearcoat striations.
    striation = (np.sin(yy * .115 + rng.normal(0, .015, (h, 1))) + 1.0) * .5
    rough01 -= striation * .018
    rough01 = np.clip(rough01, .08, .96)
    metal01 = np.clip(metal01, 0.0, .88)
    mr = np.zeros((h, w, 3), dtype=np.uint8)
    mr[:, :, 0] = 0
    mr[:, :, 1] = np.round(rough01 * 255).astype(np.uint8)  # glTF roughness = G
    mr[:, :, 2] = np.round(metal01 * 255).astype(np.uint8)  # glTF metallic = B
    mr_img = Image.fromarray(mr, "RGB")
    mr_img.save(out_dir / "livery_metallic_roughness.png", optimize=True)

    # Tangent-space micro-normal.  Seam positions mirror the manufactured panel
    # cadence baked into the albedo, but vary slightly in intensity/width.  The
    # center channel remains blue-dominant; this is a subtle relief cue only.
    nx = rng.normal(0.0, 2.7, (h, w)).astype(np.float32)
    ny = rng.normal(0.0, 2.1, (h, w)).astype(np.float32)
    for sx in range(128, w, 128):
        dist = np.abs(xx - sx)
        groove = np.exp(-(dist / 2.1) ** 2) * (11.5 + 2.2 * math.sin(sx))
        nx -= groove
        # Slight raised lip beside each pressed seam.
        nx += np.exp(-((dist - 5.5) / 2.1) ** 2) * 4.6
    # Horizontal press lines around the roof cap and lower skirt.
    for sy, strength in ((86, 12.5), (97, 9.0), (451, 15.0), (457, 10.5)):
        disty = np.abs(yy - sy)
        ny -= np.exp(-(disty / 2.4) ** 2) * strength
    normal = np.zeros((h, w, 3), dtype=np.uint8)
    normal[:, :, 0] = np.clip(128 + nx, 0, 255).astype(np.uint8)
    normal[:, :, 1] = np.clip(128 + ny, 0, 255).astype(np.uint8)
    normal[:, :, 2] = np.clip(248 + rng.normal(0, 1.2, (h, w)), 0, 255).astype(np.uint8)
    nrm_img = Image.fromarray(normal, "RGB")
    nrm_img.save(out_dir / "livery_micro_normal.png", optimize=True)
    return mr_img, nrm_img


def generate_led(theme: BusTheme, out_dir: Path) -> Image.Image:
    # Wide 6:1 canvas matching the physical destination-pod aspect ratio.  The
    # former 4:1 texture was horizontally stretched onto the bus face, wasting
    # resolution and making the route text collapse at 720p.
    w, h = 1536, 256
    img = Image.new("RGB", (w, h), (3, 5, 9))
    draw = ImageDraw.Draw(img)
    c0, c1 = theme.led_colors
    draw.rounded_rectangle([4, 4, w - 4, h - 4], radius=12, fill=(4, 8, 12), outline=(42, 48, 56), width=8)
    number = "187" if "silver" in theme.key else ("240" if "emerald" in theme.key else "01")
    draw.rounded_rectangle([16, 12, 316, h - 12], radius=14, fill=(5, 12, 18), outline=c0, width=8)
    draw_centered_text(draw, 166, h // 2, number, load_font(FONT_SANS_BOLD, 132), c0, 4, tuple(max(0, v // 2) for v in c0))
    draw_centered_text(draw, 930, 70, theme.route_text, load_font(FONT_SANS_BOLD, 70), c1, 4, tuple(max(0, v // 3) for v in c1))
    # Genuine trilingual board: Sinhala glyphs via the Indic font plus real
    # Tamil Unicode glyphs via Noto Sans Tamil — never placeholder words.
    draw_trilingual_centered(
        draw, 930, 178,
        theme.sinhala_sub or "කොළඹ - මීගමුව",
        theme.tamil_sub or "கொழும்பு - நீர்கொழும்பு",
        c0, 2, (8, 8, 8), 36,
    )
    arr = np.asarray(img, dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    dot = (((xx % 5) < 4) & ((yy % 5) < 4)).astype(np.float32)[:, :, None]
    arr *= 0.84 + 0.16 * dot
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    img.save(out_dir / "led_board_emissive.png", optimize=True)
    return img


def generate_seat_texture(theme: BusTheme, out_dir: Path) -> Image.Image:
    size = 512
    rng = np.random.default_rng(theme.seed + 5)
    bg = (24, 42, 92) if theme.key == "silver_arrow_bus" else ((0, 92, 52) if theme.key == "emerald_express_bus" else (88, 8, 16))
    img = Image.new("RGB", (size, size), bg)
    draw = ImageDraw.Draw(img)
    for y in range(0, size, 64):
        for x in range(0, size, 64):
            cx, cy = x + 32, y + 32
            col = theme.accent if (x + y) % 128 else theme.accent2
            draw.polygon([(cx, y + 7), (x + 57, cy), (cx, y + 57), (x + 7, cy)], fill=col)
            draw.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], fill=theme.accent3 if theme.key != "crimson_royal_bus" else (255, 175, 32))
    arr = np.asarray(img, dtype=np.float32)
    yy, xx = np.mgrid[0:size, 0:size]
    weave = (((xx % 4) < 2) ^ ((yy % 4) < 2)).astype(np.float32)[:, :, None] * 12 - 6
    arr = np.clip(arr + weave + rng.normal(0, 4.5, (size, size, 1)), 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, "RGB")
    img.save(out_dir / "seat_fabric.png", optimize=True)
    return img


def generate_curtain_texture(out_dir: Path) -> Image.Image:
    size = 512
    x = np.linspace(0, 1, size)[None, :]
    shade = 0.58 + 0.42 * np.sin(x * math.pi * 24.0) ** 2
    arr = np.zeros((size, size, 3), dtype=np.float32)
    arr[:, :, 0] = 8 + 34 * shade
    arr[:, :, 1] = 72 + 116 * shade
    arr[:, :, 2] = 34 + 48 * shade
    arr += np.random.default_rng(240).normal(0, 3.0, (size, size, 1))
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    img.save(out_dir / "pleated_green_curtain.png", optimize=True)
    return img


def generate_side_window_reflection(theme: BusTheme, out_dir: Path) -> Image.Image:
    """Original procedural dusk reflection texture for individual side sashes.

    GL Compatibility has no useful vehicle environment reflections.  Rather
    than making the whole window band opaque black or fake-metallic, bake a
    restrained blue-grey glass substrate with a warm high sky sheen, a cool
    lower road reflection, soft diagonal cloud streaks and slight edge grime.
    The texture is procedural and theme-independent; it supplies the warm-sky
    response while alpha blending preserves seats/passengers behind the glass.
    """
    w, h = 512, 256
    yy = np.arange(h, dtype=np.float32)[:, None] / float(h - 1)
    xx = np.arange(w, dtype=np.float32)[None, :] / float(w - 1)
    arr = np.zeros((h, w, 3), dtype=np.float32)
    # Deep blue-green lower glass transitioning to exposure-safe warm grey at
    # the upper edge.  Values intentionally stay below clipping.
    arr[:, :, 0] = 22 + 104 * (1.0 - yy) ** 1.7 + 14 * xx
    arr[:, :, 1] = 48 + 82 * (1.0 - yy) ** 1.9 + 10 * xx
    arr[:, :, 2] = 64 + 78 * (1.0 - yy) ** 2.1 + 8 * xx
    # Broad diagonal sunset/cloud streaks.  Low amplitude is essential so the
    # glass does not become a poster or opaque white sheet.
    diag = np.sin((xx * 1.7 + (1.0 - yy) * 2.4) * math.pi * 2.0 + .45)
    diag2 = np.sin((xx * 3.1 + (1.0 - yy) * 1.1) * math.pi * 2.0 - .8)
    sheen = np.clip(diag, 0.0, 1.0) ** 5.0 * 34.0 + np.clip(diag2, 0.0, 1.0) ** 8.0 * 18.0
    sheen *= np.clip((1.0 - yy - .18) / .82, 0.0, 1.0)
    arr[:, :, 0] += sheen * .92
    arr[:, :, 1] += sheen * .76
    arr[:, :, 2] += sheen * .52
    # Vertical edge rubber shadow and slight lower road grime.
    edge = np.minimum(xx, 1.0 - xx)
    arr *= (.70 + .30 * np.clip(edge / .075, 0.0, 1.0))[:, :, None]
    arr *= (1.0 - .10 * np.clip((yy - .72) / .28, 0.0, 1.0))[:, :, None]
    rng = np.random.default_rng(theme.seed + 7331)
    arr += rng.normal(0.0, 1.2, (h, w, 1))
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    img.save(out_dir / "side_window_dusk_reflection.png", optimize=True)
    return img


def generate_plate(theme: BusTheme, out_dir: Path, rear: bool) -> Image.Image:
    w, h = 512, 128
    bg = (244, 196, 26) if rear else (246, 248, 250)
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([4, 4, w - 4, h - 4], radius=12, fill=bg, outline=(18, 20, 24), width=6)
    draw.rectangle([14, 14, 92, h - 14], fill=(154, 24, 42))
    draw_centered_text(draw, 53, 44, "WP", load_font(FONT_SANS_BOLD, 34), (255, 224, 68))
    draw_centered_text(draw, 53, 86, "SL", load_font(FONT_SANS_BOLD, 24), (255, 255, 255))
    draw_centered_text(draw, 298, h // 2, theme.plate, load_font(FONT_SANS_BOLD, 72), (16, 18, 22))
    name = "license_plate_rear.png" if rear else "license_plate_front.png"
    img.save(out_dir / name, optimize=True)
    return img


def generate_royal_crest_texture(out_dir: Path) -> Image.Image:
    """Small original gold shield/crown badge reading SPECIAL ROYAL."""
    w, h = 512, 384
    img = Image.new("RGB", (w, h), (78, 5, 12))
    d = ImageDraw.Draw(img)
    d.polygon([(42, 42), (470, 42), (456, 240), (256, 356), (56, 240)], fill=(174, 15, 26), outline=(255, 210, 64))
    d.polygon([(70, 70), (442, 70), (430, 224), (256, 324), (82, 224)], outline=(255, 236, 132))
    # Original crown geometry.
    d.polygon([(156, 105), (184, 62), (224, 100), (256, 50), (288, 100), (328, 62), (356, 105), (348, 138), (164, 138)], fill=(255, 199, 48), outline=(112, 54, 4))
    draw_centered_text(d, 256, 200, "SPECIAL", load_font(FONT_SANS_BOLD, 68), (255, 224, 82), 3, (46, 2, 5))
    draw_centered_text(d, 256, 270, "ROYAL", load_font(FONT_SANS_BOLD, 58), (255, 244, 174), 3, (46, 2, 5))
    img.save(out_dir / "royal_crest.png", optimize=True)
    return img


def generate_gauges(theme: BusTheme, out_dir: Path) -> Image.Image:
    w, h = 1024, 512
    img = Image.new("RGB", (w, h), (17, 21, 27))
    draw = ImageDraw.Draw(img)
    draw.rounded_rectangle([14, 14, w - 14, h - 14], radius=24, fill=(23, 27, 35), outline=theme.accent, width=5)
    c0, c1 = theme.led_colors

    def dial(cx: int, cy: int, radius: int, label: str, maximum: int, frac: float) -> None:
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius], fill=(8, 11, 16), outline=(180, 190, 202), width=5)
        start, span = 135.0, 270.0
        for i in range(13):
            f = i / 12
            a = math.radians(start + span * f)
            col = (255, 45, 35) if f > 0.8 else c0
            r0, r1 = radius - 25, radius - 8
            draw.line([cx + r0 * math.cos(a), cy + r0 * math.sin(a), cx + r1 * math.cos(a), cy + r1 * math.sin(a)], fill=col, width=4)
        a = math.radians(start + span * frac)
        draw.line([cx, cy, cx + (radius - 28) * math.cos(a), cy + (radius - 28) * math.sin(a)], fill=(255, 88, 28), width=5)
        draw.ellipse([cx - 10, cy - 10, cx + 10, cy + 10], fill=(205, 214, 220))
        draw_centered_text(draw, cx, cy + radius // 2, label, load_font(FONT_SANS_BOLD, 19), c1)
        draw_centered_text(draw, cx, cy + radius // 2 + 28, f"0-{maximum}", load_font(FONT_MONO_BOLD, 15), (210, 220, 230))

    dial(270, 230, 150, "km/h", 120, 0.38)
    dial(754, 230, 150, "RPM", 30, 0.45)
    for i, txt in enumerate(("AIR OK", "DOOR", "LIGHT", "NEON", "ABS", "BUS")):
        x = 162 + i * 140
        draw.rounded_rectangle([x - 56, 426, x + 56, 474], radius=8, outline=c0 if i % 2 == 0 else c1, width=3)
        draw_centered_text(draw, x, 450, txt, load_font(FONT_SANS_BOLD, 19), c0 if i % 2 == 0 else c1)
    img.save(out_dir / "dashboard_gauges.png", optimize=True)
    return img


def _procedural_cloth_texture(base_rgb: tuple[int, int, int], seed: int, size: int = 256) -> Image.Image:
    """Small original cotton/weave texture for interior occupants.

    The previous solid RGB shirts collapsed into featureless plastic masses
    through tinted glass.  This deterministic woven texture keeps the same cloth
    colour family but supplies warp/weft breakup, slight irregular dye variation
    and matte fibre noise at asset level; no scanned or copyrighted clothing art
    is used.
    """
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    arr = np.zeros((size, size, 3), dtype=np.float32)
    arr[:, :, :] = np.asarray(base_rgb, dtype=np.float32)[None, None, :]
    warp = ((xx % 5.0) < 2.5).astype(np.float32) - .5
    weft = ((yy % 4.0) < 2.0).astype(np.float32) - .5
    broad = np.asarray(Image.fromarray(np.clip(rng.normal(0, 1, (24, 24)) * 24 + 128, 0, 255).astype(np.uint8), "L").resize((size, size), Image.Resampling.BILINEAR), dtype=np.float32) - 128.0
    fibre = rng.normal(0.0, 1.0, (size, size)).astype(np.float32)
    shade = warp * 7.0 + weft * 5.5 + broad * .085 + fibre * 3.0
    arr += shade[:, :, None]
    # Cloth is never perfectly saturated: bind a little toward luminance while
    # preserving distinct blue/rust/cream wardrobe colours.
    luma = arr[:, :, 0] * .2126 + arr[:, :, 1] * .7152 + arr[:, :, 2] * .0722
    arr = arr * .92 + luma[:, :, None] * .08
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def _procedural_skin_texture(seed: int, size: int = 192) -> Image.Image:
    """Subtle original South Asian skin-tone texture for occupant depth figures."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    arr = np.zeros((size, size, 3), dtype=np.float32)
    arr[:, :, :] = np.asarray((116, 70, 46), dtype=np.float32)[None, None, :]
    broad_src = rng.normal(0.0, 1.0, (20, 20)).astype(np.float32)
    broad = np.asarray(Image.fromarray(np.clip(broad_src * 20 + 128, 0, 255).astype(np.uint8), "L").resize((size, size), Image.Resampling.BILINEAR), dtype=np.float32) - 128.0
    pore = rng.normal(0.0, 1.0, (size, size)).astype(np.float32)
    arr[:, :, 0] += broad * .09 + pore * 2.0
    arr[:, :, 1] += broad * .065 + pore * 1.45
    arr[:, :, 2] += broad * .045 + pore * 1.0
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def _procedural_rubber_texture(seed: int = 11811, size: int = 256) -> Image.Image:
    """Original dark tire/weatherseal rubber with tread, scuff and road-dust grain.

    Solid black rubber was one of the remaining flat plastic reads.  This small
    deterministic texture is intentionally low contrast so it never becomes a
    poster pattern, but it supplies circumferential tread variation, sidewall
    scuffing and warm dust at close road-level evidence distances.
    """
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    u = xx / float(size - 1)
    v = yy / float(size - 1)
    arr = np.zeros((size, size, 3), dtype=np.float32)
    arr[:, :, :] = np.asarray((25, 27, 30), dtype=np.float32)[None, None, :]

    # Circumferential tread/carcass grooves run along U; the central tread zone
    # is slightly rougher and lighter than the sidewalls, with a chevron-like
    # bias rhythm rather than perfectly smooth cylindrical blackness.
    groove = np.sin(u * math.pi * 72.0) * 1.9 + np.sin(u * math.pi * 23.0 + v * 7.0) * 1.25
    chevron = np.sin((u * 18.0 + np.abs(v - .5) * 7.5) * math.pi * 2.0)
    tread_zone = np.clip(1.0 - np.abs(v - .5) / .34, 0.0, 1.0)
    fibre = rng.normal(0.0, 1.0, (size, size)).astype(np.float32)
    broad_src = rng.normal(0.0, 1.0, (24, 24)).astype(np.float32)
    broad_img = Image.fromarray(np.clip(broad_src * 18 + 128, 0, 255).astype(np.uint8), "L").resize((size, size), Image.Resampling.BILINEAR)
    broad = (np.asarray(broad_img).astype(np.float32) - 128.0) / 18.0
    arr += (groove + chevron * tread_zone * 2.3 + fibre * 1.9 + broad * 3.2)[:, :, None]

    # Warm laterite/asphalt dust concentrated on sidewall edges and irregular
    # patches.  It stays brown-grey rather than pale orange.
    sidewall = np.clip((np.abs(v - .5) - .26) / .24, 0.0, 1.0)
    dust_alpha = sidewall * np.clip(.19 + broad * .08 + fibre * .025, 0.0, .28)
    dust = np.array((72, 59, 43), dtype=np.float32)
    arr = arr * (1.0 - dust_alpha[:, :, None]) + dust[None, None, :] * dust_alpha[:, :, None]
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    return img.filter(ImageFilter.UnsharpMask(radius=.8, percent=20, threshold=3))


def _apply_wheel_rubber_uv(mesh: trimesh.Trimesh, mat: object) -> trimesh.Trimesh:
    """Project tire texture around the local X-axle wheel instead of one texel."""
    vv = np.asarray(mesh.vertices)
    angle = np.arctan2(vv[:, 2], vv[:, 1]) / math.tau
    u = np.mod(angle, 1.0)
    # Across-tire V uses local X with a small radial component so sidewall and
    # tread blocks do not all sample the same row of the rubber texture.
    radial = np.sqrt(vv[:, 1] ** 2 + vv[:, 2] ** 2)
    v = np.clip((vv[:, 0] + .18) / .36 + (radial - .34) * .18, 0.0, 1.0)
    mesh.visual = TextureVisuals(uv=np.stack([u, v], axis=1).astype(np.float32), material=mat)
    return mesh


def _apply_object_noise_uv(mesh: trimesh.Trimesh, mat: object, scale: float = 1.35) -> trimesh.Trimesh:
    """Simple repeating object-space UVs for rubber weatherstrip/arch pieces."""
    vv = np.asarray(mesh.vertices)
    uv = np.stack([vv[:, 2] * scale, vv[:, 1] * scale + vv[:, 0] * .23], axis=1)
    uv = np.mod(uv, 1.0).astype(np.float32)
    mesh.visual = TextureVisuals(uv=uv, material=mat)
    return mesh


def create_materials(theme: BusTheme, tex: dict[str, Image.Image]) -> dict[str, object]:
    m = {}
    m["livery"] = make_pbr_mat("BusLivery", image=tex["livery"], metallic=theme.metallic, roughness=theme.roughness)
    # The matching glTF ORM-style metallic/roughness and micro-normal maps make
    # the painted vinyl respond as a worn clearcoat film instead of a flat
    # vector decal.  UVs are identical to the albedo atlas by construction.
    m["livery"].metallicRoughnessTexture = tex["livery_mr"]
    m["livery"].normalTexture = tex["livery_normal"]
    # glTF multiplies scalar factors by the texture.  The generated G/B channels
    # already encode the desired absolute roughness/metallic response, so the
    # scalar factors must be neutral rather than accidentally squared.
    m["livery"].metallicFactor = 1.0
    m["livery"].roughnessFactor = 1.0
    m["roof"] = make_pbr_mat("RoofPaint", rgba=theme.roof + (255,), metallic=theme.metallic * 0.7, roughness=theme.roughness + 0.08)
    m["chrome"] = make_pbr_mat("Chrome", rgba=(232, 238, 244, 255), metallic=0.92, roughness=0.13)
    m["alu"] = make_pbr_mat("BrushedAluminum", rgba=(190, 198, 206, 255), metallic=0.78, roughness=0.3)
    m["black"] = make_pbr_mat("BlackRubber", rgba=(24, 26, 30, 255), metallic=0.04, roughness=0.84)
    m["chassis"] = make_pbr_mat("ChassisDark", rgba=(30, 34, 40, 255), metallic=0.35, roughness=0.72)
    glass_rgb = (28, 64, 84, 128) if theme.key == "silver_arrow_bus" else ((28, 82, 72, 126) if theme.key == "emerald_express_bus" else (66, 30, 34, 126))
    # Round-11: the layered scan glass/reflection/sash stack had become nearly
    # opaque.  Keep solar tint physically dark but low enough in alpha for the
    # manufactured seats, grab poles and occupants to provide real parallax.
    glass_rgb = (glass_rgb[0], glass_rgb[1], glass_rgb[2], 88)
    m["glass"] = make_pbr_mat("PrivacyTintedGlass", rgba=glass_rgb, metallic=0.0, roughness=0.038, alpha_mode="BLEND", double_sided=True)
    if "side_window_reflection" in tex:
        m["side_window_glass"] = make_pbr_mat(
            "IndividualSashDuskGlass",
            rgba=(255, 255, 255, 40),
            image=tex["side_window_reflection"],
            metallic=0.0,
            roughness=0.035,
            alpha_mode="BLEND",
            double_sided=True,
        )
    m["rear_glass"] = make_pbr_mat("RearSmokedGlass", rgba=(9, 22, 30, 112), metallic=0.0, roughness=0.055, alpha_mode="BLEND", double_sided=True)
    m["headlight"] = make_pbr_mat("HeadlightEmissive", rgba=(255, 250, 226, 255), metallic=0.1, roughness=0.12, emissive_factor=[0.95, 0.9, 0.72])
    m["amber"] = make_pbr_mat("AmberLamp", rgba=(255, 166, 18, 255), metallic=0.1, roughness=0.2, emissive_factor=[0.9, 0.43, 0.03])
    m["tail"] = make_pbr_mat("RedTaillight", rgba=(232, 20, 28, 255), metallic=0.1, roughness=0.2, emissive_factor=[0.9, 0.05, 0.04])
    m["led"] = make_pbr_mat("LEDDestinationBoard", image=tex["led"], emissive_image=tex["led"], emissive_factor=[1, 1, 1], roughness=0.25)
    m["gauges"] = make_pbr_mat("DashboardGauges", image=tex["gauges"], emissive_image=tex["gauges"], emissive_factor=[0.85, 0.85, 0.85], roughness=0.28)
    m["seat"] = make_pbr_mat("SeatFabric", image=tex["seat"], roughness=0.82)
    m["plate_f"] = make_pbr_mat("LicensePlateFront", image=tex["plate_f"], metallic=0.15, roughness=0.35)
    m["plate_r"] = make_pbr_mat("LicensePlateRear", image=tex["plate_r"], metallic=0.15, roughness=0.35)
    m["dash"] = make_pbr_mat("DashboardPlastic", rgba=(31, 35, 43, 255), roughness=0.62)
    m["wall"] = make_pbr_mat("InteriorTrim", rgba=(188, 198, 206, 255), roughness=0.6)
    m["floor"] = make_pbr_mat("CabinFloorRubber", rgba=(33, 36, 42, 255), roughness=0.88)
    a = [v / 255 for v in theme.accent]
    a2 = [v / 255 for v in theme.accent2]
    m["neon"] = make_pbr_mat("ThemeNeon", rgba=theme.accent + (255,), roughness=0.2, emissive_factor=a)
    m["neon2"] = make_pbr_mat("ThemeNeonSecondary", rgba=theme.accent2 + (255,), roughness=0.2, emissive_factor=a2)
    rubber_tex = _procedural_rubber_texture(theme.seed + 118)
    m["tire"] = make_pbr_mat("TireRubber", image=rubber_tex, metallic=0.0, roughness=0.88)
    m["wheel_arch_rubber"] = make_pbr_mat("WheelArchWeatheredRubber", image=rubber_tex, metallic=0.0, roughness=0.92)
    m["rim"] = make_pbr_mat("PolishedWheelRim", rgba=(226, 232, 238, 255), metallic=0.58, roughness=0.30)
    hub_col = theme.accent2 if theme.key != "crimson_royal_bus" else (150, 88, 10)
    m["hub"] = make_pbr_mat("PaintedWheelHub", rgba=hub_col + (255,), metallic=0.65, roughness=0.3)
    m["drum"] = make_pbr_mat("BrakeDrumIron", rgba=(42, 44, 50, 255), metallic=0.55, roughness=0.68)
    if "curtain" in tex:
        m["curtain"] = make_pbr_mat("PleatedGreenCurtains", image=tex["curtain"], roughness=0.9, double_sided=True)
    if "crest" in tex:
        m["crest"] = make_pbr_mat("SpecialRoyalCrest", image=tex["crest"], metallic=.25, roughness=.32)
    # Interior figure materials are deliberately matte/diffuse: they are depth
    # cues visible through glazing, not standalone mannequin showcase geometry.
    m["skin"] = make_pbr_mat("PassengerSkinTones", image=_procedural_skin_texture(theme.seed + 41), metallic=0.0, roughness=0.88)
    m["hair"] = make_pbr_mat("PassengerHair", rgba=(18, 14, 12, 255), metallic=0.0, roughness=0.82)
    # Muted cotton colours plus real woven microtexture.  In particular the
    # driver blue is deep navy rather than the former bright featureless mass.
    m["shirt_a"] = make_pbr_mat("PassengerShirtCottonA", image=_procedural_cloth_texture((42, 68, 102), theme.seed + 42), metallic=0.0, roughness=0.91)
    m["shirt_b"] = make_pbr_mat("PassengerShirtCottonB", image=_procedural_cloth_texture((142, 63, 43), theme.seed + 43), metallic=0.0, roughness=0.91)
    m["shirt_c"] = make_pbr_mat("PassengerShirtCottonC", image=_procedural_cloth_texture((174, 153, 105), theme.seed + 44), metallic=0.0, roughness=0.92)
    m["trousers"] = make_pbr_mat("PassengerDarkTrousers", image=_procedural_cloth_texture((27, 33, 41), theme.seed + 45), metallic=0.0, roughness=0.92)
    return m


def _generate_brushed_service_paint(
    base_rgb: tuple[int, int, int],
    seed: int,
    lower_grime: bool = True,
    width: int = 768,
    height: int = 256,
) -> Image.Image:
    """Generate a small original painted-metal texture for solid bus panels.

    Round-7 correctly replaced the fantasy curved-coach artwork, but several
    replacement fascia/band materials were still single-colour glTF factors.
    At road-level those broad areas inevitably read as vector posters regardless
    of good silhouettes.  This deterministic texture stays within the requested
    white/blue, red SLTB-style and decorated-private categories while adding
    restrained orange-peel grain, horizontal clearcoat brushing, broad tonal
    movement, edge scuffs, fastener shadows and lower road-dust accumulation.
    It contains no copied reference pixels or artwork.
    """
    rng = np.random.default_rng(seed)
    yy = np.arange(height, dtype=np.float32)[:, None]
    xx = np.arange(width, dtype=np.float32)[None, :]
    arr = np.zeros((height, width, 3), dtype=np.float32)
    arr[:, :, :] = np.asarray(base_rgb, dtype=np.float32)[None, None, :]

    # Multi-scale paint film variation, mean-corrected so exposure is unchanged.
    coarse_src = rng.normal(0.0, 1.0, (32, 96)).astype(np.float32)
    coarse_img = Image.fromarray(np.clip(coarse_src * 24 + 128, 0, 255).astype(np.uint8), "L").resize((width, height), Image.Resampling.BILINEAR)
    coarse = (np.asarray(coarse_img).astype(np.float32) - 128.0) / 24.0
    fine = rng.normal(0.0, 1.0, (height, width)).astype(np.float32)
    brush = np.sin(yy * .19 + rng.normal(0.0, .018, (height, 1))) * 2.7
    # Round-9 slightly widens the tonal shoulder.  The amplitude is still small
    # enough for manufactured paint, but no longer collapses to a vector-flat
    # ribbon at 720p under GL Compatibility's weak specular response.
    arr += coarse[:, :, None] * 6.2 + fine[:, :, None] * 1.85 + brush[:, :, None] * 1.18

    # Warm dust is physically concentrated toward the lower edge and trailing
    # lower corners, with narrow vertical wash marks rather than a black wash.
    vfrac = yy / float(height - 1)
    dust_alpha = np.clip((vfrac - .48) / .52, 0.0, 1.0) ** 1.55 if lower_grime else np.zeros_like(vfrac)
    dust_alpha = dust_alpha * (.30 + .10 * np.sin(xx * .031 + rng.normal(0.0, .35)))
    dust = np.array((91, 74, 52), dtype=np.float32)
    arr = arr * (1.0 - dust_alpha[:, :, None]) + dust[None, None, :] * dust_alpha[:, :, None]
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")

    draw = ImageDraw.Draw(img, "RGBA")
    # Restrained vertical wash streaks and tiny edge chips/fastener shadows.
    for _ in range(34 if lower_grime else 16):
        x = int(rng.integers(10, width - 10))
        y0 = int(rng.integers(24, height // 2))
        ln = int(rng.integers(30, 132))
        col = (28, 24, 19, int(rng.integers(10, 24)))
        draw.line([(x, y0), (x + int(rng.integers(-3, 4)), min(height - 1, y0 + ln))], fill=col, width=1)
    chip_count = 100 if lower_grime else 42
    for _ in range(chip_count):
        x = int(rng.integers(2, width - 2))
        y = int(rng.integers(int(height * .58), height - 2)) if lower_grime else int(rng.integers(0, height - 1))
        rw = float(rng.uniform(.5, 1.8))
        rh = float(rng.uniform(.35, 1.1))
        draw.ellipse([x - rw, y - rh, x + rw, y + rh], fill=(24, 22, 20, int(rng.integers(24, 64))))
        if rng.random() < .28:
            draw.point((min(width - 1, x + 1), y), fill=(218, 222, 220, 72))
    return img.filter(ImageFilter.UnsharpMask(radius=.8, percent=18, threshold=4))


def _textured_service_paint_mat(
    name: str,
    base_rgb: tuple[int, int, int],
    theme: BusTheme,
    metallic_scale: float = .65,
    roughness_add: float = .08,
    lower_grime: bool = True,
) -> object:
    seed = theme.seed + sum(ord(c) for c in name)
    tex = _generate_brushed_service_paint(base_rgb, seed, lower_grime=lower_grime)
    metallic = max(0.0, theme.metallic * metallic_scale)
    roughness = min(.92, theme.roughness + roughness_add)
    mat = make_pbr_mat(
        f"{name}_{theme.key}",
        image=tex,
        metallic=metallic,
        roughness=roughness,
    )
    # Encode the same physically plausible paint response in an ORM texture.
    # The glTF optimization/patching pipeline intentionally neutralizes scalar
    # factors for textured materials so scan-authored texel response survives;
    # without this companion map our procedural painted panels would inherit a
    # fully metallic/fully rough fallback and lose the intended clearcoat.
    rng = np.random.default_rng(seed + 77)
    ow, oh = 384, 128
    yy = np.arange(oh, dtype=np.float32)[:, None]
    xx = np.arange(ow, dtype=np.float32)[None, :]
    coarse = rng.normal(0.0, 1.0, (24, 72)).astype(np.float32)
    coarse_img = Image.fromarray(np.clip(coarse * 18 + 128, 0, 255).astype(np.uint8), "L").resize((ow, oh), Image.Resampling.BILINEAR)
    broad = (np.asarray(coarse_img).astype(np.float32) - 128.0) / 18.0
    fine = rng.normal(0.0, 1.0, (oh, ow)).astype(np.float32)
    rough01 = np.full((oh, ow), roughness, dtype=np.float32) + broad * .055 + fine * .018
    vfrac = yy / float(oh - 1)
    if lower_grime:
        rough01 += np.clip((vfrac - .50) / .50, 0.0, 1.0) * .11
    rough01 = np.clip(rough01, .12, .94)
    metal01 = np.clip(np.full((oh, ow), metallic, dtype=np.float32) * (1.0 - np.clip((vfrac - .55) / .45, 0.0, 1.0) * .45) + broad * .018, 0.0, .85)
    occlusion = np.clip(236.0 - np.clip(rough01 - roughness, 0.0, None) * 150.0 - (vfrac * 10.0 if lower_grime else 0.0), 178.0, 255.0)
    orm = np.zeros((oh, ow, 3), dtype=np.uint8)
    orm[:, :, 0] = occlusion.astype(np.uint8)
    orm[:, :, 1] = np.round(rough01 * 255).astype(np.uint8)
    orm[:, :, 2] = np.round(metal01 * 255).astype(np.uint8)
    mat.metallicRoughnessTexture = Image.fromarray(orm, "RGB")
    mat.metallicFactor = 1.0
    mat.roughnessFactor = 1.0
    return mat


def _apply_planar_uv(mesh: trimesh.Trimesh, mat: object, u_axis: int, v_axis: int) -> trimesh.Trimesh:
    """Apply normalized planar UVs over the mesh's own two dominant axes."""
    verts = mesh.vertices
    uv_cols = []
    for axis in (u_axis, v_axis):
        mn = float(np.min(verts[:, axis]))
        mx = float(np.max(verts[:, axis]))
        uv_cols.append((verts[:, axis] - mn) / max(1e-6, mx - mn))
    mesh.visual = TextureVisuals(uv=np.stack(uv_cols, axis=1).astype(np.float32), material=mat)
    return mesh


def add_panel(side: float, z0: float, z1: float, y0: float, y1: float, BW: float) -> trimesh.Trimesh:
    x_in = side * (BW - 0.07)
    x_out = side * BW
    x_bot = side * (BW - 0.04)
    ring0 = np.array([
        [x_in, y0, z0], [x_bot, y0 + 0.04, z0], [x_out, y0 + 0.28, z0],
        [x_out, y1, z0], [x_in, y1, z0], [x_in, y0 + 0.12, z0],
    ])
    ring1 = ring0.copy(); ring1[:, 2] = z1
    return make_loft_profile([ring0, ring1], close_ends=True)


def add_seat_geometry(cx: float, cz: float, width: float, fabric: list[trimesh.Trimesh], frames: list[trimesh.Trimesh]) -> None:
    fabric.append(make_chamfered_box(cx, 1.38, cz, width, 0.11, 0.44, 0.025))
    back = make_chamfered_box(0, 0, 0, width, 0.64, 0.10, 0.025)
    back.apply_transform(trimesh.transformations.rotation_matrix(math.radians(-10), [1, 0, 0]))
    back.apply_translation([cx, 1.72, cz + 0.21])
    fabric.append(back)
    fabric.append(make_chamfered_box(cx, 2.08, cz + 0.25, width * 0.78, 0.14, 0.10, 0.025))
    frames.append(make_cylinder_between(np.array([cx - width * .36, .94, cz - .14]), np.array([cx - width * .36, 1.34, cz - .14]), .016, 6))
    frames.append(make_cylinder_between(np.array([cx + width * .36, .94, cz + .14]), np.array([cx + width * .36, 1.34, cz + .14]), .016, 6))


def build_legacy_procedural_bus(theme: BusTheme) -> Path:
    """Round-1 procedural shell builder retained only as implementation history.

    This function is intentionally not called by main(); the Round-2 CC0
    high-detail derivative implementation near the bottom is the active output.
    """
    out_dir = TEXTURE_ROOT / theme.key
    out_dir.mkdir(parents=True, exist_ok=True)
    VEHICLE_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[custom buses] generating textures for {theme.key}")
    livery_mr, livery_normal = generate_livery_pbr_maps(theme, out_dir)
    tex = {
        "livery": generate_livery(theme, out_dir),
        "livery_mr": livery_mr,
        "livery_normal": livery_normal,
        "led": generate_led(theme, out_dir),
        "seat": generate_seat_texture(theme, out_dir),
        "plate_f": generate_plate(theme, out_dir, False),
        "plate_r": generate_plate(theme, out_dir, True),
        "gauges": generate_gauges(theme, out_dir),
    }
    if theme.key == "emerald_express_bus":
        tex["curtain"] = generate_curtain_texture(out_dir)
    if theme.key == "crimson_royal_bus":
        tex["crest"] = generate_royal_crest_texture(out_dir)
    mats = create_materials(theme, tex)
    scene = trimesh.Scene()
    BW = 1.15

    print(f"[custom buses] sculpting {theme.key}")
    chassis = [
        make_box(-.46, .68, 0, .14, .22, 9.60), make_box(.46, .68, 0, .14, .22, 9.60),
        make_box(0, .68, -3.15, 1.40, .18, .24), make_box(0, .68, 2.45, 1.36, .20, .28),
        make_box(.62, .62, -.60, .42, .34, 1.35),
        make_box(-.88, .88, -3.15, .44, .52, 1.18), make_box(.88, .88, -3.15, .44, .52, 1.18),
        make_box(-.82, .88, 2.45, .58, .54, 1.24), make_box(.82, .88, 2.45, .58, .54, 1.24),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(chassis), mats["chassis"]), node_name="Chassis_Underframe")
    scene.add_geometry(apply_solid_mat(make_box(0, .91, .06, BW * 2 - .12, .06, 9.80), mats["floor"]), node_name="Cabin_Floor")

    left, right, front, rear = [], [], [], []
    for z0, z1, y0, y1 in [(-4.96, -3.70, .56, 1.72), (-3.70, -2.60, 1.12, 1.72), (-2.60, 1.88, .56, 1.72), (1.88, 3.02, 1.12, 1.72), (3.02, 5.08, .56, 1.72)]:
        right.append(add_panel(1, z0, z1, y0, y1, BW))
    for z0, z1, y0, y1 in [(-4.96, -4.62, .56, 1.72), (-3.82, -3.70, .56, 1.72), (-3.70, -2.60, 1.12, 1.72), (-2.60, .56, .56, 1.72), (1.36, 1.88, .56, 1.72), (1.88, 3.02, 1.12, 1.72), (3.02, 5.08, .56, 1.72)]:
        left.append(add_panel(-1, z0, z1, y0, y1, BW))

    # Aerodynamic nose fascia and rear cap.
    nose_secs = []
    for t in np.linspace(0, 1, 5):
        yy = .56 + t * 1.12
        zf = -5.14 + .08 * t ** 1.4
        wc = BW - .04 * (1 - math.sin(t * math.pi * .6))
        nose_secs.append(np.array([[-wc + .14, yy, zf], [wc - .14, yy, zf], [wc, yy, zf + .14], [wc, yy, -4.92], [-wc, yy, -4.92], [-wc, yy, zf + .14]]))
    front.append(make_loft_profile(nose_secs, True))
    rear.extend([make_chamfered_box(0, 1.18, 5.06, BW * 2, 1.24, .18, .05), make_chamfered_box(-.98, 2.30, 5.06, .34, 1.12, .16, .04),
                 make_chamfered_box(.98, 2.30, 5.06, .34, 1.12, .16, .04), make_chamfered_box(0, 2.78, 5.05, BW * 2, .22, .18, .04)])

    pillar_zs = [-4.86, -3.76, -2.56, -1.36, -.16, 1.04, 2.24, 3.44, 4.96]
    for side in (-1, 1):
        target = left if side < 0 else right
        target.append(make_chamfered_box(side * (BW - .04), 2.81, .10, .09, .18, 9.96, .02))
        for idx, pz in enumerate(pillar_zs):
            if idx == 0:
                target.append(make_cylinder_between(np.array([side * (BW - .04), 1.66, -5.02]), np.array([side * (BW - .04), 2.84, -4.80]), .052, 10))
            else:
                use_z = 1.40 if (side < 0 and abs(pz - 1.04) < .1) else pz
                target.append(make_chamfered_box(side * (BW - .03), 2.24, use_z, .08, 1.06, .11, .015))

    brow_secs = []
    for t in np.linspace(0, 1, 4):
        yy = 2.76 + t * .22; zf = -4.92 - .15 * math.sin(t * math.pi * .7)
        brow_secs.append(np.array([[-BW + .12, yy, zf], [BW - .12, yy, zf], [BW, yy, zf + .12], [BW, yy, -4.72], [-BW, yy, -4.72], [-BW, yy, zf + .12]]))
    front.append(make_loft_profile(brow_secs, True))
    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(left), mats["livery"], flip_u=False), node_name="Body_Livery_Left")
    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(right), mats["livery"], flip_u=True), node_name="Body_Livery_Right")
    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(front), mats["livery"], u_const=.02), node_name="Body_Livery_Front")
    scene.add_geometry(apply_side_livery_uv(trimesh.util.concatenate(rear), mats["livery"], u_const=.98), node_name="Body_Livery_Rear")

    # Cambered roof, hatches, spoiler/pod.
    roof_secs = []
    for rz in [-4.86, -4.55, -2.0, 2.0, 4.85, 5.10]:
        inset = .08 if abs(rz) > 4.95 else 0
        top = []
        for xv in np.linspace(-(BW - inset), BW - inset, 7):
            top.append([xv, 2.88 + .16 * (1 - (xv / BW) ** 2), rz])
        top += [[BW - inset - .05, 2.84, rz], [-(BW - inset - .05), 2.84, rz]]
        roof_secs.append(np.array(top))
    roof_parts = [make_loft_profile(roof_secs, True), make_chamfered_box(0, 3.14, -4.40, 2.08, .22, .72, .06),
                  make_chamfered_box(0, 3.09, -1.60, .88, .11, .88, .03), make_chamfered_box(0, 3.09, 2.10, .88, .11, .88, .03)]
    if theme.key == "silver_arrow_bus":
        roof_parts.append(make_chamfered_box(0, 3.18, .55, 1.10, .18, 2.05, .08))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(roof_parts), mats["roof"]), node_name="Roof_Crown")

    rails = []
    for side in (-1, 1):
        rx = side * .96
        rails += [make_cylinder_between(np.array([rx, 3.19, -3.6]), np.array([rx, 3.19, 4.65]), .022, 10),
                  make_cylinder_between(np.array([rx, 3.10, -3.6]), np.array([rx, 3.10, 4.65]), .016, 8)]
        for pz in np.linspace(-3.55, 4.60, 8):
            rails.append(make_cylinder_between(np.array([rx, 2.96, pz]), np.array([rx, 3.20, pz]), .018, 8))
    for cz in (-3.55, -1, 1.5, 4.6):
        rails.append(make_cylinder_between(np.array([-.96, 3.19, cz]), np.array([.96, 3.19, cz]), .018, 8))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(rails), mats["chrome"]), node_name="Roof_Luggage_Rails")

    # Theme-specific roof ornamentation.
    if theme.key == "emerald_express_bus":
        speaker_parts = []
        for x in (-.72, -.24, .24, .72):
            # Twin horn/speaker pods aimed forward.
            cone = trimesh.creation.cone(radius=.12, height=.24, sections=20)
            cone.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]))
            cone.apply_translation([x, 3.22, -4.35])
            speaker_parts.append(cone)
            speaker_parts.append(make_chamfered_box(x, 3.12, -4.18, .20, .12, .20, .03))
        bar = tube_polyline([np.array([-.92, 3.24, -4.05]), np.array([-.45, 3.29, -4.0]), np.array([0, 3.24, -4.05]), np.array([.45, 3.29, -4.0]), np.array([.92, 3.24, -4.05])], .025, 10)
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(speaker_parts), mats["black"]), node_name="Roof_Speaker_Pods")
        scene.add_geometry(apply_solid_mat(bar, mats["neon2"]), node_name="Roof_Neon_Light_Bar")
    elif theme.key == "crimson_royal_bus":
        stripes = []
        for x in (-.72, -.36, 0, .36, .72):
            pts = [np.array([x * .75, 3.205, -2.8]), np.array([x, 3.24, -1.1]), np.array([x * .55, 3.24, .8]), np.array([x * .95, 3.20, 2.7])]
            stripes.append(tube_polyline(pts, .038 if x == 0 else .028, 8))
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(stripes), mats["black"]), node_name="Roof_Tiger_Stripes")
    else:
        # Low-profile silver roof pod lighting fins.
        fins = []
        for x in (-.68, 0, .68):
            fins.append(make_chamfered_box(x, 3.24, .35, .07, .10, 1.7, .025))
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(fins), mats["chrome"]), node_name="Roof_Pod_Fins")

    # Exterior black trim, wheel arch moldings, mirrors and wipers.
    black_trim = [make_box(0, 1.02, -5.11, 1.24, .56, .08), make_wheel_arch_trim(-BW + .02, -3.15), make_wheel_arch_trim(BW - .02, -3.15),
                  make_wheel_arch_trim(-BW + .02, 2.45), make_wheel_arch_trim(BW - .02, 2.45),
                  make_cylinder_between(np.array([-.72, 1.69, -5.04]), np.array([-.42, 1.76, -5.02]), .007, 8),
                  make_cylinder_between(np.array([-.68, 1.76, -5.02]), np.array([-.14, 1.76, -5.02]), .008, 8),
                  make_cylinder_between(np.array([.12, 1.69, -5.04]), np.array([.44, 1.76, -5.02]), .007, 8),
                  make_cylinder_between(np.array([.18, 1.76, -5.02]), np.array([.78, 1.76, -5.02]), .008, 8),
                  make_chamfered_box(0, .52, 5.14, BW * 2, .20, .12, .03), make_box(0, .80, 5.162, .62, .175, .022), make_box(0, 1.28, 5.13, 1.38, .52, .05)]
    for side in (-1, 1):
        black_trim += [make_cylinder_between(np.array([side * 1.12, 2.54, -4.84]), np.array([side * 1.21, 2.48, -5.08]), .016, 8),
                       make_cylinder_between(np.array([side * 1.12, 2.10, -4.92]), np.array([side * 1.21, 2.16, -5.08]), .016, 8),
                       make_chamfered_box(side * 1.205, 2.32, -5.08, .07, .36, .11, .015)]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(black_trim), mats["black"]), node_name="Exterior_Black_Trim")

    chrome = []
    for gy in np.linspace(.79, 1.25, 6): chrome.append(make_box(0, gy, -5.15, 1.16, .028, .035))
    chrome += [make_chamfered_box(0, 1.02, -5.16, .24, .12, .03, .01), make_chamfered_box(0, .56, -5.15, BW * 2, .20, .10, .03),
               make_cylinder_between(np.array([-1.06, .72, -5.18]), np.array([1.06, .72, -5.18]), .022, 10),
               make_cylinder_between(np.array([-.68, .92, -5.18]), np.array([.68, .92, -5.18]), .020, 10),
               make_cylinder_between(np.array([-1.08, .52, 5.18]), np.array([1.08, .52, 5.18]), .020, 10)]
    for bx in (-.68, -.34, .34, .68): chrome.append(make_cylinder_between(np.array([bx, .54, -5.18]), np.array([bx, .92, -5.18]), .020, 8))
    for ry in np.linspace(1.06, 1.50, 7): chrome.append(make_box(0, ry, 5.155, 1.30, .024, .025))
    for side in (-1, 1): chrome.append(make_box(side * 1.20, 2.32, -5.02, .05, .32, .015))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(chrome), mats["chrome"]), node_name="Chrome_Grille_And_Bullbar")

    # Bindable light groups. Front and rear turn lenses are duplicated into exact
    # left/right meshes so Godot can flash each side independently.
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([make_chamfered_box(-.84, .98, -5.14, .28, .18, .06, .02), make_chamfered_box(.84, .98, -5.14, .28, .18, .06, .02)]), mats["headlight"]), node_name="Headlights")
    left_ind = [make_chamfered_box(-1.04, .98, -5.11, .12, .16, .07, .015), make_chamfered_box(-.98, 1.18, 5.14, .16, .14, .05, .015), make_chamfered_box(-1.15, 1.54, -3.55, .035, .10, .22, .01)]
    right_ind = [make_chamfered_box(1.04, .98, -5.11, .12, .16, .07, .015), make_chamfered_box(.98, 1.18, 5.14, .16, .14, .05, .015), make_chamfered_box(1.15, 1.54, -3.55, .035, .10, .22, .01)]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(left_ind), mats["amber"]), node_name="Indicator_Left")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(right_ind), mats["amber"]), node_name="Indicator_Right")
    # Short aliases requested by the art brief; tiny additional side repeater lenses.
    scene.add_geometry(apply_solid_mat(make_chamfered_box(-1.16, 1.50, 1.55, .03, .09, .18, .01), mats["amber"]), node_name="Indicator_L")
    scene.add_geometry(apply_solid_mat(make_chamfered_box(1.16, 1.50, 1.55, .03, .09, .18, .01), mats["amber"]), node_name="Indicator_R")
    tail = [make_chamfered_box(-.98, .98, 5.14, .16, .22, .05, .015), make_chamfered_box(.98, .98, 5.14, .16, .22, .05, .015), make_chamfered_box(0, 2.76, 5.14, .42, .06, .04, .01)]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(tail), mats["tail"]), node_name="Rear_Taillights")
    markers = [make_chamfered_box(-.88, 2.94, -4.96, .12, .05, .06, .01), make_chamfered_box(.88, 2.94, -4.96, .12, .05, .06, .01), make_chamfered_box(0, 2.97, -4.98, .10, .045, .05, .01)]
    marker_mat = mats["neon"] if theme.key != "emerald_express_bus" else mats["neon2"]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(markers), marker_mat), node_name="Roof_Marker_Lamps")

    pf = make_box(0, .56, -5.202, .52, .13, .012)
    scene.add_geometry(apply_front_back_uv(pf, mats["plate_f"], -.26, .26, .495, .625, True), node_name="License_Plate_Front")
    pr = make_box(0, .80, 5.178, .58, .145, .012)
    scene.add_geometry(apply_front_back_uv(pr, mats["plate_r"], -.29, .29, .7275, .8725, False), node_name="License_Plate_Rear")

    # Raked windshield, rear glass, side windows and frames.
    alu, glass = [], []
    glass.append(make_quad([-BW + .08, 1.68, -5.02], [BW - .08, 1.68, -5.02], [BW - .08, 2.52, -4.85], [-BW + .08, 2.52, -4.85]))
    alu += [make_cylinder_between(np.array([0, 1.68, -5.015]), np.array([0, 2.52, -4.845]), .016, 8), make_box(0, 2.52, -4.85, BW * 2 - .14, .032, .04)]
    glass.append(make_quad([-.82, 1.80, 5.07], [.82, 1.80, 5.07], [.82, 2.68, 5.07], [-.82, 2.68, 5.07]))
    alu += [make_box(0, 2.68, 5.08, 1.68, .04, .04), make_box(0, 1.80, 5.08, 1.68, .04, .04)]
    spans_r = [(-4.80, -3.82), (-3.70, -2.62), (-2.50, -1.42), (-1.30, -.22), (-.10, .98), (1.10, 2.18), (2.30, 3.38), (3.50, 4.90)]
    spans_l = [(-3.70, -2.62), (-2.50, -1.42), (-1.30, -.22), (-.10, .52), (1.46, 2.18), (2.30, 3.38), (3.50, 4.90)]
    for side, spans in ((1, spans_r), (-1, spans_l)):
        wx, fx = side * (BW - .045), side * (BW - .03)
        for z0, z1 in spans:
            zc, zl = (z0 + z1) / 2, z1 - z0
            glass.append(make_quad([wx, 1.74, z0], [wx, 1.74, z1], [wx, 2.70, z1], [wx, 2.70, z0]))
            alu += [make_box(fx, 1.73, zc, .045, .04, zl + .02), make_box(fx, 2.71, zc, .045, .04, zl + .02)]
            if not (side > 0 and z0 < -4): alu.append(make_box(fx, 2.42, zc, .038, .03, zl))
    frame_mat = mats["chrome"] if theme.key == "silver_arrow_bus" else mats["alu"]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(alu), frame_mat), node_name="Window_Aluminum_Frames")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(glass), mats["glass"]), node_name="Tinted_Windows")

    # Doors on Sri Lankan passenger/left side.
    for door_name, z0, z1 in (("Door_Front", -4.60, -3.84), ("Door_Rear", .58, 1.34)):
        zc, zl = (z0 + z1) / 2, z1 - z0
        solid = trimesh.util.concatenate([make_chamfered_box(-BW + .03, 1.15, zc, .06, 1.14, zl - .02, .015), make_box(-BW + .03, 2.22, z0 + .03, .06, 1.02, .06),
                                          make_box(-BW + .03, 2.22, z1 - .03, .06, 1.02, .06), make_box(-BW + .03, 2.70, zc, .06, .06, zl)])
        scene.add_geometry(apply_side_livery_uv(solid, mats["livery"], flip_u=False), node_name=door_name)
        steps = trimesh.util.concatenate([make_box(-BW + .16, .58, zc, .24, .05, zl - .06), make_box(-BW + .34, .74, zc, .24, .05, zl - .06)])
        scene.add_geometry(apply_solid_mat(steps, mats["floor"]), node_name=f"{door_name}_Steps")

    # LED board.
    scene.add_geometry(apply_solid_mat(make_box(0, 2.66, -4.83, BW * 2 - .16, .28, .10), mats["dash"]), node_name="LED_Board_Housing")
    led_face = make_box(0, 2.65, -4.888, 1.66, .23, .012)
    scene.add_geometry(apply_front_back_uv(led_face, mats["led"], -.83, .83, 2.535, 2.765, True), node_name="LED_Destination_Board")

    # RHD cockpit and cabin shell.
    intwalls = [make_box(-BW + .08, 1.32, .20, .03, .76, 9.40), make_box(BW - .08, 1.32, .20, .03, .76, 9.40), make_box(0, 2.83, .10, BW * 2 - .20, .03, 9.60)]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(intwalls), mats["wall"]), node_name="Interior_Cabin_Trim")
    dash = [make_chamfered_box(0, 1.67, -4.76, BW * 2 - .16, .08, .44, .02), make_chamfered_box(.58, 1.28, -4.74, .96, .68, .44, .05),
            make_chamfered_box(.72, 1.78, -4.64, .64, .10, .30, .03), make_box(.41, 1.68, -4.62, .04, .20, .24), make_box(1.03, 1.68, -4.62, .04, .20, .24),
            make_chamfered_box(-.38, 1.24, -4.80, .96, .56, .34, .04),
            make_cylinder_between(np.array([BW - .075, 1.68, -4.98]), np.array([BW - .075, 2.78, -4.78]), .042, 10),
            make_cylinder_between(np.array([-BW + .075, 1.68, -4.98]), np.array([-BW + .075, 2.78, -4.78]), .042, 10),
            make_cylinder_between(np.array([.72, 1.18, -4.62]), np.array([.72, 1.64, -4.40]), .046, 12),
            make_cylinder_between(np.array([.34, .94, -4.22]), np.array([.36, 1.48, -4.18]), .014, 8)]
    knob = trimesh.creation.icosphere(radius=.032, subdivisions=2); knob.apply_translation([.36, 1.50, -4.18]); dash.append(knob)
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(dash), mats["dash"]), node_name="RHD_Dashboard")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([make_box(.05, 1.58, -4.54, .62, .025, .02), make_box(.18, 1.48, -4.54, .16, .10, .02), make_box(-.08, 1.48, -4.54, .16, .10, .02)]), mats["alu"]), node_name="Dashboard_Console_Trim")
    gauge = make_box(0, 0, 0, .54, .24, .015)
    gauge = apply_front_back_uv(gauge, mats["gauges"], -.27, .27, -.12, .12, False)
    gauge_xf = trimesh.transformations.translation_matrix([.72, 1.66, -4.54]) @ trimesh.transformations.rotation_matrix(math.radians(-20), [1, 0, 0])
    scene.add_geometry(gauge, node_name="Dashboard_Gauge_Cluster", transform=gauge_xf)

    # Steering wheel, hub and open-top spokes.
    wheel_ring = trimesh.creation.torus(major_radius=.220, minor_radius=.021, major_sections=36, minor_sections=12)
    wheel_hub = trimesh.creation.cylinder(radius=.064, height=.055, sections=20)
    spokes = [make_cylinder_between(np.array([0, 0, 0]), np.array([.212 * math.cos(math.radians(a)), .212 * math.sin(math.radians(a)), 0]), .016, 8) for a in (270, 195, 345)]
    sw = trimesh.util.concatenate([wheel_ring, wheel_hub] + spokes)
    sw_xf = trimesh.transformations.translation_matrix([.72, 1.65, -4.38]) @ trimesh.transformations.rotation_matrix(math.radians(-32), [1, 0, 0])
    scene.add_geometry(apply_solid_mat(sw, mats["black"]), node_name="SteeringWheel", transform=sw_xf)

    # Seat rows, driver seat, frames and rear bench.
    fabric, frames = [], []
    add_seat_geometry(.72, -3.96, .48, fabric, frames)
    for rz in [-2.90, -1.96, -1.02, -.08, .86, 1.80, 2.74, 3.68]:
        add_seat_geometry(.86, rz, .40, fabric, frames); add_seat_geometry(.42, rz, .40, fabric, frames)
    for rz in [-2.90, -1.96, -1.02, -.08, 2.10, 3.04, 3.98]:
        add_seat_geometry(-.86, rz, .40, fabric, frames); add_seat_geometry(-.42, rz, .40, fabric, frames)
    for bx in (-.84, -.42, 0, .42, .84): add_seat_geometry(bx, 4.58, .39, fabric, frames)
    seats = trimesh.util.concatenate(fabric)
    sv = seats.vertices
    seats.visual = TextureVisuals(uv=np.stack([(sv[:, 0] + sv[:, 2]) * 1.4, sv[:, 1] * 1.4], axis=1).astype(np.float32), material=mats["seat"])
    scene.add_geometry(seats, node_name="Passenger_And_Driver_Seats")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(frames), mats["chassis"]), node_name="Seat_Frames")

    # Grab rails and neon ceiling lighting.
    poles = []
    for side in (-1, 1):
        px = side * .24
        poles.append(make_cylinder_between(np.array([px, 2.62, -3.55]), np.array([px, 2.62, 4.25]), .018, 8))
        for pz in (-3.50, -1.45, .45, 2.45, 4.20): poles.append(make_cylinder_between(np.array([px, .94, pz]), np.array([px, 2.82, pz]), .018, 8))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(poles), mats["chrome"]), node_name="Chrome_Grab_Poles")
    neon1 = trimesh.util.concatenate([make_cylinder_between(np.array([-.96, 2.79, -4.45]), np.array([-.96, 2.79, 4.75]), .020, 8), make_cylinder_between(np.array([.96, 2.79, -4.45]), np.array([.96, 2.79, 4.75]), .020, 8)])
    neon2 = trimesh.util.concatenate([make_cylinder_between(np.array([-.48, 2.81, -4.35]), np.array([-.48, 2.81, 4.65]), .018, 8), make_cylinder_between(np.array([.48, 2.81, -4.35]), np.array([.48, 2.81, 4.65]), .018, 8)])
    scene.add_geometry(apply_solid_mat(neon1, mats["neon"]), node_name="Neon_Strip_Primary")
    scene.add_geometry(apply_solid_mat(neon2, mats["neon2"]), node_name="Neon_Strip_Secondary")

    # Theme-specific sculptural ornamentation.
    if theme.key == "silver_arrow_bus":
        # Raised electric-blue lightning-edge rails and underglow strips.
        arrow_tubes = []
        for side in (-1, 1):
            x = side * 1.172
            pts = [np.array([x, 1.28, -3.75]), np.array([x, 1.48, -2.3]), np.array([x, 1.30, -1.2]), np.array([x, 1.55, .7]), np.array([x, 1.34, 2.2])]
            arrow_tubes.append(tube_polyline(pts, .023, 8))
            arrow_tubes.append(make_cylinder_between(np.array([side * 1.03, .48, -4.5]), np.array([side * 1.03, .48, 4.6]), .018, 8))
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(arrow_tubes), mats["neon"]), node_name="Lightning_Arrow_3D_Trim")
        # Small sharp zig-zag across the front fascia, tying the side arrows into the nose.
        front_bolt = tube_polyline([
            np.array([-.78, 1.26, -5.195]), np.array([-.34, 1.42, -5.195]), np.array([-.50, 1.43, -5.195]),
            np.array([.04, 1.25, -5.195]), np.array([.48, 1.34, -5.195]), np.array([.78, 1.18, -5.195]),
        ], .020, 8)
        scene.add_geometry(apply_solid_mat(front_bolt, mats["neon"]), node_name="Front_Lightning_Arrow_Accent")
    elif theme.key == "emerald_express_bus":
        # Geometric pleated curtains behind selected side windows.  Each curtain is
        # a sinusoidal sheet so pleats remain visible even when untextured.
        curtain_meshes = []
        curtain_spans = [(-3.55, -2.75), (-2.35, -1.55), (-1.15, -.35), (.05, .85), (1.65, 2.75), (3.0, 4.55)]
        for side in (-1, 1):
            xbase = side * 1.00
            for z0, z1 in curtain_spans:
                rows, cols = 5, 18
                verts = []
                for iy in range(rows):
                    yy = 1.79 + (2.66 - 1.79) * iy / (rows - 1)
                    for iz in range(cols):
                        zz = z0 + (z1 - z0) * iz / (cols - 1)
                        xx = xbase + side * .045 * math.sin((iz / (cols - 1)) * math.pi * 7)
                        verts.append([xx, yy, zz])
                faces = []
                for iy in range(rows - 1):
                    for iz in range(cols - 1):
                        a = iy * cols + iz; b = a + 1; c = a + cols; d = c + 1
                        faces += [[a, c, b], [b, c, d]]
                mesh = trimesh.Trimesh(np.array(verts), np.array(faces), process=False)
                uv = np.array([[((v[2] - z0) / (z1 - z0)), ((v[1] - 1.79) / .87)] for v in verts], dtype=np.float32)
                mesh.visual = TextureVisuals(uv=uv, material=mats["curtain"])
                curtain_meshes.append(mesh)
        scene.add_geometry(trimesh.util.concatenate(curtain_meshes), node_name="Pleated_Green_Curtains")
    else:
        # Gold flame pinstripes as genuine raised geometry, plus front crown/crest.
        flame_trim = []
        for side in (-1, 1):
            x = side * 1.172
            pts = [np.array([x, 1.05, -4.5]), np.array([x, 1.18, -3.0]), np.array([x, 1.02, -1.8]), np.array([x, 1.22, .2]), np.array([x, 1.03, 1.8]), np.array([x, 1.20, 4.4])]
            flame_trim.append(tube_polyline(pts, .022, 8))
        # Thin original shield/crest prism in the XY plane (hand-triangulated,
        # avoiding any external geometry dependency beyond trimesh itself).
        poly = shield_polygon(0, 0, .42, .50)
        n = len(poly)
        depth = .018
        center = np.mean(np.asarray(poly), axis=0)
        verts = [[px, py, -depth / 2] for px, py in poly] + [[px, py, depth / 2] for px, py in poly]
        verts += [[center[0], center[1], -depth / 2], [center[0], center[1], depth / 2]]
        cf, cb = 2 * n, 2 * n + 1
        faces = []
        for i in range(n):
            j = (i + 1) % n
            faces += [[cf, j, i], [cb, n + i, n + j], [i, j, n + j], [i, n + j, n + i]]
        crest = trimesh.Trimesh(np.array(verts), np.array(faces), process=True)
        crest.apply_translation([0, 1.48, -5.19])
        flame_trim.append(crest)
        crown = trimesh.util.concatenate([make_box(-.12, 1.78, -5.18, .07, .12, .025), make_box(0, 1.82, -5.18, .07, .18, .025), make_box(.12, 1.78, -5.18, .07, .12, .025), make_box(0, 1.69, -5.18, .34, .055, .025)])
        flame_trim.append(crown)
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(flame_trim), make_pbr_mat("RoyalGold", rgba=(245, 184, 38, 255), metallic=.78, roughness=.24, emissive_factor=[.20, .10, .01])), node_name="Royal_Crest_And_Gold_Flame_Trim")
        # Raised gold flame tongues across the front fascia/grille surround.
        front_flames = trimesh.util.concatenate([
            tube_polyline([np.array([-.96, .98, -5.195]), np.array([-.58, 1.18, -5.195]), np.array([-.24, 1.03, -5.195]), np.array([.02, 1.24, -5.195])], .018, 8),
            tube_polyline([np.array([.96, .98, -5.195]), np.array([.58, 1.18, -5.195]), np.array([.24, 1.03, -5.195]), np.array([-.02, 1.24, -5.195])], .018, 8),
        ])
        scene.add_geometry(apply_solid_mat(front_flames, make_pbr_mat("RoyalGold", rgba=(245, 184, 38, 255), metallic=.78, roughness=.24, emissive_factor=[.20, .10, .01])), node_name="Front_Gold_Flame_Accents")
        crest_face = make_box(0, 1.48, -5.205, .40, .34, .008)
        scene.add_geometry(apply_front_back_uv(crest_face, mats["crest"], -.20, .20, 1.31, 1.65, True), node_name="Special_Royal_Crest_Badge")
        # Distinct glowing red brow accent bar above windshield.
        brow = trimesh.util.concatenate([make_cylinder_between(np.array([-1.02, 2.59, -4.91]), np.array([1.02, 2.59, -4.91]), .022, 10), make_box(0, 2.56, -4.91, 2.04, .035, .025)])
        scene.add_geometry(apply_solid_mat(brow, mats["tail"]), node_name="Red_Brow_Accent_Lights")

    # Four required wheel nodes; dual tires in rear groups.
    wheel_configs = [("Wheel_FL", (-1.01, .50, -3.15), False, -1.0), ("Wheel_FR", (1.01, .50, -3.15), False, 1.0),
                     ("Wheel_RL", (-.88, .50, 2.45), True, -1.0), ("Wheel_RR", (.88, .50, 2.45), True, 1.0)]
    for wname, pos, dual, outer in wheel_configs:
        parts = make_sculpted_tire_and_rim(mats["tire"], mats["rim"], mats["hub"], mats["drum"], mats["chrome"], .50, .30, dual, outer)
        xf = trimesh.transformations.translation_matrix(pos)
        tire, _ = parts[0]
        scene.add_geometry(tire, node_name=wname, geom_name=f"{wname}_Tire", transform=xf)
        for sub, suffix in parts[1:]:
            scene.add_geometry(sub, node_name=f"{wname}_{suffix}", geom_name=f"{wname}_{suffix}", parent_node_name=wname)

    model_path = VEHICLE_DIR / f"{theme.key}.glb"
    scene.export(str(model_path), file_type="glb")

    # Patch crucial GLTF material flags after export.
    gltf = pygltflib.GLTF2().load(str(model_path))
    for mat in gltf.materials:
        if mat.name == "PrivacyTintedGlass":
            mat.alphaMode = "BLEND"; mat.doubleSided = True
        elif mat.name in {"LEDDestinationBoard", "ThemeNeon", "ThemeNeonSecondary", "HeadlightEmissive", "AmberLamp", "RedTaillight", "DashboardGauges"}:
            if not mat.emissiveFactor or mat.emissiveFactor == [0.0, 0.0, 0.0]:
                defaults = {
                    "LEDDestinationBoard": [1, 1, 1], "HeadlightEmissive": [.95, .9, .72],
                    "AmberLamp": [.9, .43, .03], "RedTaillight": [.9, .05, .04],
                }
                mat.emissiveFactor = defaults.get(mat.name, [v / 255 for v in theme.accent])
    gltf.save(str(model_path))
    print(f"[custom buses] exported {model_path}")
    return model_path


# =============================================================================
# ROUND-2 CC0 HIGH-DETAIL DERIVATIVE IMPLEMENTATION
# =============================================================================
# The legacy procedural builder above is retained for reference, but the active
# build_bus implementation below uses the verified CC0 1.0 tevy.dev city bus as
# its sculpted core, as required by docs/phase3_spec.md sections 9-10.  The
# original Sri Lankan modified-bus artwork and decorations are then layered on
# as thin vinyl/trim geometry rather than replacement box shells.

CC0_CITY_BUS = REPO_ROOT / "assets" / "models" / "cc0_bases" / "city-bus.norm.glb"
BUS_TARGET_LENGTH = 10.30
BUS_TARGET_WIDTH = 2.44
BUS_TARGET_HEIGHT = 3.15


def _cut_contract_wheel_arch_openings(mesh: trimesh.Trimesh) -> trimesh.Trimesh:
    """Cut real circular openings in donor body panels at the rig wheel positions.

    The donor city bus was authored with wheel openings slightly behind the
    project's heavy-bus physics contract.  Simply moving the detailed wheels to
    the required Wheel_* pivots left the original sheet metal covering their
    centres, producing the criticised pasted-on crescent/disc wheels.  The mesh
    is finely tessellated but contains a few broad lower-panel triangles, so it
    is first subdivided locally-uniformly and triangles whose centres fall inside
    the 0.59 m arch cylinders are removed.  Separate black inner tubs and rubber
    arch moldings (added later) provide the physically correct recessed depth.
    The donor body materials are untextured colour/PBR factors, so replacement
    UVs do not discard any painted detail.
    """
    original_faces = len(mesh.faces)
    vertices, faces = trimesh.remesh.subdivide_to_size(
        np.asarray(mesh.vertices), np.asarray(mesh.faces), max_edge=.115,
    )
    centres = trimesh.Trimesh(vertices=vertices, faces=faces, process=False).triangles_center
    remove = np.zeros(len(faces), dtype=bool)
    for wheel_z in (-3.15, 2.45):
        radial = np.sqrt((centres[:, 1] - .50) ** 2 + (centres[:, 2] - wheel_z) ** 2)
        remove |= (radial < .59) & (np.abs(centres[:, 0]) > .64)
    if not np.any(remove):
        return mesh
    keep = np.flatnonzero(~remove)
    unique, inverse = np.unique(faces[keep].reshape(-1), return_inverse=True)
    out = trimesh.Trimesh(
        vertices=vertices[unique].copy(),
        faces=inverse.reshape((-1, 3)).astype(np.int64),
        process=False,
    )
    material = getattr(getattr(mesh.visual, "material", None), "copy", lambda: getattr(mesh.visual, "material", None))()
    out.visual = TextureVisuals(
        uv=np.zeros((len(out.vertices), 2), dtype=np.float32),
        material=material,
    )
    out.metadata["wheel_arch_cut_faces"] = int(np.count_nonzero(remove))
    out.metadata["source_faces"] = int(original_faces)
    return out


def _normalized_cc0_city_bus() -> tuple[trimesh.Scene, dict[str, object]]:
    """Decode, rotate, scale, ground and node-normalize the CC0 city bus.

    tevy's normalized GLB uses KHR_mesh_quantization.  trimesh exposes signed
    normalized integer vertex positions as large integer-valued floats, so the
    shared traffic decoder is essential.  The source bus is forward +Z and uses
    lowercase wheel nodes; this function returns forward -Z and bindable
    Wheel_FL/Wheel_FR/Wheel_RL/Wheel_RR parent nodes with locally centered,
    detailed tire/rim/hub geometry.
    """
    from build_cc0_traffic import bake_scene, is_wheel_node

    src = trimesh.load(str(CC0_CITY_BUS))
    raw_parts = []
    normalization_parts = []
    for node, mesh in bake_scene(src):
        # The custom RHD cockpit below supplies a correctly placed Sri Lankan
        # steering wheel; omit the source bus's opposite-side steering wheel.
        if "steering_wheel" in node.lower():
            continue
        # Retain the donor's roof equipment only in the historical dimensional
        # normalization envelope.  That envelope was already validated against
        # the proven 10.30 x 2.44 x 3.15 m heavy-bus proportions and keeps the
        # body/crowned roof from becoming over-tall.  The equipment meshes
        # themselves are not added below because non-AC Lanka Ashok/Viking
        # service buses have a clean roof rather than modern curved-coach pods.
        normalization_parts.append((node, mesh))
        raw_parts.append((node, mesh))

    mins = np.min(np.array([m.bounds[0] for _, m in normalization_parts]), axis=0)
    maxs = np.max(np.array([m.bounds[1] for _, m in normalization_parts]), axis=0)
    raw = maxs - mins
    scale_len = BUS_TARGET_LENGTH / float(raw[2])
    sx = BUS_TARGET_WIDTH / (float(raw[0]) * scale_len)
    sy = BUS_TARGET_HEIGHT / (float(raw[1]) * scale_len)
    rot = trimesh.transformations.rotation_matrix(math.pi, [0, 1, 0])
    base_xf = trimesh.transformations.scale_matrix(scale_len) @ rot

    baked: list[tuple[str, trimesh.Trimesh]] = []
    for node, mesh in raw_parts:
        m2 = mesh.copy()
        m2.apply_transform(base_xf)
        m2.vertices[:, 0] *= sx
        m2.vertices[:, 1] *= sy
        if is_wheel_node(node):
            center = (m2.bounds[0] + m2.bounds[1]) * .5
            m2.vertices[:, 0] = center[0] + (m2.vertices[:, 0] - center[0]) / sx
            m2.vertices[:, 1] = center[1] + (m2.vertices[:, 1] - center[1]) / sy
        baked.append((node, m2))

    mins = np.min(np.array([m.bounds[0] for _, m in baked]), axis=0)
    maxs = np.max(np.array([m.bounds[1] for _, m in baked]), axis=0)
    center_x = float((mins[0] + maxs[0]) * .5)
    center_z = float((mins[2] + maxs[2]) * .5)
    ground_y = float(mins[1])
    for _, mesh in baked:
        mesh.apply_translation([-center_x, -ground_y, -center_z])

    # Correct the slight roof-height loss caused by circular-wheel counter
    # scaling, without stretching tire geometry.
    mins = np.min(np.array([m.bounds[0] for _, m in baked]), axis=0)
    maxs = np.max(np.array([m.bounds[1] for _, m in baked]), axis=0)
    current_h = float(maxs[1] - mins[1])
    if current_h > .01 and abs(current_h - BUS_TARGET_HEIGHT) > 1e-4:
        fix = BUS_TARGET_HEIGHT / current_h
        for node, mesh in baked:
            if not is_wheel_node(node):
                mesh.vertices[:, 1] *= fix

    scene = trimesh.Scene()
    wheel_groups: dict[str, list[tuple[str, trimesh.Trimesh]]] = {"Wheel_FL": [], "Wheel_FR": [], "Wheel_RL": [], "Wheel_RR": []}
    body_bounds_min, body_bounds_max = [], []
    for node, mesh in baked:
        nlow = node.lower()
        wheel_key = None
        for prefix, target in (("wheel_fl", "Wheel_FL"), ("wheel_fr", "Wheel_FR"), ("wheel_rl", "Wheel_RL"), ("wheel_rr", "Wheel_RR")):
            if nlow.startswith(prefix):
                wheel_key = target
                break
        if wheel_key:
            wheel_groups[wheel_key].append((node, mesh))
        elif "roof_equipment" in nlow or nlow == "body_4":
            # Equipment participates in the historical dimensional normalization
            # above but is deliberately not instantiated in the visible Lanka
            # service-bus derivative.  The donor's generic curved-coach roof
            # sheet is misleadingly named body_4: its raised longitudinal ribs
            # read as floating white luggage-rack tubes above the replacement
            # crown.  The procedural crowned roof fully closes this volume, so
            # omit the donor sheet rather than trying to preserve it.
            continue
        else:
            if nlow.startswith("body"):
                mesh = _cut_contract_wheel_arch_openings(mesh)
            scene.add_geometry(mesh, node_name=f"CC0_{node}", geom_name=f"cc0_{node}")
            if nlow.startswith("body"):
                body_bounds_min.append(mesh.bounds[0]); body_bounds_max.append(mesh.bounds[1])

    # Shared rig contract: the custom fleet reuses the proven Viking heavy-bus
    # physics positions (vehicle_specs.gd wheel blocks), so the detailed CC0
    # wheels are radially upscaled to the Viking 0.50 m tire radius and their
    # group centers are placed exactly on the contract positions.  This keeps
    # visual spin/steer pivots, suspension raycasts, vinyl arch cutouts and
    # rubber arch moldings in perfect registration instead of the Round-2
    # mismatch (front Z=-2.575 vs physics Z=-3.15) that made the exposed side
    # wheel read as a detached pasted-on disc.
    wheel_contract: dict[str, tuple[float, float]] = {
        "Wheel_FL": (-0.97, -3.15), "Wheel_FR": (0.97, -3.15),
        "Wheel_RL": (-0.85, 2.45), "Wheel_RR": (0.85, 2.45),
    }
    target_radius = 0.50
    wheel_centers: dict[str, np.ndarray] = {}
    for wname, pieces in wheel_groups.items():
        if not pieces:
            continue
        pieces.sort(key=lambda item: item[0])
        mn = np.min(np.array([m.bounds[0] for _, m in pieces]), axis=0)
        mx = np.max(np.array([m.bounds[1] for _, m in pieces]), axis=0)
        center = (mn + mx) * .5
        src_radius = max(1e-5, float((mx[1] - mn[1]) * .5))
        radial_scale = target_radius / src_radius
        tx, tz = wheel_contract[wname]
        rig_center = np.array([tx, target_radius, tz])
        wheel_centers[wname] = rig_center
        for idx, (node, mesh) in enumerate(pieces):
            mesh.vertices = mesh.vertices - center
            # Wheels are cylinders whose axle runs along X: scaling Y/Z
            # uniformly enlarges the tire/rim radius without altering width,
            # and keeps the tire contact patch exactly at Y=0 once the group
            # origin sits at the 0.50 m contract hub height.  Rim/hub detail is
            # deliberately 12% smaller than the tire and stepped inboard.  That
            # leaves a substantial black sidewall annulus/shoulder visible, so
            # the wheel reads as a recessed rubber tire with a metal rim rather
            # than a flat polished disc pasted onto the bus side.
            detail_scale = radial_scale if idx == 0 else radial_scale * .88
            mesh.vertices[:, 1] *= detail_scale
            mesh.vertices[:, 2] *= detail_scale
            if idx > 0:
                mesh.vertices[:, 0] += -math.copysign(.038, tx)
            if idx == 0:
                scene.add_geometry(mesh, node_name=wname, geom_name=f"{wname}_detailed_tire",
                                   transform=trimesh.transformations.translation_matrix(rig_center))
            else:
                scene.add_geometry(mesh, node_name=f"{wname}_detail_{idx}", geom_name=f"{wname}_detail_{idx}",
                                   parent_node_name=wname)

    bmin = np.min(np.array(body_bounds_min), axis=0)
    bmax = np.max(np.array(body_bounds_max), axis=0)
    meta: dict[str, object] = {
        # body_11 includes outermost panel-gap/mirror mounting protrusions.
        # Cap vinyl placement at the actual sidewall glass plane so added trim
        # does not make the bus wider than its mirrors (2.44 m overall).
        "side_x": min(float(max(abs(bmin[0]), abs(bmax[0])) + .018), 1.12),
        "front_z": float(bmin[2] - .018),
        "rear_z": float(bmax[2] + .018),
        "roof_y": float(bmax[1]),
        "wheel_centers": wheel_centers,
    }
    return scene, meta


def _double_sided_faces(faces: list[list[int]]) -> list[list[int]]:
    """Return thin-sheet faces without destructive duplicate winding.

    Historically this helper appended reversed triangles sharing the same
    vertices.  That made the geometry visible from both sides but also made
    trimesh's averaged vertex normals cancel almost exactly to zero, so large
    vinyl/roof/glass sheets shaded as dark blue-grey pasted cards in GL.  Thin
    manufactured sheets now rely on glTF doubleSided material flags instead;
    their single geometric winding preserves valid vertex normals and correct
    paint/glass highlight response.
    """
    return faces


def _side_band(side: float, x: float, points: list[tuple[float, float]], width: float) -> trimesh.Trimesh:
    """Flat z/y ribbon on one bus side, with both winding directions."""
    verts: list[list[float]] = []
    # Offset each segment perpendicular to its local z/y direction.
    for i, (zz, yy) in enumerate(points):
        if i == 0:
            dz = points[1][0] - zz; dy = points[1][1] - yy
        elif i == len(points) - 1:
            dz = zz - points[i - 1][0]; dy = yy - points[i - 1][1]
        else:
            dz = points[i + 1][0] - points[i - 1][0]; dy = points[i + 1][1] - points[i - 1][1]
        length = math.hypot(dz, dy) or 1.0
        pz, py = -dy / length * width * .5, dz / length * width * .5
        verts.append([side * x, yy + py, zz + pz])
        verts.append([side * x, yy - py, zz - pz])
    faces = []
    for i in range(len(points) - 1):
        a = i * 2; faces.append([a, a + 1, a + 3]); faces.append([a, a + 3, a + 2])
    return trimesh.Trimesh(np.array(verts), np.array(_double_sided_faces(faces)), process=False)


def _side_triangle(side: float, x: float, a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> trimesh.Trimesh:
    verts = np.array([[side * x, a[1], a[0]], [side * x, b[1], b[0]], [side * x, c[1], c[0]]], dtype=np.float64)
    return trimesh.Trimesh(verts, np.array(_double_sided_faces([[0, 1, 2]])), process=False)


def _uv_side_decal(mesh: trimesh.Trimesh, mat: object, z_min: float, z_max: float, y_min: float, y_max: float,
                   v0: float = .43, v1: float = .95, flip_u: bool = False) -> trimesh.Trimesh:
    vv = mesh.vertices
    u = (vv[:, 2] - z_min) / max(1e-6, z_max - z_min)
    if flip_u:
        u = 1.0 - u
    v = v0 + (vv[:, 1] - y_min) / max(1e-6, y_max - y_min) * (v1 - v0)
    mesh.visual = TextureVisuals(uv=np.stack([u, v], axis=1).astype(np.float32), material=mat)
    return mesh


def _livery_skin_with_arch_cutouts(side: float, x: float, z_min: float, z_max: float, y_top: float,
                                    wheel_zs: list[float], mat: object, flip_u: bool) -> trimesh.Trimesh:
    """Zero-thickness vinyl wrap with real wheel-arch and door interruptions.

    The sheet samples one continuous global livery UV range, but on the Sri
    Lankan passenger/left side it is generated as separate manufactured skin
    sections around the two sliding-door apertures.  Round-10 and earlier
    bridged the doors with an opaque decal plane, hiding the moving panels even
    when their rig animation was correct.  Splitting the sheet preserves the
    artwork registration while allowing the parented Door_Front/Door_Rear panels
    and their hardware to remain the visible exterior surface.
    """

    default_bottom = .60
    # Arch openings follow the rig-contract 0.50 m wheel radius / 0.50 m hub
    # height.  Keep the opening close to the tire: real bus wheel arches leave
    # only a narrow running clearance.  Oversized circular cutouts expose too
    # much black inner closure and make the wheel read as a pasted-on disc.
    arch_radius = .615
    wheel_center_y = .50

    if side < 0.0:
        # Margins tuck a few centimetres beneath the fixed rubber/door frames;
        # the animated panels cover the remainder when closed.
        # Omit the tiny strip ahead of the front door: the manufactured nose
        # patch below covers that narrow corner without a floating decal shard.
        z_sections = [(-3.66, .48), (1.49, z_max)]
    else:
        z_sections = [(z_min, z_max)]

    pieces: list[trimesh.Trimesh] = []
    for section_z0, section_z1 in z_sections:
        if section_z1 - section_z0 < .035:
            continue
        sample_count = max(4, int(round(121 * (section_z1 - section_z0) / max(1e-6, z_max - z_min))))
        zs = np.linspace(section_z0, section_z1, sample_count)
        verts: list[list[float]] = []
        uv: list[list[float]] = []
        for zz in zs:
            y_bottom = default_bottom
            for wz in wheel_zs:
                dz = abs(float(zz) - wz)
                if dz < arch_radius:
                    arch_y = wheel_center_y + math.sqrt(arch_radius * arch_radius - dz * dz) + .018
                    y_bottom = max(y_bottom, arch_y)
            for yy in (y_bottom, y_top):
                verts.append([side * x, yy, float(zz)])
                # Global longitudinal UV registration is intentional: splitting
                # the mesh must not rescale the procedural livery artwork.
                u = (float(zz) - z_min) / (z_max - z_min)
                if flip_u:
                    u = 1.0 - u
                # Sample the bold middle/lower portion of the 2048px livery atlas.
                v = .43 + (yy - .52) / 1.36 * .52
                uv.append([u, v])
        faces = []
        for i in range(len(zs) - 1):
            a = i * 2; faces += [[a, a + 1, a + 3], [a, a + 3, a + 2]]
        mesh = trimesh.Trimesh(np.array(verts), np.array(_double_sided_faces(faces)), process=False)
        mesh.visual = TextureVisuals(uv=np.array(uv, dtype=np.float32), material=mat)
        pieces.append(mesh)
    if len(pieces) == 1:
        return pieces[0]
    return trimesh.util.concatenate(pieces)


def _sin_side_band(side: float, x: float, z0: float, z1: float, base_y: float, amp: float, phase: float,
                   width: float, samples: int = 28) -> trimesh.Trimesh:
    pts = []
    for i in range(samples):
        f = i / (samples - 1)
        zz = z0 + (z1 - z0) * f
        yy = base_y + amp * math.sin(f * math.pi * 2.15 + phase) + .10 * math.sin(f * math.pi * 5.0 + phase * .7)
        pts.append((zz, yy))
    return _side_band(side, x, pts, width)


def _x_axis_cylinder(radius: float, depth: float, sections: int = 24) -> trimesh.Trimesh:
    """Cylinder whose axle runs along local X (the bus wheel axle direction)."""
    cyl = trimesh.creation.cylinder(radius=radius, height=depth, sections=sections)
    cyl.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 1, 0]))
    return cyl


def _add_detailed_wheel_hardware(scene: trimesh.Scene, meta: dict[str, object], mats: dict[str, object]) -> None:
    """Attach rotating tire/rim/brake detail below the existing Wheel_* pivots."""
    wheel_centers: dict[str, np.ndarray] = meta["wheel_centers"]  # type: ignore[assignment]
    for wname, center in wheel_centers.items():
        sign = -1.0 if float(center[0]) < 0.0 else 1.0
        # Material regions are small enough that separate rubber/metal nodes are
        # clearer than a compromise single material.  They remain children of the
        # rigged wheel pivot and therefore inherit spin/steering transforms.
        rubber_parts = []
        metal_parts = []
        # Split by radial distance from the axle: tread/tire carcass is rubber,
        # everything close to the hub is metal.  This is build-time geometry, so
        # component separation is deterministic and does not alter pivots.
        # The concatenated overlay is re-created piecemeal here for material
        # correctness while sharing exactly the same construction contract.
        tire = trimesh.creation.torus(major_radius=.372, minor_radius=.096, major_sections=48, minor_sections=14)
        tire.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 1, 0]))
        rubber_parts.append(tire)
        for i in range(30):
            a = math.tau * i / 30.0
            block = make_box(0, .468, 0, .255, .040, .118)
            block.apply_transform(trimesh.transformations.rotation_matrix(math.radians(10 if i % 2 else -10), [0, 1, 0]))
            block.apply_transform(trimesh.transformations.rotation_matrix(a, [1, 0, 0]))
            rubber_parts.append(block)
        # Layered heavy-bus steel rim.  A shallow backing disc covers the donor
        # mesh's broad flat/brown outer face; raised rim ring, spokes, hub, lug
        # nuts and dark ventilation holes sit just proud of it.  Everything is
        # still local to the wheel pivot and rotates as one rigid assembly.
        rotor = _x_axis_cylinder(.215, .018, 36); rotor.apply_translation([sign * .040, 0, 0]); metal_parts.append(rotor)
        backing = _x_axis_cylinder(.242, .020, 40); backing.apply_translation([sign * .104, 0, 0]); metal_parts.append(backing)
        face_x = sign * .126
        rim_ring = trimesh.creation.torus(major_radius=.205, minor_radius=.031, major_sections=36, minor_sections=10)
        rim_ring.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 1, 0])); rim_ring.apply_translation([face_x, 0, 0]); metal_parts.append(rim_ring)
        hub = _x_axis_cylinder(.073, .130, 24); hub.apply_translation([face_x, 0, 0]); metal_parts.append(hub)
        for k in range(8):
            a = math.tau * k / 8.0
            metal_parts.append(make_cylinder_between(np.array([face_x, math.cos(a) * .060, math.sin(a) * .060]), np.array([face_x, math.cos(a) * .196, math.sin(a) * .196]), .018, 8))
            lug = trimesh.creation.icosphere(subdivisions=1, radius=.014)
            lug.apply_translation([face_x + sign * .022, math.cos(a) * .050, math.sin(a) * .050]); metal_parts.append(lug)
            vent = _x_axis_cylinder(.026, .010, 12)
            vent.apply_translation([face_x + sign * .018, math.cos(a + math.pi / 8.0) * .136, math.sin(a + math.pi / 8.0) * .136])
            rubber_parts.append(vent)
        scene.add_geometry(_apply_wheel_rubber_uv(trimesh.util.concatenate(rubber_parts), mats["tire"]),
                           node_name=f"{wname}_Treaded_Tire_Overlay", geom_name=f"{wname}_treaded_tire_overlay",
                           parent_node_name=wname)
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(metal_parts), mats["rim"]),
                           node_name=f"{wname}_Steel_Rim_Brake_Overlay", geom_name=f"{wname}_steel_rim_brake_overlay",
                           parent_node_name=wname)


def _person_piece_material(mats: dict[str, object], key: str, pieces: list[trimesh.Trimesh]) -> trimesh.Trimesh:
    mesh = trimesh.util.concatenate(pieces)
    mat = mats[key]
    if getattr(mat, "baseColorTexture", None) is not None:
        # Solid-material helper UVs are all zero, which would sample exactly one
        # texel and still look flat.  Occupant pieces are small interior depth
        # geometry, so a lightweight object-space weave projection is enough:
        # cloth grain varies over torso/limbs without any rig or runtime cost.
        vv = np.asarray(mesh.vertices)
        uv = np.stack([
            (vv[:, 0] * 5.7 + vv[:, 2] * 3.1) % 1.0,
            (vv[:, 1] * 4.3 + vv[:, 2] * 1.9) % 1.0,
        ], axis=1).astype(np.float32)
        mesh.visual = TextureVisuals(uv=uv, material=mat)
        return mesh
    return apply_solid_mat(mesh, mat)


def _append_seated_figure(groups: dict[str, list[trimesh.Trimesh]], x: float, z: float, shirt_key: str,
                          scale: float, yaw_bias: float = 0.0) -> None:
    """Append a small but articulated seated occupant inside the CC0 cabin.

    These are intentionally interior depth figures: rounded head/hair, cloth
    torso, upper arms, forearms, hips and folded legs.  At road-level gameplay
    distance they read as passengers through the corrected transparent glazing
    rather than as foreground mannequins.
    """
    s = scale
    seat_y = 1.38
    # Soft overlapping clothed volumes rather than a single rectangular box:
    # a tapered-looking ellipsoid torso, rounded shoulder mass and small neck.
    # Through the bus glass this reads as a seated person rather than a blue/
    # rust coloured capsule or toy mannequin, while remaining very cheap.
    torso = trimesh.creation.icosphere(subdivisions=2, radius=.205 * s)
    torso.apply_scale([.88, 1.34, .56])
    torso.apply_transform(trimesh.transformations.rotation_matrix(math.radians(-4), [1, 0, 0]))
    torso.apply_translation([x, seat_y + .31 * s, z])
    shoulders = make_cylinder_between(
        np.array([x - .18 * s, seat_y + .47 * s, z - .002 * s]),
        np.array([x + .18 * s, seat_y + .47 * s, z - .002 * s]),
        .065 * s, 12,
    )
    groups[shirt_key].extend((torso, shoulders))
    neck = make_cylinder_between(
        np.array([x, seat_y + .505 * s, z - .012 * s]),
        np.array([x, seat_y + .600 * s, z - .014 * s]),
        .042 * s, 12,
    )
    groups["skin"].append(neck)

    head = trimesh.creation.icosphere(subdivisions=2, radius=.092 * s)
    head.apply_scale([.88, 1.10, .94])
    head.apply_translation([x, seat_y + .62 * s, z - .018 * s])
    groups["skin"].append(head)
    hair = trimesh.creation.icosphere(subdivisions=1, radius=.099 * s)
    hair.apply_scale([.96, .70, 1.00])
    hair.apply_translation([x, seat_y + .675 * s, z + .004 * s])
    groups["hair"].append(hair)

    # Folded legs point forward (-Z); small offsets avoid identical cloned poses.
    for side in (-1.0, 1.0):
        sx = x + side * .075 * s
        thigh = make_cylinder_between(np.array([sx, seat_y + .08 * s, z - .01 * s]),
                                      np.array([sx + side * .012, seat_y + .02 * s, z - .27 * s]), .045 * s, 8)
        shin = make_cylinder_between(np.array([sx + side * .012, seat_y + .02 * s, z - .27 * s]),
                                     np.array([sx + side * .010, seat_y - .30 * s, z - .25 * s]), .038 * s, 8)
        groups["trousers"].extend((thigh, shin))
        shoulder = np.array([x + side * .17 * s, seat_y + .43 * s, z - .015 * s])
        elbow = np.array([x + side * (.19 + .015 * yaw_bias) * s, seat_y + .25 * s, z - .10 * s])
        hand = np.array([x + side * (.13 - .010 * yaw_bias) * s, seat_y + .14 * s, z - .22 * s])
        groups[shirt_key].append(make_cylinder_between(shoulder, elbow, .035 * s, 8))
        groups["skin"].append(make_cylinder_between(elbow, hand, .028 * s, 8))
        palm = trimesh.creation.icosphere(subdivisions=1, radius=.032 * s)
        palm.apply_translation(hand)
        groups["skin"].append(palm)


def _add_interior_occupants(scene: trimesh.Scene, meta: dict[str, object], theme: BusTheme, mats: dict[str, object]) -> None:
    groups: dict[str, list[trimesh.Trimesh]] = {k: [] for k in ("skin", "hair", "shirt_a", "shirt_b", "shirt_c", "trousers")}
    front_z = float(meta["front_z"])
    # Right-hand-drive driver, with hands forward/down toward the separately
    # rigged steering wheel.  A slightly larger scale reads through the windscreen.
    _append_seated_figure(groups, .70, front_z + 1.02, "shirt_a", .98)
    # Sparse believable seated passengers, staggered across the cabin and away
    # from both door apertures.  Clothing colors/scale/pose biases vary so the
    # silhouettes do not read as copied capsules.
    placements = [
        (-.58, -2.72, "shirt_b", .94, -1.0), (.56, -1.82, "shirt_c", .90, 1.0),
        (-.60, -.76, "shirt_c", .96, .4), (.58, .18, "shirt_b", .88, -.6),
        (-.57, 2.18, "shirt_a", .93, .8), (.57, 3.14, "shirt_c", .91, -1.0),
        (-.28, 4.18, "shirt_b", .89, .2),
    ]
    for x, z, shirt, sc, bias in placements:
        _append_seated_figure(groups, x, z, shirt, sc, bias)
    for key, pieces in groups.items():
        if pieces:
            scene.add_geometry(_person_piece_material(mats, key, pieces), node_name=f"Interior_Occupants_{key}")


def _add_underbody_and_weather_details(scene: trimesh.Scene, meta: dict[str, object], mats: dict[str, object]) -> None:
    """Mechanical underside, mudflaps and windscreen wipers visible at road level."""
    wheel_centers: dict[str, np.ndarray] = meta["wheel_centers"]  # type: ignore[assignment]
    front_z = float(meta["front_z"])
    side_x = float(meta["side_x"])
    front_axle_z = float(wheel_centers.get("Wheel_FL", np.array([0, 0, -3.15]))[2])
    rear_axle_z = float(wheel_centers.get("Wheel_RL", np.array([0, 0, 2.45]))[2])
    chassis_parts = [
        make_cylinder_between(np.array([-1.02, .50, front_axle_z]), np.array([1.02, .50, front_axle_z]), .065, 14),
        make_cylinder_between(np.array([-1.00, .50, rear_axle_z]), np.array([1.00, .50, rear_axle_z]), .078, 14),
        make_cylinder_between(np.array([0, .42, front_axle_z + .20]), np.array([0, .42, rear_axle_z - .15]), .045, 12),
        make_chamfered_box(.58, .35, .35, .48, .30, 1.15, .045),  # fuel tank
        make_cylinder_between(np.array([-.50, .32, 1.15]), np.array([-.50, .32, 2.55]), .095, 18),  # muffler
        make_cylinder_between(np.array([-.50, .34, 2.52]), np.array([-.50, .34, 4.80]), .035, 10),
    ]
    # Longitudinal chassis rails and crossmembers peek beneath the skirt.
    for x in (-.62, .62):
        chassis_parts.append(make_box(x, .45, 0, .10, .16, 8.85))
    for z in (-3.6, -1.8, 0, 1.8, 3.6):
        chassis_parts.append(make_box(0, .47, z, 1.34, .11, .10))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(chassis_parts), mats["chassis"]), node_name="Detailed_Underbody_Chassis")

    flap_parts = []
    strip_parts = []
    for wname, center in wheel_centers.items():
        x = float(center[0]); z = float(center[2]) + .59
        flap_parts.append(make_chamfered_box(x, .285, z, .34, .43, .035, .012))
        strip_parts.append(make_box(x, .135, z - .021, .25, .035, .008))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(flap_parts), mats["black"]), node_name="Rubber_Mudflaps")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(strip_parts), mats["alu"]), node_name="Mudflap_Reflective_Strips")

    # Two articulated front wipers with separate pivot arms and rubber blades.
    # Their shallow diagonal pose breaks the flat windscreen rectangle without
    # hiding the driver or destination display.
    wiper_parts = []
    for x, phase in ((-.48, 0.0), (.43, 1.0)):
        base = np.array([x, 1.55, front_z - .082])
        elbow = np.array([x + .10 - .05 * phase, 1.94, front_z - .094])
        tip = np.array([x + .36 - .05 * phase, 2.15, front_z - .098])
        wiper_parts.append(make_cylinder_between(base, elbow, .014, 8))
        wiper_parts.append(make_cylinder_between(elbow, tip, .010, 8))
        wiper_parts.append(make_cylinder_between(tip + np.array([-.16, -.035, -.002]), tip + np.array([.16, .035, -.002]), .012, 8))
        pivot = trimesh.creation.icosphere(subdivisions=1, radius=.027)
        pivot.apply_translation(base)
        wiper_parts.append(pivot)
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(wiper_parts), mats["black"]), node_name="Front_Windshield_Wipers")


def _add_common_cc0_customization(scene: trimesh.Scene, meta: dict[str, object], theme: BusTheme, mats: dict[str, object]) -> None:
    side_x = float(meta["side_x"])
    front_z = float(meta["front_z"])
    rear_z = float(meta["rear_z"])
    roof_y = float(meta["roof_y"])

    # Paint-film vinyl skins carry the original procedural PBR artwork.  They
    # are zero-thickness decal sheets with true curved wheel-arch cutouts, not
    # rectangular replacement body shells, so the detailed CC0 tires/rims stay
    # visible and mechanically grounded.
    wheel_centers: dict[str, np.ndarray] = meta["wheel_centers"]  # type: ignore[assignment]
    arch_zs = sorted({float(c[2]) for c in wheel_centers.values()})
    for side, flip in ((-1.0, False), (1.0, True)):
        vinyl_x = max(side_x + .010, LANKA_SCAN_PAINT_SIDE_X - .002)
        skin = _livery_skin_with_arch_cutouts(side, vinyl_x, -4.81, 4.79, 1.68, arch_zs, mats["livery"], flip)
        scene.add_geometry(skin, node_name=f"Original_Livery_Vinyl_{'L' if side < 0 else 'R'}")

    # Manufactured sheet-metal break lines and lower-sill rivet heads.  These
    # are intentionally shallow, imperfectly spaced geometry rather than black
    # vector pinstripes: at road-level they catch highlights/shadows and stop
    # the large wrapped side panels reading as one flat decal sheet.  They stay
    # below the window band and clear of the Door_Front/Door_Rear sliding rig.
    seam_parts = []
    rivet_parts = []
    panel_breaks = (-4.48, -3.62, -2.48, -1.34, -.18, .98, 2.14, 3.30, 4.48)
    rng_seams = np.random.default_rng(theme.seed + 441)
    for side in (-1.0, 1.0):
        x_seam = side * (side_x + .014)
        for z in panel_breaks:
            # Skip the passenger-door apertures on the left side; their moving
            # compatibility panels already supply deep manufactured gaps.
            if side < 0 and ((-4.60 < z < -3.70) or (.52 < z < 1.44)):
                continue
            seam_parts.append(make_box(x_seam, 1.13, z + float(rng_seams.uniform(-.018, .018)), .010, .91, .012))
        rivet_zs = np.linspace(-4.58, 4.58, 25)
        for rz in rivet_zs:
            if any(abs(float(rz) - wz) < .72 for wz in arch_zs):
                continue
            if side < 0 and ((-4.60 < rz < -3.70) or (.52 < rz < 1.44)):
                continue
            rivet = trimesh.creation.cylinder(radius=.0105, height=.007, sections=10)
            rivet.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 1, 0]))
            rivet.apply_translation([side * (side_x + .018), .665 + float(rng_seams.uniform(-.006, .006)), float(rz)])
            rivet_parts.append(rivet)
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(seam_parts), mats["chassis"]), node_name="Body_Panel_Seams")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(rivet_parts), mats["alu"]), node_name="Lower_Panel_Rivets")

    # Deep shadowed wheel-well tubs: a half-cylindrical shroud wrapping the top
    # of each tire plus a dark upper-half inner closure panel.  The panel is
    # deliberately not a full disc: the lower half of the opening is occupied
    # by the actual detailed 0.50 m tire/rim assembly, so a full circular black
    # backing plate read as a pasted-on disc and protruded below the ground
    # plane in the Round-4 critic inspection.
    def well_tub(x_in: float, x_out: float, cz: float, radius: float = .565, hub_y: float = .50, seg: int = 16) -> trimesh.Trimesh:
        verts: list[list[float]] = []
        faces: list[list[int]] = []
        for x in (x_in, x_out):
            for k in range(seg + 1):
                a = math.pi * k / seg
                verts.append([x, hub_y + math.sin(a) * radius, cz + math.cos(a) * radius])
        for k in range(seg):
            a0, b0 = k, k + 1
            a1, b1 = k + seg + 1, k + 1 + seg + 1
            faces.append([a0, b0, b1]); faces.append([a0, b1, a1])
        return trimesh.Trimesh(np.array(verts), np.array(_double_sided_faces(faces)), process=False)

    def well_disc(x: float, cz: float, radius: float = .565, hub_y: float = .50, seg: int = 24) -> trimesh.Trimesh:
        """Upper-semicircular wheel-well closure aligned with the tub radius.

        Angles 0..pi keep every generated vertex at or above hub height.  The
        physical tire fills the lower half of the aperture, eliminating both
        the sub-ground geometry and the visually incorrect circular backing.
        """
        verts = [[x, hub_y, cz]]
        for k in range(seg + 1):
            a = math.pi * k / seg
            verts.append([x, hub_y + math.sin(a) * radius, cz + math.cos(a) * radius])
        faces = [[0, k, k + 1] for k in range(1, seg + 1)]
        return trimesh.Trimesh(np.array(verts), np.array(_double_sided_faces(faces)), process=False)

    tub_parts = []
    for wname, wc in wheel_centers.items():
        sign = -1.0 if float(wc[0]) < 0.0 else 1.0
        wz = float(wc[2])
        x_out = sign * (side_x - .015)
        x_in = x_out - sign * .46
        tub_parts.append(well_tub(x_in, x_out, wz))
        tub_parts.append(well_disc(x_in, wz))
    scene.add_geometry(_apply_object_noise_uv(trimesh.util.concatenate(tub_parts), mats["wheel_arch_rubber"], 1.55), node_name="Wheel_Well_Inner_Tubs")

    # Substantial rubber arch eyebrows precisely tracking the rig-contract
    # wheel positions and the vinyl arch cutout contour.
    arch_parts = []
    arch_r = .605
    for side in (-1.0, 1.0):
        x = side * (side_x + .008)
        for wz in arch_zs:
            pts = []
            for k in range(17):
                a = math.pi * k / 16
                pts.append(np.array([x, .50 + math.sin(a) * arch_r, wz + math.cos(a) * arch_r]))
            for p0, p1 in zip(pts[:-1], pts[1:]):
                arch_parts.append(make_cylinder_between(p0, p1, .042, 8))
    scene.add_geometry(_apply_object_noise_uv(trimesh.util.concatenate(arch_parts), mats["wheel_arch_rubber"], 2.2), node_name="Wheel_Arch_Rubber_Moldings")

    # Left/passenger-side compatibility door panels, kept slim and aligned to
    # the underlying detailed city-bus door apertures.
    for door_name, z0, z1 in (("Door_Front", -4.54, -3.76), ("Door_Rear", .58, 1.38)):
        zc, zl = (z0 + z1) * .5, z1 - z0
        # The hybrid scan/vinyl exterior is wider than the legacy donor glass
        # plane.  Round-11 puts the moving door leaf on that actual outer sheet
        # metal instead of burying it behind the wrap, while retaining the
        # unchanged Door_* node names and VehicleController translation vectors.
        door_plane_x = max(side_x + .050, LANKA_SCAN_PAINT_SIDE_X + .010)
        door = trimesh.util.concatenate([
            make_chamfered_box(-door_plane_x, 1.18, zc, .035, 1.15, zl, .018),
            make_box(-door_plane_x, 2.12, z0 + .035, .045, .86, .055),
            make_box(-door_plane_x, 2.12, z1 - .035, .045, .86, .055),
            make_box(-door_plane_x, 2.55, zc, .045, .045, zl),
        ])
        scene.add_geometry(apply_side_livery_uv(door, mats["livery"], flip_u=False), node_name=door_name)
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([
            make_box(-door_plane_x + .065, .49, zc, .17, .045, zl - .08),
            make_box(-door_plane_x + .205, .65, zc, .17, .045, zl - .08),
        ]), mats["floor"]), node_name=f"{door_name}_Steps")

        # Round-11 manufactured door hardware.  The grab rail, black edge seal,
        # latch plate and yellow step nosing are parented to the animated door
        # node so they travel with VehicleController's preserved sliding rig.
        x_outer = -door_plane_x - .052
        moving_hardware = trimesh.util.concatenate([
            make_cylinder_between(np.array([x_outer, .82, z1 - .17]), np.array([x_outer, 1.78, z1 - .17]), .014, 10),
            make_cylinder_between(np.array([x_outer, 1.72, z1 - .17]), np.array([x_outer, 1.72, z1 - .36]), .012, 8),
            make_box(x_outer + .006, 1.30, z1 - .075, .018, .18, .050),
        ])
        scene.add_geometry(apply_solid_mat(moving_hardware, mats["alu"]), node_name=f"{door_name}_Moving_Grab_Handle", parent_node_name=door_name)
        edge_seal = trimesh.util.concatenate([
            make_box(x_outer + .018, 1.73, z0 + .025, .018, 1.72, .038),
            make_box(x_outer + .018, 1.73, z1 - .025, .018, 1.72, .038),
        ])
        scene.add_geometry(_apply_object_noise_uv(edge_seal, mats["wheel_arch_rubber"], 2.5), node_name=f"{door_name}_Moving_Rubber_Edge_Seals", parent_node_name=door_name)
        step_nosing = make_box(x_outer, .695, zc, .030, .025, zl - .13)
        scene.add_geometry(apply_solid_mat(step_nosing, mats["amber"]), node_name=f"{door_name}_Yellow_Step_Nosing", parent_node_name=door_name)

    # LED destination board: a genuine raised housing plus texture-mapped
    # emissive face, positioned above the detailed CC0 windscreen.
    scene.add_geometry(apply_solid_mat(make_chamfered_box(0, 2.64, front_z - .015, 1.86, .31, .085, .035), mats["dash"]),
                       node_name="LED_Board_Housing")
    led_face = make_box(0, 2.64, front_z - .064, 1.73, .235, .012)
    scene.add_geometry(apply_front_back_uv(led_face, mats["led"], -.865, .865, 2.5225, 2.7575, True),
                       node_name="LED_Destination_Board")

    # Front/rear lights and independent left/right indicator compatibility
    # meshes.  These overlay the detailed base lamp buckets with crisp emissive
    # lenses that read clearly in the Godot GL Compatibility renderer.
    # Compatibility light nodes are retained for VehicleController/indicator
    # logic, but round-11 makes them small warm optical cores rather than broad
    # emissive rectangles pasted over the detailed lamp buckets.  Four cores match
    # the authentic quad round-headlamp layout; clear lens/reflector geometry is
    # added by _add_lanka_ashok_front_details below.
    lanka_face_z = min(float(front_z), -5.185)
    headlight_cores = []
    for side in (-1.0, 1.0):
        for xoff in (.59, .94):
            core = trimesh.creation.cylinder(radius=.037, height=.010, sections=20)
            core.apply_translation([side * xoff, .82, lanka_face_z - .073])
            headlight_cores.append(core)
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(headlight_cores), mats["headlight"]), node_name="Headlights")
    tail_cores = []
    for side in (-1.0, 1.0):
        for xoff in (.70, .94):
            lamp = trimesh.creation.cylinder(radius=.052, height=.012, sections=18)
            lamp.apply_translation([side * xoff, .94, rear_z + .060])
            tail_cores.append(lamp)
    high_stop = make_chamfered_box(0, 2.72, rear_z + .045, .38, .038, .020, .010)
    tail_cores.append(high_stop)
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(tail_cores), mats["tail"]), node_name="Rear_Taillights")

    # Rear sheet-metal structure: the donor coach rear is intrinsically smooth,
    # so add shallow manufactured engine-door seams, ventilation slots, a wiper,
    # bumper step and exhaust rather than leaving a blank flat white tail panel.
    rear_seams = [
        make_box(-.69, 1.39, rear_z + .052, .026, 1.30, .020),
        make_box(.69, 1.39, rear_z + .052, .026, 1.30, .020),
        make_box(0, .75, rear_z + .052, 1.39, .026, .020),
        make_box(0, 2.03, rear_z + .052, 1.39, .026, .020),
        # Lower bumper upper/lower break lines.
        make_box(0, .48, rear_z + .055, 1.92, .028, .022),
        make_box(0, .31, rear_z + .055, 1.78, .026, .020),
    ]
    # Asymmetric real engine ventilation grille slots, slightly imperfect like
    # pressed sheet metal rather than a symmetrical vector sticker.
    for vent_i in range(7):
        yy = .91 + float(vent_i) * .105
        rear_seams.append(make_box(.20 + .015 * math.sin(float(vent_i) * 1.7), yy, rear_z + .061, .78 - .025 * float(vent_i % 2), .027, .018))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(rear_seams), mats["chassis"]), node_name="Rear_Engine_Panel_Seams")
    # Dark interior/recess backing behind the rear glazing.  Without this the
    # low-roughness glass can reflect the pale dusk sky as one blank sheet in
    # GL Compatibility; layered seat/headrest silhouettes preserve depth instead.
    rear_glass_backing = trimesh.util.concatenate([
        make_chamfered_box(0, 2.02, rear_z - .090, 1.42, .91, .035, .025),
        make_box(0, 2.02, rear_z - .058, .030, .88, .025),
    ])
    scene.add_geometry(apply_solid_mat(rear_glass_backing, mats["dash"]), node_name="Rear_Glass_Dark_Interior_Backing")
    rear_headrests = []
    for hx in (-.43, 0.0, .43):
        rear_headrests.append(make_chamfered_box(hx, 1.76, rear_z - .040, .25, .25, .055, .035))
        rear_headrests.append(make_box(hx, 1.52, rear_z - .050, .055, .26, .035))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(rear_headrests), mats["black"]), node_name="Rear_Interior_Seat_Silhouettes")
    # Smoked exterior rear-glazing layer.  It remains transparent enough for the
    # dark seat silhouettes/centre divider to read, but prevents the broad rear
    # window becoming a blank pale reflection sheet under golden-hour sun.
    rear_smoke = make_chamfered_box(0, 2.02, rear_z + .047, 1.34, .86, .018, .035)
    scene.add_geometry(apply_solid_mat(rear_smoke, mats["rear_glass"]), node_name="Rear_Smoked_Glass")
    rear_wiper = trimesh.util.concatenate([
        make_cylinder_between(np.array([-.42, 2.02, rear_z + .074]), np.array([.18, 2.39, rear_z + .074]), .017, 8),
        make_cylinder_between(np.array([.18, 2.39, rear_z + .074]), np.array([.40, 2.46, rear_z + .074]), .011, 8),
    ])
    scene.add_geometry(apply_solid_mat(rear_wiper, mats["black"]), node_name="Rear_Window_Wiper")
    exhaust = make_cylinder_between(np.array([.66, .34, rear_z + .02]), np.array([.66, .34, rear_z + .35]), .045, 14)
    scene.add_geometry(apply_solid_mat(exhaust, mats["chassis"]), node_name="Rear_Exhaust_Pipe")
    ind_l = trimesh.util.concatenate([
        make_chamfered_box(-.98, .91, front_z - .025, .13, .15, .055, .015),
        make_chamfered_box(-.91, 1.10, rear_z + .02, .15, .13, .045, .015),
        make_chamfered_box(-side_x - .012, 1.44, -2.85, .035, .10, .23, .01),
    ])
    ind_r = trimesh.util.concatenate([
        make_chamfered_box(.98, .91, front_z - .025, .13, .15, .055, .015),
        make_chamfered_box(.91, 1.10, rear_z + .02, .15, .13, .045, .015),
        make_chamfered_box(side_x + .012, 1.44, -2.85, .035, .10, .23, .01),
    ])
    scene.add_geometry(apply_solid_mat(ind_l, mats["amber"]), node_name="Indicator_Left")
    scene.add_geometry(apply_solid_mat(ind_r, mats["amber"]), node_name="Indicator_Right")
    scene.add_geometry(apply_solid_mat(make_chamfered_box(-side_x - .014, 1.42, 1.55, .032, .09, .19, .01), mats["amber"]), node_name="Indicator_L")
    scene.add_geometry(apply_solid_mat(make_chamfered_box(side_x + .014, 1.42, 1.55, .032, .09, .19, .01), mats["amber"]), node_name="Indicator_R")

    # Original license plates on both ends.
    pf = make_box(0, .53, front_z - .066, .54, .13, .012)
    scene.add_geometry(apply_front_back_uv(pf, mats["plate_f"], -.27, .27, .465, .595, True), node_name="License_Plate_Front")
    pr = make_box(0, .76, rear_z + .055, .58, .145, .012)
    scene.add_geometry(apply_front_back_uv(pr, mats["plate_r"], -.29, .29, .6875, .8325, False), node_name="License_Plate_Rear")

    # RHD dashboard, texture-mapped illuminated gauge cluster and steering
    # wheel.  The CC0 interior seats/poles remain visible underneath.
    dash_parts = [
        make_chamfered_box(.62, 1.19, front_z + .48, .72, .32, .38, .040),
        make_chamfered_box(.70, 1.63, front_z + .53, .70, .16, .34, .025),
        make_chamfered_box(-.48, 1.15, front_z + .52, .52, .26, .30, .035),
        make_cylinder_between(np.array([.72, 1.12, front_z + .54]), np.array([.72, 1.57, front_z + .77]), .045, 12),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(dash_parts), mats["dash"]), node_name="RHD_Dashboard")
    gauge = make_box(0, 0, 0, .52, .22, .015)
    gauge = apply_front_back_uv(gauge, mats["gauges"], -.26, .26, -.11, .11, False)
    gauge_xf = trimesh.transformations.translation_matrix([.72, 1.58, front_z + .70]) @ trimesh.transformations.rotation_matrix(math.radians(-20), [1, 0, 0])
    scene.add_geometry(gauge, node_name="Dashboard_Gauge_Cluster", transform=gauge_xf)
    ring = trimesh.creation.torus(major_radius=.215, minor_radius=.020, major_sections=36, minor_sections=10)
    hub = trimesh.creation.cylinder(radius=.060, height=.050, sections=20)
    spokes = [make_cylinder_between(np.array([0, 0, 0]), np.array([.205 * math.cos(math.radians(a)), .205 * math.sin(math.radians(a)), 0]), .014, 8) for a in (270, 195, 345)]
    sw = trimesh.util.concatenate([ring, hub] + spokes)
    sw_xf = trimesh.transformations.translation_matrix([.72, 1.57, front_z + .80]) @ trimesh.transformations.rotation_matrix(math.radians(-32), [1, 0, 0])
    scene.add_geometry(apply_solid_mat(sw, mats["black"]), node_name="SteeringWheel", transform=sw_xf)

    # Cabin light tubes are deliberately omitted on the white/blue and red
    # service buses: once the rejected scan luggage rack is removed, tubes at
    # ceiling height read from outside as floating roof-rack rails.  The
    # decorated private bus may keep slim interior LED tubes, but they sit just
    # above the window heads so they read through glass rather than on the roof.
    if theme.key == "emerald_express_bus":
        neon_a = trimesh.util.concatenate([
            make_cylinder_between(np.array([-.72, 2.43, -4.35]), np.array([-.72, 2.43, 4.45]), .012, 8),
            make_cylinder_between(np.array([.72, 2.43, -4.35]), np.array([.72, 2.43, 4.45]), .012, 8),
        ])
        neon_b = trimesh.util.concatenate([
            make_cylinder_between(np.array([-.34, 2.45, -4.25]), np.array([-.34, 2.45, 4.35]), .010, 8),
            make_cylinder_between(np.array([.34, 2.45, -4.25]), np.array([.34, 2.45, 4.35]), .010, 8),
        ])
        scene.add_geometry(apply_solid_mat(neon_a, mats["neon"]), node_name="Neon_Strip_Primary")
        scene.add_geometry(apply_solid_mat(neon_b, mats["neon2"]), node_name="Neon_Strip_Secondary")

    # No roof luggage rack: the user-requested Lanka Ashok/Viking service buses
    # have a clean non-AC roof with small vents and rain gutters, not the tourist/
    # state-luggage scaffolding retained in earlier rounds.  The round-5 crowned
    # roof cap, low vent hatches and front destination pod supply the correct roof
    # detail without cluttering the silhouette.

    # Round-3 mechanical/interior depth additions.  Wheel hardware is parented
    # beneath the preserved Wheel_* pivots; occupants and chassis details are
    # static visual geometry and do not intersect the sliding door volumes.
    _add_detailed_wheel_hardware(scene, meta, mats)
    _add_interior_occupants(scene, meta, theme, mats)
    _add_underbody_and_weather_details(scene, meta, mats)

    # Round-4 realism pass: layered lamp optics, manufactured window frames,
    # rain gutters, coach mirrors, roof marker lamps and pressed panel ribs.
    _add_round4_realism_pass(scene, meta, theme, mats)

    # Round-5 realism pass: crowned/rolled roof cap, blackened window pillars
    # narrowing the glass cage, deep-glazing reveals and roof equipment.
    _add_round5_realism_pass(scene, meta, theme, mats)


def _lens_dome(radius: float, depth: float, sections: int = 20) -> trimesh.Trimesh:
    """Flattened convex lamp lens dome, axis along +Z, rear rim at z=0."""
    dome = trimesh.creation.icosphere(subdivisions=2, radius=radius)
    # Keep only the front hemisphere so the lens seats into its bucket.
    keep = dome.vertices[:, 2] > -radius * 0.05
    faces_keep = [f for f in dome.faces if all(bool(keep[int(i)]) for i in f)]
    dome = trimesh.Trimesh(dome.vertices, np.array(faces_keep), process=False)
    dome.vertices[:, 2] *= depth / radius
    return dome


def _round_lamp_cluster(cx: float, cy: float, cz: float, forward: bool,
                        mats: dict[str, object], main_radius: float = .115) -> list[tuple[trimesh.Trimesh, object]]:
    """One physically layered round lamp module: recessed black bucket, chrome
    reflector ring, convex clear lens, plus a smaller amber/red satellite lamp.

    Real Sri Lankan bus lamps are multi-element optical assemblies rather than
    glowing chamfered boxes; the lens/reflector layering catches dusk highlights
    even though GL Compatibility has no true reflections.
    """
    zsign = -1.0 if forward else 1.0
    out: list[tuple[trimesh.Trimesh, object]] = []
    # Deep cylindrical bucket with a slightly proud black bezel ring.
    bucket = trimesh.creation.cylinder(radius=main_radius * 1.13, height=.045, sections=24)
    bucket.apply_translation([cx, cy, cz + zsign * .012])
    bezel = trimesh.creation.torus(major_radius=main_radius * 1.08, minor_radius=.012, major_sections=28, minor_sections=8)
    bezel.apply_translation([cx, cy, cz + zsign * .036])
    out.append((trimesh.util.concatenate([bucket, bezel]), mats["black"]))
    # Concave-look reflector disc (bright machined, inset) behind the lens.
    refl = trimesh.creation.cylinder(radius=main_radius * .94, height=.012, sections=24)
    refl.apply_translation([cx, cy, cz + zsign * .030])
    out.append((refl, mats["chrome"]))
    # Convex lens dome with fluted Fresnel-style concentric rings.
    lens = _lens_dome(main_radius * .97, .030)
    # _lens_dome bulges toward +Z.  Front lamps face the project forward -Z,
    # so the front version must be flipped; rear lamps already face +Z.  Round-10
    # had this backwards, leaving the front optics visually flush/pasted-on.
    if forward:
        lens.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [0, 1, 0]))
    lens.apply_translation([cx, cy, cz + zsign * .030])
    rings = []
    for rr in (0.32, 0.58, 0.82):
        ring = trimesh.creation.torus(major_radius=main_radius * rr, minor_radius=.0045, major_sections=24, minor_sections=6)
        ring.apply_translation([cx, cy, cz + zsign * (.030 + math.sqrt(max(0.0, (main_radius * .97) ** 2 - (main_radius * rr) ** 2)) * .030 / (main_radius * .97) + .004)])
        rings.append(ring)
    out.append((trimesh.util.concatenate([lens] + rings), mats["lens_clear"]))
    # Small satellite lamp below/inboard: amber indicator at front, red at rear.
    sat_col = mats["amber"] if forward else mats["tail"]
    sx = cx + (-math.copysign(main_radius * 1.28, cx))
    sy = cy - main_radius * .62
    s_bucket = trimesh.creation.cylinder(radius=main_radius * .58, height=.035, sections=18)
    s_bucket.apply_translation([sx, sy, cz + zsign * .010])
    out.append((s_bucket, mats["black"]))
    s_lens = _lens_dome(main_radius * .52, .022)
    if forward:
        s_lens.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [0, 1, 0]))
    s_lens.apply_translation([sx, sy, cz + zsign * .026])
    out.append((s_lens, sat_col))
    return out


def _add_round4_realism_pass(scene: trimesh.Scene, meta: dict[str, object], theme: BusTheme, mats: dict[str, object]) -> None:
    """Additive manufactured-detail pass addressing the round-3 critic findings:
    toy-like lamp modules, broad flat glass sheets, sharp undamaged panels and
    missing panel-curvature/window-frame depth cues.  All geometry is original
    procedural work and none of it touches the Wheel_*/Door_* rig nodes.
    """
    side_x = float(meta["side_x"])
    front_z = float(meta["front_z"])
    rear_z = float(meta["rear_z"])
    roof_y = float(meta["roof_y"])

    # Additional pass-only materials.  The clear lens uses a faint warm smoke
    # tint with very low roughness so reflector rings stay visible through it.
    mats.setdefault("lens_clear", make_pbr_mat("LampLensClear", rgba=(208, 214, 218, 66), metallic=0.06, roughness=0.05, alpha_mode="BLEND", double_sided=True))
    mats.setdefault("mirror_glass", make_pbr_mat("MirrorGlass", rgba=(172, 186, 196, 255), metallic=0.85, roughness=0.12))
    mats.setdefault("gasket", make_pbr_mat("WindowRubberGasket", rgba=(14, 15, 18, 255), metallic=0.02, roughness=0.92))

    def add(mesh: trimesh.Trimesh, mat: object, name: str) -> None:
        scene.add_geometry(apply_solid_mat(mesh, mat), node_name=name)

    # --- Layered optical lamp assemblies at all four corners -----------------
    lamp_parts: list[tuple[trimesh.Trimesh, object]] = []
    # The authentic Lanka front pass builds four correctly recessed round headlamps
    # at the reference positions.  Do not also place the older generic curved-coach
    # front clusters underneath that fascia: at some angles they protruded through
    # it and read as duplicated pasted-on lamps.  Rear optical detail is retained.
    for sx in (-.82, .82):
        lamp_parts += _round_lamp_cluster(sx, .95, rear_z + .052, False, mats, main_radius=.095)
    merged: dict[int, list[trimesh.Trimesh]] = {}
    mat_order: list[object] = []
    for mesh, mat in lamp_parts:
        key = id(mat)
        if key not in merged:
            merged[key] = []
            mat_order.append(mat)
        merged[key].append(mesh)
    for idx, mat in enumerate(mat_order):
        add(trimesh.util.concatenate(merged[id(mat)]), mat, f"Round4_Lamp_Optics_{idx}")

    # --- Side window rubber gaskets, mullions and stainless outer lip --------
    # Window apertures follow the interior curtain/spacing rhythm; each frame
    # is a shallow rectangular tube ring with real depth relief, breaking the
    # single flat glass sheet into manufactured glazed units.
    window_spans = [(-3.62, -2.72), (-2.42, -1.52), (-1.22, -.32), (.02, .92), (1.55, 2.48), (2.82, 4.34)]
    wy0, wy1 = 1.56, 2.44
    gaskets = []
    lips = []
    for side in (-1.0, 1.0):
        xg = side * (side_x + .012)
        xl = side * (side_x + .020)
        for z0, z1 in window_spans:
            corners = [(z0, wy0), (z1, wy0), (z1, wy1), (z0, wy1)]
            for (za, ya), (zb, yb) in zip(corners, corners[1:] + corners[:1]):
                gaskets.append(make_cylinder_between(np.array([xg, ya, za]), np.array([xg, yb, zb]), .017, 6))
                lips.append(make_cylinder_between(np.array([xl, ya, za]), np.array([xl, yb, zb]), .0065, 6))
            # Central mullion divides wide windows into two sliding sashes.
            zmid = (z0 + z1) * .5
            gaskets.append(make_cylinder_between(np.array([xg, wy0, zmid]), np.array([xg, wy1, zmid]), .014, 6))
    add(trimesh.util.concatenate(gaskets), mats["gasket"], "Window_Rubber_Gaskets_And_Mullions")
    add(trimesh.util.concatenate(lips), mats["chrome"], "Window_Stainless_Lip_Trim")

    # --- Rain gutter rails above the window band ------------------------------
    gutters = []
    for side in (-1.0, 1.0):
        xg = side * (side_x + .010)
        pts = [np.array([xg, wy1 + .045, -4.42]), np.array([xg, wy1 + .055, -2.0]),
               np.array([xg, wy1 + .055, 1.0]), np.array([xg, wy1 + .045, 4.42])]
        gutters.append(tube_polyline(pts, .011, 8))
    add(trimesh.util.concatenate(gutters), mats["alu"], "Rain_Gutter_Rails")

    # --- Pressed sheet-metal swage ribs along the lower panels ---------------
    # Shallow convex horizontal pressings catch long dusk highlights and give
    # the slab lower panels manufactured curvature cues.  They pause at the
    # wheel-arch and door zones so the rig remains visually clean.
    wheel_centers: dict[str, np.ndarray] = meta["wheel_centers"]  # type: ignore[assignment]
    arch_zs = sorted({float(c[2]) for c in wheel_centers.values()})
    ribs = []
    rib_segments = [(-4.55, 4.55)]
    for side in (-1.0, 1.0):
        xr = side * (side_x + .013)
        for yrib in (.52, .66):
            z0, z1 = rib_segments[0]
            # Split the run around wheel arches and door apertures.
            cuts = sorted(set([z0, z1]
                              + [wz - .68 for wz in arch_zs] + [wz + .68 for wz in arch_zs]
                              + [-4.62, -3.68, .50, 1.46]))
            for a, b in zip(cuts[:-1], cuts[1:]):
                if b - a < .25:
                    continue
                amid = (a + b) * .5
                if any(abs(amid - wz) < .68 for wz in arch_zs):
                    continue
                if side < 0 and ((-4.62 < amid < -3.68) or (.50 < amid < 1.46)):
                    continue
                ribs.append(make_cylinder_between(np.array([xr, yrib, a + .03]), np.array([xr, yrib, b - .03]), .0095, 6))
    if ribs:
        add(trimesh.util.concatenate(ribs), mats["alu"], "Pressed_Panel_Swage_Ribs")

    # --- Coach mirrors on articulated arms ------------------------------------
    # Large vertically-split commercial vehicle mirrors mounted ahead of the
    # A-pillars; the right side carries the driver.  Arms are steel tube, heads
    # are chamfered housings with real mirror-glass faces angled toward the cab.
    for side in (-1.0, 1.0):
        xa = side * (side_x + .02)
        arm = tube_polyline([
            np.array([xa, 2.30, front_z + .55]),
            np.array([side * (side_x + .30), 2.42, front_z + .28]),
            np.array([side * (side_x + .38), 2.28, front_z + .16]),
        ], .016, 8)
        add(arm, mats["chassis"], f"Mirror_Arm_{'L' if side < 0 else 'R'}")
        # Round-12 correctness fix: commercial-bus mirror glass faces rearward
        # toward the driver (+Z), not sideways along ±X.  The earlier deep
        # sideways housing read as a large opaque tan slab in front three-quarter
        # evidence.  A shallow vertical black pod with a rear-facing split glass
        # inset preserves the large truck/mirror silhouette while revealing the
        # correct manufactured orientation.
        head = make_chamfered_box(0, 0, 0, .205, .46, .070, .022)
        head.apply_transform(trimesh.transformations.rotation_matrix(math.radians(6 * -side), [0, 1, 0]))
        head.apply_translation([side * (side_x + .385), 2.06, front_z + .17])
        add(head, mats["black"], f"Mirror_Housing_{'L' if side < 0 else 'R'}")
        face = make_box(0, 0, 0, .165, .385, .012)
        face.apply_transform(trimesh.transformations.rotation_matrix(math.radians(6 * -side), [0, 1, 0]))
        face.apply_translation([side * (side_x + .385), 2.06, front_z + .213])
        add(face, mats["mirror_glass"], f"Mirror_Glass_{'L' if side < 0 else 'R'}")
        split = make_box(0, 0, 0, .010, .37, .006)
        split.apply_transform(trimesh.transformations.rotation_matrix(math.radians(6 * -side), [0, 1, 0]))
        split.apply_translation([side * (side_x + .385), 2.06, front_z + .222])
        add(split, mats["black"], f"Mirror_Split_Bar_{'L' if side < 0 else 'R'}")

    # --- Roof-edge marker lamps and twin air horns -----------------------------
    markers_front = []
    markers_rear = []
    for mx in (-.80, -.40, 0.0, .40, .80):
        dome_f = _lens_dome(.032, .020, 12)
        dome_f.apply_translation([mx, roof_y + .035, front_z + .10])
        markers_front.append(dome_f)
        dome_r = _lens_dome(.030, .018, 12)
        dome_r.apply_translation([mx, roof_y + .035, rear_z - .10])
        markers_rear.append(dome_r)
    add(trimesh.util.concatenate(markers_front), mats["amber"], "Roof_Marker_Lamps_Front")
    add(trimesh.util.concatenate(markers_rear), mats["tail"], "Roof_Marker_Lamps_Rear")
    if theme.key == "emerald_express_bus":
        # Twin roof air horns are a recognizable decorated private-bus accessory.
        # They are intentionally omitted from the cleaner white/blue Lanka service
        # bus and red SLTB-style bus, whose reference silhouettes have simple roofs.
        horns = []
        for hx in (-.30, .30):
            cone = trimesh.creation.cone(radius=.052, height=.42, sections=16)
            # trimesh cone axes run along Z with the apex toward +Z.  Real roof
            # air horns are near-horizontal trumpets aimed forward over the windshield.
            cone.apply_transform(trimesh.transformations.rotation_matrix(math.pi + math.radians(4.0), [0, 1, 0]))
            cone.apply_translation([hx, roof_y + .085, front_z + .42])
            horns.append(cone)
            horns.append(make_cylinder_between(np.array([hx, roof_y + .02, front_z + .60]), np.array([hx, roof_y + .085, front_z + .58]), .028, 10))
        add(trimesh.util.concatenate(horns), mats["chrome"], "Roof_Air_Horns")

    # --- Front windshield wipers (paired, parked) ------------------------------
    # Round-3 added a rear wiper; real Sri Lankan coaches carry prominent paired
    # front wipers whose arms/blades break up the broad windshield sheet.
    wipers = []
    for wx, direction in ((-.52, 1.0), (.52, -1.0)):
        base = np.array([wx, 1.30, front_z - .045])
        elbow = np.array([wx + direction * .30, 1.62, front_z - .052])
        tip = np.array([wx + direction * .52, 1.86, front_z - .058])
        wipers.append(make_cylinder_between(base, elbow, .013, 8))
        wipers.append(make_cylinder_between(elbow, tip, .0075, 6))
        blade = make_cylinder_between(tip, np.array([tip[0] + direction * .30, tip[1] + .10, tip[2]]), .009, 6)
        wipers.append(blade)
    add(trimesh.util.concatenate(wipers), mats["black"], "Front_Windshield_Wipers")

    # --- Fuel filler flap, grille mesh and number-plate lamp detail ------------
    filler = trimesh.creation.cylinder(radius=.085, height=.012, sections=20)
    filler.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [0, 1, 0]))
    filler.apply_translation([side_x + .014, 1.02, 3.62])
    add(filler, mats["alu"], "Fuel_Filler_Flap")
    # Fine dark grille mesh texture substitute: a lattice of thin bars recessed
    # into the lower front fascia rather than a flat painted rectangle.
    grille = []
    gz = front_z - .048
    for gy in np.linspace(.42, .72, 6):
        grille.append(make_cylinder_between(np.array([-.42, gy, gz]), np.array([.42, gy, gz]), .006, 5))
    for gx in np.linspace(-.40, .40, 9):
        grille.append(make_cylinder_between(np.array([gx, .40, gz]), np.array([gx, .74, gz]), .005, 5))
    add(trimesh.util.concatenate(grille), mats["chassis"], "Front_Grille_Mesh_Lattice")


def _crowned_roof_shell(x_half: float, z0: float, z1: float, roof_y: float,
                        crown: float = .115, edge_drop: float = .115, nx: int = 18, nz: int = 10) -> trimesh.Trimesh:
    """Curved roof-cap shell: parabolic crown across X, rolled-down side edges.

    The CC0 donor bus has a perfectly flat slab roof meeting the sidewalls at a
    sharp 90-degree arris, which is a large part of the "toy bus" read.  Real
    Ashok Leyland/Lanka Ashok coach bodies have a visibly crowned roof rolling
    into rounded cant rails.  This shell drapes over the flat donor roof: the
    cross-section peaks at the centerline and curves down past the roof/side
    corner so the silhouette edge is a soft roll instead of a hard line.  Both
    face windings are emitted so the thin shell is visible from every angle.
    """
    xs = np.linspace(-x_half, x_half, nx)
    zs = np.linspace(z0, z1, nz)
    verts: list[list[float]] = []
    for z in zs:
        for x in xs:
            t = x / x_half
            y = roof_y + .018 + crown * (1.0 - t * t)
            # Rolled edge: outside |t|>0.86 the profile turns downward around
            # the roof-to-side corner, hiding the sharp donor arris entirely.
            edge = max(0.0, (abs(t) - .86) / .14)
            y -= edge_drop * edge * edge
            verts.append([x, y, z])
    faces: list[list[int]] = []
    for zi in range(nz - 1):
        for xi in range(nx - 1):
            a = zi * nx + xi
            b = a + 1
            c = a + nx
            d = c + 1
            faces.append([a, c, d])
            faces.append([a, d, b])
    # Do not append reversed copies sharing these vertices: opposite winding
    # cancels the averaged roof normals and makes the crown read as a floating
    # dark ribbon.  The exported material is double-sided instead.
    return trimesh.Trimesh(vertices=np.array(verts, dtype=np.float64), faces=np.array(faces, dtype=np.int64), process=False)


def _add_round5_realism_pass(scene: trimesh.Scene, meta: dict[str, object], theme: BusTheme, mats: dict[str, object]) -> None:
    """Round-5 sculptural pass against the remaining slab/glass-cage read.

    The round-4 critic still read the hero buses as flat-sided boxes with a
    uniform transparent glass cage.  This pass attacks the silhouette itself:
    a crowned/rolled roof cap replaces the slab roofline, blackened pillar
    covers narrow the window band into separate tinted sashes, roof equipment
    (AC pods, hatches, marker rail) breaks the roof plane, and all of it stays
    clear of the Wheel_*/Door_* rig nodes.
    """
    side_x = float(meta["side_x"])
    front_z = float(meta["front_z"])
    rear_z = float(meta["rear_z"])
    roof_y = float(meta["roof_y"])

    mats.setdefault("ac_casing", make_pbr_mat("RoofUnitCasing", rgba=(216, 220, 222, 255), metallic=0.04, roughness=0.52))
    mats.setdefault("ac_vent", make_pbr_mat("RoofUnitVentGrille", rgba=(58, 62, 66, 255), metallic=0.30, roughness=0.66))
    mats.setdefault("pillar_black", make_pbr_mat("BlackenedWindowPillar", rgba=(16, 18, 21, 255), metallic=0.10, roughness=0.55))

    def add(mesh: trimesh.Trimesh, mat: object, name: str) -> None:
        scene.add_geometry(apply_solid_mat(mesh, mat), node_name=name)

    # --- Crowned roof cap with rolled side edges ------------------------------
    # Lift the clean replacement crown slightly now that the donor's modern AC
    # pods, fantasy rails/fins and scan luggage rack are omitted.  The centerline
    # returns to the intended 3.15 m service-bus envelope while the rolled edges
    # still meet the upright sidewalls.
    cap_roof_y = roof_y + .09
    cap_x_half = max(side_x + .055, LANKA_SCAN_PAINT_SIDE_X + .001)
    cap = _crowned_roof_shell(cap_x_half, front_z + .10, rear_z - .12, cap_roof_y, edge_drop=.270)
    add(cap, mats["roof"], "Round5_Crowned_Roof_Cap")

    # No separate brow/hairline tubes.  They were intended as rolled front/rear
    # edges, but at road level they projected beyond the crown and read exactly
    # like the floating white roof-rack rails the user rejected.  The crowned
    # shell above already has rolled side edges, so the clean Lanka service-bus
    # silhouette is better served by omitting these tubes entirely.

    # --- Roof equipment: only small non-AC service hatches -------------------
    # Large modern twin air-conditioning pods were appropriate for the rejected
    # curved coaches but are wrong for the user-requested Lanka Ashok/Viking/
    # Lynx service buses.  Keep the roof intentionally clean, with only two low
    # factory-style ventilation/emergency hatches breaking the crown.
    crown_at = lambda x: cap_roof_y + .018 + .115 * (1.0 - (x / cap_x_half) ** 2)  # noqa: E731
    pods = []
    vents = []
    for zc in (-.15, 3.05):
        py = crown_at(0.0)
        pods.append(make_chamfered_box(0.0, py + .026, zc, .56, .052, .52, .024))
    add(trimesh.util.concatenate(pods), mats["ac_casing"], "Lanka_Low_Roof_Vent_Hatches")

    # --- Blackened pillar covers: narrow the glass cage into tinted sashes ----
    # The donor glazing is one continuous floor-to-roof band; real coach bodies
    # have substantial body-colour/blackened pillars between sliding sashes.
    # These shallow charcoal covers sit just proud of the glass plane at every
    # window-span boundary, visually narrowing each glazed unit and giving the
    # reflection band a manufactured rhythm instead of a uniform glass cage.
    window_spans = [(-3.62, -2.72), (-2.42, -1.52), (-1.22, -.32), (.02, .92), (1.55, 2.48), (2.82, 4.34)]
    wy0, wy1 = 1.54, 2.46
    boundaries: set[float] = set()
    for z0, z1 in window_spans:
        boundaries.add(round(z0, 3))
        boundaries.add(round(z1, 3))
    pillars = []
    for side in (-1.0, 1.0):
        xp = side * (side_x + .016)
        for zb in sorted(boundaries):
            # The left-side door apertures already have deep manufactured gaps;
            # keep their moving panels unobstructed.
            if side < 0 and ((-4.62 < zb < -3.66) or (.48 < zb < 1.48)):
                continue
            w = .085 if zb not in (-3.62, 4.34) else .12
            pillars.append(make_box(xp, (wy0 + wy1) * .5, zb, .014, wy1 - wy0, w))
    # Continuous blacked-out band below the sill line ties the pillars together
    # and seats the glass visually deeper into the body.
    for side in (-1.0, 1.0):
        xp = side * (side_x + .014)
        pillars.append(make_box(xp, wy0 - .035, -.10, .012, .09, 8.9))
    add(trimesh.util.concatenate(pillars), mats["pillar_black"], "Blackened_Window_Pillars")

    # --- Deep-glazing shadow reveal -------------------------------------------
    # A thin dark recess ring inside the top of the window aperture fakes the
    # 40-60 mm real glazing setback: the glass reads as seated inside the body
    # shell rather than coplanar with the outer skin.
    reveals = []
    for side in (-1.0, 1.0):
        xr = side * (side_x + .008)
        for z0, z1 in window_spans:
            reveals.append(make_box(xr, wy1 + .012, (z0 + z1) * .5, .010, .05, (z1 - z0) - .04))
    add(trimesh.util.concatenate(reveals), mats["black"], "Window_Top_Shadow_Reveals")


def _make_front_wordmark_material(theme: BusTheme) -> object:
    """Create an original procedural fascia wordmark texture in memory.

    This is lettering generated at build time with permissively licensed fonts;
    no pixels or artwork are extracted from the user's reference photographs.
    """
    w, h = 1024, 128
    if theme.key == "silver_arrow_bus":
        bg, fg = (226, 232, 235), (18, 35, 48)
    elif theme.key == "crimson_royal_bus":
        bg, fg = (238, 224, 176), (92, 8, 12)
    else:
        bg, fg = (250, 188, 32), (28, 12, 34)
    img = Image.new("RGB", (w, h), bg)
    draw = ImageDraw.Draw(img)
    draw.rectangle([4, 4, w - 4, h - 4], outline=(22, 24, 28), width=8)
    draw_centered_text(draw, w // 2, h // 2, "LANKA ASHOK LEYLAND", load_font(FONT_SANS_BOLD, 64), fg, 2, tuple(max(0, c // 3) for c in fg))
    # Small original trilingual service mark, distinct from any manufacturer logo.
    # Use the correct script-specific permissively licensed Noto fonts rather
    # than relying on fallback/tofu for the Tamil portion.
    f_indic_small = load_font(FONT_INDIC_BOLD, 22)
    f_tamil_small = load_font(FONT_TAMIL_BOLD, 22)
    f_latin_small = load_font(FONT_SANS_BOLD, 20)
    draw_centered_text(draw, w // 2 - 215, h - 24, "ලංකා", f_indic_small, fg)
    draw_centered_text(draw, w // 2, h - 24, "இலங்கை", f_tamil_small, fg)
    draw_centered_text(draw, w // 2 + 215, h - 24, "SRI LANKA", f_latin_small, fg)
    draw_centered_text(draw, w // 2 - 108, h - 24, "•", f_latin_small, fg)
    draw_centered_text(draw, w // 2 + 108, h - 24, "•", f_latin_small, fg)
    return make_pbr_mat(f"LankaAshokWordmark_{theme.key}", image=img, metallic=.08, roughness=.42)


def _add_lanka_ashok_front_details(scene: trimesh.Scene, theme: BusTheme, mats: dict[str, object]) -> None:
    """Overlay definitive upright Lanka Ashok/Viking front-end cues.

    The CC0 state-transport shell supplies a useful upright base, but its lamps,
    grille and signage are too soft/simplified after scan normalization.  These
    original procedural parts make the user-requested design language legible at
    gameplay distance: near-vertical split glazing, strong centre pillar, black
    horizontal-slat grille, quad round headlamps, orange indicators, circular
    emblem, broad valance/bumper and a high destination pod.  Everything is
    static visual geometry outside the preserved wheel/door rig nodes.
    """
    front_z = -5.205
    dark_metal = make_pbr_mat("LankaAshokDarkGrilleMetal", rgba=(22, 25, 28, 255), metallic=.42, roughness=.46)
    slat_metal = make_pbr_mat("LankaAshokGrilleSlatEdges", rgba=(58, 64, 68, 255), metallic=.52, roughness=.34)
    lens_black = make_pbr_mat("LankaAshokLampBucket", rgba=(8, 10, 12, 255), metallic=.20, roughness=.58)

    # Replace the visually dominant curved donor fascia with a shallow but truly
    # upright sheet-metal front.  This is the key Lanka Ashok/Viking silhouette
    # correction: nearly vertical lower fascia, squared windscreen cheeks and a
    # straight brow/header rather than a curved coach nose.  The shallow depth
    # preserves all underlying crash/physics proportions while visually hiding
    # only the wrong exterior surface.
    if theme.key == "silver_arrow_bus":
        fascia_color = (198, 208, 214)
    elif theme.key == "crimson_royal_bus":
        fascia_color = (132, 16, 22)
    else:
        fascia_color = (18, 122, 70)
    fascia_mat = _textured_service_paint_mat("LankaUprightFrontPaint", fascia_color, theme, metallic_scale=.65, roughness_add=.08, lower_grime=True)
    fascia_parts = [
        make_chamfered_box(0.0, .985, front_z + .055, 2.24, 1.07, .072, .035),
        make_chamfered_box(-1.075, 1.965, front_z + .055, .19, 1.02, .072, .025),
        make_chamfered_box(1.075, 1.965, front_z + .055, .19, 1.02, .072, .025),
        make_chamfered_box(0.0, 2.505, front_z + .052, 2.22, .17, .078, .025),
    ]
    # Pressed horizontal swage lines and small fasteners keep the broad upright
    # panel from reading as a clean untextured box at road level.
    for sy in (.59, 1.39):
        fascia_parts.append(make_box(0.0, sy, front_z - .004, 2.02, .018, .018))
    for sx in (-.98, -.49, .49, .98):
        for sy in (.52, 1.43):
            rivet = trimesh.creation.icosphere(radius=.012, subdivisions=1)
            rivet.apply_translation([sx, sy, front_z - .020])
            fascia_parts.append(rivet)
    fascia_mesh = trimesh.util.concatenate(fascia_parts)
    scene.add_geometry(_apply_planar_uv(fascia_mesh, fascia_mat, 0, 1), node_name="Lanka_Upright_Flat_Front_Fascia")

    # Theme-correct horizontal service stripes across the upright front.  These
    # are simple original manufactured livery bands: white/blue service colors,
    # SLTB red/cream/gold, and restrained multicolor private-bus ornament.
    stripe_parts: list[tuple[trimesh.Trimesh, object, str]] = []
    def front_band(y: float, h: float, color: tuple[int, int, int], name: str, width: float = 2.02) -> None:
        mat = _textured_service_paint_mat(name, color, theme, metallic_scale=.45, roughness_add=.10, lower_grime=False)
        stripe_parts.append((make_box(0.0, y, front_z - .023, width, h, .014), mat, name))
    if theme.key == "silver_arrow_bus":
        front_band(.590, .175, (22, 94, 190), "Lanka_Blue_Lower_Front_Band")
        front_band(.705, .034, (0, 142, 210), "Lanka_Cyan_Front_Pinstripe")
    elif theme.key == "crimson_royal_bus":
        front_band(.610, .115, (238, 216, 150), "SLTB_Cream_Front_Band")
        front_band(.688, .030, (232, 170, 35), "SLTB_Gold_Front_Pinstripe")
    else:
        front_band(.585, .110, (238, 180, 35), "Private_Yellow_Front_Band")
        front_band(.672, .030, (198, 32, 104), "Private_Magenta_Front_Pinstripe")
        front_band(.505, .030, (0, 174, 196), "Private_Cyan_Front_Pinstripe")
    for stripe_mesh, stripe_mat, stripe_name in stripe_parts:
        stripe_mesh_uv = _apply_planar_uv(stripe_mesh, stripe_mat, 0, 1)
        scene.add_geometry(stripe_mesh_uv, node_name=stripe_name)

    # Two separate nearly vertical smoked-glass panes.  They occlude the curved
    # donor windshield enough to flatten the exterior read while remaining
    # transparent for interior/driver visibility and the cockpit camera.
    front_glass_mat = make_pbr_mat("LankaFrontSmokedGlass", rgba=(16, 48, 64, 78), metallic=.0, roughness=.032, alpha_mode="BLEND", double_sided=True)
    glass_parts = [
        make_quad([-.935, 1.535, front_z - .006], [-.060, 1.535, front_z - .006], [-.060, 2.425, front_z + .034], [-.935, 2.425, front_z + .034]),
        make_quad([.060, 1.535, front_z - .006], [.935, 1.535, front_z - .006], [.935, 2.425, front_z + .034], [.060, 2.425, front_z + .034]),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(glass_parts), front_glass_mat), node_name="Lanka_Split_Flat_Windshield_Glass")

    # Visible paired wipers on the new flat glass plane.  The older donor wipers
    # remain harmlessly behind the upright fascia, but these correctly registered
    # arms/blades are what the player sees on the Lanka Ashok front.
    wipers = []
    for side in (-1.0, 1.0):
        pivot = np.array([side * .74, 1.575, front_z - .052])
        elbow = np.array([side * .49, 1.84, front_z - .057])
        tip = np.array([side * .25, 2.08, front_z - .061])
        blade_end = np.array([side * .25 - side * .30, 2.15, front_z - .061])
        wipers.append(make_cylinder_between(pivot, elbow, .012, 8))
        wipers.append(make_cylinder_between(elbow, tip, .0075, 6))
        wipers.append(make_cylinder_between(tip, blade_end, .0085, 6))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(wipers), mats["black"]), node_name="Lanka_Front_Windshield_Wipers")

    # Near-vertical split-windshield rubber framing.  The scan's centre strip is
    # retained as well; these slim manufactured gaskets make the division visible
    # even when the underlying glazing is brightly lit.
    rubber_parts = [
        make_box(0.0, 1.96, front_z - .004, .082, 1.02, .028),
        make_box(0.0, 1.47, front_z - .002, 1.92, .070, .026),
        make_box(0.0, 2.47, front_z + .010, 1.96, .070, .026),
        make_box(-.985, 1.96, front_z + .006, .072, .98, .026),
        make_box(.985, 1.96, front_z + .006, .072, .98, .026),
    ]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(rubber_parts), mats["black"]), node_name="Lanka_Split_Windshield_Rubber_Frames")

    # High roof/eyebrow destination pod and textured trilingual route face.  The
    # slight forward projection echoes the characteristic upright Lanka Ashok
    # destination box rather than a curved coach fascia display.
    scene.add_geometry(apply_solid_mat(make_chamfered_box(0.0, 2.73, front_z + .018, 1.78, .36, .105, .035), mats["dash"]), node_name="Lanka_Roof_Destination_Pod_Housing")
    led_face = make_box(0.0, 2.725, front_z - .044, 1.64, .255, .012)
    scene.add_geometry(apply_front_back_uv(led_face, mats["led"], -.82, .82, 2.5975, 2.8525, True), node_name="Lanka_Trilingual_Destination_Board")

    # Black rectangular grille recess and deep horizontal slats.  The backing
    # remains nearly black while the front edges of each slat catch a restrained
    # dark-metal highlight, preserving the black horizontal-slat read at 720p.
    grille_backing = make_chamfered_box(0.0, 1.08, front_z + .030, 1.17, .50, .060, .018)
    scene.add_geometry(apply_solid_mat(grille_backing, dark_metal), node_name="Lanka_Black_Grille_Recess")
    grille_slats = []
    for gy in np.linspace(.895, 1.265, 7):
        grille_slats.append(make_box(0.0, gy, front_z - .012, 1.01, .026, .030))
    grille_slats += [make_box(-.535, 1.08, front_z - .009, .035, .43, .030), make_box(.535, 1.08, front_z - .009, .035, .43, .030)]
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(grille_slats), slat_metal), node_name="Lanka_Black_Horizontal_Slat_Grille")

    # Original wordmark strip above the grille.  It is procedural lettering, not
    # a copied manufacturer logo or photograph texture.
    wordmark = make_box(0.0, 1.425, front_z - .028, 1.34, .145, .010)
    wordmark_mat = _make_front_wordmark_material(theme)
    scene.add_geometry(apply_front_back_uv(wordmark, wordmark_mat, -.67, .67, 1.3525, 1.4975, True), node_name="Lanka_Ashok_Wordmark")

    # Quad round headlamps: two lamps per side, each with a recessed black
    # bucket, polished bezel ring and warm lens.  trimesh cylinders/tori are
    # authored around local Z, which is the correct forward-facing axis here.
    buckets, rings, lenses, bulbs = [], [], [], []
    mats.setdefault("lens_clear", make_pbr_mat("LampLensClear", rgba=(208, 214, 218, 58), metallic=0.0, roughness=0.035, alpha_mode="BLEND", double_sided=True))
    for side in (-1.0, 1.0):
        for xoff in (.59, .94):
            x = side * xoff
            # Deep stamped-black bucket and rubber bezel lip.  The bucket face is
            # recessed into the upright fascia instead of sitting as a bright disc.
            bucket = trimesh.creation.cylinder(radius=.136, height=.052, sections=32)
            bucket.apply_translation([x, .82, front_z - .012])
            buckets.append(bucket)
            rubber_lip = trimesh.creation.torus(major_radius=.124, minor_radius=.012, major_sections=32, minor_sections=8)
            rubber_lip.apply_translation([x, .82, front_z - .041])
            buckets.append(rubber_lip)
            # Concentric machined reflector rings visible through the clear lens.
            for rr, tube in ((.101, .010), (.073, .008), (.044, .006)):
                ring = trimesh.creation.torus(major_radius=rr, minor_radius=tube, major_sections=32, minor_sections=8)
                ring.apply_translation([x, .82, front_z - .049])
                rings.append(ring)
            bulb = trimesh.creation.icosphere(radius=.031, subdivisions=2)
            bulb.vertices[:, 2] *= .42
            bulb.apply_translation([x, .82, front_z - .058])
            bulbs.append(bulb)
            # Convex fluted forward-facing cover.  Rotate the +Z procedural dome
            # so it genuinely bulges toward the bus's forward -Z direction.
            lens = _lens_dome(.108, .034, 28)
            lens.apply_transform(trimesh.transformations.rotation_matrix(math.pi, [0, 1, 0]))
            lens.apply_translation([x, .82, front_z - .046])
            lenses.append(lens)
            for rr in (.036, .064, .090):
                depth = math.sqrt(max(0.0, .108 * .108 - rr * rr)) * .034 / .108
                flute = trimesh.creation.torus(major_radius=rr, minor_radius=.0038, major_sections=28, minor_sections=6)
                flute.apply_translation([x, .82, front_z - .048 - depth])
                lenses.append(flute)
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(buckets), lens_black), node_name="Lanka_Quad_Round_Lamp_Buckets")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(rings), mats["chrome"]), node_name="Lanka_Quad_Round_Lamp_Bezels")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(bulbs), mats["headlight"]), node_name="Lanka_Quad_Round_Warm_Bulbs")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(lenses), mats["lens_clear"]), node_name="Lanka_Quad_Round_Fluted_Clear_Lenses")

    # Vertical orange indicators at the outer edges, matching the upright bus
    # front rather than tiny curved-coach repeater strips.
    indicators = trimesh.util.concatenate([
        make_chamfered_box(-1.105, .91, front_z - .035, .082, .205, .032, .012),
        make_chamfered_box(1.105, .91, front_z - .035, .082, .205, .032, .012),
    ])
    scene.add_geometry(apply_solid_mat(indicators, mats["amber"]), node_name="Lanka_Orange_Front_Indicators")

    # Circular lower emblem (original abstract ring/disc, not the manufacturer's
    # copyrighted logo artwork) and broad lower valance/bumper.
    emblem_ring = trimesh.creation.torus(major_radius=.083, minor_radius=.014, major_sections=32, minor_sections=10)
    emblem_ring.apply_translation([0.0, .665, front_z - .055])
    emblem_disc = trimesh.creation.cylinder(radius=.060, height=.016, sections=28)
    emblem_disc.apply_translation([0.0, .665, front_z - .060])
    emblem_mat = make_pbr_mat(f"LankaEmblemAccent_{theme.key}", rgba=theme.accent + (255,), metallic=.42, roughness=.28)
    scene.add_geometry(apply_solid_mat(emblem_ring, mats["chrome"]), node_name="Lanka_Circular_Emblem_Ring")
    scene.add_geometry(apply_solid_mat(emblem_disc, emblem_mat), node_name="Lanka_Circular_Emblem")

    if theme.key == "silver_arrow_bus":
        valance_color = (16, 78, 150)
    elif theme.key == "crimson_royal_bus":
        valance_color = (96, 10, 15)
    else:
        valance_color = (238, 166, 26)
    valance_mat = _textured_service_paint_mat("LankaValancePaint", valance_color, theme, metallic_scale=.55, roughness_add=.08, lower_grime=True)
    valance = trimesh.util.concatenate([
        make_chamfered_box(0.0, .485, front_z + .006, 2.20, .245, .105, .025),
        make_box(0.0, .355, front_z - .020, 2.26, .075, .095),
    ])
    scene.add_geometry(_apply_planar_uv(valance, valance_mat, 0, 1), node_name="Lanka_Broad_Lower_Bumper_Valance")
    plate = make_box(0.0, .500, front_z - .080, .54, .13, .010)
    scene.add_geometry(apply_front_back_uv(plate, mats["plate_f"], -.27, .27, .435, .565, True), node_name="Lanka_Front_Number_Plate")

    # Restrained original decorated-private-bus jewelry.  These geometric dots,
    # brow scallops and angular bumper ticks evoke the category without copying
    # any photograph's stickers, deity imagery or commercial artwork.
    if theme.key == "emerald_express_bus":
        dots = []
        decor_cols = [mats["neon"], mats["neon2"], make_pbr_mat("PrivateDecorCyan", rgba=(0, 174, 196, 255), metallic=.28, roughness=.28)]
        for idx, x in enumerate(np.linspace(-.82, .82, 7)):
            dot = trimesh.creation.cylinder(radius=.052 if idx not in (0, 6) else .043, height=.014, sections=20)
            dot.apply_translation([float(x), 2.535 + .025 * math.sin(idx * math.pi), front_z - .060])
            dots.append(apply_solid_mat(dot, decor_cols[idx % len(decor_cols)]))
        for dot_index, mesh in enumerate(dots):
            scene.add_geometry(mesh, node_name=f"Private_Original_Brow_Decor_{dot_index:02d}")
        angular = []
        for side in (-1, 1):
            angular.append(tube_polyline([
                np.array([side * 1.00, .53, front_z - .082]),
                np.array([side * .72, .61, front_z - .084]),
                np.array([side * .46, .51, front_z - .084]),
                np.array([side * .18, .59, front_z - .082]),
            ], .012, 8))
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(angular), mats["neon2"]), node_name="Private_Original_Angular_Bumper_Decor")


def _add_round12_lanka_authenticity_pass(scene: trimesh.Scene, theme: BusTheme, mats: dict[str, object]) -> None:
    """Round-12 manufactured-detail pass for the user-requested Lanka buses.

    The round-7/9 passes established the correct upright shell and separate
    sashes, but 720p evidence still compressed several cues: the windscreen
    centre pillar was too slim, the destination pod read small, individual
    sliding-sash frames were visually swallowed by dark glazing, and the lower
    bumper lacked the layered rubber/valance construction of real Lanka Ashok
    Leyland/Viking fronts.  These additions are deliberately shallow sheet
    metal, rubber and brightwork outside the preserved rig; they strengthen
    manufactured proportions rather than copying any reference photograph.
    """
    front_z = -5.205
    # Muted manufactured sash metal.  The first round-12 probe used the shared
    # polished aluminium material for every cap; under a warm key light it made
    # the SLTB windows read as a bright gold cage.  Real sliding sashes are
    # narrower dull aluminium/rubber, while decorated private buses can carry a
    # restrained brass tone.  These colors remain asset-local and procedural.
    muted_sash_mat = make_pbr_mat(
        "Round12MutedSlidingSashMetal", rgba=(112, 119, 119, 255), metallic=.55, roughness=.48,
    ) if theme.key != "emerald_express_bus" else make_pbr_mat(
        "Round12PrivateBrassWindowBead", rgba=(150, 98, 30, 255), metallic=.50, roughness=.44,
    )

    # Layered split-windscreen centre pillar: deep rubber backing, a painted
    # metal core, and tiny bright fasteners.  The scan already has a central
    # gap; this makes its width/rubber depth legible instead of a hairline.
    if theme.key == "silver_arrow_bus":
        pillar_rgb = (198, 208, 214)
    elif theme.key == "crimson_royal_bus":
        pillar_rgb = (132, 16, 22)
    else:
        pillar_rgb = (18, 112, 66)
    pillar_paint = _textured_service_paint_mat(
        "Round12CenterPillarPaint", pillar_rgb, theme,
        metallic_scale=.55, roughness_add=.10, lower_grime=False,
    )
    center_parts = [
        make_box(0.0, 1.965, front_z - .030, .112, 1.005, .030),
        make_box(0.0, 1.470, front_z - .025, 1.96, .082, .024),
        make_box(0.0, 2.468, front_z - .004, 1.99, .082, .024),
    ]
    scene.add_geometry(
        apply_solid_mat(trimesh.util.concatenate(center_parts), mats["black"]),
        node_name="Round12_Deep_Split_Windshield_Rubber",
    )
    metal_core = make_box(0.0, 1.965, front_z - .050, .040, .925, .012)
    scene.add_geometry(
        _apply_planar_uv(metal_core, pillar_paint, 0, 1),
        node_name="Round12_Painted_Center_Windshield_Pillar",
    )
    fasteners = []
    for yy in (1.56, 1.76, 1.96, 2.16, 2.36):
        for xx in (-.024, .024):
            rivet = trimesh.creation.cylinder(radius=.0075, height=.006, sections=10)
            rivet.apply_translation([xx, yy, front_z - .060])
            fasteners.append(rivet)
    scene.add_geometry(
        apply_solid_mat(trimesh.util.concatenate(fasteners), mats["alu"]),
        node_name="Round12_Center_Pillar_Fasteners",
    )

    # Thin bright inner sash beads around both flat windscreens.  They echo the
    # rubber-framed sliding-window construction and catch a narrow warm-sky line
    # without turning the glazing into opaque chrome.
    wind_beads = []
    for side in (-1.0, 1.0):
        xa, xb = (side * .935, side * .060)
        xlo, xhi = min(xa, xb) + .026, max(xa, xb) - .026
        xc = (xlo + xhi) * .5
        xw = xhi - xlo
        wind_beads.extend([
            make_box(xc, 1.535, front_z - .052, xw, .018, .009),
            make_box(xc, 2.425, front_z - .025, xw, .018, .009),
            make_box(xlo, 1.980, front_z - .040, .018, .87, .009),
            make_box(xhi, 1.980, front_z - .040, .018, .87, .009),
        ])
    scene.add_geometry(
        apply_solid_mat(trimesh.util.concatenate(wind_beads), muted_sash_mat),
        node_name="Round12_Windshield_Inner_Metal_Beads",
    )

    # Larger, better shaded destination pod face.  The original smaller face is
    # fully occluded by this slightly forward manufactured lens/bezel; the same
    # original trilingual texture and mesh contract are retained.
    bezel = trimesh.util.concatenate([
        make_chamfered_box(0.0, 2.748, front_z - .049, 1.84, .365, .066, .026),
        make_box(0.0, 2.955, front_z - .074, 1.88, .050, .105),
        make_box(-.945, 2.750, front_z - .040, .050, .335, .070),
        make_box(.945, 2.750, front_z - .040, .050, .335, .070),
    ])
    scene.add_geometry(apply_solid_mat(bezel, mats["dash"]), node_name="Round12_Deep_Destination_Pod_Bezel")
    led_face = make_box(0.0, 2.748, front_z - .087, 1.705, .276, .010)
    scene.add_geometry(
        apply_front_back_uv(led_face, mats["led"], -.8525, .8525, 2.610, 2.886, True),
        node_name="Round12_Legible_Trilingual_Route_Board",
    )
    lens = make_box(0.0, 2.748, front_z - .096, 1.725, .292, .006)
    scene.add_geometry(apply_solid_mat(lens, mats["lens_clear"]), node_name="Round12_Destination_Board_Clear_Lens")

    # Exterior sliding-sash bright caps at every window boundary, including the
    # midpoint meeting stile.  Body-colour structural posts and black rubber are
    # already present; these very thin aluminium/brass beads provide the narrow
    # specular separation that survives dusk evidence exposure.
    scan_side_x = LANKA_SCAN_PAINT_SIDE_X
    spans = [(-3.62, -2.72), (-2.42, -1.52), (-1.22, -.32), (.02, .92), (1.55, 2.48), (2.82, 4.34)]
    bead_mat = muted_sash_mat
    sash_caps = []
    meeting_rails = []
    for side in (-1.0, 1.0):
        xcap = side * (scan_side_x + .040)
        xrail = side * (scan_side_x + .043)
        for z0, z1 in spans:
            boundaries = [z0, z1]
            if z1 - z0 > .58:
                boundaries.insert(1, (z0 + z1) * .5)
            for zb in boundaries:
                sash_caps.append(make_box(xcap, 1.995, zb, .012, .890, .018))
            # Split the visible horizontal meeting rail at the centre stile so
            # it reads as two sliding sashes rather than one continuous stripe.
            if z1 - z0 > .58:
                mid = (z0 + z1) * .5
                for ra, rb in ((z0 + .055, mid - .032), (mid + .032, z1 - .055)):
                    meeting_rails.append(make_box(xrail, 1.995, (ra + rb) * .5, .010, .017, max(.05, rb - ra)))
            else:
                meeting_rails.append(make_box(xrail, 1.995, (z0 + z1) * .5, .010, .017, max(.05, z1 - z0 - .10)))
    scene.add_geometry(
        apply_solid_mat(trimesh.util.concatenate(sash_caps), bead_mat),
        node_name="Round12_Sliding_Sash_Vertical_Bright_Caps",
    )
    scene.add_geometry(
        apply_solid_mat(trimesh.util.concatenate(meeting_rails), bead_mat),
        node_name="Round12_Split_Sliding_Sash_Meeting_Rails",
    )

    # Layered lower bumper/valance: broad painted valance already exists, but
    # real Lanka buses carry a separate black rubber impact strip, bottom lip,
    # recessed bolt heads and small corner steps.  These shallow parts add the
    # missing depth without altering collision or wheel/door nodes.
    rubber_lip = trimesh.util.concatenate([
        make_box(0.0, .360, front_z - .087, 2.285, .070, .045),
        make_box(0.0, .292, front_z - .052, 2.235, .026, .070),
        make_box(-1.105, .425, front_z - .075, .075, .155, .055),
        make_box(1.105, .425, front_z - .075, .075, .155, .055),
    ])
    scene.add_geometry(apply_solid_mat(rubber_lip, mats["black"]), node_name="Round12_Layered_Bumper_Rubber_Lip")
    bumper_bolts = []
    for xx in np.linspace(-.92, .92, 7):
        bolt = trimesh.creation.cylinder(radius=.010, height=.007, sections=10)
        bolt.apply_translation([float(xx), .365, front_z - .114])
        bumper_bolts.append(bolt)
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(bumper_bolts), mats["alu"]), node_name="Round12_Bumper_Bolt_Heads")

    # Original private-bus ornament concentrated around the brow and lower
    # bumper.  It uses simple procedural diamonds/dots/scallops in the existing
    # emerald/magenta/cyan/gold family—an authentic decorated-bus category cue
    # without reproducing any reference sticker, deity image or photographic art.
    if theme.key == "emerald_express_bus":
        decor_mats = [mats["neon"], mats["neon2"], bead_mat]
        brow_dots = []
        for idx, xx in enumerate(np.linspace(-.82, .82, 9)):
            arch = .030 * (1.0 - (float(xx) / .82) ** 2)
            dot = trimesh.creation.cylinder(radius=.031 if idx % 2 else .039, height=.010, sections=18)
            dot.apply_translation([float(xx), 2.525 + arch, front_z - .112])
            brow_dots.append(apply_solid_mat(dot, decor_mats[idx % len(decor_mats)]))
        for dot_index, mesh in enumerate(brow_dots):
            scene.add_geometry(mesh, node_name=f"Round12_Private_Brow_Jewel_{dot_index:02d}")
        scallop_points = []
        for ix in range(25):
            xx = -.88 + 1.76 * ix / 24.0
            yy = 2.492 + (.026 if ix % 2 else -.026)
            scallop_points.append(np.array([xx, yy, front_z - .116]))
        scallop = tube_polyline(scallop_points, .0085, 7)
        scene.add_geometry(apply_solid_mat(scallop, mats["neon2"]), node_name="Round12_Private_Original_Brow_Scallop")
        diamonds_by_mat: list[list[trimesh.Trimesh]] = [[], [], []]
        for row, yy in enumerate((.405, .475)):
            for idx, xx in enumerate(np.linspace(-.82, .82, 7)):
                diamond = trimesh.creation.box(extents=[.052, .052, .010])
                diamond.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 4.0, [0, 0, 1]))
                diamond.apply_translation([float(xx), yy, front_z - .121])
                diamonds_by_mat[(idx + row) % 3].append(diamond)
        for mat_index, pieces in enumerate(diamonds_by_mat):
            if pieces:
                scene.add_geometry(
                    apply_solid_mat(trimesh.util.concatenate(pieces), decor_mats[mat_index]),
                    node_name=f"Round12_Private_Bumper_Diamonds_{mat_index}",
                )


def _add_round9_window_authenticity_pass(scene: trimesh.Scene, meta: dict[str, object], theme: BusTheme, mats: dict[str, object]) -> None:
    """Give the upright Lanka buses separate manufactured side-window sashes.

    Round 8 correctly opened the scanned shell for interior parallax, but the
    opening was one continuous rectangle and the older slim donor-side frames
    sat several centimetres inboard.  At evidence distance the result still
    collapsed into a black glass band.  This pass keeps that opening unchanged
    and adds the missing outer manufactured layer at the scan surface: broad
    body-colour structural pillars, black rubber perimeter seals, slim metal
    sash beads, horizontal sliding-meeting rails and individual textured glass
    panes.  The rigged door apertures remain unobstructed on the passenger/left
    side; no Wheel_*/Door_* node hierarchy is altered.
    """
    del meta  # the scan-surface constant below is the authoritative exterior plane
    scan_side_x = LANKA_SCAN_PAINT_SIDE_X
    wy0, wy1 = 1.535, 2.455
    spans = [(-3.62, -2.72), (-2.42, -1.52), (-1.22, -.32), (.02, .92), (1.55, 2.48), (2.82, 4.34)]

    if theme.key == "silver_arrow_bus":
        pillar_rgb = (198, 208, 214)
        bead_mat = mats["alu"]
    elif theme.key == "crimson_royal_bus":
        pillar_rgb = (132, 16, 22)
        bead_mat = mats["alu"]
    else:
        pillar_rgb = (18, 112, 66)
        bead_mat = make_pbr_mat("PrivateBusBrassSashBead", rgba=(190, 132, 28, 255), metallic=.48, roughness=.34)
    pillar_mat = _textured_service_paint_mat("Round9WindowPillarPaint", pillar_rgb, theme, metallic_scale=.58, roughness_add=.12, lower_grime=False)
    rubber_mat = mats.get("gasket", mats["black"])

    structural: list[trimesh.Trimesh] = []
    rubber: list[trimesh.Trimesh] = []
    beads: list[trimesh.Trimesh] = []
    glass_verts: list[list[float]] = []
    glass_uv: list[list[float]] = []
    glass_faces: list[list[int]] = []

    def overlap(a0: float, a1: float, b0: float, b1: float) -> bool:
        return a0 < b1 and a1 > b0

    for side in (-1.0, 1.0):
        x_structure = side * (scan_side_x + .010)
        x_rubber = side * (scan_side_x + .020)
        x_bead = side * (scan_side_x + .029)
        x_glass = side * (scan_side_x - .008)
        # Continuous manufactured cant rail closes the ragged photogrammetry cut
        # between the separate sashes and the rolled crown.  It is intentionally
        # body coloured and textured, not a floating white roof-rack tube.
        structural.append(make_box(x_structure, 2.565, -.04, .032, .225, 9.22))
        for z0, z1 in spans:
            # The left-side rear service door occupies most of the fourth span.
            # Preserve the working door silhouette and use only its forward,
            # non-overlapping fixed-sash portion.  Other window spans do not
            # intersect either contract door aperture.
            intervals = [(z0, z1)]
            if side < 0 and overlap(z0, z1, .52, 1.44):
                intervals = []
                if z0 < .48:
                    intervals.append((z0, min(z1, .48)))
                if z1 > 1.48:
                    intervals.append((max(z0, 1.48), z1))
            for iz0, iz1 in intervals:
                if iz1 - iz0 < .28:
                    continue
                # Broad painted structural posts at both ends.  Their imperfect
                # textured paint, rather than clean vector black, carries the
                # manufactured pillar rhythm at 720p.
                post_w = .125 if min(abs(iz0), abs(iz1)) > .1 else .145
                for zpost in (iz0, iz1):
                    structural.append(make_box(x_structure, (wy0 + wy1) * .5, zpost, .026, wy1 - wy0 + .035, post_w))
                # Split each scanned window opening into two real sliding sash
                # rectangles.  Narrow apertures remain a single sash.
                sash_boundaries = [iz0]
                if iz1 - iz0 > .58:
                    sash_boundaries.append((iz0 + iz1) * .5)
                sash_boundaries.append(iz1)
                for sa, sb in zip(sash_boundaries[:-1], sash_boundaries[1:]):
                    za, zb = sa + .030, sb - .030
                    ya, yb = wy0 + .032, wy1 - .032
                    zc, yc = (za + zb) * .5, (ya + yb) * .5
                    zw, yh = zb - za, yb - ya
                    if zw < .16 or yh < .35:
                        continue
                    # Dense black rubber perimeter, intentionally geometric and
                    # 35-55 mm wide rather than a painted-on one-pixel line.
                    rubber.extend([
                        make_box(x_rubber, yc, za, .020, yh + .070, .047),
                        make_box(x_rubber, yc, zb, .020, yh + .070, .047),
                        make_box(x_rubber, ya, zc, .020, .047, zw + .045),
                        make_box(x_rubber, yb, zc, .020, .047, zw + .045),
                        # Sliding sash meeting rail: a subtle but essential
                        # horizontal division seen on Lanka Ashok/Viking buses.
                        make_box(x_rubber, 1.995, zc, .018, .034, zw - .020),
                    ])
                    beads.extend([
                        make_box(x_bead, yc, za + .020, .008, yh + .025, .012),
                        make_box(x_bead, yc, zb - .020, .008, yh + .025, .012),
                        make_box(x_bead, ya + .020, zc, .008, .012, zw - .020),
                        make_box(x_bead, yb - .020, zc, .008, .012, zw - .020),
                        make_box(x_bead, 1.995, zc, .007, .009, zw - .035),
                    ])
                    # Independent textured glass pane a few centimetres inside
                    # the rubber frame.  The warm/cool procedural reflection is
                    # transparent enough to preserve interior seats/passengers.
                    base = len(glass_verts)
                    gz0, gz1 = za + .043, zb - .043
                    gy0, gy1 = ya + .043, yb - .043
                    glass_verts.extend([
                        [x_glass, gy0, gz0], [x_glass, gy0, gz1],
                        [x_glass, gy1, gz1], [x_glass, gy1, gz0],
                    ])
                    glass_uv.extend([[0.0, 1.0], [1.0, 1.0], [1.0, 0.0], [0.0, 0.0]])
                    glass_faces.extend([[base, base + 1, base + 2], [base, base + 2, base + 3]])

    # Opaque manufactured front-door nose patch.  After the corrupt scan nose
    # cap is excised this narrow panel closes the small bodywork strip between
    # the flat fascia and Door_Front.  It uses the same livery texture/UV
    # language as the surrounding service paint rather than transparent vinyl.
    nose_patch = make_box(
        -(scan_side_x + .004), 1.105, -4.655,
        .038, 1.01, .245,
    )
    scene.add_geometry(
        apply_side_livery_uv(nose_patch, mats["livery"], flip_u=False),
        node_name="Round11_Front_Door_Nose_Manufactured_Panel",
    )
    # Matching body-colour vertical shutline at the fascia corner prevents the
    # patch reading as a floating sticker and visually ties it to the flat front.
    nose_shut = make_box(-(scan_side_x + .018), 1.47, -4.805, .032, 1.86, .052)
    scene.add_geometry(_apply_planar_uv(nose_shut, pillar_mat, 2, 1), node_name="Round11_Front_Door_Nose_Shutline_Pillar")

    if structural:
        scene.add_geometry(_apply_planar_uv(trimesh.util.concatenate(structural), pillar_mat, 2, 1), node_name="Round9_Bodycolor_Window_Structural_Pillars")
    if rubber:
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(rubber), rubber_mat), node_name="Round9_Individual_Window_Rubber_Seals")
    if beads:
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(beads), bead_mat), node_name="Round9_Sliding_Sash_Metal_Beads")
    if glass_verts and "side_window_glass" in mats:
        glass_mesh = trimesh.Trimesh(
            vertices=np.array(glass_verts, dtype=np.float64),
            faces=np.array(glass_faces, dtype=np.int64),
            process=False,
        )
        glass_mesh.visual = TextureVisuals(uv=np.array(glass_uv, dtype=np.float32), material=mats["side_window_glass"])
        scene.add_geometry(glass_mesh, node_name="Round9_Individual_Sash_Dusk_Glass")


def _add_theme_cc0_decor(scene: trimesh.Scene, meta: dict[str, object], theme: BusTheme, mats: dict[str, object]) -> None:
    # Paint/stripe ribbons belong on the upright scan's outer sheet metal.  The
    # narrower legacy donor side plane is deliberately retained for recessed
    # glazing elsewhere, but using it here caused the stripes to clip in and
    # out of the wider photogrammetric shell as jagged triangular holes.
    side_x = max(float(meta["side_x"]) + .018, LANKA_SCAN_PAINT_SIDE_X)
    front_z = float(meta["front_z"]) - .045
    roof_y = float(meta["roof_y"])

    if theme.key == "silver_arrow_bus":
        # Authentic white/blue Lanka Ashok service layout: a deep lower blue
        # skirt plus two straight manufactured blue pinstripes.  The rejected
        # round-6 lightning/coach graphics are intentionally retired.
        lower_band, thin_stripe, second_stripe = [], [], []
        straight = [(-4.55, .78), (4.55, .78)]
        waist = [(-4.55, 1.30), (4.55, 1.30)]
        upper = [(-4.55, 1.39), (4.55, 1.39)]
        for side in (-1.0, 1.0):
            lower_band.append(_side_band(side, side_x, straight, .25))
            thin_stripe.append(_side_band(side, side_x + .006, waist, .052))
            second_stripe.append(_side_band(side, side_x + .008, upper, .026))
        blue_paint = _textured_service_paint_mat("LankaServiceBluePaint", (22, 94, 190), theme, metallic_scale=.70, roughness_add=.03, lower_grime=True)
        sky_paint = _textured_service_paint_mat("LankaServiceBluePinstripe", (0, 142, 210), theme, metallic_scale=.65, roughness_add=.05, lower_grime=False)
        scene.add_geometry(_apply_planar_uv(trimesh.util.concatenate(lower_band), blue_paint, 2, 1), node_name="Lanka_Blue_Lower_Service_Band")
        scene.add_geometry(_apply_planar_uv(trimesh.util.concatenate(thin_stripe), blue_paint, 2, 1), node_name="Lanka_Blue_Waist_Stripe")
        scene.add_geometry(_apply_planar_uv(trimesh.util.concatenate(second_stripe), sky_paint, 2, 1), node_name="Lanka_Thin_Blue_Pinstripe")
        # Straight stainless rub rails above and below the window line; real bus
        # brightwork follows the body sill lines rather than decorative squiggles.
        scrolls = []
        for side in (-1.0, 1.0):
            for ybase in (1.72, .72):
                pts = [np.array([side * (side_x + .008), ybase, -4.55]), np.array([side * (side_x + .008), ybase, 4.55])]
                scrolls.append(tube_polyline(pts, .0085, 6))
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(scrolls), mats["chrome"]), node_name="Stainless_Rub_Rails")
        # Keep the white/blue service roof clean.  The former chrome roof-pod
        # fins belonged to the rejected fantasy/coach direction and are not a
        # Lanka Ashok service-bus feature.

    elif theme.key == "emerald_express_bus":
        bands1, bands2, bands3 = [], [], []
        for side in (-1.0, 1.0):
            bands1.append(_sin_side_band(side, side_x, -4.62, 4.62, 1.12, .13, .15, .17))
            bands2.append(_sin_side_band(side, side_x + .005, -4.58, 4.58, 1.14, .11, 1.25, .085))
            bands3.append(_sin_side_band(side, side_x + .010, -4.54, 4.54, 1.18, .085, 2.40, .030))
        magenta_paint = _textured_service_paint_mat("EmeraldMagentaAirbrush", (176, 116, 26), theme, metallic_scale=.72, roughness_add=.03, lower_grime=False)
        pink_paint = _textured_service_paint_mat("EmeraldPinkAirbrush", (178, 58, 36), theme, metallic_scale=.68, roughness_add=.03, lower_grime=False)
        teal_paint = _textured_service_paint_mat("EmeraldTealPaint", (0, 154, 174), theme, metallic_scale=.82, roughness_add=.02, lower_grime=False)
        magenta_paint.emissiveFactor = [.010, .002, .003]
        pink_paint.emissiveFactor = [.012, .002, .001]
        scene.add_geometry(_apply_planar_uv(trimesh.util.concatenate(bands1), magenta_paint, 2, 1), node_name="Purple_Airbrush_Swooshes")
        scene.add_geometry(_apply_planar_uv(trimesh.util.concatenate(bands2), pink_paint, 2, 1), node_name="Magenta_Airbrush_Swooshes")
        scene.add_geometry(_apply_planar_uv(trimesh.util.concatenate(bands3), teal_paint, 2, 1), node_name="Cyan_Airbrush_Pinstripes")

        # Geometric pleated curtains behind the side glass; sinusoidal sheets
        # make the pleats visible even before texture lighting.
        curtain_meshes = []
        curtain_spans = [(-3.62, -2.72), (-2.42, -1.52), (-1.22, -.32), (.02, .92), (1.55, 2.48), (2.82, 4.34)]
        for side in (-1.0, 1.0):
            xbase = side * .94
            for z0, z1 in curtain_spans:
                rows, cols = 5, 18
                verts = []
                for iy in range(rows):
                    yy = 1.53 + (2.48 - 1.53) * iy / (rows - 1)
                    for iz in range(cols):
                        zz = z0 + (z1 - z0) * iz / (cols - 1)
                        xx = xbase + side * .038 * math.sin((iz / (cols - 1)) * math.pi * 7)
                        verts.append([xx, yy, zz])
                faces = []
                for iy in range(rows - 1):
                    for iz in range(cols - 1):
                        a = iy * cols + iz; b = a + 1; c = a + cols; d = c + 1
                        faces += [[a, c, b], [b, c, d]]
                mesh = trimesh.Trimesh(np.array(verts), np.array(_double_sided_faces(faces)), process=False)
                uv = np.array([[(v[2] - z0) / (z1 - z0), (v[1] - 1.53) / .95] for v in verts], dtype=np.float32)
                mesh.visual = TextureVisuals(uv=uv, material=mats["curtain"])
                curtain_meshes.append(mesh)
        scene.add_geometry(trimesh.util.concatenate(curtain_meshes), node_name="Pleated_Green_Curtains")

        speakers = []
        for x in (-.70, -.24, .24, .70):
            cone = trimesh.creation.cone(radius=.115, height=.23, sections=20)
            cone.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]))
            cone.apply_translation([x, roof_y + .20, -4.18])
            speakers.append(cone)
            speakers.append(make_chamfered_box(x, roof_y + .10, -4.02, .19, .11, .20, .025))
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(speakers), mats["black"]), node_name="Roof_Speaker_Pods")
        bar = tube_polyline([np.array([-.88, roof_y + .24, -3.90]), np.array([-.44, roof_y + .29, -3.85]), np.array([0, roof_y + .24, -3.90]), np.array([.44, roof_y + .29, -3.85]), np.array([.88, roof_y + .24, -3.90])], .024, 10)
        scene.add_geometry(apply_solid_mat(bar, mats["neon2"]), node_name="Roof_Neon_Light_Bar")

    else:  # crimson_royal_bus — restrained red SLTB-style service bus
        # The former fantasy royal flames/tiger stripes are retired.  Real red
        # service buses rely on straight cream/gold waistbands, black rubber rub
        # rails, route signage and restrained age/grime rather than coach-like
        # flame artwork.
        cream_band, gold_line, lower_rub = [], [], []
        waist = [(-4.55, 1.18), (4.55, 1.18)]
        pin = [(-4.55, 1.34), (4.55, 1.34)]
        low = [(-4.55, .70), (4.55, .70)]
        for side in (-1.0, 1.0):
            cream_band.append(_side_band(side, side_x, waist, .13))
            gold_line.append(_side_band(side, side_x + .006, pin, .038))
            lower_rub.append(_side_band(side, side_x + .008, low, .065))
        cream_mat = _textured_service_paint_mat("SLTBServiceCreamStripe", (238, 216, 150), theme, metallic_scale=.50, roughness_add=.09, lower_grime=True)
        gold_mat = _textured_service_paint_mat("SLTBServiceGoldPinstripe", (232, 170, 35), theme, metallic_scale=.82, roughness_add=.03, lower_grime=False)
        scene.add_geometry(_apply_planar_uv(trimesh.util.concatenate(cream_band), cream_mat, 2, 1), node_name="SLTB_Cream_Waistband")
        scene.add_geometry(_apply_planar_uv(trimesh.util.concatenate(gold_line), gold_mat, 2, 1), node_name="SLTB_Gold_Pinstripe")
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(lower_rub), mats["black"]), node_name="SLTB_Black_Rub_Rails")
        # Simple red service brow rail, visually subordinate to the destination pod.
        brow = trimesh.util.concatenate([
            make_cylinder_between(np.array([-1.00, 2.54, front_z + .16]), np.array([1.00, 2.54, front_z + .16]), .018, 10),
            make_box(0, 2.51, front_z + .16, 2.00, .026, .022),
        ])
        scene.add_geometry(apply_solid_mat(brow, mats["tail"]), node_name="SLTB_Red_Brow_Service_Rail")


def _optimize_and_bake_tangents(path: Path) -> None:
    """Compress embedded textures at source resolution and bake MikkTSpace tangents.

    The assembled rigged scene contains many small procedural nodes plus the
    textured Mint shell.  gltf-transform is run with flatten/join/simplify disabled
    so Wheel_FL/FR/RL/RR, Door_Front/Door_Rear, SteeringWheel and every parent-child
    rig relationship survive.  Texture resolution remains 2048 px.  The separate
    tangents pass writes standard TANGENT attributes required for reliable normal
    mapping in Godot Forward+/Vulkan rather than relying on importer reconstruction.
    """
    with tempfile.TemporaryDirectory(prefix="custom_bus_gltf_") as td:
        tmp = Path(td)
        optimized = tmp / "optimized.glb"
        tangented = tmp / "tangented.glb"
        subprocess.run([
            "npx", "--yes", "@gltf-transform/cli", "optimize", str(path), str(optimized),
            "--compress", "false", "--texture-compress", "webp", "--texture-size", "2048",
            "--simplify", "false", "--flatten", "false", "--join", "false",
        ], check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        subprocess.run([
            "npx", "--yes", "@gltf-transform/cli", "tangents", optimized, tangented, "--overwrite",
        ], check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        path.write_bytes(tangented.read_bytes())


def _patch_round14_node_materials(path: Path, theme: BusTheme) -> None:
    """Restore semantic material response after trimesh/gltf-transform palette packing.

    The assembled scene contains many deliberately untextured manufactured parts
    (rubber seals, lamp buckets, metal beads, donor interior/glass and wheel
    hardware).  trimesh's scene exporter packs those solid-color materials into
    shared palette textures.  Because several procedural meshes already carry
    cylindrical/object-space UVs, that packing can sample unrelated palette
    texels: black grille slats become bright metal, roof paint becomes black,
    and warm lamp lenses become red plastic.  The geometry and rig hierarchy are
    correct, so this post-optimization pass does not touch meshes.  It assigns
    small standards-compliant solid PBR materials by semantic node name, with
    exposure-safe linear colors, dielectric glazing and restrained lamp emission.
    """
    gltf = pygltflib.GLTF2().load(str(path))
    palette_ids = {
        i for i, mat in enumerate(gltf.materials)
        if (mat.name or "").startswith("PaletteMaterial")
    }
    if not palette_ids and not any((mat.name or "").startswith("Round14") for mat in gltf.materials):
        return

    def lin(rgb: tuple[int, int, int], alpha: float = 1.0) -> list[float]:
        return linear_rgb255(rgb, alpha)

    # name, base colour, metallic, roughness, alpha mode, emissive, double-sided
    specs: dict[str, tuple[str, list[float], float, float, str, list[float], bool]] = {
        "paint": ("Round14BodyPaint", lin(theme.base_a), .035, .28, "OPAQUE", [0, 0, 0], False),
        "roof": ("Round14RoofPaint", lin(theme.roof), .025, .34, "OPAQUE", [0, 0, 0], False),
        "dark": ("Round14CharcoalRubber", lin((18, 20, 23)), 0.0, .90, "OPAQUE", [0, 0, 0], True),
        "rubber": ("Round14TireRubberSolid", lin((24, 26, 29)), 0.0, .91, "OPAQUE", [0, 0, 0], False),
        "darkmetal": ("Round14OilyDarkMetal", lin((31, 34, 38)), .42, .56, "OPAQUE", [0, 0, 0], False),
        "metal": ("Round14BrushedMetal", lin((164, 174, 182)), .66, .30, "OPAQUE", [0, 0, 0], False),
        "chrome": ("Round14ChromeTrim", lin((198, 207, 214)), .82, .18, "OPAQUE", [0, 0, 0], False),
        "glass": ("Round14SolarGlass", lin((22, 58, 74), .24), 0.0, .042, "BLEND", [0, 0, 0], True),
        "lens": ("Round14ClearLampLens", lin((184, 205, 216), .18), 0.0, .032, "BLEND", [0, 0, 0], True),
        "mirror": ("Round14MirrorGlass", lin((126, 142, 151)), .76, .16, "OPAQUE", [0, 0, 0], False),
        "warm_lamp": ("Round14WarmLampCore", lin((188, 165, 112)), .04, .16, "OPAQUE", [.44, .36, .19], False),
        "amber": ("Round14AmberIndicator", lin((218, 105, 8)), .02, .19, "OPAQUE", [.44, .13, .006], False),
        "red_lamp": ("Round14RedTailLamp", lin((168, 14, 18)), .02, .20, "OPAQUE", [.38, .008, .006], False),
        "interior": ("Round14InteriorTrim", lin((111, 119, 126)), 0.0, .72, "OPAQUE", [0, 0, 0], False),
        "seat": ("Round14SeatVinyl", lin((48, 56, 76)), 0.0, .79, "OPAQUE", [0, 0, 0], False),
        "yellow_step": ("Round14YellowStepNosing", lin((218, 166, 32)), .04, .43, "OPAQUE", [0, 0, 0], False),
        "accent": ("Round14ThemeAccent", lin(theme.accent), .10, .32, "OPAQUE", [0, 0, 0], False),
        "accent2": ("Round14ThemeAccentSecondary", lin(theme.accent2), .08, .34, "OPAQUE", [0, 0, 0], False),
        "hair": ("Round14OccupantHair", lin((28, 20, 16)), 0.0, .82, "OPAQUE", [0, 0, 0], False),
    }

    def category(node_name: str) -> str | None:
        n = node_name.lower()
        # Exact manufactured pass ordering: the rear optical cluster merge order
        # is black bucket, chrome reflector, clear lens, amber/red satellite.
        exact = {
            "round4_lamp_optics_0": "dark", "round4_lamp_optics_1": "chrome",
            "round4_lamp_optics_2": "lens", "round4_lamp_optics_3": "red_lamp",
            "round5_crowned_roof_cap": "roof",
            "lanka_quad_round_warm_bulbs": "warm_lamp",
            "lanka_quad_round_fluted_clear_lenses": "lens",
            "lanka_orange_front_indicators": "amber",
            "roof_marker_lamps_front": "amber", "roof_marker_lamps_rear": "red_lamp",
            "rear_taillights": "red_lamp", "headlights": "warm_lamp",
            "lanka_split_flat_windshield_glass": "glass",
            "round12_destination_board_clear_lens": "lens",
            "rear_smoked_glass": "glass",
            "lanka_circular_emblem": "accent",
            # tevy donor body split-node semantics.  These names survive as
            # CC0_body_* in the assembled scene even though trimesh palette
            # packing destroys their original material names.
            "cc0_body": "paint", "cc0_body_1": "dark", "cc0_body_2": "glass",
            "cc0_body_3": "roof", "cc0_body_5": "chrome", "cc0_body_6": "warm_lamp",
            "cc0_body_7": "amber", "cc0_body_8": "red_lamp", "cc0_body_9": "warm_lamp",
            "cc0_body_10": "dark", "cc0_body_11": "dark",
            "cc0_interior": "seat", "cc0_interior_1": "interior", "cc0_interior_2": "metal",
            "cc0_interior_3": "dark", "cc0_interior_4": "interior", "cc0_interior_5": "seat",
        }
        if n in exact:
            return exact[n]
        if "private_brow_jewel" in n or "private_original_brow_decor" in n:
            try:
                ornament_index = int(n.rsplit("_", 1)[1])
            except (ValueError, IndexError):
                ornament_index = 0
            return ("accent", "accent2", "chrome")[ornament_index % 3]
        if "private_bumper_diamonds" in n:
            try:
                diamond_index = int(n.rsplit("_", 1)[1])
            except (ValueError, IndexError):
                diamond_index = 0
            return ("accent", "accent2", "chrome")[diamond_index % 3]
        if "private_original_brow_scallop" in n or "private_original_angular_bumper_decor" in n or "roof_neon_light_bar" in n or "neon_strip_secondary" in n:
            return "accent2"
        if "roof_air_horns" in n:
            return "chrome"
        if "roof_speaker_pods" in n or "sltb_black_rub_rails" in n:
            return "dark"
        if "sltb_red_brow_service_rail" in n:
            return "paint"
        if "dark_interior_backing" in n:
            return "dark"
        if "yellow_step_nosing" in n:
            return "yellow_step"
        if "mirror_glass" in n or (n.startswith("cc0_mirror") and n.endswith("_2")):
            return "mirror"
        if n.startswith("cc0_mirror"):
            return "darkmetal"
        if "door_front_steps" in n or "door_rear_steps" in n:
            return "darkmetal"
        if "glass" in n or "lens" in n:
            return "glass"
        if "windscreen" in n and "glass" in n:
            return "glass"
        if "indicator" in n:
            return "amber"
        if any(k in n for k in ("tire",)) or (n.startswith("wheel_") and "detail" not in n and "overlay" not in n):
            return "rubber"
        if any(k in n for k in ("rubber", "gasket", "mudflap", "wiper", "blackened", "window_top_shadow", "door_frames", "panel_seams", "grille_recess", "horizontal_slat", "lamp_buckets", "split_windshield_rubber", "bumper_rubber", "roof_destination_pod", "destination_pod_bezel", "led_board_housing")):
            return "dark"
        if any(k in n for k in ("chrome", "stainless", "bezel", "rim", "grab_handle", "rivet", "bolt", "fastener", "rain_gutter", "fuel_filler", "circular_emblem_ring", "mirror_split_bar", "sash_metal", "sash_vertical", "meeting_rails", "windshield_inner_metal", "lip_trim")):
            return "chrome" if "stainless" in n or "chrome" in n or "bezel" in n or "emblem_ring" in n else "metal"
        if any(k in n for k in ("chassis", "exhaust", "underbody", "grille_mesh", "mirror_arm", "mirror_housing", "steeringwheel", "dashboard", "roof_vent", "swage_ribs")):
            return "darkmetal"
        if n.startswith("cc0_body") or "body_panel" in n:
            return "paint"
        if n.startswith("cc0_interior"):
            return "interior"
        if "seat" in n:
            return "seat"
        if "occupants_hair" in n:
            return "hair"
        if n.startswith("cc0_glass"):
            return "glass"
        # Donor wheel detail nodes are concentric metal rim/hub/brake parts.
        if n.startswith("wheel_") and ("detail" in n or "overlay" in n):
            return "metal"
        return None

    cache: dict[str, int] = {}
    changed = 0
    for node in gltf.nodes:
        if node.mesh is None:
            continue
        cat = category(node.name or "")
        if cat is None:
            continue
        if cat not in cache:
            label, base, metallic, roughness, alpha_mode, emissive, double_sided = specs[cat]
            desired_name = f"{label}_{theme.key}"
            existing_index = next((i for i, existing in enumerate(gltf.materials) if (existing.name or "") == desired_name), None)
            if existing_index is not None:
                cache[cat] = existing_index
                continue
            src = gltf.materials[next(iter(palette_ids), 0)]
            import copy
            mat = copy.deepcopy(src)
            mat.name = desired_name
            mat.alphaMode = alpha_mode
            mat.doubleSided = double_sided
            mat.emissiveTexture = None
            mat.emissiveFactor = [float(v) for v in emissive]
            mat.extensions = {}
            if mat.pbrMetallicRoughness is None:
                mat.pbrMetallicRoughness = pygltflib.PbrMetallicRoughness()
            pbr = mat.pbrMetallicRoughness
            pbr.baseColorTexture = None
            pbr.metallicRoughnessTexture = None
            pbr.baseColorFactor = [float(v) for v in base]
            pbr.metallicFactor = float(metallic)
            pbr.roughnessFactor = float(roughness)
            mat.normalTexture = None
            mat.occlusionTexture = None
            gltf.materials.append(mat)
            cache[cat] = len(gltf.materials) - 1
        replacement = cache[cat]
        for prim in gltf.meshes[node.mesh].primitives:
            current_name = ""
            if prim.material is not None and 0 <= int(prim.material) < len(gltf.materials):
                current_name = gltf.materials[int(prim.material)].name or ""
            if prim.material in palette_ids or current_name.startswith("Round14"):
                prim.material = replacement
                changed += 1
    # The upright Lanka shell is the largest visible painted surface and uses
    # the scan's unnamed textured PBR material rather than a semantic solid.
    # Its ORM/normal textures already provide orange-peel and grime response;
    # add a restrained standards-based clearcoat layer so sky/key reflections
    # separate sheet-metal panels without making the scan metallic/plastic.
    shell_patched = False
    for node in gltf.nodes:
        if node.mesh is None or (node.name or "") != "CC0_Upright_Lanka_Ashok_Base_Shell":
            continue
        for prim in gltf.meshes[node.mesh].primitives:
            if prim.material is None or not (0 <= int(prim.material) < len(gltf.materials)):
                continue
            mat = gltf.materials[int(prim.material)]
            if not (mat.name or ""):
                mat.name = f"Round14UprightScanPaint_{theme.key}"
            ext = dict(mat.extensions or {})
            ext["KHR_materials_clearcoat"] = {
                "clearcoatFactor": .24,
                "clearcoatRoughnessFactor": .17,
            }
            mat.extensions = ext
            shell_patched = True
    if shell_patched:
        gltf.extensionsUsed = sorted(set((gltf.extensionsUsed or []) + ["KHR_materials_clearcoat"]))

    # Compact the material table every time.  Earlier one-off repair passes could
    # leave duplicate semantic materials after palette replacement.  Canonicalize
    # same-named Round14 materials first so both visual response and file size stay clean.
    canonical_round14: dict[str, int] = {}
    for mesh in gltf.meshes:
        for prim in mesh.primitives:
            if prim.material is None or not (0 <= int(prim.material) < len(gltf.materials)):
                continue
            material_name = gltf.materials[int(prim.material)].name or ""
            if not material_name.startswith("Round14"):
                continue
            if material_name in canonical_round14:
                prim.material = canonical_round14[material_name]
            else:
                canonical_round14[material_name] = int(prim.material)
    used = sorted({
        int(prim.material)
        for mesh in gltf.meshes for prim in mesh.primitives
        if prim.material is not None
    })
    remap = {old_index: new_index for new_index, old_index in enumerate(used)}
    gltf.materials = [gltf.materials[i] for i in used]
    for mesh in gltf.meshes:
        for prim in mesh.primitives:
            if prim.material is not None:
                prim.material = remap[int(prim.material)]
    if changed or shell_patched or len(used):
        gltf.save(str(path))
        print(f"[custom buses] round14 semantic node materials patched for {theme.key}: {changed} primitives; shell_clearcoat={shell_patched}")


def _patch_cc0_bus_materials(path: Path, theme: BusTheme) -> None:
    gltf = pygltflib.GLTF2().load(str(path))
    base_rgb = linear_rgb255(theme.base_a)
    roof_rgb = linear_rgb255(theme.roof)

    def add_paint_clearcoat(mat: pygltflib.Material, factor: float = .24, roughness: float = .20) -> None:
        """Attach standards-based clearcoat metadata to painted sheet metal.

        Godot 4.3's glTF importer understands KHR_materials_clearcoat.  Where
        the extension is ignored it is harmless; where supported it gives bus
        paint a physically separate dielectric clear layer instead of relying
        on metallic-plastic scalar hacks in GL Compatibility.
        """
        ext = dict(mat.extensions or {})
        ext["KHR_materials_clearcoat"] = {
            "clearcoatFactor": float(factor),
            "clearcoatRoughnessFactor": float(roughness),
        }
        mat.extensions = ext

    for mat in gltf.materials:
        name = mat.name or ""
        # Most procedural Sri Lankan livery/glazing/roof sheets are genuinely
        # thin manufactured films.  Double-sided rasterization replaces the old
        # duplicate-triangle trick while preserving valid normals.  Closed solid
        # parts are unaffected visually apart from robustness at scan openings.
        mat.doubleSided = True
        if mat.pbrMetallicRoughness is None:
            mat.pbrMetallicRoughness = pygltflib.PbrMetallicRoughness()
        pbr = mat.pbrMetallicRoughness
        if name == "paint_body":
            pbr.baseColorFactor = base_rgb
            # Metallic/clearcoat-like tuning is especially important for the
            # Silver Arrow reading as brushed metal rather than flat grey.
            # GL Compatibility has weaker reflection capture than a full PBR
            # viewport, so excessive metallicness can read black.  Silver uses
            # a bright diffuse-metal tuning; emerald/crimson use
            # slightly higher metalness while preserving saturated diffuse paint.
            if theme.key == "silver_arrow_bus":
                pbr.metallicFactor = .035; pbr.roughnessFactor = .27
            else:
                # Low metallicness is intentional: bus paint is a dielectric
                # pigment layer with a separate clear coat.  A modestly low
                # roughness still gives directional warm-sky highlights in GL.
                pbr.metallicFactor = min(.08, max(.025, theme.metallic))
                pbr.roughnessFactor = max(.20, theme.roughness - .02)
        elif name in {"trim_matte_body", "trim_gloss_body"} and theme.key == "silver_arrow_bus":
            # The city-bus donor uses large black exterior masks around the
            # windshield and lower fascia.  In GL Compatibility those masks made
            # Silver Arrow read as a charcoal bus despite its silver paint.
            # Regrade exterior trim (not interior trim or panel gaps) to layered
            # graphite/chrome silver, retaining black panel gaps for depth.
            if name == "trim_matte_body":
                pbr.baseColorFactor = [srgb01_to_linear(.34), srgb01_to_linear(.39), srgb01_to_linear(.44), 1.0]
                pbr.metallicFactor = .24; pbr.roughnessFactor = .38
            else:
                pbr.baseColorFactor = [srgb01_to_linear(.58), srgb01_to_linear(.64), srgb01_to_linear(.70), 1.0]
                pbr.metallicFactor = .38; pbr.roughnessFactor = .23
        elif name in {"roof_paint_body", "roof_paint"}:
            pbr.baseColorFactor = roof_rgb; pbr.metallicFactor = theme.metallic; pbr.roughnessFactor = theme.roughness + .05
        elif name == "trim_gloss":
            # The donor uses a second glossy sheet exactly coplanar with every
            # glazing primitive.  In the source PBR renderer it is a subtle
            # reflection overlay, but exported as opaque black it became the
            # large featureless windshield rectangle criticised in round 2.
            # Convert it to a very light smoked-glass reflection layer so the
            # physically separate glass mesh, seats, passengers, poles and RHD
            # cab remain visible while low-angle highlights still read.
            pbr.baseColorFactor = [srgb01_to_linear(.045), srgb01_to_linear(.085), srgb01_to_linear(.115), .16]
            pbr.metallicFactor = .34; pbr.roughnessFactor = .030
            mat.alphaMode = "BLEND"; mat.doubleSided = True
        elif name == "glass":
            # Round-5: the round-4 critic read the broad transparent glazing as
            # a see-through glass cage with a toy-like interior fully exposed.
            # Real tropical private-bus glass is deeply tinted solar film:
            # mostly reflective/dark from outside, with interior shapes only
            # hinted at close range.  Raise opacity substantially, deepen the
            # blue-green tint and strengthen the low-roughness specular skin so
            # sun/sky reflections dominate the side band.  The interior seats,
            # poles and occupants remain faintly visible at grazing angles.
            # Gameplay constraint: the driver-cockpit camera looks out through
            # this same material, so opacity is raised only as far as forward
            # visibility tolerates (.45 vs the old .38); the stronger exterior
            # tint read instead comes from the darker colour, higher metallic
            # specular skin and the new geometric pillar/reveal depth cues.
            pbr.baseColorFactor = [srgb01_to_linear(.13), srgb01_to_linear(.22), srgb01_to_linear(.28), .25]
            # Dielectric glazing: Forward+ Fresnel/environment response supplies the
            # highlight; metalness is not needed as a Compatibility reflection hack.
            pbr.metallicFactor = 0.0; pbr.roughnessFactor = .045
            mat.alphaMode = "BLEND"; mat.doubleSided = True
        elif name in {"light_front_body", "lamp_amber_body", "lamp_red_body", "light_rear_body"}:
            pbr.roughnessFactor = .08
            mat.emissiveFactor = {"light_front_body": [.42, .40, .29], "lamp_amber_body": [.48, .17, .01], "lamp_red_body": [.40, .008, .005], "light_rear_body": [.42, .01, .008]}[name]
        elif name in {"rim_paint", "rim_machined"}:
            # Polished but not mirror-flat: moderate metalness/roughness plus
            # the inset/scaled rim geometry preserves a readable rubber sidewall.
            pbr.metallicFactor = .58
            pbr.roughnessFactor = .32
        elif name in {"reflector_body", "mirror_glass"}:
            pbr.metallicFactor = max(.75, pbr.metallicFactor or 0); pbr.roughnessFactor = min(.26, pbr.roughnessFactor or .3)
        elif name == "IndividualSashDuskGlass":
            # This manufactured glazing uses a colour/alpha reflection atlas but
            # intentionally has no ORM texture.  Do not let the scan-atlas
            # neutral-factor fallback turn it into perfectly rough metallic foil.
            pbr.metallicFactor = 0.0
            pbr.roughnessFactor = .035
            mat.alphaMode = "BLEND"
            mat.doubleSided = True
            mat.emissiveTexture = None
            mat.emissiveFactor = [0.0, 0.0, 0.0]
        elif pbr.baseColorTexture is not None and name not in {"LEDDestinationBoard", "DashboardGauges"}:
            # Embedded scan PBR maps carry texel-level paint/glass/rubber response;
            # for those materials scalar factors must remain neutral multipliers.
            # Procedural texture-only materials (license plates, seat fabric and the
            # round-10 cloth/skin passenger maps) have no ORM texture, however.  The
            # previous unconditional neutralization turned all of them into perfect
            # metallic/rough surfaces, a key reason occupants read as toy mannequins.
            # Only neutralize factors when an ORM texture is actually present;
            # otherwise preserve each authored dielectric scalar response exactly.
            if pbr.metallicRoughnessTexture is not None:
                pbr.metallicFactor = 1.0
                pbr.roughnessFactor = 1.0
            mat.emissiveTexture = None
            mat.emissiveFactor = [0.0, 0.0, 0.0]
        elif name == "PrivacyTintedGlass":
            mat.alphaMode = "BLEND"; mat.doubleSided = True
        elif name in {"LEDDestinationBoard", "ThemeNeon", "ThemeNeonSecondary", "HeadlightEmissive", "AmberLamp", "RedTaillight", "DashboardGauges"}:
            # Compatibility-mode emissive factors are deliberately below the
            # white clipping threshold.  Lamp lenses should read as glass plus
            # warm filaments/LED dots, not large bloom-like white blobs; neon
            # cabin rails retain colour identity at only 32% emission strength.
            defaults = {
                "LEDDestinationBoard": [.90, .90, .90], "HeadlightEmissive": [.46, .43, .32],
                "AmberLamp": [.48, .22, .015], "RedTaillight": [.46, .025, .02],
                "DashboardGauges": [.48, .48, .48],
            }
            mat.emissiveFactor = defaults.get(name, [v / 255 * .32 for v in theme.accent])

        # Round-11 physically separate clearcoat response for original/service
        # paint films.  Exclusions preserve matte rubber, cloth, glazing, lamp
        # lenses and rough interior trim.  This is asset-authored metadata, not
        # a runtime albedo multiplier.
        paint_like = (
            name in {"paint_body", "BusLivery", "RoofPaint"}
            or "Paint" in name
            or "Airbrush" in name
            or name.startswith(("LankaService", "SLTBService", "Private_Yellow", "Private_Magenta", "Private_Cyan"))
        )
        excluded = any(token in name for token in ("Glass", "Lens", "Lamp", "Rubber", "Cloth", "Skin", "Seat", "Curtain"))
        if paint_like and not excluded:
            add_paint_clearcoat(mat, .32 if name != "RoofPaint" else .20, .145 if name != "RoofPaint" else .26)
    if any(isinstance(mat.extensions, dict) and "KHR_materials_clearcoat" in mat.extensions for mat in gltf.materials):
        gltf.extensionsUsed = sorted(set((gltf.extensionsUsed or []) + ["KHR_materials_clearcoat"]))
    gltf.save(str(path))


# Active implementation: CC0 derivative + original Sri Lankan customization.
def build_bus(theme: BusTheme) -> Path:
    out_dir = TEXTURE_ROOT / theme.key
    out_dir.mkdir(parents=True, exist_ok=True)
    VEHICLE_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[custom buses] generating original livery/PBR textures for {theme.key}")
    livery_mr, livery_normal = generate_livery_pbr_maps(theme, out_dir)
    tex = {
        "livery": generate_livery(theme, out_dir),
        "livery_mr": livery_mr,
        "livery_normal": livery_normal,
        "led": generate_led(theme, out_dir),
        "seat": generate_seat_texture(theme, out_dir),
        "plate_f": generate_plate(theme, out_dir, False),
        "plate_r": generate_plate(theme, out_dir, True),
        "gauges": generate_gauges(theme, out_dir),
        "side_window_reflection": generate_side_window_reflection(theme, out_dir),
    }
    if theme.key == "emerald_express_bus":
        tex["curtain"] = generate_curtain_texture(out_dir)
    mats = create_materials(theme, tex)

    print(f"[custom buses] normalizing CC0 high-detail city-bus core for {theme.key}")
    scene, meta = _normalized_cc0_city_bus()
    _add_common_cc0_customization(scene, meta, theme, mats)

    # Round-7 user correction: overlay only the upright, boxy regional-state
    # transport shell.  The rejected curved tourist/intercity coach scans are no
    # longer used.  Openings preserve contract wheel arches, sliding doors and
    # the two windscreen apertures while retaining the scan's strong centre pillar.
    shell, shell_info = prepare_regional_shell(theme.key)
    HYBRID_SHELL_METADATA[theme.key] = shell_info
    scene.add_geometry(shell, node_name="CC0_Upright_Lanka_Ashok_Base_Shell", geom_name="cc0_upright_lanka_ashok_base_shell")

    # Original procedural front-end corrections make the licensed donor read as a
    # Lanka Ashok Leyland/Viking/Lynx-style bus rather than a generic regional coach.
    _add_lanka_ashok_front_details(scene, theme, mats)
    _add_theme_cc0_decor(scene, meta, theme, mats)
    # Round-9 material/authenticity polish: bold separate sliding sashes and
    # textured dusk-reflective glazing sit outside the upright scan surface,
    # eliminating the continuous-black-band read without touching rig nodes.
    _add_round9_window_authenticity_pass(scene, meta, theme, mats)
    # Round-12 critic-driven manufactured readability layer: stronger split
    # windscreen pillar/framing, larger legible destination pod, visible sliding
    # sash beads/rails, layered bumper and restrained original private ornament.
    _add_round12_lanka_authenticity_pass(scene, theme, mats)

    model_path = VEHICLE_DIR / f"{theme.key}.glb"
    # Explicit normals are essential: trimesh otherwise writes POSITION/UV-only
    # primitives, making MikkTSpace generation impossible and producing flat
    # Forward+ shading regardless of the imported normal maps.
    for exported_mesh in scene.geometry.values():
        _ = exported_mesh.vertex_normals
    scene.export(str(model_path), file_type="glb")
    _patch_cc0_bus_materials(model_path, theme)
    _optimize_and_bake_tangents(model_path)
    _patch_round14_node_materials(model_path, theme)
    print(f"[custom buses] exported upright Lanka Ashok-style CC0/procedural derivative {model_path}")
    return model_path


def write_custom_bus_manifest(outputs: list[Path]) -> Path:
    """Write machine-readable provenance/rig metadata for the CC0 bus derivatives."""
    def sha256(path: Path) -> str:
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()

    manifest = {
        "generator": "tools/build_custom_buses.py",
        "license_summary": "CC0 tevy.dev city-bus mesh and CC0 Mint.gg Indian-state-transport shell derivatives plus original procedurally generated liveries, textures, mechanical detail and occupant geometry. No copyrighted/reference-game assets are used.",
        "base_asset": {
            "file": "assets/models/cc0_bases/city-bus.norm.glb",
            "source": "tevy.dev city-bus CC0/public-domain model, locally normalized",
            "license": "CC0/public domain",
        },
        "coordinate_contract": "forward -Z, up +Y, tire contact patches at Y=0, target 10.30 x 2.44 x 3.15 m",
        "rig_compatibility": {
            "required_nodes_preserved": ["Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR", "Door_Front", "Door_Rear", "SteeringWheel"],
            "wheel_hardware": "treaded tire, steel rim, brake rotor, lug nuts and ventilation detail are child nodes below the preserved wheel pivots",
            "door_note": "sliding door node names and step nodes remain independent for vehicle_controller.gd animation",
        },
        "round3_visual_work": [
            "donor body panels cut at the exact physics wheel positions to expose real wheel-arch openings",
            "coplanar opaque donor glazing overlay converted to transparent smoked reflections",
            "articulated seated driver/passenger interior silhouettes added behind glazing",
            "underbody axles/chassis/driveshaft/fuel tank/muffler, mudflaps and windshield wipers added",
            "lamp/LED/neon emission reduced below clipping and purple decorative livery replaced with muted gold/rust/teal",
            "matching half-resolution metallic/roughness and micro-normal maps add clearcoat wear, panel relief and roughness variation",
            "solid procedural material colors converted from authored sRGB to glTF linear factors for physically plausible rubber, skin, trim and paint response",
        ],
        "round4_visual_work": [
            "toy-like emissive lamp boxes augmented with physically layered optical assemblies: recessed buckets, bezel rings, chrome reflectors, convex Fresnel-ringed clear lenses and satellite indicator lamps at all four corners",
            "broad flat side glass broken into manufactured glazed units with rubber gasket frames, central sliding-sash mullions, stainless lip trim and rain gutter rails",
            "lower panels given pressed sheet-metal swage ribs that pause at wheel arches and door apertures",
            "articulated coach mirrors (steel tube arms, chamfered housings, angled mirror-glass faces), paired front windshield wipers, roof marker lamps, fuel filler flap and front grille lattice added; twin air horns are retained only on the decorated private bus",
            "all additions are static visual geometry; Wheel_FL/FR/RL/RR, Door_Front, Door_Rear and SteeringWheel rig nodes are untouched",
        ],
        "round5_visual_work": [
            "crowned parabolic roof cap with rolled side edges replaces the slab roofline silhouette; separate brow tubes are omitted because they read as floating roof-rack rails",
            "blackened window pillar covers and continuous sill band break the uniform glass cage into separate deeply tinted sashes",
            "dark top shadow reveals seat the glazing visually deeper into the body shell",
            "modern donor roof AC pods and luggage rails are removed; only two low non-AC ventilation/emergency hatches break the clean Lanka service-bus roof plane",
            "glazing opacity/specularity rebalanced toward solar-film tinted glass while preserving driver-cockpit outward visibility",
            "livery micro-normal panel grooves/press lines and weathering chips/grime/streaks strengthened against the flat vector-decal read",
        ],
        "round6_visual_work": [
            "historical hybrid-scan normalization, exact forward -Z orientation, axle aperture warping, donor-wheel removal, sliding-door openings and windscreen openings are retained only as enabling techniques",
            "the round-6 curved tourist/intercity coach shells themselves are explicitly retired from the playable fleet following the user's Lanka Ashok correction",
            "all playable bus meshes carry baked MikkTSpace TANGENT attributes and 2048px WebP textures for reliable Forward+/Vulkan normal-map response",
            "glass is dielectric transparent material rather than metalness/emission-based Compatibility workaround; scan ORM/baseColor/normal texture response is preserved",
        ],
        "round7_visual_work": [
            "user-requested Lanka Ashok Leyland direction replaces all rejected round-6 curved tourist/intercity coach shells",
            "upright CC0 Indian-state-transport donor is tightly HSV/luminance recolored into white-blue Lanka Ashok, red SLTB-style, and green/gold decorated private-bus families while preserving baked seams/grime",
            "donor roof cargo pile, white metal luggage rack and fused scan roof deck removed; a clean lifted procedural crowned roof and original high destination pods/trilingual route boards are added",
            "original procedural split-windshield rubber framing, centre pillar, rectangular black horizontal-slat grille, quad round headlamps, orange indicators, circular emblem, broad lower valance and Lanka Ashok wordmark define the front silhouette",
            "silver lightning and crimson royal flame/tiger decoration retired in favor of authentic straight white/blue service stripes, restrained red SLTB-style bands, and original colorful private-bus ornament",
        ],
        "round8_visual_work": [
            "all crumpled scan triangles inside every repeated rectangular side-window sash are opened so the existing transparent glazing, seats, passengers, rubber gaskets and center mullions create genuine recessed interior parallax without jagged white scan shards",
            "the scan's fused upper luggage-rack/cant-rail zone, the donor's ribbed curved-coach roof sheet, separate brow tubes and ceiling-height light tubes are omitted on service buses, leaving a clean non-AC Lanka service-bus crown rather than floating white longitudinal tubes",
            "outer livery and straight service-stripe ribbons are registered to the wider upright scan sheet metal rather than the narrower legacy donor glass plane, eliminating triangular clipping holes along the sides",
            "scan ORM textures receive mean-preserving occlusion/roughness breakup and subtle orange-peel normal variation instead of a uniformly smooth plastic clearcoat",
            "solid-color upright fascia, front bands, broad valance and side service stripes now use original procedural brushed-painted-metal textures with restrained grain, edge scuffs, wash streaks and lower road-dust accumulation",
            "front windshield opacity/metalness is reduced toward dielectric solar glass so driver, cabin depth and occupants remain visible without losing warm-sky specular response",
        ],
        "round9_visual_work": [
            "individual sliding side-window sashes are rebuilt at the outer upright-scan surface with broad textured body-colour structural pillars, geometric rubber perimeter seals, slim metal sash beads, horizontal meeting rails and separate transparent dusk-reflective glass panes, eliminating the continuous-black-band read while preserving door apertures and rig nodes",
            "destination-board artwork uses a wide aspect-correct 1536px canvas, larger high-contrast route numerals/English text, brighter trilingual lettering and a less destructive LED dot mask for 720p legibility without bloom",
            "repeating pale vertical UV/panel artifacts in the procedural livery atlas and micro-normal grooves are substantially reduced; seams/rivets are subtler and less cadence-perfect",
        ],
        "round10_visual_work": [
            "upper donor-scan sidewall primer/paint texels are rethemed with luminance-following colour so the repeating pale vertical scan banding no longer floats above the red, silver-blue or green liveries",
            "texture-only passenger cloth, skin, plates and trim retain dielectric scalar material factors instead of being forced through the opaque catch-all metal/roughness correction",
            "seated occupants use original procedural cloth weave/skin-grain textures, object-space UVs and rounded overlapping torso/shoulder/neck volumes for readable non-capsule material separation",
        ],
        "round11_visual_work": [
            "duplicated generic curved-coach front lamp clusters are removed from the playable Lanka shells; the retained compatibility light nodes are small optical cores rather than broad emissive rectangles",
            "quad round headlamps are rebuilt as recessed stamped buckets, rubber lips, concentric reflector rings, warm bulbs and correctly forward-convex fluted clear lenses",
            "layered scan/reflection/sash glazing opacity is reduced toward dielectric solar glass so seats, grab poles, cabin depth and occupants are visibly parallaxed instead of a uniform black sheet",
            "tires, wheel tubs, arch moldings and door edge seals use original procedural tread/sidewall scuff/road-dust rubber textures with object/cylindrical UVs rather than flat black plastic",
            "animated sliding doors sit on the actual outer scan/vinyl sheet metal and carry parented grab handles, latch plates, rubber edge seals and yellow step nosing while preserving Door_Front/Door_Rear node names and motion",
    "passenger-side livery vinyl is split around both sliding-door apertures so the moving leaves are never hidden by a static opaque decal plane",
    "crumpled photogrammetry around the front-left door/window corner is excised and replaced by the manufactured door, sash, valance and continuous body-colour cant-rail layers",
    "the crowned roof edge rolls down to meet that cant rail, and thin-sheet normals are no longer cancelled by duplicate reversed triangles, eliminating floating dark strip/roof-rack artifacts without reintroducing curved-coach roof pods",
            "painted sheet metal is now dielectric (low metallicness) and carries standards-based KHR_materials_clearcoat metadata where supported, avoiding metallic-plastic scalar hacks",
        ],
        "round12_visual_work": [
            "split-windshield construction is strengthened with layered deep rubber, a painted metal centre pillar, fasteners and thin inner metal beads so the authentic two-pane front remains legible at 720p",
            "destination pods receive a deeper bezel/sun hood, larger forward trilingual route face and clear protective lens while using the same original procedural Sinhala/Tamil/English artwork",
            "individual side-window rhythm is reinforced with slim muted-aluminium or restrained-brass vertical sash caps and split horizontal meeting rails; glazing alpha is slightly reduced to preserve interior parallax instead of collapsing to a continuous black band",
            "lower fronts gain separate rubber impact strips, bottom lips, corner steps and recessed bolt heads; decorated private buses receive original procedural brow jewels/scallops/bumper diamonds rather than copied reference stickers",
            "coach mirrors are corrected from deep sideways slabs into shallow black vertical pods with rear-facing split mirror glass, matching how a right-hand-drive Sri Lankan driver actually uses them",
            "painted sheet metal uses stronger standards-based clearcoat metadata with restrained roughness, keeping dielectric paint physically plausible under warm-sky illumination",
        ],
        "upright_lanka_shells": HYBRID_SHELL_METADATA,
        "outputs": {
            str((path if path.is_absolute() else REPO_ROOT / path).relative_to(REPO_ROOT)): {
                "sha256": sha256(path if path.is_absolute() else REPO_ROOT / path),
                "bytes": (path if path.is_absolute() else REPO_ROOT / path).stat().st_size,
                "theme": path.stem,
                "forward_plus_validation": (lambda gltf, full_path: {
                    "normal_primitives": sum(1 for mesh in gltf.meshes for prim in mesh.primitives if prim.attributes.NORMAL is not None),
                    "tangent_primitives": sum(1 for mesh in gltf.meshes for prim in mesh.primitives if prim.attributes.TANGENT is not None),
                    "primitive_count": sum(len(mesh.primitives) for mesh in gltf.meshes),
                    "required_nodes_present": all(req in {n.name or "" for n in gltf.nodes} for req in ["Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR", "Door_Front", "Door_Rear", "SteeringWheel"]),
                    "upright_lanka_shell_present": "CC0_Upright_Lanka_Ashok_Base_Shell" in {n.name or "" for n in gltf.nodes},
                    "rejected_curved_coach_shell_present": "Mint_Regional_Curved_Coach_Shell" in {n.name or "" for n in gltf.nodes},
                    "image_count": len(gltf.images),
                })(pygltflib.GLTF2().load(str(path if path.is_absolute() else REPO_ROOT / path)), path),
            } for path in outputs
        },
    }
    out = VEHICLE_DIR / "custom_bus_asset_manifest.json"
    out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return out


def main() -> None:
    outputs = [build_bus(theme) for theme in THEMES]
    manifest_path = write_custom_bus_manifest(outputs)
    for path in outputs:
        print(f"{path}: {path.stat().st_size} bytes")
    print(f"[custom buses] wrote {manifest_path}")


if __name__ == "__main__":
    main()
