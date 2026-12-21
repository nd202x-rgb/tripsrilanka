#!/usr/bin/env python3
"""Round-10/11 material/normal correction for the rigged Bajaj RE tuk-tuk.

The playable tuk-tuk GLB already has the correct Wheel_F/Wheel_RL/Wheel_RR and
SteeringWheel contract, but it was exported without NORMAL attributes and with
very clean poster-like livery/paint response.  This converter preserves the
scene hierarchy while regenerating normals, baking MikkTSpace tangents, and
adding original procedural paint/canvas wear directly to the embedded textures.
No external or copyrighted artwork is used.
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pygltflib
import trimesh
from PIL import Image, ImageDraw, ImageFilter

REPO_ROOT = Path(__file__).resolve().parent.parent
MODEL = REPO_ROOT / "assets" / "models" / "vehicles" / "bajaj_re_tuktuk.glb"


def srgb01_to_linear(v: float) -> float:
    v = max(0.0, min(1.0, float(v)))
    return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4


def linear_rgb255(rgb: tuple[int, int, int], alpha: float = 1.0) -> list[float]:
    return [srgb01_to_linear(c / 255.0) for c in rgb] + [alpha]


def _weather_livery(img: Image.Image) -> Image.Image:
    """Bind the flat red/yellow taxi print into aged painted metal/vinyl."""
    rng = np.random.default_rng(729110)
    w, h = img.size
    arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)

    coarse_src = rng.normal(0.0, 1.0, (48, 64)).astype(np.float32)
    coarse_img = Image.fromarray(np.clip(coarse_src * 26 + 128, 0, 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR)
    coarse = (np.asarray(coarse_img).astype(np.float32) - 128.0) / 26.0
    fine = rng.normal(0.0, 1.0, (h, w)).astype(np.float32)
    # Fibreglass/paint grain and brushed horizontal clearcoat variation.  Keep
    # the channel means unchanged so this is texture detail, not a global grade.
    before_mean = arr.mean(axis=(0, 1), keepdims=True)
    arr += coarse[:, :, None] * 5.2 + fine[:, :, None] * 1.65
    arr += (np.sin(yy * .19 + coarse * .35) * 2.4)[:, :, None]
    arr -= arr.mean(axis=(0, 1), keepdims=True) - before_mean

    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    luma = r * .2126 + g * .7152 + b * .0722
    red = (r > 105.0) & (r > g * 1.65) & (r > b * 1.50)
    yellow = (r > 145.0) & (g > 105.0) & (b < 90.0)
    green = (g > r * 1.25) & (g > b * 1.18) & (g > 55.0)
    if np.any(red):
        med = max(1.0, float(np.median(luma[red])))
        shade = np.clip(luma / med, .72, 1.18)
        target = np.array((166.0, 24.0, 28.0), dtype=np.float32)
        arr[red] = arr[red] * .42 + target[None, :] * shade[red][:, None] * .58
    if np.any(yellow):
        med = max(1.0, float(np.median(luma[yellow])))
        shade = np.clip(luma / med, .76, 1.13)
        target = np.array((184.0, 132.0, 24.0), dtype=np.float32)
        arr[yellow] = arr[yellow] * .52 + target[None, :] * shade[yellow][:, None] * .48
    if np.any(green):
        # Slightly olive the green band so it reads as painted trim rather than
        # a saturated vector stripe floating over the body.
        arr[green, 0] += 7.0
        arr[green, 1] -= 5.0
        arr[green, 2] += 2.0

    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    draw = ImageDraw.Draw(out, "RGBA")
    # Restrained wash streaks, edge chips and pin scratches.  They are sparse
    # enough not to destroy the original procedural taxi lettering/decoration.
    for _ in range(56):
        x = int(rng.integers(8, w - 8))
        y0 = int(rng.integers(300, 760))
        length = int(rng.integers(35, 210))
        width = int(rng.integers(1, 3))
        alpha = int(rng.integers(8, 22))
        draw.line([(x, y0), (x + int(rng.integers(-4, 5)), min(h - 1, y0 + length))], fill=(38, 28, 20, alpha), width=width)
    for _ in range(150):
        x = int(rng.integers(5, w - 5))
        y = int(rng.integers(430, h - 8))
        rw = float(rng.uniform(.55, 1.9))
        rh = float(rng.uniform(.45, 1.35))
        draw.ellipse([x - rw, y - rh, x + rw, y + rh], fill=(32, 24, 18, int(rng.integers(20, 52))))
        if rng.random() < .28:
            draw.point((x + 1, y), fill=(214, 204, 184, 70))
    # Lower texture rows correspond to the lower body/black skirt in the authored
    # UV layout.  Add warm dust accumulation there rather than uniformly dirtying
    # signage across the whole side.
    arr2 = np.asarray(out, dtype=np.float32)
    dust_zone = np.clip((yy / max(1.0, h - 1.0) - .66) / .34, 0.0, 1.0) ** 1.35
    irregular = np.clip(.55 + coarse * .32 + fine * .08, 0.0, 1.0)
    alpha = dust_zone * irregular * .22
    dust = np.array((91.0, 70.0, 45.0), dtype=np.float32)
    arr2 = arr2 * (1.0 - alpha[:, :, None]) + dust[None, None, :] * alpha[:, :, None]
    out = Image.fromarray(np.clip(arr2, 0, 255).astype(np.uint8), "RGB")
    return out.filter(ImageFilter.UnsharpMask(radius=1.25, percent=28, threshold=4))


def _enhance_canopy(img: Image.Image) -> Image.Image:
    """Increase woven canopy depth and matte cloth/vinyl variation."""
    rng = np.random.default_rng(8102)
    w, h = img.size
    arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # Broad sag/fold shading plus fine fibre irregularity.  Existing stitch
    # lines remain intact; the additions are low-amplitude and non-chromatic.
    folds = np.sin(xx / w * np.pi * 5.0 + .55) * 5.5 + np.sin((xx + yy * .24) / w * np.pi * 11.0) * 2.6
    coarse_src = rng.normal(0.0, 1.0, (32, 32)).astype(np.float32)
    coarse_img = Image.fromarray(np.clip(coarse_src * 18 + 128, 0, 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR)
    coarse = (np.asarray(coarse_img).astype(np.float32) - 128.0) / 18.0
    arr += (folds + coarse * 5.8 + rng.normal(0.0, 1.7, (h, w)))[:, :, None]
    # Slight warm-grey aged canvas rather than idealized black plastic.
    arr[:, :, 0] += 3.2
    arr[:, :, 1] += 2.4
    arr[:, :, 2] += 1.2
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    return out.filter(ImageFilter.UnsharpMask(radius=1.0, percent=22, threshold=4))


def _enhance_seat(img: Image.Image) -> Image.Image:
    arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    rng = np.random.default_rng(4119)
    arr += rng.normal(0.0, 1.3, arr.shape[:2] + (1,))
    # Reduce vinyl-like saturation slightly while retaining the red diamond upholstery.
    luma = arr[:, :, 0] * .2126 + arr[:, :, 1] * .7152 + arr[:, :, 2] * .0722
    arr = arr * .90 + luma[:, :, None] * .10
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def _paint_micro_maps(size: tuple[int, int]) -> tuple[Image.Image, Image.Image]:
    """Original normal/ORM microstructure for painted fibreglass tuk-tuk panels.

    The round-10 converter corrected albedo and scalar factors, but the broad
    red/yellow body still had perfectly smooth tangent-space response.  These
    deterministic companion maps encode fine orange-peel paint, faint horizontal
    brushing, edge/lower dust roughness and non-metallic dielectric response.
    They contain no external artwork and use exactly the same UVs as the livery.
    """
    w, h = size
    rng = np.random.default_rng(921111)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    coarse_src = rng.normal(0.0, 1.0, (40, 64)).astype(np.float32)
    coarse_img = Image.fromarray(np.clip(coarse_src * 20 + 128, 0, 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR)
    coarse = (np.asarray(coarse_img).astype(np.float32) - 128.0) / 20.0
    fine_x = rng.normal(0.0, 1.0, (h, w)).astype(np.float32)
    fine_y = rng.normal(0.0, 1.0, (h, w)).astype(np.float32)
    brush = np.sin(yy * .31 + coarse * .6)
    nx = 128.0 + coarse * 4.4 + fine_x * 2.0
    ny = 128.0 + brush * 3.1 + fine_y * 1.7
    nrm = np.zeros((h, w, 3), dtype=np.uint8)
    nrm[:, :, 0] = np.clip(nx, 0, 255).astype(np.uint8)
    nrm[:, :, 1] = np.clip(ny, 0, 255).astype(np.uint8)
    nrm[:, :, 2] = 255

    vfrac = yy / max(1.0, h - 1.0)
    rough = .48 + coarse * .045 + fine_x * .012 + np.clip((vfrac - .58) / .42, 0.0, 1.0) * .14
    occlusion = 235.0 - np.clip((vfrac - .58) / .42, 0.0, 1.0) * 22.0 - np.clip(coarse, 0.0, None) * 5.0
    orm = np.zeros((h, w, 3), dtype=np.uint8)
    orm[:, :, 0] = np.clip(occlusion, 185, 255).astype(np.uint8)
    orm[:, :, 1] = np.clip(rough * 255.0, 0, 255).astype(np.uint8)
    orm[:, :, 2] = np.clip((.045 + coarse * .012) * 255.0, 0, 255).astype(np.uint8)
    return Image.fromarray(nrm, "RGB"), Image.fromarray(orm, "RGB")


def _patch_materials(path: Path) -> None:
    gltf = pygltflib.GLTF2().load(str(path))
    for mat in gltf.materials:
        if mat.pbrMetallicRoughness is None:
            mat.pbrMetallicRoughness = pygltflib.PbrMetallicRoughness()
        pbr = mat.pbrMetallicRoughness
        name = mat.name or ""
        if name in {"TukTukRedPaint", "TukTukLivery"}:
            # Dielectric painted fibreglass/metal with a satin clearcoat.  The
            # old .28-metal/.24-roughness response read as smooth toy plastic.
            if pbr.metallicRoughnessTexture is not None and name == "TukTukLivery":
                pbr.metallicFactor = 1.0
                pbr.roughnessFactor = 1.0
            else:
                pbr.metallicFactor = .07 if name == "TukTukLivery" else .12
                pbr.roughnessFactor = .43 if name == "TukTukLivery" else .38
            if name == "TukTukRedPaint":
                pbr.baseColorFactor = linear_rgb255((154, 18, 22))
        elif name == "WindshieldGlass":
            # Blue-green laminated glass: visible as a separate reflective layer
            # but transparent enough for the handlebar/driver cockpit view.
            pbr.baseColorFactor = [srgb01_to_linear(.10), srgb01_to_linear(.20), srgb01_to_linear(.25), .22]
            pbr.metallicFactor = 0.0
            pbr.roughnessFactor = .038
            mat.alphaMode = "BLEND"
            mat.doubleSided = True
        elif name == "CanvasCanopy":
            pbr.metallicFactor = 0.0
            pbr.roughnessFactor = .96
        elif name == "TukTukSeatCushion":
            pbr.metallicFactor = 0.0
            pbr.roughnessFactor = .86
        elif name in {"Chrome", "SteelRimSilver"}:
            pbr.baseColorFactor = linear_rgb255((164, 174, 184))
            pbr.metallicFactor = .68 if name == "Chrome" else .56
            pbr.roughnessFactor = .27 if name == "Chrome" else .38
        elif name in {"TireRubber", "BlackRubber", "FloorRubberMat"}:
            # Correct solid colors into linear space; this gives readable dark
            # rubber instead of either absolute black or brown-grey plastic.
            pbr.baseColorFactor = linear_rgb255((31, 33, 36))
            pbr.metallicFactor = 0.0
            pbr.roughnessFactor = .90
        elif name == "TubularSteelFrame":
            pbr.baseColorFactor = linear_rgb255((28, 31, 35))
            pbr.metallicFactor = .38
            pbr.roughnessFactor = .58
        elif name == "HubRedGold":
            pbr.metallicFactor = .42
            pbr.roughnessFactor = .39
        if name == "HeadlightEmissive":
            mat.emissiveFactor = [.46, .42, .30]
            pbr.roughnessFactor = .10
        elif name == "AmberLamp":
            mat.emissiveFactor = [.42, .16, .008]
        elif name == "RedTaillight":
            mat.emissiveFactor = [.38, .012, .008]
        elif name == "DashboardFareMeter":
            mat.emissiveFactor = [.46, .50, .46]
    gltf.save(str(path))


def _optimize_and_tangent(raw: Path, final: Path) -> None:
    with tempfile.TemporaryDirectory(prefix="tuktuk_round10_") as td:
        tmp = Path(td)
        optimized = tmp / "optimized.glb"
        tangented = tmp / "tangented.glb"
        subprocess.run([
            "npx", "--yes", "@gltf-transform/cli", "optimize", str(raw), str(optimized),
            "--compress", "false", "--texture-compress", "webp", "--texture-size", "1024",
            "--simplify", "false", "--flatten", "false", "--join", "false",
        ], check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        subprocess.run([
            "npx", "--yes", "@gltf-transform/cli", "tangents", optimized, tangented, "--overwrite",
        ], check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        final.write_bytes(tangented.read_bytes())


def main() -> None:
    scene = trimesh.load(str(MODEL), force="scene")
    changed_textures: set[str] = set()
    processed_materials: set[int] = set()
    for geom in scene.geometry.values():
        material = getattr(getattr(geom, "visual", None), "material", None)
        if material is not None and getattr(material, "baseColorTexture", None) is not None and id(material) not in processed_materials:
            processed_materials.add(id(material))
            name = material.name or ""
            if name == "TukTukLivery":
                material.baseColorTexture = _weather_livery(material.baseColorTexture)
                material.normalTexture, material.metallicRoughnessTexture = _paint_micro_maps(material.baseColorTexture.size)
                # glTF scalar factors multiply the ORM texture.  They remain close
                # to neutral in _patch_materials so the texel-level orange-peel /
                # lower-dust roughness response is not squared away.
                material.metallicFactor = 1.0
                material.roughnessFactor = 1.0
                changed_textures.add(name + "+microNormalORM")
            elif name == "CanvasCanopy":
                material.baseColorTexture = _enhance_canopy(material.baseColorTexture)
                changed_textures.add(name)
            elif name == "TukTukSeatCushion":
                material.baseColorTexture = _enhance_seat(material.baseColorTexture)
                changed_textures.add(name)
        # Force explicit vertex-normal serialization; this is the key flat-shaded
        # toy-plastic repair.  Tangents are generated after export.
        _ = geom.vertex_normals

    with tempfile.TemporaryDirectory(prefix="tuktuk_scene_export_") as td:
        raw = Path(td) / "bajaj_re_tuktuk_raw.glb"
        scene.export(str(raw), file_type="glb")
        _patch_materials(raw)
        _optimize_and_tangent(raw, MODEL)

    gltf = pygltflib.GLTF2().load(str(MODEL))
    primitives = [prim for mesh in gltf.meshes for prim in mesh.primitives]
    names = {node.name or "" for node in gltf.nodes}
    required = {"Wheel_F", "Wheel_RL", "Wheel_RR", "SteeringWheel"}
    missing = required - names
    if missing:
        raise RuntimeError(f"tuk-tuk rig nodes missing after conversion: {sorted(missing)}")
    print(
        "[round10 tuktuk] normals",
        sum(1 for p in primitives if p.attributes.NORMAL is not None),
        "tangents",
        sum(1 for p in primitives if p.attributes.TANGENT is not None),
        "textures",
        sorted(changed_textures),
        "bytes",
        MODEL.stat().st_size,
    )


if __name__ == "__main__":
    main()
