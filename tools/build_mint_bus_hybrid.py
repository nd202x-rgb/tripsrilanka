#!/usr/bin/env python3
"""Hybrid curved Mint.gg CC0 bus shells for the rigged playable fleet.

The staged Mint bus scans are single fused textured meshes.  This module bakes
precise independent X/Y/Z normalization, the project's forward -Z orientation,
grounding, wheel-aperture alignment and selective shell openings while preserving
their embedded baseColor/ORM/normal textures.  It deliberately does **not** create
Wheel_* or Door_* nodes itself: callers overlay the shell on the proven rigged
bus scene so wheel spin/steering, sliding doors, cockpit interior and physics
contracts remain intact.

License/provenance: Mint.gg free models are distributed as CC0 1.0/public-domain
assets (commercial use allowed, no attribution required).  Source filenames and
hashes are returned for the generated manifest.  No reference-game asset is used.
"""
from __future__ import annotations

import hashlib
import math
from pathlib import Path

import numpy as np
import trimesh
from PIL import Image, ImageFilter
from trimesh.visual.texture import TextureVisuals

STAGING = Path("/home/ubuntu/cc0_graphics_staging/mint_buses")

# The three playable themes use regionally plausible curved shells.  The state
# transport scan is intentionally reserved for the crimson/red bus where its
# red/yellow regional livery is coherent; the flowing tourist coach carries the
# colorful private-bus language; the blue coach is the closest Silver Arrow base.
THEME_SHELLS = {
    "silver_arrow_bus": {
        "file": "blue-intercity-coach-bus.glb",
        "slug": "blue-intercity-coach-bus",
        "sha256": "4599d009de061144f3ad6808a0c4fe02bc26272468fd8a8c2a64b287b358380c",
    },
    "emerald_express_bus": {
        "file": "indian-tourist-bus.glb",
        "slug": "indian-tourist-bus",
        "sha256": "ba8eec3daf561ea257ec986d22e81ad8e20ab4d88c7984f2f86f2c687cc8799b",
    },
    "crimson_royal_bus": {
        "file": "indian-state-transport-bus.glb",
        "slug": "indian-state-transport-bus",
        "sha256": "bbc9a83ee9ee33d3ecbdf89524f6b01e3b0a2c17a6e121539a594f8d226be884",
    },
}

TARGET_LENGTH = 10.30
TARGET_WIDTH = 2.44
TARGET_HEIGHT = 3.15
FRONT_AXLE_Z = -3.15
REAR_AXLE_Z = 2.45


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _baked_mesh(scene: trimesh.Scene) -> trimesh.Trimesh:
    meshes: list[trimesh.Trimesh] = []
    for node in scene.graph.nodes_geometry:
        xf, geom_name = scene.graph[node]
        mesh = scene.geometry[geom_name].copy()
        mesh.apply_transform(np.asarray(xf))
        meshes.append(mesh)
    if len(meshes) == 1:
        return meshes[0]
    return trimesh.util.concatenate(meshes)


def _submesh_from_faces(mesh: trimesh.Trimesh, face_indices: np.ndarray) -> trimesh.Trimesh:
    faces = mesh.faces[face_indices]
    unique, inverse = np.unique(faces.reshape(-1), return_inverse=True)
    out = trimesh.Trimesh(
        vertices=mesh.vertices[unique].copy(),
        faces=inverse.reshape((-1, 3)).astype(np.int64),
        process=False,
    )
    if isinstance(mesh.visual, TextureVisuals):
        out.visual = TextureVisuals(uv=mesh.visual.uv[unique].copy(), material=mesh.visual.material)
    return out


def _rotate_y(mesh: trimesh.Trimesh, degrees: float) -> None:
    a = np.deg2rad(degrees)
    mesh.apply_transform(np.array([
        [math.cos(a), 0.0, math.sin(a), 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [-math.sin(a), 0.0, math.cos(a), 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]))


def _piecewise_axle_warp(mesh: trimesh.Trimesh) -> dict[str, float]:
    """Align scanned axle apertures with the proven heavy-bus rig positions.

    The Mint scans are normalized display models rather than dimensionally true
    buses.  After exact endpoint normalization their rear axle is already close
    to the project contract, while the front axle sits about 0.35–0.55 m too far
    aft.  A piecewise-linear longitudinal warp keeps both bumpers and the rear
    axle fixed, moves only the front axle region forward, and avoids the large
    proportional distortion warned about in the staging notes.  The measured
    normalized scan positions are consistent across the three selected shells.
    """
    z_min, z_max = -TARGET_LENGTH * 0.5, TARGET_LENGTH * 0.5
    measured_front = -2.72
    measured_rear = 2.42
    z = mesh.vertices[:, 2].copy()
    out = z.copy()

    # Front segment: endpoint and rear axle fixed, measured front axle moved to
    # the contract position.  Interpolate linearly in the two adjoining spans.
    front_mask = z < measured_rear
    first = (z >= z_min) & (z <= measured_front)
    second = (z > measured_front) & (z < measured_rear)
    if np.any(first):
        t = (z[first] - z_min) / max(1e-6, measured_front - z_min)
        out[first] = z_min + t * (FRONT_AXLE_Z - z_min)
    if np.any(second):
        t = (z[second] - measured_front) / max(1e-6, measured_rear - measured_front)
        out[second] = FRONT_AXLE_Z + t * (measured_rear - FRONT_AXLE_Z)
    # Rear segment is essentially already aligned; still pin it exactly with a
    # tiny linear correction so wheel openings and rigid wheel pivots register.
    rear_mask = z >= measured_rear
    if np.any(rear_mask):
        t = (z[rear_mask] - measured_rear) / max(1e-6, z_max - measured_rear)
        out[rear_mask] = REAR_AXLE_Z + t * (z_max - REAR_AXLE_Z)
    mesh.vertices[:, 2] = out
    return {
        "measured_front_z": measured_front,
        "target_front_z": FRONT_AXLE_Z,
        "measured_rear_z": measured_rear,
        "target_rear_z": REAR_AXLE_Z,
        "front_correction_m": FRONT_AXLE_Z - measured_front,
        "rear_correction_m": REAR_AXLE_Z - measured_rear,
    }


def _weather_and_theme_shell_material(mesh: trimesh.Trimesh, theme_key: str) -> None:
    """Theme-grade the scan albedo without hiding its baked shading/weathering.

    The blue coach scan is curved but almost monochrome.  For Silver Arrow we
    regrade only saturated blue paint texels toward a restrained silver-blue
    metal-flake finish; dark glazing, tires, lamps and black trim are excluded by
    chroma/brightness tests.  All shells additionally receive deterministic fine
    paint grain and broad clearcoat/soiling variation so large UV islands do not
    read as featureless vector fills at road level.
    """
    material = getattr(mesh.visual, "material", None)
    base = getattr(material, "baseColorTexture", None) if material is not None else None
    if base is None:
        return
    rng = np.random.default_rng(6200 + sum(ord(c) for c in theme_key))
    img = base.convert("RGB")
    arr = np.asarray(img).astype(np.float32)
    if theme_key == "silver_arrow_bus":
        r, g, b = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
        paint = ((b - r) > 25.0) & ((b - g) > 14.0) & (b > 60.0)
        luma = arr[:, :, 0] * .2126 + arr[:, :, 1] * .7152 + arr[:, :, 2] * .0722
        shade = np.clip(luma / 112.0, .42, 1.35)
        silver = np.zeros_like(arr)
        silver[:, :, 0] = 154.0 * shade
        silver[:, :, 1] = 168.0 * shade
        silver[:, :, 2] = 184.0 * shade
        # Retain some of the original blue in shadowed recesses; this is a paint
        # regrade, not a sticker pasted over the scan.
        arr[paint] = silver[paint] * .72 + arr[paint] * .28
    w, h = img.size
    coarse = rng.normal(0.0, 1.0, (72, 72)).astype(np.float32)
    coarse_img = Image.fromarray(np.clip(coarse * 30 + 128, 0, 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR)
    broad = (np.asarray(coarse_img).astype(np.float32) - 128.0) / 30.0
    fine = rng.normal(0.0, 1.0, (h, w)).astype(np.float32)
    original_mean = arr.mean(axis=(0, 1), keepdims=True)
    arr += broad[:, :, None] * 4.8 + fine[:, :, None] * 1.35
    arr -= arr.mean(axis=(0, 1), keepdims=True) - original_mean
    out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    material.baseColorTexture = out.filter(ImageFilter.UnsharpMask(radius=1.2, percent=20, threshold=4))

    # Strengthen micro-normal response very slightly; the scans already carry
    # panel normal detail, so only fine paint orange-peel is added.
    nrm = getattr(material, "normalTexture", None)
    if nrm is not None:
        ni = nrm.convert("RGB")
        na = np.asarray(ni).astype(np.float32)
        noise = rng.normal(0.0, 1.0, na.shape[:2]).astype(np.float32)
        na[:, :, 0] += noise * 1.1
        na[:, :, 1] += noise * .9
        material.normalTexture = Image.fromarray(np.clip(na, 0, 255).astype(np.uint8), "RGB")


def prepare_regional_shell(theme_key: str) -> tuple[trimesh.Trimesh, dict[str, object]]:
    """Return a normalized curved shell with donor wheels/doors/windscreen opened.

    The shell retains painted body, curved glazing surrounds, mirrors, roof gear,
    panel seams, lights and texture-derived PBR detail.  Faces are removed only
    where the existing rigged implementation must remain functional or visible:
    donor wheels (replaced by detailed rigged wheels), the two left sliding-door
    apertures, and the windscreen (kept transparent for driver-cockpit visibility).
    """
    spec = THEME_SHELLS[theme_key]
    src = STAGING / str(spec["file"])
    scene = trimesh.load(str(src), force="scene")
    mesh = _baked_mesh(scene)
    _weather_and_theme_shell_material(mesh, theme_key)
    source_extents = mesh.bounds[1] - mesh.bounds[0]

    # Independent-axis dimensional correction is intentional.  Uniform scaling
    # would preserve the scan normalization artifacts (notably the squat state
    # bus); independent correction restores the gameplay 10.30 x 2.44 x 3.15 m
    # envelope while producing only mild local proportion changes.
    sx = TARGET_WIDTH / float(source_extents[0])
    sy = TARGET_HEIGHT / float(source_extents[1])
    sz = TARGET_LENGTH / float(source_extents[2])
    mesh.apply_transform(np.diag([sx, sy, sz, 1.0]))

    # Mint bus fronts point +Z (mirrors/windscreen are at the positive end).
    # The project contract is forward -Z.
    _rotate_y(mesh, 180.0)
    bounds = mesh.bounds
    center_xz = (bounds[0] + bounds[1]) * 0.5
    mesh.apply_translation([-center_xz[0], -bounds[0, 1], -center_xz[2]])
    warp = _piecewise_axle_warp(mesh)

    centers = mesh.triangles_center
    remove = np.zeros(len(mesh.faces), dtype=bool)

    # Donor tires/rims are fragmented into dozens of small disconnected vertex
    # components.  A purely spatial cylindrical cut leaves crescent-shaped black
    # shards around the aperture, so first delete complete compact components
    # whose centers lie in either wheel envelope.  Large body panels span far
    # beyond 1.3 m in Y/Z and are deliberately excluded here; the smaller spatial
    # cut below opens the sheet metal arches themselves.
    from scipy import sparse
    from scipy.sparse.csgraph import connected_components

    rows: list[int] = []
    cols: list[int] = []
    for face in mesh.faces:
        a, b, c = (int(v) for v in face)
        rows.extend((a, b, b, c, c, a))
        cols.extend((b, a, c, b, a, c))
    graph = sparse.csr_matrix(
        (np.ones(len(rows), dtype=np.uint8), (rows, cols)),
        shape=(len(mesh.vertices), len(mesh.vertices)),
    )
    component_count, labels = connected_components(graph, directed=False)
    face_component = labels[mesh.faces[:, 0]]
    component_faces_removed = 0
    for component in range(component_count):
        vertex_indices = np.flatnonzero(labels == component)
        if len(vertex_indices) < 4:
            continue
        verts = mesh.vertices[vertex_indices]
        if float(np.max(np.ptp(verts[:, 1:3], axis=0))) > 1.30:
            continue
        centroid = verts.mean(axis=0)
        if centroid[1] > 1.18:
            continue
        for wz in (FRONT_AXLE_Z, REAR_AXLE_Z):
            radial = math.hypot(float(centroid[1] - 0.50), float(centroid[2] - wz))
            if radial < 0.82:
                faces = np.flatnonzero(face_component == component)
                remove[faces] = True
                component_faces_removed += len(faces)
                break

    # Open the surrounding sheet-metal arches as well.  Rigged 0.50 m wheels,
    # black inner tubs and rubber moldings underneath cover the edge of this cut.
    wheel_radius = 0.66
    for wz in (FRONT_AXLE_Z, REAR_AXLE_Z):
        radial = np.sqrt((centers[:, 1] - 0.50) ** 2 + (centers[:, 2] - wz) ** 2)
        remove |= (radial < wheel_radius) & (centers[:, 1] < 1.15)

    # Working left-side sliding door apertures.  These openings exactly match
    # the proven Door_Front/Door_Rear panel positions; the rigged panels close
    # them normally and reveal a genuine hole rather than a painted closed door
    # when animated open.
    left_outer = centers[:, 0] < -0.90
    door_y = (centers[:, 1] > 0.52) & (centers[:, 1] < 2.55)
    front_door = (centers[:, 2] > -4.60) & (centers[:, 2] < -3.70)
    rear_door = (centers[:, 2] > 0.52) & (centers[:, 2] < 1.45)
    remove |= left_outer & door_y & (front_door | rear_door)

    # Windscreen must be a real opening for the cockpit camera.  The shell's
    # textured black outer surround remains in place; the existing transparent
    # windscreen/interior underneath supplies glazing depth.  Avoid the upper
    # destination-board brow by limiting the cut to the main glazed band.
    windscreen = (
        (centers[:, 2] < -4.31)
        & (centers[:, 1] > 1.28)
        & (centers[:, 1] < 2.50)
        & (np.abs(centers[:, 0]) < 1.04)
    )
    remove |= windscreen

    kept = _submesh_from_faces(mesh, np.flatnonzero(~remove))
    removed_faces = int(np.count_nonzero(remove))
    bounds = kept.bounds
    info: dict[str, object] = {
        "source_file": spec["file"],
        "source_url": f"https://mint.gg/free-3d-models/{spec['slug']}",
        "license": "CC0 1.0/public domain (Mint.gg)",
        "source_sha256_expected": spec["sha256"],
        "source_sha256": sha256(src),
        "source_extents_xyz": [round(float(v), 5) for v in source_extents],
        "independent_scale_xyz": [round(float(v), 5) for v in (sx, sy, sz)],
        "coordinate_contract": "forward -Z, up +Y, X/Z centered, lowest donor wheel vertex grounded before wheel removal",
        "axle_alignment": warp,
        "openings": {
            "wheel_faces_removed_at_contract_axles": True,
            "left_door_apertures": [[-4.60, -3.70], [0.52, 1.45]],
            "windscreen_opening_for_cockpit": True,
            "removed_face_count": removed_faces,
            "wheel_component_face_removals": component_faces_removed,
        },
        "verification": {
            "extents_xyz": [round(float(v), 4) for v in (bounds[1] - bounds[0])],
            "min_y": round(float(bounds[0, 1]), 5),
            "faces": int(len(kept.faces)),
        },
    }
    if sha256(src) != spec["sha256"]:
        raise RuntimeError(f"staged shell hash mismatch for {src}")
    return kept, info
