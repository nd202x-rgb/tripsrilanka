#!/usr/bin/env python3
"""Generate three original, procedural modified Sri Lankan private buses.

Outputs high-detail sculpted GLB vehicles plus deterministic PBR/livery texture
sets.  The mesh construction intentionally follows the proven Ashok Leyland
Viking authoring contract in ``build_private_bus.py``: forward -Z, up +Y,
right-hand drive (+X), tire contact patches at Y=0, and bindable wheel/door /
light/steering node names.
"""
from __future__ import annotations

import math
import sys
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
        title="SILVER ARROW LUXURY",
        route_text="187 SILVER ARROW LUXURY",
        sub_text="කොළඹ - මීගමුව  |  கொழும்பு - நீர்கொழும்பு",
        sinhala_sub="කොළඹ - මීගමුව",
        tamil_sub="கொழும்பு - நீர்கொழும்பு",
        plate="SA-1871",
        seed=1871,
        # Physically plausible silver paint albedo: bright enough to read as
        # silver in golden-hour sun, but not a self-lit white blob under ACES.
        base_a=(166, 179, 194),
        base_b=(62, 77, 94),
        accent=(0, 190, 255),
        accent2=(0, 78, 255),
        accent3=(250, 252, 255),
        roof=(150, 163, 178),
        # Moderate metalness is deliberate: Godot GL Compatibility has weak
        # environment reflections, and very high metallic factors read as
        # charcoal rather than bright brushed silver.  The procedural striations
        # and chrome trim carry the metallic read while preserving diffuse lift.
        metallic=0.30,
        roughness=0.26,
        led_colors=((0, 240, 255), (255, 204, 40)),
    ),
    BusTheme(
        key="emerald_express_bus",
        title="EMERALD EXPRESS",
        route_text="240 EMERALD EXPRESS",
        sub_text="කොළඹ - ගම්පහ  |  கொழும்பு - கம்பஹா",
        sinhala_sub="කොළඹ - ගම්පහ",
        tamil_sub="கொழும்பு - கம்பஹா",
        plate="ND-8652",
        seed=2408,
        base_a=(34, 176, 88),
        base_b=(0, 82, 48),
        accent=(195, 0, 255),
        accent2=(255, 0, 156),
        accent3=(0, 235, 255),
        roof=(18, 120, 70),
        metallic=0.34,
        roughness=0.18,
        led_colors=((108, 255, 52), (220, 60, 255)),
    ),
    BusTheme(
        key="crimson_royal_bus",
        title="CRIMSON ROYAL SPECIAL",
        route_text="01 CRIMSON ROYAL SPECIAL",
        sub_text="කොළඹ - මීගමුව  |  கொழும்பு - நீர்கொழும்பு",
        sinhala_sub="කොළඹ - මීගමුව",
        tamil_sub="கொழும்பு - நீர்கொழும்பு",
        plate="NC-9901",
        seed=9901,
        base_a=(184, 22, 34),
        base_b=(82, 5, 13),
        accent=(252, 192, 44),
        accent2=(255, 92, 18),
        accent3=(10, 8, 8),
        roof=(116, 8, 18),
        metallic=0.34,
        roughness=0.26,
        led_colors=((255, 42, 20), (255, 196, 40)),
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
    arr += (coarse_n[:, :, None] * 4.2) + (fine[:, :, None] * 1.45)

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
    alpha = np.clip(low * streak_columns * 0.25, 0.0, 0.30)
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
            col = (30, 25, 20, int(rng.integers(12, 30)))
            draw.line([(x, y0), (x + int(rng.integers(-5, 6)), min(h, y0 + length))], fill=col, width=width)
            if k % 3 == 0:
                draw.line([(x + 1, y0 + 12), (x + 1, min(h, y0 + length // 2))], fill=(160, 132, 82, 15), width=1)

    # Paint chips and pin scratches concentrate along the lower panel edge and
    # vertical seams; tiny bright metal flecks keep them readable at 720p.
    for _ in range(260):
        x = int(rng.integers(8, w - 8))
        if rng.random() < 0.68:
            y = int(rng.integers(812, h - 12))
        else:
            y = int(rng.integers(470, 930))
            x = int(round(x / 256.0) * 256 + rng.integers(-5, 6)) % w
        rw = float(rng.uniform(0.7, 2.7)); rh = float(rng.uniform(0.5, 1.8))
        dark = (24, 22, 20, int(rng.integers(32, 82)))
        draw.ellipse([x - rw, y - rh, x + rw, y + rh], fill=dark)
        if rng.random() < .34:
            draw.point((x + 1, y), fill=(210, 214, 214, 95))
    for _ in range(95):
        x = int(rng.integers(0, w - 45)); y = int(rng.integers(430, 930))
        ln = int(rng.integers(8, 46))
        draw.line([(x, y), (x + ln, y + int(rng.integers(-2, 3)))], fill=(230, 230, 220, int(rng.integers(9, 27))), width=1)

    # Very broad warm/cool painted-metal tonal variation; avoids the perfectly
    # flat digital gradient while preserving livery legibility.
    arr = np.asarray(img).astype(np.float32)
    broad_x = np.sin((xx / w) * math.pi * 2.0 + .55) * 3.3
    broad_y = np.cos((yy / h) * math.pi * 1.5) * 2.0
    arr += (broad_x + broad_y)[:, :, None]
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
            ((170, 0, 255, 150), 720, 115, 82),
            ((255, 0, 150, 132), 655, 95, 58),
            ((0, 225, 255, 150), 785, 72, 27),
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
                col = (255, 0, 176, 135) if k % 2 else (0, 240, 255, 135)
                draw.ellipse([xx - radius, yy - radius, xx + radius, yy + radius], fill=col)
        # Purple/black lower contrast skirt and grille-color strips.
        draw.rectangle([0, 850, w, 940], fill=(45, 0, 70, 220))
        draw.rectangle([0, 840, w, 852], fill=(0, 235, 255, 235))
        text_col = (4, 42, 20)
        shadow_col = (232, 0, 255)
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
        draw.line([sx, 470, sx, 980], fill=(0, 0, 0, 72), width=2)
        for yy in range(520, 960, 54):
            draw.ellipse([sx - 2, yy - 2, sx + 2, yy + 2], fill=(245, 245, 245, 70))

    img = apply_paint_weathering(img, theme)
    path = out_dir / "livery_albedo.png"
    img.save(path, optimize=True)
    return img


def generate_led(theme: BusTheme, out_dir: Path) -> Image.Image:
    w, h = 1024, 256
    img = Image.new("RGB", (w, h), (3, 5, 9))
    draw = ImageDraw.Draw(img)
    c0, c1 = theme.led_colors
    draw.rounded_rectangle([4, 4, w - 4, h - 4], radius=12, fill=(4, 8, 12), outline=(42, 48, 56), width=8)
    number = "187" if "silver" in theme.key else ("240" if "emerald" in theme.key else "01")
    draw.rounded_rectangle([18, 18, 218, h - 18], radius=14, fill=(5, 14, 22), outline=c0, width=6)
    draw_centered_text(draw, 118, h // 2, number, load_font(FONT_SANS_BOLD, 82), c0, 2, tuple(max(0, v // 2) for v in c0))
    draw_centered_text(draw, 620, 76, theme.route_text, load_font(FONT_SANS_BOLD, 49), c1, 2, tuple(max(0, v // 3) for v in c1))
    # Genuine trilingual board: Sinhala glyphs via the Indic font plus real
    # Tamil Unicode glyphs via Noto Sans Tamil — never placeholder words.
    draw_trilingual_centered(
        draw, 620, 174,
        theme.sinhala_sub or "කොළඹ - මීගමුව",
        theme.tamil_sub or "கொழும்பு - நீர்கொழும்பு",
        c0, 1, (12, 12, 12), 34,
    )
    arr = np.asarray(img, dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    dot = (((xx % 6) < 4) & ((yy % 6) < 4)).astype(np.float32)[:, :, None]
    arr *= 0.55 + 0.45 * dot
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


def create_materials(theme: BusTheme, tex: dict[str, Image.Image]) -> dict[str, object]:
    m = {}
    m["livery"] = make_pbr_mat("BusLivery", image=tex["livery"], metallic=theme.metallic, roughness=theme.roughness)
    m["roof"] = make_pbr_mat("RoofPaint", rgba=theme.roof + (255,), metallic=theme.metallic * 0.7, roughness=theme.roughness + 0.08)
    m["chrome"] = make_pbr_mat("Chrome", rgba=(232, 238, 244, 255), metallic=0.92, roughness=0.13)
    m["alu"] = make_pbr_mat("BrushedAluminum", rgba=(190, 198, 206, 255), metallic=0.78, roughness=0.3)
    m["black"] = make_pbr_mat("BlackRubber", rgba=(24, 26, 30, 255), metallic=0.04, roughness=0.84)
    m["chassis"] = make_pbr_mat("ChassisDark", rgba=(30, 34, 40, 255), metallic=0.35, roughness=0.72)
    glass_rgb = (28, 64, 84, 128) if theme.key == "silver_arrow_bus" else ((28, 82, 72, 126) if theme.key == "emerald_express_bus" else (66, 30, 34, 126))
    m["glass"] = make_pbr_mat("PrivacyTintedGlass", rgba=glass_rgb, metallic=0.16, roughness=0.045, alpha_mode="BLEND", double_sided=True)
    m["rear_glass"] = make_pbr_mat("RearSmokedGlass", rgba=(9, 22, 30, 154), metallic=0.30, roughness=0.065, alpha_mode="BLEND", double_sided=True)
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
    m["tire"] = make_pbr_mat("TireRubber", rgba=(24, 26, 30, 255), roughness=0.86)
    m["rim"] = make_pbr_mat("PolishedWheelRim", rgba=(226, 232, 238, 255), metallic=0.58, roughness=0.30)
    hub_col = theme.accent2 if theme.key != "crimson_royal_bus" else (150, 88, 10)
    m["hub"] = make_pbr_mat("PaintedWheelHub", rgba=hub_col + (255,), metallic=0.65, roughness=0.3)
    m["drum"] = make_pbr_mat("BrakeDrumIron", rgba=(42, 44, 50, 255), metallic=0.55, roughness=0.68)
    if "curtain" in tex:
        m["curtain"] = make_pbr_mat("PleatedGreenCurtains", image=tex["curtain"], roughness=0.9, double_sided=True)
    if "crest" in tex:
        m["crest"] = make_pbr_mat("SpecialRoyalCrest", image=tex["crest"], metallic=.25, roughness=.32)
    return m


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
    tex = {
        "livery": generate_livery(theme, out_dir),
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
        elif mat.name in {"LEDDestinationBoard", "ThemeNeon", "ThemeNeonSecondary", "HeadlightEmissive", "AmberLamp", "RedTaillight"}:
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
    for node, mesh in bake_scene(src):
        # The custom RHD cockpit below supplies a correctly placed Sri Lankan
        # steering wheel; omit the source bus's opposite-side steering wheel.
        if "steering_wheel" in node.lower():
            continue
        raw_parts.append((node, mesh))

    mins = np.min(np.array([m.bounds[0] for _, m in raw_parts]), axis=0)
    maxs = np.max(np.array([m.bounds[1] for _, m in raw_parts]), axis=0)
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
        else:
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
    return faces + [list(reversed(f)) for f in faces]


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
    """Zero-thickness vinyl wrap whose lower edge curves around wheel arches.

    A rectangular wrap is visually convenient but physically wrong: it covers
    the detailed CC0 wheel wells and makes the bus look like a floating shell.
    This triangulated z/y sheet follows a circular arch contour, exposing the
    detailed tire/rim geometry while preserving the original procedural livery
    artwork as a paint/vinyl layer.
    """
    zs = np.linspace(z_min, z_max, 121)
    verts: list[list[float]] = []
    uv: list[list[float]] = []
    default_bottom = .60
    # Arch openings follow the rig-contract 0.50 m wheel radius / 0.50 m hub
    # height.  Keep the opening close to the tire: real bus wheel arches leave
    # only a narrow running clearance.  Oversized circular cutouts expose too
    # much black inner closure and make the wheel read as a pasted-on disc.
    arch_radius = .615
    wheel_center_y = .50
    for zz in zs:
        y_bottom = default_bottom
        for wz in wheel_zs:
            dz = abs(float(zz) - wz)
            if dz < arch_radius:
                arch_y = wheel_center_y + math.sqrt(arch_radius * arch_radius - dz * dz) + .018
                y_bottom = max(y_bottom, arch_y)
        for yy in (y_bottom, y_top):
            verts.append([side * x, yy, float(zz)])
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
    return mesh


def _sin_side_band(side: float, x: float, z0: float, z1: float, base_y: float, amp: float, phase: float,
                   width: float, samples: int = 28) -> trimesh.Trimesh:
    pts = []
    for i in range(samples):
        f = i / (samples - 1)
        zz = z0 + (z1 - z0) * f
        yy = base_y + amp * math.sin(f * math.pi * 2.15 + phase) + .10 * math.sin(f * math.pi * 5.0 + phase * .7)
        pts.append((zz, yy))
    return _side_band(side, x, pts, width)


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
        skin = _livery_skin_with_arch_cutouts(side, side_x + .010, -4.81, 4.79, 1.68, arch_zs, mats["livery"], flip)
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
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(tub_parts), mats["black"]), node_name="Wheel_Well_Inner_Tubs")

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
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(arch_parts), mats["black"]), node_name="Wheel_Arch_Rubber_Moldings")

    # Left/passenger-side compatibility door panels, kept slim and aligned to
    # the underlying detailed city-bus door apertures.
    for door_name, z0, z1 in (("Door_Front", -4.54, -3.76), ("Door_Rear", .58, 1.38)):
        zc, zl = (z0 + z1) * .5, z1 - z0
        door = trimesh.util.concatenate([
            make_chamfered_box(-side_x, 1.18, zc, .035, 1.15, zl, .018),
            make_box(-side_x, 2.12, z0 + .035, .045, .86, .055),
            make_box(-side_x, 2.12, z1 - .035, .045, .86, .055),
            make_box(-side_x, 2.55, zc, .045, .045, zl),
        ])
        scene.add_geometry(apply_side_livery_uv(door, mats["livery"], flip_u=False), node_name=door_name)
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([
            make_box(-side_x + .055, .49, zc, .17, .045, zl - .08),
            make_box(-side_x - .035, .65, zc, .17, .045, zl - .08),
        ]), mats["floor"]), node_name=f"{door_name}_Steps")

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
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([
        make_chamfered_box(-.74, .91, front_z - .035, .32, .17, .055, .028),
        make_chamfered_box(.74, .91, front_z - .035, .32, .17, .055, .028),
    ]), mats["headlight"]), node_name="Headlights")
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([
        make_chamfered_box(-.82, .93, rear_z + .025, .19, .27, .05, .022),
        make_chamfered_box(.82, .93, rear_z + .025, .19, .27, .05, .022),
        make_chamfered_box(0, 2.72, rear_z + .02, .46, .055, .035, .012),
    ]), mats["tail"]), node_name="Rear_Taillights")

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
        make_chamfered_box(.58, 1.28, front_z + .48, .92, .48, .42, .045),
        make_chamfered_box(.70, 1.63, front_z + .53, .70, .16, .34, .025),
        make_chamfered_box(-.30, 1.24, front_z + .52, .92, .42, .34, .04),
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

    # Neon cabin light rails visible through the detailed CC0 glazing.
    neon_a = trimesh.util.concatenate([
        make_cylinder_between(np.array([-.86, 2.67, -4.35]), np.array([-.86, 2.67, 4.45]), .018, 8),
        make_cylinder_between(np.array([.86, 2.67, -4.35]), np.array([.86, 2.67, 4.45]), .018, 8),
    ])
    neon_b = trimesh.util.concatenate([
        make_cylinder_between(np.array([-.42, 2.70, -4.25]), np.array([-.42, 2.70, 4.35]), .015, 8),
        make_cylinder_between(np.array([.42, 2.70, -4.25]), np.array([.42, 2.70, 4.35]), .015, 8),
    ])
    scene.add_geometry(apply_solid_mat(neon_a, mats["neon"]), node_name="Neon_Strip_Primary")
    scene.add_geometry(apply_solid_mat(neon_b, mats["neon2"]), node_name="Neon_Strip_Secondary")

    # Polished roof rails frame, rather than hide, the detailed CC0 roof pod.
    rails = []
    for side in (-1.0, 1.0):
        x = side * .89
        rails.append(make_cylinder_between(np.array([x, roof_y + .13, -3.55]), np.array([x, roof_y + .13, 4.38]), .020, 10))
        for zz in np.linspace(-3.50, 4.32, 8):
            rails.append(make_cylinder_between(np.array([x, roof_y - .03, zz]), np.array([x, roof_y + .14, zz]), .016, 8))
    for zz in (-3.50, -1.0, 1.5, 4.32):
        rails.append(make_cylinder_between(np.array([-.89, roof_y + .13, zz]), np.array([.89, roof_y + .13, zz]), .017, 8))
    scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(rails), mats["chrome"]), node_name="Roof_Luggage_Rails")


def _add_theme_cc0_decor(scene: trimesh.Scene, meta: dict[str, object], theme: BusTheme, mats: dict[str, object]) -> None:
    side_x = float(meta["side_x"]) + .018
    front_z = float(meta["front_z"]) - .045
    roof_y = float(meta["roof_y"])

    if theme.key == "silver_arrow_bus":
        path = [(4.62, .80), (3.35, .92), (1.82, 1.02), (.12, 1.14), (-1.62, 1.28), (-3.10, 1.39), (-4.42, 1.47)]
        trim = []
        glow = []
        for side in (-1.0, 1.0):
            trim.append(_side_band(side, side_x, path, .21))
            glow.append(_side_band(side, side_x + .006, path, .048))
            # forward arrowhead and a hot cyan edge tube
            trim.append(_side_triangle(side, side_x, (-4.76, 1.42), (-3.92, 1.77), (-3.92, 1.07)))
            pts = [np.array([side * (side_x + .012), y, z]) for z, y in path]
            glow.append(tube_polyline(pts, .0042, 8))
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(trim), make_pbr_mat("SilverArrowBlueVinyl", rgba=(0, 68, 232, 255), metallic=.46, roughness=.20)),
                           node_name="Electric_Blue_Arrow_Vinyl")
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(glow), make_pbr_mat("SilverArrowCyanPaint", rgba=(0, 82, 150, 255), metallic=.30, roughness=.34)), node_name="Lightning_Arrow_3D_Trim")
        # The front arrow artwork is baked into the textured vinyl; a raised
        # zigzag tube read as a vector sticker rather than painted bodywork.
        # Straight stainless rub rails above and below the window line.  The
        # previous sinusoidal scroll tubes read as vector squiggles rather than
        # manufactured trim; real bus brightwork follows the body sill lines.
        scrolls = []
        for side in (-1.0, 1.0):
            for ybase in (1.72, .72):
                pts = [np.array([side * (side_x + .008), ybase, -4.55]), np.array([side * (side_x + .008), ybase, 4.55])]
                scrolls.append(tube_polyline(pts, .0085, 6))
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(scrolls), mats["chrome"]), node_name="Stainless_Rub_Rails")
        fins = [make_chamfered_box(x, roof_y + .18, .35, .065, .09, 1.72, .022) for x in (-.66, 0, .66)]
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(fins), mats["chrome"]), node_name="Roof_Pod_Fins")

    elif theme.key == "emerald_express_bus":
        bands1, bands2, bands3 = [], [], []
        for side in (-1.0, 1.0):
            bands1.append(_sin_side_band(side, side_x, -4.62, 4.62, 1.12, .13, .15, .17))
            bands2.append(_sin_side_band(side, side_x + .005, -4.58, 4.58, 1.14, .11, 1.25, .085))
            bands3.append(_sin_side_band(side, side_x + .010, -4.54, 4.54, 1.18, .085, 2.40, .030))
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(bands1), make_pbr_mat("EmeraldMagentaAirbrush", rgba=(154, 0, 196, 255), metallic=.24, roughness=.27, emissive_factor=[.045, 0, .060])), node_name="Purple_Airbrush_Swooshes")
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(bands2), make_pbr_mat("EmeraldPinkAirbrush", rgba=(205, 0, 112, 255), metallic=.22, roughness=.27, emissive_factor=[.055, 0, .028])), node_name="Magenta_Airbrush_Swooshes")
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(bands3), make_pbr_mat("EmeraldTealPaint", rgba=(0, 154, 174, 255), metallic=.32, roughness=.26)), node_name="Cyan_Airbrush_Pinstripes")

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

    else:  # crimson_royal_bus
        gold, black = [], []
        for side in (-1.0, 1.0):
            base_path = [(-4.55, 1.00), (-3.25, 1.30), (-1.85, 1.10), (-.35, 1.42), (1.15, 1.12), (2.75, 1.38), (4.50, 1.15)]
            gold.append(_side_band(side, side_x, base_path, .22))
            black.append(_side_band(side, side_x + .006, [(z, y + .025) for z, y in base_path], .055))
            # Large layered triangular flame tongues pointing rearward; these
            # are intentionally bold enough to read in a 720p gameplay shot.
            # Flame feathering lives in the weathered baked livery texture;
            # large hard-edged 3D triangles read as vector decals in review.
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(gold), make_pbr_mat("RoyalGoldFlames", rgba=(235, 170, 32, 255), metallic=.58, roughness=.25, emissive_factor=[.025, .010, .001])), node_name="Gold_Flame_Livery_3D")
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(black), make_pbr_mat("BlackFlameCenters", rgba=(8, 6, 7, 255), metallic=.20, roughness=.30)), node_name="Black_Flame_Livery_3D")
        # Tiger stripes on the roof, genuine raised geometry.
        stripes = []
        for x in (-.70, -.35, 0, .35, .70):
            pts = [np.array([x * .72, roof_y + .16, -2.62]), np.array([x, roof_y + .20, -1.02]), np.array([x * .54, roof_y + .20, .76]), np.array([x * .92, roof_y + .16, 2.52])]
            stripes.append(tube_polyline(pts, .034 if x == 0 else .025, 8))
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate(stripes), mats["black"]), node_name="Roof_Tiger_Stripes")
        # Front crest, crown and glowing red brow accent.
        crest_face = make_box(0, 1.43, front_z - .018, .40, .34, .009)
        scene.add_geometry(apply_front_back_uv(crest_face, mats["crest"], -.20, .20, 1.26, 1.60, True), node_name="Special_Royal_Crest_Badge")
        crown = trimesh.util.concatenate([
            make_box(-.12, 1.74, front_z - .01, .07, .11, .025), make_box(0, 1.78, front_z - .01, .07, .17, .025),
            make_box(.12, 1.74, front_z - .01, .07, .11, .025), make_box(0, 1.65, front_z - .01, .34, .052, .025),
        ])
        flames = trimesh.util.concatenate([
            tube_polyline([np.array([-.93, .95, front_z]), np.array([-.58, 1.15, front_z]), np.array([-.24, 1.00, front_z]), np.array([.02, 1.20, front_z])], .018, 8),
            tube_polyline([np.array([.93, .95, front_z]), np.array([.58, 1.15, front_z]), np.array([.24, 1.00, front_z]), np.array([-.02, 1.20, front_z])], .018, 8),
        ])
        scene.add_geometry(apply_solid_mat(trimesh.util.concatenate([crown, flames]), make_pbr_mat("RoyalGold", rgba=(245, 184, 38, 255), metallic=.78, roughness=.22, emissive_factor=[.16, .07, .005])), node_name="Royal_Crest_And_Gold_Flame_Trim")
        brow = trimesh.util.concatenate([
            make_cylinder_between(np.array([-1.00, 2.54, front_z + .16]), np.array([1.00, 2.54, front_z + .16]), .021, 10),
            make_box(0, 2.51, front_z + .16, 2.00, .032, .025),
        ])
        scene.add_geometry(apply_solid_mat(brow, mats["tail"]), node_name="Red_Brow_Accent_Lights")


def _patch_cc0_bus_materials(path: Path, theme: BusTheme) -> None:
    gltf = pygltflib.GLTF2().load(str(path))
    base_rgb = [theme.base_a[0] / 255, theme.base_a[1] / 255, theme.base_a[2] / 255, 1.0]
    roof_rgb = [theme.roof[0] / 255, theme.roof[1] / 255, theme.roof[2] / 255, 1.0]
    for mat in gltf.materials:
        name = mat.name or ""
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
                pbr.metallicFactor = .32; pbr.roughnessFactor = .25
            else:
                pbr.metallicFactor = min(.62, max(.34, theme.metallic + .12))
                pbr.roughnessFactor = max(.15, theme.roughness - .03)
        elif name in {"trim_matte_body", "trim_gloss_body"} and theme.key == "silver_arrow_bus":
            # The city-bus donor uses large black exterior masks around the
            # windshield and lower fascia.  In GL Compatibility those masks made
            # Silver Arrow read as a charcoal bus despite its silver paint.
            # Regrade exterior trim (not interior trim or panel gaps) to layered
            # graphite/chrome silver, retaining black panel gaps for depth.
            if name == "trim_matte_body":
                pbr.baseColorFactor = [.34, .39, .44, 1.0]
                pbr.metallicFactor = .24; pbr.roughnessFactor = .38
            else:
                pbr.baseColorFactor = [.58, .64, .70, 1.0]
                pbr.metallicFactor = .38; pbr.roughnessFactor = .23
        elif name in {"roof_paint_body", "roof_paint"}:
            pbr.baseColorFactor = roof_rgb; pbr.metallicFactor = theme.metallic; pbr.roughnessFactor = theme.roughness + .05
        elif name == "glass":
            # Dark, low-roughness glazing with substantial transparency.  The
            # prior 56%-alpha blue-grey sheet became a pale opaque windshield
            # under even mild showcase fill; this tuning preserves specular
            # reflections while allowing seats, poles, curtains and the RHD cab
            # to remain visible through the glass.
            pbr.baseColorFactor = [.12, .24, .31, .38]
            pbr.metallicFactor = .22; pbr.roughnessFactor = .028
            mat.alphaMode = "BLEND"; mat.doubleSided = True
        elif name in {"light_front_body", "lamp_amber_body", "lamp_red_body", "light_rear_body"}:
            pbr.roughnessFactor = .08
            mat.emissiveFactor = {"light_front_body": [.85, .82, .62], "lamp_amber_body": [.9, .32, .02], "lamp_red_body": [.75, .015, .01], "light_rear_body": [.8, .02, .015]}[name]
        elif name in {"rim_paint", "rim_machined"}:
            # Polished but not mirror-flat: moderate metalness/roughness plus
            # the inset/scaled rim geometry preserves a readable rubber sidewall.
            pbr.metallicFactor = .58
            pbr.roughnessFactor = .32
        elif name in {"reflector_body", "mirror_glass"}:
            pbr.metallicFactor = max(.75, pbr.metallicFactor or 0); pbr.roughnessFactor = min(.26, pbr.roughnessFactor or .3)
        elif name == "PrivacyTintedGlass":
            mat.alphaMode = "BLEND"; mat.doubleSided = True
        elif name in {"LEDDestinationBoard", "ThemeNeon", "ThemeNeonSecondary", "HeadlightEmissive", "AmberLamp", "RedTaillight"}:
            defaults = {
                "LEDDestinationBoard": [1, 1, 1], "HeadlightEmissive": [.95, .9, .72],
                "AmberLamp": [.9, .43, .03], "RedTaillight": [.9, .05, .04],
            }
            mat.emissiveFactor = defaults.get(name, [v / 255 for v in theme.accent])
    gltf.save(str(path))


# Active implementation: CC0 derivative + original Sri Lankan customization.
def build_bus(theme: BusTheme) -> Path:
    out_dir = TEXTURE_ROOT / theme.key
    out_dir.mkdir(parents=True, exist_ok=True)
    VEHICLE_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[custom buses] generating original livery/PBR textures for {theme.key}")
    tex = {
        "livery": generate_livery(theme, out_dir),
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

    print(f"[custom buses] normalizing CC0 high-detail city-bus core for {theme.key}")
    scene, meta = _normalized_cc0_city_bus()
    _add_common_cc0_customization(scene, meta, theme, mats)
    _add_theme_cc0_decor(scene, meta, theme, mats)

    model_path = VEHICLE_DIR / f"{theme.key}.glb"
    scene.export(str(model_path), file_type="glb")
    _patch_cc0_bus_materials(model_path, theme)
    print(f"[custom buses] exported CC0 derivative {model_path}")
    return model_path


def main() -> None:
    outputs = [build_bus(theme) for theme in THEMES]
    for path in outputs:
        print(f"{path}: {path.stat().st_size} bytes")


if __name__ == "__main__":
    main()
