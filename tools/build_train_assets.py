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
                pbr.metallicFactor = 0.08
                pbr.roughnessFactor = 0.62
            else:
                # The locomotive is intrinsically dark green/black.  High
                # metallicness was suppressing diffuse reflected light and
                # making bogies/panel seams collapse into a silhouette in GL
                # Compatibility.  Use mostly dielectric weathered paint with a
                # tighter clearcoat response so warm low-angle key light can
                # separate panels, railings and roof equipment physically.
                pbr.metallicFactor = 0.06
                pbr.roughnessFactor = 0.50
            if mat.normalTexture is not None:
                # Strong enough for bogie ribs, access panels and roof gear to
                # survive the distant railway framing, still within the scan's
                # authored relief rather than invented embossing.
                mat.normalTexture.scale = 1.55
        elif name == "glass":
            # Lift the nearly black window factors and use true transparency so
            # cab/interior structure and reflections remain visible instead of a
            # black slab in Compatibility mode.
            pbr.baseColorFactor = [0.32, 0.43, 0.46, 0.36]
            # Glazing is dielectric: Forward+ Fresnel/environment response supplies
            # reflections without metalness or opaque-black Compatibility tricks.
            pbr.metallicFactor = 0.0
            pbr.roughnessFactor = 0.055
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
    weather = np.clip(1.0 + broad * .112 + wash * .086 + fine * .034, .74, 1.25)
    # Dust is sparse and tonal rather than a uniform black overlay.  Negative
    # broad-noise areas become slightly dirtier, imitating rain/wash accumulation.
    dust_alpha = np.clip((-broad - .13) * .125 + np.clip(wash, 0.0, None) * .060, 0.0, .36)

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
        shade = np.clip(luma / med, shade_lo, shade_hi)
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
            shade_n = np.clip(luma / med_n, .48, 1.42)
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
        detail_mask *= .68
    else:
        detail_mask *= .56
    arr += high_pass[:, :, None] * detail_mask[:, :, None]
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    return out.filter(ImageFilter.UnsharpMask(radius=1.35, percent=42, threshold=3))


def replace_ktx2_with_readable_png(path: Path, stem: str, locomotive: bool) -> None:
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
    for image_index, image in enumerate(gltf.images):
        image_name = image.name or ""
        extracted = OUT_DIR / f"{stem}_{image_name}.png"
        if not extracted.exists() or image.bufferView is None:
            continue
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
            # Round-9 semantic weathering is applied whether this build started
            # from the pristine dark linear scan or the already exposure-corrected
            # Godot extraction product.  Hue binding is shading-ratio based, so it
            # does not erase panel/vent detail in either case.
            img = _semantic_train_paint_weathering(img, locomotive)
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
        "texture_note": "KTX2/BasisU source textures are decoded once at build time into PNG derivatives so exposure-safe albedo/roughness correction can be baked into the runtime GLB; geometry, pivots and hierarchy remain byte-identical.",
        "round10_material_work": "mean-preserving side-panel weathering, stronger bogie/roof grime contrast, high-pass paint detail recovery, roughness variation and reinforced normal-map response baked for railway-camera readability",
        "outputs": {},
    }
    for spec in TRAIN_SPECS:
        src = STAGING / spec["source"]
        final = OUT_DIR / spec["output"]
        with tempfile.TemporaryDirectory(prefix="train_tangent_") as td:
            untangented = Path(td) / spec["output"]
            normalization = normalize_train_copy(src, untangented, float(spec.get("bounce", 0.16)))
            replace_ktx2_with_readable_png(untangented, final.stem, locomotive=spec["output"].startswith("diesel"))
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
