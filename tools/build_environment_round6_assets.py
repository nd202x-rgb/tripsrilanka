#!/usr/bin/env python3
"""Round-6 environment asset preparation: detailed architecture, surfaces and sky candidate.

This script is intentionally asset-only.  It does not edit world/gameplay integration.
Architecture inputs are staged Mint.gg CC0 photogrammetry GLBs; surface inputs are
ambientCG CC0 derivatives or fully procedural noise/decals; the sky candidate is a
Poly Haven CC0 pure-sky HDR panorama.  Binary mesh and embedded texture payloads are
preserved while root transforms are normalized to plausible real-world dimensions.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import struct
import sys
from pathlib import Path

import trimesh

REPO_ROOT = Path(__file__).resolve().parent.parent
TOOLS = REPO_ROOT / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import texture_gen  # noqa: E402
from build_tropical_environment_assets import bake_mikktspace_tangents  # noqa: E402

STAGING = Path("/home/ubuntu/cc0_graphics_staging")
ARCH_STAGING = STAGING / "mint_architecture_extra"
SKY_STAGING = STAGING / "polyhaven_skies"
BASE_OUT = REPO_ROOT / "assets" / "models" / "cc0_bases" / "tropical"
OUT = REPO_ROOT / "assets" / "models" / "environment"
WORLD_TEX = REPO_ROOT / "assets" / "textures" / "world"
MANIFEST = OUT / "environment_round6_asset_manifest.json"
SURFACE_MANIFEST = WORLD_TEX / "round6_environment_surface_manifest.json"

# output, source, sha256, target height, use note, manually judged orientation note.
# Target heights are deliberate architectural judgments rather than normalized-source
# scaling guesses: the sources contain ground/roof clutter and are all normalized near 2m.
ARCHITECTURE_EXTRA = [
    (
        "streetscape_corner_grocery_store.glb",
        "corner-grocery-store.glb",
        "cd4d2813b7852c55011ae0c9b03852be2a2339b5c0fbd8d56d40e9f59d392ad6",
        6.8,
        "compact two-storey corner grocery/storefront; close-mid streetscape hero or corner filler",
        "frontage orientation visually validated in round-6 contact probe; use local +Z as primary display/front side",
    ),
    (
        "streetscape_small_retail_shop.glb",
        "small-retail-shop-building.glb",
        "d0f7fccecfd3646dadf9b206301701f8178dc499084a55c069b350e0a8289bc6",
        5.0,
        "single/1.5-storey small retail parade with realistic signage/roof clutter",
        "frontage orientation visually validated in round-6 contact probe; use local +Z as primary display/front side",
    ),
    (
        "streetscape_roadside_dhaba.glb",
        "roadside-dhaba-restaurant.glb",
        "389aa975d5bee367b20bdb33f2ed048ae9839bb12abd54380483d26e7bef7463",
        4.2,
        "open roadside eatery/dhaba with awnings and small-scale clutter; ideal bus-stop/shopfront edge dressing",
        "frontage orientation visually validated in round-6 contact probe; use local +Z as primary display/front side",
    ),
    (
        "streetscape_open_air_market.glb",
        "open-air-street-market.glb",
        "d3ce100fe6aedf826390ddb3baed5662829b53c88b8bbfd157afc46345fc89c9",
        4.0,
        "low open-air market canopy/stall cluster; use at set-back verges rather than roadway",
        "frontage orientation visually validated in round-6 contact probe; use local +Z as primary display/front side",
    ),
    (
        "streetscape_downtown_storefront_row.glb",
        "downtown-storefront-row.glb",
        "a905b19dafcb8206e47d269e3e9fcce3ae2343c3f457950a99de63eb796a673e",
        7.2,
        "wider dense storefront row for town corridor midground infill and varied parapet rhythm",
        "frontage orientation visually validated in round-6 contact probe; use local +Z as primary display/front side",
    ),
    (
        "railway_bus_station_canopy.glb",
        "bus-station.glb",
        "22866564a8df63f5e5f9288f6c93bf97c979ff7a43c5d424724e9aca61cd1fe8",
        4.3,
        "long low station/canopy structure; usable as bus-station or railway platform context at a setback",
        "long axis remains local X; opening/front side visually validated in round-6 contact probe as local +Z",
    ),
    (
        "residential_bahay_na_bato_house.glb",
        "bahay-na-bato-house.glb",
        "e0bcc78140c1cb4aad1f8e7806f23ab88719e40d2ef5c62057cf56c065be1eff",
        7.0,
        "two-storey tropical colonial house with deep facade detail; occasional low-density residential break",
        "frontage orientation visually validated in round-6 contact probe; use local +Z as primary display/front side",
    ),
    (
        "residential_bangladeshi_village_house.glb",
        "bangladeshi-village-house.glb",
        "0d925257fcbe75c90a719d97c9fcdb7231629641e763d44f7a79d5f2b8a05273",
        4.6,
        "low weathered rural/village house for sparse outer-road sections",
        "frontage orientation visually validated in round-6 contact probe; use local +Z as primary display/front side",
    ),
    (
        "residential_colonial_style_house.glb",
        "colonial-style-house.glb",
        "94c9687b06e3e3071f4e35d3c7b124d341f8dd5eea2b7bd61a39ba4e2e34878b",
        6.8,
        "weathered colonial-style house for low-density tropical streetscape variation",
        "frontage orientation visually validated in round-6 contact probe; use local +Z as primary display/front side",
    ),
    (
        "residential_10_marla_house.glb",
        "10-marla-house.glb",
        "ce75ec70f87e55cc77bae452a2c3c2f82195d1b5acf2882728e1dcdb2d5d2e36",
        6.4,
        "suburban two-storey house with compound-like massing; sparse background variation only",
        "frontage orientation visually validated in round-6 contact probe; use local +Z as primary display/front side",
    ),
]


# Selectively approved extra Mint palms from the round-6 visual preview.  The
# coconut-with-coconuts asset is deliberately excluded as too cartoonish; bottle/areca
# are excluded because their bases/pots require cleanup.  Date/fan are near-building
# variation, while foxtail is a restrained midground variant only.
PALM_EXTRA = [
    (
        "date_palm_realistic.glb",
        "date-palm-tree.glb",
        "ec0afed5e6d6ca5857fc5e8f4db1b5413b42a05f1f11a1da1a2a0119d8f6c7c0",
        8.5,
        "ragged detailed date-palm crown for sparse near-building/verge variation",
    ),
    (
        "fan_palm_realistic.glb",
        "fan-palm-tree.glb",
        "2bce2e4180aae8d1af1c449d54cea20a0fbf207a1dcfdf2e8463ea73ba5becac",
        7.5,
        "dense fan-palm silhouette for occasional tropical garden/frontage accents",
    ),
    (
        "foxtail_palm_midground.glb",
        "foxtail-palm-tree.glb",
        "d4d429f41778b0c4f182c2a9669dc030fb2017fd7ffab1d91e5e402ee60850ab",
        9.0,
        "slender foxtail palm; restrained midground variation only, not a hero replacement",
    ),
]

SKY_CANDIDATE = (
    "sky_dusk_belfast_sunset_puresky_2k.hdr",
    "belfast_sunset_puresky_2k.hdr",
    "Poly Haven Belfast Sunset PureSky 2k HDR, CC0",
)


def read_glb(path: Path) -> tuple[dict, bytes, bytes]:
    data = path.read_bytes()
    if len(data) < 20 or data[:4] != b"glTF":
        raise ValueError(f"{path} is not a binary glTF")
    total_len = struct.unpack_from("<I", data, 8)[0]
    if total_len != len(data):
        raise ValueError(f"{path}: GLB length mismatch")
    json_len, json_type = struct.unpack_from("<II", data, 12)
    if json_type != 0x4E4F534A:
        raise ValueError(f"{path}: first chunk is not JSON")
    json_start = 20
    json_end = json_start + json_len
    gltf = json.loads(data[json_start:json_end].decode("utf-8"))
    return gltf, data[:12], data[json_end:]


def write_glb(path: Path, gltf: dict, header: bytes, trailing_chunks: bytes) -> None:
    payload = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    payload += b" " * ((4 - len(payload) % 4) % 4)
    json_chunk = struct.pack("<II", len(payload), 0x4E4F534A) + payload
    total = len(header) + len(json_chunk) + len(trailing_chunks)
    path.write_bytes(header[:8] + struct.pack("<I", total) + json_chunk + trailing_chunks)


def bounds(path: Path) -> tuple[list[float], list[float], list[float]]:
    scene = trimesh.load(str(path), force="scene")
    if scene.bounds is None:
        raise RuntimeError(f"{path}: no mesh bounds")
    return scene.bounds[0].tolist(), scene.bounds[1].tolist(), scene.extents.tolist()


def convert_architecture(out_name: str, source_name: str, expected_sha256: str, target_height: float, use: str, orientation_note: str) -> dict:
    source = ARCH_STAGING / source_name
    if not source.exists():
        raise FileNotFoundError(f"missing staged CC0 architecture source {source}")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest != expected_sha256:
        raise RuntimeError(f"{source_name}: sha256 mismatch ({digest}); refusing unverified asset")

    BASE_OUT.mkdir(parents=True, exist_ok=True)
    base = BASE_OUT / source_name
    if not base.exists() or base.stat().st_size != source.stat().st_size:
        shutil.copyfile(source, base)

    gltf, header, trailing = read_glb(base)
    nodes = gltf.get("nodes", [])
    scenes = gltf.get("scenes", [])
    if len(nodes) != 1 or not scenes or scenes[0].get("nodes") != [0]:
        raise RuntimeError(f"{source_name}: expected a single root mesh node; refusing unsafe conversion")
    if len(gltf.get("images", [])) < 3 or not gltf.get("materials"):
        raise RuntimeError(f"{source_name}: embedded baseColor/ORM/normal payload missing")

    mn, mx, _ = bounds(base)
    height = mx[1] - mn[1]
    if height <= 1e-5:
        raise RuntimeError(f"{source_name}: invalid vertical extent")
    scale = target_height / height
    center_x = (mn[0] + mx[0]) * 0.5
    center_z = (mn[2] + mx[2]) * 0.5

    node = nodes[0]
    node["name"] = Path(out_name).stem
    node["scale"] = [scale, scale, scale]
    node["translation"] = [-center_x * scale, -mn[1] * scale, -center_z * scale]
    node.pop("rotation", None)
    gltf.setdefault("asset", {})["generator"] = "sri-lanka-driving-sim round-6 CC0 architecture normalizer"
    gltf["asset"]["extras"] = {
        "provenance": f"Mint.gg {source_name.removesuffix('.glb')}, CC0 1.0",
        "source_sha256": digest,
        "derivativeTransform": "uniform scale, horizontal centering, ground registration; embedded PBR payload preserved",
        "targetHeightMeters": target_height,
        "manualScaleJudgment": "height chosen from asset type and normalized aspect ratio, not automatic 2m normalization",
        "orientationNote": orientation_note,
    }

    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / out_name
    write_glb(out, gltf, header, trailing)
    bake_mikktspace_tangents(out)

    parsed, _, _ = read_glb(out)
    if len(parsed.get("images", [])) != len(gltf.get("images", [])):
        raise RuntimeError(f"{out_name}: embedded image count changed")
    out_mn, _out_mx, dims = bounds(out)
    if abs(out_mn[1]) > 0.025:
        raise RuntimeError(f"{out_name}: ground registration failed, min_y={out_mn[1]}")
    if abs(dims[1] - target_height) > 0.05:
        raise RuntimeError(f"{out_name}: height {dims[1]} does not match target {target_height}")

    print(
        f"{out_name}: dims={[round(v, 2) for v in dims]} height={dims[1]:.2f}m "
        f"images={len(parsed.get('images', []))} size={out.stat().st_size / 1024:.0f}KiB"
    )
    return {
        "output": f"assets/models/environment/{out_name}",
        "base_copy": f"assets/models/cc0_bases/tropical/{source_name}",
        "source_staged": str(source),
        "source_sha256": digest,
        "license": "CC0 1.0 / public domain",
        "provenance": f"Mint.gg {source_name.removesuffix('.glb')}, CC0 1.0",
        "use": use,
        "orientation_validation": orientation_note,
        "recommended_distance": "close-mid only for grocery/dhaba/market rows; otherwise midground/background because scan edges can smear",
        "target_height_m": target_height,
        "dimensions_m": [round(float(v), 3) for v in dims],
        "ground_min_y_m": round(float(out_mn[1]), 5),
        "embedded_images": len(parsed.get("images", [])),
        "materials": len(parsed.get("materials", [])),
        "transform_preserves_embedded_pbr": True,
        "mikktspace_tangents_baked": True,
    }


def convert_palm(out_name: str, source_name: str, expected_sha256: str, target_height: float, use: str) -> dict:
    """Normalize one visually approved Mint CC0 palm while preserving embedded JPEG PBR payload."""
    source = STAGING / "mint_palms_extra" / source_name
    if not source.exists():
        raise FileNotFoundError(f"missing staged CC0 palm source {source}")
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest != expected_sha256:
        raise RuntimeError(f"{source_name}: sha256 mismatch ({digest}); refusing unverified palm asset")

    BASE_OUT.mkdir(parents=True, exist_ok=True)
    base = BASE_OUT / source_name
    if not base.exists() or base.stat().st_size != source.stat().st_size:
        shutil.copyfile(source, base)

    gltf, header, trailing = read_glb(base)
    nodes = gltf.get("nodes", [])
    scenes = gltf.get("scenes", [])
    if len(nodes) != 1 or not scenes or scenes[0].get("nodes") != [0]:
        raise RuntimeError(f"{source_name}: expected one root mesh node; refusing unsafe palm conversion")
    if len(gltf.get("images", [])) < 3 or not gltf.get("materials"):
        raise RuntimeError(f"{source_name}: embedded baseColor/ORM/normal payload missing")

    mn, mx, _ = bounds(base)
    height = mx[1] - mn[1]
    scale = target_height / height
    center_x = (mn[0] + mx[0]) * 0.5
    center_z = (mn[2] + mx[2]) * 0.5
    node = nodes[0]
    node["name"] = Path(out_name).stem
    node["scale"] = [scale, scale, scale]
    node["translation"] = [-center_x * scale, -mn[1] * scale, -center_z * scale]
    node.pop("rotation", None)
    gltf.setdefault("asset", {})["generator"] = "sri-lanka-driving-sim round-6 CC0 palm normalizer"
    gltf["asset"]["extras"] = {
        "provenance": f"Mint.gg {source_name.removesuffix('.glb')}, CC0 1.0",
        "source_sha256": digest,
        "derivativeTransform": "uniform scale, horizontal centering, ground registration; embedded PBR payload preserved",
        "targetHeightMeters": target_height,
        "visualSelection": "approved from /tmp/mint_palm_contact.jpg; cartoon coconut and pot/base-problem variants excluded",
    }

    out = OUT / out_name
    write_glb(out, gltf, header, trailing)
    bake_mikktspace_tangents(out)
    parsed, _, _ = read_glb(out)
    out_mn, _out_mx, dims = bounds(out)
    if abs(out_mn[1]) > 0.025:
        raise RuntimeError(f"{out_name}: ground registration failed, min_y={out_mn[1]}")
    if abs(dims[1] - target_height) > 0.05:
        raise RuntimeError(f"{out_name}: height {dims[1]} does not match target {target_height}")
    print(f"{out_name}: dims={[round(v, 2) for v in dims]} height={dims[1]:.2f}m images={len(parsed.get('images', []))}")
    return {
        "output": f"assets/models/environment/{out_name}",
        "base_copy": f"assets/models/cc0_bases/tropical/{source_name}",
        "source_staged": str(source),
        "source_sha256": digest,
        "license": "CC0 1.0 / public domain",
        "provenance": f"Mint.gg {source_name.removesuffix('.glb')}, CC0 1.0",
        "use": use,
        "target_height_m": target_height,
        "dimensions_m": [round(float(v), 3) for v in dims],
        "ground_min_y_m": round(float(out_mn[1]), 5),
        "embedded_images": len(parsed.get("images", [])),
        "materials": len(parsed.get("materials", [])),
        "placement_note": "use sparingly as species variation near buildings/verges; do not form repetitive rows",
        "transform_preserves_embedded_pbr": True,
        "mikktspace_tangents_baked": True,
    }


def copy_sky_candidate() -> dict:
    out_name, source_name, provenance = SKY_CANDIDATE
    source = SKY_STAGING / source_name
    if not source.exists():
        raise FileNotFoundError(f"missing Poly Haven sky candidate {source}")
    data = source.read_bytes()
    if not data.startswith(b"#?RADIANCE\n"):
        raise RuntimeError(f"{source_name}: not a Radiance HDR file")
    WORLD_TEX.mkdir(parents=True, exist_ok=True)
    out = WORLD_TEX / out_name
    if not out.exists() or out.stat().st_size != source.stat().st_size:
        shutil.copyfile(source, out)
    metadata = {
        "license": "CC0 1.0 / public domain",
        "provenance": provenance,
        "source_staged": str(source),
        "integration_warning": "Validate horizon rotation/exposure against the directional sun before use; asset staged but not integrated here.",
    }
    (WORLD_TEX / f"{out_name}.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return {
        "output": f"assets/textures/world/{out_name}",
        **metadata,
        "size_bytes": out.stat().st_size,
    }


def generate_surface_assets() -> None:
    """Regenerate deterministic round-6 surface inputs without touching unrelated signage."""
    texture_gen.generate_grass_tropical(1024)
    texture_gen.generate_concrete_sidewalk(1024)
    texture_gen.generate_rock_ground(1024)
    texture_gen.generate_round4_transition_inputs(1024)
    texture_gen.generate_round6_surface_detail_inputs(1024)
    texture_gen.configure_world_texture_imports()


def audit_lod0_png_vegetation() -> list[dict]:
    rows: list[dict] = []
    for filename, use in [
        ("banana_plant.glb", "close/mid banana clusters"),
        ("bamboo_clump.glb", "dense bamboo screens"),
        ("tree_fern.glb", "shaded tropical understorey"),
        ("mangrove_tree.glb", "large specimen/canopy tree"),
        ("grass_clump.glb", "foreground grass tufts"),
        ("meadow_grass_patch.glb", "low ground-cover patches"),
        ("bracken_fern.glb", "fern understory"),
        ("elephant_ear_plant.glb", "broadleaf foreground accents"),
        ("mossy_rocks.glb", "small textured rock clusters"),
        ("cliff_face.glb", "large rock cutting/background"),
    ]:
        path = OUT / filename
        if not path.exists():
            rows.append({"output": f"assets/models/environment/{filename}", "missing": True})
            continue
        gltf, _, _ = read_glb(path)
        scene = trimesh.load(str(path), force="scene")
        mimes = sorted({str(img.get("mimeType", "")) for img in gltf.get("images", [])})
        rows.append({
            "output": f"assets/models/environment/{filename}",
            "license": "CC0 / public domain",
            "provenance": "tevy.dev CC0 LOD0 source; runtime derivative dequantized and PNG-repacked",
            "use": use,
            "dimensions_m": [round(float(v), 3) for v in scene.extents],
            "embedded_images": len(gltf.get("images", [])),
            "materials": len(gltf.get("materials", [])),
            "embedded_texture_mime_types": mimes,
            "requires_basisu": "KHR_texture_basisu" in gltf.get("extensionsRequired", []),
            "alpha_masked_foliage": any(m.get("alphaMode") == "MASK" for m in gltf.get("materials", [])),
        })
    return rows


def write_surface_manifest() -> None:
    surface_rows = []
    specs = [
        ("asphalt", "ambientCG Asphalt030 marking-free road tile", "2.2m physical scan tile; repeat in both road axes and never stretch one tile across carriageway"),
        ("asphalt_variant", "weathered Asphalt030 splat/blend variant", "blend at 20-60m macro scale using asphalt_macro_blend.png"),
        ("concrete_sidewalk", "ambientCG Concrete034 matte sidewalk", "rectangular 2:1 texture; use for sidewalk paving"),
        ("concrete_curb", "darkened Concrete034 curb/gutter variant", "use on vertical curbs/gutters and crossing concrete with curb_contact_grime at bottom edge"),
        ("grass_tropical", "ambientCG Grass004 olive tropical verge", "blend dry patches with grass_macro_blend; use height for relief/normal breakup"),
        ("laterite_soil", "ambientCG Ground054-derived red kabook soil", "use granular height/normal; avoid saturated uniform red shoulders"),
        ("rock_ground", "ambientCG Rock035-derived weathered rock/cutting", "use displacement height and strong normal response"),
        ("ballast_stones", "procedural/Rock035-modulated railway ballast", "use matching height map plus oily grime variation; repeat narrowly along track"),
        ("leaf_litter", "procedural tropical leaf litter", "use at vegetation bases/undergrowth rather than bare grass"),
    ]
    for prefix, use, note in specs:
        maps = {}
        for suffix in ("albedo", "normal", "roughness", "ao", "height", "orm"):
            path = WORLD_TEX / f"{prefix}_{suffix}.png"
            if path.exists():
                maps[suffix] = f"assets/textures/world/{prefix}_{suffix}.png"
        surface_rows.append({"texture_prefix": prefix, "use": use, "integration_scale_note": note, "maps": maps})
    detail_inputs = [
        ("asphalt_close_detail_height.png", "sub-metre scan-correlated asphalt relief input"),
        ("asphalt_close_detail_normal.png", "sub-metre asphalt aggregate normal detail; blend subtly with base Asphalt030 normal"),
        ("asphalt_close_detail_roughness_variation.png", "signed asphalt roughness variation; 0.5 neutral, not an absolute roughness replacement"),
        ("asphalt_cavity_detail_mask.png", "pore/cavity mask for darkening and AO breakup"),
        ("ground_contact_grime_decal.png", "tileable ragged contact grime for curb/vegetation/infrastructure bases"),
        ("verge_edge_accumulation_decal.png", "x-tileable granular soil/grit/leaf strip for asphalt-shoulder transitions"),
        ("curb_contact_grime_decal.png", "x-tileable vertical curb-bottom dirt/water staining strip"),
    ]
    manifest = {
        "generated_by": "tools/build_environment_round6_assets.py",
        "license_summary": "ambientCG CC0 photogrammetry derivatives plus fully procedural generated detail/decals; no lane markings baked into asphalt albedo",
        "surface_texture_sets": surface_rows,
        "round6_detail_inputs": [
            {"output": f"assets/textures/world/{name}", "use": use, "present": (WORLD_TEX / name).exists()}
            for name, use in detail_inputs
        ],
        "implementation_notes": [
            "Do not bake lane markings into asphalt; markings must remain separate geometry/decals.",
            "Use close-detail maps at roughly 0.35-0.8m tiling only as subtle modulation; the base scan remains the primary PBR surface.",
            "Blend asphalt/asphalt_variant with asphalt_macro_blend at large scale and break road edges with verge_edge_accumulation rather than uniform rectangles.",
            "Use ballast_stones_height with its matching normal/AO/roughness; add oily darkening locally instead of flattening the whole track bed.",
            "Use grass/laterite/rock heights for terrain relief or parallax decisions; do not stretch one grass tile over broad verges without grass_macro_blend.",
        ],
    }
    SURFACE_MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    convert_only = "--architecture-only" in sys.argv
    surfaces_only = "--surfaces-only" in sys.argv
    entries = [] if surfaces_only else [convert_architecture(*args) for args in ARCHITECTURE_EXTRA]
    palms = [] if surfaces_only else [convert_palm(*args) for args in PALM_EXTRA]
    if not convert_only:
        generate_surface_assets()
        write_surface_manifest()
    sky = copy_sky_candidate()
    vegetation = audit_lod0_png_vegetation()
    manifest = {
        "generated_by": "tools/build_environment_round6_assets.py",
        "license_summary": "Architecture derivatives are staged Mint.gg CC0; vegetation is tevy.dev CC0; surface inputs are ambientCG CC0 derivatives/procedural; sky candidate is Poly Haven CC0.",
        "architecture_extra_assets": entries,
        "palm_variation_assets": palms,
        "lod0_png_vegetation": vegetation,
        "sky_candidate": sky,
        "surface_manifest": "assets/textures/world/round6_environment_surface_manifest.json",
        "validation": {
            "sha256_verified": True,
            "transform_checks": "all converted architecture passed embedded-image, ground-registration and manually chosen target-height checks",
            "texture_format_direction": "tevy LOD0 vegetation derivatives are plain PNG-embedded GLBs with KHR_texture_basisu removed, improving GL Compatibility/Forward+ import robustness",
            "mikktspace_tangents": "normal-mapped architecture/palm/vegetation derivatives are baked with gltf-transform MikkTSpace tangents and structurally audited for TANGENT attributes",
            "visual_scale_orientation_probe": "temporary xvfb contact-sheet probe with a red 1.8m human-scale marker validated plausible target heights and local +Z/front orientations; no probe image is a runtime asset or evidence artifact",
        },
        "integration_notes": [
            "Use only a few architecture scans per corridor and vary rotation/setback; continuous cloning still reads artificial.",
            "Use date/fan palms sparingly near buildings and verges; foxtail only as restrained midground variation; do not use the rejected cartoon coconut/bottle/areca versions.",
            "Favor grocery/dhaba/market/retail rows close to bus stops and shopfront edges; use houses sparsely in outer corridors.",
            "Keep architecture outside roadway/sidewalk collision space and use clutter/grime decals to ground their bases.",
            "Belfast sunset is staged as the preferred warm textured sky candidate, but horizon orientation/exposure must be validated in world integration before replacing the current sky.",
        ],
    }
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {MANIFEST} and {SURFACE_MANIFEST}")


if __name__ == "__main__":
    main()
