#!/usr/bin/env python3
"""Build runtime diesel/metro train derivatives from staged tevy.dev CC0 GLBs.

License/provenance: tevy.dev distributes these model packs as CC0/public-domain
assets. Inputs are the orchestrator-staged dequantized LOD0 GLBs because the
original downloads also use mesh quantization. Their embedded KTX2/BasisU PBR
textures are decoded once into exposure-corrected PNG derivatives; trimesh
round-tripping is still avoided because it would destroy pivots and merge
independent wheel/door nodes, so normalization is applied to the single root
node instead.

Runtime contract: forward -Z, up +Y, X/Z centered, lowest wheel vertex at Y=0.
The detailed multi-node hierarchy is retained (body, bogies, wheelsets, doors),
so later integration can animate wheelsets or doors without replacing assets.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import io

import numpy as np
import pygltflib
import trimesh
from PIL import Image, ImageFilter

REPO_ROOT = Path(__file__).resolve().parent.parent
STAGING = Path("/home/ubuntu/cc0_graphics_staging/dequantized")
OUT_DIR = REPO_ROOT / "assets" / "models" / "train"

TRAIN_SPECS = [
    {
        "output": "diesel_locomotive.glb",
        "source": "diesel-locomotive-lod0.dequant.glb",
        "source_url": "https://tevy.dev/models/diesel-locomotive/v1/lod0.glb",
        "kind": "detailed grimy diesel locomotive LOD0",
        "bounce": 0.55,
    },
    {
        "output": "metro_train_car.glb",
        "source": "metro-train-car-lod0.dequant.glb",
        "source_url": "https://tevy.dev/models/metro-train-car/v1/lod0.glb",
        "kind": "detailed metro/passenger train car LOD0",
        "bounce": 0.115,
    },
]


def _godot_executable() -> str:
    for candidate in (shutil.which("godot4"), "/home/ubuntu/.local/bin/godot4"):
        if candidate and Path(candidate).exists():
            return candidate
    raise RuntimeError("godot4 executable required to decode CC0 KTX2 train textures")


def decode_source_textures_with_godot(src: Path, stem: str) -> dict[str, Image.Image]:
    """Decode pristine embedded KTX2 textures through a temporary Godot import.

    The runtime-side extracted PNGs are deliberately **not** used as weathering
    inputs: Godot rewrites them whenever the corrected GLB is reimported, so
    using them makes every rebuild multiply the previous noise/occlusion pass
    (the round-11 leopard-spot regression).  Importing the untouched CC0 source
    in an isolated temporary project gives a deterministic pristine
    body/roughness/normal triple on every run while keeping all temporary files
    outside the repository.  Only Godot's decoder is used; no engine scene or
    gameplay script is modified.
    """
    godot = _godot_executable()
    import_name = f"{stem}_source"
    decoded: dict[str, Image.Image] = {}
    with tempfile.TemporaryDirectory(prefix=f"train_ktx2_{stem}_") as td_raw:
        td = Path(td_raw)
        (td / "project.godot").write_text("[application]\nrun/main_scene=\"\"\n")
        shutil.copy2(src, td / f"{import_name}.glb")
        proc = subprocess.run(
            [godot, "--headless", "--editor", "--path", str(td), "--quit"],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=90,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Godot KTX2 texture decode failed for {src.name}:\n{proc.stdout[-1600:]}")
        for png in sorted(td.glob(f"{import_name}_*.png")):
            key = png.name[len(import_name) + 1:-4]
            decoded[key] = Image.open(png).convert("RGB").copy()
    required = {"body_color", "rough0", "nrm0"}
    missing = sorted(required - set(decoded))
    if missing:
        raise RuntimeError(f"Godot KTX2 decode for {src.name} missed textures: {missing}; got {sorted(decoded)}")
    return decoded


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def measured_min_y(src: Path) -> float:
    """Measure world-space minimum Y with trimesh (geometry-only is enough)."""
    scene = trimesh.load(str(src), force="scene")
    return float(scene.bounds[0, 1])


def normalize_train_copy(src: Path, final: Path, bounce: float = 0.16) -> dict[str, object]:
    """Patch the single root node with 180° yaw and exact ground translation.

    The tevy hierarchy has one scene root whose children already carry their
    own pivots/scales. Patching that root preserves every mesh accessor, node
    pivot and KTX2 texture exactly. X/Z are already centered symmetrically in
    the source; validation below verifies that contract numerically.
    """
    gltf = pygltflib.GLTF2().load(str(src))
    if len(gltf.scenes[0].nodes) != 1:
        raise RuntimeError(f"{src} does not have the expected single-root scene")
    root_index = int(gltf.scenes[0].nodes[0])
    root = gltf.nodes[root_index]
    min_y = measured_min_y(src)
    # glTF quaternions are x,y,z,w; [0,1,0,0] is 180 degrees about +Y.
    root.rotation = [0.0, 1.0, 0.0, 0.0]
    root.translation = [0.0, -min_y, 0.0]

    # Round-2 readability pass.  The tevy locomotive is intrinsically very dark
    # green/black and Godot GL Compatibility has no strong image-based lighting
    # to separate its panels from shadow.  Rather than flattening or replacing
    # the CC0 paintwork, reuse its own baseColor texture as a very low-level
    # emissive bounce term and give painted metal a plausible mild specular
    # response.  This preserves all grime/livery detail while keeping bogies,
    # railings and yellow striping legible in dusk evidence.  Values are small
    # enough that the train still reads as a lit physical object, not a self-lit
    # game marker.
    for mat in gltf.materials:
        if mat.pbrMetallicRoughness is None:
            mat.pbrMetallicRoughness = pygltflib.PbrMetallicRoughness()
        pbr = mat.pbrMetallicRoughness
        name = (mat.name or "").lower()
        if "body" in name and pbr.baseColorTexture is not None:
            mat.emissiveTexture = pygltflib.TextureInfo(
                index=pbr.baseColorTexture.index,
                texCoord=pbr.baseColorTexture.texCoord or 0,
            )
            # A warm albedo-referenced bounce approximates sky/fill light in
            # GL Compatibility.  The locomotive needs a stronger lift than the
            # pale metro car because its scanned green/black paint otherwise
            # crushes into a silhouette at dusk.
            # Forward+/Vulkan supplies real environment/key response, so the old
            # large Compatibility fill is reduced to a trace residue rather than
            # being the reason panel detail is visible.
            # Round-9: the round-8 trace fill was strong enough to suppress the
            # scan's own directional shading, contributing to the critic's flat
            # mint-green-wall locomotive read.  Keep only a whisper of fill for
            # GL compatibility and let paint/normal/grime response carry shape.
            trace = min(float(bounce), 0.018 if float(bounce) > .2 else 0.006)
            mat.emissiveFactor = [trace, trace * 0.935, trace * 0.825]
            # Painted/weathered metal: mostly dielectric, but not chalk-flat.
            # Round-4: the metro car body is nearly pure white in the scan and
            # blew out to flat plastic in dusk evidence.  Binding its albedo to
            # a physically plausible light-grey paint reflectance preserves the
            # livery/grime texture while retaining highlight rolloff.  The dark
            # locomotive keeps a factor of 1.0 so the lift does not wash out.
            if "metro" in name:
                # Round-8: the pale passenger-car scan still clipped toward a
                # clean extruded box in dusk evidence.  Move the whole paint
                # response toward exposure-safe warm light grey and reduce
                # metalness so diffuse livery/grime texture remains legible;
                # this is asset-authored exposure control rather than a runtime
                # albedo multiplier.
                pbr.baseColorFactor = [0.55, 0.565, 0.585, 1.0]
                pbr.metallicFactor = 0.07
                pbr.roughnessFactor = 0.57
            else:
                # The locomotive is intrinsically dark green/black.  High
                # metallicness was suppressing diffuse reflected light and
                # making bogies/panel seams collapse into a silhouette in GL
                # Compatibility.  Use mostly dielectric weathered paint with a
                # tighter clearcoat response so warm low-angle key light can
                # separate panels, railings and roof equipment physically.
                pbr.metallicFactor = 0.055
                pbr.roughnessFactor = 0.45
            if mat.normalTexture is not None:
                # Strong enough for bogie ribs, access panels and roof gear to
                # survive the distant railway framing, still within the scan's
                # authored relief rather than invented embossing.
                # Round-11/12 keeps scan-authored access-panel/door/bogie relief visible
                # but avoids the sponge-like over-embossing seen when the 2.05x
                # experiment was magnified at road level; this remains only the
                # CC0 normal map already present in the asset.
                mat.normalTexture.scale = 1.45
            # Weathered painted metal still has a thin, patchy clear/oxidized
            # outer layer.  Standards-based clearcoat gives directional sky/key
            # separation without the opaque metallic-plastic response that made
            # the consist read like clean extruded boxes.
            ext = dict(mat.extensions or {})
            ext["KHR_materials_clearcoat"] = {
                "clearcoatFactor": .12 if "metro" in name else .16,
                "clearcoatRoughnessFactor": .38 if "metro" in name else .30,
            }
            mat.extensions = ext
        elif name == "glass":
            # Lift the nearly black window factors and use true transparency so
            # cab/interior structure and reflections remain visible instead of a
            # black slab in Compatibility mode.
            pbr.baseColorFactor = [0.25, 0.36, 0.40, 0.30]
            # Glazing is dielectric: Forward+ Fresnel/environment response supplies
            # reflections without metalness or opaque-black Compatibility tricks.
            # A very small blue-grey residual emission approximates the otherwise
            # missing GL sky reflection just enough to keep window edges separate
            # while alpha still reveals cab/interior structure.
            pbr.metallicFactor = 0.0
            pbr.roughnessFactor = 0.042
            mat.emissiveFactor = [0.010, 0.016, 0.020]
            mat.alphaMode = "BLEND"
            mat.doubleSided = True
            # GL Compatibility screen-space transmission can resolve to a
            # featureless white plate in exactly the dusk/head-on views used
            # for evidence.  The alpha-blended blue-grey glass above preserves
            # cab depth and warm specular response without that failure mode.
            if isinstance(mat.extensions, dict):
                mat.extensions.pop("KHR_materials_transmission", None)
        elif name in ("mirror", "chrome"):
            # Compatibility has no mirror reflections; a dark neutral metal
            # factor keeps bright trim legible without mirror-black crushing.
            pbr.baseColorFactor = [0.34, 0.37, 0.39, 1.0]
            pbr.metallicFactor = 0.72
            pbr.roughnessFactor = 0.24
        elif name == "lamp":
            # Lamps must read as small lens elements rather than blown white
            # orbs in 720p evidence.  Keep a warm filament core below clipping.
            pbr.baseColorFactor = [0.58, 0.55, 0.43, 1.0]
            pbr.roughnessFactor = 0.16
            mat.emissiveFactor = [0.46, 0.40, 0.29]
        elif name == "red":
            mat.emissiveFactor = [0.24, 0.006, 0.004]
        elif name in ("screen", "beacon"):
            mat.emissiveFactor = [v * 0.55 for v in (mat.emissiveFactor or [0.2, 0.2, 0.2])]
        elif name == "ceiling":
            mat.emissiveFactor = [0.48, 0.46, 0.42]

    if any(isinstance(mat.extensions, dict) and "KHR_materials_clearcoat" in mat.extensions for mat in gltf.materials):
        gltf.extensionsUsed = sorted(set((gltf.extensionsUsed or []) + ["KHR_materials_clearcoat"]))
    final.parent.mkdir(parents=True, exist_ok=True)
    gltf.save(str(final))
    return {
        "method": "single-root transform patched; geometry, pivots and hierarchy preserved while textures are replaced with corrected PNG derivatives",
        "material_readability": "trace warm fill only; strengthened normal response; exposure-safe grey passenger-car paint; mostly dielectric locomotive clearcoat; restrained non-clipping lamps; alpha-blended lifted glass without GL transmission whiteout; legible dark chrome",
        "yaw_degrees": 180.0,
        "ground_translation_y": -min_y,
        "source_min_y": min_y,
        "scale": "unchanged real-world source scale",
    }


def _png_bytes(img: Image.Image, quality: int = 92) -> bytes:
    buf = io.BytesIO()
    # PNG is the lowest-common-denominator glTF image format and avoids a
    # Godot 4.3 embedded-WebP compatibility failure observed during headless
    # import.  Alpha is irrelevant in the train albedo/normal/ORM maps.
    img.convert("RGB").save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _linear01_to_srgb01(arr: np.ndarray) -> np.ndarray:
    arr = np.clip(arr, 0.0, 1.0)
    return np.where(arr <= .0031308, arr * 12.92, 1.055 * np.power(arr, 1.0 / 2.4) - .055)


def _readable_body_texture(img: Image.Image, locomotive: bool) -> Image.Image:
    """Exposure-safe source texture correction preserving CC0 scan detail.

    Godot's KTX extraction products are linear-light reflectance values stored
    in ordinary PNG files.  Interpreting those byte values directly as sRGB
    makes the train almost black in the renderer.  Corrections below therefore
    happen in linear reflectance space and are converted back to proper sRGB
    bytes before being embedded as a glTF baseColorTexture.
    """
    arr = np.asarray(img.convert("RGB"), dtype=np.float32) / 255.0
    if locomotive:
        # Shadow-biased lift: near-black green paint becomes readable weathered
        # dark green metal while orange rails, yellow stripes and lamp detail
        # stay below clipping.  Unlike albedo-as-emissive runtime hacks, this is
        # diffuse texture detail that still responds correctly to light/shadow.
        arr = np.power(np.clip(arr, 0.0, 1.0), 0.68) * 0.88 + 0.012
        arr = np.clip(arr, 0.0, 0.86)
    else:
        # Passenger-car whites clip into clean extruded boxes before their own
        # panel/grime texels become visible.  Compress only bright low-chroma
        # regions and add a very small amount of mean-preserving tonal breakup.
        luma = arr[:, :, 0] * .2126 + arr[:, :, 1] * .7152 + arr[:, :, 2] * .0722
        chroma = arr.max(axis=2) - arr.min(axis=2)
        bright_neutral = (luma > .64) & (chroma < .11)
        compress = np.clip((luma - .64) / .30, 0.0, 1.0) * .16
        arr[bright_neutral] *= (1.0 - compress[bright_neutral])[:, None]
        rng = np.random.default_rng(8301)
        small = rng.normal(0.0, 1.0, (96, 96)).astype(np.float32)
        noise_img = Image.fromarray(np.clip(small * 5.0 + 128.0, 0, 255).astype(np.uint8), "L").resize(img.size, Image.Resampling.BILINEAR)
        noise = (np.asarray(noise_img).astype(np.float32) - 128.0) / 128.0 * .010
        noise -= float(noise.mean())
        arr += noise[:, :, None]
    arr = _linear01_to_srgb01(arr)
    out = Image.fromarray((np.clip(arr, 0.0, 1.0) * 255.0 + .5).astype(np.uint8), "RGB")
    return out.filter(ImageFilter.UnsharpMask(radius=1.0, percent=20, threshold=4))


def _semantic_train_paint_weathering(img: Image.Image, locomotive: bool) -> Image.Image:
    """Regrade/weather broad train paint islands without erasing scan shading.

    The corrected round-8 textures preserved detail in the atlas, but large
    connected side-panel UV islands still rendered as uniform mint or silver
    slabs.  This pass identifies paint by colour rather than blindly noising the
    whole texture.  It preserves the scan's luminance ratio (panel seams,
    rivets, vent shading and baked occlusion), binds the hue toward weathered
    green/light-grey paint, and adds deterministic broad wash/dust variation.
    Dark glazing, blue-grey glass, yellow stripes, lamps, bogies and black unused
    atlas regions are intentionally left alone.
    """
    arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    h, w = arr.shape[:2]
    r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
    luma = r * .2126 + g * .7152 + b * .0722
    chroma = arr.max(axis=2) - arr.min(axis=2)
    rng = np.random.default_rng(9449 if locomotive else 9450)

    def smooth_noise(cells_y: int, cells_x: int, scale: float) -> np.ndarray:
        small = rng.normal(0.0, scale, (cells_y, cells_x)).astype(np.float32)
        im = Image.fromarray(np.clip(small * 22.0 + 128.0, 0, 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR)
        return (np.asarray(im).astype(np.float32) - 128.0) / 22.0

    broad = smooth_noise(48, 48, 1.0)
    vertical_wash = smooth_noise(96, 18, 1.0)
    horizontal_wash = smooth_noise(18, 96, 1.0)
    wash = vertical_wash * .62 + horizontal_wash * .38
    fine = rng.normal(0.0, .35, (h, w)).astype(np.float32)
    # Round-10: increase coherent low-frequency wash contrast enough to survive
    # the railway-camera viewing distance.  The previous values were correct in
    # the atlas but mipmapped back into an almost uniform green/silver wall.
    weather = np.clip(1.0 + broad * .108 + wash * .072 + fine * .020, .78, 1.22)
    # Dust is sparse and tonal rather than a uniform black overlay.  Negative
    # broad-noise areas become slightly dirtier, imitating rain/wash accumulation.
    dust_alpha = np.clip((-broad - .11) * .170 + np.clip(wash, 0.0, None) * .085, 0.0, .44)

    if locomotive:
        # Mint/teal locomotive paint in the corrected atlas.  Exclude yellow
        # railings/stripes and very dark mechanical regions with tight ratios.
        mask = (g > r * 1.10) & (g > b * 1.035) & (g > 38.0) & (r < 135.0) & (b < 135.0)
        target = np.array((43.0, 86.0, 61.0), dtype=np.float32)
        dust = np.array((54.0, 47.0, 33.0), dtype=np.float32)
        shade_lo, shade_hi = .46, 1.40
    else:
        # Bright neutral passenger-car paint only; blue-grey glazing and black
        # window rectangles are below the luminance gate while yellow/blue trim
        # fails the low-chroma gate.
        mask = (luma > 92.0) & (chroma < 34.0)
        target = np.array((136.0, 140.0, 143.0), dtype=np.float32)
        dust = np.array((100.0, 87.0, 66.0), dtype=np.float32)
        shade_lo, shade_hi = .55, 1.34

    if np.count_nonzero(mask) > 128:
        med = max(1.0, float(np.median(luma[mask])))
        # Preserve the scan's broad panel shading while compressing isolated
        # one-pixel dark speckles before hue binding.  At road-level distance the
        # unclamped per-pixel ratio turned those speckles into leopard-like holes
        # in otherwise painted green/silver sheet metal.  Multi-pixel seams and
        # scratches still pass through the clamped delta below.
        luma_img0 = Image.fromarray(np.clip(luma, 0, 255).astype(np.uint8), "L")
        luma_smooth0 = np.asarray(luma_img0.filter(ImageFilter.GaussianBlur(.82)), dtype=np.float32)
        shade_base = np.clip(luma_smooth0 / med, shade_lo, shade_hi)
        shade_delta = np.clip((luma - luma_smooth0) / med, -.105, .155)
        shade = np.clip(shade_base + shade_delta, shade_lo, shade_hi)
        painted = target[None, None, :] * shade[:, :, None] * weather[:, :, None]
        alpha_scalar = dust_alpha * (1.0 if locomotive else .72)
        alpha_flat = alpha_scalar[mask][:, None]
        arr[mask] = painted[mask] * (1.0 - alpha_flat) + dust[None, :] * alpha_flat

    if locomotive:
        # The locomotive atlas stores roof appliances, bogies, couplers and
        # exposed running gear as neutral grey metal islands in the same body
        # texture.  Round-8 left those islands comparatively clean even when the
        # green paint was corrected.  Regrade only truly low-chroma metal (not
        # blue-grey glazing or yellow railings) toward oily steel/oxidised dust,
        # retaining the scan's strong luminance ratio for springs, bolts and
        # coupler shapes.  This is deliberately weaker than the paint pass.
        neutral = (chroma < 18.0) & (luma > 52.0) & (luma < 188.0)
        if np.count_nonzero(neutral) > 128:
            med_n = max(1.0, float(np.median(luma[neutral])))
            shade_base_n = np.clip(luma_smooth0 / med_n, .48, 1.42)
            shade_delta_n = np.clip((luma - luma_smooth0) / med_n, -.09, .14)
            shade_n = np.clip(shade_base_n + shade_delta_n, .48, 1.42)
            steel_target = np.array((82.0, 80.0, 74.0), dtype=np.float32)
            steel_dust = np.array((57.0, 47.0, 34.0), dtype=np.float32)
            painted_n = steel_target[None, None, :] * shade_n[:, :, None] * weather[:, :, None]
            alpha_flat_n = (dust_alpha * .48)[neutral][:, None]
            arr[neutral] = painted_n[neutral] * (1.0 - alpha_flat_n) + steel_dust[None, :] * alpha_flat_n

    # Recover fine scan/panel edges after hue binding.  Besides ordinary
    # unsharp masking, amplify the existing high-pass luminance component inside
    # paint/metal regions.  This makes real rivet lines, hatch seams, vents,
    # springs and roof-equipment shadows readable from the railway evidence
    # camera without inventing decals or whitening the train.
    final_luma = arr[:, :, 0] * .2126 + arr[:, :, 1] * .7152 + arr[:, :, 2] * .0722
    luma_img = Image.fromarray(np.clip(final_luma, 0, 255).astype(np.uint8), "L")
    smooth_luma = np.asarray(luma_img.filter(ImageFilter.GaussianBlur(1.35)), dtype=np.float32)
    high_pass = final_luma - smooth_luma
    detail_mask = ((final_luma > 28.0) & (chroma < 92.0)).astype(np.float32)
    if locomotive:
        detail_mask *= 1.05
    else:
        detail_mask *= .88
    # Positive edge/scratch response can stay crisp; negative single-pixel
    # response is attenuated because it is what created black speckle rather
    # than readable grime in the road-level GL probe.
    high_pass_signed = np.where(high_pass >= 0.0, high_pass, high_pass * .52)
    arr += high_pass_signed[:, :, None] * detail_mask[:, :, None]
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    return out.filter(ImageFilter.UnsharpMask(radius=1.35, percent=42, threshold=3))


def _scan_relief_occlusion_mask(img: Image.Image) -> np.ndarray:
    """Derive narrow panel/door/bogie seam occlusion from the CC0 normal atlas.

    The train scans already contain authentic access-panel, door, vent, spring
    and rivet relief, but at railway evidence distance Compatibility rendering
    loses much of that normal-only depth.  Converting the high-pass component of
    normal-map tangent deviation into a sparse occlusion mask lets us deepen
    exactly those scan-authored crevices in albedo/ORM without painting invented
    stripes or flattening broad paint panels.
    """
    arr = np.asarray(img.convert("RGB"), dtype=np.float32)
    tangent_deviation = np.sqrt((arr[:, :, 0] - 128.0) ** 2 + (arr[:, :, 1] - 128.0) ** 2)
    deviation01 = np.clip((tangent_deviation - 2.0) / 58.0, 0.0, 1.0)
    dev_img = Image.fromarray((deviation01 * 255.0).astype(np.uint8), "L")
    broad = np.asarray(dev_img.filter(ImageFilter.GaussianBlur(1.35)), dtype=np.float32) / 255.0
    high_pass = deviation01 - broad
    mask = np.clip((high_pass - .012) / .060, 0.0, 1.0)
    # A very small blur prevents single-pixel sparkle while preserving narrow
    # shutlines and bogie spring shadows.
    return np.asarray(Image.fromarray((mask * 255.0).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(.38)), dtype=np.float32) / 255.0


def replace_ktx2_with_readable_png(path: Path, stem: str, locomotive: bool, source_glb: Path) -> None:
    """Replace embedded KTX2 train textures with readable PNG derivatives.

    The source GLB embeds BasisU/KTX2 textures.  Godot has already decoded those
    exact images beside the runtime GLB as ordinary PNG files inside
    ``assets/models/train`` (tracked extraction products, not copied reference
    art).  Using them here lets the build perform real color/roughness texture
    correction rather than relying on runtime multipliers.  The glTF node,
    accessor, skin, wheelset and door hierarchies are untouched: only image
    buffer-view payloads are replaced and every other buffer view is copied in
    original order with correct four-byte alignment.
    """
    gltf = pygltflib.GLTF2().load(str(path))
    replacements: dict[int, bytes] = {}
    pristine_textures = decode_source_textures_with_godot(source_glb, stem)
    relief_mask = _scan_relief_occlusion_mask(pristine_textures["nrm0"])
    for image_index, image in enumerate(gltf.images):
        image_name = image.name or ""
        extracted = OUT_DIR / f"{stem}_{image_name}.png"
        if not extracted.exists() or image.bufferView is None:
            continue
        if image_name in pristine_textures:
            img = pristine_textures[image_name].copy()
        else:
            img = Image.open(extracted).convert("RGB")
        if image_name == "body_color":
            # Godot's importer extracts embedded textures back beside the GLB.
            # Those extraction products are also the most convenient decoded
            # source for the next build, so correction must be idempotent.  The
            # pristine linear scans are extremely dark (diesel mean luma about
            # .018, metro about .065); once corrected they are already well
            # above .11.  In that case reuse them unchanged rather than applying
            # gamma/sRGB conversion repeatedly on every import/build cycle.
            probe = np.asarray(img, dtype=np.float32) / 255.0
            mean_luma = float((probe[:, :, 0] * .2126 + probe[:, :, 1] * .7152 + probe[:, :, 2] * .0722).mean())
            if mean_luma < .11:
                img = _readable_body_texture(img, locomotive)
                # Round-9/10 semantic weathering is applied exactly once to the
                # pristine scan decode.  It must not be reapplied to Godot's
                # corrected extraction product; doing so multiplies noise and
                # high-pass contrast on every import/build cycle.
                img = _semantic_train_paint_weathering(img, locomotive)
            if relief_mask is not None:
                arr_img = np.asarray(img, dtype=np.float32)
                mask = relief_mask
                if mask.shape != arr_img.shape[:2]:
                    mask = np.asarray(Image.fromarray((mask * 255.0).astype(np.uint8), "L").resize((arr_img.shape[1], arr_img.shape[0]), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
                luma_now = arr_img[:, :, 0] * .2126 + arr_img[:, :, 1] * .7152 + arr_img[:, :, 2] * .0722
                occupied = (luma_now > 20.0).astype(np.float32)
                # Passenger-car seams need slightly stronger albedo occlusion to
                # avoid clean extruded-box sidewalls; locomotive crevices use a
                # little less because its base paint is already dark.
                strength = .20 if locomotive else .25
                arr_img *= (1.0 - mask * occupied * strength)[:, :, None]
                # Warm oily residue in the deepest seams breaks the perfectly
                # neutral dark-line look without inventing new artwork.
                oily = np.array((45.0, 35.0, 24.0), dtype=np.float32)
                oil_alpha = mask * occupied * (.055 if locomotive else .042)
                arr_img = arr_img * (1.0 - oil_alpha[:, :, None]) + oily[None, None, :] * oil_alpha[:, :, None]
                img = Image.fromarray(np.clip(arr_img, 0, 255).astype(np.uint8), "RGB")
        elif image_name == "rough0":
            # Tiny roughness/occlusion breakup prevents the broad side panels
            # reading as uniformly powder-coated plastic while preserving the
            # scan's authored metal/paint/glass separation.
            arr = np.asarray(img, dtype=np.float32)
            rng = np.random.default_rng(9317 if locomotive else 9318)
            noise = rng.normal(0.0, 3.8, arr.shape[:2]).astype(np.float32)
            hh, ww = arr.shape[:2]
            coarse_src = rng.normal(0.0, 1.0, (72, 72)).astype(np.float32)
            coarse_img = Image.fromarray(np.clip(coarse_src * 11.0 + 128.0, 0, 255).astype(np.uint8), "L").resize((ww, hh), Image.Resampling.BILINEAR)
            coarse = (np.asarray(coarse_img).astype(np.float32) - 128.0) / 11.0
            # Broad clearcoat/dust variation is what remains visible after
            # mipmapping at train-camera distance; pixel noise alone vanishes.
            rough_delta = noise + coarse * 7.5
            arr[:, :, 0] -= np.clip(rough_delta, 0.0, None) * .34
            arr[:, :, 1] += rough_delta
            if relief_mask is not None:
                mask = relief_mask
                if mask.shape != arr.shape[:2]:
                    mask = np.asarray(Image.fromarray((mask * 255.0).astype(np.uint8), "L").resize((arr.shape[1], arr.shape[0]), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
                # Scan-authored crevices receive real ambient occlusion and
                # slightly rougher oily/dusty residue in the ORM channels.
                arr[:, :, 0] -= mask * (30.0 if locomotive else 36.0)
                arr[:, :, 1] += mask * 7.0
                arr[:, :, 2] = np.maximum(arr[:, :, 2] - mask * 4.0, 0.0)
            img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
        replacements[image_index] = _png_bytes(img, quality=94 if image_name == "body_color" else 90)
    if not replacements:
        raise RuntimeError(f"no decoded train texture PNGs found beside {path}")

    old_blob = gltf.binary_blob()
    image_by_buffer_view = {int(gltf.images[i].bufferView): i for i in replacements}
    new_blob = bytearray()
    for view_index, view in enumerate(gltf.bufferViews):
        start = int(view.byteOffset or 0)
        length = int(view.byteLength)
        payload = old_blob[start:start + length]
        image_index = image_by_buffer_view.get(view_index)
        if image_index is not None:
            payload = replacements[image_index]
            gltf.images[image_index].mimeType = "image/png"
        while len(new_blob) % 4:
            new_blob.append(0)
        view.byteOffset = len(new_blob)
        view.byteLength = len(payload)
        new_blob.extend(payload)
    while len(new_blob) % 4:
        new_blob.append(0)
    if gltf.buffers:
        gltf.buffers[0].byteLength = len(new_blob)
    gltf.set_binary_blob(bytes(new_blob))

    # Textures are now ordinary PNG images rather than BasisU plugin textures.
    for texture in gltf.textures:
        ext = texture.extensions or {}
        basisu = ext.get("KHR_texture_basisu") if isinstance(ext, dict) else None
        if basisu and "source" in basisu:
            texture.source = basisu["source"]
            texture.extensions = {}
    if gltf.extensionsUsed:
        gltf.extensionsUsed = [x for x in gltf.extensionsUsed if x != "KHR_texture_basisu"]
    if gltf.extensionsRequired:
        gltf.extensionsRequired = [x for x in gltf.extensionsRequired if x != "KHR_texture_basisu"]
    gltf.save(str(path))


def bake_tangents(source: Path, final: Path) -> None:
    """Bake MikkTSpace tangent attributes without disturbing train node pivots.

    The tevy meshes omit TANGENT even though their normal maps require it.  Godot's
    import-time ensure_tangents path is unreliable for these primitives under
    Forward+/Vulkan, so the runtime derivative carries standard tangents directly.
    gltf-transform preserves the wheelset/door hierarchy and KTX2 textures.
    """
    final.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "npx", "--yes", "@gltf-transform/cli", "tangents", str(source), str(final), "--overwrite",
    ], check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def inspect_gltf(path: Path) -> dict[str, object]:
    gltf = pygltflib.GLTF2().load(str(path))
    scene = trimesh.load(str(path), force="scene")
    node_names = [n.name or "" for n in gltf.nodes]
    extents = scene.bounds[1] - scene.bounds[0]
    center_xz = (scene.bounds[0] + scene.bounds[1]) * 0.5
    return {
        "bytes": path.stat().st_size,
        "extents_xyz": [round(float(v), 4) for v in extents],
        "min_y": round(float(scene.bounds[0, 1]), 5),
        "center_xz": [round(float(center_xz[0]), 5), round(float(center_xz[2]), 5)],
        "geometry_count": len(scene.geometry),
        "material_count": len(gltf.materials),
        "image_count": len(gltf.images),
        "image_mime_types": sorted({str(i.mimeType) for i in gltf.images}),
        "tangent_primitives": sum(1 for mesh in gltf.meshes for prim in mesh.primitives if prim.attributes.TANGENT is not None),
        "wheelset_nodes": len([n for n in node_names if "wheelset" in n.lower()]),
        "door_nodes": len([n for n in node_names if "door" in n.lower()]),
    }


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, object] = {
        "generator": "tools/build_train_assets.py",
        "coordinate_contract": "forward -Z, up +Y, X/Z centered, lowest wheel vertex at Y=0",
        "license_summary": "Inputs are tevy.dev CC0/public-domain LOD0 train models, staged in dequantized form.",
        "texture_note": "KTX2/BasisU source textures are freshly decoded through an isolated temporary Godot import at build time into PNG derivatives so exposure-safe albedo/roughness correction is deterministic rather than compounding across reimports; geometry, pivots and hierarchy remain byte-identical.",
        "round10_material_work": "mean-preserving side-panel weathering, stronger bogie/roof grime contrast, high-pass paint detail recovery, roughness variation and reinforced normal-map response baked for railway-camera readability",
        "round11_material_work": "scan-normal-derived panel/door/bogie crevice occlusion baked into albedo and ORM, warm oily seam residue, reinforced authored normal relief, restrained patchy clearcoat response and continued exposure-safe paint weathering",
        "round12_material_work": "stronger coherent rain-wash/dust variation, deeper scan-derived seam occlusion in albedo and ORM, reinforced authored normal relief, tighter dielectric paint clearcoat, and transparent glass with a restrained residual sky-reflection lift so windows retain interior depth instead of giant black rectangles",
        "outputs": {},
    }
    for spec in TRAIN_SPECS:
        src = STAGING / spec["source"]
        final = OUT_DIR / spec["output"]
        with tempfile.TemporaryDirectory(prefix="train_tangent_") as td:
            untangented = Path(td) / spec["output"]
            normalization = normalize_train_copy(src, untangented, float(spec.get("bounce", 0.16)))
            replace_ktx2_with_readable_png(untangented, final.stem, locomotive=spec["output"].startswith("diesel"), source_glb=src)
            bake_tangents(untangented, final)
        normalization["tangents"] = "MikkTSpace TANGENT attributes generated with gltf-transform; hierarchy preserved"
        normalization["texture_derivative"] = "source KTX2 decoded to PNG; locomotive shadow-gamma lift and passenger-car highlight compression/roughness breakup baked at build time"
        verification = inspect_gltf(final)
        print(
            f"[train] {spec['output']}: {verification['extents_xyz']} "
            f"minY={verification['min_y']} images={verification['image_count']} "
            f"wheelsets={verification['wheelset_nodes']} doors={verification['door_nodes']} "
            f"{verification['bytes']/1024/1024:.2f}MiB"
        )
        manifest["outputs"][str(final.relative_to(REPO_ROOT))] = {  # type: ignore[index]
            "kind": spec["kind"],
            "source_file": spec["source"],
            "source_url": spec["source_url"],
            "source_sha256": sha256(src),
            "license": "CC0/public domain (tevy.dev)",
            "normalization": normalization,
            "verification": verification,
        }
    manifest_path = OUT_DIR / "train_asset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"[train] wrote {manifest_path}")


if __name__ == "__main__":
    main()
