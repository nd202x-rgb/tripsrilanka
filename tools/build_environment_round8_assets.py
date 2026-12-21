#!/usr/bin/env python3
"""Round-8 environment asset preparation.

Asset-only critic-response pass.  It prepares materially corrected close/mid palm
variants, continuous verge/foreground detail, physical contact/grime inputs and
scan-dominant composition wrappers.  It deliberately does not integrate anything
into the world, does not touch gameplay, and does not duplicate or derive any
copyrighted reference imagery.
"""
from __future__ import annotations

import hashlib
import json
import math
import struct
import sys
from io import BytesIO
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageEnhance, ImageFilter

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS = REPO_ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import texture_gen  # noqa: E402
import build_environment_round7_assets as env7  # noqa: E402
from build_tropical_environment_assets import glb_json  # noqa: E402

OUT = REPO_ROOT / "assets" / "models" / "environment"
WORLD_TEX = REPO_ROOT / "assets" / "textures" / "world"
MANIFEST = OUT / "environment_round8_asset_manifest.json"


# ---------------------------------------------------------------------------
# GLB embedded-texture surgery (geometry/accessors/tangents preserved)
# ---------------------------------------------------------------------------

def read_glb(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError(f"{path}: not a binary glTF")
    total_len = struct.unpack_from("<I", data, 8)[0]
    if total_len != len(data):
        raise ValueError(f"{path}: GLB length mismatch")
    pos = 12
    gltf: dict | None = None
    blob = b""
    while pos + 8 <= len(data):
        chunk_len, chunk_type = struct.unpack_from("<II", data, pos)
        pos += 8
        chunk = data[pos:pos + chunk_len]
        pos += chunk_len
        if chunk_type == 0x4E4F534A:  # JSON
            gltf = json.loads(chunk.decode("utf-8"))
        elif chunk_type == 0x004E4942:  # BIN
            blob = chunk
    if gltf is None or not blob:
        raise ValueError(f"{path}: missing JSON or BIN chunk")
    return gltf, blob


def write_glb(path: Path, gltf: dict, blob: bytes) -> None:
    payload = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    payload += b" " * ((4 - len(payload) % 4) % 4)
    blob += b"\0" * ((4 - len(blob) % 4) % 4)
    total = 12 + 8 + len(payload) + 8 + len(blob)
    out = (
        b"glTF"
        + struct.pack("<II", 2, total)
        + struct.pack("<II", len(payload), 0x4E4F534A)
        + payload
        + struct.pack("<II", len(blob), 0x004E4942)
        + blob
    )
    path.write_bytes(out)


def rebuild_buffer_with_replacements(gltf: dict, blob: bytes, replacements: dict[int, bytes]) -> bytes:
    """Rebuild the single GLB buffer after variable-length image replacement.

    BufferViews are emitted in ascending original-offset order and re-aligned.  All
    non-image mesh/accessor bytes are copied verbatim, so POSITION/NORMAL/UV and the
    round-6 baked TANGENT accessors remain bit-identical; only their buffer offsets
    change consistently in the JSON.
    """
    views = gltf.get("bufferViews", [])
    if len(gltf.get("buffers", [])) != 1:
        raise RuntimeError("expected a single GLB buffer")
    order = sorted(range(len(views)), key=lambda i: views[i].get("byteOffset", 0))
    out = bytearray()
    for idx in order:
        while len(out) % 4:
            out.append(0)
        view = views[idx]
        old_off = view.get("byteOffset", 0)
        old_len = int(view["byteLength"])
        data = replacements.get(idx, blob[old_off:old_off + old_len])
        view["byteOffset"] = len(out)
        view["byteLength"] = len(data)
        out.extend(data)
    gltf["buffers"][0]["byteLength"] = len(out)
    return bytes(out)


def _selective_olive_grade(img: Image.Image, *, strength: float = 1.0) -> Image.Image:
    """Bake a restrained olive/dusty palm-foliage grade into CC0 scan diffuse.

    This is a source-asset correction, not a runtime albedo multiplier.  It targets
    high-saturation green/cyan foliage while leaving brown trunks, coconuts and dry
    date-palm fronds substantially intact.  A small unsharp pass restores vein/fiber
    microcontrast that the broad color correction otherwise compresses.
    """
    rgb = img.convert("RGB")
    hsv = np.asarray(rgb.convert("HSV"), dtype=np.float32)
    h, s, v = np.moveaxis(hsv, -1, 0)
    # PIL hue scale: yellow ~=42, green ~=85, cyan ~=128.  The scan's fluorescent
    # foliage sits in the 43-112 range.  Saturation-weighted masking avoids harming
    # dusty background padding and low-saturation bark.
    mask = ((h >= 43.0) & (h <= 112.0) & (s > 28.0)).astype(np.float32)
    weight = np.clip((s - 28.0) / 100.0, 0.0, 1.0) * mask * strength
    h = h - 8.0 * weight
    s = s * (1.0 - 0.30 * weight)
    v = v * (1.0 - 0.09 * weight)
    # Scan trunks are reconstructed as very pale beige even though real coconut
    # bark is a mid grey-brown.  Reduce only warm/low-hue high-value pixels (the
    # trunk UV strips and dry bracts), leaving saturated green foliage unchanged.
    # This is baked exposure-safe albedo correction, not a runtime multiplier; it
    # specifically prevents the white plastic trunk clipping seen in round-7 probes.
    bark_mask = ((h >= 13.0) & (h <= 38.0) & (s > 45.0) & (v > 92.0)).astype(np.float32)
    bark_weight = np.clip((s - 45.0) / 70.0, 0.0, 1.0) * bark_mask * strength
    v = v * (1.0 - 0.32 * bark_weight)
    corrected = Image.fromarray(np.stack([np.clip(h, 0, 255), np.clip(s, 0, 255), np.clip(v, 0, 255)], axis=-1).astype(np.uint8), mode="HSV").convert("RGB")
    corrected = ImageEnhance.Contrast(corrected).enhance(1.065)
    return corrected.filter(ImageFilter.UnsharpMask(radius=1.0, percent=28, threshold=3))


def _orm_foliage_response(orm: Image.Image, diffuse: Image.Image) -> Image.Image:
    """Make embedded scan ORM more physically useful for foliage in GL Compatibility.

    The Mint ORM payload already has non-metallic roughness, but its AO channel is
    almost uniformly white.  Add only a very small high-frequency cavity term derived
    from the scan's own luminance detail, raise the roughness floor slightly, and clamp
    accidental metalness.  This does not repaint albedo or add runtime multipliers.
    """
    arr = np.asarray(orm.convert("RGB"), dtype=np.float32)
    diff = np.asarray(diffuse.convert("L").resize(orm.size, Image.Resampling.BILINEAR), dtype=np.float32)
    low = np.asarray(Image.fromarray(diff.astype(np.uint8), mode="L").filter(ImageFilter.GaussianBlur(2.0)), dtype=np.float32)
    cavity = np.clip((low - diff) * 0.24, 0.0, 18.0)
    arr[:, :, 0] = np.minimum(arr[:, :, 0], 255.0 - cavity)
    arr[:, :, 1] = np.maximum(arr[:, :, 1], 226.0)
    arr[:, :, 2] = np.minimum(arr[:, :, 2], 4.0)
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")


def _jpeg_bytes(img: Image.Image, quality: int = 88) -> bytes:
    bio = BytesIO()
    img.save(bio, format="JPEG", quality=quality, optimize=True, subsampling=1)
    return bio.getvalue()


def build_olive_palm_variant(out_name: str, source_name: str, use: str, strength: float = 1.0) -> dict:
    src = OUT / source_name
    if not src.exists():
        raise FileNotFoundError(f"missing realistic palm derivative {src}")
    gltf, blob = read_glb(src)
    replacements: dict[int, bytes] = {}
    diffuse_img: Image.Image | None = None
    diffuse_bytes: bytes | None = None

    # First pass: decode diffuse so ORM can derive cavity from the corrected scan.
    for image in gltf.get("images", []):
        if image.get("name") != "diffuse":
            continue
        view_index = int(image["bufferView"])
        view = gltf["bufferViews"][view_index]
        off = view.get("byteOffset", 0)
        raw = blob[off:off + int(view["byteLength"])]
        diffuse_img = Image.open(BytesIO(raw)).convert("RGB")
    if diffuse_img is None:
        raise RuntimeError(f"{source_name}: diffuse image not found")

    for image in gltf.get("images", []):
        name = image.get("name")
        if name not in {"diffuse", "orm"}:
            continue
        view_index = int(image["bufferView"])
        view = gltf["bufferViews"][view_index]
        off = view.get("byteOffset", 0)
        raw = blob[off:off + int(view["byteLength"])]
        decoded = Image.open(BytesIO(raw)).convert("RGB")
        if name == "diffuse":
            processed = _selective_olive_grade(decoded, strength=strength)
            diffuse_bytes = _jpeg_bytes(processed, quality=88)
            replacements[view_index] = diffuse_bytes
        else:
            processed = _orm_foliage_response(decoded, diffuse_img)
            replacements[view_index] = _jpeg_bytes(processed, quality=90)

    # Thin scan leaflets frequently face away from the key.  Enabling double-sided
    # sampling is a material correctness fix for single-sided photogrammetry shells,
    # not an emissive/backlight cheat.
    for material in gltf.get("materials", []):
        material["doubleSided"] = True

    gltf.setdefault("asset", {})["generator"] = "sri-lanka-driving-sim round-8 palm material variant"
    gltf["asset"]["extras"] = {
        "round8Derivative": "selective olive/desaturated diffuse, high-frequency ORM cavity, roughness floor, doubleSided material",
        "sourceAsset": source_name,
        "sourceSha256": hashlib.sha256(src.read_bytes()).hexdigest(),
        "tangentsPreserved": True,
        "license": "CC0 1.0 / public domain (Mint.gg scan derivative)",
    }
    out = OUT / out_name
    new_blob = rebuild_buffer_with_replacements(gltf, blob, replacements)
    write_glb(out, gltf, new_blob)

    parsed = glb_json(out)
    attrs = [set(pr.get("attributes", {}).keys()) for mesh in parsed.get("meshes", []) for pr in mesh.get("primitives", [])]
    if not attrs or not all("TANGENT" in a for a in attrs):
        raise RuntimeError(f"{out_name}: tangent attribute missing after material variant export")
    scene = trimesh.load(str(out), force="scene")
    if scene.bounds is None:
        raise RuntimeError(f"{out_name}: empty exported scene")
    dims = scene.extents
    min_y = float(scene.bounds[0][1])
    if abs(min_y) > 0.02:
        raise RuntimeError(f"{out_name}: ground registration changed unexpectedly, min_y={min_y}")
    metadata = {
        "generated_by": "tools/build_environment_round8_assets.py",
        "output": f"assets/models/environment/{out_name}",
        "source_asset": f"assets/models/environment/{source_name}",
        "license": "CC0 1.0 / public domain (Mint.gg scan derivative)",
        "use": use,
        "dimensions_m": [round(float(v), 3) for v in dims],
        "embedded_images": len(parsed.get("images", [])),
        "materials": len(parsed.get("materials", [])),
        "material_changes": {
            "diffuse": "baked selective olive/desaturation of high-saturation foliage plus exposure-safe grey-brown trunk value correction",
            "orm": "subtle scan-derived cavity, roughness floor, metalness clamp",
            "doubleSided": True,
            "runtime_albedo_multiplier": "none required or recommended",
            "alpha": "scan geometry already carries leaf silhouettes; transparent procedural foliage remains on separate alpha-mask cards",
        },
        "validation": {
            "tangent_attributes_preserved": True,
            "ground_min_y_m": round(min_y, 5),
            "payload_images_reencoded": "embedded JPEG diffuse/ORM only; normal texture bytes and geometry accessors preserved",
        },
    }
    (OUT / (Path(out_name).stem + ".variant.json")).write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"{out_name}: dims={[round(float(v), 2) for v in dims]} images={metadata['embedded_images']} tangents=yes size={out.stat().st_size/1024:.0f}KiB")
    return metadata


# ---------------------------------------------------------------------------
# Continuous close-verge/foreground geometry
# ---------------------------------------------------------------------------

def _tex(name: str) -> Image.Image:
    path = WORLD_TEX / name
    if not path.exists():
        raise FileNotFoundError(f"missing generated round-8 texture {path}")
    return Image.open(path).convert("RGBA").copy()


def _foliage_material(texture_name: str, cutoff: float = 0.20) -> trimesh.visual.material.PBRMaterial:
    return env7._pbr_material(
        _tex(texture_name),
        alpha_mode="MASK",
        alpha_cutoff=cutoff,
        double_sided=True,
        roughness=0.92,
        metallic=0.0,
    )


def build_dense_grass_strip(filename: str, texture_name: str, seed: int, *, dry: bool = False) -> dict:
    rng = np.random.default_rng(seed)
    material = _foliage_material(texture_name, 0.19)
    scene = trimesh.Scene()
    # Three shallow rows across a 4m modular strip.  Card widths overlap slightly at
    # the base, but the texture itself is thin separated blades, so the result reads
    # continuous without becoming one solid wall.
    for row, z in enumerate((-0.34, 0.0, 0.32)):
        count = 8 if row != 1 else 9
        for i in range(count):
            x = -1.86 + i * (3.72 / max(count - 1, 1)) + float(rng.uniform(-0.13, 0.13))
            height = float(rng.uniform(0.38, 0.72 if not dry else 0.64))
            width = height * float(rng.uniform(1.0, 1.45))
            yaw = float(rng.uniform(-0.55, 0.55)) + (math.pi * 0.5 if row == 1 else 0.0)
            zoff = z + float(rng.uniform(-0.12, 0.12))
            card = env7._vertical_card(width, height, yaw, (x, 0.0, zoff), material)
            # Slight row-dependent outward lean gives a volumetric edge rather than a
            # perfectly vertical clipped billboard row.
            lean = float(rng.uniform(0.025, 0.095)) * (1 if zoff >= 0 else -1)
            hf = np.clip(card.vertices[:, 1] / max(height, 1e-5), 0.0, 1.0)
            card.vertices[:, 2] += lean * hf
            scene.add_geometry(card, geom_name=f"grass_row{row}_{i}")
    row_out = env7._export_scene(scene, filename)
    row_out.update({
        "use": "4m continuous close verge grass layer; tile with small yaw/scale variation along hero road/rail edges",
        "texture": f"assets/textures/world/{texture_name}",
        "alpha_mode": "MASK",
        "integration_note": "intended as visual ground cover only; do not use as collision or dense long-distance multimesh geometry",
    })
    return row_out


def build_fern_cluster() -> dict:
    rng = np.random.default_rng(6201)
    fern_mat = _foliage_material("fern_understorey_card_round8.png", 0.18)
    grass_mat = _foliage_material("tropical_grass_blades_round8.png", 0.19)
    scene = trimesh.Scene()
    for i in range(8):
        ang = i * math.tau / 8.0 + float(rng.uniform(-0.16, 0.16))
        r = float(rng.uniform(0.08, 0.45))
        height = float(rng.uniform(0.68, 1.10))
        width = height * float(rng.uniform(0.72, 1.02))
        card = env7._vertical_card(width, height, ang + math.pi * 0.5, (math.cos(ang)*r, 0.0, math.sin(ang)*r), fern_mat)
        lean = float(rng.uniform(0.05, 0.15))
        hf = np.clip(card.vertices[:, 1] / max(height, 1e-5), 0.0, 1.0)
        card.vertices[:, 0] += math.cos(ang) * lean * hf
        card.vertices[:, 2] += math.sin(ang) * lean * hf
        scene.add_geometry(card, geom_name=f"fern_frond_card_{i}")
    for i in range(5):
        ang = i * math.tau / 5.0 + 0.35
        card = env7._vertical_card(0.62, 0.48, ang, (math.cos(ang)*0.54, 0.0, math.sin(ang)*0.54), grass_mat)
        scene.add_geometry(card, geom_name=f"grass_edge_card_{i}")
    row = env7._export_scene(scene, "fern_undergrowth_cluster_round8.glb")
    row.update({
        "use": "close foreground fern/understorey occluder for verge layers, palm bases and railway embankments",
        "textures": ["assets/textures/world/fern_understorey_card_round8.png", "assets/textures/world/tropical_grass_blades_round8.png"],
        "alpha_mode": "MASK",
    })
    return row


def _small_rock(seed: int, scale: tuple[float, float, float], center: tuple[float, float, float], material) -> trimesh.Trimesh:
    rng = np.random.default_rng(seed)
    mesh = trimesh.creation.icosphere(subdivisions=1, radius=1.0)
    mesh.vertices *= rng.normal(1.0, 0.12, size=(len(mesh.vertices), 1))
    mesh.vertices[:, 0] *= scale[0]
    mesh.vertices[:, 1] *= scale[1]
    mesh.vertices[:, 2] *= scale[2]
    mesh.vertices[:, 1] -= float(mesh.vertices[:, 1].min())
    mesh.vertices[:, 1] = np.where(mesh.vertices[:, 1] < scale[1] * 0.18, mesh.vertices[:, 1] * 0.64, mesh.vertices[:, 1])
    mesh.apply_translation(center)
    uv = np.column_stack([
        np.mod(mesh.vertices[:, 0] / max(scale[0] * 1.8, 1e-5), 1.0),
        np.mod(mesh.vertices[:, 2] / max(scale[2] * 1.8, 1e-5), 1.0),
    ])
    mesh.visual = trimesh.visual.TextureVisuals(uv=uv, material=material)
    return mesh


def build_mixed_verge_strip() -> dict:
    rng = np.random.default_rng(6301)
    grass_mat = _foliage_material("tropical_grass_blades_round8.png", 0.19)
    dry_mat = _foliage_material("dry_bunchgrass_blades_round8.png", 0.19)
    litter_mat = env7._pbr_material(_tex("leaf_litter_fine_scatter_round8.png"), alpha_mode="MASK", alpha_cutoff=0.12, double_sided=True, roughness=0.97)
    stone_mat = env7._pbr_material(env7._noise_texture(6310, (83, 76, 63)), roughness=0.96)
    scene = trimesh.Scene()
    # Base litter/grit patches sit just above ground and break the geometric grass row.
    for i, x in enumerate((-1.20, 0.15, 1.28)):
        patch = env7._irregular_patch(0.72, 0.43, litter_mat, 6311 + i, segments=34)
        patch.apply_translation((x, 0.006 + i * 0.001, float(rng.uniform(-0.12, 0.12))))
        scene.add_geometry(patch, geom_name=f"fine_leaf_litter_patch_{i}")
    for row, z, mat, count in (
        (0, -0.40, grass_mat, 7),
        (1, -0.05, dry_mat, 6),
        (2, 0.32, grass_mat, 7),
    ):
        for i in range(count):
            x = -1.75 + i * (3.50 / max(count - 1, 1)) + float(rng.uniform(-0.15, 0.15))
            h = float(rng.uniform(0.34, 0.68))
            card = env7._vertical_card(h * float(rng.uniform(1.0, 1.45)), h, float(rng.uniform(-0.8, 0.8)), (x, 0.0, z + float(rng.uniform(-0.13, 0.13))), mat)
            scene.add_geometry(card, geom_name=f"undergrowth_row{row}_{i}")
    for i in range(16):
        x = float(rng.uniform(-1.85, 1.85))
        z = float(rng.uniform(-0.48, 0.48))
        size = float(rng.uniform(0.018, 0.055))
        scene.add_geometry(_small_rock(6320 + i, (size*1.35, size*0.65, size), (x, 0.0, z), stone_mat), geom_name=f"edge_stone_{i:02d}")
    row = env7._export_scene(scene, "mixed_verge_undergrowth_strip_round8.glb")
    row.update({
        "use": "4m continuous mixed grass/dry-grass/leaf-litter/small-stone verge layer for hero road edges",
        "integration_note": "tile sparingly end-to-end with lateral jitter; this is close/mid detail, not a kilometre-wide multimesh substitute",
        "alpha_mode": "MASK for foliage/litter; opaque procedural stones",
    })
    return row


def build_rail_ballast_detail_strip() -> dict:
    rng = np.random.default_rng(6401)
    stone_mat = env7._pbr_material(env7._noise_texture(6410, (76, 72, 65)), roughness=0.98)
    oil_mat = env7._pbr_material(_tex("rail_ballast_oil_grime_round8.png"), alpha_mode="BLEND", double_sided=True, roughness=1.0)
    dry_mat = _foliage_material("dry_bunchgrass_blades_round8.png", 0.19)
    scene = trimesh.Scene()
    grime = env7._quad_mesh(4.0, 1.38, oil_mat, horizontal=True)
    grime.apply_translation((0.0, 0.004, 0.0))
    scene.add_geometry(grime, geom_name="local_oil_grime_feather")
    # Dense enough to read as individual ballast at low camera height, but still one
    # small modular strip rather than hundreds of separate scene nodes.
    for i in range(64):
        x = float(rng.uniform(-1.95, 1.95))
        z = float(rng.uniform(-0.64, 0.64))
        center_bias = 1.0 - min(abs(z) / 0.68, 1.0)
        size = float(rng.uniform(0.016, 0.043)) * (0.85 + center_bias * 0.45)
        rock = _small_rock(6411 + i, (size*1.45, size*0.72, size), (x, 0.002, z), stone_mat)
        scene.add_geometry(rock, geom_name=f"ballast_stone_{i:02d}")
    for i in range(5):
        x = -1.6 + i * 0.8 + float(rng.uniform(-0.16, 0.16))
        z = float(rng.choice([-1.0, 1.0])) * float(rng.uniform(0.42, 0.62))
        h = float(rng.uniform(0.22, 0.43))
        tuft = env7._vertical_card(h*1.15, h, float(rng.uniform(0, math.tau)), (x, 0.0, z), dry_mat)
        scene.add_geometry(tuft, geom_name=f"ballast_weed_tuft_{i}")
    row = env7._export_scene(scene, "rail_ballast_detail_strip_round8.glb")
    row.update({
        "use": "4m close rail-ballast stone/oil/weed detail strip for Ja-Ela crossing and visible track edges",
        "integration_note": "place beside/under existing rails without covering rail head glints or changing train collision/path logic",
        "alpha_mode": "BLEND grime feather, MASK weed cards, opaque stones",
    })
    return row


def build_foreground_weed_stone_cluster() -> dict:
    rng = np.random.default_rng(6501)
    grass_mat = _foliage_material("tropical_grass_blades_round8.png", 0.19)
    fern_mat = _foliage_material("fern_understorey_card_round8.png", 0.18)
    litter_mat = env7._pbr_material(_tex("leaf_litter_fine_scatter_round8.png"), alpha_mode="MASK", alpha_cutoff=0.12, double_sided=True, roughness=0.97)
    stone_mat = env7._pbr_material(env7._noise_texture(6510, (91, 84, 69)), roughness=0.95)
    scene = trimesh.Scene()
    patch = env7._irregular_patch(0.72, 0.55, litter_mat, 6502, segments=36)
    patch.apply_translation((0, 0.004, 0))
    scene.add_geometry(patch, geom_name="fine_litter_base")
    for i in range(5):
        ang = i * math.tau / 5.0 + 0.2
        h = float(rng.uniform(0.42, 0.74))
        card = env7._vertical_card(h*1.2, h, ang, (math.cos(ang)*0.32, 0.0, math.sin(ang)*0.30), grass_mat)
        scene.add_geometry(card, geom_name=f"foreground_grass_{i}")
    for i in range(3):
        ang = i * math.tau / 3.0 + 0.7
        h = float(rng.uniform(0.55, 0.82))
        card = env7._vertical_card(h*0.85, h, ang + 0.4, (math.cos(ang)*0.42, 0.0, math.sin(ang)*0.42), fern_mat)
        scene.add_geometry(card, geom_name=f"foreground_fern_{i}")
    for i, (x, z, s) in enumerate(((-0.45, -0.18, 0.12), (0.35, 0.18, 0.09), (0.10, -0.42, 0.07))):
        scene.add_geometry(_small_rock(6520+i, (s*1.35, s*0.62, s), (x, 0.0, z), stone_mat), geom_name=f"foreground_weathered_stone_{i}")
    row = env7._export_scene(scene, "foreground_weed_stone_cluster_round8.glb")
    row.update({
        "use": "compact close foreground occluder/edge detail for low road-level cinematic compositions",
        "integration_note": "use one or two per hero frame edge rather than repeating as a visible pattern",
    })
    return row


# ---------------------------------------------------------------------------
# Small tactile street-edge clutter
# ---------------------------------------------------------------------------

def _transformed_copy(mesh: trimesh.Trimesh, yaw: float, translation: tuple[float, float, float], scale: float = 1.0) -> trimesh.Trimesh:
    out = mesh.copy()
    if scale != 1.0:
        out.apply_scale(scale)
    out.apply_transform(trimesh.transformations.rotation_matrix(yaw, [0, 1, 0]))
    out.apply_translation(translation)
    return out


def _crate_parts(material) -> list[trimesh.Trimesh]:
    parts: list[trimesh.Trimesh] = []
    # Bottom, four corner posts and separated slats.  Real gaps prevent a clean toy-box read.
    parts.append(env7._uv_box((0.50, 0.035, 0.36), (0.0, 0.018, 0.0), material))
    for x in (-0.235, 0.235):
        for z in (-0.165, 0.165):
            parts.append(env7._uv_box((0.035, 0.31, 0.035), (x, 0.17, z), material))
    for y in (0.075, 0.165, 0.255):
        parts.append(env7._uv_box((0.49, 0.052, 0.025), (0.0, y, -0.176), material))
        parts.append(env7._uv_box((0.49, 0.052, 0.025), (0.0, y, 0.176), material))
        parts.append(env7._uv_box((0.025, 0.052, 0.35), (-0.247, y, 0.0), material))
        parts.append(env7._uv_box((0.025, 0.052, 0.35), (0.247, y, 0.0), material))
    return parts


def build_vendor_crate_cluster() -> dict:
    wood_mat = env7._pbr_material(env7._noise_texture(6600, (105, 70, 35), rust=False), roughness=0.86)
    dark_wood = env7._pbr_material(env7._noise_texture(6601, (65, 41, 22), rust=False), roughness=0.91)
    sack_mat = env7._pbr_material(env7._noise_texture(6602, (126, 108, 78), rust=False), roughness=0.98)
    scene = trimesh.Scene()
    crate_template = _crate_parts(wood_mat)
    placements = [(-0.28, 0.0, 0.03, -0.12, 1.0), (0.28, 0.0, -0.02, 0.22, 0.92), (-0.22, 0.31, 0.02, 0.10, 0.84)]
    for ci, (x, y, z, yaw, sc) in enumerate(placements):
        for pi, part in enumerate(crate_template):
            scene.add_geometry(_transformed_copy(part, yaw, (x, y, z), sc), geom_name=f"crate{ci}_part{pi}")
    # Two low woven baskets and one soft sack, all irregular/grounded rather than floating primitives.
    for i, (x, z, scale) in enumerate(((0.02, 0.43, 1.0), (0.48, 0.30, 0.82))):
        height = 0.24 * scale
        basket = trimesh.creation.cylinder(radius=0.20*scale, height=height, sections=12)
        # trimesh cylinders are Z-axis aligned.  Taper the X/Y radius using that
        # original axial coordinate, then rotate Z upright into Godot/trimesh Y.
        axial = (basket.vertices[:, 2] / max(height, 1e-5)) + 0.5
        radial_taper = 0.90 + axial * 0.20
        basket.vertices[:, 0] *= radial_taper
        basket.vertices[:, 1] *= radial_taper
        basket.apply_transform(trimesh.transformations.rotation_matrix(-math.pi * 0.5, [1, 0, 0]))
        basket.apply_translation((x, height * 0.5, z))
        basket.visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(basket.vertices), 2)), material=dark_wood)
        scene.add_geometry(basket, geom_name=f"woven_basket_{i}")
    for i, (x, z, sx, sy, sz) in enumerate(((-0.48, 0.38, 0.24, 0.16, 0.18), (0.55, -0.30, 0.20, 0.13, 0.15))):
        sack = trimesh.creation.icosphere(subdivisions=2, radius=1.0)
        sack.vertices *= np.array([sx, sy, sz])
        sack.vertices[:, 1] -= float(sack.vertices[:, 1].min())
        # Flatten the underside; slight asymmetric slump reads as a soft produce sack at distance.
        sack.vertices[:, 1] = np.where(sack.vertices[:, 1] < sy*0.30, sack.vertices[:, 1]*0.52, sack.vertices[:, 1])
        sack.vertices[:, 0] += sack.vertices[:, 1] * 0.12
        sack.apply_translation((x, 0.0, z))
        sack.visual = trimesh.visual.TextureVisuals(uv=np.zeros((len(sack.vertices), 2)), material=sack_mat)
        scene.add_geometry(sack, geom_name=f"slumped_produce_sack_{i}")
    row = env7._export_scene(scene, "street_vendor_crate_cluster_round8.glb")
    row.update({
        "use": "small layered street-edge clutter for market/shopfront/bus-stop scan compositions",
        "procedural_material": "weathered wood/basket/sack noise, generated in-pipeline; no reference imagery",
        "integration_note": "place beside stalls or shuttered scan frontage at parcel scale; not in roadway or pedestrian door paths",
    })
    return row


def build_broken_curb_cluster() -> dict:
    concrete_mat = env7._pbr_material(env7._noise_texture(6700, (112, 108, 96)), roughness=0.97)
    dark_stone = env7._pbr_material(env7._noise_texture(6701, (72, 68, 59)), roughness=0.98)
    litter_mat = env7._pbr_material(_tex("leaf_litter_fine_scatter_round8.png"), alpha_mode="MASK", alpha_cutoff=0.12, double_sided=True, roughness=0.97)
    scene = trimesh.Scene()
    pieces = [
        ((0.48, 0.14, 0.18), (-0.28, 0.07, 0.02), -0.08),
        ((0.34, 0.11, 0.16), (0.16, 0.055, -0.04), 0.22),
        ((0.22, 0.08, 0.14), (0.46, 0.04, 0.10), -0.34),
    ]
    for i, (size, center, yaw) in enumerate(pieces):
        chunk = env7._uv_box(size, center, concrete_mat)
        chunk.apply_transform(trimesh.transformations.rotation_matrix(yaw, [0, 1, 0], point=center))
        scene.add_geometry(chunk, geom_name=f"chipped_curb_piece_{i}")
    for i in range(10):
        x = float(np.random.default_rng(6702+i).uniform(-0.56, 0.60))
        z = float(np.random.default_rng(6712+i).uniform(-0.24, 0.25))
        s = float(np.random.default_rng(6722+i).uniform(0.018, 0.052))
        scene.add_geometry(_small_rock(6730+i, (s*1.35, s*0.58, s), (x, 0.0, z), dark_stone), geom_name=f"curb_rubble_{i:02d}")
    patch = env7._irregular_patch(0.74, 0.36, litter_mat, 6740, segments=34)
    patch.apply_translation((0.02, 0.004, 0.01))
    scene.add_geometry(patch, geom_name="curb_leaf_grit_accumulation")
    row = env7._export_scene(scene, "broken_curb_rubble_cluster_round8.glb")
    row.update({
        "use": "irregular curb damage/rubble/leaf-grit accent for worn pavement edges",
        "integration_note": "use sparsely at scan frontage corners and bus-stop curb ends; never in the driving lane",
    })
    return row


def build_guardrail_post_detail() -> dict:
    metal = env7._pbr_material(env7._guardrail_metal_texture(6800, bright=False), roughness=0.62, metallic=0.07, double_sided=True)
    reflector = env7._pbr_material(None, roughness=0.30, metallic=0.04, base_color=(176, 22, 18, 255))
    grass_mat = _foliage_material("dry_bunchgrass_blades_round8.png", 0.19)
    litter_mat = env7._pbr_material(_tex("leaf_litter_fine_scatter_round8.png"), alpha_mode="MASK", alpha_cutoff=0.12, double_sided=True, roughness=0.97)
    scene = trimesh.Scene()
    scene.add_geometry(env7._uv_box((0.15, 0.78, 0.12), (0.0, 0.39, 0.0), metal), geom_name="single_weathered_guardrail_post")
    scene.add_geometry(env7._uv_box((0.17, 0.29, 0.14), (0.0, 0.62, -0.09), metal), geom_name="blockout")
    scene.add_geometry(env7._uv_box((0.11, 0.065, 0.010), (0.0, 0.685, -0.166), reflector), geom_name="red_rectangular_reflector")
    patch = env7._irregular_patch(0.42, 0.35, litter_mat, 6810, segments=30)
    patch.apply_translation((0.0, 0.003, 0.02))
    scene.add_geometry(patch, geom_name="post_base_litter")
    for i, yaw in enumerate((0.2, 2.3, 4.1)):
        h = 0.30 + i * 0.035
        scene.add_geometry(env7._vertical_card(h*1.15, h, yaw, (math.cos(yaw)*0.20, 0.0, math.sin(yaw)*0.19), grass_mat), geom_name=f"post_base_weed_{i}")
    row = env7._export_scene(scene, "guardrail_post_weeded_detail_round8.glb")
    row.update({
        "use": "single close guardrail-post foreground occluder with reflector, weeds and base litter",
        "integration_note": "align with round-7 W-beam runs or place just outside frame edge for reference-style foreground layering",
    })
    return row


# ---------------------------------------------------------------------------
# Round-8 contact/grime cards
# ---------------------------------------------------------------------------

def build_contact_cards() -> list[dict]:
    specs = [
        ("vehicle_contact_shadow_card_round8.glb", 4.70, 2.02, "vehicle_contact_shadow_round8.png", "car/van underside contact card with stronger localized tire pressure and faint body occlusion"),
        ("bus_contact_shadow_card_round8.glb", 11.85, 2.58, "vehicle_contact_shadow_round8.png", "long bus/lorry underside contact card; use restrained opacity under Lanka buses"),
        ("pedestrian_contact_shadow_card_round8.glb", 0.68, 0.58, "pedestrian_contact_shadow_round8.png", "small two-foot pedestrian contact card with toe/sole pressure"),
        ("train_bogie_contact_shadow_strip_round8.glb", 12.0, 0.82, "train_bogie_contact_shadow_round8.png", "12m locomotive/passenger-car bogie and rail contact strip"),
        ("architecture_base_grime_strip_round8.glb", 4.0, 1.05, "architecture_base_grime_round8.png", "4m wall/foundation ground-feather grime strip"),
        ("rail_ballast_oil_grime_strip_round8.glb", 4.0, 1.38, "rail_ballast_oil_grime_round8.png", "4m modular ballast oil/grime feather without stones"),
        ("road_shoulder_edge_grime_strip_round8.glb", 4.0, 1.20, "road_shoulder_edge_grime_round8.png", "4m ragged asphalt-to-shoulder dust/grime transition"),
    ]
    return [env7._ground_card(*spec) for spec in specs]


# ---------------------------------------------------------------------------
# Composition wrappers (no duplication of scan payloads)
# ---------------------------------------------------------------------------

def write_composition_scene(filename: str, use: str, nodes: list[tuple[str, str, float, float, float, float, float]], note: str) -> dict:
    resource_ids: dict[str, str] = {}
    for _name, rel_path, _scale, _yaw, _x, _y, _z in nodes:
        if rel_path not in resource_ids:
            stem = Path(rel_path).stem.lower().replace("-", "_").replace(".", "_")
            resource_ids[rel_path] = f"{len(resource_ids)+1}_{stem[:24]}"
    lines = [f"[gd_scene load_steps={len(resource_ids)+1} format=3]", ""]
    for rel_path, rid in resource_ids.items():
        lines.append(f"[ext_resource type=\"PackedScene\" path=\"res://assets/models/environment/{rel_path}\" id=\"{rid}\"]")
    lines += ["", f"[node name=\"{Path(filename).stem}\" type=\"Node3D\"]", ""]
    for name, rel_path, scale, yaw, x, y, z in nodes:
        lines += [
            f"[node name=\"{name}\" parent=\".\" instance=ExtResource(\"{resource_ids[rel_path]}\")]",
            f"transform = {env7._transform_line(scale, yaw, x, y, z)}",
            "",
        ]
    (OUT / filename).write_text("\n".join(lines), encoding="utf-8")
    scan_sources = sorted({rel for _n, rel, _s, _yaw, _x, _y, _z in nodes if not ("_round8" in rel or "_round7" in rel)})
    return {
        "output": f"assets/models/environment/{filename}",
        "use": use,
        "license": "wrapper composition only; referenced CC0 scan payloads are instanced in-place and procedural clutter is project-generated",
        "source_scan_assets": scan_sources,
        "scan_payload_duplicated": False,
        "composition_note": note,
    }


def write_palm_cluster_wrappers() -> list[dict]:
    rows = []
    common_note = "drop-in close/mid tropical cluster: use instead of procedural fan palms; rotate and vary spacing, never clone as a wall"
    rows.append(write_composition_scene(
        "hero_coconut_palm_cluster_round8_a.tscn",
        "olive corrected 11m coconut palm with continuous grass/fern/litter grounding for the Fort/Pettah hero verge",
        [
            ("OliveCoconutPalm", "coconut_palm_realistic_a_round8_olive.glb", 1.0, 0.18, 0.0, 0.0, 0.0),
            ("PalmContact", "palm_base_contact_card_round7.glb", 1.0, 0.3, 0.0, 0.006, 0.0),
            ("PalmFallenFronds", "palm_base_litter_ring_round7.glb", 1.0, -0.22, 0.03, 0.010, -0.02),
            ("DenseGrassSouth", "dense_tropical_grass_strip_round8.glb", 0.48, 0.42, 0.36, 0.0, 0.65),
            ("FernAccent", "fern_undergrowth_cluster_round8.glb", 0.68, -0.5, -0.72, 0.0, 0.54),
            ("FineLitter", "leaf_litter_patch_round7.glb", 1.15, 0.9, -0.34, 0.0, -0.55),
            ("ScanGrassA", "grass_clump.glb", 0.95, 0.1, 0.95, 0.03, -0.40),
            ("MossyRockAccent", "mossy_rocks.glb", 0.62, -0.8, -0.95, 0.03, -0.52),
        ],
        common_note,
    ))
    rows.append(write_composition_scene(
        "hero_coconut_palm_cluster_round8_b.tscn",
        "shorter olive coconut palm and drier understorey variation for imperfect asymmetrical close corridors",
        [
            ("OliveCoconutPalmB", "coconut_palm_realistic_b_round8_olive.glb", 1.0, -0.32, 0.0, 0.0, 0.0),
            ("PalmContact", "palm_base_contact_card_round7.glb", 1.0, -0.1, 0.0, 0.006, 0.0),
            ("DenseDryGrass", "dense_dry_bunchgrass_strip_round8.glb", 0.45, -0.4, -0.28, 0.0, 0.60),
            ("FernAccent", "fern_undergrowth_cluster_round8.glb", 0.58, 0.8, 0.74, 0.0, 0.47),
            ("BrokenCurbAccent", "broken_curb_rubble_cluster_round8.glb", 0.66, 0.7, -0.80, 0.0, -0.42),
            ("ScanMeadowGrass", "meadow_grass_patch.glb", 0.74, -0.7, 0.88, 0.025, -0.48),
            ("ScanBananaLayer", "banana_plant.glb", 0.64, 2.0, -1.42, 0.0, 0.82),
        ],
        common_note,
    ))
    rows.append(write_composition_scene(
        "hero_mixed_palm_cluster_round8_date.tscn",
        "ragged date-palm/coconut species mix for breaking silhouette repetition near buildings",
        [
            ("DatePalm", "date_palm_realistic_round8_olive.glb", 0.96, 0.25, -0.30, 0.0, 0.0),
            ("CoconutBehind", "coconut_palm_realistic_b_round8_olive.glb", 0.78, 2.6, 1.35, 0.0, -1.25),
            ("DateContact", "palm_base_contact_card_round7.glb", 0.9, 0.1, -0.30, 0.006, 0.0),
            ("MixedUndergrowth", "mixed_verge_undergrowth_strip_round8.glb", 0.55, 0.2, 0.0, 0.0, 0.62),
            ("ScanBracken", "bracken_fern.glb", 0.72, -0.6, -1.0, 0.02, 0.45),
            ("ScanRock", "granite_boulder.glb", 0.45, 0.9, 1.0, 0.02, 0.50),
        ],
        common_note + "; use only occasionally because date palm has a distinctive silhouette",
    ))
    rows.append(write_composition_scene(
        "hero_fan_palm_garden_cluster_round8.tscn",
        "dense fan-palm/foxtail garden-edge cluster for occasional semi-urban frontage occlusion",
        [
            ("FanPalm", "fan_palm_realistic_round8_olive.glb", 0.92, -0.2, -0.35, 0.0, 0.0),
            ("FoxtailBehind", "foxtail_palm_midground_round8_olive.glb", 0.72, 2.7, 1.05, 0.0, -1.05),
            ("MixedUndergrowth", "mixed_verge_undergrowth_strip_round8.glb", 0.52, -0.35, 0.0, 0.0, 0.56),
            ("ScanTreeFern", "tree_fern.glb", 0.66, 1.5, -1.12, 0.0, 0.65),
            ("FineLitter", "leaf_litter_patch_round7.glb", 1.1, 0.2, 0.62, 0.0, -0.44),
        ],
        common_note + "; fan palm is visually strong, so use as an occasional garden accent rather than the main coconut row",
    ))
    return rows


def write_architecture_and_edge_wrappers() -> list[dict]:
    return [
        write_composition_scene(
            "scan_pettah_market_frontage_round8.tscn",
            "scan-dominant irregular market/frontage composition for Pettah edges with physical clutter occluding seams",
            [
                ("AsianShophouse", "streetscape_asian_shophouse_row.glb", 1.0, 0.0, -3.8, 0.0, 0.0),
                ("IndianMarketRow", "streetscape_indian_market_row.glb", 0.98, 0.08, 4.0, 0.0, 0.35),
                ("OpenMarketCanopy", "streetscape_open_air_market.glb", 0.82, -0.16, 0.4, 0.0, 4.1),
                ("TeaStall", "street_tea_stall.glb", 0.92, 0.46, -5.8, 0.0, 3.0),
                ("FruitCart", "street_fruit_vendor_cart.glb", 0.95, -0.4, 5.7, 0.0, 3.15),
                ("VendorCrates", "street_vendor_crate_cluster_round8.glb", 0.9, 0.3, -1.1, 0.0, 2.85),
                ("FacadeContactA", "architecture_base_grime_strip_round8.glb", 1.0, 0.0, -3.7, 0.008, -2.7),
                ("FacadeContactB", "architecture_base_grime_strip_round8.glb", 1.0, 0.06, 4.0, 0.008, -2.5),
                ("BrokenCurb", "broken_curb_rubble_cluster_round8.glb", 0.82, -0.2, 2.6, 0.0, -2.7),
                ("GrassSeam", "mixed_verge_undergrowth_strip_round8.glb", 0.58, 0.2, -6.1, 0.0, -2.45),
            ],
            "reference composition only: integration may use components directly; offsets intentionally break repeated rectangular-row rhythm",
        ),
        write_composition_scene(
            "scan_railway_node_detail_round8.tscn",
            "scan railway/station context with ballast detail, weeds, stall clutter and grounded architecture for Ja-Ela edges",
            [
                ("BrickStation", "railway_station_brick.glb", 0.92, 0.03, -5.6, 0.0, 1.1),
                ("StationCanopy", "railway_bus_station_canopy.glb", 0.88, -0.03, 5.4, 0.0, 0.8),
                ("OpenMarketKiosk", "streetscape_open_air_market.glb", 0.66, 0.25, 0.6, 0.0, 4.4),
                ("FoodCart", "street_food_cart_a.glb", 0.92, -0.55, -1.7, 0.0, 3.65),
                ("BallastDetailA", "rail_ballast_detail_strip_round8.glb", 1.0, 0.0, -2.0, 0.012, -3.0),
                ("BallastDetailB", "rail_ballast_detail_strip_round8.glb", 1.0, 0.0, 2.0, 0.012, -3.0),
                ("StationBaseA", "architecture_base_grime_strip_round8.glb", 1.0, 0.03, -5.6, 0.008, -2.2),
                ("StationBaseB", "architecture_base_grime_strip_round8.glb", 1.0, -0.03, 5.4, 0.008, -2.4),
                ("VergeWeeds", "rail_verge_weed_strip_round8.glb", 0.82, 0.05, 0.0, 0.0, -4.0),
                ("VendorCrates", "street_vendor_crate_cluster_round8.glb", 0.76, 0.8, 2.8, 0.0, 3.3),
            ],
            "reference composition only: rotate/register against actual track/platform orientation and keep rails/train paths unchanged",
        ),
        write_composition_scene(
            "guardrail_foreground_assembly_round8.tscn",
            "weathered guardrail leading-line assembly with weeded posts, shoulder grime and leaf litter for low cinematic foregrounds",
            [
                ("GuardrailBeam", "guardrail_w_beam_segment_round7.glb", 1.0, 0.0, 0.0, 0.0, 0.0),
                ("WeededPostA", "guardrail_post_weeded_detail_round8.glb", 1.0, 0.0, -1.18, 0.0, 0.10),
                ("WeededPostB", "guardrail_post_weeded_detail_round8.glb", 0.95, 0.12, 1.18, 0.0, 0.10),
                ("ShoulderGrime", "road_shoulder_edge_grime_strip_round8.glb", 1.0, 0.0, 0.0, 0.006, 0.55),
                ("DryGrassSeam", "dense_dry_bunchgrass_strip_round8.glb", 0.52, 0.0, 0.0, 0.0, 0.92),
                ("LitterAccent", "leaf_litter_patch_round7.glb", 0.95, 0.7, -0.65, 0.0, 0.42),
            ],
            "align local X with road tangent; use at frame edges/curves as a reference-like leading line without entering collision lanes",
        ),
    ]


# ---------------------------------------------------------------------------
# Main/manifest/validation
# ---------------------------------------------------------------------------

def build_rail_verge_weed_strip() -> dict:
    rng = np.random.default_rng(6901)
    dry_mat = _foliage_material("dry_bunchgrass_blades_round8.png", 0.19)
    grass_mat = _foliage_material("tropical_grass_blades_round8.png", 0.19)
    litter_mat = env7._pbr_material(_tex("leaf_litter_fine_scatter_round8.png"), alpha_mode="MASK", alpha_cutoff=0.12, double_sided=True, roughness=0.97)
    stone_mat = env7._pbr_material(env7._noise_texture(6910, (78, 73, 64)), roughness=0.98)
    scene = trimesh.Scene()
    patch = env7._irregular_patch(1.85, 0.48, litter_mat, 6902, segments=42)
    patch.apply_translation((0.0, 0.004, 0.0))
    scene.add_geometry(patch, geom_name="long_irregular_leaf_grit_base")
    for i in range(16):
        x = -1.8 + i * 0.24 + float(rng.uniform(-0.06, 0.06))
        z = float(rng.uniform(-0.32, 0.32))
        mat = dry_mat if i % 3 else grass_mat
        h = float(rng.uniform(0.28, 0.56))
        scene.add_geometry(env7._vertical_card(h*1.20, h, float(rng.uniform(-0.65, 0.65)), (x, 0.0, z), mat), geom_name=f"rail_verge_weed_{i:02d}")
    for i in range(18):
        x = float(rng.uniform(-1.85, 1.85))
        z = float(rng.uniform(-0.40, 0.40))
        s = float(rng.uniform(0.014, 0.042))
        scene.add_geometry(_small_rock(6920+i, (s*1.4, s*0.62, s), (x, 0.0, z), stone_mat), geom_name=f"verge_grit_stone_{i:02d}")
    row = env7._export_scene(scene, "rail_verge_weed_strip_round8.glb")
    row.update({
        "use": "4m mixed dry/green weeds, grit and leaf accumulation for railway verges and embankment shoulders",
        "integration_note": "tile only in visible crossing approaches; avoid covering rails, signage or barrier mechanisms",
    })
    return row


def validate_texture_inputs() -> list[dict]:
    names = [
        "tropical_grass_blades_round8.png",
        "dry_bunchgrass_blades_round8.png",
        "fern_understorey_card_round8.png",
        "leaf_litter_fine_scatter_round8.png",
        "vehicle_contact_shadow_round8.png",
        "pedestrian_contact_shadow_round8.png",
        "train_bogie_contact_shadow_round8.png",
        "architecture_base_grime_round8.png",
        "rail_ballast_oil_grime_round8.png",
        "road_shoulder_edge_grime_round8.png",
    ]
    rows = []
    for name in names:
        path = WORLD_TEX / name
        if not path.exists():
            raise FileNotFoundError(f"required round-8 texture missing: {path}")
        img = Image.open(path).convert("RGBA")
        alpha = np.asarray(img)[:, :, 3] / 255.0
        rows.append({
            "output": f"assets/textures/world/{name}",
            "size": list(img.size),
            "alpha_mean": round(float(alpha.mean()), 4),
            "alpha_max": round(float(alpha.max()), 4),
            "license": "procedural project-generated texture (CC0-compatible)",
        })
    return rows


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    WORLD_TEX.mkdir(parents=True, exist_ok=True)
    # Generate only round-8 inputs; do not regenerate unrelated signage/base textures.
    texture_gen.generate_round8_environment_inputs(1024)

    palm_rows = [
        build_olive_palm_variant(
            "coconut_palm_realistic_a_round8_olive.glb",
            "coconut_palm_realistic_a.glb",
            "primary close/mid 11m coconut palm replacement; olive material correction for hero corridors",
            1.0,
        ),
        build_olive_palm_variant(
            "coconut_palm_realistic_b_round8_olive.glb",
            "coconut_palm_realistic_b.glb",
            "shorter/ragged close/mid coconut palm replacement with corrected double-sided olive scan material",
            1.0,
        ),
        build_olive_palm_variant(
            "date_palm_realistic_round8_olive.glb",
            "date_palm_realistic.glb",
            "occasional ragged date-palm species variation; green portions muted while dry orange fronds remain natural",
            0.86,
        ),
        build_olive_palm_variant(
            "fan_palm_realistic_round8_olive.glb",
            "fan_palm_realistic.glb",
            "occasional dense fan-palm garden/frontage accent with restrained olive material response",
            0.92,
        ),
        build_olive_palm_variant(
            "foxtail_palm_midground_round8_olive.glb",
            "foxtail_palm_midground.glb",
            "slender midground foxtail variation; use sparingly behind closer coconut/broadleaf layers",
            0.90,
        ),
    ]

    entries: list[dict] = []
    entries.append(build_dense_grass_strip("dense_tropical_grass_strip_round8.glb", "tropical_grass_blades_round8.png", 6101, dry=False))
    entries.append(build_dense_grass_strip("dense_dry_bunchgrass_strip_round8.glb", "dry_bunchgrass_blades_round8.png", 6102, dry=True))
    entries.append(build_fern_cluster())
    entries.append(build_mixed_verge_strip())
    entries.append(build_rail_ballast_detail_strip())
    entries.append(build_rail_verge_weed_strip())
    entries.append(build_foreground_weed_stone_cluster())
    entries.append(build_vendor_crate_cluster())
    entries.append(build_broken_curb_cluster())
    entries.append(build_guardrail_post_detail())
    entries.extend(build_contact_cards())

    wrappers = write_palm_cluster_wrappers() + write_architecture_and_edge_wrappers()
    textures = validate_texture_inputs()

    manifest = {
        "generated_by": "tools/build_environment_round8_assets.py",
        "license_summary": "Round-8 procedural meshes/cards/textures are deterministic project-generated assets. Palm variants are derivatives of staged Mint.gg CC0 GLBs with embedded scan payload regraded in-place; wrapper scenes instance existing CC0 scan derivatives without payload duplication. No reference-image pixels or copyrighted assets are used.",
        "round8_palm_material_variants": palm_rows,
        "round8_assets": entries,
        "round8_composition_wrappers": wrappers,
        "texture_inputs": textures,
        "integration_notes": [
            "Use the round8_olive palm GLBs in close/mid hero corridors instead of procedural CoconutPalms; retain procedural palms only as distant silhouettes if needed.",
            "The palm scan payload is geometry-authored rather than a rectangular alpha billboard: doubleSided plus baked olive diffuse/ORM correction is the intended material fix. Do not apply runtime albedo multipliers.",
            "Dense grass/verge strips are modular 4m close-range layers. Tile with lateral jitter and mix with scanned grass/fern/banana/bamboo; do not stretch them into flat walls.",
            "Round-8 contact cards strengthen localized tire/foot/bogie pressure while keeping broad occlusion faint. Place millimetres above the receiver and use restrained opacity in GL Compatibility.",
            "Rail ballast/oil/weed strips are visual detail only and must not cover rail-head glints, crossing equipment, collision or train paths.",
            "Architecture compositions are optional scan-dominant reference arrangements. Their purpose is to occlude seams and procedural rectangular masses with real scan frontage, stalls, grime, curb damage and vegetation rather than adding more clean boxes.",
            "Guardrail foreground assembly provides a low road-level leading line/occluder matching the reference language; align local X with road tangent and keep it outside collision lanes.",
            "All foliage cards use alpha MASK with color-bled transparent RGB to avoid black mip fringes. Preserve mipmaps and do not premultiply alpha.",
        ],
        "validation": {
            "glb_bounds_grounding": "every generated GLB is checked non-empty and min_y >= -0.015m by the shared exporter",
            "palm_variants": "TANGENT attributes verified after export; geometry accessors unchanged, only embedded diffuse/ORM image bytes and material doubleSided flags changed",
            "embedded_pbr": "procedural GLBs embed generated textures; scan palm variants retain diffuse/normal/ORM embedded payloads",
            "tangents": "alpha-card/contact assets intentionally use non-normal-mapped materials; scan palm variants preserve existing tangent arrays",
        },
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"manifest written: {MANIFEST} ({len(entries)} GLB assets, {len(wrappers)} wrappers, {len(palm_rows)} palm variants)")


if __name__ == "__main__":
    main()
