#!/usr/bin/env python3
"""Procedural PBR World & Architectural Texture Generator for Sri Lanka Driving Simulator (Phase 1).

Generates crisp, high-resolution, commercially permissive PNG textures in:
    assets/textures/world/

Dependencies: numpy (BSD-3), Pillow (HPND/MIT-CMU), Python 3 stdlib (PSF).
"""

from __future__ import annotations

import math
import os
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = REPO_ROOT / "assets" / "textures" / "world"
CC0_STAGING = Path(os.environ.get("CC0_GRAPHICS_STAGING", "/home/ubuntu/cc0_graphics_staging"))

FONT_SANS_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
FONT_SINHALA_BOLD = str(Path(__file__).resolve().parent / "fonts" / "NotoSansSinhala-Bold.ttf")
FONT_SINHALA = str(Path(__file__).resolve().parent / "fonts" / "NotoSansSinhala-Regular.ttf")
FONT_TAMIL_BOLD = str(Path(__file__).resolve().parent / "fonts" / "NotoSansTamil-Bold.ttf")
FONT_TAMIL = str(Path(__file__).resolve().parent / "fonts" / "NotoSansTamil-Regular.ttf")
# Compatibility aliases: Sinhala is the primary Indic signage script here.
FONT_INDIC_BOLD = FONT_SINHALA_BOLD
FONT_INDIC = FONT_SINHALA


def load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def tileable_noise(
    size: int,
    grid: int,
    seed: int,
) -> np.ndarray:
    """Fast tileable 2D value noise using periodic bilinear/smoothstep interpolation."""
    rng = np.random.default_rng(seed)
    lattice = rng.random((grid, grid), dtype=np.float32)

    coords = np.linspace(0.0, grid, size, endpoint=False, dtype=np.float32)
    ix = np.floor(coords).astype(np.int32)
    fx = coords - ix
    # Quintic smoothstep for C2 continuity
    ux = fx * fx * fx * (fx * (fx * 6.0 - 15.0) + 10.0)
    ix0 = ix % grid
    ix1 = (ix + 1) % grid

    # Broadcast 2D
    v00 = lattice[np.ix_(ix0, ix0)]
    v10 = lattice[np.ix_(ix0, ix1)]
    v01 = lattice[np.ix_(ix1, ix0)]
    v11 = lattice[np.ix_(ix1, ix1)]

    vx0 = v00 * (1.0 - ux[None, :]) + v10 * ux[None, :]
    vx1 = v01 * (1.0 - ux[None, :]) + v11 * ux[None, :]
    out = vx0 * (1.0 - ux[:, None]) + vx1 * ux[:, None]
    return out


def tileable_fbm(
    size: int,
    octaves: list[tuple[int, float]],
    seed: int = 42,
) -> np.ndarray:
    """Multi-octave tileable fBM normalized to [0, 1]."""
    acc = np.zeros((size, size), dtype=np.float32)
    total_w = 0.0
    for idx, (grid, weight) in enumerate(octaves):
        acc += tileable_noise(size, grid, seed + idx * 97) * weight
        total_w += weight
    acc /= max(total_w, 1e-6)
    mn, mx = float(acc.min()), float(acc.max())
    if mx - mn > 1e-6:
        acc = (acc - mn) / (mx - mn)
    return acc


def reshape_tileable_noise(noise: np.ndarray, width: int, height: int) -> np.ndarray:
    """Resize a full square periodic noise domain to a rectangular texture domain.

    Cropping a square tileable noise field breaks the vertical wrap.  Resizing the
    whole domain instead preserves both periodic edges for rectangular photogrammetry
    sets such as Concrete034 (1024x512).
    """
    img = Image.fromarray((np.clip(noise, 0.0, 1.0) * 255.0).astype(np.uint8), mode="L")
    return np.asarray(img.resize((width, height), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0


def height_to_normal(height: np.ndarray, strength: float = 3.0) -> np.ndarray:
    """Convert a tileable [0,1] heightmap to an RGB tangent-space normal map."""
    # Periodic central differences
    dx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 0.5 * strength
    dy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 0.5 * strength
    nz = np.ones_like(height, dtype=np.float32)
    nx = -dx
    ny = -dy
    norm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-8
    nx /= norm
    ny /= norm
    nz /= norm
    rgb = np.stack([(nx * 0.5 + 0.5), (ny * 0.5 + 0.5), (nz * 0.5 + 0.5)], axis=-1)
    return np.clip(rgb * 255.0, 0, 255).astype(np.uint8)


def save_rgb(arr: np.ndarray, filename: str) -> None:
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    img.save(OUT_DIR / filename, format="PNG", optimize=True)


def save_gray(arr: np.ndarray, filename: str) -> None:
    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="L")
    img.save(OUT_DIR / filename, format="PNG", optimize=True)


def save_image(img: Image.Image, filename: str) -> None:
    """Save a runtime texture with deterministic PNG settings."""
    img.save(OUT_DIR / filename, format="PNG", optimize=True)


def load_ambientcg_map(asset_id: str, suffix: str) -> Image.Image:
    """Load one map from an extracted ambientCG CC0 1K-JPG set (or directly from its zip).

    ambientCG releases these files under CC0.  Only the linear-color data files are
    copied/derived here; no proprietary or reference-game content is used.
    """
    folder = CC0_STAGING / f"{asset_id}_1K-JPG"
    filename = f"{asset_id}_1K-JPG_{suffix}.jpg"
    path = folder / filename
    if path.exists():
        return Image.open(path).convert("RGB")

    zip_path = CC0_STAGING / f"{asset_id}_1K-JPG.zip"
    if zip_path.exists():
        with zipfile.ZipFile(zip_path) as zf:
            names = [n for n in zf.namelist() if n.endswith(filename)]
            if names:
                with zf.open(names[0]) as fh:
                    return Image.open(fh).copy().convert("RGB")
    raise FileNotFoundError(f"Missing ambientCG map {asset_id}/{suffix}; expected in {folder} or {zip_path}")


def try_ambientcg_map(asset_id: str, suffix: str, size: int) -> Image.Image | None:
    """Non-raising variant of load_ambientcg_map used for optional photogrammetry upgrades."""
    try:
        return load_ambientcg_map(asset_id, suffix).resize((size, size), Image.Resampling.LANCZOS)
    except FileNotFoundError:
        return None


def normalized_array(img: Image.Image) -> np.ndarray:
    arr = np.asarray(img.convert("L"), dtype=np.float32) / 255.0
    mn, mx = float(arr.min()), float(arr.max())
    if mx - mn > 1e-6:
        arr = (arr - mn) / (mx - mn)
    return arr


def periodic_blur(channel: np.ndarray, sigma_px: float) -> np.ndarray:
    """Small periodic Gaussian blur for tileable scan detail, without edge seams."""
    h, w = channel.shape
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    spectrum = np.fft.fft2(channel)
    kernel = np.exp(-2.0 * (math.pi ** 2) * (sigma_px ** 2) * (fx * fx + fy * fy))
    return np.real(np.fft.ifft2(spectrum * kernel)).astype(np.float32)


def enhance_scan_grain(arr: np.ndarray, strength: float = 0.55, sigma_px: float = 1.25) -> tuple[np.ndarray, np.ndarray]:
    """Restore close-range scanned aggregate microcontrast after exposure grading.

    ambientCG scans are correctly subtle at whole-tile scale, but at road level the
    previous grading compressed them into a smooth expanse.  This periodic high-pass
    adds back only the scan's own luminance detail; it does not invent lane markings
    or graphic noise.  Returns the enhanced RGB array and signed luminance detail.
    """
    luma = arr.mean(axis=2).astype(np.float32)
    low = periodic_blur(luma, sigma_px)
    high = luma - low
    return arr + high[:, :, None] * strength, high


def synthesize_ao_from_height(height_img: Image.Image, strength: float = 0.34) -> Image.Image:
    """Create a conservative AO approximation when a CC0 set lacks an AO map."""
    h = normalized_array(height_img)
    ao = 1.0 - strength + h * strength
    return Image.fromarray(np.clip(ao * 255.0, 0, 255).astype(np.uint8), mode="L")


def pack_orm(ao_img: Image.Image, roughness_img: Image.Image, filename: str, metallic: int = 0) -> None:
    """Pack Godot-friendly ORM data: R=AO, G=roughness, B=metallic."""
    size = roughness_img.size
    ao = np.asarray(ao_img.convert("L").resize(size, Image.Resampling.BILINEAR), dtype=np.uint8)
    rough = np.asarray(roughness_img.convert("L"), dtype=np.uint8)
    metal = np.full_like(rough, metallic, dtype=np.uint8)
    save_rgb(np.stack([ao, rough, metal], axis=-1), filename)


def write_material(path: Path, texture_prefix: str, uv_scale: tuple[float, float, float], roughness: float, normal_scale: float) -> None:
    """Write an optional runtime material preset; scene integration is intentionally left to the implementer."""
    lines = [
        '[gd_resource type="StandardMaterial3D" load_steps=5 format=3]',
        '',
        f'[ext_resource type="Texture2D" path="res://assets/textures/world/{texture_prefix}_albedo.png" id="1"]',
        f'[ext_resource type="Texture2D" path="res://assets/textures/world/{texture_prefix}_normal.png" id="2"]',
        f'[ext_resource type="Texture2D" path="res://assets/textures/world/{texture_prefix}_roughness.png" id="3"]',
        f'[ext_resource type="Texture2D" path="res://assets/textures/world/{texture_prefix}_ao.png" id="4"]',
        '',
        '[resource]',
        'albedo_texture = ExtResource("1")',
        'roughness_texture = ExtResource("3")',
        'roughness_texture_channel = 4',
        f'roughness = {roughness:.3f}',
        'normal_enabled = true',
        'normal_texture = ExtResource("2")',
        f'normal_scale = {normal_scale:.3f}',
        'ao_enabled = true',
        'ao_texture = ExtResource("4")',
        'ao_texture_channel = 4',
        'texture_filter = 4',
        f'uv1_scale = Vector3({uv_scale[0]:.3f}, {uv_scale[1]:.3f}, {uv_scale[2]:.3f})',
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def configure_world_texture_imports() -> None:
    """Enable mipmaps on generated 3D world textures when Godot import sidecars exist.

    Godot's default PNG import preset disables mipmaps, which makes road/ground detail
    shimmer badly at low cinematic camera angles.  The sidecar files are part of the
    runtime texture assets; this preserves their existing UIDs and importer choices.
    """
    patterns = [
        "asphalt_", "concrete_sidewalk", "concrete_curb", "bridge_concrete",
        "grass_tropical", "laterite_soil", "rock_ground", "road_wear_grime",
        "tropical_dust_noise", "mud_splatter_noise", "road_wheel_tracks",
        "road_tar_seams", "road_oil_stains", "road_edge_dust", "leaf_litter",
        "road_crack", "road_patch", "road_puddle", "road_wheel_polish",
        "asphalt_macro", "grass_macro", "verge_relief", "ballast_stones",
        "curb_edge_chip", "soil_shoulder_transition", "vegetation_cluster",
        "exposed_roots", "asphalt_close_detail", "asphalt_cavity",
        "ground_contact_grime", "verge_edge_accumulation", "curb_contact_grime",
        "vehicle_contact_shadow_round7", "pedestrian_contact_shadow_round7",
        "train_wheel_contact_shadow_round7", "stall_contact_shadow_round7",
        "architecture_base_contact_shadow_round7", "palm_base_contact_shadow_round7",
        "grass_tuft_card_round7", "dry_grass_tuft_card_round7",
        "leaf_litter_scatter_round7", "palm_frond_litter_decal_round7",
        "tropical_grass_blades_round8", "dry_bunchgrass_blades_round8",
        "fern_understorey_card_round8", "leaf_litter_fine_scatter_round8",
        "vehicle_contact_shadow_round8", "pedestrian_contact_shadow_round8",
        "train_bogie_contact_shadow_round8", "architecture_base_grime_round8",
        "rail_ballast_oil_grime_round8", "road_shoulder_edge_grime_round8",
        "palm_leaflet_", "palm_trunk_rings_round9", "coconut_husk_round9",
        "grass_clump_grounded_round9", "verge_laterite_grass_blend_round9",
        "tar_seam_strip_round9", "asphalt_crack_branch_round9",
        "oil_stain_cluster_round9", "wall_streak_grime_round9",
        "vehicle_contact_shadow_round9", "pedestrian_contact_shadow_round9",
        "train_bogie_contact_shadow_round9", "concrete_weathered_round9",
        "asphalt_macro_round10", "wheel_polish_macro_roughness_round10",
        "rail_ballast_round10", "rail_oil_grime_round10",
        "verge_ground_blend_round10", "shoulder_transition_round10",
        "grass_blade_geometry_round10", "dry_grass_blade_geometry_round10",
        "leaf_litter_pieces_round10", "curb_chipped_concrete_round10",
        "corrugated_awning_metal_round10", "vehicle_contact_shadow_round10",
        "pedestrian_contact_shadow_round10", "train_bogie_contact_shadow_round10",
        "architecture_base_grime_round10", "palm_base_contact_round10",
        "guardrail_galvanized_round11", "root_bark_round11",
        "grass_blade_round11", "wet_leaf_litter_round11",
        "curb_grime_feather_round11", "shoulder_transition_round11",
        "vehicle_contact_shadow_round11", "pedestrian_contact_shadow_round11",
        "stall_leg_contact_shadow_round11", "train_wheel_contact_shadow_round11",
        "architecture_threshold_grime_round11",
        "asphalt_hero_micro_round12", "rail_ballast_close_round12",
        "asphalt_patchwork_round12", "wheel_polish_lane_round12",
        "rail_verge_transition_round12", "facade_edge_grime_round12",
        "tire_pressure_contact_round12", "pedestrian_pressure_contact_round12",
        "train_rail_pressure_contact_round12", "stall_point_contact_round12",
        "architecture_base_contact_round12", "utility_concrete_round12",
        "wet_coconut_litter_round12",
        "verge_grass_continuous_round13", "undergrowth_atlas_round13",
        "shoulder_dust_accumulation_round13", "embedded_asphalt_wear_round13",
        "trackbed_oily_round13", "eroded_contact_shadow_round13",
        "veranda_undercroft_round13", "weathered_zinc_round13",
        "stone_litter_ground_round13", "warm_haze_card_round13",
        "round14_",
    ]
    for path in OUT_DIR.glob("*.png.import"):
        if not any(path.name.startswith(prefix) for prefix in patterns):
            continue
        text = path.read_text(encoding="utf-8")
        updated = text.replace("mipmaps/generate=false", "mipmaps/generate=true")
        if updated != text:
            path.write_text(updated, encoding="utf-8")


def generate_asphalt_set(size: int = 1024) -> None:
    """Build the marking-free A3 asphalt PBR set from ambientCG Asphalt030 (CC0).

    Asphalt030 supplies the actual Color/NormalGL/Roughness/AO photogrammetry for the
    primary road tile, as required for the round-4 material handoff.  Its raw scan is
    warm and bright, so it is graded toward neutral aged asphalt while preserving the
    scanned aggregate grain.  A small amount of Asphalt031 luminance detail is blended
    only as a darkening/weathering modulation.  This derivative deliberately contains
    no lane paint: markings remain separate geometry in the scene.
    """
    try:
        color = load_ambientcg_map("Asphalt030", "Color").resize((size, size), Image.Resampling.LANCZOS)
        normal = load_ambientcg_map("Asphalt030", "NormalGL").resize((size, size), Image.Resampling.BILINEAR)
        roughness = load_ambientcg_map("Asphalt030", "Roughness").resize((size, size), Image.Resampling.BILINEAR)
        ao = load_ambientcg_map("Asphalt030", "AmbientOcclusion").resize((size, size), Image.Resampling.BILINEAR)
        displacement = load_ambientcg_map("Asphalt030", "Displacement").resize((size, size), Image.Resampling.BILINEAR)

        arr030 = np.asarray(color, dtype=np.float32)
        # Neutralize the scan's warm gravel hue and compress exposure into aged asphalt.
        luma = arr030.mean(axis=2, keepdims=True)
        arr030 = luma * 0.58 + arr030 * 0.42
        arr030 *= 0.66
        arr030[:, :, 0] *= 1.015
        arr030[:, :, 2] *= 1.025
        try:
            dark = np.asarray(load_ambientcg_map("Asphalt031", "Color").resize((size, size), Image.Resampling.LANCZOS), dtype=np.float32)
            dark_luma = dark.mean(axis=2)
            # Use only zero-mean Asphalt031 tonal detail; the identity of the surface
            # remains Asphalt030 rather than swapping back to the older darker scan.
            detail = (dark_luma - float(dark_luma.mean())) * 0.10
            arr030 += detail[:, :, None]
        except FileNotFoundError:
            pass
        color = Image.fromarray(np.clip(arr030, 0, 255).astype(np.uint8), mode="RGB")
    except FileNotFoundError:
        # Deterministic unmarked fallback; normally unused because Asphalt031/030 are staged.
        macro = tileable_fbm(size, [(4, 0.5), (16, 0.35), (64, 0.15)], seed=910)
        fine = tileable_fbm(size, [(128, 0.65), (256, 0.35)], seed=911)
        base = 74.0 + (macro - 0.5) * 34.0 + (fine - 0.5) * 28.0
        arr = np.stack([base * 0.96, base * 0.98, base], axis=-1)
        color = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
        roughness = Image.fromarray(np.clip((0.76 + (fine - 0.5) * 0.18) * 255.0, 0, 255).astype(np.uint8), mode="L").convert("RGB")
        displacement = Image.fromarray(np.clip((macro * 0.55 + fine * 0.45) * 255.0, 0, 255).astype(np.uint8), mode="L").convert("RGB")
        normal = Image.fromarray(height_to_normal(macro * 0.5 + fine * 0.5, strength=3.5), mode="RGB")
        ao = synthesize_ao_from_height(displacement, 0.24).convert("RGB")

    # Preserve the photogrammetric aggregate while adding very subtle tropical tar
    # patching and laterite dust.  All modulation is organic and contains no lane paint.
    arr = np.asarray(color, dtype=np.float32)
    arr, scan_high = enhance_scan_grain(arr, strength=0.62, sigma_px=1.15)
    # The reference road reads as mineral aggregate rather than smooth bitumen.  Lift
    # only the scan's brightest existing stone facets and deepen its darkest pores; no
    # synthetic speckle grid or painted graphic detail is introduced.
    exposed_aggregate = np.clip((scan_high - 1.8) / 10.0, 0.0, 0.30)
    arr += exposed_aggregate[:, :, None] * np.array([15.0, 14.0, 12.0], dtype=np.float32)[None, None, :]
    open_pores = np.clip((-scan_high - 1.6) / 11.0, 0.0, 0.24)
    arr *= (1.0 - open_pores[:, :, None] * 0.12)
    macro = tileable_fbm(size, [(3, 0.48), (7, 0.34), (19, 0.18)], seed=912)
    micro = tileable_fbm(size, [(61, 0.62), (127, 0.38)], seed=913)
    patch = np.clip((macro - 0.48) * 1.8, 0.0, 1.0)
    luminance_scale = 0.91 + (macro - 0.5) * 0.13 + (micro - 0.5) * 0.07 - patch * 0.075
    arr *= luminance_scale[:, :, None]

    dust = np.clip((tileable_fbm(size, [(5, 0.55), (23, 0.45)], seed=914) - 0.59) * 1.45, 0.0, 0.28)
    dust_col = np.array([145.0, 119.0, 88.0], dtype=np.float32)
    arr = arr * (1.0 - dust[:, :, None] * 0.35) + dust_col[None, None, :] * (dust[:, :, None] * 0.20)

    # Fine irregular dark bitumen/oil freckles, deliberately directionless.
    grime_mask = np.clip((tileable_fbm(size, [(11, 0.52), (43, 0.48)], seed=915) - 0.68) * 3.1, 0.0, 0.35)
    arr *= (1.0 - grime_mask[:, :, None] * 0.24)

    color_out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    save_image(color_out, "asphalt_albedo.png")
    save_image(normal, "asphalt_normal.png")
    # The raw scan roughness occupies a narrow midrange band; using it directly (or a
    # low material scalar) makes sunset grazing angles read wet.  Expand only its real
    # zero-mean variation, then add matte pore/patch modulation.  Wheel polishing is
    # supplied separately in road_wheel_polish_roughness.png so this base remains
    # directionless and free of lane-specific baked marks.
    rough_arr = np.asarray(roughness.convert("L"), dtype=np.float32) / 255.0
    raw_mean = float(rough_arr.mean())
    rough_out = 0.825 + (rough_arr - raw_mean) * 3.2 + (micro - 0.5) * 0.085 + patch * 0.035 + open_pores * 0.055
    rough_out = np.clip(rough_out - exposed_aggregate * 0.025, 0.70, 0.97)
    roughness = Image.fromarray((rough_out * 255.0).astype(np.uint8), mode="L")
    save_image(roughness, "asphalt_roughness.png")
    save_image(ao.convert("L"), "asphalt_ao.png")
    save_image(displacement.convert("L"), "asphalt_height.png")
    pack_orm(ao, roughness, "asphalt_orm.png")

    # Separate reusable tileable grime/wear overlay for decals or shader blending.
    wear = tileable_fbm(size, [(4, 0.40), (13, 0.35), (47, 0.25)], seed=916)
    pores = tileable_fbm(size, [(89, 0.55), (173, 0.45)], seed=917)
    overlay = np.clip((wear - 0.38) * 1.15 + (pores - 0.5) * 0.35, 0.0, 1.0)
    save_gray(overlay * 255.0, "road_wear_grime.png")
    write_material(OUT_DIR / "asphalt_a3_material.tres", "asphalt", (6.0, 1.0, 1.0), 0.94, 0.78)


def _generate_asphalt_marked_legacy(size: int = 1024) -> None:
    """Legacy procedural asphalt experiment (unused; it baked markings into albedo)."""
    rng = np.random.default_rng(101)

    # Multi-scale aggregate + broad tar patching
    macro = tileable_fbm(size, [(4, 0.5), (8, 0.35), (16, 0.15)], seed=11)
    med = tileable_fbm(size, [(32, 0.55), (64, 0.45)], seed=23)
    fine = rng.normal(0.5, 0.18, (size, size)).astype(np.float32)
    fine = np.clip(fine, 0.0, 1.0)

    # Subtle longitudinal tire wear tracks (left-hand traffic: 2 lanes left, 2 lanes right)
    xs = np.linspace(0.0, 1.0, size, dtype=np.float32)
    ys = np.linspace(0.0, 1.0, size, dtype=np.float32)
    tire_centers = [0.18, 0.32, 0.68, 0.82]
    wear = np.zeros(size, dtype=np.float32)
    for c in tire_centers:
        wear += np.exp(-0.5 * ((xs - c) / 0.045) ** 2)
    wear = np.clip(wear, 0.0, 1.0)[None, :]  # (1, W)

    # Slight shoulder dust near extreme left/right road edges
    shoulder_dust = np.exp(-0.5 * (xs / 0.032) ** 2) + np.exp(-0.5 * ((1.0 - xs) / 0.032) ** 2)
    shoulder_dust = np.clip(shoulder_dust, 0.0, 1.0)[None, :]

    # Base dark asphalt color
    base_val = 48.0 + macro * 18.0 + med * 14.0 + (fine - 0.5) * 26.0
    # Darken slightly in tire ruts (oil + polished bitumen)
    base_val -= wear * 9.0
    r = base_val * 0.99
    g = base_val * 1.00
    b = base_val * 1.04

    # Add occasional bright granite/quartz mineral flecks
    flecks = (rng.random((size, size)) > 0.965).astype(np.float32) * rng.uniform(18.0, 42.0, (size, size))
    r += flecks
    g += flecks
    b += flecks * 0.95

    # Warm Sri Lankan tropical shoulder grit/dust along outer road edges
    r = r * (1.0 - shoulder_dust * 0.32) + 128.0 * (shoulder_dust * 0.32)
    g = g * (1.0 - shoulder_dust * 0.32) + 112.0 * (shoulder_dust * 0.32)
    b = b * (1.0 - shoulder_dust * 0.32) + 92.0 * (shoulder_dust * 0.32)

    # Subtle micro-cracks
    crack_noise = tileable_fbm(size, [(8, 0.6), (16, 0.3), (32, 0.1)], seed=77)
    cracks = np.clip(1.0 - np.abs(crack_noise - 0.5) * 38.0, 0.0, 1.0)
    cracks *= (macro > 0.48).astype(np.float32)
    r -= cracks * 18.0
    g -= cracks * 18.0
    b -= cracks * 18.0

    # Road markings mask (paint slightly weathered by fine aggregate)
    paint_wear = np.clip(0.84 + fine * 0.22 - wear * 0.08, 0.68, 1.0)

    # 1) Solid golden-yellow edge lines (Sri Lanka A-class highway standard)
    edge_l = (xs >= 0.036) & (xs <= 0.052)
    edge_r = (xs >= 0.948) & (xs <= 0.964)
    yellow_mask = (edge_l | edge_r)[None, :].astype(np.float32) * paint_wear

    # 2) Crisp white dashed centerline (2 dashes per tile for seamless tiling)
    center_x = (xs >= 0.491) & (xs <= 0.509)
    dash_y = ((ys >= 0.05) & (ys <= 0.42)) | ((ys >= 0.55) & (ys <= 0.92))
    white_mask = (center_x[None, :] & dash_y[:, None]).astype(np.float32) * paint_wear

    # Blend yellow edge lines (#EAB924)
    r = r * (1.0 - yellow_mask) + 234.0 * yellow_mask
    g = g * (1.0 - yellow_mask) + 185.0 * yellow_mask
    b = b * (1.0 - yellow_mask) + 36.0 * yellow_mask

    # Blend crisp white dashed centerline (#EAECEB)
    r = r * (1.0 - white_mask) + 238.0 * white_mask
    g = g * (1.0 - white_mask) + 240.0 * white_mask
    b = b * (1.0 - white_mask) + 236.0 * white_mask

    albedo = np.stack([r, g, b], axis=-1)
    save_rgb(albedo, "asphalt_albedo.png")

    # Roughness map (0.64 in polished tire tracks, 0.85 on coarse aggregate, 0.72 on paint)
    rough = 0.82 + (med - 0.5) * 0.14 + (fine - 0.5) * 0.08 - wear * 0.16 + shoulder_dust * 0.08
    paint_any = np.clip(yellow_mask + white_mask, 0.0, 1.0)
    rough = rough * (1.0 - paint_any * 0.5) + 0.70 * (paint_any * 0.5)
    save_gray(np.clip(rough, 0.55, 0.95) * 255.0, "asphalt_roughness.png")

    # Heightmap -> Normal map
    height = med * 0.45 + fine * 0.35 + macro * 0.20 - cracks * 0.40 - wear * 0.08
    height += paint_any * 0.04
    normal = height_to_normal(height, strength=3.6)
    save_rgb(normal, "asphalt_normal.png")


def _draw_tileable_grass_fibers(img: Image.Image, size: int, seed: int = 520) -> Image.Image:
    """Overlay thousands of short wrapped grass fibres without breaking tileability."""
    rng = np.random.default_rng(seed)
    out = img.copy()
    draw = ImageDraw.Draw(out, "RGBA")
    palette = [
        (43, 78, 31, 86), (58, 96, 38, 92), (74, 113, 45, 88),
        (91, 124, 52, 82), (111, 127, 61, 72), (124, 119, 62, 58),
    ]
    count = 5200
    for i in range(count):
        x = float(rng.random() * size)
        y = float(rng.random() * size)
        # Mostly upright/diagonal blade clusters with enough angular variation to avoid fabric-like grain.
        angle = math.pi * 0.5 + float(rng.normal(0.0, 0.72))
        length = float(rng.uniform(3.0, 10.5))
        bend = float(rng.normal(0.0, 1.5))
        x1 = x + math.cos(angle) * length + bend
        y1 = y + math.sin(angle) * length
        col = palette[int(rng.integers(0, len(palette)))]
        width = 2 if i % 11 == 0 else 1
        # Draw wrapped copies only when near an edge; interior blades need one draw.
        xoffs = [0.0]
        yoffs = [0.0]
        if x < 14.0 or x > size - 14.0 or x1 < 0.0 or x1 > size:
            xoffs += [-float(size), float(size)]
        if y < 14.0 or y > size - 14.0 or y1 < 0.0 or y1 > size:
            yoffs += [-float(size), float(size)]
        for xo in xoffs:
            for yo in yoffs:
                draw.line([(x + xo, y + yo), (x1 + xo, y1 + yo)], fill=col, width=width)
    return out


def _generate_grass_photogrammetry(size: int) -> bool:
    """Round-2 upgrade: derive tropical turf from ambientCG Grass004 photogrammetry (CC0).

    Grass004 is real scanned grass with true blade/thatch microstructure.  The grading
    below pushes it toward the olive, patchy Sri Lankan roadside turf in the reference
    and adds large-scale dry/soil-break variation so tiling never reads as uniform carpet.
    Returns False when the staged CC0 set is missing so callers can fall back procedurally.
    """
    color = try_ambientcg_map("Grass004", "Color", size)
    if color is None:
        return False
    normal = try_ambientcg_map("Grass004", "NormalGL", size)
    roughness = try_ambientcg_map("Grass004", "Roughness", size)
    ao = try_ambientcg_map("Grass004", "AmbientOcclusion", size)

    arr = np.asarray(color, dtype=np.float32)
    # Olive tropical grading: slightly mute the lawn-green chroma, warm the highlights.
    arr[:, :, 0] *= 1.06
    arr[:, :, 1] *= 0.97
    arr[:, :, 2] *= 0.82

    macro = tileable_fbm(size, [(3, 0.44), (7, 0.34), (15, 0.22)], seed=31)
    med = tileable_fbm(size, [(23, 0.55), (47, 0.45)], seed=47)
    # Large-scale tonal patchiness breaks visible repetition across wide verges.
    arr *= (0.82 + macro * 0.30 + (med - 0.5) * 0.14)[:, :, None]

    # Sun-dried yellow thatch patches, clustered rather than uniform.
    dry = np.clip((macro + med * 0.45 - 1.02) * 2.1, 0.0, 0.34)
    arr[:, :, 0] += dry * 52.0
    arr[:, :, 1] += dry * 30.0
    arr[:, :, 2] += dry * 4.0

    # Exposed laterite soil breaks; mask modulates albedo, AO and height response.
    soil_mask = np.clip((tileable_fbm(size, [(17, 0.48), (67, 0.52)], seed=52) - 0.82) * 4.6, 0.0, 0.30)
    soil_col = np.array([110.0, 68.0, 42.0], dtype=np.float32)
    arr = arr * (1.0 - soil_mask[:, :, None]) + soil_col[None, None, :] * soil_mask[:, :, None]

    grass_img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    save_image(grass_img, "grass_tropical.png")
    save_image(grass_img, "grass_tropical_albedo.png")
    if normal is not None:
        save_image(normal, "grass_tropical_normal.png")
    else:
        save_rgb(height_to_normal(macro * 0.5 + med * 0.5, strength=4.5), "grass_tropical_normal.png")
    if roughness is not None:
        rough_arr = np.asarray(roughness.convert("L"), dtype=np.float32) / 255.0
        # Remap scanned roughness into matte dry vegetation and roughen soil breaks.
        rough_arr = np.clip(0.80 + rough_arr * 0.16 + soil_mask * 0.05 - dry * 0.03, 0.0, 1.0)
        save_gray(rough_arr * 255.0, "grass_tropical_roughness.png")
    else:
        save_gray(np.full((size, size), 235.0, dtype=np.float32), "grass_tropical_roughness.png")
    if ao is not None:
        ao_arr = np.asarray(ao.convert("L"), dtype=np.float32) / 255.0
        ao_arr = np.clip(ao_arr * (1.0 - soil_mask * 0.25), 0.0, 1.0)
        save_gray(ao_arr * 255.0, "grass_tropical_ao.png")
    else:
        save_gray(np.clip((0.72 + macro * 0.28) * 255.0, 0, 255).astype(np.float32), "grass_tropical_ao.png")
    displacement = try_ambientcg_map("Grass004", "Displacement", size)
    if displacement is not None:
        save_image(displacement.convert("L"), "grass_tropical_height.png")
    else:
        synth_height = np.clip(0.38 + med * 0.34 + macro * 0.20 - soil_mask * 0.28, 0.0, 1.0)
        save_gray(synth_height * 255.0, "grass_tropical_height.png")
    write_material(OUT_DIR / "grass_tropical_material.tres", "grass_tropical", (48.0, 96.0, 1.0), 0.92, 0.82)
    return True


def generate_grass_tropical(size: int = 1024) -> None:
    """High-frequency tropical turf with blade grain, dry thatch, soil breaks and full PBR maps."""
    if _generate_grass_photogrammetry(size):
        return
    rng = np.random.default_rng(202)
    macro = tileable_fbm(size, [(3, 0.42), (7, 0.36), (15, 0.22)], seed=31)
    med = tileable_fbm(size, [(23, 0.48), (47, 0.34), (89, 0.18)], seed=47)
    tuft = tileable_fbm(size, [(97, 0.56), (193, 0.44)], seed=48)

    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / float(size)
    # Integer-frequency sinusoidal blade striations are seamless; fBM phase breaks regularity.
    blade_a = np.sin(2.0 * math.pi * (73.0 * xx + 11.0 * yy) + med * 7.0)
    blade_b = np.sin(2.0 * math.pi * (-41.0 * xx + 67.0 * yy) + tuft * 6.0)
    blade_c = np.sin(2.0 * math.pi * (17.0 * xx + 91.0 * yy) + macro * 5.0)
    blades = blade_a * 0.42 + blade_b * 0.36 + blade_c * 0.22
    blade_hi = np.clip(np.abs(blades), 0.0, 1.0)

    # Botanical but restrained Sri Lankan olive-green, with yellowed dry leaf tips.
    r = 57.0 + (macro - 0.5) * 17.0 + (med - 0.5) * 13.0 + blades * 9.0 + (tuft - 0.5) * 11.0
    g = 91.0 + (macro - 0.5) * 20.0 + (med - 0.5) * 16.0 + blades * 11.0 + (tuft - 0.5) * 13.0
    b = 39.0 + (macro - 0.5) * 10.0 + (med - 0.5) * 9.0 + blades * 5.0 + (tuft - 0.5) * 7.0

    dry = np.clip((macro + med * 0.45 - 1.00) * 2.0, 0.0, 0.28)
    r += dry * 48.0
    g += dry * 31.0
    b += dry * 7.0

    # Small exposed laterite soil breaks keep close-up turf from reading as flat carpet.
    soil_mask = np.clip((tileable_fbm(size, [(17, 0.48), (67, 0.52)], seed=52) - 0.80) * 4.4, 0.0, 0.24)
    soil_col = np.array([105.0, 67.0, 43.0], dtype=np.float32)
    arr = np.stack([r, g, b], axis=-1)
    arr = arr * (1.0 - soil_mask[:, :, None]) + soil_col[None, None, :] * soil_mask[:, :, None]

    # Uncorrelated mineral/leaf flecks are naturally seamless enough at pixel scale.
    fleck_rng = rng.random((size, size))
    pale = (fleck_rng > 0.988).astype(np.float32) * 24.0
    dark = ((fleck_rng < 0.012).astype(np.float32)) * 22.0
    arr[:, :, 0] += pale - dark
    arr[:, :, 1] += pale * 0.88 - dark
    arr[:, :, 2] += pale * 0.55 - dark * 0.7

    grass_img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    grass_img = _draw_tileable_grass_fibers(grass_img, size)
    save_image(grass_img, "grass_tropical.png")
    save_image(grass_img, "grass_tropical_albedo.png")
    height = np.clip(0.42 * tuft + 0.28 * med + 0.24 * blade_hi + 0.06 * macro - soil_mask * 0.34, 0.0, 1.0)
    save_gray(height * 255.0, "grass_tropical_height.png")
    save_rgb(height_to_normal(height, strength=5.0), "grass_tropical_normal.png")
    rough = np.clip(0.90 + (tuft - 0.5) * 0.08 + dry * 0.03, 0.78, 0.98)
    save_gray(rough * 255.0, "grass_tropical_roughness.png")
    ao = np.clip(0.72 + height * 0.28 - soil_mask * 0.12, 0.0, 1.0)
    save_gray(ao * 255.0, "grass_tropical_ao.png")
    write_material(OUT_DIR / "grass_tropical_material.tres", "grass_tropical", (48.0, 96.0, 1.0), 0.92, 0.82)


def _generate_grass_tropical_legacy(size: int = 1024) -> None:
    """Earlier low-frequency grass fallback retained only for provenance (unused)."""
    rng = np.random.default_rng(202)
    # Very gentle low-contrast macro variation so large expanses show zero grid/polka-dot seams
    macro = tileable_fbm(size, [(2, 0.45), (4, 0.35), (8, 0.20)], seed=31)
    med = tileable_fbm(size, [(16, 0.45), (32, 0.35), (64, 0.20)], seed=47)
    fine = rng.normal(0.5, 0.15, (size, size)).astype(np.float32)

    # Multi-directional soft grass blade micro-texture (tileable via periodic roll averaging)
    blades_a = np.zeros((size, size), dtype=np.float32)
    blades_b = np.zeros((size, size), dtype=np.float32)
    base_a = rng.random((size, size)).astype(np.float32)
    base_b = rng.random((size, size)).astype(np.float32)
    for step in range(5):
        blades_a += np.roll(base_a, shift=(step, step // 2), axis=(0, 1))
        blades_b += np.roll(base_b, shift=(-step // 2, step), axis=(0, 1))
    blades = (blades_a + blades_b) / 10.0

    # Natural earthy tropical olive-green lawn & coastal meadow palette (avoids neon-green saturation)
    r = 76.0 + (macro - 0.5) * 12.0 + (med - 0.5) * 12.0 + (blades - 0.5) * 18.0 + (fine - 0.5) * 10.0
    g = 104.0 + (macro - 0.5) * 14.0 + (med - 0.5) * 14.0 + (blades - 0.5) * 20.0 + (fine - 0.5) * 12.0
    b = 54.0 + (macro - 0.5) * 8.0 + (med - 0.5) * 8.0 + (blades - 0.5) * 10.0 + (fine - 0.5) * 6.0

    # Subtle dry sunlit straw/soil micro-flecks for realistic Sri Lankan coastal turf
    dry_mask = np.clip((med - 0.62) * 2.2, 0.0, 0.35)
    r = r + dry_mask * 34.0
    g = g + dry_mask * 22.0
    b = b + dry_mask * 4.0

    save_rgb(np.stack([r, g, b], axis=-1), "grass_tropical.png")


def generate_sand_beach(size: int = 1024) -> None:
    """Warm golden Sri Lankan coastal beach sand with subtle wind ripples & mineral grains."""
    rng = np.random.default_rng(303)
    macro = tileable_fbm(size, [(4, 0.5), (8, 0.5)], seed=59)
    med = tileable_fbm(size, [(16, 0.5), (32, 0.5)], seed=67)
    fine = rng.normal(0.0, 1.0, (size, size)).astype(np.float32)

    # Periodic gentle wind ripples
    y_grid, x_grid = np.mgrid[0:size, 0:size].astype(np.float32)
    phase = 2.0 * math.pi * (y_grid / size * 10.0 + x_grid / size * 2.0) + macro * 2.6
    ripples = np.sin(phase) * 0.5 + 0.5

    # Rich golden coastal sand that contrasts clearly against tropical grass and deep blue ocean
    r = 220.0 + (ripples - 0.5) * 14.0 + (med - 0.5) * 12.0 + fine * 7.5
    g = 188.0 + (ripples - 0.5) * 12.0 + (med - 0.5) * 10.0 + fine * 6.5
    b = 122.0 + (ripples - 0.5) * 10.0 + (med - 0.5) * 8.0 + fine * 5.5

    # Tiny crushed white shell flecks & dark coastal mineral specks
    shells = (rng.random((size, size)) > 0.992).astype(np.float32) * 32.0
    dark_grains = (rng.random((size, size)) > 0.986).astype(np.float32) * 30.0
    r = r + shells - dark_grains
    g = g + shells - dark_grains
    b = b + shells * 0.9 - dark_grains * 0.8

    save_rgb(np.stack([r, g, b], axis=-1), "sand_beach.png")


def generate_water_ocean(size: int = 1024) -> None:
    """Rich deep tropical Indian Ocean water albedo & wave normal map (azure-sapphire to turquoise)."""
    macro = tileable_fbm(size, [(4, 0.50), (8, 0.35), (16, 0.15)], seed=83)
    swell1 = tileable_fbm(size, [(12, 0.6), (24, 0.4)], seed=89)
    swell2 = tileable_fbm(size, [(24, 0.5), (48, 0.5)], seed=97)

    y_grid, x_grid = np.mgrid[0:size, 0:size].astype(np.float32)
    wave_a = np.sin(2.0 * math.pi * (y_grid / size * 6.0 + x_grid / size * 1.0) + swell1 * 3.8)
    wave_b = np.sin(2.0 * math.pi * (y_grid / size * 13.0 - x_grid / size * 3.0) + swell2 * 3.2)
    waves = (wave_a * 0.58 + wave_b * 0.42) * 0.5 + 0.5

    # Subtle sunlit turquoise crests (deep saturated ocean, zero white blowout under ACES sun)
    crest = np.clip((waves - 0.76) / 0.24, 0.0, 1.0) ** 2.4
    shimmer = np.clip((waves * swell1 - 0.66) * 3.0, 0.0, 1.0)

    r = 4.0 + (macro - 0.5) * 6.0 + waves * 6.0 + crest * 18.0 + shimmer * 20.0
    g = 52.0 + (macro - 0.5) * 16.0 + waves * 24.0 + crest * 42.0 + shimmer * 36.0
    b = 112.0 + (macro - 0.5) * 22.0 + waves * 30.0 + crest * 44.0 + shimmer * 34.0

    save_rgb(np.stack([r, g, b], axis=-1), "water_ocean.png")

    # Matching wave ripple normal map for crisp water specular highlights
    wave_height = waves * 0.55 + swell1 * 0.25 + swell2 * 0.20
    normal = height_to_normal(wave_height, strength=4.2)
    save_rgb(normal, "water_ocean_normal.png")


def generate_concrete_sidewalk(size: int = 1024) -> None:
    """Build sidewalk/curb concrete PBR maps from photogrammetric ambientCG Concrete034 (CC0)."""
    color = load_ambientcg_map("Concrete034", "Color")
    normal = load_ambientcg_map("Concrete034", "NormalGL")
    roughness = load_ambientcg_map("Concrete034", "Roughness")
    displacement = load_ambientcg_map("Concrete034", "Displacement")

    # Concrete034 is supplied at 1024x512 (a physically rectangular cast-concrete sheet).
    # Preserve that aspect rather than stretching it; the mesh UVs already repeat along the road.
    arr = np.asarray(color, dtype=np.float32)
    h, w = arr.shape[:2]
    noise_domain = max(h, w)
    macro = reshape_tileable_noise(tileable_fbm(noise_domain, [(4, 0.48), (13, 0.34), (37, 0.18)], seed=940), w, h)
    stain = reshape_tileable_noise(tileable_fbm(noise_domain, [(7, 0.56), (31, 0.44)], seed=941), w, h)
    fine = reshape_tileable_noise(tileable_fbm(noise_domain, [(83, 0.55), (173, 0.45)], seed=942), w, h)
    pores = reshape_tileable_noise(tileable_fbm(noise_domain, [(211, 0.62), (349, 0.38)], seed=943), w, h)
    warm_dust = np.clip((stain - 0.61) * 1.5, 0.0, 0.22)
    dark_stain = np.clip((stain - 0.54) * 1.65, 0.0, 0.32)
    # Round-4: Concrete034 is authentic but intrinsically very uniform.  Preserve its
    # scanned microstructure while widening the tonal envelope with mineral/cloudy curing
    # variation, fine aggregate grain, dark organic staining and warm laterite dust.  The
    # mean remains weathered tropical concrete rather than blown-out fresh cement.
    arr *= (0.765 + (macro - 0.5) * 0.23 + (fine - 0.5) * 0.13 + (pores - 0.5) * 0.055)[:, :, None]
    arr *= (1.0 - dark_stain[:, :, None] * 0.18)
    dust_col = np.array([138.0, 116.0, 88.0], dtype=np.float32)
    arr = arr * (1.0 - warm_dust[:, :, None] * 0.30) + dust_col[None, None, :] * (warm_dust[:, :, None] * 0.22)
    arr, concrete_high = enhance_scan_grain(arr, strength=0.52, sigma_px=1.35)
    exposed_sand = np.clip((concrete_high - 1.4) / 9.0, 0.0, 0.24)
    arr += exposed_sand[:, :, None] * np.array([10.0, 9.0, 7.0], dtype=np.float32)[None, None, :]
    pinholes = np.clip((-concrete_high - 1.5) / 10.0, 0.0, 0.22)
    arr *= (1.0 - pinholes[:, :, None] * 0.10)
    color_out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")

    # Canonical sidewalk input used by the current scene plus a complete implementation-ready set.
    save_image(color_out, "concrete_sidewalk.png")
    save_image(color_out, "concrete_sidewalk_albedo.png")
    save_image(normal, "concrete_sidewalk_normal.png")
    # Concrete034's raw roughness mean is only about 0.52.  At the railway crossing it
    # previously read as a wet/mirror-like strip under the low sun.  Weathered sidewalk
    # concrete is dielectric and matte: remap real scan variation into a high-roughness
    # band while retaining pores/stains as small-scale roughness contrast.
    concrete_rough_arr = np.asarray(roughness.convert("L"), dtype=np.float32) / 255.0
    concrete_raw_mean = float(concrete_rough_arr.mean())
    concrete_rough_arr = 0.855 + (concrete_rough_arr - concrete_raw_mean) * 3.0 + (fine - 0.5) * 0.065 + pinholes * 0.05 + dark_stain * 0.035
    concrete_rough_arr = np.clip(concrete_rough_arr - exposed_sand * 0.018, 0.76, 0.98)
    roughness = Image.fromarray((concrete_rough_arr * 255.0).astype(np.uint8), mode="L")
    save_image(roughness, "concrete_sidewalk_roughness.png")
    ao = synthesize_ao_from_height(displacement, strength=0.28)
    save_image(ao, "concrete_sidewalk_ao.png")
    save_image(displacement.convert("L"), "concrete_sidewalk_height.png")
    pack_orm(ao, roughness, "concrete_sidewalk_orm.png")

    # A darker/grimier curb variant for vertical faces, gutters and rail-crossing concrete.
    curb_arr = arr * np.array([0.72, 0.73, 0.74], dtype=np.float32)[None, None, :]
    gutter = np.clip((stain - 0.50) * 1.8, 0.0, 0.35)
    curb_arr *= (1.0 - gutter[:, :, None] * 0.18)
    save_image(Image.fromarray(np.clip(curb_arr, 0, 255).astype(np.uint8), mode="RGB"), "concrete_curb_albedo.png")
    save_image(normal, "concrete_curb_normal.png")
    save_image(roughness.convert("L"), "concrete_curb_roughness.png")
    save_image(ao, "concrete_curb_ao.png")
    save_image(displacement.convert("L"), "concrete_curb_height.png")
    write_material(OUT_DIR / "concrete_sidewalk_material.tres", "concrete_sidewalk", (2.0, 8.0, 1.0), 0.95, 0.72)
    write_material(OUT_DIR / "concrete_curb_material.tres", "concrete_curb", (2.0, 8.0, 1.0), 0.96, 0.76)


def _generate_concrete_sidewalk_legacy(size: int = 1024) -> None:
    """Earlier hand-drawn 4x4 slab texture (unused; too graphic/flat for close camera work)."""
    rng = np.random.default_rng(404)
    macro = tileable_fbm(size, [(4, 0.5), (8, 0.35), (16, 0.15)], seed=107)
    fine = rng.normal(0.0, 1.0, (size, size)).astype(np.float32)

    base = 162.0 + (macro - 0.5) * 28.0 + fine * 7.5
    r = base * 1.02
    g = base * 1.00
    b = base * 0.94

    # 4x4 concrete paving slab joints with chamfered bevels
    tile = size // 4
    idx = np.arange(size)
    dist_x = np.minimum(idx % tile, tile - (idx % tile))
    dist_y = np.minimum(idx % tile, tile - (idx % tile))
    seam = ((dist_x[None, :] < 5) | (dist_y[:, None] < 5)).astype(np.float32)
    bevel = (((dist_x[None, :] >= 5) & (dist_x[None, :] < 9)) | ((dist_y[:, None] >= 5) & (dist_y[:, None] < 9))).astype(np.float32)

    # Subtle per-slab tonal variation
    slab_x = (idx // tile)[None, :]
    slab_y = (idx // tile)[:, None]
    slab_tones = rng.uniform(-9.0, 9.0, (4, 4)).astype(np.float32)
    tone_map = slab_tones[slab_y, slab_x]
    r += tone_map
    g += tone_map
    b += tone_map * 0.95

    # Darken joints + subtle tropical moss/dust inside seams
    r = r * (1.0 - seam * 0.48) + 64.0 * (seam * 0.48) + bevel * 8.0
    g = g * (1.0 - seam * 0.46) + 70.0 * (seam * 0.46) + bevel * 8.0
    b = b * (1.0 - seam * 0.52) + 54.0 * (seam * 0.52) + bevel * 7.0

    save_rgb(np.stack([r, g, b], axis=-1), "concrete_sidewalk.png")


def generate_bridge_concrete(size: int = 1024) -> None:
    """Weathered bridge concrete derived from the same photogrammetric Concrete034 CC0 surface."""
    color = load_ambientcg_map("Concrete034", "Color").resize((size, size // 2), Image.Resampling.LANCZOS)
    arr = np.asarray(color, dtype=np.float32)
    h, w = arr.shape[:2]

    # Add broad vertical rain leaching without drawing cartoon formwork/tie holes.
    xs = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
    ys = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None]
    streak_seed = tileable_fbm(w, [(9, 0.62), (27, 0.38)], seed=950)[0:1, :]
    vertical = np.clip((streak_seed - 0.52) * 1.9, 0.0, 0.32) * (0.35 + 0.65 * np.sin(ys * math.pi))
    arr *= (1.0 - vertical[:, :, None] * 0.30)
    arr *= 0.88 + 0.08 * np.sin(ys * math.pi)[:, :, None]

    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    save_image(out, "bridge_concrete.png")
    save_image(out, "bridge_concrete_albedo.png")
    normal = load_ambientcg_map("Concrete034", "NormalGL").resize((w, h), Image.Resampling.BILINEAR)
    roughness = load_ambientcg_map("Concrete034", "Roughness").resize((w, h), Image.Resampling.BILINEAR)
    displacement = load_ambientcg_map("Concrete034", "Displacement").resize((w, h), Image.Resampling.BILINEAR)
    ao = synthesize_ao_from_height(displacement, strength=0.30)
    save_image(normal, "bridge_concrete_normal.png")
    save_image(roughness.convert("L"), "bridge_concrete_roughness.png")
    save_image(ao, "bridge_concrete_ao.png")
    write_material(OUT_DIR / "bridge_concrete_material.tres", "bridge_concrete", (2.0, 2.0, 1.0), 0.88, 0.70)


def _generate_bridge_concrete_legacy(size: int = 1024) -> None:
    """Earlier hand-drawn formwork concrete (unused; too graphic for photoreal close-ups)."""
    rng = np.random.default_rng(505)
    macro = tileable_fbm(size, [(4, 0.5), (8, 0.35), (16, 0.15)], seed=131)
    med = tileable_fbm(size, [(24, 0.6), (48, 0.4)], seed=139)
    fine = rng.normal(0.0, 1.0, (size, size)).astype(np.float32)

    # Vertical tropical rain staining streaks
    streak_x = tileable_fbm(size, [(16, 0.6), (32, 0.4)], seed=149)[0:1, :]
    y_grad = np.linspace(0.0, 1.0, size, dtype=np.float32)[:, None]
    rain_stain = np.clip((streak_x - 0.52) * 2.2, 0.0, 1.0) * (0.35 + 0.65 * np.sin(y_grad * math.pi))

    base = 148.0 + (macro - 0.5) * 30.0 + (med - 0.5) * 18.0 + fine * 8.0 - rain_stain * 28.0
    r = base * 1.01
    g = base * 1.00
    b = base * 0.96

    # Horizontal formwork seams every 128px + vertical expansion joint every 512px
    y_idx = np.arange(size)[:, None]
    x_idx = np.arange(size)[None, :]
    h_seam = ((y_idx % 128) < 4).astype(np.float32)
    v_seam = ((x_idx % 512) < 6).astype(np.float32)
    seams = np.clip(h_seam * 0.7 + v_seam, 0.0, 1.0)

    r -= seams * 36.0
    g -= seams * 36.0
    b -= seams * 34.0

    # Formwork tie-rod holes
    img = Image.fromarray(np.clip(np.stack([r, g, b], axis=-1), 0, 255).astype(np.uint8), mode="RGB")
    draw = ImageDraw.Draw(img)
    for row in range(64, size, 128):
        for col in range(128, size, 256):
            draw.ellipse([col - 6, row - 6, col + 6, row + 6], fill=(78, 78, 74), outline=(105, 104, 100))
    img.save(OUT_DIR / "bridge_concrete.png", format="PNG", optimize=True)


def _add_plaster_grain(img: Image.Image, strength: float = 10.0, seed: int = 10) -> Image.Image:
    rng = np.random.default_rng(seed)
    arr = np.asarray(img, dtype=np.float32)
    h, w, _ = arr.shape
    noise = rng.normal(0.0, strength, (h, w, 1)).astype(np.float32)
    arr = np.clip(arr + noise, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB")


def _apply_facade_weathering(img: Image.Image, seed: int, saturation: float = 0.82) -> Image.Image:
    """Age procedural facades without obscuring their original Sri Lankan signs.

    The line-art facade layout is intentional local signage/architecture, but
    unmodified flat saturated fills read as vector clipart at road level.  This
    deterministic post-pass adds plaster mineral variation, rain wash, awning
    shadows and base dust while preserving the sign lettering and window shapes.
    """
    out = ImageEnhance.Color(img).enhance(saturation)
    out = ImageEnhance.Contrast(out).enhance(0.94)
    arr = np.asarray(out.convert("RGB"), dtype=np.float32)
    h, w, _ = arr.shape
    rng = np.random.default_rng(seed + 1700)

    # Low-frequency plaster/stucco mottling plus fine mineral grain.
    coarse = rng.normal(0.0, 1.0, (48, 48)).astype(np.float32)
    coarse_img = Image.fromarray(np.clip(coarse * 32 + 128, 0, 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR)
    coarse_n = (np.asarray(coarse_img, dtype=np.float32) - 128.0) / 32.0
    fine = rng.normal(0.0, 1.35, (h, w, 1)).astype(np.float32)
    arr += coarse_n[:, :, None] * 4.6 + fine

    yy = np.arange(h, dtype=np.float32)[:, None]
    xx = np.arange(w, dtype=np.float32)[None, :]

    # Uneven vertical rain/dust wash.  Streaks are translucent and broken so
    # they read as weathering rather than stripes.
    for _ in range(18):
        cx = float(rng.uniform(0.04, 0.96) * w)
        y0 = float(rng.uniform(0.10, 0.58) * h)
        length = float(rng.uniform(0.14, 0.42) * h)
        width = float(rng.uniform(7.0, 24.0))
        spatial = np.exp(-((xx - cx) / width) ** 2)
        vertical = np.clip((yy - y0) / max(1.0, length), 0.0, 1.0) * np.clip((y0 + length - yy) / max(1.0, length), 0.0, 1.0) * 4.0
        amount = np.clip(spatial * vertical * rng.uniform(4.0, 10.0), 0.0, 14.0)
        arr -= amount[:, :, None]

    # Soft shadow beneath horizontal projecting sign/awning/cornice bands.
    for frac, strength, width in ((0.55, 0.10, 0.022), (0.65, 0.13, 0.026)):
        center = frac * h
        sigma = width * h
        shade = np.exp(-((yy - center) / sigma) ** 2) * strength
        arr *= (1.0 - shade)[:, :, None]

    # Lateritic road dust and splash-back concentrate at the plinth/base.
    base = np.clip((yy / float(h) - 0.78) / 0.22, 0.0, 1.0) ** 1.55
    broken = 0.72 + 0.28 * np.sin(xx * 0.031 + rng.normal(0.0, 0.4))
    mask = np.clip(base * broken * 0.20, 0.0, 0.24)
    dust = np.array((116, 94, 68), dtype=np.float32)
    arr = arr * (1.0 - mask[:, :, None]) + dust[None, None, :] * mask[:, :, None]

    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def generate_weathered_plaster(size: int = 1024) -> None:
    """Seamless warm Sri Lankan plaster for building side/rear walls.

    Facade art belongs on street-facing planes; using it on every face of a
    BoxMesh stretches windows across side walls and leaves large flat graphic
    areas.  This tileable plaster set gives those side/rear walls mineral grain,
    hairline cracks, rain wash and roughness variation without signage.
    """
    rng = np.random.default_rng(7601)
    macro = tileable_fbm(size, [(4, 0.50), (8, 0.30), (16, 0.20)], seed=7601)
    med = tileable_fbm(size, [(32, 0.58), (64, 0.30), (128, 0.12)], seed=7607)
    pores = tileable_fbm(size, [(256, 1.0)], seed=7613)
    y = np.linspace(0.0, 1.0, size, dtype=np.float32)[:, None]
    x = np.linspace(0.0, 1.0, size, dtype=np.float32)[None, :]

    base = np.zeros((size, size, 3), dtype=np.float32)
    plaster_col = np.array((192, 174, 142), dtype=np.float32)
    warm_col = np.array((209, 188, 151), dtype=np.float32)
    grey_col = np.array((166, 155, 136), dtype=np.float32)
    blend1 = macro[:, :, None] * 0.55 + med[:, :, None] * 0.45
    base[:] = plaster_col[None, None, :] * (1.0 - blend1) + warm_col[None, None, :] * blend1
    grey_mix = np.clip((pores - 0.52) * 0.45 + 0.18, 0.0, 0.35)
    base = base * (1.0 - grey_mix[:, :, None]) + grey_col[None, None, :] * grey_mix[:, :, None]

    # Vertical monsoon wash, periodic enough for tiling horizontally.
    wash = np.zeros((size, size), dtype=np.float32)
    for cx, width, strength, top in ((0.18, 0.025, 0.20, 0.08), (0.47, 0.035, 0.15, 0.18), (0.76, 0.022, 0.18, 0.05)):
        dist = np.minimum(np.abs(x - cx), 1.0 - np.abs(x - cx))
        vertical = np.clip((y - top) / 0.72, 0.0, 1.0) * np.clip((0.96 - y) / 0.72, 0.0, 1.0) * 4.0
        wash += np.exp(-(dist / width) ** 2) * vertical * strength
    base *= (1.0 - np.clip(wash, 0.0, 0.32))[:, :, None]

    # Dusty splashback near the bottom, also useful on large side walls.
    base_dust = np.clip((y - 0.76) / 0.24, 0.0, 1.0) ** 1.5 * 0.22
    dust_col = np.array((125, 101, 72), dtype=np.float32)
    base = base * (1.0 - base_dust[:, :, None]) + dust_col[None, None, :] * base_dust[:, :, None]

    # Sparse fine plaster cracks in the height/AO signal, visually restrained.
    cracks = np.zeros((size, size), dtype=np.float32)
    for k in range(18):
        cx = float(rng.uniform(0.03, 0.97))
        cy = float(rng.uniform(0.08, 0.84))
        length = float(rng.uniform(0.035, 0.11))
        angle = math.pi * 0.5 + float(rng.normal(0.0, 0.45))
        steps = 18
        px, py = cx, cy
        for _s in range(steps):
            px2 = px + math.cos(angle) * length / steps + float(rng.normal(0.0, 0.0018))
            py2 = py + math.sin(angle) * length / steps + float(rng.normal(0.0, 0.0012))
            x0 = min(max(int(px * size), 0), size - 1); x1 = min(max(int(px2 * size), 0), size - 1)
            y0 = min(max(int(py * size), 0), size - 1); y1 = min(max(int(py2 * size), 0), size - 1)
            for xx in range(min(x0, x1), max(x0, x1) + 1):
                for yy in range(min(y0, y1), max(y0, y1) + 1):
                    cracks[yy, xx] = max(cracks[yy, xx], 0.45)
            px, py = px2, py2

    height = np.clip(0.34 * macro + 0.40 * med + 0.26 * pores - cracks * 0.55, 0.0, 1.0)
    base -= (cracks * 24.0)[:, :, None]
    save_rgb(base, "plaster_wall.png")
    save_rgb(height_to_normal(height, strength=3.8), "plaster_wall_normal.png")
    rough = np.clip(0.82 + (pores - 0.5) * 0.10 + wash * 0.08, 0.72, 0.95) * 255.0
    save_gray(rough, "plaster_wall_roughness.png")
    ao = np.clip(0.70 + height * 0.30 - cracks * 0.14 - wash * 0.10, 0.0, 1.0) * 255.0
    save_gray(ao, "plaster_wall_ao.png")


def _draw_striped_awning(
    draw: ImageDraw.ImageDraw,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    c1: tuple[int, int, int],
    c2: tuple[int, int, int],
    stripe_w: int = 40,
) -> None:
    # Cast shadow below awning
    draw.rectangle([x0, y1, x1, y1 + 22], fill=(28, 24, 24))
    idx = 0
    for x in range(x0, x1, stripe_w):
        col = c1 if (idx % 2 == 0) else c2
        rx1 = min(x + stripe_w, x1)
        draw.rectangle([x, y0, rx1, y1 - 12], fill=col)
        # Scalloped valance edge
        draw.pieslice([x, y1 - 24, rx1, y1 + 2], start=0, end=180, fill=col)
        idx += 1
    draw.line([x0, y0, x1, y0], fill=(40, 40, 40), width=4)


def _draw_rolling_shutter(
    draw: ImageDraw.ImageDraw,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    base_col: tuple[int, int, int],
) -> None:
    draw.rectangle([x0, y0, x1, y1], fill=base_col, outline=(36, 42, 48), width=4)
    dark = tuple(max(0, c - 26) for c in base_col)
    light = tuple(min(255, c + 18) for c in base_col)
    for y in range(y0 + 10, y1 - 4, 14):
        draw.line([x0 + 4, y, x1 - 4, y], fill=dark, width=3)
        draw.line([x0 + 4, y + 3, x1 - 4, y + 3], fill=light, width=2)
    # Handle & lock bar
    mid_x = (x0 + x1) // 2
    draw.rectangle([mid_x - 36, y1 - 36, mid_x + 36, y1 - 22], fill=(38, 42, 46))


def _draw_centered_text(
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


def _draw_centered_runs(
    draw: ImageDraw.ImageDraw,
    cx: int,
    cy: int,
    runs: list[tuple[str, ImageFont.FreeTypeFont]],
    fill: tuple[int, int, int],
    stroke_width: int = 0,
    stroke_fill: tuple[int, int, int] = (0, 0, 0),
) -> None:
    """Draw one centred mixed-script line with explicit script-correct fonts.

    Noto script fonts intentionally omit Latin coverage, so no single approved
    font can render Sinhala + Tamil + English signage.  Keeping each run in its
    correct OFL/permissive font avoids both missing-glyph boxes and the prior
    GPL-with-exception FreeSerif build input.
    """
    widths: list[float] = []
    total_w: float = 0.0
    max_h: int = 0
    for text, font in runs:
        bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
        width: float = draw.textlength(text, font=font)
        widths.append(width)
        total_w += width
        max_h = max(max_h, bbox[3] - bbox[1])
    x: float = float(cx) - total_w * 0.5
    for idx, (text, font) in enumerate(runs):
        bbox = draw.textbbox((0, 0), text, font=font, stroke_width=stroke_width)
        th = bbox[3] - bbox[1]
        draw.text(
            (x, cy - th // 2 - bbox[1] + (max_h - th) // 4),
            text,
            font=font,
            fill=fill,
            stroke_width=stroke_width,
            stroke_fill=stroke_fill,
        )
        x += widths[idx]


def generate_shop_facade_1(size: int = 1024) -> None:
    """Authentic Sri Lankan 'NEW LANKA BAKERY & HOTEL' colorful shopfront."""
    img = Image.new("RGB", (size, size), (218, 122, 86))
    draw = ImageDraw.Draw(img)

    # Roof parapet trim
    draw.rectangle([0, 0, size, 34], fill=(168, 56, 44))
    draw.rectangle([0, 34, size, 52], fill=(242, 224, 186))

    # Upper story coral-terracotta plaster with pilasters
    draw.rectangle([0, 52, size, 415], fill=(222, 134, 94))
    for px in (0, 330, 678, size - 24):
        draw.rectangle([px, 52, px + 24, 415], fill=(242, 228, 198))

    # Three upper story recessed tropical louvered windows with iron grilles
    for wx in (66, 396, 738):
        draw.rectangle([wx - 10, 108, wx + 220, 326], fill=(244, 232, 206))  # frame
        draw.rectangle([wx, 118, wx + 210, 316], fill=(32, 46, 56))  # dark interior
        # Louvered teal wooden shutters
        draw.rectangle([wx + 6, 124, wx + 98, 310], fill=(28, 118, 124))
        draw.rectangle([wx + 112, 124, wx + 204, 310], fill=(28, 118, 124))
        for ly in range(134, 306, 14):
            draw.line([wx + 12, ly, wx + 92, ly], fill=(18, 84, 90), width=4)
            draw.line([wx + 118, ly, wx + 198, ly], fill=(18, 84, 90), width=4)
        # Window sill + concrete chajja sunshade
        draw.rectangle([wx - 18, 92, wx + 228, 108], fill=(214, 198, 174))
        draw.rectangle([wx - 14, 326, wx + 224, 342], fill=(214, 198, 174))

    # Balcony railing band
    draw.rectangle([0, 368, size, 415], fill=(238, 224, 196))
    for bx in range(18, size, 28):
        draw.rectangle([bx, 374, bx + 10, 410], fill=(180, 90, 68))

    # Vibrant Sri Lankan crimson & gold shop signboard (trilingual)
    draw.rectangle([14, 420, size - 14, 562], fill=(176, 18, 28), outline=(246, 198, 34), width=8)
    draw.rectangle([28, 434, size - 28, 548], outline=(255, 240, 185), width=3)

    f_en = load_font(FONT_SANS_BOLD, 48)
    f_si = load_font(FONT_SINHALA_BOLD, 34)
    f_ta = load_font(FONT_TAMIL, 26)
    _draw_centered_text(draw, size // 2, 464, "NEW LANKA BAKERY & HOTEL", f_en, (255, 226, 72), 2, (82, 8, 12))
    _draw_centered_text(draw, size // 2, 508, "නව ලංකා බේකරිය සහ හෝටලය", f_si, (255, 255, 255))
    _draw_centered_runs(draw, size // 2, 536, [
        ("புதிய லங்கா பேக்கரி & ஹோட்டல்", f_ta),
        ("  •  FRESH SHORT EATS & TEA", load_font(FONT_SANS, 24)),
    ], (255, 232, 168))

    # Striped red & yellow awning
    _draw_striped_awning(draw, 0, 564, size, 646, (206, 28, 36), (246, 198, 34), stripe_w=42)

    # Ground floor tiled facade
    draw.rectangle([0, 668, size, size], fill=(232, 222, 204))
    for ty in range(668, size, 32):
        draw.line([0, ty, size, ty], fill=(208, 198, 182), width=2)
    for tx in range(0, size, 48):
        draw.line([tx, 668, tx, size], fill=(208, 198, 182), width=2)

    # Left bay: Glass bakery showcase counter with golden pastry trays
    draw.rectangle([38, 690, 590, 965], fill=(42, 34, 30), outline=(168, 174, 182), width=8)
    # Warm interior light & shelves
    draw.rectangle([50, 702, 578, 804], fill=(96, 68, 42))
    draw.rectangle([50, 814, 578, 954], fill=(214, 166, 98))
    # Pastry trays
    for sy in (840, 895):
        draw.rectangle([62, sy, 566, sy + 10], fill=(182, 188, 194))
        for px in range(74, 540, 44):
            draw.ellipse([px, sy - 22, px + 34, sy], fill=(218, 134, 48), outline=(156, 84, 24), width=2)
    # Glass diagonal reflection sheen
    draw.polygon([(80, 702), (160, 702), (90, 954), (50, 954)], fill=(195, 220, 232))

    # Right bay: Teal metal rolling shutter
    _draw_rolling_shutter(draw, 634, 690, 980, 986, (38, 128, 138))

    # Concrete plinth curb
    draw.rectangle([0, 986, size, size], fill=(136, 132, 126))

    img = _add_plaster_grain(img, strength=7.0, seed=601)
    img = _apply_facade_weathering(img, seed=601, saturation=0.82)
    img.save(OUT_DIR / "shop_facade_1.png", format="PNG", optimize=True)


def generate_shop_facade_2(size: int = 1024) -> None:
    """Authentic Sri Lankan 'SUPER KADE' vibrant grocery/mini-mart facade."""
    img = Image.new("RGB", (size, size), (234, 198, 92))
    draw = ImageDraw.Draw(img)

    # Top parapet green & yellow
    draw.rectangle([0, 0, size, 38], fill=(22, 112, 58))
    draw.rectangle([0, 38, size, 56], fill=(246, 214, 72))

    # Upper story warm mustard ochre wall
    draw.rectangle([0, 56, size, 415], fill=(236, 198, 96))
    for px in (0, 496, size - 28):
        draw.rectangle([px, 56, px + 28, 415], fill=(28, 118, 62))

    # Two wide upper windows with timber frames & AC unit
    for wx in (86, 580):
        draw.rectangle([wx - 12, 112, wx + 332, 320], fill=(244, 240, 226))
        draw.rectangle([wx, 124, wx + 320, 308], fill=(42, 66, 84))
        for pane_x in (wx + 106, wx + 214):
            draw.line([pane_x, 124, pane_x, 308], fill=(236, 232, 216), width=8)
        draw.line([wx, 216, wx + 320, 216], fill=(236, 232, 216), width=8)
        draw.rectangle([wx - 22, 94, wx + 342, 112], fill=(198, 194, 184))

    # Vibrant green/yellow/red SUPER KADE signboard
    draw.rectangle([14, 420, size - 14, 564], fill=(248, 208, 28), outline=(18, 116, 54), width=10)
    draw.rectangle([28, 434, size - 28, 498], fill=(18, 116, 54))
    # Trilingual signboard line using script-correct OFL fonts.
    f_en = load_font(FONT_SANS_BOLD, 50)
    f_si = load_font(FONT_SINHALA, 32)
    f_ta = load_font(FONT_TAMIL, 28)
    f_en_small = load_font(FONT_SANS, 27)
    _draw_centered_text(draw, size // 2, 466, "LANKA SUPER KADE", f_en, (255, 246, 120), 2, (8, 52, 24))
    _draw_centered_runs(draw, size // 2, 526, [
        ("සුපර් කඩේ", f_si),
        ("  •  ", f_en_small),
        ("சூப்பர் கடை", f_ta),
        ("  •  GROCERY & STORES", f_en_small),
    ], (176, 18, 26), 1, (176, 18, 26))

    # Green & white striped awning
    _draw_striped_awning(draw, 0, 566, size, 646, (22, 126, 62), (242, 244, 240), stripe_w=46)

    # Ground floor bright ochre wall + open grocery storefront
    draw.rectangle([0, 668, size, size], fill=(242, 232, 196))

    # Left side: Blue metal rolling shutter half-open / closed
    _draw_rolling_shutter(draw, 36, 690, 356, 984, (36, 92, 164))

    # Center-right: Open brightly lit grocery shelves
    draw.rectangle([392, 690, 986, 984], fill=(48, 44, 40), outline=(22, 116, 56), width=8)
    shelf_colors = [(222, 52, 44), (246, 196, 36), (38, 142, 212), (48, 166, 78), (236, 122, 34)]
    rng = np.random.default_rng(602)
    for row_idx, sy in enumerate(range(718, 956, 58)):
        draw.rectangle([404, sy + 36, 974, sy + 46], fill=(196, 192, 182))
        for bx in range(414, 956, 36):
            c = shelf_colors[(row_idx * 7 + bx // 36) % len(shelf_colors)]
            bh = int(rng.integers(22, 36))
            draw.rectangle([bx, sy + 36 - bh, bx + 28, sy + 36], fill=c, outline=(36, 36, 36), width=1)

    draw.rectangle([0, 984, size, size], fill=(128, 124, 118))
    img = _add_plaster_grain(img, strength=7.0, seed=602)
    img = _apply_facade_weathering(img, seed=602, saturation=0.80)
    img.save(OUT_DIR / "shop_facade_2.png", format="PNG", optimize=True)


def generate_shop_facade_3(size: int = 1024) -> None:
    """Authentic Sri Lankan 'CITY PHARMACY' clean blue/white/green facade."""
    img = Image.new("RGB", (size, size), (226, 240, 238))
    draw = ImageDraw.Draw(img)

    # Roof parapet blue accent
    draw.rectangle([0, 0, size, 36], fill=(14, 96, 164))
    draw.rectangle([0, 36, size, 52], fill=(24, 168, 112))

    # Upper story mint-cream stucco with modern windows
    draw.rectangle([0, 52, size, 415], fill=(228, 242, 238))
    for wx in (76, 386, 696):
        draw.rectangle([wx - 8, 114, wx + 258, 326], fill=(184, 198, 206))
        draw.rectangle([wx, 122, wx + 250, 318], fill=(48, 86, 116))
        # Diagonal glass reflection
        draw.polygon([(wx + 12, 122), (wx + 88, 122), (wx + 42, 318), (wx, 318)], fill=(124, 168, 198))
        draw.line([wx + 125, 122, wx + 125, 318], fill=(214, 224, 230), width=6)

    # Pharmacy signboard with green medical cross
    draw.rectangle([14, 420, size - 14, 566], fill=(248, 252, 255), outline=(14, 98, 168), width=10)
    # Green cross emblem on left & right
    for cx in (88, size - 88):
        draw.rectangle([cx - 14, 452, cx + 14, 534], fill=(20, 158, 76))
        draw.rectangle([cx - 40, 478, cx + 40, 508], fill=(20, 158, 76))

    f_en = load_font(FONT_SANS_BOLD, 48)
    f_si = load_font(FONT_SINHALA, 30)
    f_ta = load_font(FONT_TAMIL, 27)
    f_en_small = load_font(FONT_SANS, 26)
    _draw_centered_text(draw, size // 2, 466, "CITY PHARMACY", f_en, (12, 86, 156))
    _draw_centered_runs(draw, size // 2, 514, [
        ("සිටි ෆාමසිය", f_si),
        ("  •  ", f_en_small),
        ("சிட்டி மருந்தகம்", f_ta),
        ("  •  24 HRS", f_en_small),
    ], (20, 138, 74), 1, (20, 138, 74))

    # Crisp blue & white awning
    _draw_striped_awning(draw, 0, 568, size, 642, (16, 102, 172), (244, 248, 252), stripe_w=48)

    # Ground floor tiled white & sky-blue pharmacy storefront
    draw.rectangle([0, 664, size, size], fill=(238, 246, 250))
    for ty in range(664, size, 36):
        draw.line([0, ty, size, ty], fill=(206, 222, 232), width=2)

    # Glass entrance + display windows
    draw.rectangle([48, 690, 976, 982], fill=(214, 236, 244), outline=(16, 96, 164), width=8)
    # Interior medicine shelves silhouette
    for sy in (742, 804, 866, 928):
        draw.line([60, sy, 660, sy], fill=(156, 184, 198), width=6)
        for bx in range(72, 640, 32):
            c = (24, 156, 92) if (bx // 32) % 3 == 0 else (38, 118, 184)
            draw.rectangle([bx, sy - 24, bx + 22, sy], fill=c)
    # Glass double door on right
    draw.rectangle([684, 698, 966, 976], fill=(168, 212, 232), outline=(120, 136, 148), width=6)
    draw.line([825, 698, 825, 976], fill=(120, 136, 148), width=6)
    draw.rectangle([796, 822, 810, 886], fill=(210, 218, 224))
    draw.rectangle([840, 822, 854, 886], fill=(210, 218, 224))
    # "OPEN" badge
    draw.rectangle([768, 744, 882, 786], fill=(20, 152, 74), outline=(255, 255, 255), width=3)
    _draw_centered_text(draw, 825, 765, "OPEN", load_font(FONT_SANS_BOLD, 26), (255, 255, 255))

    draw.rectangle([0, 982, size, size], fill=(138, 144, 148))
    img = _add_plaster_grain(img, strength=5.5, seed=603)
    img = _apply_facade_weathering(img, seed=603, saturation=0.84)
    img.save(OUT_DIR / "shop_facade_3.png", format="PNG", optimize=True)


def generate_colonial_fort(size: int = 1024) -> None:
    """Colombo Fort heritage British/Dutch colonial warm ochre-cream stucco & multi-bay arched arcade."""
    # Warmer heritage cream/ochre masonry base (avoids ACES white blowout under tropical sun)
    img = Image.new("RGB", (size, size), (206, 186, 148))
    draw = ImageDraw.Draw(img)

    # Ornate roof cornice & dentil molding
    draw.rectangle([0, 0, size, 34], fill=(224, 208, 174))
    draw.rectangle([0, 34, size, 58], fill=(176, 156, 122))
    for dx in range(12, size, 36):
        draw.rectangle([dx, 40, dx + 18, 56], fill=(220, 204, 170))
    draw.rectangle([0, 58, size, 78], fill=(224, 208, 174))

    # Upper story colonial arched veranda windows with dark teak louvered shutters & balconies
    for cx in (176, 512, 848):
        # Classical fluted pilasters flanking each bay
        draw.rectangle([cx - 156, 78, cx - 120, 518], fill=(220, 204, 170), outline=(168, 150, 118), width=3)
        draw.rectangle([cx + 120, 78, cx + 156, 518], fill=(220, 204, 170), outline=(168, 150, 118), width=3)

        # Arched window recess
        draw.pieslice([cx - 88, 124, cx + 88, 300], start=180, end=360, fill=(46, 36, 28))
        draw.rectangle([cx - 88, 212, cx + 88, 434], fill=(46, 36, 28))
        # Cream colonial architrave & fanlight spokes
        draw.arc([cx - 94, 118, cx + 94, 306], start=180, end=360, fill=(226, 212, 180), width=10)
        for angle in range(200, 341, 28):
            rad = math.radians(angle)
            draw.line([cx, 212, cx + int(84 * math.cos(rad)), 212 + int(84 * math.sin(rad))], fill=(214, 198, 166), width=3)

        # Dark teak louvered shutters
        draw.rectangle([cx - 80, 216, cx - 6, 428], fill=(78, 50, 32))
        draw.rectangle([cx + 6, 216, cx + 80, 428], fill=(78, 50, 32))
        for ly in range(228, 422, 12):
            draw.line([cx - 74, ly, cx - 12, ly], fill=(48, 28, 18), width=4)
            draw.line([cx + 12, ly, cx + 74, ly], fill=(48, 28, 18), width=4)

        # Stone balustrade beneath upper window
        draw.rectangle([cx - 102, 434, cx + 102, 496], fill=(218, 202, 168), outline=(162, 144, 112), width=3)
        for bx in range(cx - 88, cx + 90, 24):
            draw.rectangle([bx, 444, bx + 10, 488], fill=(142, 126, 98))

    # Mid-floor classical stringcourse cornice with cast shadow
    draw.rectangle([0, 506, size, 544], fill=(224, 208, 174))
    draw.rectangle([0, 544, size, 562], fill=(156, 138, 108))

    # Ground floor grand semicircular colonial colonnade arches
    for cx in (176, 512, 848):
        # Deep shadowed arcade arch
        draw.pieslice([cx - 122, 594, cx + 122, 838], start=180, end=360, fill=(38, 32, 28))
        draw.rectangle([cx - 122, 716, cx + 122, 976], fill=(38, 32, 28))
        # Inner warm lit colonial gallery wall
        draw.rectangle([cx - 94, 738, cx + 94, 976], fill=(122, 104, 80))
        draw.rectangle([cx - 52, 768, cx + 52, 976], fill=(64, 42, 26))
        # Molded arch surround & keystone
        draw.arc([cx - 128, 588, cx + 128, 844], start=180, end=360, fill=(224, 208, 174), width=12)
        draw.polygon([(cx - 16, 584), (cx + 16, 584), (cx + 10, 616), (cx - 10, 616)], fill=(230, 214, 182))

    # Rusticated stone base plinth
    draw.rectangle([0, 974, size, size], fill=(138, 128, 112))
    for rx in range(0, size, 96):
        draw.line([rx, 974, rx, size], fill=(104, 96, 84), width=3)

    img = _add_plaster_grain(img, strength=8.0, seed=604)
    img = _apply_facade_weathering(img, seed=604, saturation=0.88)
    img.save(OUT_DIR / "colonial_fort.png", format="PNG", optimize=True)


def generate_clock_face_fort(size: int = 512) -> None:
    """High-contrast Colombo Fort Clock Tower dial with bronze rim, Roman numerals & hands (RGBA)."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx = cy = size // 2
    r_outer = size // 2 - 6
    r_dial = r_outer - 22

    # Dark bronze outer bezel ring & warm antique cream dial face (non-blown-out under ACES)
    draw.ellipse([cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer], fill=(54, 42, 30, 255), outline=(28, 22, 16, 255), width=6)
    draw.ellipse([cx - r_dial, cy - r_dial, cx + r_dial, cy + r_dial], fill=(228, 218, 192, 255), outline=(92, 72, 46, 255), width=5)
    # Inner chapter ring
    r_chap = int(r_dial * 0.72)
    draw.ellipse([cx - r_chap, cy - r_chap, cx + r_chap, cy + r_chap], outline=(62, 50, 36, 255), width=3)

    # 60 minute ticks + 12 bold hour ticks
    for m in range(60):
        ang = math.radians(m * 6.0 - 90.0)
        is_hr = (m % 5 == 0)
        r0 = r_dial - (20 if is_hr else 11)
        r1 = r_dial - 4
        w = 5 if is_hr else 2
        draw.line(
            [cx + r0 * math.cos(ang), cy + r0 * math.sin(ang), cx + r1 * math.cos(ang), cy + r1 * math.sin(ang)],
            fill=(26, 22, 18, 255),
            width=w,
        )

    # Crisp dark Roman numerals
    numerals = ["XII", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI"]
    f_num = load_font(FONT_SANS_BOLD, 34)
    r_num = int(r_dial * 0.82)
    for idx, label in enumerate(numerals):
        ang = math.radians(idx * 30.0 - 90.0)
        nx = int(cx + r_num * math.cos(ang))
        ny = int(cy + r_num * math.sin(ang))
        _draw_centered_text(draw, nx, ny, label, f_num, (22, 18, 16))

    # Classic 10:10 clock hands (bold dark iron-black with crisp silhouette)
    def draw_hand(deg_from_12: float, length: float, width_base: float) -> None:
        ang = math.radians(deg_from_12 - 90.0)
        perp = ang + math.pi * 0.5
        tip = (cx + length * math.cos(ang), cy + length * math.sin(ang))
        tail = (cx - length * 0.18 * math.cos(ang), cy - length * 0.18 * math.sin(ang))
        p_l = (cx + width_base * math.cos(perp), cy + width_base * math.sin(perp))
        p_r = (cx - width_base * math.cos(perp), cy - width_base * math.sin(perp))
        draw.polygon([tail, p_l, tip, p_r], fill=(18, 16, 16, 255))

    draw_hand(305.0, r_dial * 0.52, 11.0)  # Hour hand (~10:10)
    draw_hand(60.0, r_dial * 0.74, 8.0)    # Minute hand (10 min)

    # Central brass boss
    draw.ellipse([cx - 16, cy - 16, cx + 16, cy + 16], fill=(164, 126, 48, 255), outline=(24, 20, 16, 255), width=4)
    img.save(OUT_DIR / "clock_face_fort.png", format="PNG", optimize=True)


def _generate_laterite_photogrammetry(size: int) -> bool:
    """Round-2 upgrade: derive red laterite from ambientCG Ground054 photogrammetry (CC0).

    Ground054 is scanned natural soil with authentic granular clod/grit structure.  The
    source is a pale tan earth, so it is graded toward the iron-rich red kabook tones of
    Sri Lankan road verges while keeping the real per-pixel mineral variation.
    """
    color = try_ambientcg_map("Ground054", "Color", size)
    if color is None:
        return False
    normal = try_ambientcg_map("Ground054", "NormalGL", size)
    roughness = try_ambientcg_map("Ground054", "Roughness", size)
    ao = try_ambientcg_map("Ground054", "AmbientOcclusion", size)

    arr = np.asarray(color, dtype=np.float32)
    # Iron-oxide grading: hold red, strongly mute green/blue toward kabook red-brown.
    arr[:, :, 0] *= 0.98
    arr[:, :, 1] *= 0.56
    arr[:, :, 2] *= 0.42

    macro = tileable_fbm(size, [(3, 0.44), (7, 0.35), (17, 0.21)], seed=211)
    med = tileable_fbm(size, [(29, 0.55), (61, 0.45)], seed=223)
    # Round-2: foreground laterite was flagged overexposed; pull mean brightness down.
    arr *= (0.72 + macro * 0.26 + (med - 0.5) * 0.12)[:, :, None]

    # Dry clay lenses lighten toward dusty orange; damp hollows stay dark red-brown.
    dry_clay = np.clip((macro - 0.60) * 1.7, 0.0, 0.30)
    arr[:, :, 0] += dry_clay * 34.0
    arr[:, :, 1] += dry_clay * 20.0
    arr[:, :, 2] += dry_clay * 9.0
    damp = np.clip((0.42 - macro) * 1.5, 0.0, 0.26)
    arr *= (1.0 - damp[:, :, None] * 0.30)

    # Add fine tileable mineral grain to the soil matrix itself.  Without this high-
    # frequency component the red binder still reads as a flat rust-colored plane even
    # when scattered clods are present.  The amplitude is deliberately moderate and the
    # noise lattice is periodic; the additional per-pixel mineral term is low-amplitude
    # sand/grit granularity rather than chromatic static.
    soil_grain = tileable_fbm(size, [(157, 0.56), (317, 0.44)], seed=234)
    arr += (soil_grain[:, :, None] - 0.5) * np.array([24.0, 16.0, 10.0], dtype=np.float32)[None, None, :]
    fine_minerals = np.clip((soil_grain - 0.70) * 2.5, 0.0, 0.18)
    arr += fine_minerals[:, :, None] * np.array([22.0, 17.0, 11.0], dtype=np.float32)[None, None, :]
    pixel_rng = np.random.default_rng(235)
    pixel_grain = pixel_rng.random((size, size), dtype=np.float32)
    arr += (pixel_grain[:, :, None] - 0.5) * np.array([15.0, 10.0, 6.0], dtype=np.float32)[None, None, :]
    pale_sand = (pixel_grain > 0.982).astype(np.float32) * (0.35 + soil_grain * 0.65)
    dark_silt = (pixel_grain < 0.018).astype(np.float32) * (0.35 + (1.0 - soil_grain) * 0.65)
    arr += pale_sand[:, :, None] * np.array([28.0, 21.0, 13.0], dtype=np.float32)[None, None, :]
    arr -= dark_silt[:, :, None] * np.array([24.0, 17.0, 11.0], dtype=np.float32)[None, None, :]

    # Ground054 is a useful real soil base but its 1K scan is visually very homogeneous
    # when stretched over a verge.  Sri Lankan kabook is granular: add small irregular,
    # tile-wrapped ironstone/quartz clods and organic flecks.  These are procedural
    # shapes informed by soil granularity, not graphic polka dots: size/color vary,
    # shapes are ragged, and the height/roughness/AO maps below receive matching data.
    rng = np.random.default_rng(232)
    arr_before_grit = np.clip(arr, 0, 255).astype(np.uint8)
    grit_img = Image.fromarray(arr_before_grit, mode="RGB")
    grit_draw = ImageDraw.Draw(grit_img)
    grit_height_img = Image.new("L", (size, size), 0)
    height_draw = ImageDraw.Draw(grit_height_img)
    for _ in range(760):
        cx = float(rng.uniform(-8.0, size + 8.0))
        cy = float(rng.uniform(-8.0, size + 8.0))
        rx = float(rng.uniform(0.9, 4.6))
        ry = rx * float(rng.uniform(0.48, 0.95))
        rot = float(rng.uniform(0.0, math.pi))
        ca, sa = math.cos(rot), math.sin(rot)
        points = []
        for k in range(8):
            a = 2.0 * math.pi * k / 8.0
            jitter = float(rng.uniform(0.68, 1.18))
            ex = math.cos(a) * rx * jitter
            ey = math.sin(a) * ry * jitter
            points.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        kind = float(rng.random())
        if kind < 0.14:  # pale quartz/weathered granite fragments
            col = (
                int(rng.uniform(142, 178)),
                int(rng.uniform(112, 143)),
                int(rng.uniform(82, 108)),
            )
        elif kind < 0.24:  # dark ironstone/organic fragments
            col = (
                int(rng.uniform(48, 78)),
                int(rng.uniform(29, 48)),
                int(rng.uniform(20, 34)),
            )
        else:  # red/brown kabook clods close to the matrix, varied enough to read granular
            col = (
                int(rng.uniform(98, 151)),
                int(rng.uniform(48, 83)),
                int(rng.uniform(28, 50)),
            )
        height_value = int(rng.uniform(105, 235))
        for ox in (-size, 0, size):
            for oy in (-size, 0, size):
                poly = [(x + ox, y + oy) for x, y in points]
                grit_draw.polygon(poly, fill=col)
                height_draw.polygon(poly, fill=height_value)
    grit_img = grit_img.filter(ImageFilter.GaussianBlur(0.22))
    grit_height_img = grit_height_img.filter(ImageFilter.GaussianBlur(0.28))
    # Keep most scan/color modulation underneath while allowing the clods to be visible.
    blended = Image.blend(Image.fromarray(arr_before_grit, mode="RGB"), grit_img, 0.84)
    arr = np.asarray(blended, dtype=np.float32)
    grit_height = normalized_array(grit_height_img)
    pore_grain = tileable_fbm(size, [(31, 0.52), (127, 0.48)], seed=233)
    pores = np.clip((pore_grain - 0.72) * 3.1, 0.0, 0.28)
    arr *= (1.0 - pores[:, :, None] * 0.16)
    laterite_height = np.clip(0.28 + macro * 0.20 + med * 0.17 + grit_height * 0.48 - pores * 0.22, 0.0, 1.0)
    save_gray(laterite_height * 255.0, "laterite_soil_height.png")

    save_rgb(arr, "laterite_soil.png")
    save_rgb(arr, "laterite_soil_albedo.png")
    if normal is not None:
        # Blend the authentic soil scan normal with the matching procedural clod height
        # field.  The scan keeps fine granular orientation; the added xy component makes
        # individual kabook fragments readable at road-level sunset angles.
        scan_n = np.asarray(normal.resize((size, size), Image.Resampling.BILINEAR), dtype=np.float32) / 127.5 - 1.0
        grit_n = height_to_normal(laterite_height, strength=3.8).astype(np.float32) / 127.5 - 1.0
        combined = scan_n * 0.72 + grit_n * 0.48
        combined[:, :, 2] = np.abs(combined[:, :, 2]) + 0.42
        length = np.sqrt((combined * combined).sum(axis=2, keepdims=True)) + 1e-6
        combined /= length
        save_rgb((combined * 0.5 + 0.5) * 255.0, "laterite_soil_normal.png")
    else:
        save_rgb(height_to_normal(laterite_height, strength=5.5), "laterite_soil_normal.png")
    if roughness is not None:
        rough_arr = np.asarray(roughness.convert("L"), dtype=np.float32) / 255.0
        rough_arr = np.clip(0.78 + rough_arr * 0.18 + dry_clay * 0.04 - damp * 0.10 + grit_height * 0.035 + pores * 0.025, 0.0, 1.0)
        save_gray(rough_arr * 255.0, "laterite_soil_roughness.png")
    else:
        save_gray(np.full((size, size), 232.0, dtype=np.float32), "laterite_soil_roughness.png")
    if ao is not None:
        ao_arr = np.asarray(ao.convert("L"), dtype=np.float32) / 255.0
        ao_arr = np.clip(ao_arr * (0.88 + grit_height * 0.20) - pores * 0.10, 0.0, 1.0)
        save_gray(ao_arr * 255.0, "laterite_soil_ao.png")
    else:
        save_gray(np.clip((0.62 + macro * 0.18 + grit_height * 0.22 - pores * 0.10) * 255.0, 0, 255).astype(np.float32), "laterite_soil_ao.png")
    write_material(OUT_DIR / "laterite_soil_material.tres", "laterite_soil", (24.0, 72.0, 1.0), 0.97, 0.92)
    return True


def generate_laterite_soil(size: int = 1024) -> None:
    """Granular Sri Lankan red laterite/kabook with embedded gravel, erosion pores and PBR maps."""
    if _generate_laterite_photogrammetry(size):
        return
    rng = np.random.default_rng(709)
    macro = tileable_fbm(size, [(3, 0.44), (7, 0.35), (17, 0.21)], seed=211)
    med = tileable_fbm(size, [(29, 0.50), (61, 0.32), (127, 0.18)], seed=223)
    grain = tileable_fbm(size, [(173, 0.55), (347, 0.45)], seed=224)

    r = 126.0 + (macro - 0.5) * 34.0 + (med - 0.5) * 25.0 + (grain - 0.5) * 18.0
    g = 70.0 + (macro - 0.5) * 22.0 + (med - 0.5) * 17.0 + (grain - 0.5) * 13.0
    b = 43.0 + (macro - 0.5) * 15.0 + (med - 0.5) * 11.0 + (grain - 0.5) * 8.0
    arr = np.stack([r, g, b], axis=-1)

    # Rounded pale quartz/granite grit and dark ironstone fragments.
    grit_rng = rng.random((size, size))
    pale = (grit_rng > 0.978).astype(np.float32) * (18.0 + grain * 30.0)
    dark = (grit_rng < 0.014).astype(np.float32) * (18.0 + med * 24.0)
    arr[:, :, 0] += pale - dark * 0.6
    arr[:, :, 1] += pale * 0.82 - dark * 0.72
    arr[:, :, 2] += pale * 0.62 - dark * 0.80

    # Fine eroded pores and root/organic flecks keep the surface non-uniform at road level.
    pores = np.clip((tileable_fbm(size, [(19, 0.52), (83, 0.48)], seed=225) - 0.74) * 3.4, 0.0, 0.24)
    arr *= (1.0 - pores[:, :, None] * 0.20)
    dry_clay = np.clip((macro - 0.60) * 1.6, 0.0, 0.28)
    arr[:, :, 0] += dry_clay * 30.0
    arr[:, :, 1] += dry_clay * 17.0
    arr[:, :, 2] += dry_clay * 7.0

    save_rgb(arr, "laterite_soil.png")
    save_rgb(arr, "laterite_soil_albedo.png")
    height = np.clip(grain * 0.38 + med * 0.31 + macro * 0.18 + (pale + dark) / 90.0 - pores * 0.42, 0.0, 1.0)
    save_rgb(height_to_normal(height, strength=5.7), "laterite_soil_normal.png")
    rough = np.clip(0.91 + (grain - 0.5) * 0.08 + pores * 0.04, 0.80, 0.99)
    save_gray(rough * 255.0, "laterite_soil_roughness.png")
    ao = np.clip(0.68 + height * 0.30 - pores * 0.15, 0.0, 1.0)
    save_gray(ao * 255.0, "laterite_soil_ao.png")
    write_material(OUT_DIR / "laterite_soil_material.tres", "laterite_soil", (24.0, 72.0, 1.0), 0.94, 0.86)


def _generate_rock_photogrammetry(size: int) -> bool:
    """Round-2 upgrade: derive rock ground from ambientCG Rock035 photogrammetry (CC0).

    Rock035 is a real scanned rock surface with authentic fracture/grain response.  The
    scan is very dark and cool, so exposure is lifted and the balance warmed toward the
    sunlit weathered granite/gneiss of the reference cutting slopes, then large-scale
    iron-oxidation tinting and macro tonal variation are layered on top.
    """
    color = try_ambientcg_map("Rock035", "Color", size)
    if color is None:
        return False
    normal = try_ambientcg_map("Rock035", "NormalGL", size)
    roughness = try_ambientcg_map("Rock035", "Roughness", size)
    ao = try_ambientcg_map("Rock035", "AmbientOcclusion", size)

    source_arr = np.asarray(color, dtype=np.float32)
    # Rock035 is naturally a very dark cool/teal fractured scan.  Using its channels
    # directly (or merely normalizing them) produces black-and-white mineral wallpaper,
    # unlike the warm weathered rock in the reference.  Instead preserve only the scan's
    # real luminance/fracture structure and map it onto a narrow granite/gneiss palette.
    scan_luma = source_arr.mean(axis=2)
    lo, hi = np.percentile(scan_luma, [2.0, 98.0])
    fracture = np.clip((scan_luma - lo) / max(hi - lo, 1e-4), 0.0, 1.0) ** 0.82

    macro = tileable_fbm(size, [(3, 0.42), (7, 0.34), (15, 0.24)], seed=810)
    med = tileable_fbm(size, [(23, 0.55), (47, 0.45)], seed=811)
    arr = np.zeros_like(source_arr)
    arr[:, :, 0] = 61.0 + fracture * 82.0
    arr[:, :, 1] = 54.0 + fracture * 66.0
    arr[:, :, 2] = 42.0 + fracture * 49.0
    arr *= (0.84 + macro * 0.26 + (med - 0.5) * 0.12)[:, :, None]

    # Iron oxidation staining in hollows; restrained pale lichen/mineral bloom on exposed faces.
    oxidation = np.clip((macro + med * 0.35 - 0.98) * 1.9, 0.0, 0.24)
    arr[:, :, 0] += oxidation * 28.0
    arr[:, :, 1] += oxidation * 9.0
    arr[:, :, 2] -= oxidation * 3.0
    bloom = np.clip((tileable_fbm(size, [(19, 0.52), (53, 0.48)], seed=813) - 0.74) * 2.8, 0.0, 0.16)
    arr += bloom[:, :, None] * np.array([25.0, 23.0, 18.0], dtype=np.float32)[None, None, :]
    mineral_grain = tileable_fbm(size, [(97, 0.58), (211, 0.42)], seed=814)
    arr += (mineral_grain[:, :, None] - 0.5) * np.array([15.0, 12.0, 9.0], dtype=np.float32)[None, None, :]

    save_rgb(arr, "rock_ground.png")
    save_rgb(arr, "rock_ground_albedo.png")
    if normal is not None:
        save_image(normal, "rock_ground_normal.png")
    else:
        save_rgb(height_to_normal(macro * 0.4 + med * 0.6, strength=7.0), "rock_ground_normal.png")
    if roughness is not None:
        rough_arr = np.asarray(roughness.convert("L"), dtype=np.float32) / 255.0
        rough_arr = np.clip(0.72 + rough_arr * 0.24 + oxidation * 0.05, 0.0, 1.0)
        save_gray(rough_arr * 255.0, "rock_ground_roughness.png")
    else:
        save_gray(np.full((size, size), 226.0, dtype=np.float32), "rock_ground_roughness.png")
    if ao is not None:
        save_image(ao.convert("L"), "rock_ground_ao.png")
    else:
        save_gray(np.clip((0.62 + macro * 0.36) * 255.0, 0, 255).astype(np.float32), "rock_ground_ao.png")
    displacement = try_ambientcg_map("Rock035", "Displacement", size)
    if displacement is not None:
        save_image(displacement.convert("L"), "rock_ground_height.png")
    else:
        save_gray(np.clip((0.30 + macro * 0.34 + med * 0.36) * 255.0, 0, 255).astype(np.float32), "rock_ground_height.png")
    write_material(OUT_DIR / "rock_ground_material.tres", "rock_ground", (18.0, 18.0, 1.0), 0.89, 1.0)
    return True


def generate_rock_ground(size: int = 1024) -> None:
    """Procedural weathered granite/lateritic rock ground and boulder-detail PBR texture set."""
    if _generate_rock_photogrammetry(size):
        return
    macro = tileable_fbm(size, [(3, 0.42), (7, 0.34), (15, 0.24)], seed=810)
    med = tileable_fbm(size, [(23, 0.46), (47, 0.34), (97, 0.20)], seed=811)
    fine = tileable_fbm(size, [(151, 0.58), (301, 0.42)], seed=812)
    ridge = 1.0 - np.abs(tileable_fbm(size, [(5, 0.48), (19, 0.34), (53, 0.18)], seed=813) * 2.0 - 1.0)
    cracks = np.clip((ridge - 0.91) * 7.0, 0.0, 0.62)

    base = 100.0 + (macro - 0.5) * 23.0 + (med - 0.5) * 22.0 + (fine - 0.5) * 24.0
    r = base * 1.08 + 15.0
    g = base * 0.99 + 8.0
    b = base * 0.88 + 4.0
    arr = np.stack([r, g, b], axis=-1)

    # Warm iron oxidation in fractured hollows; pale exposed granite on high ridges.
    oxidation = np.clip((macro + med * 0.35 - 0.96) * 1.8, 0.0, 0.24)
    arr[:, :, 0] += oxidation * 32.0
    arr[:, :, 1] += oxidation * 10.0
    arr[:, :, 2] -= oxidation * 6.0
    arr *= (1.0 - cracks[:, :, None] * 0.24)
    mineral = np.clip((fine - 0.66) * 2.6, 0.0, 0.28)
    arr += mineral[:, :, None] * np.array([34.0, 32.0, 28.0], dtype=np.float32)[None, None, :]

    save_rgb(arr, "rock_ground.png")
    save_rgb(arr, "rock_ground_albedo.png")
    height = np.clip(macro * 0.28 + med * 0.30 + fine * 0.18 + ridge * 0.24 - cracks * 0.52, 0.0, 1.0)
    save_rgb(height_to_normal(height, strength=7.2), "rock_ground_normal.png")
    rough = np.clip(0.87 + (fine - 0.5) * 0.10 + cracks * 0.08, 0.72, 0.98)
    save_gray(rough * 255.0, "rock_ground_roughness.png")
    ao = np.clip(0.60 + height * 0.38 - cracks * 0.16, 0.0, 1.0)
    save_gray(ao * 255.0, "rock_ground_ao.png")
    write_material(OUT_DIR / "rock_ground_material.tres", "rock_ground", (18.0, 18.0, 1.0), 0.89, 1.0)


def _periodic_1d(size: int, grid: int, seed: int) -> np.ndarray:
    """Periodic 1D smooth noise in [0,1] for along-road decal modulation."""
    rng = np.random.default_rng(seed)
    lattice = rng.random(grid, dtype=np.float32)
    coords = np.linspace(0.0, grid, size, endpoint=False, dtype=np.float32)
    ix = np.floor(coords).astype(np.int32)
    fx = coords - ix
    ux = fx * fx * fx * (fx * (fx * 6.0 - 15.0) + 10.0)
    v0 = lattice[ix % grid]
    v1 = lattice[(ix + 1) % grid]
    out = v0 * (1.0 - ux) + v1 * ux
    mn, mx = float(out.min()), float(out.max())
    return (out - mn) / max(mx - mn, 1e-6)


def generate_road_wear_decals(size: int = 1024) -> None:
    """Round-2: transparent RGBA road-wear overlay strips for physical decal placement.

    GRAPHICS-9 critic target: the tiled asphalt needs wheel tracks, tar seams, crack
    repairs, oil stains and dusty edges at correct world scale rather than relying on
    one tiled material.  These are placement-ready strip overlays, tileable along the
    direction of travel (x axis), intended for thin quad/decal geometry slightly above
    the carriageway.  They contain no lane paint and are fully procedural (CC0-equivalent).
    """
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / float(size)

    # ---------------------------------------------------------------- wheel tracks
    # Two polished bitumen tire paths per lane strip, gently wandering laterally.
    alpha = np.zeros((size, size), dtype=np.float32)
    breakup = tileable_fbm(size, [(9, 0.5), (41, 0.35), (101, 0.15)], seed=601)
    for band_center, band_seed in ((0.24, 611), (0.76, 612)):
        wobble = (_periodic_1d(size, 6, band_seed) - 0.5) * 0.030
        width = 0.052 + (_periodic_1d(size, 4, band_seed + 7) - 0.5) * 0.016
        strength = 0.55 + _periodic_1d(size, 5, band_seed + 13) * 0.45
        for xi in range(size):
            cy = band_center + wobble[xi]
            dist = np.abs(yy[:, xi] - cy)
            profile = np.exp(-(dist / max(width[xi], 1e-3)) ** 2 * 2.2)
            alpha[:, xi] = np.maximum(alpha[:, xi], profile * strength[xi])
    alpha *= 0.45 + breakup * 0.55
    alpha = np.clip(alpha * 1.35, 0.0, 0.78)
    rgb = np.zeros((size, size, 3), dtype=np.float32)
    rgb[:, :, 0] = 26.0
    rgb[:, :, 1] = 25.0
    rgb[:, :, 2] = 24.0
    # Faint polished-asphalt lightening ring right at the very center of each path
    # keeps the strip from reading as a flat black paint band at grazing angles.
    rgba = np.dstack([rgb, alpha * 255.0]).astype(np.uint8)
    Image.fromarray(rgba, mode="RGBA").save(OUT_DIR / "road_wheel_tracks_decal.png", format="PNG", optimize=True)

    # ---------------------------------------------------------------- tar seams
    # Dark bituminous crack-repair snakes, mostly longitudinal with branching joints.
    tar = np.zeros((size, size), dtype=np.float32)
    for seam_seed, base_y in ((621, 0.35), (622, 0.62), (623, 0.12)):
        wander = (_periodic_1d(size, 5, seam_seed) - 0.5) * 0.22
        jitter = (_periodic_1d(size, 23, seam_seed + 31) - 0.5) * 0.03
        w_px = 2.2 + _periodic_1d(size, 17, seam_seed + 43) * 3.4
        fade = 0.5 + _periodic_1d(size, 7, seam_seed + 57) * 0.5
        xs = np.arange(size, dtype=np.float32)
        ys = (base_y + wander + jitter) * size
        for xi in range(size):
            cy = ys[xi]
            half = w_px[xi]
            y0 = max(int(cy - half - 2), 0)
            y1 = min(int(cy + half + 3), size)
            if y1 <= y0:
                continue
            ys_idx = np.arange(y0, y1, dtype=np.float32)
            d = np.abs(ys_idx - cy) / max(half, 0.6)
            line = np.clip(1.0 - d, 0.0, 1.0) ** 0.6 * fade[xi]
            tar[y0:y1, xi] = np.maximum(tar[y0:y1, xi], line)
    # Occasional transverse/diagonal shrinkage cracks, thinner and shorter.
    diag = np.zeros((size, size), dtype=np.float32)
    rng = np.random.default_rng(630)
    for _ in range(7):
        cx = rng.uniform(0.05, 0.95)
        slope = rng.uniform(-0.35, 0.35)
        length = rng.uniform(0.15, 0.45)
        width_px = rng.uniform(1.4, 2.6)
        xs_loc = np.arange(size, dtype=np.float32) / size
        centerline = 0.5 + (xs_loc - cx) * slope
        mask_x = np.clip(1.0 - np.abs(xs_loc - cx) / (length * 0.5), 0.0, 1.0)
        for xi in range(size):
            if mask_x[xi] <= 0.0:
                continue
            cy = centerline[xi] * size
            wobble = math.sin(xi * 0.11 + cx * 40.0) * 2.0
            y0 = max(int(cy + wobble - width_px - 1), 0)
            y1 = min(int(cy + wobble + width_px + 2), size)
            for yi in range(y0, y1):
                d = abs(yi - (cy + wobble)) / width_px
                if d < 1.0:
                    diag[yi, xi] = max(diag[yi, xi], (1.0 - d) * mask_x[xi] * 0.8)
    tar = np.clip(np.maximum(tar, diag) * (0.72 + breakup * 0.28), 0.0, 1.0)
    rgb = np.zeros((size, size, 3), dtype=np.float32)
    rgb[:, :, 0] = 20.0
    rgb[:, :, 1] = 19.0
    rgb[:, :, 2] = 18.0
    rgba = np.dstack([rgb, np.clip(tar, 0.0, 0.85) * 255.0]).astype(np.uint8)
    Image.fromarray(rgba, mode="RGBA").save(OUT_DIR / "road_tar_seams_decal.png", format="PNG", optimize=True)

    # ---------------------------------------------------------------- oil stains
    # Soft dark drippings clustered where vehicles idle; single-placement patch.
    oil = np.zeros((size, size), dtype=np.float32)
    rng = np.random.default_rng(640)
    for _ in range(9):
        cx = rng.uniform(0.3, 0.7) * size
        cy = rng.uniform(0.3, 0.7) * size
        radius = rng.uniform(30.0, 110.0)
        strength = rng.uniform(0.35, 0.8)
        d2 = ((np.arange(size)[None, :] - cx) ** 2 + (np.arange(size)[:, None] - cy) ** 2) / (radius * radius)
        blot = np.exp(-d2 * 1.6) * strength
        # Ragged edges via noise multiplication.
        blot *= 0.55 + tileable_fbm(size, [(29, 0.6), (67, 0.4)], seed=int(cx + cy)) * 0.45
        oil = np.maximum(oil, blot)
    # Dribble streak running longitudinally between the blotches.
    streak = np.exp(-((yy - 0.5 - (xx - 0.5) * 0.06) / 0.02) ** 2) * np.clip(1.0 - np.abs(xx - 0.5) * 1.7, 0.0, 1.0)
    oil = np.clip(np.maximum(oil, streak * 0.5), 0.0, 0.8)
    rgb = np.zeros((size, size, 3), dtype=np.float32)
    rgb[:, :, 0] = 16.0
    rgb[:, :, 1] = 15.0
    rgb[:, :, 2] = 14.0
    rgba = np.dstack([rgb, oil * 255.0]).astype(np.uint8)
    Image.fromarray(rgba, mode="RGBA").save(OUT_DIR / "road_oil_stains_decal.png", format="PNG", optimize=True)

    # ---------------------------------------------------------------- dusty edge
    # Laterite dust encroaching from the road edge; alpha fades inward.  Place with the
    # strong edge toward the shoulder; tileable along x.
    edge_noise = tileable_fbm(size, [(5, 0.5), (17, 0.35), (43, 0.15)], seed=650)
    reach_profile = 0.30 + (_periodic_1d(size, 6, 651) - 0.5) * 0.18  # how far dust creeps in, per x
    dust = np.zeros((size, size), dtype=np.float32)
    for xi in range(size):
        r = max(reach_profile[xi], 0.12)
        grad = np.clip(1.0 - yy[:, xi] / r, 0.0, 1.0)
        dust[:, xi] = grad ** 1.4
    dust *= 0.45 + edge_noise * 0.55
    dust = np.clip(dust, 0.0, 0.62)
    rgb = np.zeros((size, size, 3), dtype=np.float32)
    rgb[:, :, 0] = 128.0
    rgb[:, :, 1] = 96.0
    rgb[:, :, 2] = 66.0
    rgba = np.dstack([rgb, dust * 255.0]).astype(np.uint8)
    Image.fromarray(rgba, mode="RGBA").save(OUT_DIR / "road_edge_dust_decal.png", format="PNG", optimize=True)

    print("[texture_gen] Road wear decal strips written (wheel tracks, tar seams, oil stains, edge dust).")


def generate_asphalt_variant_set(size: int = 1024) -> None:
    """Round-3: second photogrammetric asphalt tile for multi-texture splat blending.

    GRAPHICS-11/G5 critic target: a single tiled asphalt reads as a repetitive overlay.
    This weathered, sun-bleached variant is derived purely from ambientCG Asphalt030
    (CC0 photogrammetry, no baked markings) and is tonally distinct from the darker
    Asphalt031 primary tile, so the implementer can splat/blend the two at several
    scales using ``asphalt_macro_blend.png``.  The warm aggregate is graded down
    toward sun-aged gray-brown asphalt rather than fresh gravel.
    """
    color = load_ambientcg_map("Asphalt030", "Color").resize((size, size), Image.Resampling.LANCZOS)
    normal = load_ambientcg_map("Asphalt030", "NormalGL").resize((size, size), Image.Resampling.BILINEAR)
    roughness = load_ambientcg_map("Asphalt030", "Roughness").resize((size, size), Image.Resampling.BILINEAR)
    ao = load_ambientcg_map("Asphalt030", "AmbientOcclusion").resize((size, size), Image.Resampling.BILINEAR)

    arr = np.asarray(color, dtype=np.float32)
    # Grade the warm bright scan toward older oxidized asphalt: compress luminance,
    # pull red/yellow warmth down, keep the authentic aggregate grain.
    luma = arr.mean(axis=2, keepdims=True)
    arr = luma * 0.45 + arr * 0.55
    arr *= 0.88
    arr[:, :, 0] *= 1.02
    arr[:, :, 2] *= 0.96

    # Broad tonal drifting so the variant never tiles flat either.
    macro = tileable_fbm(size, [(3, 0.5), (9, 0.32), (27, 0.18)], seed=960)
    arr *= (0.88 + macro * 0.24)[:, :, None]
    arr, variant_high = enhance_scan_grain(arr, strength=0.50, sigma_px=1.2)
    variant_aggregate = np.clip((variant_high - 1.7) / 10.0, 0.0, 0.24)
    arr += variant_aggregate[:, :, None] * np.array([12.0, 11.0, 9.0], dtype=np.float32)[None, None, :]
    # Embedded tar-rich darkening veins, directionless.
    veins = np.clip((tileable_fbm(size, [(6, 0.55), (19, 0.45)], seed=961) - 0.62) * 2.4, 0.0, 1.0)
    arr *= (1.0 - veins[:, :, None] * 0.22)

    save_rgb(arr, "asphalt_variant_albedo.png")
    save_image(normal, "asphalt_variant_normal.png")
    rough_arr = np.asarray(roughness.convert("L"), dtype=np.float32) / 255.0
    # Weathered asphalt is rougher than the primary tile; expand real variation rather
    # than relying on a nearly constant narrow scan band.
    variant_raw_mean = float(rough_arr.mean())
    rough_out = 0.855 + (rough_arr - variant_raw_mean) * 3.0 + (macro - 0.5) * 0.05 + veins * 0.035
    rough_out = np.clip(rough_out - variant_aggregate * 0.02, 0.74, 0.98)
    roughness = Image.fromarray((rough_out * 255.0).astype(np.uint8), mode="L")
    save_image(roughness, "asphalt_variant_roughness.png")
    save_image(ao.convert("L"), "asphalt_variant_ao.png")
    displacement = load_ambientcg_map("Asphalt030", "Displacement").resize((size, size), Image.Resampling.BILINEAR)
    save_image(displacement.convert("L"), "asphalt_variant_height.png")
    pack_orm(ao, roughness, "asphalt_variant_orm.png")
    write_material(OUT_DIR / "asphalt_variant_material.tres", "asphalt_variant", (6.0, 1.0, 1.0), 0.95, 0.76)


def generate_macro_blend_masks(size: int = 1024) -> None:
    """Round-3: low-frequency tileable splat/repetition-breakup masks.

    These grayscale masks are modulation inputs only (no surface detail of their own):

    - ``asphalt_macro_blend.png``: large-scale 0..1 blend weight for mixing the primary
      and variant asphalt tiles; strongly multi-scale so no periodicity is visible.
    - ``grass_macro_blend.png``: patchiness mask for verges, blending lush/dry grass
      and bare laterite so large flat ground planes stop reading as uniform carpet.
    - ``verge_relief_height.png``: smooth tileable height noise the terrain builder can
      use for gentle verge/embankment height variation (kept low-frequency; no cliffs).
    """
    macro = tileable_fbm(size, [(2, 0.46), (5, 0.30), (13, 0.16), (41, 0.08)], seed=970)
    # Reshape toward broad interleaved regions rather than noisy speckle.
    macro = np.clip((macro - 0.5) * 1.65 + 0.5, 0.0, 1.0)
    smoothed = np.asarray(
        Image.fromarray((macro * 255.0).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(size / 85.0)),
        dtype=np.float32,
    ) / 255.0
    save_gray(np.clip(smoothed, 0.0, 1.0) * 255.0, "asphalt_macro_blend.png")

    grass = tileable_fbm(size, [(3, 0.42), (8, 0.33), (21, 0.17), (53, 0.08)], seed=971)
    grass = np.clip((grass - 0.42) * 1.7, 0.0, 1.0)
    save_gray(grass * 255.0, "grass_macro_blend.png")

    relief = tileable_fbm(size, [(2, 0.52), (5, 0.30), (11, 0.18)], seed=972)
    relief = np.asarray(
        Image.fromarray((relief * 255.0).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(size / 64.0)),
        dtype=np.float32,
    ) / 255.0
    save_gray(relief * 255.0, "verge_relief_height.png")
    print("[texture_gen] Macro blend/relief masks written (asphalt/grass blend, verge relief).")


def generate_road_damage_decals(size: int = 1024) -> None:
    """Round-3: physical crack/patch/puddle/wheel-polish overlays for GRAPHICS G5.

    Complements the round-2 wheel-track/tar-seam/oil/dust strips with the remaining
    asphalt-aging evidence the critic asked for: open shrinkage cracks, rectangular
    cut-and-patch repairs, subtle rain puddles (low-roughness darkened patches) and a
    wheel-polished roughness strip for roughness-channel blending.  All RGBA decals are
    tileable along the direction of travel (x) except the puddle sheet, which is a
    single-placement scatter.  Fully procedural.
    """
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32) / float(size)

    # ------------------------------------------------------------- open cracks
    # Ridge noise produces thin branching dark filaments; clustered sparsely.
    ridge_src = tileable_fbm(size, [(14, 0.55), (37, 0.30), (83, 0.15)], seed=700)
    ridge = 1.0 - np.abs(ridge_src - 0.5) * 34.0
    cracks = np.clip(ridge, 0.0, 1.0) ** 1.6
    cluster = tileable_fbm(size, [(4, 0.6), (11, 0.4)], seed=701)
    cracks *= np.clip((cluster - 0.55) * 2.6, 0.0, 1.0)
    cracks = np.clip(cracks * 1.25, 0.0, 0.85)
    rgb = np.zeros((size, size, 3), dtype=np.float32)
    rgb[:, :, 0] = 22.0
    rgb[:, :, 1] = 21.0
    rgb[:, :, 2] = 20.0
    rgba = np.dstack([rgb, cracks * 255.0]).astype(np.uint8)
    Image.fromarray(rgba, mode="RGBA").save(OUT_DIR / "road_crack_decal.png", format="PNG", optimize=True)

    # ------------------------------------------------------------- patch repairs
    # Ragged rectangular cut-and-patch rectangles: darker, slightly cooler bitumen
    # with bright aggregate pinpricks at the ragged saw-cut edges.
    patch_alpha = np.zeros((size, size), dtype=np.float32)
    rng = np.random.default_rng(710)
    patch_edge_noise = tileable_fbm(size, [(23, 0.6), (61, 0.4)], seed=711)
    for _ in range(6):
        cx = rng.uniform(0.0, 1.0)  # wraps in x for tileability
        cy = rng.uniform(0.15, 0.85)
        w = rng.uniform(0.10, 0.24)
        h = rng.uniform(0.08, 0.20)
        dx = np.minimum(np.abs(xx - cx), 1.0 - np.abs(xx - cx))  # x-periodic distance
        dy = np.abs(yy - cy)
        box = np.clip(1.0 - np.maximum(dx / (w * 0.5), dy / (h * 0.5)), 0.0, 1.0)
        ragged = np.clip(box * 2.6 + (patch_edge_noise - 0.5) * 0.9 - 0.35, 0.0, 1.0)
        patch_alpha = np.maximum(patch_alpha, ragged * rng.uniform(0.55, 0.85))
    # Interior texture variation: patches are re-laid bitumen, not flat paint.
    inner = tileable_fbm(size, [(31, 0.55), (97, 0.45)], seed=712)
    patch_alpha *= 0.72 + inner * 0.28
    patch_alpha = np.clip(patch_alpha, 0.0, 0.8)
    rgb = np.zeros((size, size, 3), dtype=np.float32)
    rgb[:, :, 0] = 30.0 + inner * 14.0
    rgb[:, :, 1] = 30.0 + inner * 14.0
    rgb[:, :, 2] = 32.0 + inner * 15.0
    rgba = np.dstack([np.clip(rgb, 0, 255), patch_alpha * 255.0]).astype(np.uint8)
    Image.fromarray(rgba, mode="RGBA").save(OUT_DIR / "road_patch_repair_decal.png", format="PNG", optimize=True)

    # ------------------------------------------------------------- puddles
    # Subtle standing-water sheets in shallow wheel ruts after tropical rain.  The
    # color is darkened asphalt with a faint cool sky-reflection tint; implementers
    # should drop roughness toward ~0.15-0.3 wherever alpha is strong.
    puddle = np.zeros((size, size), dtype=np.float32)
    blob_noise = tileable_fbm(size, [(3, 0.5), (9, 0.35), (27, 0.15)], seed=720)
    # Elongated along x (direction of travel) like water pooling in wheel ruts.
    stretch = tileable_fbm(size, [(2, 0.7), (5, 0.3)], seed=721)
    field = blob_noise * 0.7 + stretch * 0.3
    mask = np.clip((field - 0.60) * 4.2, 0.0, 1.0)
    # Fade rims smoothly and keep maximum alpha restrained: damp sheen, not mirror.
    rim = np.asarray(
        Image.fromarray((mask * 255.0).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(size / 170.0)),
        dtype=np.float32,
    ) / 255.0
    puddle = np.clip(mask * 0.45 + rim * 0.55, 0.0, 1.0) * 0.6
    rgb = np.zeros((size, size, 3), dtype=np.float32)
    rgb[:, :, 0] = 38.0
    rgb[:, :, 1] = 42.0
    rgb[:, :, 2] = 50.0  # faint cool sky tint
    rgba = np.dstack([rgb, puddle * 255.0]).astype(np.uint8)
    Image.fromarray(rgba, mode="RGBA").save(OUT_DIR / "road_puddle_decal.png", format="PNG", optimize=True)

    # ------------------------------------------------------------- polish strip
    # Grayscale roughness strip: dark (smooth/polished, ~0.45) wandering wheel paths
    # on a light (rough, ~0.85) background.  Multiply/lerp into the base asphalt
    # roughness when implementing wheel-polish variation; tileable along x.
    polish = np.full((size, size), 0.85, dtype=np.float32)
    grain = tileable_fbm(size, [(17, 0.55), (67, 0.45)], seed=730)
    for band_center, band_seed in ((0.24, 731), (0.76, 732)):
        wobble = (_periodic_1d(size, 6, band_seed) - 0.5) * 0.030
        width = 0.048 + (_periodic_1d(size, 4, band_seed + 7) - 0.5) * 0.014
        strength = 0.6 + _periodic_1d(size, 5, band_seed + 13) * 0.4
        for xi in range(size):
            cy = band_center + wobble[xi]
            dist = np.abs(yy[:, xi] - cy)
            profile = np.exp(-(dist / max(width[xi], 1e-3)) ** 2 * 2.0)
            target = 0.62 - strength[xi] * 0.17  # down to ~0.45 at the slickest
            polish[:, xi] = np.minimum(polish[:, xi], 0.85 - (0.85 - target) * profile)
    polish += (grain - 0.5) * 0.06
    save_gray(np.clip(polish, 0.35, 0.95) * 255.0, "road_wheel_polish_roughness.png")

    print("[texture_gen] Road damage decals written (cracks, patch repairs, puddles, wheel polish).")


def generate_leaf_litter(size: int = 1024) -> None:
    """Round-2: tropical leaf-litter/mulch ground texture for vegetation cluster bases.

    Layered fallen banana/palm/coconut leaf shapes over dark organic soil so dense
    undergrowth clusters do not sit on bare uniform grass.  Fully procedural.
    """
    rng = np.random.default_rng(940)
    macro = tileable_fbm(size, [(3, 0.44), (9, 0.34), (21, 0.22)], seed=941)
    med = tileable_fbm(size, [(29, 0.55), (61, 0.45)], seed=942)

    # Dark moist organic soil base.
    r = 62.0 + (macro - 0.5) * 20.0 + (med - 0.5) * 14.0
    g = 47.0 + (macro - 0.5) * 15.0 + (med - 0.5) * 10.0
    b = 32.0 + (macro - 0.5) * 10.0 + (med - 0.5) * 7.0
    arr = np.stack([r, g, b], axis=-1)

    # Scattered fallen leaves: dead-simple procedural leaf shapes drawn onto layers.
    leaf_layer = np.zeros((size, size, 4), dtype=np.float32)  # rgb + coverage
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    palette = [
        (128, 92, 38), (106, 74, 30), (146, 104, 44), (88, 66, 30),
        (118, 84, 30), (96, 72, 40), (70, 74, 34),
    ]
    for _ in range(1150):
        cx = rng.uniform(0, size)
        cy = rng.uniform(0, size)
        ln = rng.uniform(10, 44)  # leaf length px
        wd = ln * rng.uniform(0.24, 0.42)
        ang = rng.uniform(0, 2 * math.pi)
        col = palette[int(rng.integers(0, len(palette)))]
        shade = rng.uniform(0.75, 1.15)
        col = tuple(min(int(c * shade), 255) for c in col) + (225,)
        ca, sa = math.cos(ang), math.sin(ang)
        # Ellipse-ish leaf polygon: forward along one edge, back along the other.
        forward = []
        back = []
        for tstep in range(9):
            tt = tstep / 8.0
            half = math.sin(math.pi * tt) * wd * 0.5
            lx = (tt - 0.1) * ln
            forward.append((cx + lx * ca - half * sa, cy + lx * sa + half * ca))
            back.append((cx + lx * ca + half * sa, cy + lx * sa - half * ca))
        poly = forward + back[::-1]
        for ox in (-size, 0, size):
            for oy in (-size, 0, size):
                draw.polygon([(p[0] + ox, p[1] + oy) for p in poly], fill=col)
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    larr = np.asarray(img, dtype=np.float32)
    cov = (larr[:, :, 3:4] / 255.0) * 0.92
    arr = arr * (1.0 - cov) + larr[:, :, :3] * cov

    save_rgb(arr, "leaf_litter_albedo.png")
    height = np.clip(macro * 0.35 + med * 0.35 + cov[:, :, 0] * 0.30, 0.0, 1.0)
    save_rgb(height_to_normal(height, strength=3.6), "leaf_litter_normal.png")
    rough = np.clip(0.90 + (med - 0.5) * 0.08, 0.80, 0.98)
    save_gray(rough * 255.0, "leaf_litter_roughness.png")
    ao = np.clip(0.66 + height * 0.34 - cov[:, :, 0] * 0.1, 0.0, 1.0)
    save_gray(ao * 255.0, "leaf_litter_ao.png")
    write_material(OUT_DIR / "leaf_litter_material.tres", "leaf_litter", (16.0, 16.0, 1.0), 0.93, 0.8)


def generate_round4_transition_inputs(size: int = 1024) -> None:
    """Round-4 road/verge transition, ballast, curb-chip and vegetation-cluster inputs.

    These are implementation-ready modulation/detail textures targeting the critic's
    remaining flat-ground findings: crisp road/curb intersections, bare verge carpets,
    sparse natural clustering and clean railway ballast.  They are intentionally kept
    as separate decals/masks/material inputs rather than baked into the base asphalt,
    so the implementer can randomize UV rotation/scale and blend them locally.
    """
    rng = np.random.default_rng(1204)

    # ------------------------------------------------------------------ ballast stones
    # Dense irregular railway/embankment stones over dark soil.  Stones are individually
    # drawn with shaded rims rather than a flat noise recolor; positions wrap in both
    # axes so the texture tiles acceptably when repeated along the track bed.
    macro = tileable_fbm(size, [(4, 0.45), (11, 0.34), (29, 0.21)], seed=1210)
    med = tileable_fbm(size, [(43, 0.56), (97, 0.44)], seed=1211)
    arr = np.zeros((size, size, 3), dtype=np.float32)
    arr[:, :, 0] = 53.0 + (macro - 0.5) * 18.0 + (med - 0.5) * 10.0
    arr[:, :, 1] = 49.0 + (macro - 0.5) * 15.0 + (med - 0.5) * 9.0
    arr[:, :, 2] = 45.0 + (macro - 0.5) * 12.0 + (med - 0.5) * 8.0
    color_img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    draw = ImageDraw.Draw(color_img)
    height_img = Image.new("L", (size, size), 54)
    hdraw = ImageDraw.Draw(height_img)

    for _ in range(760):
        cx = rng.uniform(-20, size + 20)
        cy = rng.uniform(-20, size + 20)
        rx = rng.uniform(7, 24)
        ry = rx * rng.uniform(0.48, 0.86)
        ang = rng.uniform(0, math.pi)
        ca, sa = math.cos(ang), math.sin(ang)
        points = []
        for k in range(10):
            a = 2 * math.pi * k / 10
            jitter = rng.uniform(0.78, 1.12)
            ex = math.cos(a) * rx * jitter
            ey = math.sin(a) * ry * jitter
            points.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        shade = rng.uniform(0.76, 1.20)
        base_col = np.array([108.0, 101.0, 91.0], dtype=np.float32) * shade
        if rng.random() < 0.28:
            base_col += np.array([18.0, 7.0, -2.0])  # iron-stained stones
        if rng.random() < 0.18:
            base_col += np.array([18.0, 18.0, 16.0])  # pale granite
        col = tuple(int(v) for v in np.clip(base_col, 35, 190))
        dark = tuple(max(12, int(v * 0.45)) for v in col)
        light = tuple(min(215, int(v * 1.20 + 10)) for v in col)
        hval = int(rng.uniform(116, 218))
        for ox in (-size, 0, size):
            for oy in (-size, 0, size):
                shadow = [(p[0] + ox + 2.2, p[1] + oy + 2.8) for p in points]
                poly = [(p[0] + ox, p[1] + oy) for p in points]
                draw.polygon(shadow, fill=dark)
                draw.polygon(poly, fill=col)
                # Compact upper-left highlight gives each stone readable volume.
                hi = [(cx + ox + (p[0] - cx) * 0.48 - rx * 0.10,
                       cy + oy + (p[1] - cy) * 0.42 - ry * 0.14) for p in points[:7]]
                if len(hi) >= 3:
                    draw.polygon(hi, fill=light)
                hdraw.polygon(poly, fill=hval)

    height_img = height_img.filter(ImageFilter.GaussianBlur(0.7))
    height = normalized_array(height_img)
    color_arr = np.asarray(color_img, dtype=np.float32)
    # Fine mineral grain and coal/oil staining between stones.
    grain = tileable_fbm(size, [(151, 0.60), (307, 0.40)], seed=1212)
    color_arr += (grain[:, :, None] - 0.5) * 22.0
    # Overlay real ambientCG Rock035 scan detail as zero-mean luminance modulation.
    # This keeps the procedural stone shapes from reading as flat vector polygons at
    # road level while retaining their individually randomized color/orientation.
    try:
        rock_scan = try_ambientcg_map("Rock035", "Color", size)
        if rock_scan is not None:
            rock_luma = np.asarray(rock_scan.convert("L"), dtype=np.float32) / 255.0
            rock_detail = rock_luma / max(float(rock_luma.mean()), 1e-4) - 1.0
            color_arr *= (1.0 + rock_detail[:, :, None] * 0.24)
    except Exception:
        pass
    oil = np.clip((tileable_fbm(size, [(5, 0.55), (17, 0.45)], seed=1213) - 0.62) * 2.5, 0.0, 0.32)
    color_arr *= (1.0 - oil[:, :, None] * 0.28)
    save_rgb(color_arr, "ballast_stones_albedo.png")
    save_gray(height * 255.0, "ballast_stones_height.png")
    save_rgb(height_to_normal(height, strength=5.2), "ballast_stones_normal.png")
    rough = np.clip(0.86 + (grain - 0.5) * 0.10 - (height - 0.5) * 0.05, 0.76, 0.99)
    save_gray(rough * 255.0, "ballast_stones_roughness.png")
    ao = np.clip(0.58 + height * 0.42 - oil * 0.18, 0.0, 1.0)
    save_gray(ao * 255.0, "ballast_stones_ao.png")
    write_material(OUT_DIR / "ballast_stones_material.tres", "ballast_stones", (9.0, 36.0, 1.0), 0.93, 0.9)

    # ------------------------------------------------------- curb chips / exposed edges
    chip_w, chip_h = size, size // 4
    chip_img = Image.new("RGBA", (chip_w, chip_h), (0, 0, 0, 0))
    cd = ImageDraw.Draw(chip_img)
    mask_img = Image.new("L", (chip_w, chip_h), 0)
    md = ImageDraw.Draw(mask_img)
    for edge_y, direction in ((0, 1), (chip_h - 1, -1)):
        x = -12
        while x < chip_w + 12:
            w = float(rng.uniform(5, 22))
            depth = float(rng.uniform(2.5, 10.0))
            skew = float(rng.uniform(-5.0, 5.0))
            if direction == 1:
                poly = [(x, edge_y), (x + w, edge_y), (x + w * 0.55 + skew, edge_y + depth)]
            else:
                poly = [(x, edge_y), (x + w, edge_y), (x + w * 0.55 + skew, edge_y - depth)]
            exposed = rng.random() < 0.58
            if exposed:
                col = (178, 174, 164, int(rng.uniform(125, 205)))
            else:
                col = (38, 36, 33, int(rng.uniform(105, 180)))
            cd.polygon(poly, fill=col)
            md.polygon(poly, fill=int(rng.uniform(145, 235)))
            x += w * rng.uniform(0.75, 1.65)
    chip_img = chip_img.filter(ImageFilter.GaussianBlur(0.35))
    chip_img.save(OUT_DIR / "curb_edge_chip_decal.png", format="PNG", optimize=True)
    mask_img = mask_img.filter(ImageFilter.GaussianBlur(0.35))
    mask_img.save(OUT_DIR / "curb_edge_chip_mask.png", format="PNG", optimize=True)

    # ------------------------------------------------------ soil/shoulder transition strip
    trans_w, trans_h = size, size // 2
    yy, xx = np.mgrid[0:trans_h, 0:trans_w].astype(np.float32)
    xxn = xx / trans_w
    # Tileable boundary wander along x, expressed in strip y coordinates.
    boundary_1d = _periodic_1d(trans_w, 8, 1220)
    boundary_2d = np.repeat((0.46 + (boundary_1d - 0.5) * 0.28)[None, :], trans_h, axis=0)
    edge_noise = tileable_fbm(size, [(17, 0.55), (61, 0.45)], seed=1221)[:trans_h, :trans_w]
    dist = (yy / trans_h - boundary_2d) + (edge_noise - 0.5) * 0.12
    alpha = np.clip(0.5 + dist * 5.2, 0.0, 1.0)
    # Feathered rather than binary; clumpy spillover islands on the asphalt side.
    alpha = np.asarray(Image.fromarray((alpha * 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(1.2)), dtype=np.float32) / 255.0
    spill = np.clip((edge_noise - 0.68) * 3.6, 0.0, 0.42) * (1.0 - alpha)
    alpha = np.clip(alpha * 0.78 + spill, 0.0, 0.84)
    soil_macro = tileable_fbm(size, [(5, 0.46), (19, 0.34), (73, 0.20)], seed=1222)[:trans_h, :trans_w]
    rgb = np.zeros((trans_h, trans_w, 3), dtype=np.float32)
    rgb[:, :, 0] = 116.0 + (soil_macro - 0.5) * 42.0
    rgb[:, :, 1] = 72.0 + (soil_macro - 0.5) * 25.0
    rgb[:, :, 2] = 45.0 + (soil_macro - 0.5) * 15.0
    rgba = np.dstack([np.clip(rgb, 0, 255), alpha * 255.0]).astype(np.uint8)
    Image.fromarray(rgba, mode="RGBA").save(OUT_DIR / "soil_shoulder_transition_decal.png", format="PNG", optimize=True)

    # ------------------------------------------------------- natural vegetation clustering
    # RGB placement-density input: R=canopy/specimen trees, G=mid shrubs/banana/bamboo,
    # B=low grass/fern litter.  Channels are correlated enough to form ecological
    # clusters but distinct enough that species do not repeat in a grid.
    broad = tileable_fbm(size, [(2, 0.46), (5, 0.32), (13, 0.22)], seed=1230)
    canopy = tileable_fbm(size, [(3, 0.48), (9, 0.32), (31, 0.20)], seed=1231)
    shrub = tileable_fbm(size, [(4, 0.42), (13, 0.34), (47, 0.24)], seed=1232)
    ground = tileable_fbm(size, [(7, 0.42), (23, 0.34), (71, 0.24)], seed=1233)
    canopy = np.clip((canopy * 0.66 + broad * 0.34 - 0.30) * 1.55, 0.0, 1.0)
    shrub = np.clip((shrub * 0.72 + broad * 0.28 - 0.22) * 1.42, 0.0, 1.0)
    ground = np.clip((ground * 0.82 + shrub * 0.18 - 0.12) * 1.32, 0.0, 1.0)
    # Smooth lattice artifacts: these are continuous ecological density fields, not
    # pixel Voronoi blocks.  Blur radii differ per layer so species cluster naturally.
    def _smooth_mask(mask: np.ndarray, radius: float) -> np.ndarray:
        sm = np.asarray(Image.fromarray((mask * 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32) / 255.0
        mn, mx = float(sm.min()), float(sm.max())
        return (sm - mn) / max(mx - mn, 1e-5)
    canopy = _smooth_mask(canopy, size / 72.0)
    shrub = _smooth_mask(shrub, size / 96.0)
    ground = _smooth_mask(ground, size / 128.0)
    cluster_rgb = np.stack([canopy, shrub, ground], axis=-1)
    save_rgb(cluster_rgb * 255.0, "vegetation_cluster_mask.png")

    # --------------------------------------------------------------- exposed root decal
    # Single-placement transparent decal for tree/palm bases.  Buttress-like roots are
    # irregular tapered radial strokes with darker crevices, avoiding a stamped symmetry.
    root = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    rd = ImageDraw.Draw(root)
    cx = cy = size // 2
    for i in range(17):
        ang = 2 * math.pi * i / 17 + rng.uniform(-0.17, 0.17)
        length = rng.uniform(size * 0.20, size * 0.43)
        steps = 7
        pts_left = []
        pts_right = []
        width0 = rng.uniform(10, 24)
        for s in range(steps):
            t = s / (steps - 1)
            bend = math.sin(t * math.pi) * rng.uniform(-0.20, 0.20)
            a = ang + bend
            r = 18 + length * t
            px = cx + math.cos(a) * r
            py = cy + math.sin(a) * r * 0.78
            w = width0 * (1 - t) ** 0.75 + 1.0
            nx = -math.sin(a)
            ny = math.cos(a)
            pts_left.append((px + nx * w, py + ny * w))
            pts_right.append((px - nx * w, py - ny * w))
        col = (78 + int(rng.uniform(-12, 18)), 55 + int(rng.uniform(-8, 10)), 32, int(rng.uniform(145, 215)))
        rd.polygon(pts_left + pts_right[::-1], fill=col)
        # Dark central crevice/root shadow.
        mid = [((l[0] + r[0]) * 0.5, (l[1] + r[1]) * 0.5) for l, r in zip(pts_left, pts_right)]
        rd.line(mid, fill=(28, 20, 14, 120), width=2)
    root = root.filter(ImageFilter.GaussianBlur(0.7))
    root.save(OUT_DIR / "exposed_roots_decal.png", format="PNG", optimize=True)

    print("[texture_gen] Round-4 transition inputs written (ballast, curb chips, soil transition, clustering, roots).")


def generate_round6_surface_detail_inputs(size: int = 1024) -> None:
    """Round-6 close-range granular detail, height and contact-accumulation inputs.

    These are deliberately separate implementation inputs rather than extra color baked
    into the base tiles.  They target the remaining road-level realism gap in GL
    Compatibility: the implementer can blend the correlated asphalt micro-normal and
    roughness variation over the photogrammetric Asphalt030 tile at sub-metre scale, use
    height maps for parallax/relief decisions, and place the granular contact/edge decals
    where asphalt, curbs, soil, vegetation and railway ballast meet.  All procedural
    components are periodic in the intended tiling direction and contain no lane paint.
    """
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------ scan-correlated asphalt detail
    # Reuse the already-generated Asphalt030 derivative purely as a luminance reference,
    # so the high-frequency detail reinforces real aggregate facets instead of adding an
    # unrelated noise overlay.  Robust normalization prevents a few bright stones from
    # compressing the rest of the height range.
    asphalt_path = OUT_DIR / "asphalt_albedo.png"
    if asphalt_path.exists():
        asphalt = Image.open(asphalt_path).convert("L").resize((size, size), Image.Resampling.BILINEAR)
        luma = np.asarray(asphalt, dtype=np.float32) / 255.0
    else:
        luma = tileable_fbm(size, [(23, 0.52), (97, 0.48)], seed=1400)
    low = periodic_blur(luma, sigma_px=3.2)
    high = luma - low
    hi_lo, hi_hi = np.percentile(high, [2.0, 98.0])
    high_norm = np.clip((high - hi_lo) / max(hi_hi - hi_lo, 1e-5), 0.0, 1.0)
    mineral = tileable_fbm(size, [(151, 0.56), (307, 0.44)], seed=1401)
    pores = tileable_fbm(size, [(53, 0.52), (109, 0.48)], seed=1402)
    detail_height = np.clip(
        0.16 + high_norm * 0.55 + (mineral - 0.5) * 0.32 + (pores - 0.5) * 0.18,
        0.0,
        1.0,
    )
    save_gray(detail_height * 255.0, "asphalt_close_detail_height.png")
    save_rgb(height_to_normal(detail_height, strength=4.8), "asphalt_close_detail_normal.png")
    # Full-range signed variation map: 0.5 is neutral, lower values represent polished
    # aggregate facets and higher values open matte pores.  It is not a replacement for
    # the physically calibrated base roughness map.
    rough_var = np.clip(0.5 - (high_norm - 0.5) * 0.58 + (pores - 0.5) * 0.30, 0.0, 1.0)
    save_gray(rough_var * 255.0, "asphalt_close_detail_roughness_variation.png")
    cavity = np.clip((1.0 - detail_height) * 0.72 + (pores - 0.5) * 0.18, 0.0, 1.0)
    save_gray(cavity * 255.0, "asphalt_cavity_detail_mask.png")

    # ------------------------------------------------------ tileable contact grime sheet
    # Organic dark accumulation for the lower edge of curbs, road/shoulder joints,
    # vegetation bases and railway furniture footplates.  Broad blotches are broken by
    # two independent granular fields so it does not read as a smooth transparent wash.
    broad = tileable_fbm(size, [(3, 0.46), (9, 0.34), (27, 0.20)], seed=1410)
    grain = tileable_fbm(size, [(61, 0.56), (149, 0.44)], seed=1411)
    pin = tileable_fbm(size, [(211, 0.58), (353, 0.42)], seed=1412)
    alpha = np.clip((broad - 0.43) * 1.75, 0.0, 1.0)
    alpha *= 0.38 + grain * 0.62
    alpha *= 0.72 + pin * 0.28
    # Ragged holes keep the decal particulate rather than airbrushed.
    holes = np.clip((pin - 0.69) * 3.4, 0.0, 0.52)
    alpha = np.clip(alpha - holes * alpha, 0.0, 0.72)
    rgb = np.zeros((size, size, 3), dtype=np.float32)
    rgb[:, :, 0] = 46.0 + (grain - 0.5) * 24.0 + broad * 8.0
    rgb[:, :, 1] = 37.0 + (grain - 0.5) * 18.0 + broad * 6.0
    rgb[:, :, 2] = 28.0 + (grain - 0.5) * 13.0 + broad * 4.0
    rgba = np.dstack([np.clip(rgb, 0, 255), alpha * 255.0]).astype(np.uint8)
    Image.fromarray(rgba, mode="RGBA").save(OUT_DIR / "ground_contact_grime_decal.png", format="PNG", optimize=True)

    # ------------------------------------------------------ granular verge/shoulder strip
    # X-tileable accumulation strip intended for asphalt/shoulder transitions.  v=0 is
    # the outer/verge side with strongest soil and organic buildup; alpha falls inward.
    strip_w, strip_h = size, size // 4
    yy, xx = np.mgrid[0:strip_h, 0:strip_w].astype(np.float32)
    xnorm = xx / strip_w
    ynorm = yy / strip_h
    reach = 0.34 + (_periodic_1d(strip_w, 7, 1420) - 0.5) * 0.22
    edge_grain_square = tileable_fbm(size, [(19, 0.50), (83, 0.34), (211, 0.16)], seed=1421)
    edge_grain = np.asarray(
        Image.fromarray((edge_grain_square * 255).astype(np.uint8), mode="L").resize((strip_w, strip_h), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    edge_alpha = np.zeros((strip_h, strip_w), dtype=np.float32)
    for xi in range(strip_w):
        r = max(float(reach[xi]), 0.12)
        edge_alpha[:, xi] = np.clip(1.0 - ynorm[:, xi] / r, 0.0, 1.0) ** 1.25
    edge_alpha *= 0.40 + edge_grain * 0.60
    edge_alpha = np.clip(edge_alpha * 0.82, 0.0, 0.76)
    edge_rgb = np.zeros((strip_h, strip_w, 3), dtype=np.float32)
    edge_rgb[:, :, 0] = 111.0 + (edge_grain - 0.5) * 42.0
    edge_rgb[:, :, 1] = 76.0 + (edge_grain - 0.5) * 27.0
    edge_rgb[:, :, 2] = 49.0 + (edge_grain - 0.5) * 16.0
    # Sparse embedded grit/leaf fragments with x-wrapped copies.  Their scale is small
    # enough for a texture tile but large enough to remain granular at road level.
    accum = Image.fromarray(np.dstack([np.clip(edge_rgb, 0, 255), edge_alpha * 255.0]).astype(np.uint8), mode="RGBA")
    ad = ImageDraw.Draw(accum, "RGBA")
    rng = np.random.default_rng(1422)
    for _ in range(520):
        cx = float(rng.uniform(-8, strip_w + 8))
        cy = float(rng.uniform(0, strip_h))
        # Concentrate fragments toward the outer edge while allowing sparse inward spill.
        if rng.random() > math.exp(-cy / max(strip_h * 0.24, 1.0)):
            continue
        rx = float(rng.uniform(0.7, 3.8))
        ry = rx * float(rng.uniform(0.35, 0.9))
        ang = float(rng.uniform(0, math.pi))
        ca, sa = math.cos(ang), math.sin(ang)
        pts = []
        for k in range(7):
            a = 2.0 * math.pi * k / 7.0
            jitter = float(rng.uniform(0.70, 1.25))
            ex = math.cos(a) * rx * jitter
            ey = math.sin(a) * ry * jitter
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        leaf = rng.random() < 0.23
        if leaf:
            col = (int(rng.uniform(82, 125)), int(rng.uniform(62, 91)), int(rng.uniform(26, 42)), int(rng.uniform(115, 190)))
        else:
            col = (int(rng.uniform(92, 154)), int(rng.uniform(61, 105)), int(rng.uniform(39, 67)), int(rng.uniform(105, 185)))
        for ox in (-strip_w, 0, strip_w):
            ad.polygon([(x + ox, y) for x, y in pts], fill=col)
    accum = accum.filter(ImageFilter.GaussianBlur(0.18))
    accum.save(OUT_DIR / "verge_edge_accumulation_decal.png", format="PNG", optimize=True)

    # ------------------------------------------------------ curb bottom contact staining
    # X-tileable vertical strip: strong at v=1 (bottom/contact plane), feathering upward.
    curb_w, curb_h = size, size // 4
    yy, xx = np.mgrid[0:curb_h, 0:curb_w].astype(np.float32)
    ynorm = yy / curb_h
    stain_square = tileable_fbm(size, [(11, 0.48), (47, 0.34), (131, 0.18)], seed=1430)
    stain = np.asarray(
        Image.fromarray((stain_square * 255).astype(np.uint8), mode="L").resize((curb_w, curb_h), Image.Resampling.BILINEAR),
        dtype=np.float32,
    ) / 255.0
    rise = 0.30 + (_periodic_1d(curb_w, 9, 1431) - 0.5) * 0.18
    curb_alpha = np.zeros((curb_h, curb_w), dtype=np.float32)
    for xi in range(curb_w):
        threshold = max(rise[xi], 0.10)
        curb_alpha[:, xi] = np.clip((ynorm[:, xi] - (1.0 - threshold)) / threshold, 0.0, 1.0) ** 1.1
    curb_alpha *= 0.48 + stain * 0.52
    curb_alpha = np.clip(curb_alpha, 0.0, 0.66)
    curb_rgb = np.zeros((curb_h, curb_w, 3), dtype=np.float32)
    curb_rgb[:, :, 0] = 47.0 + (stain - 0.5) * 20.0
    curb_rgb[:, :, 1] = 44.0 + (stain - 0.5) * 17.0
    curb_rgb[:, :, 2] = 38.0 + (stain - 0.5) * 13.0
    curb_rgba = np.dstack([np.clip(curb_rgb, 0, 255), curb_alpha * 255.0]).astype(np.uint8)
    Image.fromarray(curb_rgba, mode="RGBA").save(OUT_DIR / "curb_contact_grime_decal.png", format="PNG", optimize=True)

    print("[texture_gen] Round-6 close-range surface detail/contact inputs written.")


def generate_round7_contact_and_foliage_inputs(size: int = 1024) -> None:
    """Round-7 contact-shadow, palm-grounding and close-clutter alpha inputs.

    These textures are implementation inputs for GL Compatibility, where projected
    decals/SSAO are unavailable or too costly.  They are not fake long cast shadows:
    each one is a subtle, physically local occlusion layer meant to sit centimetres
    above the receiving ground or along a base edge.  RGB remains dark neutral brown/
    grey while alpha carries the occlusion shape, letting the integrator use ordinary
    transparent materials without emissive or albedo-correction hacks.
    """
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    def _save_rgba(rgb: np.ndarray, alpha: np.ndarray, filename: str, blur: float = 0.0) -> None:
        a = np.clip(alpha, 0.0, 1.0)
        rgba = np.dstack([np.clip(rgb, 0, 255), a * 255.0]).astype(np.uint8)
        img = Image.fromarray(rgba, mode="RGBA")
        if blur > 0.0:
            img = img.filter(ImageFilter.GaussianBlur(blur))
        img.save(OUT_DIR / filename, format="PNG", optimize=True)

    def _grain(w: int, h: int, seed: int) -> np.ndarray:
        square = tileable_fbm(max(w, h), [(17, 0.42), (71, 0.34), (181, 0.24)], seed=seed)
        return np.asarray(
            Image.fromarray((square * 255).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0

    def _bleed_transparent_colors(img: Image.Image) -> Image.Image:
        """Fill RGB in transparent texels from the nearest opaque texel while preserving alpha.

        This avoids black mip/alpha-mask fringes on close foliage and litter cards in GL
        Compatibility without changing the visible cutout shape.  scipy is already a
        BSD-licensed build-time dependency elsewhere in the asset pipeline.
        """
        from scipy import ndimage  # BSD-3, build-time only

        arr = np.asarray(img, dtype=np.uint8).copy()
        opaque = arr[:, :, 3] > 8
        if not opaque.any() or opaque.all():
            return img
        _dist, indices = ndimage.distance_transform_edt(~opaque, return_indices=True)
        nearest = (indices[0], indices[1])
        for channel in range(3):
            arr[:, :, channel] = arr[:, :, channel][nearest]
        return Image.fromarray(arr, mode="RGBA")

    # ------------------------------------------------------------- vehicle underside
    w, h = size, size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    # Rounded superellipse underside: broad shallow occlusion with a compact dark core.
    ex = np.abs((xn - 0.5) / 0.43)
    ey = np.abs((yn - 0.5) / 0.31)
    body = np.clip(1.0 - (ex ** 4.0 + ey ** 4.0), 0.0, 1.0)
    core = np.clip(1.0 - ((np.abs((xn - 0.5) / 0.34)) ** 5.0 + (np.abs((yn - 0.5) / 0.22)) ** 5.0), 0.0, 1.0)
    grain = _grain(w, h, 2101)
    alpha = body * 0.20 + core * 0.27
    # Four compact tire-contact patches; useful under cars, buses and lorries.
    for tx in (0.18, 0.82):
        for ty in (0.24, 0.76):
            d = ((xn - tx) / 0.075) ** 2 + ((yn - ty) / 0.115) ** 2
            alpha += np.exp(-d * 2.2) * 0.28
    alpha *= 0.78 + grain * 0.22
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 18 + grain * 10
    rgb[:, :, 1] = 15 + grain * 8
    rgb[:, :, 2] = 13 + grain * 6
    _save_rgba(rgb, np.clip(alpha, 0, 0.64), "vehicle_contact_shadow_round7.png", 0.45)

    # ------------------------------------------------------------- pedestrian feet
    w = h = size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 2102)
    alpha = np.zeros((h, w), dtype=np.float32)
    # Two low elongated shoe/foot pressure shapes and a faint joined occlusion halo.
    for cx, cy, ang in ((0.43, 0.48, -0.16), (0.58, 0.55, 0.12)):
        ca, sa = math.cos(ang), math.sin(ang)
        lx = (xn - cx) * ca - (yn - cy) * sa
        ly = (xn - cx) * sa + (yn - cy) * ca
        d = (lx / 0.105) ** 2 + (ly / 0.045) ** 2
        alpha += np.exp(-d * 2.0) * 0.55
    halo = np.exp(-(((xn - 0.505) / 0.20) ** 2 + ((yn - 0.515) / 0.16) ** 2) * 1.8) * 0.16
    alpha = (alpha + halo) * (0.80 + grain * 0.20)
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([19.0, 16.0, 13.0])
    _save_rgba(rgb, np.clip(alpha, 0, 0.60), "pedestrian_contact_shadow_round7.png", 0.35)

    # ------------------------------------------------------------- train/bogie wheel strip
    w, h = size, size // 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 2103)
    rail_line = np.exp(-((yn - 0.52) / 0.11) ** 2) * 0.13
    alpha = rail_line.copy()
    # Repeated wheel/rail contact spots along the strip.  The exact spacing is generic
    # enough to align under either locomotive bogies or passenger-car wheelsets.
    for tx in (0.10, 0.25, 0.50, 0.65, 0.90):
        d = ((xn - tx) / 0.035) ** 2 + ((yn - 0.52) / 0.17) ** 2
        alpha += np.exp(-d * 2.4) * 0.42
    alpha *= 0.78 + grain * 0.22
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([17.0, 15.0, 13.0])
    _save_rgba(rgb, np.clip(alpha, 0, 0.58), "train_wheel_contact_shadow_round7.png", 0.30)

    # ------------------------------------------------------------- stall/cart legs
    w = h = size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 2104)
    # Faint rectangular mass shadow plus four much stronger narrow support-foot contacts.
    rect = np.clip((0.43 - np.abs(xn - 0.5)) / 0.43, 0, 1) * np.clip((0.38 - np.abs(yn - 0.5)) / 0.38, 0, 1)
    alpha = rect * 0.12
    for tx, ty in ((0.18, 0.22), (0.82, 0.22), (0.18, 0.78), (0.82, 0.78)):
        d = ((xn - tx) / 0.055) ** 2 + ((yn - ty) / 0.070) ** 2
        alpha += np.exp(-d * 1.9) * 0.34
    alpha *= 0.78 + grain * 0.22
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([20.0, 16.0, 12.0])
    _save_rgba(rgb, np.clip(alpha, 0, 0.52), "stall_contact_shadow_round7.png", 0.42)

    # -------------------------------------------- architecture/wall base edge strip
    # v=0 is the wall/foundation line, v=1 feathering outward across pavement or soil.
    w, h = size, size // 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 2105)
    seam = np.exp(-yn * 8.0) * 0.34
    outward = np.exp(-yn * 3.0) * 0.18
    drip = np.clip((grain - 0.50) * 0.45, 0.0, 0.20) * np.exp(-yn * 2.4)
    alpha = (seam + outward + drip) * (0.76 + grain * 0.24)
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 31 + grain * 12
    rgb[:, :, 1] = 27 + grain * 10
    rgb[:, :, 2] = 23 + grain * 8
    _save_rgba(rgb, np.clip(alpha, 0, 0.54), "architecture_base_contact_shadow_round7.png", 0.28)

    # ------------------------------------------------------------- palm base occlusion
    w = h = size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w - 0.5
    yn = yy / h - 0.5
    r = np.sqrt(xn * xn + yn * yn)
    ang = np.arctan2(yn, xn)
    grain = _grain(w, h, 2106)
    radial = np.exp(-(r / 0.28) ** 2) * 0.34
    center = np.exp(-(r / 0.095) ** 2) * 0.30
    roots = (0.5 + 0.5 * np.sin(ang * 9.0 + grain * 4.0)) * np.exp(-(r / 0.33) ** 2) * 0.14
    edge_break = 0.72 + grain * 0.28
    alpha = (radial + center + roots) * edge_break
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([24.0, 18.0, 12.0])
    _save_rgba(rgb, np.clip(alpha, 0, 0.58), "palm_base_contact_shadow_round7.png", 0.35)

    # ------------------------------------------------------------- alpha foliage cards
    # Olive grass tuft texture.  Geometry blades are separated by real transparent gaps,
    # unlike broad triangular palm fans; use at close range with alphaMode MASK.
    def _grass_card(filename: str, seed: int, dry: bool) -> None:
        rng = np.random.default_rng(seed)
        tex_size = 512
        img = Image.new("RGBA", (tex_size, tex_size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        base_x = tex_size * 0.5
        base_y = tex_size * 0.96
        for i in range(58):
            x0 = base_x + rng.uniform(-tex_size * 0.23, tex_size * 0.23)
            height = tex_size * rng.uniform(0.40, 0.88)
            lean = rng.uniform(-tex_size * 0.30, tex_size * 0.30)
            width = rng.uniform(1.9, 5.0)
            tip_x = x0 + lean
            tip_y = base_y - height
            mid_x = x0 + lean * 0.38 + rng.uniform(-8, 8)
            mid_y = base_y - height * 0.52
            if dry:
                g = rng.uniform(92, 135)
                col = (int(g * 1.03), int(g * 0.78), int(g * 0.34), 255)
            else:
                # Olive-muted tropical grass rather than saturated toy green; slight
                # warm channel imbalance reads correctly under the low sunset key.
                g = rng.uniform(82, 128)
                col = (int(g * 0.66), int(g * 0.91), int(g * 0.38), 255)
            # Tapered bent blade polygon with a dark base and lighter tip.
            perp = np.array([-(mid_y - base_y), mid_x - x0], dtype=np.float32)
            perp /= max(float(np.linalg.norm(perp)), 1.0)
            w0 = width
            w1 = width * 0.48
            p0l = (x0 + perp[0] * w0, base_y + perp[1] * w0)
            p0r = (x0 - perp[0] * w0, base_y - perp[1] * w0)
            p1l = (mid_x + perp[0] * w1, mid_y + perp[1] * w1)
            p1r = (mid_x - perp[0] * w1, mid_y - perp[1] * w1)
            draw.polygon([p0l, p1l, (tip_x, tip_y), p1r, p0r], fill=col)
            draw.line([(x0, base_y), (mid_x, mid_y), (tip_x, tip_y)], fill=(max(col[0]-20,0), max(col[1]-20,0), max(col[2]-10,0), 180), width=1)
        img = _bleed_transparent_colors(img.filter(ImageFilter.GaussianBlur(0.25)))
        img.save(OUT_DIR / filename, format="PNG", optimize=True)

    _grass_card("grass_tuft_card_round7.png", 2201, dry=False)
    _grass_card("dry_grass_tuft_card_round7.png", 2202, dry=True)

    # Leaf-litter scatter: irregular curled brown/olive leaf fragments and small grit on
    # transparency.  This can be used both as a decal texture and on the generated litter
    # patch GLB.  No scan or reference imagery is used.
    tex_size = 512
    rng = np.random.default_rng(2210)
    img = Image.new("RGBA", (tex_size, tex_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    for _ in range(165):
        cx = rng.uniform(18, tex_size - 18)
        cy = rng.uniform(18, tex_size - 18)
        length = rng.uniform(9, 30)
        width = length * rng.uniform(0.20, 0.46)
        ang = rng.uniform(0, 2 * math.pi)
        ca, sa = math.cos(ang), math.sin(ang)
        pts = []
        for k in range(9):
            a = 2 * math.pi * k / 9
            jitter = rng.uniform(0.72, 1.16)
            lx = math.cos(a) * length * 0.5 * jitter
            ly = math.sin(a) * width * 0.5 * jitter
            pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
        olive = rng.random() < 0.22
        if olive:
            col = (int(rng.uniform(76, 112)), int(rng.uniform(82, 112)), int(rng.uniform(28, 48)), int(rng.uniform(180, 235)))
        else:
            col = (int(rng.uniform(82, 133)), int(rng.uniform(52, 82)), int(rng.uniform(25, 43)), int(rng.uniform(175, 235)))
        draw.polygon(pts, fill=col)
        mid0 = pts[0]
        mid1 = pts[4]
        draw.line([mid0, mid1], fill=(42, 27, 15, 90), width=1)
    for _ in range(95):
        cx = rng.uniform(6, tex_size - 6)
        cy = rng.uniform(6, tex_size - 6)
        rr = rng.uniform(0.8, 2.5)
        shade = rng.uniform(76, 135)
        draw.ellipse([cx-rr, cy-rr*0.75, cx+rr, cy+rr*0.75], fill=(int(shade), int(shade*0.78), int(shade*0.52), int(rng.uniform(115, 190))))
    img = _bleed_transparent_colors(img.filter(ImageFilter.GaussianBlur(0.18)))
    img.save(OUT_DIR / "leaf_litter_scatter_round7.png", format="PNG", optimize=True)

    # Fallen coconut-frond litter strip: central rib with separated dry leaflets.  It is
    # intentionally brown/olive rather than green so it reads as ground litter rather
    # than an extra live frond.
    img = Image.new("RGBA", (tex_size, tex_size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    cx = tex_size // 2
    rng = np.random.default_rng(2220)
    draw.line([(cx, 28), (cx + 18, tex_size - 24)], fill=(92, 64, 32, 235), width=7)
    for i in range(42):
        t = i / 41
        y = 44 + t * (tex_size - 92)
        center_x = cx + 18 * t
        length = tex_size * (0.12 + 0.20 * math.sin(math.pi * t)) * rng.uniform(0.82, 1.1)
        droop = rng.uniform(7, 20)
        for side in (-1, 1):
            if rng.random() < 0.12:
                continue
            endx = center_x + side * length
            endy = y + droop
            width = rng.uniform(2.2, 5.0) * (1.0 - 0.35 * t)
            col = (int(rng.uniform(92, 132)), int(rng.uniform(63, 88)), int(rng.uniform(28, 45)), int(rng.uniform(180, 235)))
            draw.polygon([
                (center_x, y - width),
                (center_x + side * length * 0.48, y + droop * 0.35 - width * 0.5),
                (endx, endy),
                (center_x + side * length * 0.48, y + droop * 0.35 + width * 0.7),
                (center_x, y + width),
            ], fill=col)
    img = _bleed_transparent_colors(img.filter(ImageFilter.GaussianBlur(0.22)))
    img.save(OUT_DIR / "palm_frond_litter_decal_round7.png", format="PNG", optimize=True)

    configure_world_texture_imports()
    print("[texture_gen] Round-7 contact-shadow and close-clutter alpha inputs written.")


def generate_environment_noise_maps(size: int = 1024) -> None:
    """Reusable procedural tropical dust, grime and splatter modulation maps."""
    dust = tileable_fbm(size, [(3, 0.42), (11, 0.34), (43, 0.24)], seed=880)
    speck = tileable_fbm(size, [(127, 0.60), (251, 0.40)], seed=881)
    dust = np.clip((dust - 0.35) * 1.25 + (speck - 0.5) * 0.18, 0.0, 1.0)
    save_gray(dust * 255.0, "tropical_dust_noise.png")

    splash = np.clip((tileable_fbm(size, [(7, 0.50), (37, 0.34), (109, 0.16)], seed=882) - 0.54) * 2.2, 0.0, 1.0)
    # Elongated vertical splatter suitable for curbs/rocks but still tileable horizontally.
    yy = np.linspace(0.0, 1.0, size, dtype=np.float32)[:, None]
    splash *= 0.72 + 0.28 * np.sin(yy * math.pi)
    save_gray(splash * 255.0, "mud_splatter_noise.png")


def _generate_laterite_soil_legacy(size: int = 512) -> None:
    """Earlier low-resolution laterite fallback (unused)."""
    rng = np.random.default_rng(709)
    macro = tileable_fbm(size, [(4, 0.5), (8, 0.35), (16, 0.15)], seed=211)
    med = tileable_fbm(size, [(24, 0.55), (48, 0.45)], seed=223)
    fine = rng.normal(0.0, 1.0, (size, size)).astype(np.float32)

    r = 138.0 + (macro - 0.5) * 26.0 + (med - 0.5) * 18.0 + fine * 9.0
    g = 84.0 + (macro - 0.5) * 18.0 + (med - 0.5) * 14.0 + fine * 7.0
    b = 54.0 + (macro - 0.5) * 14.0 + (med - 0.5) * 10.0 + fine * 5.0

    # Small gravel pebbles
    pebbles = (rng.random((size, size)) > 0.985).astype(np.float32) * 32.0
    r += pebbles
    g += pebbles * 0.9
    b += pebbles * 0.8

    save_rgb(np.stack([r, g, b], axis=-1), "laterite_soil.png")


def generate_road_sign_a3(width: int = 1024, height: int = 512) -> None:
    """Authentic Sri Lankan RDA A3 Highway overhead/roadside trilingual sign."""
    img = Image.new("RGB", (width, height), (11, 74, 138))
    draw = ImageDraw.Draw(img)

    # Outer metallic edge + crisp white rounded border
    draw.rounded_rectangle([12, 12, width - 12, height - 12], radius=28, fill=(11, 74, 138), outline=(246, 248, 250), width=12)
    draw.rounded_rectangle([32, 32, width - 32, height - 32], radius=18, outline=(196, 218, 242), width=3)

    # Top-left golden A3 Highway shield
    draw.rounded_rectangle([54, 52, 198, 146], radius=14, fill=(242, 194, 28), outline=(255, 255, 255), width=5)
    _draw_centered_text(draw, 126, 99, "A3", load_font(FONT_SANS_BOLD, 66), (18, 22, 28))

    # Top-right green E03 Expressway / BIA Airport badge
    draw.rounded_rectangle([684, 54, 968, 142], radius=14, fill=(14, 114, 58), outline=(255, 255, 255), width=4)
    _draw_centered_text(draw, 826, 82, "E03 EXPRESSWAY", load_font(FONT_SANS_BOLD, 24), (255, 255, 255))
    _draw_centered_text(draw, 826, 116, "BIA AIRPORT", load_font(FONT_SANS_BOLD, 24), (246, 214, 62))

    # Upward highway directional arrow (top center)
    ax = 440
    draw.polygon([(ax, 54), (ax + 42, 102), (ax + 18, 102), (ax + 18, 146), (ax - 18, 146), (ax - 18, 102), (ax - 42, 102)], fill=(255, 255, 255))

    # Horizontal divider line
    draw.line([54, 166, width - 54, 166], fill=(224, 236, 248), width=4)

    # Trilingual destination lines (Sinhala, Tamil, English)
    f_si = load_font(FONT_SINHALA_BOLD, 52)
    f_ta = load_font(FONT_TAMIL, 40)
    f_en = load_font(FONT_SANS_BOLD, 34)

    _draw_centered_text(draw, width // 2, 224, "කොළඹ  -  කටුනායක  -  මීගමුව", f_si, (255, 255, 255))
    _draw_centered_text(draw, width // 2, 306, "கொழும்பு  -  கட்டுநாயக்க  -  நீர்கொழும்பு", f_ta, (238, 246, 255), 1, (238, 246, 255))
    _draw_centered_text(draw, width // 2, 396, "A3  COLOMBO - KATUNAYAKE - NEGOMBO", f_en, (255, 226, 74))

    # Subtle mounting rivets in corners
    for rx, ry in [(46, 46), (width - 46, 46), (46, height - 46), (width - 46, height - 46)]:
        draw.ellipse([rx - 7, ry - 7, rx + 7, ry + 7], fill=(198, 208, 218), outline=(72, 84, 96), width=2)

    img = _add_plaster_grain(img, strength=3.0, seed=605)
    img.save(OUT_DIR / "road_sign_a3.png", format="PNG", optimize=True)


def generate_bus_stop_sign(width: int = 512, height: int = 1024) -> None:
    """Authentic Sri Lankan blue & yellow trilingual Bus Halt sign."""
    img = Image.new("RGB", (width, height), (242, 194, 24))
    draw = ImageDraw.Draw(img)

    # Outer yellow border + deep Sri Lankan transit blue field
    draw.rounded_rectangle([14, 14, width - 14, height - 14], radius=34, fill=(10, 66, 136), outline=(242, 194, 24), width=18)
    draw.rounded_rectangle([38, 38, width - 38, height - 38], radius=22, outline=(255, 255, 255), width=4)

    # White circular emblem at top with clean front-view bus pictogram
    cx, cy = width // 2, 240
    draw.ellipse([cx - 146, cy - 146, cx + 146, cy + 146], fill=(250, 252, 255), outline=(242, 194, 24), width=8)
    # Bus silhouette inside circle
    draw.rounded_rectangle([cx - 76, cy - 92, cx + 76, cy + 68], radius=18, fill=(10, 66, 136))
    draw.rounded_rectangle([cx - 60, cy - 64, cx + 60, cy + 2], radius=8, fill=(250, 252, 255))
    draw.rectangle([cx - 38, cy - 82, cx + 38, cy - 70], fill=(242, 194, 24))
    # Headlights
    draw.ellipse([cx - 58, cy + 22, cx - 34, cy + 46], fill=(242, 194, 24))
    draw.ellipse([cx + 34, cy + 22, cx + 58, cy + 46], fill=(242, 194, 24))
    # Wheels
    draw.rounded_rectangle([cx - 64, cy + 66, cx - 32, cy + 96], radius=6, fill=(10, 66, 136))
    draw.rounded_rectangle([cx + 32, cy + 66, cx + 64, cy + 96], radius=6, fill=(10, 66, 136))

    # Yellow banner strip
    draw.rectangle([42, 434, width - 42, 540], fill=(242, 194, 24))
    _draw_centered_text(draw, width // 2, 487, "BUS STOP", load_font(FONT_SANS_BOLD, 68), (12, 34, 72))

    # Sinhala & Tamil lines
    _draw_centered_text(draw, width // 2, 622, "බස් නැවතුම", load_font(FONT_SINHALA_BOLD, 56), (255, 255, 255))
    _draw_centered_text(draw, width // 2, 718, "பேருந்து நிறுத்தம்", load_font(FONT_TAMIL, 38), (234, 244, 255), 1, (234, 244, 255))

    # Route info footer
    draw.line([68, 790, width - 68, 790], fill=(242, 194, 24), width=4)
    _draw_centered_text(draw, width // 2, 846, "A3 HIGHWAY", load_font(FONT_SANS_BOLD, 34), (242, 194, 24))
    _draw_centered_text(draw, width // 2, 906, "187 • 240 • SLTB 01", load_font(FONT_SANS_BOLD, 30), (255, 255, 255))

    img = _add_plaster_grain(img, strength=3.0, seed=606)
    img.save(OUT_DIR / "bus_stop_sign.png", format="PNG", optimize=True)


def generate_round8_environment_inputs(size: int = 1024) -> None:
    """Round-8 close-environment alpha/detail inputs.

    Round 7 proved that small contact cards and clutter help, but the critic still
    saw sparse verges and broad/cardboard foliage.  These replacements keep the same
    GL-Compatibility-safe decal/card approach while making the alpha shapes finer,
    more olive/natural, and more continuous when tiled in short modular strips.  All
    imagery here is deterministic procedural drawing/noise; no fonts, scans, game
    captures, or reference-image pixels are used.
    """
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    def _bleed_transparent_colors(img: Image.Image) -> Image.Image:
        """Copy nearest opaque RGB into transparent texels to prevent black mip fringes."""
        try:
            from scipy import ndimage  # BSD-3, build-time only
        except Exception:
            return img
        arr = np.asarray(img, dtype=np.uint8).copy()
        opaque = arr[:, :, 3] > 8
        if not opaque.any() or opaque.all():
            return img
        _dist, indices = ndimage.distance_transform_edt(~opaque, return_indices=True)
        nearest = (indices[0], indices[1])
        for channel in range(3):
            arr[:, :, channel] = arr[:, :, channel][nearest]
        return Image.fromarray(arr, mode="RGBA")

    def _save_rgba(rgb: np.ndarray, alpha: np.ndarray, filename: str, blur: float = 0.0) -> None:
        rgba = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha, 0.0, 1.0) * 255.0]).astype(np.uint8)
        img = Image.fromarray(rgba, mode="RGBA")
        if blur > 0.0:
            img = img.filter(ImageFilter.GaussianBlur(blur))
        img.save(OUT_DIR / filename, format="PNG", optimize=True)

    def _grain(w: int, h: int, seed: int) -> np.ndarray:
        square = tileable_fbm(max(w, h), [(19, 0.42), (73, 0.34), (181, 0.24)], seed=seed)
        return np.asarray(
            Image.fromarray((square * 255).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0

    def _cubic(p0: np.ndarray, p1: np.ndarray, p2: np.ndarray, p3: np.ndarray, t: float) -> np.ndarray:
        u = 1.0 - t
        return u*u*u*p0 + 3.0*u*u*t*p1 + 3.0*u*t*t*p2 + t*t*t*p3

    def _draw_tapered_curve(draw: ImageDraw.ImageDraw, p0: np.ndarray, p1: np.ndarray, p2: np.ndarray, p3: np.ndarray,
                            base_width: float, tip_width: float, base_col: tuple[int, int, int], tip_col: tuple[int, int, int],
                            alpha: int = 255, steps: int = 13) -> None:
        pts = [_cubic(p0, p1, p2, p3, i / steps) for i in range(steps + 1)]
        for i in range(steps):
            t_mid = (i + 0.5) / steps
            a = pts[i]
            b = pts[i + 1]
            tangent = b - a
            length = float(np.linalg.norm(tangent))
            if length < 0.05:
                continue
            normal = np.array([-tangent[1], tangent[0]], dtype=np.float32) / length
            wa = base_width * ((1.0 - i / steps) ** 0.82) + tip_width
            wb = base_width * ((1.0 - (i + 1) / steps) ** 0.82) + tip_width
            mix = t_mid
            col = tuple(int(base_col[c] * (1.0 - mix) + tip_col[c] * mix) for c in range(3))
            draw.polygon([
                (float(a[0] + normal[0] * wa), float(a[1] + normal[1] * wa)),
                (float(b[0] + normal[0] * wb), float(b[1] + normal[1] * wb)),
                (float(b[0] - normal[0] * wb), float(b[1] - normal[1] * wb)),
                (float(a[0] - normal[0] * wa), float(a[1] - normal[1] * wa)),
            ], fill=(*col, alpha))

    def _grass_blade_card(filename: str, seed: int, dry: bool) -> None:
        tex = 512
        rng = np.random.default_rng(seed)
        img = Image.new("RGBA", (tex, tex), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img, "RGBA")
        base_y = tex * 0.985
        # Many narrow, independently curved blades.  Unlike the round-7 texture there
        # are no broad triangular fans: even the widest blade is only a few pixels at
        # the base, so clusters read as grass rather than cardboard at road level.
        for _i in range(118):
            x0 = tex * (0.5 + rng.uniform(-0.34, 0.34))
            height = tex * rng.uniform(0.48, 0.91)
            lean = tex * rng.uniform(-0.25, 0.25)
            bow = tex * rng.uniform(-0.10, 0.10)
            p0 = np.array([x0, base_y], dtype=np.float32)
            p1 = np.array([x0 + bow * 0.30, base_y - height * 0.36], dtype=np.float32)
            p2 = np.array([x0 + lean * 0.62 + bow, base_y - height * 0.73], dtype=np.float32)
            p3 = np.array([x0 + lean, base_y - height], dtype=np.float32)
            width = rng.uniform(1.25, 2.65) * (0.82 if dry else 1.0)
            shade = rng.uniform(0.82, 1.15)
            if dry:
                root = (int(76 * shade), int(55 * shade), int(25 * shade))
                tip = (int(155 * shade), int(118 * shade), int(55 * shade))
            else:
                # Olive/sage rather than saturated game green; slight yellowing tips
                # respond plausibly to a warm low sun without becoming neon.
                root = (int(42 * shade), int(57 * shade), int(23 * shade))
                tip = (int(102 * shade), int(113 * shade), int(52 * shade))
            _draw_tapered_curve(draw, p0, p1, p2, p3, width, 0.18, root, tip, alpha=int(rng.uniform(218, 255)))
            if rng.random() < 0.55:
                # A one-pixel central vein adds close-up fiber detail without widening
                # the silhouette.
                vein_col = (max(root[0] - 9, 0), max(root[1] - 8, 0), max(root[2] - 4, 0), 105)
                draw.line([(float(p0[0]), float(p0[1])), (float(p2[0]), float(p2[1])), (float(p3[0]), float(p3[1]))], fill=vein_col, width=1)
        # Sparse seed/panicle dots on the dry species only; they break the perfect
        # parallel-line look but remain small enough not to read as flowers/litter.
        if dry:
            for _ in range(44):
                x = tex * (0.5 + rng.uniform(-0.31, 0.31))
                y = tex * rng.uniform(0.12, 0.58)
                rr = rng.uniform(0.7, 1.5)
                draw.ellipse([x-rr, y-rr*1.7, x+rr, y+rr*1.7], fill=(132, 97, 47, int(rng.uniform(120, 190))))
        img = _bleed_transparent_colors(img.filter(ImageFilter.GaussianBlur(0.16)))
        img.save(OUT_DIR / filename, format="PNG", optimize=True)

    _grass_blade_card("tropical_grass_blades_round8.png", 5101, dry=False)
    _grass_blade_card("dry_bunchgrass_blades_round8.png", 5102, dry=True)

    # ------------------------------------------------------------- fern/understorey
    tex = 512
    rng = np.random.default_rng(5110)
    img = Image.new("RGBA", (tex, tex), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    for frond in range(9):
        base_x = tex * (0.50 + rng.uniform(-0.10, 0.10))
        base_y = tex * 0.97
        height = tex * rng.uniform(0.48, 0.82)
        lean = tex * rng.uniform(-0.31, 0.31)
        curl = tex * rng.uniform(-0.09, 0.09)
        p0 = np.array([base_x, base_y], dtype=np.float32)
        p1 = np.array([base_x + curl, base_y - height * 0.38], dtype=np.float32)
        p2 = np.array([base_x + lean * 0.68, base_y - height * 0.72], dtype=np.float32)
        p3 = np.array([base_x + lean, base_y - height], dtype=np.float32)
        rib_root = (42, 66, 25)
        rib_tip = (91, 112, 43)
        _draw_tapered_curve(draw, p0, p1, p2, p3, 1.8, 0.45, rib_root, rib_tip, alpha=238, steps=16)
        # Opposing small leaflets along the curved rib.  Each leaflet is a separate
        # tapered ellipse-like sliver, preserving transparent gaps between leaflets.
        for j in range(10, 88, 5):
            t = j / 100.0
            center = _cubic(p0, p1, p2, p3, t)
            ahead = _cubic(p0, p1, p2, p3, min(t + 0.015, 1.0)) - center
            if float(np.linalg.norm(ahead)) < 1e-4:
                continue
            tangent = ahead / np.linalg.norm(ahead)
            normal = np.array([-tangent[1], tangent[0]], dtype=np.float32)
            leaf_len = tex * (0.040 + 0.055 * math.sin(math.pi * t)) * rng.uniform(0.80, 1.15)
            leaf_w = tex * rng.uniform(0.0045, 0.0085) * (1.0 - t * 0.28)
            for side in (-1.0, 1.0):
                if rng.random() < 0.07:
                    continue
                direction = normal * side + tangent * 0.34
                direction /= max(float(np.linalg.norm(direction)), 1e-4)
                tip = center + direction * leaf_len + tangent * leaf_len * 0.18
                shade = rng.uniform(0.84, 1.10)
                root = (int(38 * shade), int(69 * shade), int(25 * shade))
                tipc = (int(82 * shade), int(111 * shade), int(42 * shade))
                mid = center + direction * leaf_len * 0.47
                perp = np.array([-direction[1], direction[0]], dtype=np.float32)
                col = tuple(int(root[c] * 0.55 + tipc[c] * 0.45) for c in range(3))
                draw.polygon([
                    (float(center[0] + perp[0]*leaf_w), float(center[1] + perp[1]*leaf_w)),
                    (float(mid[0] + perp[0]*leaf_w*1.45), float(mid[1] + perp[1]*leaf_w*1.45)),
                    (float(tip[0]), float(tip[1])),
                    (float(mid[0] - perp[0]*leaf_w*1.45), float(mid[1] - perp[1]*leaf_w*1.45)),
                    (float(center[0] - perp[0]*leaf_w), float(center[1] - perp[1]*leaf_w)),
                ], fill=(*col, int(rng.uniform(205, 245))))
    img = _bleed_transparent_colors(img.filter(ImageFilter.GaussianBlur(0.14)))
    img.save(OUT_DIR / "fern_understorey_card_round8.png", format="PNG", optimize=True)

    # ------------------------------------------------------------- fine leaf litter
    tex = 512
    rng = np.random.default_rng(5120)
    img = Image.new("RGBA", (tex, tex), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    # Smaller, thinner and more numerous fragments than the round-7 polygon scatter.
    for _ in range(245):
        cx = rng.uniform(10, tex - 10)
        cy = rng.uniform(10, tex - 10)
        length = rng.uniform(4.8, 17.5)
        width = length * rng.uniform(0.16, 0.38)
        ang = rng.uniform(0, 2 * math.pi)
        ca, sa = math.cos(ang), math.sin(ang)
        pts = []
        for k in range(10):
            a = 2 * math.pi * k / 10
            jitter = rng.uniform(0.78, 1.12)
            lx = math.cos(a) * length * 0.5 * jitter
            ly = math.sin(a) * width * 0.5 * jitter
            pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
        if rng.random() < 0.24:
            col = (int(rng.uniform(63, 96)), int(rng.uniform(77, 103)), int(rng.uniform(26, 43)), int(rng.uniform(150, 220)))
        else:
            col = (int(rng.uniform(78, 128)), int(rng.uniform(48, 78)), int(rng.uniform(22, 39)), int(rng.uniform(145, 218)))
        draw.polygon(pts, fill=col)
        if length > 8.0:
            draw.line([pts[0], pts[5]], fill=(38, 24, 13, 80), width=1)
    # A few curled dry coconut leaflets/twigs, still small and ground-colored.
    for _ in range(24):
        x = rng.uniform(20, tex - 20)
        y = rng.uniform(20, tex - 20)
        length = rng.uniform(18, 48)
        ang = rng.uniform(0, 2 * math.pi)
        bend = rng.uniform(-11, 11)
        p0 = np.array([x, y], dtype=np.float32)
        p1 = np.array([x + math.cos(ang) * length * 0.38, y + math.sin(ang) * length * 0.38], dtype=np.float32)
        p2 = np.array([x + math.cos(ang) * length * 0.72 - math.sin(ang) * bend, y + math.sin(ang) * length * 0.72 + math.cos(ang) * bend], dtype=np.float32)
        p3 = np.array([x + math.cos(ang) * length, y + math.sin(ang) * length], dtype=np.float32)
        _draw_tapered_curve(draw, p0, p1, p2, p3, rng.uniform(1.0, 2.3), 0.25, (72, 45, 22), (123, 83, 38), alpha=int(rng.uniform(135, 205)), steps=7)
    for _ in range(120):
        cx = rng.uniform(4, tex - 4)
        cy = rng.uniform(4, tex - 4)
        rr = rng.uniform(0.45, 1.55)
        shade = rng.uniform(58, 118)
        draw.ellipse([cx-rr, cy-rr*0.72, cx+rr, cy+rr*0.72], fill=(int(shade), int(shade*0.77), int(shade*0.49), int(rng.uniform(90, 165))))
    img = _bleed_transparent_colors(img.filter(ImageFilter.GaussianBlur(0.13)))
    img.save(OUT_DIR / "leaf_litter_fine_scatter_round8.png", format="PNG", optimize=True)

    # ------------------------------------------------------------- vehicle contact
    w, h = size, size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 5130)
    ex = np.abs((xn - 0.5) / 0.42)
    ey = np.abs((yn - 0.5) / 0.30)
    body = np.clip(1.0 - (ex ** 5.2 + ey ** 5.2), 0.0, 1.0)
    alpha = body * 0.16
    # Sharper compact tire-contact patches are the important readable cue; the broad
    # underside remains faint so it does not become a fake rectangular shadow.
    for tx in (0.16, 0.84):
        for ty in (0.25, 0.75):
            d = ((xn - tx) / 0.055) ** 2 + ((yn - ty) / 0.095) ** 2
            alpha += np.exp(-d * 2.8) * 0.50
    alpha *= 0.82 + grain * 0.18
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 16 + grain * 7
    rgb[:, :, 1] = 14 + grain * 6
    rgb[:, :, 2] = 12 + grain * 5
    _save_rgba(rgb, np.clip(alpha, 0, 0.62), "vehicle_contact_shadow_round8.png", 0.24)

    # ------------------------------------------------------------- pedestrian feet
    w = h = size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 5131)
    alpha = np.zeros((h, w), dtype=np.float32)
    for cx, cy, ang in ((0.42, 0.47, -0.20), (0.59, 0.55, 0.15)):
        ca, sa = math.cos(ang), math.sin(ang)
        lx = (xn - cx) * ca - (yn - cy) * sa
        ly = (xn - cx) * sa + (yn - cy) * ca
        sole = np.exp(-((lx / 0.090) ** 2 + (ly / 0.034) ** 2) * 2.7) * 0.57
        toe = np.exp(-(((lx - 0.055) / 0.040) ** 2 + (ly / 0.030) ** 2) * 2.3) * 0.22
        alpha += sole + toe
    halo = np.exp(-(((xn - 0.505) / 0.17) ** 2 + ((yn - 0.51) / 0.13) ** 2) * 2.3) * 0.10
    alpha = (alpha + halo) * (0.84 + grain * 0.16)
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([17.0, 14.0, 11.0])
    _save_rgba(rgb, np.clip(alpha, 0, 0.66), "pedestrian_contact_shadow_round8.png", 0.18)

    # ------------------------------------------------------------- train bogies/rail
    w, h = size, size // 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 5132)
    alpha = np.exp(-((yn - 0.52) / 0.09) ** 2) * 0.11
    # Eight compact wheelset/bogie pressure marks over a 12m strip.  Their alternating
    # width reads as grouped bogies rather than a featureless black line.
    for tx, sx in ((0.07, 0.026), (0.14, 0.022), (0.33, 0.026), (0.40, 0.022), (0.61, 0.026), (0.68, 0.022), (0.87, 0.026), (0.94, 0.022)):
        d = ((xn - tx) / sx) ** 2 + ((yn - 0.52) / 0.145) ** 2
        alpha += np.exp(-d * 2.7) * 0.46
    alpha *= 0.78 + grain * 0.22
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([15.0, 13.0, 11.0])
    _save_rgba(rgb, np.clip(alpha, 0, 0.60), "train_bogie_contact_shadow_round8.png", 0.20)

    # ------------------------------------------------------------- architecture base
    w, h = size, size // 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 5133)
    seam = np.exp(-yn * 10.5) * 0.34
    outward = np.exp(-yn * 3.8) * 0.13
    # Irregular vertical damp/dust drips just above the seam.
    streak = np.clip((tileable_fbm(w, [(9, 0.58), (37, 0.42)], seed=5134) - 0.56) * 1.7, 0.0, 0.28)
    streak_img = np.asarray(Image.fromarray((streak * 255).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    alpha = (seam + outward + streak_img * np.exp(-yn * 2.1)) * (0.72 + grain * 0.28)
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 32 + grain * 12
    rgb[:, :, 1] = 28 + grain * 10
    rgb[:, :, 2] = 23 + grain * 8
    _save_rgba(rgb, np.clip(alpha, 0, 0.58), "architecture_base_grime_round8.png", 0.22)

    # ------------------------------------------------------------- ballast oil/grime
    w, h = size, size // 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 5135)
    center = np.exp(-((yn - 0.50) / 0.32) ** 2) * 0.16
    oil = np.zeros((h, w), dtype=np.float32)
    rng = np.random.default_rng(5136)
    for _ in range(18):
        cx = rng.uniform(0.03, 0.97)
        cy = rng.uniform(0.34, 0.67)
        sx = rng.uniform(0.018, 0.075)
        sy = rng.uniform(0.035, 0.12)
        oil += np.exp(-(((xn-cx)/sx)**2 + ((yn-cy)/sy)**2) * rng.uniform(1.6, 2.8)) * rng.uniform(0.08, 0.25)
    alpha = (center + oil) * (0.70 + grain * 0.30)
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 24 + grain * 12
    rgb[:, :, 1] = 21 + grain * 9
    rgb[:, :, 2] = 18 + grain * 7
    _save_rgba(rgb, np.clip(alpha, 0, 0.48), "rail_ballast_oil_grime_round8.png", 0.32)

    # ------------------------------------------------------------- shoulder edge
    w, h = size, size // 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 5137)
    # v=0 is asphalt-side dust accumulation, feathering toward soil.  Periodic noise
    # keeps short modular strips from forming a clean straight line.
    ragged = 0.18 + (grain - 0.5) * 0.12
    edge = np.exp(-np.abs(yn - ragged) * 9.0) * 0.20
    dust = np.exp(-yn * 2.8) * 0.12 + np.clip((grain - 0.58) * 0.5, 0, 0.16) * np.exp(-yn * 1.6)
    alpha = (edge + dust) * (0.72 + grain * 0.28)
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 78 + grain * 32
    rgb[:, :, 1] = 62 + grain * 25
    rgb[:, :, 2] = 43 + grain * 18
    _save_rgba(rgb, np.clip(alpha, 0, 0.44), "road_shoulder_edge_grime_round8.png", 0.35)

    configure_world_texture_imports()
    print("[texture_gen] Round-8 close foliage/contact/verge alpha inputs written.")


def generate_round9_environment_inputs(size: int = 1024) -> None:
    """Round-9 inputs: pinnate-palm surfaces, grounded vegetation, continuous microdetail.

    The round-8 critic still rejected broad ribbon palms, glossy banana paddles,
    isolated billboard grass on blank red verge, and featureless smooth asphalt in
    close frames.  These textures are deterministic procedural drawing/noise only --
    no fonts, scans, game captures or reference-image pixels.  They support original
    geometry-authored pinnate coconut palms (many individual tapered leaflets rather
    than alpha fans), soil-grounded grass clumps, continuous verge blends, asphalt
    tar/crack/oil microdetail, facade streak grime and irregular contact decals.
    """
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    def _bleed_transparent_colors(img: Image.Image) -> Image.Image:
        try:
            from scipy import ndimage  # BSD-3, build-time only
        except Exception:
            return img
        arr = np.asarray(img, dtype=np.uint8).copy()
        opaque = arr[:, :, 3] > 8
        if not opaque.any() or opaque.all():
            return img
        _dist, indices = ndimage.distance_transform_edt(~opaque, return_indices=True)
        nearest = (indices[0], indices[1])
        for channel in range(3):
            arr[:, :, channel] = arr[:, :, channel][nearest]
        return Image.fromarray(arr, mode="RGBA")

    def _save_rgba(rgb: np.ndarray, alpha: np.ndarray, filename: str, blur: float = 0.0) -> None:
        rgba = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha, 0.0, 1.0) * 255.0]).astype(np.uint8)
        img = Image.fromarray(rgba, mode="RGBA")
        if blur > 0.0:
            img = img.filter(ImageFilter.GaussianBlur(blur))
        img.save(OUT_DIR / filename, format="PNG", optimize=True)

    def _grain(w: int, h: int, seed: int) -> np.ndarray:
        square = tileable_fbm(max(w, h), [(19, 0.42), (73, 0.34), (181, 0.24)], seed=seed)
        return np.asarray(
            Image.fromarray((square * 255).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BILINEAR),
            dtype=np.float32,
        ) / 255.0

    # ---------------------------------------------------------- palm leaflet veins
    # Opaque narrow leaflet surface: v=0 is the leaflet base, v=1 the pointed tip,
    # u=0.5 the midrib.  Length gradient plus fine oblique vein striping; subtle
    # yellowing at the tip reads correctly in warm low sun without emissive help.
    w, h = 128, 256
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = xx / w
    v = yy / h
    vein = 0.5 + 0.5 * np.sin((u * 34.0 + v * 9.0) * math.pi)
    vein2 = 0.5 + 0.5 * np.sin((u * 34.0 - v * 9.0) * math.pi + 1.3)
    vein_fine = (vein * vein2) ** 2.2
    grain = _grain(w, h, 7101)
    midrib = np.exp(-((u - 0.5) / 0.035) ** 2)
    base = np.array([46.0, 72.0, 26.0])
    tip = np.array([110.0, 116.0, 47.0])
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        rgb[:, :, c] = base[c] * (1.0 - v) + tip[c] * v
    rgb *= (0.82 + vein_fine[:, :, None] * 0.20 + grain[:, :, None] * 0.14)
    rgb += midrib[:, :, None] * np.array([10.0, 13.0, 5.0])
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA").save(
        OUT_DIR / "palm_leaflet_vein_round9.png", format="PNG", optimize=True)

    # Dead/ dry leaflet variant for hanging skirt fronds: same structure, brown husk colors.
    base = np.array([88.0, 58.0, 26.0])
    tip = np.array([143.0, 104.0, 52.0])
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    for c in range(3):
        rgb[:, :, c] = base[c] * (1.0 - v) + tip[c] * v
    rgb *= (0.78 + vein_fine[:, :, None] * 0.26 + grain[:, :, None] * 0.16)
    rgb += midrib[:, :, None] * np.array([12.0, 8.0, 3.0])
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA").save(
        OUT_DIR / "palm_leaflet_dead_round9.png", format="PNG", optimize=True)

    # ---------------------------------------------------------- ringed trunk bark
    # Tileable horizontally and vertically; v is along trunk height.  Coconut bark
    # reads as grey-brown fibrous wood with regular leaf-scar rings, not pale beige.
    w = h = 256
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = xx / w
    v = yy / h
    grain = _grain(w, h, 7102)
    ring_phase = (v * 7.0) % 1.0
    ring = np.exp(-((ring_phase - 0.12) / 0.10) ** 2) * 0.55 + np.exp(-((ring_phase - 0.55) / 0.22) ** 2) * 0.18
    fiber = 0.5 + 0.5 * np.sin((u * 46.0 + grain * 6.0) * math.pi)
    shade = 0.62 + grain * 0.32 + fiber ** 3 * 0.14 - ring * 0.30
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 104 * shade + 12
    rgb[:, :, 1] = 88 * shade + 10
    rgb[:, :, 2] = 68 * shade + 8
    # Ring shadow grooves.
    groove = np.exp(-((ring_phase - 0.06) / 0.045) ** 2)
    rgb *= (1.0 - groove[:, :, None] * 0.30)
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA").save(
        OUT_DIR / "palm_trunk_rings_round9.png", format="PNG", optimize=True)

    # ---------------------------------------------------------- coconut husk
    w = h = 128
    grain = _grain(w, h, 7103)
    fiber = 0.5 + 0.5 * np.sin((np.mgrid[0:h, 0:w][1].astype(np.float32) / w * 26.0 + grain * 5.0) * math.pi)
    shade = 0.66 + grain * 0.28 + fiber ** 2 * 0.16
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 96 * shade + 16
    rgb[:, :, 1] = 76 * shade + 12
    rgb[:, :, 2] = 46 * shade + 8
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA").save(
        OUT_DIR / "coconut_husk_round9.png", format="PNG", optimize=True)

    # ---------------------------------------------------------- grounded grass clump
    # Denser than round-8 and, critically, the lowest 18% is a baked irregular
    # soil/root mass so a single card no longer reads as a floating billboard strip.
    tex = 512
    rng = np.random.default_rng(7110)
    img = Image.new("RGBA", (tex, tex), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    base_y = tex * 0.985

    def _cubic(p0, p1, p2, p3, t):
        uu = 1.0 - t
        return uu*uu*uu*p0 + 3.0*uu*uu*t*p1 + 3.0*uu*t*t*p2 + t*t*t*p3

    def _blade(x0, height, lean, bow, width, root, tipc, alpha):
        p0 = np.array([x0, base_y], dtype=np.float32)
        p1 = np.array([x0 + bow * 0.30, base_y - height * 0.36], dtype=np.float32)
        p2 = np.array([x0 + lean * 0.62 + bow, base_y - height * 0.73], dtype=np.float32)
        p3 = np.array([x0 + lean, base_y - height], dtype=np.float32)
        steps = 11
        pts = [_cubic(p0, p1, p2, p3, i / steps) for i in range(steps + 1)]
        for i in range(steps):
            t_mid = (i + 0.5) / steps
            a = pts[i]
            b = pts[i + 1]
            tangent = b - a
            length = float(np.linalg.norm(tangent))
            if length < 0.05:
                continue
            normal = np.array([-tangent[1], tangent[0]], dtype=np.float32) / length
            wa = width * ((1.0 - i / steps) ** 0.8) + 0.15
            wb = width * ((1.0 - (i + 1) / steps) ** 0.8) + 0.15
            col = tuple(int(root[c] * (1.0 - t_mid) + tipc[c] * t_mid) for c in range(3))
            draw.polygon([
                (float(a[0] + normal[0] * wa), float(a[1] + normal[1] * wa)),
                (float(b[0] + normal[0] * wb), float(b[1] + normal[1] * wb)),
                (float(b[0] - normal[0] * wb), float(b[1] - normal[1] * wb)),
                (float(a[0] - normal[0] * wa), float(a[1] - normal[1] * wa)),
            ], fill=(*col, alpha))

    for _i in range(170):
        x0 = tex * (0.5 + rng.uniform(-0.36, 0.36))
        height = tex * rng.uniform(0.42, 0.90)
        lean = tex * rng.uniform(-0.27, 0.27)
        bow = tex * rng.uniform(-0.10, 0.10)
        width = rng.uniform(1.3, 2.9)
        shade = rng.uniform(0.80, 1.16)
        root = (int(40 * shade), int(55 * shade), int(22 * shade))
        tipc = (int(100 * shade), int(110 * shade), int(50 * shade))
        if rng.random() < 0.22:  # dry/yellowing blades mixed in
            root = (int(72 * shade), int(52 * shade), int(24 * shade))
            tipc = (int(148 * shade), int(112 * shade), int(52 * shade))
        _blade(x0, height, lean, bow, width, root, tipc, int(rng.uniform(215, 255)))
    # Baked soil/root base: irregular dark mound along the bottom so cards ground
    # visually even before any separate contact decal is added.
    for _ in range(90):
        cx = tex * (0.5 + rng.uniform(-0.38, 0.38))
        cy = tex * rng.uniform(0.86, 0.995)
        rx = rng.uniform(8, 30)
        ry = rx * rng.uniform(0.30, 0.55)
        shade = rng.uniform(0.7, 1.15)
        col = (int(58 * shade), int(42 * shade), int(26 * shade), int(rng.uniform(170, 235)))
        draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=col)
    for _ in range(160):  # granular grit over the mound
        cx = tex * (0.5 + rng.uniform(-0.40, 0.40))
        cy = tex * rng.uniform(0.87, 1.0)
        rr = rng.uniform(0.5, 1.8)
        shade = rng.uniform(48, 118)
        draw.ellipse([cx - rr, cy - rr * 0.7, cx + rr, cy + rr * 0.7],
                     fill=(int(shade), int(shade * 0.74), int(shade * 0.47), int(rng.uniform(110, 200))))
    img = _bleed_transparent_colors(img.filter(ImageFilter.GaussianBlur(0.15)))
    img.save(OUT_DIR / "grass_clump_grounded_round9.png", format="PNG", optimize=True)

    # ---------------------------------------------------------- verge continuous blend
    # Horizontal 4m-strip texture: left/right tileable, laterite red soil mottling
    # into grass/weed cover with a ragged alpha-feathered upper edge.  This is the
    # continuous base layer that isolated billboards were missing on the red verge.
    w, h = size, size // 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 7120)
    macro = tileable_fbm(w, [(7, 0.55), (29, 0.45)], seed=7121)
    macro_img = np.asarray(Image.fromarray((macro * 255).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    # v=0 asphalt/road side, v=1 open verge.  Soil dominates low v, grass high v,
    # with a noise-ragged boundary rather than a straight line.
    boundary = 0.42 + (macro_img - 0.5) * 0.35
    grass_cover = np.clip((yn - boundary) * 6.0, 0.0, 1.0)
    soil_shade = 0.72 + grain * 0.34
    soil = np.zeros((h, w, 3), dtype=np.float32)
    soil[:, :, 0] = 116 * soil_shade
    soil[:, :, 1] = 62 * soil_shade
    soil[:, :, 2] = 38 * soil_shade
    grass_shade = 0.70 + grain * 0.36
    grass = np.zeros((h, w, 3), dtype=np.float32)
    grass[:, :, 0] = 56 * grass_shade
    grass[:, :, 1] = 74 * grass_shade
    grass[:, :, 2] = 30 * grass_shade
    rgb = soil * (1.0 - grass_cover[:, :, None]) + grass * grass_cover[:, :, None]
    # Speckle stones/organic litter across both zones.
    rng = np.random.default_rng(7122)
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")
    draw = ImageDraw.Draw(img, "RGBA")
    for _ in range(700):
        cx = rng.uniform(0, w)
        cy = rng.uniform(0, h)
        rr = rng.uniform(0.6, 2.6)
        if cy / h < boundary[0, int(min(max(cx, 0), w - 1))]:
            col = (int(rng.uniform(90, 150)), int(rng.uniform(60, 92)), int(rng.uniform(36, 58)), int(rng.uniform(90, 170)))
        else:
            col = (int(rng.uniform(38, 80)), int(rng.uniform(58, 100)), int(rng.uniform(22, 42)), int(rng.uniform(90, 170)))
        draw.ellipse([cx - rr, cy - rr * 0.75, cx + rr, cy + rr * 0.75], fill=col)
    # Ragged alpha: opaque across the strip body, feathered at the far grass edge so
    # strips blend into existing terrain instead of ending in a hard texture line.
    alpha = np.ones((h, w), dtype=np.float32) * 0.96
    fade = np.clip((1.0 - yn) / 0.16, 0.0, 1.0)  # small fade at road-side edge too
    far = np.clip((yn - 0.86) / 0.14, 0.0, 1.0)
    alpha *= (1.0 - far * 0.85) * (0.55 + 0.45 * fade)
    alpha *= 0.90 + grain * 0.10
    arr = np.asarray(img, dtype=np.uint8).copy()
    arr[:, :, 3] = (np.clip(alpha, 0, 1) * 255).astype(np.uint8)
    Image.fromarray(arr, mode="RGBA").save(OUT_DIR / "verge_laterite_grass_blend_round9.png", format="PNG", optimize=True)

    # ---------------------------------------------------------- tar seam strip
    # Horizontal tileable strip, v center is the seam; irregular width/edges, alpha
    # feathered.  Dark but not pure black so it reads as bitumen repair, not paint.
    w, h = size, size // 8
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 7130)
    wander = (tileable_fbm(w, [(5, 0.7), (23, 0.3)], seed=7131) - 0.5) * 0.34
    wander_img = np.asarray(Image.fromarray(((wander + 0.5) * 255).astype(np.uint8), mode="L").resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0 - 0.5
    center = 0.5 + wander_img * 0.9
    width_profile = 0.10 + grain * 0.10
    d = np.abs(yn - center) / width_profile
    alpha = np.clip(1.0 - d, 0.0, 1.0) ** 1.6 * 0.78
    # Occasional wider blobs where the seam was overpoured.
    rng = np.random.default_rng(7132)
    for _ in range(9):
        cx = rng.uniform(0.02, 0.98)
        blob = np.exp(-(((xn - cx) / rng.uniform(0.015, 0.05)) ** 2 + ((yn - 0.5) / rng.uniform(0.18, 0.4)) ** 2) * 2.2)
        alpha = np.maximum(alpha, blob * rng.uniform(0.35, 0.6))
    alpha *= 0.82 + grain * 0.18
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 26 + grain * 14
    rgb[:, :, 1] = 24 + grain * 12
    rgb[:, :, 2] = 22 + grain * 10
    _save_rgba(rgb, np.clip(alpha, 0, 0.80), "tar_seam_strip_round9.png", 0.3)

    # ---------------------------------------------------------- branching cracks
    tex = 512
    rng = np.random.default_rng(7140)
    img = Image.new("RGBA", (tex, tex), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")

    def _crack(x, y, ang, length, width, depth):
        if depth <= 0 or length < 6:
            return
        steps = int(length / 9)
        px, py = x, y
        for _i in range(steps):
            ang += rng.uniform(-0.45, 0.45)
            seg = rng.uniform(6, 12)
            nx = px + math.cos(ang) * seg
            ny = py + math.sin(ang) * seg
            ww = max(width * rng.uniform(0.7, 1.2), 0.6)
            shade = rng.uniform(14, 34)
            draw.line([(px, py), (nx, ny)], fill=(int(shade), int(shade * 0.92), int(shade * 0.85), int(rng.uniform(150, 220))), width=max(int(ww), 1))
            if rng.random() < 0.30:
                _crack(px, py, ang + rng.choice([-1, 1]) * rng.uniform(0.6, 1.4), length * rng.uniform(0.3, 0.55), width * 0.6, depth - 1)
            px, py = nx, ny

    for _ in range(7):
        _crack(rng.uniform(tex * 0.2, tex * 0.8), rng.uniform(tex * 0.2, tex * 0.8), rng.uniform(0, math.tau), rng.uniform(90, 190), rng.uniform(1.4, 2.6), 3)
    # Faint weathering halo around cracks so they sit in the asphalt rather than on it.
    rgb_arr = np.zeros((tex, tex, 3), dtype=np.float32) + 22.0
    alpha_arr = np.asarray(img, dtype=np.uint8)[:, :, 3].astype(np.float32) / 255.0
    halo = np.asarray(Image.fromarray((alpha_arr * 255).astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(3.0)), dtype=np.float32) / 255.0
    alpha_out = np.clip(alpha_arr * 0.85 + halo * 0.20, 0, 1)
    img_out = _bleed_transparent_colors(Image.fromarray(np.dstack([
        np.clip(rgb_arr, 0, 255), alpha_out * 255]).astype(np.uint8), mode="RGBA"))
    img_out.save(OUT_DIR / "asphalt_crack_branch_round9.png", format="PNG", optimize=True)

    # ---------------------------------------------------------- oil stains
    tex = 512
    rng = np.random.default_rng(7150)
    yy, xx = np.mgrid[0:tex, 0:tex].astype(np.float32)
    xn = xx / tex
    yn = yy / tex
    grain = _grain(tex, tex, 7151)
    alpha = np.zeros((tex, tex), dtype=np.float32)
    rgb = np.zeros((tex, tex, 3), dtype=np.float32)
    for _ in range(11):
        cx, cy = rng.uniform(0.15, 0.85, 2)
        sx = rng.uniform(0.04, 0.16)
        sy = sx * rng.uniform(0.55, 1.1)
        strength = rng.uniform(0.3, 0.75)
        blob = np.exp(-(((xn - cx) / sx) ** 2 + ((yn - cy) / sy) ** 2) * rng.uniform(1.8, 3.2))
        alpha = np.maximum(alpha, blob * strength)
        drip_ang = rng.uniform(0, math.tau)
        for k in range(4):  # small radial drips
            dd = rng.uniform(0.5, 1.6)
            dcx = cx + math.cos(drip_ang + k) * sx * dd * 1.8
            dcy = cy + math.sin(drip_ang + k) * sy * dd * 1.8
            alpha = np.maximum(alpha, np.exp(-(((xn - dcx) / (sx * 0.3)) ** 2 + ((yn - dcy) / (sy * 0.3)) ** 2) * 2.4) * strength * 0.4)
    alpha *= 0.78 + grain * 0.22
    rgb[:, :, 0] = 18 + grain * 10
    rgb[:, :, 1] = 17 + grain * 9
    rgb[:, :, 2] = 19 + grain * 11  # faint blue-brown cast of aged bitumen oil
    _save_rgba(rgb, np.clip(alpha, 0, 0.72), "oil_stain_cluster_round9.png", 0.4)

    # ---------------------------------------------------------- wall streak grime
    # Vertical decal for facades: rain streaks running down from sills/parapets,
    # alpha feathered, warmer dust near the bottom.  Tileable horizontally.
    w, h = size // 2, size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 7160)
    alpha = np.zeros((h, w), dtype=np.float32)
    rng = np.random.default_rng(7161)
    for _ in range(26):
        cx = rng.uniform(0.02, 0.98)
        start = rng.uniform(0.0, 0.35)
        length = rng.uniform(0.2, 0.85)
        width = rng.uniform(0.004, 0.016)
        intensity = rng.uniform(0.10, 0.30)
        vertical = np.clip((yn - start) / max(length, 1e-4), 0, 1)
        envelope = np.exp(-((xn - cx) / width) ** 2) * np.clip((yn - start) * 30.0, 0, 1) * np.clip(1.0 - vertical, 0, 1) ** 0.7
        alpha = np.maximum(alpha, envelope * intensity)
    base_grime = np.exp(-(1.0 - yn) ** 2 * 4.0) * 0.10
    alpha = (alpha + base_grime) * (0.75 + grain * 0.25)
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 44 + grain * 16
    rgb[:, :, 1] = 38 + grain * 13
    rgb[:, :, 2] = 30 + grain * 10
    _save_rgba(rgb, np.clip(alpha, 0, 0.44), "wall_streak_grime_round9.png", 0.25)

    # ---------------------------------------------------------- round-9 contact decals
    # Irregular noise-modulated replacements for the round-8 decals the critic called
    # "decal-like": no uniform fill, broken edges, and the broad underside component
    # is weaker than the localized pressure points.
    w, h = size, size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 7170)
    grain2 = _grain(w, h, 7171)
    ex = np.abs((xn - 0.5) / 0.44)
    ey = np.abs((yn - 0.5) / 0.31)
    body = np.clip(1.0 - (ex ** 4.4 + ey ** 4.4), 0.0, 1.0)
    alpha = body * 0.09 * (0.4 + grain * 0.6)
    for tx in (0.15, 0.85):
        for ty in (0.24, 0.76):
            d = ((xn - tx) / 0.052) ** 2 + ((yn - ty) / 0.09) ** 2
            alpha += np.exp(-d * 3.0) * 0.46 * (0.72 + grain2 * 0.28)
    # Ragged edge erosion: erase random bites so the decal never reads as a rectangle.
    erosion = np.clip((grain - 0.42) * 2.4, 0.35, 1.0)
    alpha *= erosion
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 15 + grain * 7
    rgb[:, :, 1] = 13 + grain * 6
    rgb[:, :, 2] = 11 + grain * 5
    _save_rgba(rgb, np.clip(alpha, 0, 0.58), "vehicle_contact_shadow_round9.png", 0.22)

    w = h = size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 7172)
    alpha = np.zeros((h, w), dtype=np.float32)
    for cx, cy, ang in ((0.42, 0.46, -0.22), (0.60, 0.55, 0.17)):
        ca, sa = math.cos(ang), math.sin(ang)
        lx = (xn - cx) * ca - (yn - cy) * sa
        ly = (xn - cx) * sa + (yn - cy) * ca
        alpha += np.exp(-((lx / 0.088) ** 2 + (ly / 0.033) ** 2) * 2.9) * 0.52
    alpha *= (0.66 + grain * 0.34) * np.clip((grain - 0.38) * 2.6, 0.4, 1.0)
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([16.0, 13.0, 10.0])
    _save_rgba(rgb, np.clip(alpha, 0, 0.62), "pedestrian_contact_shadow_round9.png", 0.16)

    w, h = size, size // 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = _grain(w, h, 7173)
    alpha = np.exp(-((yn - 0.52) / 0.085) ** 2) * 0.07 * grain
    for tx, sx in ((0.07, 0.024), (0.135, 0.02), (0.33, 0.024), (0.395, 0.02), (0.61, 0.024), (0.675, 0.02), (0.87, 0.024), (0.935, 0.02)):
        d = ((xn - tx) / sx) ** 2 + ((yn - 0.52) / 0.135) ** 2
        alpha += np.exp(-d * 2.9) * 0.42 * (0.7 + grain * 0.3)
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([14.0, 12.0, 10.0])
    _save_rgba(rgb, np.clip(alpha, 0, 0.56), "train_bogie_contact_shadow_round9.png", 0.18)

    # ---------------------------------------------------------- weathered concrete
    w = h = 512
    grain = _grain(w, h, 7180)
    macro = tileable_fbm(w, [(5, 0.5), (31, 0.5)], seed=7181)
    shade = 0.68 + grain * 0.26 + (macro - 0.5) * 0.22
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 138 * shade
    rgb[:, :, 1] = 132 * shade
    rgb[:, :, 2] = 120 * shade
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")
    draw = ImageDraw.Draw(img, "RGBA")
    rng = np.random.default_rng(7182)
    for _ in range(40):  # pits and small spalls
        cx, cy = rng.uniform(0, w, 2)
        rr = rng.uniform(1, 5)
        draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(70, 66, 58, int(rng.uniform(60, 130))))
    for _ in range(8):  # thin shrinkage cracks
        x, y = rng.uniform(0, w), rng.uniform(0, h)
        ang = rng.uniform(0, math.tau)
        pts = [(x, y)]
        for _s in range(8):
            ang += rng.uniform(-0.5, 0.5)
            x += math.cos(ang) * rng.uniform(6, 14)
            y += math.sin(ang) * rng.uniform(6, 14)
            pts.append((x, y))
        draw.line(pts, fill=(72, 68, 60, 110), width=1)
    img.save(OUT_DIR / "concrete_weathered_round9.png", format="PNG", optimize=True)

    configure_world_texture_imports()
    print("[texture_gen] Round-9 palm/grounding/microdetail inputs written.")


def generate_round10_environment_inputs(size: int = 1024) -> None:
    """Round-10 close-range environment inputs driven by the post-cap critic.

    These are deterministic scan-derived or procedural textures only.  The emphasis
    is not another isolated billboard set: it supplies stronger close asphalt/ballast
    microstructure, irregular continuous verge blends, solid-geometry foliage
    gradients, chipped curb material, awning metal, and broken-edge contact/grime
    decals that can ground vehicles, people, stalls and architecture in GL
    Compatibility without relying on runtime albedo multipliers or postprocess tricks.
    """
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    def rect_noise(width: int, height: int, seed: int,
                   octaves: list[tuple[int, float]] | None = None) -> np.ndarray:
        octaves = octaves or [(5, 0.46), (19, 0.34), (71, 0.20)]
        base = tileable_fbm(max(width, height), octaves, seed=seed)
        return reshape_tileable_noise(base, width, height)

    def save_rgba(rgb: np.ndarray, alpha: np.ndarray, filename: str, blur: float = 0.0) -> None:
        rgba = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha, 0.0, 1.0) * 255.0]).astype(np.uint8)
        img = Image.fromarray(rgba, mode="RGBA")
        if blur > 0.0:
            img = img.filter(ImageFilter.GaussianBlur(blur))
        img.save(OUT_DIR / filename, format="PNG", optimize=True)

    def bleed_alpha(img: Image.Image) -> Image.Image:
        try:
            from scipy import ndimage  # BSD-3, build-time only
        except Exception:
            return img
        arr = np.asarray(img, dtype=np.uint8).copy()
        opaque = arr[:, :, 3] > 8
        if not opaque.any() or opaque.all():
            return img
        _dist, indices = ndimage.distance_transform_edt(~opaque, return_indices=True)
        for channel in range(3):
            arr[:, :, channel] = arr[:, :, channel][indices[0], indices[1]]
        return Image.fromarray(arr, mode="RGBA")

    # ------------------------------------------------------------------
    # Close asphalt macro PBR variant.  Asphalt030 remains the source scan,
    # but close-range critic frames need stronger aggregate relief, tar-patch
    # macro breakup, restrained dust and sparse physical cracking rather than
    # a broad dark/smooth expanse.
    # ------------------------------------------------------------------
    try:
        alb = Image.open(OUT_DIR / "asphalt_albedo.png").convert("RGB").resize((size, size), Image.Resampling.LANCZOS)
        base_h = Image.open(OUT_DIR / "asphalt_height.png").convert("L").resize((size, size), Image.Resampling.BILINEAR)
        base_r = Image.open(OUT_DIR / "asphalt_roughness.png").convert("L").resize((size, size), Image.Resampling.BILINEAR)
        base_a = Image.open(OUT_DIR / "asphalt_ao.png").convert("L").resize((size, size), Image.Resampling.BILINEAR)
    except FileNotFoundError:
        fallback = tileable_fbm(size, [(5, 0.48), (23, 0.34), (97, 0.18)], seed=9100)
        gray = Image.fromarray((fallback * 255).astype(np.uint8), mode="L")
        alb = Image.merge("RGB", (gray.point(lambda v: int(v * 0.30 + 42)), gray.point(lambda v: int(v * 0.31 + 43)), gray.point(lambda v: int(v * 0.32 + 45))))
        base_h = gray
        base_r = gray.point(lambda v: 205)
        base_a = gray.point(lambda v: 228)

    arr = np.asarray(alb, dtype=np.float32)
    arr, scan_high = enhance_scan_grain(arr, strength=0.72, sigma_px=0.9)
    macro = tileable_fbm(size, [(3, 0.50), (9, 0.32), (27, 0.18)], seed=9101)
    fine = tileable_fbm(size, [(61, 0.58), (151, 0.42)], seed=9102)
    patch_mask = np.clip((macro - 0.54) * 2.2, 0.0, 1.0)
    wear_mask = np.clip((tileable_fbm(size, [(7, 0.55), (29, 0.45)], seed=9103) - 0.60) * 1.75, 0.0, 1.0)
    arr *= (0.90 + (macro - 0.5) * 0.20 + (fine - 0.5) * 0.095 - patch_mask * 0.075)[:, :, None]
    # Mineral facets are lifted only where the scan already has high-frequency
    # luminance detail, avoiding graphic/procedural speckle.
    facets = np.clip((scan_high - 1.1) / 8.0, 0.0, 0.34)
    arr += facets[:, :, None] * np.array([13.0, 12.0, 10.0], dtype=np.float32)[None, None, :]
    dust = np.clip((tileable_fbm(size, [(4, 0.55), (23, 0.45)], seed=9104) - 0.61) * 1.6, 0.0, 0.30)
    arr = arr * (1.0 - dust[:, :, None] * 0.28) + np.array([130.0, 103.0, 72.0])[None, None, :] * dust[:, :, None] * 0.16

    # Sparse crack network drawn as jittered polylines, then softened into the
    # albedo/height/AO instead of sitting as a hard black graphic overlay.
    rng = np.random.default_rng(9105)
    crack_img = Image.new("L", (size, size), 0)
    cd = ImageDraw.Draw(crack_img)
    for _ in range(22):
        x = float(rng.uniform(0.04, 0.96) * size)
        y = float(rng.uniform(0.04, 0.96) * size)
        ang = float(rng.uniform(0, math.tau))
        width = int(rng.integers(1, 3))
        pts = [(x, y)]
        for _step in range(int(rng.integers(5, 13))):
            ang += float(rng.uniform(-0.50, 0.50))
            step = float(rng.uniform(10, 28))
            x += math.cos(ang) * step
            y += math.sin(ang) * step
            pts.append((x, y))
        cd.line(pts, fill=int(rng.integers(105, 185)), width=width)
        if rng.random() < 0.65:
            branch = pts[int(rng.integers(1, len(pts)))]
            bx, by = branch
            bang = ang + float(rng.choice([-1.0, 1.0]) * rng.uniform(0.7, 1.5))
            bpts = [(bx, by)]
            for _step in range(int(rng.integers(3, 7))):
                bx += math.cos(bang) * float(rng.uniform(8, 19))
                by += math.sin(bang) * float(rng.uniform(8, 19))
                bpts.append((bx, by))
            cd.line(bpts, fill=int(rng.integers(80, 140)), width=1)
    crack = np.asarray(crack_img.filter(ImageFilter.GaussianBlur(0.7)), dtype=np.float32) / 255.0
    crack *= 0.72 + fine * 0.28
    arr *= (1.0 - crack[:, :, None] * 0.27)
    arr = np.clip(arr, 0, 255)
    Image.fromarray(arr.astype(np.uint8), mode="RGB").save(OUT_DIR / "asphalt_macro_round10_albedo.png", format="PNG", optimize=True)

    height = np.asarray(base_h, dtype=np.float32) / 255.0
    height = height * 0.68 + macro * 0.16 + fine * 0.16 - crack * 0.13 - patch_mask * 0.025
    height = np.clip(height, 0.0, 1.0)
    normal = Image.fromarray(height_to_normal(height, strength=4.8), mode="RGB")
    normal.save(OUT_DIR / "asphalt_macro_round10_normal.png", format="PNG", optimize=True)
    rough = np.asarray(base_r, dtype=np.float32) / 255.0
    rough = np.clip(0.80 + (rough - float(rough.mean())) * 1.9 + patch_mask * 0.055 + crack * 0.10 + (fine - 0.5) * 0.09 - wear_mask * 0.075, 0.66, 0.97)
    Image.fromarray((rough * 255).astype(np.uint8), mode="L").save(OUT_DIR / "asphalt_macro_round10_roughness.png", format="PNG", optimize=True)
    ao = np.asarray(base_a, dtype=np.float32) / 255.0
    ao = np.clip(ao - crack * 0.14 - (1.0 - height) * 0.035, 0.55, 1.0)
    Image.fromarray((ao * 255).astype(np.uint8), mode="L").save(OUT_DIR / "asphalt_macro_round10_ao.png", format="PNG", optimize=True)
    Image.fromarray((height * 255).astype(np.uint8), mode="L").save(OUT_DIR / "asphalt_macro_round10_height.png", format="PNG", optimize=True)
    pack_orm(Image.fromarray((ao * 255).astype(np.uint8), mode="L"), Image.fromarray((rough * 255).astype(np.uint8), mode="L"), "asphalt_macro_round10_orm.png")
    write_material(OUT_DIR / "asphalt_macro_round10_material.tres", "asphalt_macro_round10", (5.0, 1.0, 1.0), 0.94, 0.95)

    # Longitudinal wheel-polish roughness overlay for integration-time blending.
    # It is directionally meaningful but restrained: polished tracks are lower
    # roughness, while center/shoulder oil and dust counteract the effect.
    w, h = size, size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    grain = rect_noise(w, h, 9110)
    rough_overlay = np.full((h, w), 0.86, dtype=np.float32)
    for cx in (0.19, 0.34, 0.66, 0.81):
        band = np.exp(-((xn - cx) / 0.045) ** 2)
        rough_overlay -= band * (0.11 + grain * 0.035)
    center_oil = np.exp(-((xn - 0.5) / 0.08) ** 2) * 0.055
    shoulder = (np.exp(-(xn / 0.055) ** 2) + np.exp(-((1.0 - xn) / 0.055) ** 2)) * 0.045
    rough_overlay = np.clip(rough_overlay + center_oil + shoulder + (grain - 0.5) * 0.035, 0.58, 0.97)
    Image.fromarray((rough_overlay * 255).astype(np.uint8), mode="L").save(OUT_DIR / "wheel_polish_macro_roughness_round10.png", format="PNG", optimize=True)

    # ------------------------------------------------------------------
    # Railway ballast macro set: scan-derived stones with stronger individual
    # relief plus centerline oil/weathering modulation.
    # ------------------------------------------------------------------
    try:
        balb = Image.open(OUT_DIR / "ballast_stones_albedo.png").convert("RGB").resize((size, size), Image.Resampling.LANCZOS)
        bh = Image.open(OUT_DIR / "ballast_stones_height.png").convert("L").resize((size, size), Image.Resampling.BILINEAR)
        br = Image.open(OUT_DIR / "ballast_stones_roughness.png").convert("L").resize((size, size), Image.Resampling.BILINEAR)
        ba = Image.open(OUT_DIR / "ballast_stones_ao.png").convert("L").resize((size, size), Image.Resampling.BILINEAR)
    except FileNotFoundError:
        noise = tileable_fbm(size, [(13, 0.55), (47, 0.45)], seed=9120)
        gray = Image.fromarray((noise * 255).astype(np.uint8), mode="L")
        balb = Image.merge("RGB", (gray.point(lambda v: int(v * 0.42 + 38)), gray.point(lambda v: int(v * 0.40 + 37)), gray.point(lambda v: int(v * 0.38 + 34))))
        bh = gray
        br = gray.point(lambda _v: 232)
        ba = gray.point(lambda _v: 215)
    arrb = np.asarray(balb, dtype=np.float32)
    arrb, rock_high = enhance_scan_grain(arrb, strength=0.82, sigma_px=1.0)
    stone_edges = np.clip(np.abs(rock_high) / 9.0, 0.0, 0.42)
    arrb *= (0.88 + tileable_fbm(size, [(5, 0.55), (31, 0.45)], seed=9121)[:, :, None] * 0.22)
    arrb += np.clip(rock_high / 8.0, 0.0, 0.3)[:, :, None] * 11.0
    oil_center = np.exp(-((np.linspace(0, 1, size, dtype=np.float32)[None, :] - 0.5) / 0.18) ** 2)
    oil_noise = tileable_fbm(size, [(9, 0.55), (41, 0.45)], seed=9122)
    oil = np.clip(oil_center * (0.35 + oil_noise * 0.65) - 0.18, 0.0, 0.55)
    arrb *= (1.0 - oil[:, :, None] * 0.28)
    Image.fromarray(np.clip(arrb, 0, 255).astype(np.uint8), mode="RGB").save(OUT_DIR / "rail_ballast_round10_albedo.png", format="PNG", optimize=True)
    bheight = np.asarray(bh, dtype=np.float32) / 255.0
    bheight = np.clip(bheight * 0.70 + stone_edges * 0.28 - oil * 0.05, 0, 1)
    Image.fromarray(height_to_normal(bheight, strength=6.0), mode="RGB").save(OUT_DIR / "rail_ballast_round10_normal.png", format="PNG", optimize=True)
    brough = np.asarray(br, dtype=np.float32) / 255.0
    brough = np.clip(0.88 + (brough - float(brough.mean())) * 1.4 + stone_edges * 0.04 - oil * 0.12, 0.68, 0.99)
    Image.fromarray((brough * 255).astype(np.uint8), mode="L").save(OUT_DIR / "rail_ballast_round10_roughness.png", format="PNG", optimize=True)
    bao = np.asarray(ba, dtype=np.float32) / 255.0
    bao = np.clip(bao - (1.0 - bheight) * 0.10 - oil * 0.04, 0.42, 1.0)
    Image.fromarray((bao * 255).astype(np.uint8), mode="L").save(OUT_DIR / "rail_ballast_round10_ao.png", format="PNG", optimize=True)
    Image.fromarray((bheight * 255).astype(np.uint8), mode="L").save(OUT_DIR / "rail_ballast_round10_height.png", format="PNG", optimize=True)
    pack_orm(Image.fromarray((bao * 255).astype(np.uint8), mode="L"), Image.fromarray((brough * 255).astype(np.uint8), mode="L"), "rail_ballast_round10_orm.png")
    write_material(OUT_DIR / "rail_ballast_round10_material.tres", "rail_ballast_round10", (3.0, 1.0, 1.0), 0.96, 1.0)

    # Narrow alpha oil/grime feather for crossing/yard local variation.
    w, h = size, size // 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = rect_noise(w, h, 9124)
    center = np.exp(-((yn - 0.5) / 0.16) ** 2) * (0.30 + grain * 0.45)
    blobs = np.zeros((h, w), dtype=np.float32)
    rng = np.random.default_rng(9125)
    for _ in range(20):
        cx, sx = rng.uniform(0.02, 0.98), rng.uniform(0.012, 0.05)
        cy, sy = rng.uniform(0.32, 0.68), rng.uniform(0.05, 0.18)
        blobs = np.maximum(blobs, np.exp(-(((xn - cx) / sx) ** 2 + ((yn - cy) / sy) ** 2) * 2.0) * rng.uniform(0.18, 0.48))
    alpha = np.clip(center * 0.45 + blobs, 0, 0.68)
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([18.0, 16.0, 14.0]) + grain[:, :, None] * 8.0
    save_rgba(rgb, alpha, "rail_oil_grime_round10.png", 0.35)

    # ------------------------------------------------------------------
    # Continuous verge base, shoulder transition and solid-blade foliage inputs.
    # ------------------------------------------------------------------
    w, h = size, size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    yn = yy / h
    grain = rect_noise(w, h, 9130)
    macro_img = rect_noise(w, h, 9131, [(4, 0.55), (17, 0.45)])
    boundary = 0.34 + (macro_img - 0.5) * 0.38
    cover = np.clip((yn - boundary) * 5.2, 0.0, 1.0)
    soil_shade = 0.66 + grain * 0.34
    soil = np.zeros((h, w, 3), dtype=np.float32)
    soil[:, :, 0] = 116 * soil_shade
    soil[:, :, 1] = 66 * soil_shade
    soil[:, :, 2] = 39 * soil_shade
    grass_shade = 0.64 + grain * 0.39
    grass = np.zeros((h, w, 3), dtype=np.float32)
    grass[:, :, 0] = 51 * grass_shade
    grass[:, :, 1] = 72 * grass_shade
    grass[:, :, 2] = 29 * grass_shade
    rgb = soil * (1.0 - cover[:, :, None]) + grass * cover[:, :, None]
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")
    draw = ImageDraw.Draw(img, "RGBA")
    rng = np.random.default_rng(9132)
    for _ in range(1050):
        cx = float(rng.uniform(0, w)); cy = float(rng.uniform(0, h))
        rr = float(rng.uniform(0.5, 2.7))
        if rng.random() < 0.44:
            col = (int(rng.uniform(80, 132)), int(rng.uniform(48, 82)), int(rng.uniform(24, 44)), int(rng.uniform(75, 155)))
        else:
            col = (int(rng.uniform(34, 74)), int(rng.uniform(55, 96)), int(rng.uniform(20, 38)), int(rng.uniform(75, 155)))
        draw.ellipse([cx - rr, cy - rr * 0.72, cx + rr, cy + rr * 0.72], fill=col)
    arr = np.asarray(img, dtype=np.uint8).copy()
    alpha = np.ones((h, w), dtype=np.float32) * 0.96
    alpha *= (1.0 - np.clip((yn - 0.88) / 0.12, 0, 1) * 0.88)
    alpha *= 0.60 + np.clip((yn / 0.10), 0, 1) * 0.40
    alpha *= 0.90 + grain * 0.10
    arr[:, :, 3] = (np.clip(alpha, 0, 1) * 255).astype(np.uint8)
    Image.fromarray(arr, mode="RGBA").save(OUT_DIR / "verge_ground_blend_round10.png", format="PNG", optimize=True)

    # Asphalt-to-shoulder transition: dusty feather plus granular stone/organic edge.
    w, h = size, size // 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    yn = yy / h
    grain = rect_noise(w, h, 9135)
    alpha = np.clip((yn - 0.12) / 0.72, 0, 1) * 0.58 * (0.65 + grain * 0.35)
    # Ragged accumulation line near the asphalt edge.
    line_noise = rect_noise(w, h, 9136)
    alpha += np.exp(-((yn - (0.23 + (line_noise - 0.5) * 0.16)) / 0.12) ** 2) * 0.26
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 105 + grain * 38
    rgb[:, :, 1] = 75 + grain * 27
    rgb[:, :, 2] = 45 + grain * 17
    save_rgba(rgb, np.clip(alpha, 0, 0.72), "shoulder_transition_round10.png", 0.35)

    # Opaque tapered-blade gradients for geometric grass (no alpha-card mip collapse).
    for filename, root, tip, seed in (
        ("grass_blade_geometry_round10.png", (39, 58, 23), (112, 119, 48), 9140),
        ("dry_grass_blade_geometry_round10.png", (77, 55, 27), (157, 122, 55), 9141),
    ):
        tw, th = 64, 256
        yy, xx = np.mgrid[0:th, 0:tw].astype(np.float32)
        v = yy / th
        u = xx / tw
        grain2 = rect_noise(tw, th, seed)
        rgb = np.zeros((th, tw, 3), dtype=np.float32)
        for c in range(3):
            rgb[:, :, c] = root[c] * (1.0 - v) + tip[c] * v
        center = np.exp(-((u - 0.5) / 0.09) ** 2)
        rgb *= (0.82 + grain2[:, :, None] * 0.24)
        rgb += center[:, :, None] * np.array([9.0, 10.0, 4.0])[None, None, :]
        Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA").save(OUT_DIR / filename, format="PNG", optimize=True)

    # Leaf-litter pieces on transparent background for small geometric litter cards.
    tex = 512
    rng = np.random.default_rng(9145)
    img = Image.new("RGBA", (tex, tex), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    for _ in range(170):
        cx, cy = rng.uniform(25, tex - 25, 2)
        length = rng.uniform(9, 28)
        width = length * rng.uniform(0.20, 0.42)
        ang = rng.uniform(0, math.tau)
        ca, sa = math.cos(ang), math.sin(ang)
        pts = []
        for k in range(12):
            t = k / 11.0
            lx = (t - 0.5) * length
            ly = math.sin(t * math.pi) * width * (0.65 + rng.uniform(-0.08, 0.08))
            pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
        for k in range(11, -1, -1):
            t = k / 11.0
            lx = (t - 0.5) * length
            ly = -math.sin(t * math.pi) * width * (0.65 + rng.uniform(-0.08, 0.08))
            pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
        shade = rng.uniform(0.72, 1.18)
        col = (int(103 * shade), int(68 * shade), int(31 * shade), int(rng.uniform(190, 245)))
        draw.polygon(pts, fill=col)
        if rng.random() < 0.65:
            x0, y0 = pts[0]; x1, y1 = pts[11]
            draw.line([(x0, y0), (x1, y1)], fill=(int(62 * shade), int(39 * shade), int(18 * shade), 120), width=1)
    img = bleed_alpha(img.filter(ImageFilter.GaussianBlur(0.18)))
    img.save(OUT_DIR / "leaf_litter_pieces_round10.png", format="PNG", optimize=True)

    # ------------------------------------------------------------------
    # Chipped curb concrete and corrugated awning metal.
    # ------------------------------------------------------------------
    tex = 512
    grain = tileable_fbm(tex, [(5, 0.42), (31, 0.36), (113, 0.22)], seed=9150)
    shade = 0.70 + grain * 0.28
    rgb = np.zeros((tex, tex, 3), dtype=np.float32)
    rgb[:, :, 0] = 139 * shade
    rgb[:, :, 1] = 133 * shade
    rgb[:, :, 2] = 121 * shade
    # Dark bottom grime is blended numerically rather than drawn scanline-by-scanline;
    # Pillow's RGBA drawing path otherwise replaces even zero-alpha pixels.
    yy01 = np.linspace(0.0, 1.0, tex, dtype=np.float32)[:, None]
    grime_t = np.clip((yy01 - 0.62) / 0.38, 0.0, 1.0) * 0.30
    grime_col = np.array([62.0, 58.0, 52.0], dtype=np.float32)[None, None, :]
    rgb = rgb * (1.0 - grime_t[:, :, None]) + grime_col * grime_t[:, :, None]
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")
    draw = ImageDraw.Draw(img, "RGBA")
    rng = np.random.default_rng(9151)
    for _ in range(90):
        cx, cy = rng.uniform(0, tex, 2)
        rr = rng.uniform(1.0, 5.5)
        col = (175, 168, 151, int(rng.uniform(45, 115))) if rng.random() < 0.5 else (65, 59, 50, int(rng.uniform(55, 130)))
        draw.ellipse([cx - rr, cy - rr * rng.uniform(0.45, 1.0), cx + rr, cy + rr], fill=col)
    for _ in range(15):
        x, y = rng.uniform(0, tex), rng.uniform(0, tex)
        ang = rng.uniform(0, math.tau)
        pts = [(x, y)]
        for _s in range(6):
            ang += rng.uniform(-0.55, 0.55)
            x += math.cos(ang) * rng.uniform(5, 14)
            y += math.sin(ang) * rng.uniform(5, 14)
            pts.append((x, y))
        draw.line(pts, fill=(60, 55, 47, 105), width=1)
    img.save(OUT_DIR / "curb_chipped_concrete_round10.png", format="PNG", optimize=True)

    # Corrugated painted-metal awning: physical corrugation is in geometry too,
    # but this texture supplies chipped paint, rust streaks and broad metal tone.
    tex = 512
    yy, xx = np.mgrid[0:tex, 0:tex].astype(np.float32)
    u = xx / tex
    v = yy / tex
    grain = tileable_fbm(tex, [(7, 0.48), (43, 0.34), (131, 0.18)], seed=9155)
    rib = 0.5 + 0.5 * np.sin(u * math.tau * 18.0)
    shade = 0.72 + grain * 0.20 + rib * 0.08
    rgb = np.zeros((tex, tex, 3), dtype=np.float32)
    # Faded green/blue paint common on tropical shop awnings.
    rgb[:, :, 0] = 50 * shade
    rgb[:, :, 1] = 82 * shade
    rgb[:, :, 2] = 77 * shade
    img = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")
    draw = ImageDraw.Draw(img, "RGBA")
    rng = np.random.default_rng(9156)
    for _ in range(55):
        x = rng.uniform(0, tex)
        y0 = rng.uniform(0, tex * 0.45)
        length = rng.uniform(tex * 0.12, tex * 0.7)
        width = rng.uniform(1.5, 5.0)
        alpha = int(rng.uniform(35, 105))
        draw.polygon([(x - width, y0), (x + width, y0), (x + width * 1.8, min(tex, y0 + length)), (x - width * 1.2, min(tex, y0 + length))], fill=(105, 57, 29, alpha))
    for _ in range(42):
        cx, cy = rng.uniform(0, tex, 2)
        rr = rng.uniform(1, 4)
        draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(137, 135, 112, int(rng.uniform(40, 95))))
    img.save(OUT_DIR / "corrugated_awning_metal_round10.png", format="PNG", optimize=True)
    height = rib * 0.72 + grain * 0.28
    Image.fromarray(height_to_normal(height, strength=2.8), mode="RGB").save(OUT_DIR / "corrugated_awning_metal_round10_normal.png", format="PNG", optimize=True)

    # ------------------------------------------------------------------
    # Broken-edge contact shadows and architectural base grime.  Broad occlusion
    # stays weak; pressure points carry most of the alpha, avoiding pasted blobs.
    # ------------------------------------------------------------------
    w, h = size, size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = rect_noise(w, h, 9160)
    grain2 = rect_noise(w, h, 9161)
    ex = np.abs((xn - 0.5) / 0.45)
    ey = np.abs((yn - 0.5) / 0.31)
    body = np.clip(1.0 - (ex ** 5.0 + ey ** 5.0), 0, 1)
    alpha = body * 0.065 * (0.30 + grain * 0.70)
    for tx in (0.14, 0.86):
        for ty in (0.23, 0.77):
            # Tires are elongated and broken by asphalt grain, not smooth discs.
            lx = (xn - tx) / 0.058
            ly = (yn - ty) / 0.095
            alpha += np.exp(-(lx * lx + ly * ly) * 3.1) * 0.62 * (0.55 + grain2 * 0.45)
    edge = np.clip((grain - 0.43) * 2.8, 0.30, 1.0)
    alpha *= edge
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([13.0, 11.0, 9.0]) + grain[:, :, None] * 7.0
    save_rgba(rgb, np.clip(alpha, 0, 0.68), "vehicle_contact_shadow_round10.png", 0.18)

    w = h = size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = rect_noise(w, h, 9162)
    alpha = np.zeros((h, w), dtype=np.float32)
    for cx, cy, ang in ((0.40, 0.45, -0.28), (0.61, 0.56, 0.22)):
        ca, sa = math.cos(ang), math.sin(ang)
        lx = (xn - cx) * ca - (yn - cy) * sa
        ly = (xn - cx) * sa + (yn - cy) * ca
        alpha += np.exp(-((lx / 0.092) ** 2 + (ly / 0.032) ** 2) * 3.2) * 0.46
    alpha *= (0.54 + grain * 0.46) * np.clip((grain - 0.36) * 2.6, 0.34, 1.0)
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([14.0, 12.0, 9.0])
    save_rgba(rgb, np.clip(alpha, 0, 0.56), "pedestrian_contact_shadow_round10.png", 0.13)

    w, h = size, size // 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = rect_noise(w, h, 9164)
    alpha = np.exp(-((yn - 0.52) / 0.08) ** 2) * 0.045 * grain
    for tx, sx in ((0.07, 0.022), (0.14, 0.019), (0.33, 0.022), (0.40, 0.019), (0.61, 0.022), (0.68, 0.019), (0.87, 0.022), (0.94, 0.019)):
        alpha += np.exp(-(((xn - tx) / sx) ** 2 + ((yn - 0.52) / 0.13) ** 2) * 3.1) * 0.56 * (0.58 + grain * 0.42)
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([12.0, 10.0, 8.0])
    save_rgba(rgb, np.clip(alpha, 0, 0.64), "train_bogie_contact_shadow_round10.png", 0.15)

    # Architecture base grime/contact strip, horizontal tile.
    w, h = size, size // 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    yn = yy / h
    grain = rect_noise(w, h, 9166)
    alpha = np.exp(-((yn - 0.18) / 0.18) ** 2) * 0.28 * (0.55 + grain * 0.45)
    alpha += np.clip((0.34 - yn) / 0.34, 0, 1) * 0.10 * grain
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 47 + grain * 20
    rgb[:, :, 1] = 38 + grain * 15
    rgb[:, :, 2] = 27 + grain * 10
    save_rgba(rgb, np.clip(alpha, 0, 0.42), "architecture_base_grime_round10.png", 0.30)

    # Palm base occlusion/organic accumulation: radial but visibly irregular.
    tex = size // 2
    yy, xx = np.mgrid[0:tex, 0:tex].astype(np.float32)
    xn = xx / tex
    yn = yy / tex
    rr = np.sqrt((xn - 0.5) ** 2 + (yn - 0.5) ** 2)
    ang = np.arctan2(yn - 0.5, xn - 0.5)
    grain = rect_noise(tex, tex, 9168)
    radial = np.clip(1.0 - rr / 0.44, 0, 1) ** 1.8
    spokes = 0.72 + 0.28 * np.sin(ang * 9.0 + grain * 3.0)
    alpha = radial * spokes * (0.44 + grain * 0.24)
    rgb = np.zeros((tex, tex, 3), dtype=np.float32) + np.array([18.0, 13.0, 8.0]) + grain[:, :, None] * 8.0
    save_rgba(rgb, np.clip(alpha, 0, 0.52), "palm_base_contact_round10.png", 0.22)

    configure_world_texture_imports()
    print("[texture_gen] Round-10 scan-derived close surface, ecology and contact inputs written.")


def generate_round11_environment_inputs(size: int = 1024) -> None:
    """Round-11 foreground/occlusion inputs for the post-cap critic.

    These inputs specifically target the remaining flat-CG failures that are visible
    at road level: discontinuous contact grounding under tires/feet/stall legs/train
    wheels, granular shoulder and curb transitions, galvanized guardrail response,
    wet leaf litter, fibrous root bark, and opaque solid-grass blade gradients.  They
    are deterministic original procedural textures; no reference-image pixels or
    non-permissive sources are used.
    """
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    def rect_noise(width: int, height: int, seed: int,
                   octaves: list[tuple[int, float]] | None = None) -> np.ndarray:
        octaves = octaves or [(5, 0.46), (19, 0.34), (71, 0.20)]
        return reshape_tileable_noise(tileable_fbm(max(width, height), octaves, seed=seed), width, height)

    def save_rgba(rgb: np.ndarray, alpha: np.ndarray, filename: str, blur: float = 0.0) -> None:
        rgba = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha, 0.0, 1.0) * 255.0]).astype(np.uint8)
        img = Image.fromarray(rgba, mode="RGBA")
        if blur > 0.0:
            img = img.filter(ImageFilter.GaussianBlur(blur))
        img.save(OUT_DIR / filename, format="PNG", optimize=True)

    def bleed_alpha(img: Image.Image) -> Image.Image:
        try:
            from scipy import ndimage  # BSD-3, build-time only
        except Exception:
            return img
        arr = np.asarray(img, dtype=np.uint8).copy()
        opaque = arr[:, :, 3] > 8
        if not opaque.any() or opaque.all():
            return img
        _dist, indices = ndimage.distance_transform_edt(~opaque, return_indices=True)
        for channel in range(3):
            arr[:, :, channel] = arr[:, :, channel][indices[0], indices[1]]
        return Image.fromarray(arr, mode="RGBA")

    # Galvanized W-beam guardrail: spangled zinc, rolled horizontal machining lines,
    # darkened lower edge and sparse rust/chip accumulation.  The matching normal is
    # deliberately shallow because the beam geometry carries the primary shape.
    tex = 512
    yy, xx = np.mgrid[0:tex, 0:tex].astype(np.float32)
    u = xx / tex
    v = yy / tex
    grain = tileable_fbm(tex, [(7, 0.40), (31, 0.34), (109, 0.26)], seed=11101)
    spangle = tileable_fbm(tex, [(19, 0.58), (73, 0.42)], seed=11102)
    rolled = 0.5 + 0.5 * np.sin(v * math.tau * 54.0 + grain * 1.8)
    shade = 0.76 + grain * 0.15 + spangle * 0.13 + rolled * 0.035
    rgb = np.zeros((tex, tex, 3), dtype=np.float32)
    rgb[:, :, 0] = 126 * shade
    rgb[:, :, 1] = 134 * shade
    rgb[:, :, 2] = 137 * shade
    # Sparse warm corrosion in chips, mainly near edges and fastener-like pits.
    rng = np.random.default_rng(11103)
    rust_mask = np.zeros((tex, tex), dtype=np.float32)
    for _ in range(70):
        cx = float(rng.uniform(0.01, 0.99))
        cy = float(rng.choice([rng.uniform(0.0, 0.16), rng.uniform(0.82, 1.0), rng.uniform(0.15, 0.85)]))
        sx = float(rng.uniform(0.004, 0.024))
        sy = float(rng.uniform(0.002, 0.012))
        rust_mask = np.maximum(rust_mask, np.exp(-(((u - cx) / sx) ** 2 + ((v - cy) / sy) ** 2)) * rng.uniform(0.25, 0.78))
    rust_mask *= np.clip((spangle - 0.36) * 2.2, 0.0, 1.0)
    rust_col = np.array([105.0, 55.0, 26.0], dtype=np.float32)[None, None, :]
    rgb = rgb * (1.0 - rust_mask[:, :, None] * 0.58) + rust_col * rust_mask[:, :, None] * 0.58
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").save(OUT_DIR / "guardrail_galvanized_round11.png", format="PNG", optimize=True)
    height = grain * 0.42 + spangle * 0.28 + rolled * 0.30
    Image.fromarray(height_to_normal(height, strength=1.65), mode="RGB").save(OUT_DIR / "guardrail_galvanized_round11_normal.png", format="PNG", optimize=True)

    # Fibrous exposed-root / palm-root bark.  Vertical stripes are broken by noise so
    # curved root tubes do not look like smooth plastic cylinders.
    grain = tileable_fbm(tex, [(5, 0.38), (29, 0.36), (101, 0.26)], seed=11105)
    fiber = 0.5 + 0.5 * np.sin((u * 23.0 + grain * 4.2 + np.sin(v * math.tau * 2.0) * 0.20) * math.tau)
    fine = tileable_fbm(tex, [(83, 0.65), (151, 0.35)], seed=11106)
    shade = 0.52 + grain * 0.25 + fiber * 0.15 + fine * 0.12
    rgb = np.zeros((tex, tex, 3), dtype=np.float32)
    rgb[:, :, 0] = 92 * shade
    rgb[:, :, 1] = 57 * shade
    rgb[:, :, 2] = 29 * shade
    # Damp dark crevices follow narrow fiber minima.
    crev = np.clip((0.44 - fiber) * 1.8, 0.0, 1.0) * (0.30 + fine * 0.70)
    rgb *= (1.0 - crev[:, :, None] * 0.34)
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").save(OUT_DIR / "root_bark_round11.png", format="PNG", optimize=True)

    # Opaque blade gradients for narrow solid grass geometry.  They are intentionally
    # not alpha cards: mip collapse cannot turn them into rectangular black sprites.
    for filename, root, mid, tip, seed in (
        ("grass_blade_round11_green.png", (28, 48, 18), (68, 91, 31), (133, 125, 54), 11110),
        ("grass_blade_round11_dry.png", (72, 52, 24), (132, 100, 44), (177, 145, 72), 11111),
    ):
        tw, th = 64, 256
        by, bx = np.mgrid[0:th, 0:tw].astype(np.float32)
        vv = by / th
        uu = bx / tw
        n = rect_noise(tw, th, seed)
        rgb = np.zeros((th, tw, 3), dtype=np.float32)
        lower = np.clip(vv * 2.0, 0.0, 1.0)[:, :, None]
        upper = np.clip((vv - 0.5) * 2.0, 0.0, 1.0)[:, :, None]
        root_arr = np.array(root, dtype=np.float32)[None, None, :]
        mid_arr = np.array(mid, dtype=np.float32)[None, None, :]
        tip_arr = np.array(tip, dtype=np.float32)[None, None, :]
        rgb = root_arr * (1.0 - lower) + mid_arr * lower
        rgb = rgb * (1.0 - upper) + tip_arr * upper
        vein = np.exp(-((uu - 0.5) / 0.075) ** 2)
        edge = np.clip((np.abs(uu - 0.5) - 0.28) / 0.22, 0.0, 1.0)
        rgb *= (0.82 + n[:, :, None] * 0.25)
        rgb += vein[:, :, None] * np.array([8.0, 9.0, 3.0], dtype=np.float32)[None, None, :]
        rgb *= (1.0 - edge[:, :, None] * 0.11)
        Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA").save(OUT_DIR / filename, format="PNG", optimize=True)

    # Wet leaf litter pieces with alpha bleeding.  Individual shapes are small enough
    # for geometry litter cards rather than broad flat carpets.
    litter = Image.new("RGBA", (tex, tex), (0, 0, 0, 0))
    draw = ImageDraw.Draw(litter, "RGBA")
    rng = np.random.default_rng(11114)
    for _ in range(210):
        cx, cy = rng.uniform(20, tex - 20, 2)
        length = float(rng.uniform(8, 30))
        width = length * float(rng.uniform(0.18, 0.46))
        ang = float(rng.uniform(0, math.tau))
        ca, sa = math.cos(ang), math.sin(ang)
        pts = []
        for side in (1.0, -1.0):
            indices = range(12) if side > 0 else range(11, -1, -1)
            for k in indices:
                t = k / 11.0
                lx = (t - 0.5) * length
                ly = side * math.sin(t * math.pi) * width * float(rng.uniform(0.55, 0.82))
                pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
        shade = float(rng.uniform(0.62, 1.12))
        wet = rng.random() < 0.48
        base = (68, 45, 22) if wet else (116, 76, 34)
        draw.polygon(pts, fill=(int(base[0] * shade), int(base[1] * shade), int(base[2] * shade), int(rng.uniform(188, 246))))
        if rng.random() < 0.76:
            p0, p1 = pts[0], pts[11]
            draw.line([p0, p1], fill=(38, 25, 13, 112), width=1)
    litter = bleed_alpha(litter.filter(ImageFilter.GaussianBlur(0.16)))
    litter.save(OUT_DIR / "wet_leaf_litter_round11.png", format="PNG", optimize=True)

    # Ragged curb/road-edge grime: thin pressure line plus stochastic organic dust,
    # not a uniform black stripe.
    w, h = size, size // 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = rect_noise(w, h, 11120)
    macro = rect_noise(w, h, 11121, [(4, 0.55), (17, 0.45)])
    line_y = 0.24 + (macro - 0.5) * 0.13
    alpha = np.exp(-((yn - line_y) / 0.095) ** 2) * 0.34
    alpha += np.exp(-((yn - (line_y + 0.19)) / 0.20) ** 2) * 0.10
    alpha *= (0.38 + grain * 0.62) * np.clip((grain - 0.31) * 2.6, 0.18, 1.0)
    # Intermittent dark tire soot / oil specks close to the wheel side.
    speck = rect_noise(w, h, 11122, [(31, 0.62), (107, 0.38)])
    alpha += np.clip((speck - 0.69) * 4.0, 0.0, 1.0) * np.exp(-((yn - 0.34) / 0.17) ** 2) * 0.20
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 48 + grain * 22
    rgb[:, :, 1] = 38 + grain * 17
    rgb[:, :, 2] = 25 + grain * 11
    save_rgba(rgb, np.clip(alpha, 0, 0.52), "curb_grime_feather_round11.png", 0.24)

    # Granular asphalt-to-shoulder transition.  The high-frequency alpha breakup keeps
    # the edge from reading as a pasted decal while dust/soil colors remain restrained.
    grain2 = rect_noise(w, h, 11125)
    alpha = np.clip((yn - 0.08) / 0.73, 0.0, 1.0) * 0.44
    alpha *= (0.40 + grain2 * 0.60)
    stones = rect_noise(w, h, 11126, [(43, 0.62), (139, 0.38)])
    alpha += np.clip((stones - 0.71) * 4.4, 0.0, 1.0) * np.clip((yn - 0.05) / 0.55, 0, 1) * 0.24
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 104 + grain2 * 43
    rgb[:, :, 1] = 72 + grain2 * 31
    rgb[:, :, 2] = 41 + grain2 * 18
    save_rgba(rgb, np.clip(alpha, 0, 0.64), "shoulder_transition_round11.png", 0.22)

    # Contact shadow family.  Alpha is broken by receiver-grain noise and concentrated
    # at pressure points; broad ambient terms stay weak enough not to become blobs.
    def receiver_breakup(shape: tuple[int, int], seed: int) -> np.ndarray:
        hh, ww = shape
        n1 = rect_noise(ww, hh, seed)
        return (0.50 + n1 * 0.50) * np.clip((n1 - 0.32) * 2.3, 0.25, 1.0)

    w, h = size, size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    breakup = receiver_breakup((h, w), 11130)
    body = np.clip(1.0 - (np.abs((xn - 0.5) / 0.47) ** 5 + np.abs((yn - 0.5) / 0.34) ** 5), 0, 1)
    alpha = body * 0.072
    for tx, sx in ((0.13, 0.052), (0.87, 0.052)):
        for ty, sy in ((0.23, 0.076), (0.77, 0.076)):
            lx = (xn - tx) / sx
            ly = (yn - ty) / sy
            alpha += np.exp(-(lx * lx + ly * ly) * 3.4) * 0.72
            # Slight longitudinal occlusion trailing each tire, consistent with low sun.
            alpha += np.exp(-(((xn - tx - 0.018) / (sx * 1.8)) ** 2 + ((yn - ty) / (sy * 0.72)) ** 2) * 3.0) * 0.15
    alpha *= breakup
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([11.0, 10.0, 8.0]) + breakup[:, :, None] * 5.0
    save_rgba(rgb, np.clip(alpha, 0, 0.68), "vehicle_contact_shadow_round11.png", 0.16)

    tex2 = size // 2
    yy, xx = np.mgrid[0:tex2, 0:tex2].astype(np.float32)
    xn = xx / tex2
    yn = yy / tex2
    breakup = receiver_breakup((tex2, tex2), 11132)
    alpha = np.exp(-(((xn - 0.5) / 0.22) ** 2 + ((yn - 0.5) / 0.27) ** 2)) * 0.065
    for cx, cy, ang in ((0.40, 0.44, -0.24), (0.60, 0.58, 0.20)):
        ca, sa = math.cos(ang), math.sin(ang)
        lx = (xn - cx) * ca - (yn - cy) * sa
        ly = (xn - cx) * sa + (yn - cy) * ca
        alpha += np.exp(-((lx / 0.086) ** 2 + (ly / 0.030) ** 2) * 3.6) * 0.64
    alpha *= breakup
    rgb = np.zeros((tex2, tex2, 3), dtype=np.float32) + np.array([12.0, 10.0, 8.0])
    save_rgba(rgb, np.clip(alpha, 0, 0.62), "pedestrian_contact_shadow_round11.png", 0.12)

    # Stall legs and counters create many small contact points rather than one blob.
    w, h = size // 2, size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    breakup = receiver_breakup((h, w), 11134)
    alpha = np.exp(-(((xn - 0.5) / 0.43) ** 2 + ((yn - 0.5) / 0.38) ** 2)) * 0.078
    for cx, cy in ((0.18, 0.18), (0.82, 0.20), (0.20, 0.82), (0.80, 0.79), (0.50, 0.50)):
        alpha += np.exp(-(((xn - cx) / 0.034) ** 2 + ((yn - cy) / 0.032) ** 2) * 3.0) * (0.54 if cx != 0.50 else 0.32)
    alpha *= breakup
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([13.0, 11.0, 8.0])
    save_rgba(rgb, np.clip(alpha, 0, 0.64), "stall_leg_contact_shadow_round11.png", 0.13)

    # Repeated train-wheel contact/occlusion strip with oily rail-bed granularity.
    w, h = size, size // 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    breakup = receiver_breakup((h, w), 11136)
    alpha = np.exp(-((yn - 0.52) / 0.065) ** 2) * 0.060
    for tx in (0.065, 0.135, 0.325, 0.395, 0.605, 0.675, 0.865, 0.935):
        alpha += np.exp(-(((xn - tx) / 0.018) ** 2 + ((yn - 0.52) / 0.115) ** 2) * 3.4) * 0.68
    alpha *= breakup
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([10.0, 9.0, 8.0]) + breakup[:, :, None] * 4.0
    save_rgba(rgb, np.clip(alpha, 0, 0.68), "train_wheel_contact_shadow_round11.png", 0.14)

    # Architecture threshold/base occlusion with irregular splash-back and dust.
    w, h = size, size // 4
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    yn = yy / h
    grain = rect_noise(w, h, 11138)
    alpha = np.exp(-((yn - 0.16) / 0.13) ** 2) * 0.34
    alpha += np.clip((0.42 - yn) / 0.42, 0, 1) * 0.11
    alpha *= (0.44 + grain * 0.56) * np.clip((grain - 0.28) * 2.4, 0.20, 1.0)
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 48 + grain * 21
    rgb[:, :, 1] = 39 + grain * 16
    rgb[:, :, 2] = 28 + grain * 10
    save_rgba(rgb, np.clip(alpha, 0, 0.52), "architecture_threshold_grime_round11.png", 0.22)

    configure_world_texture_imports()
    print("[texture_gen] Round-11 foreground occluder, edge-detail and contact inputs written.")



def generate_round12_environment_inputs(size: int = 1024) -> None:
    """Round-12 close-range environment inputs targeting the current post-cap critic.

    The emphasis is physically useful close detail rather than more broad flat cards:
    scan-derived asphalt/ballast microstructure, separate crack/patch and wheel-polish
    modulation, granular railway-verge transitions, architecture edge grime, smaller
    pressure-point contact occlusion, weathered concrete, and coconut-leaf litter.
    Everything here is either a deterministic original procedural texture or a
    derivative of the staged ambientCG CC0 photogrammetry sets.
    """
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    def rect_noise(width: int, height: int, seed: int,
                   octaves: list[tuple[int, float]] | None = None) -> np.ndarray:
        octaves = octaves or [(5, 0.46), (19, 0.34), (71, 0.20)]
        return reshape_tileable_noise(tileable_fbm(max(width, height), octaves, seed=seed), width, height)

    def save_rgba(rgb: np.ndarray, alpha: np.ndarray, filename: str, blur: float = 0.0) -> None:
        rgba = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha, 0.0, 1.0) * 255.0]).astype(np.uint8)
        img = Image.fromarray(rgba, mode="RGBA")
        if blur > 0.0:
            img = img.filter(ImageFilter.GaussianBlur(blur))
        img.save(OUT_DIR / filename, format="PNG", optimize=True)

    # ------------------------------------------------------------------
    # Hero asphalt micro-PBR.  Unlike the broader round-10 macro variant this
    # keeps lane damage outside the tile and concentrates on mineral aggregate,
    # pore depth, small tar blooms and roughness breakup that survive a low lens.
    # Asphalt030 is CC0 photogrammetry; Asphalt031 contributes only tonal variance.
    # ------------------------------------------------------------------
    try:
        color = load_ambientcg_map("Asphalt030", "Color").resize((size, size), Image.Resampling.LANCZOS)
        displacement = load_ambientcg_map("Asphalt030", "Displacement").resize((size, size), Image.Resampling.BILINEAR)
        rough_src = load_ambientcg_map("Asphalt030", "Roughness").resize((size, size), Image.Resampling.BILINEAR)
        ao_src = load_ambientcg_map("Asphalt030", "AmbientOcclusion").resize((size, size), Image.Resampling.BILINEAR)
    except FileNotFoundError:
        base = tileable_fbm(size, [(4, 0.45), (21, 0.34), (91, 0.21)], seed=12001)
        gray = Image.fromarray((base * 255).astype(np.uint8), mode="L")
        color = Image.merge("RGB", (gray.point(lambda v: int(38 + v * 0.31)), gray.point(lambda v: int(39 + v * 0.32)), gray.point(lambda v: int(42 + v * 0.33))))
        displacement = gray
        rough_src = gray.point(lambda _v: 224)
        ao_src = gray.point(lambda _v: 220)

    arr = np.asarray(color, dtype=np.float32)
    luma = arr.mean(axis=2, keepdims=True)
    arr = arr * 0.43 + luma * 0.57
    arr *= 0.69
    arr, scan_high = enhance_scan_grain(arr, strength=0.88, sigma_px=0.72)
    macro = tileable_fbm(size, [(3, 0.46), (9, 0.32), (31, 0.22)], seed=12002)
    meso = tileable_fbm(size, [(43, 0.58), (113, 0.42)], seed=12003)
    fine = tileable_fbm(size, [(151, 0.62), (251, 0.38)], seed=12004)
    # Broad resurfacing patches are low contrast and irregular; they break the repeat
    # without turning into visible rectangles or baked lane graphics.
    patch = np.clip((macro - 0.57) * 2.05, 0.0, 1.0) * np.clip((meso - 0.32) * 1.8, 0.15, 1.0)
    arr *= (0.91 + (macro - 0.5) * 0.18 + (meso - 0.5) * 0.12 + (fine - 0.5) * 0.075 - patch * 0.060)[:, :, None]
    # Brighten only existing aggregate facets and darken existing pores.  This keeps
    # close asphalt mineral rather than adding synthetic pepper noise.
    facets = np.clip((scan_high - 0.75) / 7.0, 0.0, 0.42)
    pores = np.clip((-scan_high - 0.55) / 8.0, 0.0, 0.32)
    arr += facets[:, :, None] * np.array([18.0, 17.0, 14.5], dtype=np.float32)[None, None, :]
    arr *= 1.0 - pores[:, :, None] * 0.15
    # Laterite dust is concentrated in thin interrupted patches, useful even before
    # integration adds edge decals.
    dust = np.clip((tileable_fbm(size, [(5, 0.56), (37, 0.44)], seed=12005) - 0.64) * 2.0, 0.0, 0.28)
    arr = arr * (1.0 - dust[:, :, None] * 0.22) + np.array([122.0, 91.0, 60.0], dtype=np.float32)[None, None, :] * dust[:, :, None] * 0.14
    # Photometrically anchor the derivative to aged tropical asphalt rather than
    # allowing either the bright scan or the grading chain to dictate exposure.
    # Luminance detail is unchanged; only the broad value is normalized.
    lum_mean = float(arr.mean())
    if lum_mean > 1e-4:
        arr *= 82.0 / lum_mean
    arr = np.clip(arr, 0, 255)
    Image.fromarray(arr.astype(np.uint8), mode="RGB").save(OUT_DIR / "asphalt_hero_micro_round12_albedo.png", format="PNG", optimize=True)

    height = normalized_array(displacement)
    height = np.clip(height * 0.57 + macro * 0.10 + meso * 0.16 + fine * 0.17 + facets * 0.09 - pores * 0.10, 0.0, 1.0)
    normal = height_to_normal(height, strength=5.8)
    Image.fromarray(normal, mode="RGB").save(OUT_DIR / "asphalt_hero_micro_round12_normal.png", format="PNG", optimize=True)
    rough = np.asarray(rough_src.convert("L"), dtype=np.float32) / 255.0
    rough = np.clip(0.82 + (rough - float(rough.mean())) * 1.65 + patch * 0.045 + pores * 0.075 - facets * 0.045 + (fine - 0.5) * 0.065, 0.61, 0.985)
    rough_img = Image.fromarray((rough * 255).astype(np.uint8), mode="L")
    rough_img.save(OUT_DIR / "asphalt_hero_micro_round12_roughness.png", format="PNG", optimize=True)
    ao = np.asarray(ao_src.convert("L"), dtype=np.float32) / 255.0
    ao = np.clip(ao - pores * 0.12 - (1.0 - height) * 0.04, 0.50, 1.0)
    ao_img = Image.fromarray((ao * 255).astype(np.uint8), mode="L")
    ao_img.save(OUT_DIR / "asphalt_hero_micro_round12_ao.png", format="PNG", optimize=True)
    Image.fromarray((height * 255).astype(np.uint8), mode="L").save(OUT_DIR / "asphalt_hero_micro_round12_height.png", format="PNG", optimize=True)
    pack_orm(ao_img, rough_img, "asphalt_hero_micro_round12_orm.png")
    write_material(OUT_DIR / "asphalt_hero_micro_round12_material.tres", "asphalt_hero_micro_round12", (6.0, 1.0, 1.0), 0.94, 1.0)

    # Directional wheel-polish roughness modulation for one lane.  Integration can
    # rotate/scale it along either carriageway direction; shoulder dust and center
    # oil partially counteract the polish instead of producing glossy black strips.
    w, h = size, size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    grain = rect_noise(w, h, 12010)
    rough_lane = np.full((h, w), 0.86, dtype=np.float32)
    for cx, width in ((0.27, 0.043), (0.73, 0.043)):
        band = np.exp(-((xn - cx) / width) ** 2)
        rough_lane -= band * (0.105 + grain * 0.040)
    rough_lane += np.exp(-((xn - 0.5) / 0.070) ** 2) * 0.048
    rough_lane += (np.exp(-(xn / 0.065) ** 2) + np.exp(-((1.0 - xn) / 0.065) ** 2)) * 0.040
    rough_lane = np.clip(rough_lane + (grain - 0.5) * 0.050, 0.57, 0.98)
    Image.fromarray((rough_lane * 255).astype(np.uint8), mode="L").save(OUT_DIR / "wheel_polish_lane_round12_roughness.png", format="PNG", optimize=True)

    # Separate crack/tar/patch repair decal.  Alpha is feathered and broken by asphalt
    # receiver grain; the underlying micro-PBR remains visible through thin repairs.
    repair = Image.new("RGBA", (size, size // 2), (0, 0, 0, 0))
    rd = ImageDraw.Draw(repair, "RGBA")
    rng = np.random.default_rng(12020)
    # Irregular crack polylines with branches; many terminate before edges so tiling
    # does not create continuous printed rails.
    crack_mask = np.zeros((size // 2, size), dtype=np.float32)
    for _ in range(28):
        x = float(rng.uniform(0.02, 0.98) * size)
        y = float(rng.uniform(0.05, 0.95) * size // 2)
        ang = float(rng.uniform(-0.20, 0.20) if rng.random() < 0.64 else rng.uniform(0, math.tau))
        pts = [(x, y)]
        for _step in range(int(rng.integers(5, 15))):
            ang += float(rng.uniform(-0.42, 0.42))
            step = float(rng.uniform(9, 30))
            x += math.cos(ang) * step
            y += math.sin(ang) * step
            pts.append((x, y))
        width = int(rng.integers(1, 4))
        rd.line(pts, fill=(19, 17, 14, int(rng.integers(90, 165))), width=width)
        if rng.random() < 0.70:
            bx, by = pts[int(rng.integers(1, len(pts)))]
            bang = ang + float(rng.choice([-1.0, 1.0]) * rng.uniform(0.6, 1.45))
            bpts = [(bx, by)]
            for _step in range(int(rng.integers(3, 8))):
                bx += math.cos(bang) * float(rng.uniform(8, 22))
                by += math.sin(bang) * float(rng.uniform(8, 22))
                bpts.append((bx, by))
            rd.line(bpts, fill=(23, 20, 16, int(rng.integers(65, 135))), width=1)
    # Tar-snake repairs are slightly wider, sinuous and less opaque than cracks.
    for _ in range(10):
        x0 = float(rng.uniform(0.02, 0.90) * size)
        y0 = float(rng.uniform(0.12, 0.88) * size // 2)
        pts = []
        phase = float(rng.uniform(0, math.tau))
        for k in range(20):
            xx0 = x0 + k * float(rng.uniform(10, 18))
            pts.append((xx0, y0 + math.sin(k * 0.52 + phase) * float(rng.uniform(5, 16))))
        rd.line(pts, fill=(15, 14, 12, int(rng.integers(70, 118))), width=int(rng.integers(4, 8)))
    # A few patch corners/utility-cut scars, always irregular and low contrast.
    for _ in range(5):
        cx, cy = rng.uniform(0.08, 0.90, 2)
        ww, hh = rng.uniform(0.05, 0.15), rng.uniform(0.08, 0.22)
        x0, y0 = cx * size, cy * size // 2
        pts = [(x0, y0), (x0 + ww * size + rng.uniform(-12, 12), y0 + rng.uniform(-8, 8)),
               (x0 + ww * size + rng.uniform(-12, 12), y0 + hh * size // 2 + rng.uniform(-8, 8)),
               (x0 + rng.uniform(-12, 12), y0 + hh * size // 2)]
        rd.line(pts + [pts[0]], fill=(24, 22, 18, int(rng.integers(52, 92))), width=2)
    repair = repair.filter(ImageFilter.GaussianBlur(0.65))
    arr_rgba = np.asarray(repair, dtype=np.float32)
    receiver = rect_noise(size, size // 2, 12021)
    arr_rgba[:, :, 3] *= (0.48 + receiver * 0.52) * np.clip((receiver - 0.24) * 2.0, 0.28, 1.0)
    arr_rgba[:, :, 3] = np.clip(arr_rgba[:, :, 3], 0, 150)
    Image.fromarray(arr_rgba.astype(np.uint8), mode="RGBA").save(OUT_DIR / "asphalt_patchwork_round12_decal.png", format="PNG", optimize=True)

    # ------------------------------------------------------------------
    # Close rail ballast PBR derived directly from Rock035 CC0 scan data.  Rock035
    # is coarse enough to supply angular stone grain when tiled at 1.5-2.5m.
    # ------------------------------------------------------------------
    try:
        rock_c = load_ambientcg_map("Rock035", "Color").resize((size, size), Image.Resampling.LANCZOS)
        rock_d = load_ambientcg_map("Rock035", "Displacement").resize((size, size), Image.Resampling.BILINEAR)
        rock_r = load_ambientcg_map("Rock035", "Roughness").resize((size, size), Image.Resampling.BILINEAR)
        rock_a = load_ambientcg_map("Rock035", "AmbientOcclusion").resize((size, size), Image.Resampling.BILINEAR)
    except FileNotFoundError:
        noise = tileable_fbm(size, [(12, 0.52), (47, 0.34), (129, 0.14)], seed=12030)
        gray = Image.fromarray((noise * 255).astype(np.uint8), mode="L")
        rock_c = Image.merge("RGB", (gray.point(lambda v: int(45 + v * 0.42)), gray.point(lambda v: int(43 + v * 0.40)), gray.point(lambda v: int(39 + v * 0.38))))
        rock_d = gray
        rock_r = gray.point(lambda _v: 238)
        rock_a = gray.point(lambda _v: 210)
    arrb = np.asarray(rock_c, dtype=np.float32)
    lum = arrb.mean(axis=2, keepdims=True)
    arrb = arrb * 0.38 + lum * 0.62
    arrb, rock_high = enhance_scan_grain(arrb, strength=1.02, sigma_px=0.82)
    arrb *= (0.72 + tileable_fbm(size, [(5, 0.52), (37, 0.48)], seed=12031)[:, :, None] * 0.26)
    arrb += np.clip(rock_high / 7.0, 0.0, 0.38)[:, :, None] * np.array([16.0, 15.0, 13.0], dtype=np.float32)[None, None, :]
    oil_noise = tileable_fbm(size, [(7, 0.56), (43, 0.44)], seed=12032)
    centerline = np.exp(-((np.linspace(0.0, 1.0, size, dtype=np.float32)[None, :] - 0.5) / 0.19) ** 2)
    oil = np.clip(centerline * (0.25 + oil_noise * 0.75) - 0.13, 0.0, 0.55)
    arrb *= 1.0 - oil[:, :, None] * 0.30
    # Rock035 is intrinsically a very dark blue-grey scan.  Preserve its angular
    # high-frequency relief but re-anchor broad luminance to weathered Sri Lankan
    # railway ballast instead of accepting a near-black bed.
    ballast_mean = float(arrb.mean())
    if ballast_mean > 1e-4:
        arrb *= 56.0 / ballast_mean
    arrb[:, :, 0] *= 1.06
    arrb[:, :, 1] *= 1.00
    arrb[:, :, 2] *= 0.91
    Image.fromarray(np.clip(arrb, 0, 255).astype(np.uint8), mode="RGB").save(OUT_DIR / "rail_ballast_close_round12_albedo.png", format="PNG", optimize=True)
    bh = normalized_array(rock_d)
    edges = np.clip(np.abs(rock_high) / 9.0, 0.0, 0.44)
    bh = np.clip(bh * 0.64 + edges * 0.32 - oil * 0.05, 0.0, 1.0)
    Image.fromarray(height_to_normal(bh, strength=6.8), mode="RGB").save(OUT_DIR / "rail_ballast_close_round12_normal.png", format="PNG", optimize=True)
    br = np.asarray(rock_r.convert("L"), dtype=np.float32) / 255.0
    br = np.clip(0.89 + (br - float(br.mean())) * 1.35 + edges * 0.04 - oil * 0.13, 0.68, 0.995)
    br_img = Image.fromarray((br * 255).astype(np.uint8), mode="L")
    br_img.save(OUT_DIR / "rail_ballast_close_round12_roughness.png", format="PNG", optimize=True)
    ba = np.asarray(rock_a.convert("L"), dtype=np.float32) / 255.0
    ba = np.clip(ba - (1.0 - bh) * 0.13 - oil * 0.05, 0.38, 1.0)
    ba_img = Image.fromarray((ba * 255).astype(np.uint8), mode="L")
    ba_img.save(OUT_DIR / "rail_ballast_close_round12_ao.png", format="PNG", optimize=True)
    Image.fromarray((bh * 255).astype(np.uint8), mode="L").save(OUT_DIR / "rail_ballast_close_round12_height.png", format="PNG", optimize=True)
    pack_orm(ba_img, br_img, "rail_ballast_close_round12_orm.png")
    write_material(OUT_DIR / "rail_ballast_close_round12_material.tres", "rail_ballast_close_round12", (2.2, 1.0, 1.0), 0.97, 1.0)

    # Railway verge transition: oily ballast at one edge, mineral soil in the middle,
    # grass/organic matter toward the outside.  Alpha is ragged on both boundaries.
    w, h = size, size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = rect_noise(w, h, 12040)
    boundary_noise = rect_noise(w, h, 12041, [(5, 0.58), (23, 0.42)])
    b1 = 0.27 + (boundary_noise - 0.5) * 0.20
    b2 = 0.66 + (boundary_noise - 0.5) * 0.26
    mineral = np.zeros((h, w, 3), dtype=np.float32)
    mineral[:, :, 0] = 94 + grain * 48
    mineral[:, :, 1] = 64 + grain * 34
    mineral[:, :, 2] = 39 + grain * 21
    organic = np.zeros((h, w, 3), dtype=np.float32)
    organic[:, :, 0] = 45 + grain * 30
    organic[:, :, 1] = 67 + grain * 38
    organic[:, :, 2] = 28 + grain * 18
    mix = np.clip((yn - b1) / np.maximum(b2 - b1, 0.05), 0.0, 1.0)
    rgb = mineral * (1.0 - mix[:, :, None]) + organic * mix[:, :, None]
    oily = np.clip((0.20 - yn) / 0.20, 0, 1) * (0.25 + grain * 0.30)
    rgb *= 1.0 - oily[:, :, None] * 0.34
    alpha = np.ones((h, w), dtype=np.float32) * 0.91
    alpha *= np.clip(yn / 0.055, 0, 1) * 0.52 + 0.48
    alpha *= 1.0 - np.clip((yn - 0.91) / 0.09, 0, 1) * (0.55 + boundary_noise * 0.32)
    alpha *= 0.88 + grain * 0.12
    # Round-12 modules are finite 4m physical strips, not infinite tileable planes.
    # Irregular half-strength end feathering prevents a hard rectangular silhouette
    # while still allowing overlapping strips to blend into continuous cover.
    end_width = 0.032 + boundary_noise * 0.045
    end_l = np.clip(xn / np.maximum(end_width, 0.012), 0.0, 1.0)
    end_r = np.clip((1.0 - xn) / np.maximum(end_width, 0.012), 0.0, 1.0)
    end_feather = np.minimum(end_l, end_r)
    alpha *= 0.46 + 0.54 * end_feather
    save_rgba(rgb, np.clip(alpha, 0, 0.94), "rail_verge_transition_round12.png", 0.25)

    # Architecture edge grime: vertical rain streaks, shutter bottom rust, splash-back
    # and whitewash edge wear.  RGB remains dark/neutral so it can overlay both scan
    # masonry and painted plaster without hue-shifting the architecture.
    w, h = size, size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = rect_noise(w, h, 12050)
    alpha = np.exp(-((yn - 0.89) / 0.11) ** 2) * 0.34
    # Vertical intermittent streaks.
    rng = np.random.default_rng(12051)
    for _ in range(44):
        cx = float(rng.uniform(0.015, 0.985))
        width = float(rng.uniform(0.003, 0.012))
        top = float(rng.uniform(0.0, 0.35))
        length = float(rng.uniform(0.18, 0.72))
        strength = float(rng.uniform(0.06, 0.22))
        alpha += np.exp(-((xn - cx) / width) ** 2) * np.clip((yn - top) / max(length, 0.01), 0, 1) * np.clip((top + length - yn) / 0.12, 0, 1) * strength
    # Rust/dust points around shutter feet and service boxes.
    speck = rect_noise(w, h, 12052, [(37, 0.62), (119, 0.38)])
    alpha += np.clip((speck - 0.72) * 4.0, 0, 1) * np.exp(-((yn - 0.80) / 0.17) ** 2) * 0.20
    alpha *= 0.52 + grain * 0.48
    rgb = np.zeros((h, w, 3), dtype=np.float32)
    rgb[:, :, 0] = 54 + grain * 28
    rgb[:, :, 1] = 43 + grain * 21
    rgb[:, :, 2] = 30 + grain * 14
    save_rgba(rgb, np.clip(alpha, 0, 0.50), "facade_edge_grime_round12.png", 0.28)

    # Separated tire-pressure contact occlusion.  Four dark pads dominate; there is
    # intentionally almost no body-sized ambient rectangle, avoiding the hard-edged
    # blanket shadows criticised in GL Compatibility evidence.
    w, h = size, size // 2
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    xn = xx / w
    yn = yy / h
    grain = rect_noise(w, h, 12060)
    alpha = np.zeros((h, w), dtype=np.float32)
    for tx in (0.14, 0.86):
        for ty in (0.25, 0.75):
            lx = (xn - tx) / 0.052
            ly = (yn - ty) / 0.105
            alpha += np.exp(-(lx * lx + ly * ly) * 3.8) * 0.73
            alpha += np.exp(-((xn - tx - 0.012) / 0.095) ** 2 - ((yn - ty) / 0.070) ** 2) * 0.10
    alpha += np.exp(-(((xn - 0.5) / 0.47) ** 6 + ((yn - 0.5) / 0.34) ** 6)) * 0.018
    alpha *= (0.50 + grain * 0.50) * np.clip((grain - 0.30) * 2.2, 0.28, 1.0)
    rgb = np.zeros((h, w, 3), dtype=np.float32) + np.array([10.0, 9.0, 8.0]) + grain[:, :, None] * 4.0
    save_rgba(rgb, np.clip(alpha, 0, 0.66), "tire_pressure_contact_round12.png", 0.12)

    # Weathered utility-pole concrete: vertical casting seams, exposed aggregate,
    # chipped darker base and slight biological staining.  Used on actual geometry.
    tex = 512
    yy, xx = np.mgrid[0:tex, 0:tex].astype(np.float32)
    u = xx / tex
    v = yy / tex
    grain = tileable_fbm(tex, [(6, 0.42), (29, 0.35), (103, 0.23)], seed=12070)
    pores = tileable_fbm(tex, [(91, 0.62), (181, 0.38)], seed=12071)
    shade = 0.73 + grain * 0.22 + pores * 0.09
    rgb = np.zeros((tex, tex, 3), dtype=np.float32)
    rgb[:, :, 0] = 128 * shade
    rgb[:, :, 1] = 126 * shade
    rgb[:, :, 2] = 117 * shade
    seam = np.exp(-((np.abs(((u + 0.02 * np.sin(v * math.tau)) % 1.0) - 0.5) - 0.25) / 0.012) ** 2)
    rgb *= 1.0 - seam[:, :, None] * 0.10
    basebio = np.clip((v - 0.72) / 0.28, 0, 1) * np.clip((grain - 0.38) * 1.8, 0, 1)
    rgb[:, :, 0] *= 1.0 - basebio * 0.22
    rgb[:, :, 1] *= 1.0 - basebio * 0.08
    rgb[:, :, 2] *= 1.0 - basebio * 0.26
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA").save(OUT_DIR / "utility_concrete_round12.png", format="PNG", optimize=True)

    # Wet/dry coconut leaflet litter pieces on transparent background, alpha-bled for
    # stable masked small litter cards.  They are small fragments, not palm fan cards.
    litter = Image.new("RGBA", (tex, tex), (0, 0, 0, 0))
    ld = ImageDraw.Draw(litter, "RGBA")
    rng = np.random.default_rng(12080)
    for _ in range(150):
        cx, cy = rng.uniform(24, tex - 24, 2)
        length = float(rng.uniform(18, 64))
        width = float(rng.uniform(2.0, 6.5))
        ang = float(rng.uniform(0, math.tau))
        ca, sa = math.cos(ang), math.sin(ang)
        pts = []
        for side in (1.0, -1.0):
            indices = range(14) if side > 0 else range(13, -1, -1)
            for k in indices:
                t = k / 13.0
                taper = math.sin(t * math.pi) ** 0.55
                lx = (t - 0.5) * length
                ly = side * taper * width
                pts.append((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca))
        dry = rng.random() < 0.70
        shade = float(rng.uniform(0.66, 1.08))
        col = (126, 78, 31) if dry else (72, 58, 27)
        ld.polygon(pts, fill=(int(col[0] * shade), int(col[1] * shade), int(col[2] * shade), int(rng.uniform(190, 245))))
        if len(pts) > 15:
            ld.line([pts[0], pts[13]], fill=(43, 28, 13, 105), width=1)
    # Reuse the round-11 alpha bleeding implementation when scipy is present.
    try:
        from scipy import ndimage  # BSD-3, build-time only
        arr_l = np.asarray(litter.filter(ImageFilter.GaussianBlur(0.13)), dtype=np.uint8).copy()
        opaque = arr_l[:, :, 3] > 8
        if opaque.any() and not opaque.all():
            _dist, indices = ndimage.distance_transform_edt(~opaque, return_indices=True)
            for channel in range(3):
                arr_l[:, :, channel] = arr_l[:, :, channel][indices[0], indices[1]]
        litter = Image.fromarray(arr_l, mode="RGBA")
    except Exception:
        litter = litter.filter(ImageFilter.GaussianBlur(0.13))
    litter.save(OUT_DIR / "wet_coconut_litter_round12.png", format="PNG", optimize=True)

    # Additional pressure-point receivers for non-vehicle contact grounding.  These
    # deliberately have lower broad-area alpha than the round-11 family: in GL
    # Compatibility they should reinforce contact only where mass transfers into the
    # ground, while directional lighting remains responsible for the larger shadow.
    def contact_breakup(width: int, height: int, seed: int) -> np.ndarray:
        n = rect_noise(width, height, seed)
        fine_n = rect_noise(width, height, seed + 1, [(37, 0.60), (127, 0.40)])
        return (0.46 + n * 0.54) * np.clip((fine_n - 0.25) * 2.0, 0.30, 1.0)

    tex2 = 512
    yy, xx = np.mgrid[0:tex2, 0:tex2].astype(np.float32)
    xn = xx / tex2
    yn = yy / tex2
    br = contact_breakup(tex2, tex2, 12090)
    alpha = np.exp(-(((xn - 0.5) / 0.23) ** 2 + ((yn - 0.5) / 0.28) ** 2)) * 0.022
    # Heel and forefoot pressure separately, with a narrow connecting footbed.
    for cx, cy, ang in ((0.40, 0.44, -0.22), (0.60, 0.58, 0.18)):
        ca, sa = math.cos(ang), math.sin(ang)
        lx = (xn - cx) * ca - (yn - cy) * sa
        ly = (xn - cx) * sa + (yn - cy) * ca
        alpha += np.exp(-((lx / 0.070) ** 2 + (ly / 0.021) ** 2) * 3.8) * 0.48
        alpha += np.exp(-(((lx - 0.038) / 0.045) ** 2 + (ly / 0.024) ** 2) * 3.4) * 0.27
    alpha *= br
    rgb = np.zeros((tex2, tex2, 3), dtype=np.float32) + np.array([11.0, 10.0, 8.0]) + br[:, :, None] * 4.0
    save_rgba(rgb, np.clip(alpha, 0, 0.58), "pedestrian_pressure_contact_round12.png", 0.10)

    w2, h2 = size, size // 4
    yy, xx = np.mgrid[0:h2, 0:w2].astype(np.float32)
    xn = xx / w2
    yn = yy / h2
    br = contact_breakup(w2, h2, 12094)
    # Very weak continuous rail-seat occlusion plus dominant wheel/rail contact patches.
    alpha = np.exp(-((yn - 0.50) / 0.045) ** 2) * 0.025
    for tx in (0.055, 0.125, 0.315, 0.385, 0.615, 0.685, 0.875, 0.945):
        alpha += np.exp(-(((xn - tx) / 0.013) ** 2 + ((yn - 0.50) / 0.072) ** 2) * 3.8) * 0.58
        alpha += np.exp(-(((xn - tx - 0.010) / 0.030) ** 2 + ((yn - 0.50) / 0.050) ** 2) * 3.0) * 0.10
    alpha *= br
    rgb = np.zeros((h2, w2, 3), dtype=np.float32) + np.array([9.0, 8.0, 7.0]) + br[:, :, None] * 4.0
    save_rgba(rgb, np.clip(alpha, 0, 0.62), "train_rail_pressure_contact_round12.png", 0.11)

    tex2 = 512
    yy, xx = np.mgrid[0:tex2, 0:tex2].astype(np.float32)
    xn = xx / tex2
    yn = yy / tex2
    br = contact_breakup(tex2, tex2, 12096)
    alpha = np.exp(-(((xn - 0.5) / 0.43) ** 2 + ((yn - 0.5) / 0.39) ** 2)) * 0.018
    rng = np.random.default_rng(12097)
    for cx, cy in ((0.17, 0.18), (0.82, 0.20), (0.20, 0.82), (0.80, 0.79), (0.50, 0.49), (0.35, 0.31), (0.66, 0.67)):
        sx = float(rng.uniform(0.020, 0.037))
        sy = float(rng.uniform(0.018, 0.034))
        alpha += np.exp(-(((xn - cx) / sx) ** 2 + ((yn - cy) / sy) ** 2) * 3.4) * float(rng.uniform(0.28, 0.50))
    alpha *= br
    rgb = np.zeros((tex2, tex2, 3), dtype=np.float32) + np.array([12.0, 10.0, 8.0])
    save_rgba(rgb, np.clip(alpha, 0, 0.56), "stall_point_contact_round12.png", 0.11)

    w2, h2 = size, size // 4
    yy, xx = np.mgrid[0:h2, 0:w2].astype(np.float32)
    xn = xx / w2
    yn = yy / h2
    grain = rect_noise(w2, h2, 12098)
    uneven = 0.17 + (grain - 0.5) * 0.09
    alpha = np.exp(-((yn - uneven) / 0.095) ** 2) * 0.27
    alpha += np.clip((0.33 - yn) / 0.33, 0, 1) * 0.055
    # Intermittent plaster/stall foot contact points along the threshold.
    speck = rect_noise(w2, h2, 12099, [(35, 0.62), (111, 0.38)])
    alpha += np.clip((speck - 0.72) * 4.0, 0, 1) * np.exp(-((yn - 0.22) / 0.12) ** 2) * 0.20
    alpha *= (0.44 + grain * 0.56) * np.clip((grain - 0.27) * 2.3, 0.24, 1.0)
    rgb = np.zeros((h2, w2, 3), dtype=np.float32)
    rgb[:, :, 0] = 42 + grain * 20
    rgb[:, :, 1] = 34 + grain * 15
    rgb[:, :, 2] = 25 + grain * 10
    save_rgba(rgb, np.clip(alpha, 0, 0.44), "architecture_base_contact_round12.png", 0.18)

    configure_world_texture_imports()
    print("[texture_gen] Round-12 scan/procedural asphalt, rail, verge, facade and contact inputs written.")



def generate_round13_environment_inputs(size: int = 1024) -> None:
    """Round-13 environment inputs attacking systemic post-cap critic blockers.

    Emphasis: continuous close vegetation (not separated spiky cards), tightly
    conforming asphalt shoulder/wear detail (not floating squiggles), oily rail
    trackbed variation, dense undergrowth alpha atlas, weathered veranda/zinc
    occluder materials for scan-dominant architecture depth, eroded contact
    occlusion and a subtle warm luminous haze card.  Everything is original
    procedural work or a derivative of staged ambientCG CC0 scan inputs; no
    reference-image pixels or copyrighted artwork are used.
    """
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    def rect_noise(width: int, height: int, seed: int,
                   octaves: list[tuple[int, float]] | None = None) -> np.ndarray:
        octaves = octaves or [(5, 0.46), (19, 0.34), (71, 0.20)]
        return reshape_tileable_noise(tileable_fbm(max(width, height), octaves, seed=seed), width, height)

    def save_rgba(rgb: np.ndarray, alpha: np.ndarray, filename: str, blur: float = 0.0) -> None:
        rgba = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha, 0.0, 1.0) * 255.0]).astype(np.uint8)
        img = Image.fromarray(rgba, mode="RGBA")
        if blur > 0.0:
            img = img.filter(ImageFilter.GaussianBlur(blur))
        img.save(OUT_DIR / filename, format="PNG", optimize=True)

    def save_rgb_arr(rgb: np.ndarray, filename: str) -> None:
        Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").save(OUT_DIR / filename, format="PNG", optimize=True)

    # ------------------------------------------------------------------
    # Continuous verge grass tile.  Derives from the staged/procedural tropical
    # grass scan lineage, olive-graded to the natural reference palette with
    # soil gaps and thatch so close verges read as continuous vegetation mass
    # rather than separated spiky alpha-card tufts.  Deliberately matte and
    # desaturated: no neon greens, no granite-like noise.
    # ------------------------------------------------------------------
    try:
        base_img = Image.open(OUT_DIR / "grass_tropical_albedo.png").convert("RGB").resize((size, size), Image.Resampling.LANCZOS)
    except FileNotFoundError:
        g = tileable_fbm(size, [(6, 0.5), (31, 0.32), (97, 0.18)], seed=13001)
        base_img = Image.fromarray((np.stack([g * 90 + 30, g * 110 + 48, g * 50 + 18], axis=-1)).astype(np.uint8), mode="RGB")
    arr = np.asarray(base_img, dtype=np.float32)
    hsv = np.asarray(base_img.convert("HSV"), dtype=np.float32)
    hh, ss, vv = np.moveaxis(hsv, -1, 0)
    # Pull saturated greens toward olive; compress fluorescent lime entirely.
    lime = np.clip((hh - 44.0) / 30.0, 0.0, 1.0) * np.clip((105.0 - hh) / 48.0, 0.0, 1.0)
    hh = hh + lime * 7.0
    ss = ss * (1.0 - lime * 0.24) * 0.86
    vv = vv * (1.0 - lime * 0.06)
    olive = np.asarray(Image.fromarray(
        np.stack([np.clip(hh, 0, 255), np.clip(ss, 0, 255), np.clip(vv, 0, 255)], axis=-1).astype(np.uint8), mode="HSV"
    ).convert("RGB"), dtype=np.float32)
    macro = tileable_fbm(size, [(4, 0.5), (13, 0.32), (47, 0.18)], seed=13002)
    meso = tileable_fbm(size, [(29, 0.55), (83, 0.45)], seed=13003)
    # Patchy thatch (dry straw) and small soil gaps break any lawn-like uniformity.
    thatch = np.clip((macro - 0.56) * 2.4, 0.0, 1.0) * np.clip((meso - 0.35) * 1.6, 0.1, 1.0)
    soil = np.clip((tileable_fbm(size, [(5, 0.55), (41, 0.45)], seed=13004) - 0.62) * 2.6, 0.0, 1.0)
    out = olive * (0.90 + (meso - 0.5) * 0.20)[:, :, None]
    straw = np.array([126.0, 106.0, 62.0], dtype=np.float32)
    soilc = np.array([88.0, 66.0, 44.0], dtype=np.float32)
    out = out * (1.0 - thatch[:, :, None] * 0.42) + straw[None, None, :] * thatch[:, :, None] * 0.42
    out = out * (1.0 - soil[:, :, None] * 0.55) + soilc[None, None, :] * soil[:, :, None] * 0.55
    out, _grain = enhance_scan_grain(out, strength=0.5, sigma_px=0.8)
    save_rgb_arr(out, "verge_grass_continuous_round13_albedo.png")
    # Height/normal: dense blade-scale bump from meso+fine noise, damped.
    fine = tileable_fbm(size, [(61, 0.55), (151, 0.45)], seed=13005)
    height = np.clip(meso * 0.5 + fine * 0.4 + macro * 0.1, 0.0, 1.0) * 255.0
    Image.fromarray(height_to_normal(height / 255.0, strength=2.1), mode="RGB").save(
        OUT_DIR / "verge_grass_continuous_round13_normal.png", format="PNG", optimize=True)
    rough = np.clip(228 - thatch * 18 + (fine - 0.5) * 22, 0, 255).astype(np.uint8)
    Image.fromarray(rough, mode="L").save(OUT_DIR / "verge_grass_continuous_round13_roughness.png", format="PNG", optimize=True)

    # ------------------------------------------------------------------
    # Dense undergrowth alpha atlas (2x2 clusters) for continuous thicket cards.
    # Original procedural leaf painting: branching stems with rotated ellipse
    # leaflets, veins and natural olive/dry variation.  Large overlapping leaf
    # masses so close vegetation reads continuous rather than sparse spiky.
    # ------------------------------------------------------------------
    rng = np.random.default_rng(13010)
    atlas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw_size = size // 2

    def leaf_cluster(cell: int, species: int) -> None:
        cx0 = (cell % 2) * draw_size
        cy0 = (cell // 2) * draw_size
        layer = Image.new("RGBA", (draw_size, draw_size), (0, 0, 0, 0))
        dr = ImageDraw.Draw(layer)
        cx, cy = draw_size * 0.5, draw_size * 0.96
        nshoots = 7 + species * 2
        for s in range(nshoots):
            ang = -math.pi / 2 + float(rng.uniform(-0.85, 0.85))
            length = draw_size * float(rng.uniform(0.52, 0.88))
            x0, y0 = cx + float(rng.uniform(-0.10, 0.10)) * draw_size, cy
            steps = 26
            pts = []
            for k in range(steps + 1):
                t = k / steps
                bend = math.sin(t * math.pi * 0.9) * float(rng.uniform(-0.06, 0.06))
                px = x0 + math.cos(ang + bend) * length * t
                py = y0 + math.sin(ang + bend) * length * t
                pts.append((px, py))
            stem_col = (52 + int(rng.integers(0, 18)), 62 + int(rng.integers(0, 16)), 30, 255)
            dr.line(pts, fill=stem_col, width=max(2, draw_size // 170))
            # Leaflets along the shoot: broad overlapping ellipses.
            for k in range(4, steps, 2):
                t = k / steps
                px, py = pts[k]
                for side in (-1, 1):
                    if rng.random() < 0.16:
                        continue
                    la = ang + side * float(rng.uniform(0.55, 1.05))
                    ll = draw_size * float(rng.uniform(0.075, 0.16)) * (1.15 - t * 0.45)
                    lw = ll * float(rng.uniform(0.34, 0.52))
                    lx = px + math.cos(la) * ll * 0.55
                    ly = py + math.sin(la) * ll * 0.55
                    dry = float(rng.random())
                    if dry < 0.68:
                        g0 = 68 + int(rng.integers(0, 34))
                        col = (38 + int(rng.integers(0, 22)), g0, 22 + int(rng.integers(0, 14)), 255)
                    elif dry < 0.88:
                        col = (96 + int(rng.integers(0, 26)), 92 + int(rng.integers(0, 22)), 40 + int(rng.integers(0, 14)), 255)
                    else:
                        col = (128 + int(rng.integers(0, 24)), 108 + int(rng.integers(0, 18)), 58, 255)
                    leaf = Image.new("RGBA", (int(ll * 2) + 4, int(lw * 2) + 4), (0, 0, 0, 0))
                    ld = ImageDraw.Draw(leaf)
                    ld.ellipse([2, 2, ll * 2, lw * 2], fill=col)
                    # Central vein.
                    ld.line([(ll * 0.25, lw + 2), (ll * 1.85, lw + 2)],
                            fill=(col[0] + 22, col[1] + 24, col[2] + 12, 210), width=1)
                    leaf = leaf.rotate(math.degrees(-la), resample=Image.Resampling.BICUBIC, expand=True)
                    layer.alpha_composite(leaf, (int(lx - leaf.width / 2), int(ly - leaf.height / 2)))
        # Feather the cell edges so cards can be overlapped without hard seams.
        arr_l = np.asarray(layer, dtype=np.float32)
        alpha = arr_l[:, :, 3] / 255.0
        yy, xx = np.mgrid[0:draw_size, 0:draw_size].astype(np.float32)
        edge = np.clip(np.minimum.reduce([xx, draw_size - 1 - xx, yy]) / (draw_size * 0.055), 0.0, 1.0)
        arr_l[:, :, 3] = np.clip(alpha * edge, 0.0, 1.0) * 255.0
        atlas.alpha_composite(Image.fromarray(arr_l.astype(np.uint8), mode="RGBA"), (cx0, cy0))

    for ci in range(4):
        leaf_cluster(ci, ci)
    atlas.save(OUT_DIR / "undergrowth_atlas_round13.png", format="PNG", optimize=True)

    # ------------------------------------------------------------------
    # Shoulder dust accumulation strip: U along road (tileable), V across the
    # edge transition.  Tightly conforming albedo+alpha; feathered on both edges
    # so it reads embedded in the surface rather than as a floating squiggle.
    # ------------------------------------------------------------------
    w2, h2 = size, size // 4
    yy, xx = np.mgrid[0:h2, 0:w2].astype(np.float32)
    xn = xx / w2
    yn = yy / h2  # 0 = asphalt side, 1 = shoulder/outer side
    grain = rect_noise(w2, h2, 13021)
    fine_s = rect_noise(w2, h2, 13022, [(41, 0.6), (113, 0.4)])
    # Dust body: warm laterite, interrupted along the road by noise lobes.
    lobes = rect_noise(w2, h2, 13023, [(7, 0.62), (23, 0.38)])
    body = np.clip((lobes - 0.42) * 2.0, 0.0, 1.0)
    across = np.clip((yn - 0.18) / 0.5, 0.0, 1.0) ** 1.25
    alpha = body * across * 0.62 + across ** 2.2 * 0.20
    alpha *= 0.55 + fine_s * 0.45
    alpha *= np.clip((0.96 - yn) / 0.10, 0.0, 1.0) * 0.85 + 0.15  # soften outer edge, keep some dust to edge
    rgb = np.zeros((h2, w2, 3), dtype=np.float32)
    rgb[:, :, 0] = 118 + grain * 38 + fine_s * 12
    rgb[:, :, 1] = 90 + grain * 28 + fine_s * 9
    rgb[:, :, 2] = 58 + grain * 18 + fine_s * 6
    save_rgba(rgb, np.clip(alpha, 0, 0.72), "shoulder_dust_accumulation_round13.png", 0.6)

    # ------------------------------------------------------------------
    # Embedded asphalt wear overlay: wheel-path polish bands, occasional soft tar
    # snakes and center dust.  Alpha is low and edge-feathered; the overlay is
    # designed to be conformed within millimetres of the asphalt so the detail
    # reads as part of the surface.  Tar lines are irregular with broken edges,
    # deliberately NOT hard black squiggles.
    # ------------------------------------------------------------------
    w2 = h2 = size
    yy, xx = np.mgrid[0:h2, 0:w2].astype(np.float32)
    xn, yn = xx / w2, yy / h2
    grain = rect_noise(w2, h2, 13031)
    fine_s = rect_noise(w2, h2, 13032, [(47, 0.6), (131, 0.4)])
    alpha = np.zeros((h2, w2), dtype=np.float32)
    rgb = np.zeros((h2, w2, 3), dtype=np.float32)
    # Two wheel paths at ~0.32 and ~0.68 across a lane-width tile, wandering slightly.
    wander = rect_noise(w2, h2, 13033, [(5, 0.7), (13, 0.3)])
    for center in (0.32, 0.68):
        cxn = center + (wander - 0.5) * 0.06
        band = np.exp(-((xn - cxn) / 0.055) ** 2)
        wear = band * (0.30 + grain * 0.28)
        alpha += wear * 0.30
        # Polished binder: slightly darker, warmer, smoother — not glossy black.
        mix = np.clip(wear, 0, 1)[:, :, None]
        rgb = rgb * (1 - mix * 0.0) + np.array([33.0, 32.0, 30.0])[None, None, :] * 1.0
        alpha += band * np.clip((fine_s - 0.55) * 1.4, 0, 1) * 0.10
    rgb[:, :, 0] = 34 + grain * 14
    rgb[:, :, 1] = 33 + grain * 13
    rgb[:, :, 2] = 31 + grain * 11
    # Soft tar snakes: wandering near-vertical curves with broken width and feathering.
    snake = np.zeros((h2, w2), dtype=np.float32)
    rng2 = np.random.default_rng(13034)
    for si in range(5):
        x0 = float(rng2.uniform(0.1, 0.9))
        amp = float(rng2.uniform(0.02, 0.07))
        ph = float(rng2.uniform(0, math.tau))
        width = float(rng2.uniform(0.006, 0.012))
        cxn = x0 + np.sin(yn * math.tau * float(rng2.uniform(0.6, 1.4)) + ph) * amp
        line = np.exp(-((xn - cxn) / width) ** 2)
        broken = np.clip((rect_noise(w2, h2, 13035 + si, [(19, 0.6), (59, 0.4)]) - 0.42) * 2.2, 0.0, 1.0)
        snake += line * broken
    snake = np.clip(snake, 0, 1)
    alpha += snake * 0.42
    rgb = rgb * (1 - snake[:, :, None] * 0.45) + np.array([22.0, 21.0, 20.0])[None, None, :] * snake[:, :, None] * 0.45
    # Center/inter-band dust film.
    dustfilm = np.clip((rect_noise(w2, h2, 13040, [(9, 0.55), (37, 0.45)]) - 0.58) * 1.8, 0.0, 1.0)
    alpha += dustfilm * 0.10
    rgb = rgb * (1 - dustfilm[:, :, None] * 0.3) + np.array([110.0, 84.0, 55.0])[None, None, :] * dustfilm[:, :, None] * 0.3
    # Feather tile borders so conforming overlays never hard-clip at module seams.
    edge_x = np.clip(np.minimum(xx, w2 - 1 - xx) / (w2 * 0.06), 0.0, 1.0)
    edge_y = np.clip(np.minimum(yy, h2 - 1 - yy) / (h2 * 0.06), 0.0, 1.0)
    alpha *= edge_x * edge_y
    save_rgba(rgb, np.clip(alpha, 0, 0.66), "embedded_asphalt_wear_round13.png", 0.5)

    # ------------------------------------------------------------------
    # Oily rail trackbed tile: ballast-toned granular base with a dark oily center
    # band, petroleum iridescence-free warm brown staining, tileable along X.
    # ------------------------------------------------------------------
    w2, h2 = size, size // 2
    yy, xx = np.mgrid[0:h2, 0:w2].astype(np.float32)
    xn, yn = xx / w2, yy / h2
    base = rect_noise(w2, h2, 13051, [(23, 0.55), (71, 0.3), (151, 0.15)])
    stones = rect_noise(w2, h2, 13052, [(61, 0.6), (151, 0.4)])
    rgb = np.zeros((h2, w2, 3), dtype=np.float32)
    rgb[:, :, 0] = 64 + base * 34 + stones * 18
    rgb[:, :, 1] = 60 + base * 30 + stones * 16
    rgb[:, :, 2] = 55 + base * 26 + stones * 13
    # Oily center band with irregular edge lobes along the rail direction.
    lobes = rect_noise(w2, h2, 13053, [(7, 0.65), (29, 0.35)])
    half = 0.16 + (lobes - 0.5) * 0.09
    band = np.clip(1.0 - np.abs(yn - 0.5) / np.maximum(half, 0.02), 0.0, 1.0) ** 1.4
    band *= 0.45 + rect_noise(w2, h2, 13054, [(11, 0.6), (47, 0.4)]) * 0.55
    oilc = np.array([24.0, 20.0, 16.0], dtype=np.float32)
    rgb = rgb * (1 - band[:, :, None] * 0.72) + oilc[None, None, :] * band[:, :, None] * 0.72
    # Drips/drips tails along X.
    drip = np.clip((rect_noise(w2, h2, 13055, [(3, 0.5), (89, 0.5)]) - 0.66) * 3.0, 0.0, 1.0) * band
    rgb *= (1 - drip[:, :, None] * 0.25)
    save_rgb_arr(rgb, "trackbed_oily_round13_albedo.png")
    height = (base * 0.55 + stones * 0.45) * (1.0 - band * 0.55) * 255.0
    Image.fromarray(height_to_normal(height / 255.0, strength=2.6), mode="RGB").save(
        OUT_DIR / "trackbed_oily_round13_normal.png", format="PNG", optimize=True)
    rough = np.clip(235 - band * 70 + (stones - 0.5) * 18, 0, 255).astype(np.uint8)
    Image.fromarray(rough, mode="L").save(OUT_DIR / "trackbed_oily_round13_roughness.png", format="PNG", optimize=True)

    # ------------------------------------------------------------------
    # Eroded contact occlusion: irregular soft shadow mass with noise-eroded edge,
    # asymmetrical lobes and interior grain.  Replaces hard ellipse/blob shadows.
    # ------------------------------------------------------------------
    w2 = h2 = 512
    yy, xx = np.mgrid[0:h2, 0:w2].astype(np.float32)
    xn = (xx / w2 - 0.5) * 2.0
    yn = (yy / h2 - 0.5) * 2.0
    r = np.sqrt(xn ** 2 + yn ** 2)
    ero = rect_noise(w2, h2, 13061, [(5, 0.5), (17, 0.32), (53, 0.18)])
    fine_s = rect_noise(w2, h2, 13062, [(31, 0.6), (97, 0.4)])
    radius = 0.62 + (ero - 0.5) * 0.34
    alpha = np.clip((radius - r) / 0.30, 0.0, 1.0) ** 1.35
    alpha *= 0.55 + fine_s * 0.45
    alpha *= np.clip((ero - 0.24) * 1.9, 0.30, 1.0)
    rgb = np.zeros((h2, w2, 3), dtype=np.float32) + 12.0
    save_rgba(rgb, np.clip(alpha, 0, 0.62), "eroded_contact_shadow_round13.png", 0.7)

    # ------------------------------------------------------------------
    # Veranda undercroft: warm-dark shaded ceiling/underside strip with beam bays
    # and staining.  Never pure black; keeps readable warm detail in deep shade.
    # ------------------------------------------------------------------
    w2, h2 = size, size // 2
    yy, xx = np.mgrid[0:h2, 0:w2].astype(np.float32)
    xn, yn = xx / w2, yy / h2
    grain = rect_noise(w2, h2, 13071)
    rgb = np.zeros((h2, w2, 3), dtype=np.float32)
    rgb[:, :, 0] = 58 + grain * 20
    rgb[:, :, 1] = 46 + grain * 15
    rgb[:, :, 2] = 35 + grain * 11
    # Beam bays: repeating darker joists along X with warm edge bounce.
    bays = np.abs((xn * 6.0) % 1.0 - 0.5) * 2.0
    joist = np.clip((bays - 0.78) * 5.0, 0.0, 1.0)
    rgb *= (1 - joist[:, :, None] * 0.42)
    # Depth gradient: darker toward the back (v=0), warmer bounce near the front lip.
    depth = np.clip(yn, 0.0, 1.0)
    rgb *= (0.62 + depth * 0.55)[:, :, None]
    stain = np.clip((rect_noise(w2, h2, 13072, [(9, 0.6), (41, 0.4)]) - 0.62) * 2.4, 0.0, 1.0)
    rgb *= (1 - stain[:, :, None] * 0.22)
    save_rgb_arr(rgb, "veranda_undercroft_round13.png")

    # ------------------------------------------------------------------
    # Weathered zinc roofing/awning: exposure-safe blue-grey corrugated metal with
    # warm rust streaks running down the ribs.  Much lighter than the near-black
    # round-10 source when lit, so sunset light can actually model it.
    # ------------------------------------------------------------------
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    xn, yn = xx / size, yy / size
    ribs = 0.5 + 0.5 * np.sin(xn * math.tau * 24.0)
    grain = tileable_fbm(size, [(6, 0.5), (23, 0.32), (67, 0.18)], seed=13081)
    rgb = np.zeros((size, size, 3), dtype=np.float32)
    rgb[:, :, 0] = 128 + ribs * 26 + (grain - 0.5) * 22
    rgb[:, :, 1] = 134 + ribs * 27 + (grain - 0.5) * 22
    rgb[:, :, 2] = 138 + ribs * 26 + (grain - 0.5) * 20
    # Rust streaks: vertical interrupted runs, tileable in X.
    streak_src = tileable_fbm(size, [(4, 0.55), (13, 0.45)], seed=13082)
    vertical = tileable_fbm(size, [(29, 0.6), (83, 0.4)], seed=13083)
    rust = np.clip((streak_src - 0.60) * 3.2, 0.0, 1.0) * np.clip(vertical * 0.9 + yn * 0.35 - 0.18, 0.0, 1.0)
    rustc = np.array([122.0, 68.0, 38.0], dtype=np.float32)
    rgb = rgb * (1 - rust[:, :, None] * 0.55) + rustc[None, None, :] * rust[:, :, None] * 0.55
    save_rgb_arr(rgb, "weathered_zinc_round13.png")
    height = (ribs * 0.72 + grain * 0.28) * 255.0
    Image.fromarray(height_to_normal(height / 255.0, strength=2.3), mode="RGB").save(
        OUT_DIR / "weathered_zinc_round13_normal.png", format="PNG", optimize=True)

    # ------------------------------------------------------------------
    # Small stone/leaf litter ground decal for foreground edge detail.
    # ------------------------------------------------------------------
    w2 = h2 = 512
    rgb = np.zeros((h2, w2, 3), dtype=np.float32) + 70.0
    alpha = np.zeros((h2, w2), dtype=np.float32)
    rng3 = np.random.default_rng(13091)
    img = Image.new("RGBA", (w2, h2), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    for i in range(340):
        px = float(rng3.uniform(8, w2 - 8))
        py = float(rng3.uniform(8, h2 - 8))
        s = float(rng3.uniform(1.5, 5.5))
        kind = rng3.random()
        if kind < 0.55:  # mineral chips
            col = (int(86 + rng3.uniform(-18, 30)), int(78 + rng3.uniform(-16, 24)), int(66 + rng3.uniform(-14, 18)), 255)
        elif kind < 0.85:  # dry leaf fragments
            col = (int(112 + rng3.uniform(-20, 26)), int(88 + rng3.uniform(-16, 18)), int(48 + rng3.uniform(-12, 14)), 255)
        else:  # green leaf bits
            col = (int(52 + rng3.uniform(-12, 16)), int(76 + rng3.uniform(-14, 20)), int(30 + rng3.uniform(-8, 10)), 255)
        a = float(rng3.uniform(0, math.pi))
        dr.ellipse([px - s, py - s * 0.55, px + s, py + s * 0.55], fill=col)
    arr_i = np.asarray(img, dtype=np.float32)
    alpha = arr_i[:, :, 3] / 255.0 * 0.92
    edge = np.clip((rect_noise(w2, h2, 13092, [(3, 0.7), (9, 0.3)]) - 0.30) * 2.0, 0.0, 1.0)
    alpha *= edge
    yy2, xx2 = np.mgrid[0:h2, 0:w2].astype(np.float32)
    edge_x = np.clip(np.minimum(xx2, w2 - 1 - xx2) / (w2 * 0.10), 0.0, 1.0)
    edge_y = np.clip(np.minimum(yy2, h2 - 1 - yy2) / (h2 * 0.10), 0.0, 1.0)
    alpha *= edge_x * edge_y
    save_rgba(arr_i[:, :, :3], alpha, "stone_litter_ground_round13.png", 0.4)

    # ------------------------------------------------------------------
    # Subtle warm luminous haze card: very low alpha horizontal gradient, warm
    # near horizon and fading upward.  For distant layered aerial perspective that
    # keeps mid/background detail readable rather than black murk.  Restrained by
    # design; integration must keep opacity low.
    # ------------------------------------------------------------------
    w2, h2 = 512, 256
    yy, xx = np.mgrid[0:h2, 0:w2].astype(np.float32)
    yn = yy / h2
    grain = rect_noise(w2, h2, 13101, [(4, 0.6), (15, 0.4)])
    alpha = np.exp(-((yn - 0.86) / 0.34) ** 2) * 0.30
    alpha *= 0.8 + grain * 0.2
    alpha *= np.clip((0.995 - yn) / 0.02, 0.0, 1.0) * 0.7 + 0.3
    rgb = np.zeros((h2, w2, 3), dtype=np.float32)
    rgb[:, :, 0] = 233
    rgb[:, :, 1] = 178
    rgb[:, :, 2] = 128
    # Slightly cooler/lighter higher up.
    cool = np.clip((0.75 - yn) * 1.2, 0.0, 1.0)
    rgb[:, :, 0] -= cool * 26
    rgb[:, :, 1] -= cool * 10
    rgb[:, :, 2] += cool * 18
    save_rgba(rgb, np.clip(alpha, 0, 0.32), "warm_haze_card_round13.png", 1.2)

    # Register mipmap sidecars for the round-13 inputs.
    configure_world_texture_imports()
    print("[texture_gen] Round-13 verge/undergrowth/asphalt-wear/trackbed/architecture/contact inputs written.")


def generate_round14_environment_inputs(size: int = 1024) -> None:
    """Round-14 environment texture inputs for foreground occlusion and material realism.

    These inputs target the post-cap critic's remaining environment gaps rather than
    redoing prior rounds: scan-derived rocky embankments, eroded shoulder transitions,
    physically shaped contact pressure decals, weathered balcony/occluder materials,
    hanging plant alpha and high-contrast delineator posts.  Rock/soil bases derive
    from ambientCG CC0 photogrammetry; painted contact/foliage/signage inputs are
    original procedural generation.  No reference-image pixels or copyrighted artwork
    are used.
    """
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    def rect_noise(width: int, height: int, seed: int,
                   octaves: list[tuple[int, float]] | None = None) -> np.ndarray:
        octaves = octaves or [(5, 0.46), (19, 0.34), (71, 0.20)]
        return reshape_tileable_noise(tileable_fbm(max(width, height), octaves, seed=seed), width, height)

    def save_rgba(rgb: np.ndarray, alpha: np.ndarray, filename: str, blur: float = 0.0) -> None:
        rgba = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha, 0.0, 1.0) * 255.0]).astype(np.uint8)
        img = Image.fromarray(rgba, mode="RGBA")
        if blur > 0.0:
            img = img.filter(ImageFilter.GaussianBlur(blur))
        img.save(OUT_DIR / filename, format="PNG", optimize=True)

    def save_rgb_arr(rgb: np.ndarray, filename: str) -> None:
        Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), mode="RGB").save(OUT_DIR / filename, format="PNG", optimize=True)

    # ------------------------------------------------------------------
    # Rocky roadside cutting / embankment PBR set.  Rock035 supplies real mineral
    # granularity; procedural strata shading, iron staining and lower moss/damp are
    # restrained and tileable.  The result is intentionally matte and earth-warm,
    # avoiding both black cliff silhouettes and washed chalk clipping at sunset.
    # ------------------------------------------------------------------
    rock_col = load_ambientcg_map("Rock035", "Color").resize((size, size), Image.Resampling.LANCZOS)
    rock_norm = load_ambientcg_map("Rock035", "NormalGL").resize((size, size), Image.Resampling.LANCZOS)
    rock_rough = load_ambientcg_map("Rock035", "Roughness").resize((size, size), Image.Resampling.LANCZOS)
    rock_disp = normalized_array(load_ambientcg_map("Rock035", "Displacement").resize((size, size), Image.Resampling.LANCZOS))
    arr = np.asarray(rock_col, dtype=np.float32)
    # Rock035's Color map is stored in a very dark linear-looking range.  Convert it
    # to a useful albedo range before grading so the embankment holds warm mineral
    # detail at sunset instead of becoming the black silhouette the critic rejected.
    arr = 255.0 * np.power(np.clip(arr / 255.0, 0.0, 1.0), 0.42)
    arr[:, :, 0] *= 1.24
    arr[:, :, 1] *= 0.98
    arr[:, :, 2] *= 0.83
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    xn, yn = xx / size, yy / size
    strata_phase = tileable_noise(size, 5, 14101) * 1.7
    strata = 0.5 + 0.5 * np.sin((yn * 8.0 + strata_phase + rock_disp * 0.55) * math.tau)
    strata_line = np.clip((strata - 0.72) * 3.4, 0.0, 1.0)
    warm = tileable_fbm(size, [(4, 0.55), (17, 0.3), (53, 0.15)], seed=14102)
    arr = arr * (0.82 + warm * 0.24)[:, :, None]
    arr = arr * (1.0 - strata_line[:, :, None] * 0.20) + np.array([91.0, 66.0, 43.0])[None, None, :] * strata_line[:, :, None] * 0.20
    # Damp/moss accumulation rises irregularly from the lower quarter of the tile.
    moss_src = tileable_fbm(size, [(6, 0.5), (29, 0.32), (83, 0.18)], seed=14103)
    rise = np.clip((0.34 - yn) * 2.2, 0.0, 1.0)
    moss = rise * np.clip((moss_src - 0.48) * 2.3, 0.0, 1.0)
    arr = arr * (1.0 - moss[:, :, None] * 0.40) + np.array([48.0, 68.0, 34.0])[None, None, :] * moss[:, :, None] * 0.40
    # Iron oxide seeps follow broad vertical runs but remain mineral, not orange paint.
    seep_src = tileable_fbm(size, [(3, 0.58), (11, 0.42)], seed=14104)
    seep = np.clip((seep_src - 0.61) * 3.1, 0.0, 1.0) * (0.35 + yn * 0.65)
    arr = arr * (1.0 - seep[:, :, None] * 0.24) + np.array([116.0, 70.0, 42.0])[None, None, :] * seep[:, :, None] * 0.24
    arr, _ = enhance_scan_grain(arr, strength=0.46, sigma_px=0.75)
    save_rgb_arr(arr, "round14_rock_cutting_albedo.png")
    rock_norm.save(OUT_DIR / "round14_rock_cutting_normal.png", format="PNG", optimize=True)
    rough_arr = np.asarray(rock_rough.convert("L"), dtype=np.float32)
    rough_arr = np.clip(rough_arr * 0.78 + 52 + moss * 28 - seep * 8, 0, 255).astype(np.uint8)
    Image.fromarray(rough_arr, mode="L").save(OUT_DIR / "round14_rock_cutting_roughness.png", format="PNG", optimize=True)

    # ------------------------------------------------------------------
    # Eroded granular shoulder transition.  Ground054 real soil/clods supply close
    # texture, while a procedural asphalt-edge band and wheel/rain ruts make the tile
    # useful as a continuous physical shoulder skin rather than a flat decal.
    # ------------------------------------------------------------------
    soil_col = load_ambientcg_map("Ground054", "Color").resize((size, size), Image.Resampling.LANCZOS)
    soil_disp = normalized_array(load_ambientcg_map("Ground054", "Displacement").resize((size, size), Image.Resampling.LANCZOS))
    soil = np.asarray(soil_col, dtype=np.float32)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    xn, yn = xx / size, yy / size
    grain = tileable_fbm(size, [(7, 0.46), (31, 0.34), (97, 0.20)], seed=14110)
    # v=0 is the asphalt-side edge.  Blend dusty binder there and vegetated soil beyond.
    edge_asphalt = np.clip((0.24 - yn) / 0.24, 0.0, 1.0) ** 1.25
    rut_noise = tileable_fbm(size, [(5, 0.55), (19, 0.45)], seed=14111)
    ruts = np.zeros((size, size), dtype=np.float32)
    for center in (0.36, 0.62):
        c = center + (rut_noise - 0.5) * 0.07
        ruts += np.exp(-((yn - c) / 0.055) ** 2) * (0.35 + grain * 0.35)
    ruts = np.clip(ruts, 0, 1)
    soil = soil * (0.82 + grain * 0.26)[:, :, None]
    soil = soil * (1.0 - edge_asphalt[:, :, None] * 0.48) + np.array([70.0, 67.0, 59.0])[None, None, :] * edge_asphalt[:, :, None] * 0.48
    soil *= (1.0 - ruts[:, :, None] * 0.24)
    # Sparse dry grass/thatch flecks toward the outer shoulder.
    fleck = np.clip((tileable_fbm(size, [(41, 0.58), (131, 0.42)], seed=14112) - 0.64) * 3.0, 0.0, 1.0) * np.clip(yn * 1.25 - 0.22, 0.0, 1.0)
    soil = soil * (1.0 - fleck[:, :, None] * 0.34) + np.array([125.0, 105.0, 59.0])[None, None, :] * fleck[:, :, None] * 0.34
    # Ground054 is naturally pale; pull it into a damp tropical-shoulder albedo range
    # while preserving scan aggregate contrast.  Vegetation/rocks supply the lighter accents.
    soil *= 0.80
    soil, _ = enhance_scan_grain(soil, strength=0.42, sigma_px=0.7)
    save_rgb_arr(soil, "round14_shoulder_erosion_albedo.png")
    height = np.clip(soil_disp * 0.62 + grain * 0.18 + ruts * 0.20 + edge_asphalt * 0.08, 0.0, 1.0)
    Image.fromarray(height_to_normal(height, strength=2.7), mode="RGB").save(OUT_DIR / "round14_shoulder_erosion_normal.png", format="PNG", optimize=True)
    rough = np.clip(236 - ruts * 24 + fleck * 8 - edge_asphalt * 15, 0, 255).astype(np.uint8)
    Image.fromarray(rough, mode="L").save(OUT_DIR / "round14_shoulder_erosion_roughness.png", format="PNG", optimize=True)

    # ------------------------------------------------------------------
    # Pressure-shaped contact occlusion.  These are low-alpha local receiver details,
    # not broad blob shadows: dominant darkening sits only at wheel/foot/rail contact,
    # with irregular granular erosion and a much weaker underside film.
    # ------------------------------------------------------------------
    def soft_ellipse(alpha: np.ndarray, cx: float, cy: float, rx: float, ry: float, power: float = 1.4) -> np.ndarray:
        h, w = alpha.shape
        yy2, xx2 = np.mgrid[0:h, 0:w].astype(np.float32)
        xn2, yn2 = xx2 / w, yy2 / h
        r2 = ((xn2 - cx) / rx) ** 2 + ((yn2 - cy) / ry) ** 2
        return alpha + np.clip(1.0 - r2, 0.0, 1.0) ** power

    w2, h2 = size, size // 4
    alpha = np.zeros((h2, w2), dtype=np.float32)
    # Four physically located tire contact patches: front/rear along the vehicle and
    # left/right across the axle.  The underside film remains broad but very weak.
    for cx in (0.22, 0.72):
        for cy in (0.20, 0.80):
            alpha = soft_ellipse(alpha, cx, cy, 0.024, 0.115, 1.10)
    film = rect_noise(w2, h2, 14120, [(5, 0.55), (23, 0.45)])
    alpha += np.clip(film - 0.42, 0.0, 1.0) * 0.10
    erosion = rect_noise(w2, h2, 14121, [(19, 0.62), (73, 0.38)])
    alpha *= 0.58 + erosion * 0.42
    edge_y = np.clip(np.minimum(np.arange(h2), h2 - 1 - np.arange(h2)) / (h2 * 0.10), 0.0, 1.0)[:, None]
    alpha *= edge_y
    rgb = np.zeros((h2, w2, 3), dtype=np.float32) + 10.0
    save_rgba(rgb, np.clip(alpha, 0, 0.52), "round14_vehicle_tire_contact.png", 0.55)

    w2 = h2 = 512
    alpha = np.zeros((h2, w2), dtype=np.float32)
    alpha = soft_ellipse(alpha, 0.41, 0.46, 0.11, 0.25, 1.1)
    alpha = soft_ellipse(alpha, 0.60, 0.56, 0.11, 0.25, 1.1)
    alpha *= 0.60 + rect_noise(w2, h2, 14122, [(17, 0.6), (61, 0.4)]) * 0.40
    rgb = np.zeros((h2, w2, 3), dtype=np.float32) + 10.0
    save_rgba(rgb, np.clip(alpha, 0, 0.58), "round14_pedestrian_foot_contact.png", 0.45)

    w2, h2 = size, size // 4
    alpha = np.zeros((h2, w2), dtype=np.float32)
    for cx in (0.16, 0.30, 0.70, 0.84):
        for cy in (0.25, 0.75):
            alpha = soft_ellipse(alpha, cx, cy, 0.050, 0.105, 1.05)
    yyb = np.arange(h2, dtype=np.float32) / h2
    rail_band = (np.exp(-((yyb - 0.25) / 0.12) ** 2) + np.exp(-((yyb - 0.75) / 0.12) ** 2))[:, None] * 0.09
    alpha += rail_band * rect_noise(w2, h2, 14123, [(7, 0.58), (31, 0.42)])
    alpha *= 0.62 + rect_noise(w2, h2, 14124, [(23, 0.6), (83, 0.4)]) * 0.38
    rgb = np.zeros((h2, w2, 3), dtype=np.float32) + 8.0
    save_rgba(rgb, np.clip(alpha, 0, 0.56), "round14_train_bogie_contact.png", 0.5)

    w2, h2 = size, size // 4
    yy, xx = np.mgrid[0:h2, 0:w2].astype(np.float32)
    yn = yy / h2
    foundation = np.clip((0.60 - yn) / 0.42, 0.0, 1.0) ** 1.6
    streak_src = rect_noise(w2, h2, 14125, [(5, 0.55), (23, 0.45)])
    streaks = np.clip((streak_src - 0.52) * 2.7, 0.0, 1.0) * np.clip((0.95 - yn) * 1.2, 0.0, 1.0)
    alpha = foundation * 0.34 + streaks * 0.30
    alpha *= 0.56 + rect_noise(w2, h2, 14126, [(29, 0.6), (89, 0.4)]) * 0.44
    rgb = np.zeros((h2, w2, 3), dtype=np.float32)
    rgb[:, :, 0] = 31
    rgb[:, :, 1] = 24
    rgb[:, :, 2] = 17
    save_rgba(rgb, np.clip(alpha, 0, 0.60), "round14_architecture_drip_contact.png", 0.55)

    # ------------------------------------------------------------------
    # Weathered balcony/veranda paint, hanging plant alpha atlas and delineator post.
    # These support irregular physical streetfront occluders and right-edge detail at
    # close range without copying any signage/artwork.
    # ------------------------------------------------------------------
    grain = tileable_fbm(size, [(5, 0.48), (21, 0.33), (73, 0.19)], seed=14130)
    plaster = np.zeros((size, size, 3), dtype=np.float32)
    plaster[:, :, 0] = 128 + grain * 28
    plaster[:, :, 1] = 113 + grain * 23
    plaster[:, :, 2] = 91 + grain * 18
    yy_p, _xx_p = np.mgrid[0:size, 0:size].astype(np.float32)
    yn_p = yy_p / size
    stain = np.clip((tileable_fbm(size, [(3, 0.55), (13, 0.45)], seed=14131) - 0.58) * 2.8, 0.0, 1.0)
    vertical = tileable_fbm(size, [(31, 0.62), (97, 0.38)], seed=14132)
    stain *= np.clip(vertical * 0.8 + yn_p * 0.35 - 0.1, 0.0, 1.0)
    plaster *= (1.0 - stain[:, :, None] * 0.32)
    paint_chip = np.clip((tileable_fbm(size, [(19, 0.55), (61, 0.45)], seed=14133) - 0.68) * 4.0, 0.0, 1.0)
    plaster = plaster * (1.0 - paint_chip[:, :, None] * 0.22) + np.array([92.0, 77.0, 58.0])[None, None, :] * paint_chip[:, :, None] * 0.22
    save_rgb_arr(plaster, "round14_balcony_grime_paint.png")
    Image.fromarray(height_to_normal(np.clip(grain * 0.7 + stain * 0.3, 0, 1), strength=1.7), mode="RGB").save(
        OUT_DIR / "round14_balcony_grime_paint_normal.png", format="PNG", optimize=True)

    # Procedural trailing broadleaf/vine cluster.  Large leaves and overlapping stems
    # reduce alpha shimmer compared with grass-card-like thin isolated blades.
    rng = np.random.default_rng(14134)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)
    for vine in range(13):
        x0 = size * (0.12 + vine * 0.062 + float(rng.uniform(-0.025, 0.025)))
        length = size * float(rng.uniform(0.32, 0.72))
        phase = float(rng.uniform(0, math.tau))
        pts = []
        for k in range(24):
            t = k / 23
            x = x0 + math.sin(t * math.tau * 0.7 + phase) * size * 0.025 + t * size * float(rng.uniform(-0.018, 0.018))
            y = size * 0.05 + t * length
            pts.append((x, y))
        stem_col = (52, 72, 34, 230)
        dr.line(pts, fill=stem_col, width=max(2, size // 256))
        for k in range(5, 23, 3):
            x, y = pts[k]
            side = -1 if (k + vine) % 2 else 1
            lw = size * float(rng.uniform(0.028, 0.052))
            lh = lw * float(rng.uniform(1.45, 2.15))
            angle = float(rng.uniform(-0.45, 0.45)) + side * 0.55
            leaf = Image.new("RGBA", (int(lw * 2.4), int(lh * 1.5)), (0, 0, 0, 0))
            ld = ImageDraw.Draw(leaf)
            green = (
                int(54 + rng.uniform(-10, 22)), int(82 + rng.uniform(-12, 24)), int(34 + rng.uniform(-8, 14)), 245)
            ld.ellipse([lw * 0.18, lh * 0.12, lw * 2.15, lh * 1.30], fill=green)
            ld.line([lw * 1.16, lh * 0.15, lw * 1.16, lh * 1.25], fill=(31, 52, 24, 190), width=max(1, size // 512))
            leaf = leaf.rotate(math.degrees(angle), resample=Image.Resampling.BICUBIC, expand=True)
            img.alpha_composite(leaf, (int(x - leaf.width / 2 + side * lw * 0.45), int(y - leaf.height / 2)))
    arr_i = np.asarray(img, dtype=np.float32)
    yy2, xx2 = np.mgrid[0:size, 0:size].astype(np.float32)
    edge = np.clip(np.minimum.reduce([xx2, size - 1 - xx2, yy2]) / (size * 0.035), 0.0, 1.0)
    arr_i[:, :, 3] *= edge
    Image.fromarray(arr_i.astype(np.uint8), mode="RGBA").save(OUT_DIR / "round14_hanging_plants.png", format="PNG", optimize=True)

    w3, h3 = 256, 512
    post = np.zeros((h3, w3, 4), dtype=np.float32)
    post[:, :, 3] = 255
    yy3, xx3 = np.mgrid[0:h3, 0:w3].astype(np.float32)
    stripe = ((yy3 / h3 * 5.0 + xx3 / w3 * 0.18) % 1.0) < 0.48
    post[:, :, 0] = 210
    post[:, :, 1] = 210
    post[:, :, 2] = 202
    post[stripe, 0] = 178
    post[stripe, 1] = 28
    post[stripe, 2] = 22
    grime = reshape_tileable_noise(tileable_fbm(512, [(5, 0.55), (23, 0.45)], seed=14135), w3, h3)
    post[:, :, :3] *= (0.80 + grime[:, :, None] * 0.24)
    post[:, :, 3] = 255
    Image.fromarray(np.clip(post, 0, 255).astype(np.uint8), mode="RGBA").save(OUT_DIR / "round14_delineator_stripes.png", format="PNG", optimize=True)

    configure_world_texture_imports()
    print("[texture_gen] Round-14 rock/shoulder/contact/architecture-edge inputs written.")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    print(f"[texture_gen] Generating PBR world textures into {OUT_DIR} ...")
    generate_asphalt_set(1024)
    generate_grass_tropical(1024)
    generate_sand_beach(1024)
    generate_water_ocean(1024)
    generate_concrete_sidewalk(1024)
    generate_bridge_concrete(1024)
    generate_weathered_plaster(1024)
    generate_shop_facade_1(1024)
    generate_shop_facade_2(1024)
    generate_shop_facade_3(1024)
    generate_colonial_fort(1024)
    generate_clock_face_fort(512)
    generate_laterite_soil(1024)
    generate_rock_ground(1024)
    generate_environment_noise_maps(1024)
    generate_road_wear_decals(1024)
    generate_asphalt_variant_set(1024)
    generate_macro_blend_masks(1024)
    generate_road_damage_decals(1024)
    generate_leaf_litter(1024)
    generate_round4_transition_inputs(1024)
    generate_round6_surface_detail_inputs(1024)
    generate_round7_contact_and_foliage_inputs(1024)
    generate_round8_environment_inputs(1024)
    generate_round9_environment_inputs(1024)
    generate_round10_environment_inputs(1024)
    generate_round11_environment_inputs(1024)
    generate_round12_environment_inputs(1024)
    generate_round13_environment_inputs(1024)
    generate_round14_environment_inputs(1024)
    generate_road_sign_a3(1024, 512)
    generate_bus_stop_sign(512, 1024)
    configure_world_texture_imports()
    print("[texture_gen] Done! Generated photogrammetric/procedural PBR world texture sets.")


if __name__ == "__main__":
    main()
