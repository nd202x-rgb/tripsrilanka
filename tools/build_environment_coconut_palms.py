#!/usr/bin/env python3
"""High-detail procedural coconut palm generator for close/mid camera corridors.

Round-2 critic target: low-poly flat procedural palms dominate close evidence frames.
This generator builds realistically curved, ring-textured coconut palms whose crowns
are true alpha-carded pinnate fronds (leaflets separated by real transparency gaps),
plus coconut clusters.  All textures are synthesized here procedurally, so the output
is commercially permissive (CC0-equivalent, no scanned or game content).

Outputs runtime-ready GLBs with embedded PNG textures into assets/models/environment/:
    coconut_palm_a.glb / coconut_palm_b.glb / coconut_palm_c.glb   (varied height/lean)

Dependencies: numpy (BSD-3), Pillow (HPND), trimesh (MIT).
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import trimesh

REPO_ROOT = Path(__file__).resolve().parent.parent
OUT = REPO_ROOT / "assets" / "models" / "environment"


# --------------------------------------------------------------------------- textures

def make_frond_texture(size: int = 512, seed: int = 71) -> Image.Image:
    """Alpha-carded pinnate frond: central rachis (v axis) with leaflet blades.

    Texture layout: v=0 at frond base (bottom), v=1 at tip (top).  u spans the ribbon
    width.  Leaflets angle outward and toward the tip like a real coconut frond; the
    irregular spacing/length and chipped margins create genuine alpha gaps so crowns
    read layered rather than as solid cards.
    """
    rng = np.random.default_rng(seed)
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx = size // 2

    # Leaflets first (behind rachis).  Count increases the frond density.
    n_pairs = 68
    for i in range(n_pairs):
        t = i / (n_pairs - 1)  # 0 base -> 1 tip
        y = int(size - 8 - t * (size - 20))
        # Leaflet length peaks mid-frond, short at base and tip.
        length_frac = (0.32 + 0.68 * math.sin(math.pi * min(t * 1.25, 1.0)) ** 0.8) * (1.0 - 0.55 * t)
        half_len = length_frac * size * 0.48 * rng.uniform(0.90, 1.08)
        width = max(3.5, 9.2 * (1.0 - 0.42 * t) * rng.uniform(0.88, 1.14))
        droop = 0.38 + 0.30 * t  # leaflets angle increasingly toward the tip
        for side in (-1, 1):
            if rng.random() < 0.025:  # occasional missing leaflet -> ragged natural gaps
                continue
            x0 = cx + side * 2
            y0 = y + rng.integers(-2, 2)
            x1 = x0 + side * half_len
            y1 = y0 - half_len * droop * 0.55 + half_len * 0.30
            # Tapered leaflet polygon with slight sag curve.
            mx = x0 + side * half_len * 0.5
            my = (y0 + y1) * 0.5 + half_len * 0.10
            gbase = 72 + int(42 * (1.0 - t) + rng.integers(-10, 10))
            rcol = int(gbase * 0.78)
            bcol = int(gbase * 0.34)
            col = (max(rcol, 34), min(gbase + 22, 126), max(bcol, 15), 255)
            perp = width * 0.5
            dx = (x1 - x0)
            dy = (y1 - y0)
            ln = math.hypot(dx, dy) + 1e-5
            nx = -dy / ln
            ny = dx / ln
            poly = [
                (x0 + nx * perp * 0.4, y0 + ny * perp * 0.4),
                (mx + nx * perp, my + ny * perp),
                (x1, y1),
                (mx - nx * perp, my - ny * perp),
                (x0 - nx * perp * 0.4, y0 - ny * perp * 0.4),
            ]
            draw.polygon(poly, fill=col)
            # Leaflet midrib.
            mid = (int(gbase * 0.5), int(gbase * 0.9), int(gbase * 0.4), 255)
            draw.line([(x0, y0), (x1, y1)], fill=mid, width=1)

    # Central rachis: tapering olive-brown strip.
    for yy in range(size):
        t = 1.0 - yy / size
        w = max(1.0, 5.0 * (1.0 - t) + 0.8)
        shade = int(96 - 34 * t)
        draw.line([(cx - w, yy), (cx + w, yy)], fill=(shade, int(shade * 0.86), int(shade * 0.42), 255))

    img = img.filter(ImageFilter.GaussianBlur(0.4))
    return img


def make_trunk_texture(width: int = 256, height: int = 512, seed: int = 72) -> Image.Image:
    """Tileable ringed coconut-trunk bark: horizontal leaf-scar rings over grey-brown fibre."""
    rng = np.random.default_rng(seed)
    arr = np.zeros((height, width, 3), dtype=np.float32)

    yy = np.arange(height, dtype=np.float32)[:, None]
    xx = np.arange(width, dtype=np.float32)[None, :]

    # Base grey-brown fibre with vertical streaking (periodic in x for tiling).
    streak = np.zeros((height, width), dtype=np.float32)
    for freq, amp in ((8, 0.5), (16, 0.3), (32, 0.2)):
        phase = rng.uniform(0, 2 * math.pi)
        streak += amp * np.sin(2 * math.pi * freq * xx / width + phase + yy * 0.004)
    base = 78.0 + streak * 11.0 + rng.normal(0, 4.5, (height, width))
    arr[:, :, 0] = base * 1.02
    arr[:, :, 1] = base * 0.88
    arr[:, :, 2] = base * 0.70

    # Leaf-scar rings: periodic horizontal bands (texture tiles vertically).
    ring_period = 34.0
    ring_phase = (yy % ring_period) / ring_period
    ring = np.exp(-((ring_phase - 0.5) / 0.10) ** 2)  # bright raised scar ridge
    shadow = np.exp(-((ring_phase - 0.66) / 0.08) ** 2)  # shadow below the ridge
    arr += ring[:, :, None] * np.array([22.0, 18.0, 12.0])[None, None, :]
    arr -= shadow[:, :, None] * np.array([30.0, 26.0, 20.0])[None, None, :]

    # Mossy greening in crevices and dust patches.
    moss = np.clip(np.sin(xx / width * 2 * math.pi * 3.0 + yy * 0.013) * 0.5 + rng.random((height, width)) - 0.9, 0, 0.4)
    arr[:, :, 0] -= moss * 26.0
    arr[:, :, 2] -= moss * 30.0

    img = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB")
    return img.filter(ImageFilter.GaussianBlur(0.3))


# --------------------------------------------------------------------------- geometry

def build_trunk(height: float, lean: float, lean_dir: float, rng: np.random.Generator,
                bark_img: Image.Image) -> trimesh.Trimesh:
    """Curved tapering trunk following a gentle lean arc with ring UV wrapping."""
    segments = 18
    radial = 9
    verts: list[list[float]] = []
    uvs: list[list[float]] = []
    faces: list[list[int]] = []

    # Spine: vertical with progressive lean curve (quadratic bend).
    spine = []
    for i in range(segments + 1):
        t = i / segments
        bend = lean * (t ** 1.7)
        sx = math.cos(lean_dir) * bend
        sz = math.sin(lean_dir) * bend
        spine.append(np.array([sx, height * t, sz], dtype=np.float64))

    ring_v_scale = height / 0.55  # one texture tile per ~0.55m of trunk
    for i, center in enumerate(spine):
        t = i / segments
        # Radius: slight base flare, gentle taper, small bulge under crown.
        radius = 0.145 * (1.0 - 0.34 * t) + 0.05 * math.exp(-((t) / 0.09) ** 2)
        radius += 0.006 * math.sin(t * 40.0)  # ring bulging
        # Tangent for ring orientation.
        if i < segments:
            tangent = spine[min(i + 1, segments)] - center
        else:
            tangent = center - spine[i - 1]
        tangent = tangent / (np.linalg.norm(tangent) + 1e-9)
        # Orthonormal basis.
        up = np.array([0.0, 1.0, 0.0])
        side = np.cross(tangent, up)
        if np.linalg.norm(side) < 1e-4:
            side = np.array([1.0, 0.0, 0.0])
        side /= np.linalg.norm(side)
        fwd = np.cross(side, tangent)
        fwd /= np.linalg.norm(fwd)
        for j in range(radial):
            ang = 2 * math.pi * j / radial
            offset = side * math.cos(ang) * radius + fwd * math.sin(ang) * radius
            p = center + offset
            verts.append([float(p[0]), float(p[1]), float(p[2])])
            uvs.append([j / radial, t * ring_v_scale])

    for i in range(segments):
        for j in range(radial):
            a = i * radial + j
            b = i * radial + (j + 1) % radial
            c = (i + 1) * radial + (j + 1) % radial
            d = (i + 1) * radial + j
            faces.append([a, b, c])
            faces.append([a, c, d])

    mesh = trimesh.Trimesh(vertices=np.array(verts), faces=np.array(faces), process=False)
    material = trimesh.visual.material.PBRMaterial(
        baseColorTexture=bark_img,
        roughnessFactor=0.92,
        metallicFactor=0.0,
    )
    mesh.visual = trimesh.visual.TextureVisuals(uv=np.array(uvs), material=material)
    return mesh


def build_fronds(crown: np.ndarray, rng: np.random.Generator, frond_img: Image.Image,
                 n_fronds: int = 17) -> trimesh.Trimesh:
    """Crown of alpha-carded pinnate fronds drooping along gravity arcs."""
    verts: list[list[float]] = []
    uvs: list[list[float]] = []
    faces: list[list[int]] = []
    vi = 0

    for k in range(n_fronds):
        yaw = 2 * math.pi * k / n_fronds + rng.uniform(-0.16, 0.16)
        # Lower fronds droop steeply, upper fronds spear upward.
        ring = k % 3
        if ring == 0:
            pitch = rng.uniform(0.95, 1.25)   # steep upward spear
        elif ring == 1:
            pitch = rng.uniform(0.45, 0.75)   # mid arc
        else:
            pitch = rng.uniform(0.05, 0.35)   # low drooping skirt
        length = rng.uniform(2.7, 3.5)
        segs = 14
        half_w_base = 0.47 * (length / 3.1)

        dx = math.cos(yaw)
        dz = math.sin(yaw)
        # Arc: initial direction by pitch, curving downward toward the tip.
        pts = []
        pos = crown.copy()
        ang = pitch
        step = length / segs
        for s in range(segs + 1):
            pts.append(pos.copy())
            drop = 0.16 + 0.20 * (s / segs)  # increasing gravitational curvature
            ang -= drop * (1.15 - pitch * 0.35)
            pos = pos + np.array([dx * math.cos(ang) * step,
                                  math.sin(ang) * step,
                                  dz * math.cos(ang) * step])
        # Ribbon width profile: narrow at base rib, widest at 35%, needle at tip.
        for s in range(segs + 1):
            t = s / segs
            width = half_w_base * (0.35 + 1.5 * math.sin(math.pi * min(t * 1.35, 1.0)) ** 0.9) * (1.0 - 0.55 * t)
            width = max(width, 0.03)
            # Ribbon axis horizontal, perpendicular to frond direction.
            ax = np.array([-dz, 0.0, dx])
            # Slight alternating roll so leaflets catch light differently.
            roll = math.sin(t * 5.0 + yaw * 3.0) * 0.22
            tangent = pts[min(s + 1, segs)] - pts[max(s - 1, 0)]
            tangent /= (np.linalg.norm(tangent) + 1e-9)
            upv = np.cross(ax, tangent)
            upv /= (np.linalg.norm(upv) + 1e-9)
            axis = ax * math.cos(roll) + upv * math.sin(roll)
            p = pts[s]
            left = p - axis * width
            right = p + axis * width
            verts.append([float(left[0]), float(left[1]), float(left[2])])
            verts.append([float(right[0]), float(right[1]), float(right[2])])
            uvs.append([0.02, 1.0 - t])
            uvs.append([0.98, 1.0 - t])
            if s < segs:
                a = vi + s * 2
                faces.append([a, a + 1, a + 3])
                faces.append([a, a + 3, a + 2])
        vi += (segs + 1) * 2

    mesh = trimesh.Trimesh(vertices=np.array(verts), faces=np.array(faces), process=False)
    material = trimesh.visual.material.PBRMaterial(
        baseColorTexture=frond_img,
        alphaMode="MASK",
        alphaCutoff=0.28,
        doubleSided=True,
        roughnessFactor=0.85,
        metallicFactor=0.0,
    )
    mesh.visual = trimesh.visual.TextureVisuals(uv=np.array(uvs), material=material)
    return mesh


def build_nuts(crown: np.ndarray, rng: np.random.Generator) -> trimesh.Trimesh:
    """Cluster of green-brown coconuts tucked under the crown."""
    parts = []
    for _ in range(rng.integers(5, 9)):
        r = rng.uniform(0.085, 0.125)
        nut = trimesh.creation.icosphere(subdivisions=2, radius=r)
        # Slight elongation.
        nut.vertices[:, 1] *= 1.18
        ang = rng.uniform(0, 2 * math.pi)
        dist = rng.uniform(0.10, 0.30)
        offset = np.array([math.cos(ang) * dist, rng.uniform(-0.42, -0.18), math.sin(ang) * dist])
        nut.apply_translation(crown + offset)
        parts.append(nut)
    mesh = trimesh.util.concatenate(parts)
    material = trimesh.visual.material.PBRMaterial(
        baseColorFactor=np.array([92, 88, 44, 255], dtype=np.uint8),
        roughnessFactor=0.7,
        metallicFactor=0.0,
    )
    mesh.visual = trimesh.visual.TextureVisuals(
        uv=np.zeros((len(mesh.vertices), 2)), material=material
    )
    return mesh


def build_palm(seed: int, height: float, lean: float) -> trimesh.Scene:
    rng = np.random.default_rng(seed)
    lean_dir = rng.uniform(0, 2 * math.pi)
    bark = make_trunk_texture(seed=seed * 7 + 1)
    frond_tex = make_frond_texture(seed=seed * 7 + 2)

    trunk = build_trunk(height, lean, lean_dir, rng, bark)
    # Crown sits at the end of the (bent) spine.
    bend = lean
    crown = np.array([math.cos(lean_dir) * bend, height, math.sin(lean_dir) * bend])
    fronds = build_fronds(crown, rng, frond_tex, n_fronds=int(rng.integers(17, 20)))
    nuts = build_nuts(crown, rng)

    scene = trimesh.Scene()
    scene.add_geometry(trunk, geom_name="palm_trunk")
    scene.add_geometry(fronds, geom_name="palm_fronds")
    scene.add_geometry(nuts, geom_name="palm_nuts")
    return scene


def validate(path: Path) -> None:
    scene = trimesh.load(str(path), force="scene")
    ext = scene.extents
    print(f"{path.name}: dims={ext.round(2)} geoms={len(scene.geometry)} size={path.stat().st_size / 1024:.0f}KiB")
    if ext[1] < 4.0:
        raise RuntimeError(f"{path.name}: suspiciously short palm ({ext[1]:.2f}m)")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    # Three deterministic variants: tall leaner, mid upright, short curved.
    variants = [
        ("coconut_palm_a.glb", 101, 8.6, 0.85),
        ("coconut_palm_b.glb", 202, 7.2, 0.35),
        ("coconut_palm_c.glb", 303, 6.1, 1.25),
    ]
    for name, seed, height, lean in variants:
        scene = build_palm(seed, height, lean)
        out = OUT / name
        scene.export(str(out))
        validate(out)
    print("[coconut_palms] Done — high-detail ringed/alpha-carded coconut palms written.")


if __name__ == "__main__":
    main()
