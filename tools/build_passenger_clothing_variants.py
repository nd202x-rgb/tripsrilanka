#!/usr/bin/env python3
"""Build CC0-derived clothing color variants for the rigged casual walker.

The source albedo is extracted from the permissively licensed tevy/Mint casual
walker GLB.  Only large flat garment color islands are remapped; skin, hair,
shoe trim, UV spacing and all normal/roughness response remain unchanged.
"""
from pathlib import Path
import json
import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
TEXDIR = ROOT / "assets" / "textures" / "passengers"
SRC = TEXDIR / "casual_walker_albedo_source.png"

VARIANTS = {
    # name: (shirt rgb, trousers rgb, description)
    "ochre": ((172, 101, 38), (22, 38, 58), "ochre shirt with deep blue trousers"),
    "teal": ((30, 116, 103), (76, 48, 28), "teal shirt with brown trousers"),
    "cream": ((184, 169, 130), (22, 48, 82), "cream shirt with blue trousers"),
    "maroon": ((132, 34, 39), (55, 68, 43), "maroon shirt with olive trousers"),
}

def remap_region(rgb: np.ndarray, mask: np.ndarray, base: np.ndarray, target: np.ndarray) -> None:
    if not np.any(mask):
        return
    # Casual-walker garments contain fine black noise/dither texels.  Treat
    # those as shaded cloth rather than leaving black pepper in the recolored
    # fabric, but clamp the shade ratio so normal-map folds still do most of
    # the lighting work and large white zips/logos are not flattened away.
    lum = rgb[mask].astype(np.float32).mean(axis=1)
    base_lum = float(np.asarray(base, dtype=np.float32).mean())
    shade = np.clip(lum / max(base_lum, 1.0), 0.88, 1.08)
    recolored = target.astype(np.float32)[None, :] * shade[:, None]
    rgb[mask] = np.clip(recolored, 0, 255).astype(np.uint8)

def main() -> None:
    im = Image.open(SRC).convert("RGB")
    arr = np.array(im)
    r = arr[:, :, 0].astype(np.int16)
    g = arr[:, :, 1].astype(np.int16)
    b = arr[:, :, 2].astype(np.int16)

    # The source texture uses nearly flat UV islands.  Restrict transforms to
    # those exact garment families so the brown unused-UV background, skin and
    # black hair are not accidentally tinted.
    trousers = (r <= 14) & (g >= 7) & (g <= 20) & (b >= 24) & (b <= 47) & ((b - r) >= 14)
    shirt = (r >= 38) & (r <= 55) & (g >= 38) & (g <= 55) & (b >= 45) & (b <= 64) & ((b - r) >= 3) & (np.abs(r - g) <= 3)
    structure = np.ones((3, 3), dtype=bool)
    trousers = ndimage.binary_closing(trousers, structure=structure, iterations=5)
    shirt = ndimage.binary_closing(shirt, structure=structure, iterations=5)
    # Dense black fabric noise otherwise survives as pepper artefacts after the
    # hue remap.  Fill holes inside the already identified garment islands;
    # skin and genuinely light zip/logo texels are restored in each output
    # below, so enclosed details are not flattened away.
    trousers = ndimage.binary_fill_holes(trousers)
    shirt = ndimage.binary_fill_holes(shirt)

    manifest = {}
    for name, (shirt_rgb, trouser_rgb, desc) in VARIANTS.items():
        out = arr.copy()
        remap_region(out, shirt, np.array((47, 47, 55), dtype=np.uint8), np.array(shirt_rgb, dtype=np.uint8))
        remap_region(out, trousers, np.array((5, 11, 32), dtype=np.uint8), np.array(trouser_rgb, dtype=np.uint8))
        # Restore skin and light trim even where those texels sit as holes
        # inside a garment UV island.
        rr = arr[:, :, 0].astype(np.int16); gg = arr[:, :, 1].astype(np.int16); bb = arr[:, :, 2].astype(np.int16)
        skin = (rr > 125) & (rr > gg * 1.35) & (gg > bb * 1.05)
        light_trim = (rr + gg + bb) > 430
        restore = (skin | light_trim) & (shirt | trousers)
        out[restore] = arr[restore]
        path = TEXDIR / f"casual_walker_clothes_{name}.png"
        Image.fromarray(out).save(path, optimize=True)
        manifest[name] = {"file": path.name, "description": desc, "shirt_rgb": shirt_rgb, "trousers_rgb": trouser_rgb}
        print(f"[passenger-clothes] {path.relative_to(ROOT)} shirt={shirt_rgb} trousers={trouser_rgb}")

    (TEXDIR / "passenger_clothing_manifest.json").write_text(json.dumps({
        "source": "casual_walker_albedo_source.png extracted from CC0 casual-walker-lod0.glb",
        "method": "targeted garment-island color remap; rig/mesh/skin/hair unchanged",
        "license": "CC0 derivative of the documented tevy casual walker asset",
        "variants": manifest,
    }, indent=2) + "\n")

if __name__ == "__main__":
    main()
