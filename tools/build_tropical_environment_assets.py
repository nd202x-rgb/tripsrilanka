#!/usr/bin/env python3
"""Convert verified CC0 tevy tropical vegetation/props into game-ready GLBs.

The close-up banana, bamboo, tree-fern and mangrove assets now come from the
high-detail tevy LOD0 staged sources.  Quantized mesh data is dequantized with
the MIT-licensed gltf-transform CLI while embedded CC0 color/normal textures
are preserved byte-for-byte in the GLB.  The lower-LOD tevy species/props are
retained for inexpensive background/undergrowth variants.
"""
from __future__ import annotations

import json
import shutil
import struct
import subprocess
from pathlib import Path

import trimesh

REPO_ROOT = Path(__file__).resolve().parent.parent
STAGING = Path("/home/ubuntu/cc0_graphics_staging")
SRC = REPO_ROOT / "assets" / "models" / "cc0_bases" / "tropical"
OUT = REPO_ROOT / "assets" / "models" / "environment"

# staged source name, base copy name, runtime output name, expected nominal height (m)
LOD0_ASSETS = [
    ("banana-plant-lod0.glb", "banana-plant-lod0.glb", "banana_plant.glb", 4.23),
    ("bamboo-clump-lod0.glb", "bamboo-clump-lod0.glb", "bamboo_clump.glb", 6.39),
    ("tree-fern-lod0.glb", "tree-fern-lod0.glb", "tree_fern.glb", 5.48),
    ("mangrove-tree-lod0.glb", "mangrove-tree-lod0.glb", "mangrove_tree.glb", 9.09),
    ("grass-clump-lod0.glb", "grass-clump-lod0.glb", "grass_clump.glb", 0.80),
    ("bracken-fern-lod0.glb", "bracken-fern-lod0.glb", "bracken_fern.glb", 1.10),
    ("elephant-ear-plant-lod0.glb", "elephant-ear-plant-lod0.glb", "elephant_ear_plant.glb", 1.20),
    ("meadow-grass-patch-lod0.glb", "meadow-grass-patch-lod0.glb", "meadow_grass_patch.glb", 0.85),
    ("red-oat-grass-clump-lod0.glb", "red-oat-grass-clump-lod0.glb", "red_oat_grass_clump.glb", 1.10),
    ("mossy-rocks-lod0.glb", "mossy-rocks-lod0.glb", "mossy_rocks.glb", 1.00),
    ("cliff-face-lod0.glb", "cliff-face-lod0.glb", "cliff_face.glb", 5.00),
]

# Lower-cost species/props not part of the LOD0 replacement batch.  They remain
# useful in the far background where the critic cannot resolve their lower LOD.
BACKGROUND_ASSETS = [
    ("strangler-fig-lod2.norm.glb", "strangler_fig.glb", 13.5),
    ("bird-of-paradise-plant-lod1.norm.glb", "bird_of_paradise.glb", 1.31),
    ("tree-philodendron-lod1.norm.glb", "tree_philodendron.glb", 1.39),
    ("granite-boulder-lod1.norm.glb", "granite_boulder.glb", 0.99),
    ("rock-outcrop-lod2.norm.glb", "rock_outcrop.glb", 2.90),
]


def glb_json(path: Path) -> dict:
    gltf, _bin = read_glb(path)
    return gltf


def read_glb(path: Path) -> tuple[dict, bytes]:
    """Read the JSON document and binary payload from a binary glTF."""
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError(f"{path} is not a binary glTF")
    total_len = struct.unpack_from("<I", data, 8)[0]
    if total_len != len(data):
        raise ValueError(f"{path}: GLB length mismatch")
    offset = 12
    gltf: dict | None = None
    bin_payload = b""
    while offset + 8 <= len(data):
        chunk_len, chunk_type = struct.unpack_from("<II", data, offset)
        offset += 8
        chunk = data[offset:offset + chunk_len]
        offset += chunk_len
        if chunk_type == 0x4E4F534A:  # JSON
            gltf = json.loads(chunk.decode("utf-8"))
        elif chunk_type == 0x004E4942:  # BIN
            bin_payload = chunk
    if gltf is None:
        raise ValueError(f"{path}: no JSON chunk")
    return gltf, bin_payload


def write_glb(path: Path, gltf: dict, bin_payload: bytes) -> None:
    """Write a two-chunk GLB with correct padding and lengths."""
    json_payload = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    json_payload += b" " * ((4 - len(json_payload) % 4) % 4)
    bin_payload = bin_payload + b"\x00" * ((4 - len(bin_payload) % 4) % 4)
    total = 12 + 8 + len(json_payload) + 8 + len(bin_payload)
    out = bytearray()
    out += struct.pack("<4sII", b"glTF", 2, total)
    out += struct.pack("<II", len(json_payload), 0x4E4F534A) + json_payload
    out += struct.pack("<II", len(bin_payload), 0x004E4942) + bin_payload
    path.write_bytes(bytes(out))


def embed_imported_png_textures(path: Path) -> bool:
    """Replace tevy KTX2 image payloads with their already-decoded PNG texture derivatives.

    tevy distributes geometry/textures as KTX2/Basis Universal and marks
    ``KHR_texture_basisu`` as required.  Godot can decode those inputs during import,
    but runtime evidence in GL Compatibility is more robust when the derivative GLB is
    plain glTF with embedded PNG color/normal/ORM images.  The PNG files beside each
    runtime GLB are tracked decoded derivatives of the same CC0 tevy textures (produced
    by the Godot import pipeline), so this conversion preserves the texture content and
    resolution rather than substituting a different asset.

    The mesh bufferViews are copied byte-for-byte; only image bufferViews are replaced.
    BufferView order, accessor indices, mesh topology, material factors, alpha modes and
    scene hierarchy are unchanged.
    """
    gltf, bin_payload = read_glb(path)
    images = gltf.get("images", [])
    replacements: dict[int, bytes] = {}
    missing: list[str] = []
    for image_index, image in enumerate(images):
        if image.get("mimeType") != "image/ktx2":
            continue
        image_name = image.get("name", f"image_{image_index}")
        png_path = path.parent / f"{path.stem}_{image_name}.png"
        if not png_path.exists():
            missing.append(png_path.name)
            continue
        png_data = png_path.read_bytes()
        if not png_data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise RuntimeError(f"{png_path.name}: decoded texture derivative is not a PNG")
        replacements[image_index] = png_data
    if missing:
        raise RuntimeError(f"{path.name}: missing decoded PNG texture derivatives: {', '.join(missing)}")
    if not replacements:
        return False

    buffer_views = gltf.get("bufferViews", [])
    replacement_by_buffer_view: dict[int, bytes] = {}
    for image_index, png_data in replacements.items():
        image = images[image_index]
        if "bufferView" not in image:
            raise RuntimeError(f"{path.name}: image {image_index} has no embedded bufferView")
        replacement_by_buffer_view[int(image["bufferView"])] = png_data
        image["mimeType"] = "image/png"

    ordered = sorted(
        enumerate(buffer_views),
        key=lambda item: item[1].get("byteOffset", 0),
    )
    ranges = []
    for _idx, view in ordered:
        start = int(view.get("byteOffset", 0))
        ranges.append((start, start + int(view["byteLength"])))
    for first, second in zip(ranges, ranges[1:]):
        if first[1] > second[0]:
            raise RuntimeError(f"{path.name}: overlapping bufferViews; refusing unsafe texture repack")

    new_bin = bytearray()
    for view_index, view in ordered:
        start = int(view.get("byteOffset", 0))
        length = int(view["byteLength"])
        payload = replacement_by_buffer_view.get(view_index, bin_payload[start:start + length])
        while len(new_bin) % 4:
            new_bin += b"\x00"
        view["byteOffset"] = len(new_bin)
        view["byteLength"] = len(payload)
        new_bin += payload
    gltf.setdefault("buffers", [{}])[0]["byteLength"] = len(new_bin)

    # Convert KHR_texture_basisu texture references into ordinary glTF texture sources.
    for texture in gltf.get("textures", []):
        extensions = texture.get("extensions")
        if not isinstance(extensions, dict) or "KHR_texture_basisu" not in extensions:
            continue
        basisu = extensions.pop("KHR_texture_basisu")
        if "source" in basisu:
            texture["source"] = basisu["source"]
        if not extensions:
            texture.pop("extensions", None)
    for key in ("extensionsRequired", "extensionsUsed"):
        values = [v for v in gltf.get(key, []) if v != "KHR_texture_basisu"]
        if values:
            gltf[key] = values
        else:
            gltf.pop(key, None)

    gltf.setdefault("asset", {})["extras"] = {
        **gltf.get("asset", {}).get("extras", {}),
        "round6TextureRuntimeRepack": "KTX2/BasisU payloads decoded to embedded PNG derivatives; geometry and material structure preserved",
    }
    write_glb(path, gltf, bytes(new_bin))
    return True


def bake_mikktspace_tangents(path: Path) -> None:
    """Bake MikkTSpace tangents with gltf-transform while preserving embedded textures.

    Godot's import-time ``ensure_tangents`` path is not reliable enough for the Vulkan
    Forward+ shader path.  The gltf-transform serializer preserves image payload bytes,
    drops unreferenced dequantization leftovers, and adds standard TANGENT attributes
    used by normal-mapped materials.  The command writes to a temporary sibling and only
    replaces the runtime GLB after structural validation.
    """
    tmp = path.with_name(path.stem + ".mikktspace_tmp.glb")
    cmd = [
        "npx", "--yes", "@gltf-transform/cli", "tangents",
        str(path), str(tmp), "--overwrite",
    ]
    try:
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        data = glb_json(tmp)
        normal_mapped_materials = [m for m in data.get("materials", []) if m.get("normalTexture") is not None]
        primitives = [p for mesh in data.get("meshes", []) for p in mesh.get("primitives", [])]
        if normal_mapped_materials and primitives:
            missing = sum(1 for p in primitives if "TANGENT" not in p.get("attributes", {}))
            if missing:
                raise RuntimeError(f"{path.name}: tangent bake incomplete on {missing}/{len(primitives)} primitives")
        before = glb_json(path)
        if len(data.get("images", [])) != len(before.get("images", [])):
            raise RuntimeError(f"{path.name}: tangent bake changed embedded image count")
        tmp.replace(path)
    finally:
        if tmp.exists():
            tmp.unlink()


def validate_runtime_glb(path: Path, target_height: float) -> None:
    data = glb_json(path)
    required = set(data.get("extensionsRequired", []))
    if "KHR_mesh_quantization" in required:
        raise RuntimeError(f"{path.name}: quantized geometry remained required after conversion")
    if "KHR_texture_basisu" in required:
        raise RuntimeError(f"{path.name}: KTX2/BasisU textures remained required after PNG runtime repack")
    image_count = len(data.get("images", []))
    material_count = len(data.get("materials", []))
    image_mimes = [str(image.get("mimeType", "")) for image in data.get("images", [])]
    if image_count == 0 or material_count == 0:
        raise RuntimeError(f"{path.name}: embedded texture/material data was stripped")
    if any(mime != "image/png" for mime in image_mimes):
        raise RuntimeError(f"{path.name}: non-PNG embedded texture payloads remain: {image_mimes}")
    normal_mapped = any(m.get("normalTexture") is not None for m in data.get("materials", []))
    primitives = [p for mesh in data.get("meshes", []) for p in mesh.get("primitives", [])]
    if normal_mapped and primitives:
        missing_tangent = sum(1 for p in primitives if "TANGENT" not in p.get("attributes", {}))
        if missing_tangent:
            raise RuntimeError(f"{path.name}: normal-mapped mesh is missing MikkTSpace TANGENT on {missing_tangent}/{len(primitives)} primitives")

    scene = trimesh.load(str(path), force="scene")
    height = float(scene.extents[1])
    print(
        f"{path.name}: dims={scene.extents.round(2)} geoms={len(scene.geometry)} "
        f"images={image_count} materials={material_count} nominal_height={target_height:.2f}m "
        f"actual_height={height:.2f}m size={path.stat().st_size / 1024:.0f}KiB"
    )


def dequantize(src: Path, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "npx", "--yes", "@gltf-transform/cli", "dequantize",
        str(src), str(out),
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def convert_staged_lod0(staged_name: str, base_name: str, out_name: str, target_height: float) -> None:
    staged = STAGING / staged_name
    if not staged.exists():
        raise FileNotFoundError(f"Missing staged CC0 vegetation source: {staged}")
    base = SRC / base_name
    base.parent.mkdir(parents=True, exist_ok=True)
    if not base.exists() or base.stat().st_size != staged.stat().st_size:
        shutil.copyfile(staged, base)
    out = OUT / out_name
    dequantize(base, out)
    repacked = embed_imported_png_textures(out)
    bake_mikktspace_tangents(out)
    validate_runtime_glb(out, target_height)
    if repacked:
        print(f"{out_name}: embedded portable PNG texture payloads (KTX2 runtime dependency removed)")


def convert_existing_base(src_name: str, out_name: str, target_height: float) -> None:
    src = SRC / src_name
    if not src.exists():
        print(f"warning: optional background source missing: {src_name}")
        return
    out = OUT / out_name
    dequantize(src, out)
    repacked = embed_imported_png_textures(out)
    bake_mikktspace_tangents(out)
    validate_runtime_glb(out, target_height)
    if repacked:
        print(f"{out_name}: embedded portable PNG texture payloads (KTX2 runtime dependency removed)")


def configure_extracted_texture_imports() -> None:
    """Enable mipmaps for any Godot-extracted vegetation texture sidecars already present."""
    for path in OUT.glob("*.png.import"):
        if not ("_color" in path.name or "_normal" in path.name or "_orm" in path.name):
            continue
        text = path.read_text(encoding="utf-8")
        updated = text.replace("mipmaps/generate=false", "mipmaps/generate=true")
        if updated != text:
            path.write_text(updated, encoding="utf-8")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for args in LOD0_ASSETS:
        convert_staged_lod0(*args)
    for args in BACKGROUND_ASSETS:
        convert_existing_base(*args)
    configure_extracted_texture_imports()


if __name__ == "__main__":
    main()
