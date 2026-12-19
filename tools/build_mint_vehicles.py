#!/usr/bin/env python3
"""Build runtime vehicle/pedestrian derivatives from staged Mint.gg CC0 GLBs.

License/provenance: the source GLBs in /home/ubuntu/cc0_graphics_staging are
Mint.gg free models explicitly distributed as CC0 1.0 (public domain;
commercial use allowed; no attribution required).  Source slugs/URLs and the
normalization contract are recorded in the generated JSON manifests.  No
reference-game or otherwise restricted asset is used here.

Runtime contract: forward -Z, up +Y, X/Z centered on the origin, lowest vertex
at Y=0.  Embedded baseColor/normal/metallicRoughness textures are preserved as
1024px WebP for AI/runtime use (a deliberate 1280x720 evidence-quality vs
memory/bandwidth tradeoff). Geometry simplification is disabled. Static AI/pedestrian
shells bake their source hierarchy into a single visual mesh; rigged gameplay
assets are handled separately so required nodes/clips survive.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pygltflib
import trimesh

REPO_ROOT = Path(__file__).resolve().parent.parent
STAGING = Path("/home/ubuntu/cc0_graphics_staging")
SOURCE_COPY_DIR = REPO_ROOT / "assets" / "models" / "cc0_bases" / "mint"
TRAFFIC_DIR = REPO_ROOT / "assets" / "models" / "traffic"
VEHICLE_DIR = REPO_ROOT / "assets" / "models" / "vehicles"
PASSENGER_DIR = REPO_ROOT / "assets" / "models" / "passengers"

# output, source, target length/height, width, height (vehicles).  All three
# target dimensions are baked exactly.  Mint fronts point +Z, so vehicles are
# yawed 180° into the project's forward -Z contract.
VEHICLE_SPECS = [
    {
        "output": "toyota_prius.glb",
        "source": "mint_silver_sedan.glb",
        "slug": "silver-sedan-car",
        "out_dir": TRAFFIC_DIR,
        "length": 4.48,
        "width": 1.76,
        "height": 1.48,
        "kind": "traffic sedan",
        "wheel_layout": "car",
    },
    {
        "output": "suzuki_alto.glb",
        "source": "mint_compact_hatchback.glb",
        "slug": "teal-compact-hatchback",
        "out_dir": TRAFFIC_DIR,
        "length": 3.40,
        "width": 1.48,
        "height": 1.47,
        "kind": "traffic hatchback",
        "wheel_layout": "car",
    },
    {
        "output": "toyota_hiace.glb",
        "source": "mint_delivery_van.glb",
        "slug": "white-delivery-van",
        "out_dir": TRAFFIC_DIR,
        "length": 4.70,
        "width": 1.70,
        "height": 1.98,
        "kind": "traffic van",
        "wheel_layout": "car",
    },
    {
        "output": "lorry_truck.glb",
        "source": "mint_decorated_truck.glb",
        "slug": "pakistani-decorated-truck",
        "out_dir": TRAFFIC_DIR,
        "length": 6.20,
        "width": 2.15,
        "height": 2.95,
        "kind": "decorated South Asian lorry",
        "wheel_layout": "car",
    },
    {
        "output": "motorcycle.glb",
        "source": "mint_commuter_motorcycle.glb",
        "slug": "red-commuter-motorcycle",
        "out_dir": TRAFFIC_DIR,
        "length": 2.05,
        "width": 0.72,
        "height": 1.15,
        "kind": "commuter motorcycle",
        "wheel_layout": "motorcycle",
    },
    {
        # Detailed modern transit bus for AI traffic.  The legacy playable
        # sltb_red_bus.glb remains untouched for fleet compatibility; this
        # realistic static shell is only a traffic visual and is normalized to
        # the exact AI collision footprint below.
        "output": "sltb_city_bus.glb",
        "source": "mint_city_transit_bus.glb",
        "slug": "city-transit-bus",
        "out_dir": TRAFFIC_DIR,
        "length": 9.75,
        "width": 2.38,
        "height": 3.05,
        "kind": "city transit bus",
        "wheel_layout": "car",
    },
    {
        # Runtime-ready realistic rickshaw replacement.  The legacy playable
        # Bajaj GLB is intentionally not overwritten because it has rigged
        # wheel nodes; integration can select this static mesh for AI traffic.
        "output": "mint_auto_rickshaw.glb",
        "source": "mint_auto_rickshaw.glb",
        "slug": "auto-rickshaw",
        "out_dir": VEHICLE_DIR,
        "length": 2.54,
        "width": 1.38,
        "height": 1.74,
        "kind": "auto rickshaw",
        "wheel_layout": "rickshaw",
    },
]

PEDESTRIAN_SPECS = [
    {
        "output": "waiting_pedestrian_man.glb",
        "source": "mint_pedestrian_man.glb",
        "slug": "walking-pedestrian-man",
        "height": 1.83,
        "kind": "waiting pedestrian man",
    },
    {
        "output": "waiting_pedestrian_woman.glb",
        "source": "mint_pedestrian_woman.glb",
        "slug": "walking-pedestrian-woman",
        "height": 1.75,
        "kind": "waiting pedestrian woman",
    },
    # Round-5 crowd diversity pass: five additional static Mint.gg CC0 South
    # (mint_people/walking-pedestrian-man.glb is byte-identical to the already
    # integrated mint_pedestrian_man.glb — sha256 02bedaa1… — so it is
    # deliberately not duplicated as a sixth clone.)
    # Asian characters staged by the orchestrator in mint_people/.  These are
    # high-resolution scanned/dressed figures in natural standing poses; they
    # directly target the critic's "stiff mannequin crowd" finding by giving
    # stops/queues age, clothing, gender and posture variety the two original
    # pedestrians and the hoodie walker cannot express.  They are static, so
    # integration should use them for waiting crowds/vendors/background people
    # while the rigged tevy walkers keep visible boarding/alighting motion.
    {
        "output": "waiting_tea_seller.glb",
        "source": "mint_people/indian-tea-seller.glb",
        "slug": "indian-tea-seller",
        "height": 1.72,
        "kind": "tea seller/vendor standing man",
    },
    {
        "output": "waiting_young_woman.glb",
        "source": "mint_people/realistic-young-indian-woman.glb",
        "slug": "realistic-young-indian-woman",
        "height": 1.68,
        "kind": "young woman in casual dress",
    },
    {
        "output": "waiting_woman_saree.glb",
        "source": "mint_people/indian-woman-in-saree.glb",
        "slug": "indian-woman-in-saree",
        "height": 1.70,
        "kind": "woman in saree",
    },
    {
        "output": "waiting_old_woman_sari.glb",
        "source": "mint_people/indian-old-woman-in-sari.glb",
        "slug": "indian-old-woman-in-sari",
        "height": 1.60,
        "kind": "elderly woman in sari",
    },
    {
        "output": "waiting_old_man_dhoti.glb",
        "source": "mint_people/indian-old-man-in-dhoti.glb",
        "slug": "indian-old-man-in-dhoti",
        "height": 1.68,
        "kind": "elderly man in dhoti",
    },
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def baked_mesh(scene: trimesh.Scene) -> trimesh.Trimesh:
    meshes: list[trimesh.Trimesh] = []
    for node in scene.graph.nodes_geometry:
        xf, geom_name = scene.graph[node]
        mesh = scene.geometry[geom_name].copy()
        mesh.apply_transform(np.asarray(xf))
        meshes.append(mesh)
    if len(meshes) == 1:
        return meshes[0]
    return trimesh.util.concatenate(meshes)


def rotate_y_mesh(mesh: trimesh.Trimesh, degrees: float) -> None:
    a = np.deg2rad(degrees)
    rot = np.array([
        [np.cos(a), 0.0, np.sin(a), 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [-np.sin(a), 0.0, np.cos(a), 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ])
    mesh.apply_transform(rot)


def _car_hubs(z_front: float, z_rear: float, capture_radius: float) -> list[tuple[str, int, float, float]]:
    """Four-wheel capture contract: name, X sign (-1 left/+1 right), hub Z, capture radius."""
    return [
        ("Wheel_FL", -1, z_front, capture_radius), ("Wheel_FR", 1, z_front, capture_radius),
        ("Wheel_RL", -1, z_rear, capture_radius), ("Wheel_RR", 1, z_rear, capture_radius),
    ]


# Manual capture cylinders measured from the normalized Mint geometry.  The Mint
# source models are single fused render meshes, but their tires/rims are almost
# entirely disconnected vertex components.  These tight cylinders recover only
# geometry fully inside the physical wheel envelope; wheel-arch/fender fragments
# are deliberately left in the body because they must not rotate.
WHEEL_CAPTURES: dict[str, list[tuple[str, int, float, float]]] = {
    "toyota_prius.glb": _car_hubs(-1.425, 1.265, 0.355),
    "suzuki_alto.glb": _car_hubs(-0.975, 1.150, 0.325),
    "toyota_hiace.glb": _car_hubs(-1.590, 1.460, 0.325),
    "lorry_truck.glb": _car_hubs(-1.780, 1.615, 0.365),
    "sltb_city_bus.glb": _car_hubs(-2.520, 2.245, 0.545),
    "motorcycle.glb": [
        ("Wheel_Front", 0, -0.690, 0.345),
        ("Wheel_Rear", 0, 0.685, 0.345),
    ],
    "mint_auto_rickshaw.glb": [
        ("Wheel_F", 0, -1.035, 0.265),
        ("Wheel_RL", -1, 0.855, 0.265),
        ("Wheel_RR", 1, 0.855, 0.265),
    ],
}

# The brief requires exact real-world length/width/height, which necessarily
# non-uniformly scales Mint's normalized cube-like source meshes.  That makes
# originally circular tires elliptical in the Y/Z wheel plane, most visibly on
# the lorry and city bus.  Capture with a matching ellipse, then counter-scale
# each extracted wheel back to a circular tire below.
WHEEL_CAPTURE_Z_SCALE = {
    "toyota_prius.glb": 1.02,
    "suzuki_alto.glb": 0.94,
    "toyota_hiace.glb": 1.03,
    "lorry_truck.glb": 1.39,
    "sltb_city_bus.glb": 1.10,
    "motorcycle.glb": 1.12,
    "mint_auto_rickshaw.glb": 1.06,
}


def _submesh_from_faces(mesh: trimesh.Trimesh, face_indices: np.ndarray) -> trimesh.Trimesh:
    """Extract faces while preserving per-vertex UVs and the shared PBR material."""
    faces = mesh.faces[face_indices]
    unique, inverse = np.unique(faces.reshape(-1), return_inverse=True)
    out = trimesh.Trimesh(
        vertices=mesh.vertices[unique].copy(),
        faces=inverse.reshape((-1, 3)).astype(np.int64),
        process=False,
    )
    if isinstance(mesh.visual, trimesh.visual.texture.TextureVisuals):
        out.visual = trimesh.visual.texture.TextureVisuals(
            uv=mesh.visual.uv[unique].copy(), material=mesh.visual.material,
        )
    elif hasattr(mesh.visual, "vertex_colors"):
        out.visual = trimesh.visual.ColorVisuals(
            mesh=out, vertex_colors=mesh.visual.vertex_colors[unique].copy(),
        )
    return out


def _export_vehicle_with_wheel_pivots(mesh: trimesh.Trimesh, raw_out: Path, output_name: str, width: float, length: float) -> dict[str, object]:
    """Split disconnected Mint wheel components into exact runtime pivot nodes.

    A fused textured mesh cannot simply be cut by material or node because the
    Mint exports contain one node/one primitive.  However vertex-connected-component
    analysis shows the detailed tires, sidewalls, rims, spokes and hubs are separate
    floating components.  We classify only components lying wholly inside tight
    measured wheel cylinders, concatenate those components per wheel, recentre the
    vertices, and write the pivot translation into the GLB node transform.  The
    painted body remains one textured mesh and all original PBR UVs/images survive.
    """
    captures = WHEEL_CAPTURES.get(output_name, [])
    if not captures:
        mesh.export(str(raw_out))
        return {"wheel_nodes": [], "method": "single mesh (no capture layout)"}

    from scipy import sparse  # build-time dependency already used by the asset pipeline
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

    wheel_face_lists: dict[str, list[np.ndarray]] = {c[0]: [] for c in captures}
    assigned_components: set[int] = set()
    x_threshold = width * 0.12
    for component in range(component_count):
        vertex_indices = np.flatnonzero(labels == component)
        if len(vertex_indices) < 8:
            continue
        verts = mesh.vertices[vertex_indices]
        # Skip long body panels/trim before testing capture cylinders.  Even the
        # largest bus tire is only 1.0m in diameter; anything spanning over 1.25m
        # in Y/Z is necessarily fender/bodywork rather than rotating wheel detail.
        span_yz = np.ptp(verts[:, 1:3], axis=0)
        if float(np.max(span_yz)) > 1.25:
            continue
        for wheel_name, xsign, z_hub, radius in captures:
            if xsign:
                # Left/right components must remain on their own side.  This also
                # captures inner sidewalls of dual wheels while excluding central
                # chassis/brake dust-shield fragments crossing the axle centreline.
                if not bool(np.all(verts[:, 0] * xsign > x_threshold)):
                    continue
            else:
                if not bool(np.all(np.abs(verts[:, 0]) < width * 0.28)):
                    continue
            # Wheel centers sit very close to one radius above the baked ground
            # plane.  A slight upward bias is intentional: tires compress visually
            # at the contact patch in these scanned/rendered source meshes.
            y_hub = radius * 0.92
            z_radius = radius * float(WHEEL_CAPTURE_Z_SCALE.get(output_name, 1.0))
            radial = ((verts[:, 2] - z_hub) / z_radius) ** 2 + ((verts[:, 1] - y_hub) / radius) ** 2
            if bool(np.all(radial <= 1.0)):
                wheel_face_lists[wheel_name].append(np.flatnonzero(face_component == component))
                assigned_components.add(component)
                break

    scene = trimesh.Scene()
    wheel_info: list[dict[str, object]] = []
    used_faces = np.zeros(len(mesh.faces), dtype=bool)
    face_ids_by_wheel: dict[str, tuple[np.ndarray, int]] = {}
    for wheel_name, face_groups in wheel_face_lists.items():
        if not face_groups:
            continue
        face_ids = np.concatenate(face_groups)
        used_faces[face_ids] = True
        face_ids_by_wheel[wheel_name] = (face_ids, len(face_groups))

    if not face_ids_by_wheel:
        mesh.export(str(raw_out))
        return {"wheel_nodes": [], "method": "capture found no disconnected wheel components; single mesh fallback"}

    body_mesh = _submesh_from_faces(mesh, np.flatnonzero(~used_faces))
    wheel_entries: list[dict[str, object]] = []
    for wheel_name, (face_ids, component_count_for_wheel) in face_ids_by_wheel.items():
        wheel_mesh = _submesh_from_faces(mesh, face_ids)
        center = (wheel_mesh.bounds[0] + wheel_mesh.bounds[1]) * 0.5
        wheel_mesh.apply_translation(-center)
        # Restore a circular Y/Z tire profile after exact-dimension vehicle
        # normalization.  Rotation around X is physically meaningless for an
        # elliptical wheel (the contact patch would oscillate), so Z is scaled
        # about the hub to match the vertical diameter.  Width along the axle
        # (X) is untouched and the original detailed tread/rim UVs are intact.
        uncorrected_extents = wheel_mesh.bounds[1] - wheel_mesh.bounds[0]
        if uncorrected_extents[1] > 1e-5 and uncorrected_extents[2] > 1e-5:
            z_circle_scale = float(uncorrected_extents[1] / uncorrected_extents[2])
            if abs(z_circle_scale - 1.0) > 0.025:
                wheel_mesh.vertices[:, 2] *= z_circle_scale
        wheel_entries.append({
            "node": wheel_name,
            "mesh": wheel_mesh,
            "center": center.copy(),
            "faces": int(len(face_ids)),
            "components": int(component_count_for_wheel),
        })

    # Circularizing a wheel can shorten the visual vehicle when the original
    # ellipse was the foremost/rearmost point (notably the motorcycle front
    # tire).  Preserve the exact gameplay length by moving the complete axle
    # group outward as a rigid assembly; the pivot remains at the wheel centre,
    # so this tiny wheelbase correction does not create rotation wobble.
    half_length = length * 0.5
    axle_adjustments: list[dict[str, object]] = []

    def world_z_limits() -> tuple[float, float]:
        mn = float(body_mesh.bounds[0, 2])
        mx = float(body_mesh.bounds[1, 2])
        for entry in wheel_entries:
            wm = entry["mesh"]  # type: ignore[assignment]
            wc = entry["center"]  # type: ignore[assignment]
            mn = min(mn, float(wc[2] + wm.bounds[0, 2]))
            mx = max(mx, float(wc[2] + wm.bounds[1, 2]))
        return mn, mx

    def shift_end_axle(front: bool, deficit: float) -> None:
        if abs(deficit) < 0.002:
            return
        end_z = min(float(e["center"][2]) for e in wheel_entries) if front else max(float(e["center"][2]) for e in wheel_entries)  # type: ignore[index]
        axle = [e for e in wheel_entries if abs(float(e["center"][2]) - end_z) < 0.18]  # type: ignore[index]
        if front:
            current = min(float(e["center"][2] + e["mesh"].bounds[0, 2]) for e in axle)  # type: ignore[index,union-attr]
            dz = -half_length - current
        else:
            current = max(float(e["center"][2] + e["mesh"].bounds[1, 2]) for e in axle)  # type: ignore[index,union-attr]
            dz = half_length - current
        for entry in axle:
            entry["center"][2] += dz  # type: ignore[index]
        axle_adjustments.append({
            "end": "front" if front else "rear",
            "nodes": [str(e["node"]) for e in axle],
            "dz": round(float(dz), 5),
            "reason": "preserve exact vehicle length after circular tire correction",
        })

    z_min, z_max = world_z_limits()
    if z_min > -half_length + 0.001:
        shift_end_axle(True, z_min + half_length)
    z_min, z_max = world_z_limits()
    if z_max < half_length - 0.001:
        shift_end_axle(False, half_length - z_max)

    for entry in wheel_entries:
        wheel_mesh = entry["mesh"]  # type: ignore[assignment]
        center = entry["center"]  # type: ignore[assignment]
        wheel_name = str(entry["node"])
        scene.add_geometry(
            wheel_mesh,
            node_name=wheel_name,
            geom_name=f"{wheel_name}_mesh",
            transform=trimesh.transformations.translation_matrix(center),
        )
        extents = wheel_mesh.bounds[1] - wheel_mesh.bounds[0]
        wheel_info.append({
            "node": wheel_name,
            "pivot_xyz": [round(float(v), 4) for v in center],
            "local_extents_xyz": [round(float(v), 4) for v in extents],
            "faces": int(entry["faces"]),
            "components": int(entry["components"]),
        })

    scene.add_geometry(body_mesh, node_name="Body", geom_name="Body_mesh")
    scene.export(str(raw_out))
    return {
        "wheel_nodes": wheel_info,
        "axle_adjustments": axle_adjustments,
        "method": "vertex-connected components split into centered Wheel_* pivot nodes; UVs/PBR textures preserved",
        "source_component_count": int(component_count),
    }


def normalize_vehicle(src: Path, raw_out: Path, length: float, width: float, height: float, output_name: str = "") -> dict[str, object]:
    scene = trimesh.load(str(src), force="scene")
    mesh = baked_mesh(scene)
    extents = mesh.bounds[1] - mesh.bounds[0]

    # Bake the real-world dimension contract exactly on all three axes.  Mint
    # source GLBs are normalized display models rather than dimensionally true
    # vehicles, so independent axis correction is required; length/width in
    # particular must agree with the gameplay collision specification.
    sx = width / float(extents[0])
    sy = height / float(extents[1])
    sz = length / float(extents[2])
    mesh.apply_transform(np.diag([sx, sy, sz, 1.0]))

    # Mint vehicle fronts point toward +Z (most obvious on the single-front-
    # wheel auto rickshaw).  Project contract is forward -Z.
    rotate_y_mesh(mesh, 180.0)

    bounds = mesh.bounds
    center_xz = (bounds[0] + bounds[1]) * 0.5
    mesh.apply_translation([-center_xz[0], -bounds[0, 1], -center_xz[2]])
    raw_out.parent.mkdir(parents=True, exist_ok=True)
    wheel_split = _export_vehicle_with_wheel_pivots(mesh, raw_out, output_name, width, length)
    final_extents = mesh.bounds[1] - mesh.bounds[0]
    return {
        "source_extents_xyz": [float(v) for v in extents],
        "scale_xyz": [float(sx), float(sy), float(sz)],
        "normalized_extents_xyz": [float(v) for v in final_extents],
        "min_y": float(mesh.bounds[0, 1]),
        "yaw_degrees": 180.0,
        "wheel_split": wheel_split,
    }


def normalize_pedestrian(src: Path, raw_out: Path, height: float) -> dict[str, float | list[float]]:
    scene = trimesh.load(str(src), force="scene")
    mesh = baked_mesh(scene)
    extents = mesh.bounds[1] - mesh.bounds[0]
    scale = height / float(extents[1])
    mesh.apply_transform(trimesh.transformations.scale_matrix(scale))
    bounds = mesh.bounds
    center_xz = (bounds[0] + bounds[1]) * 0.5
    mesh.apply_translation([-center_xz[0], -bounds[0, 1], -center_xz[2]])
    raw_out.parent.mkdir(parents=True, exist_ok=True)
    mesh.export(str(raw_out))
    return {
        "source_extents_xyz": [float(v) for v in extents],
        "scale_xyz": [float(scale), float(scale), float(scale)],
        "normalized_extents_xyz": [float(v) for v in (mesh.bounds[1] - mesh.bounds[0])],
        "min_y": float(mesh.bounds[0, 1]),
        "yaw_degrees": 0.0,
    }


def enhance_pedestrian_materials(path: Path) -> None:
    """Add a very small warm bounce term and cloth-correct dielectric response.

    The Mint pedestrians are realistic but their shirts/skin sit deep in shadow in
    Compatibility mode, where the pick-up evidence is only a few seconds long.
    Reusing each model's own albedo at 3% emissive strength preserves all clothing
    texture detail while preventing a black silhouette; it is intentionally far
    below beacon/UI emission strength.  Cloth and skin are non-metallic, with
    moderately high roughness.
    """
    gltf = pygltflib.GLTF2().load(str(path))
    for mat in gltf.materials:
        if mat.pbrMetallicRoughness is None:
            mat.pbrMetallicRoughness = pygltflib.PbrMetallicRoughness()
        pbr = mat.pbrMetallicRoughness
        pbr.metallicFactor = 0.0
        pbr.roughnessFactor = 0.84
        if pbr.baseColorTexture is not None:
            mat.emissiveTexture = pygltflib.TextureInfo(
                index=pbr.baseColorTexture.index,
                texCoord=pbr.baseColorTexture.texCoord or 0,
            )
            mat.emissiveFactor = [0.027, 0.024, 0.020]
    gltf.save(str(path))


def enhance_vehicle_materials(path: Path) -> None:
    """De-plasticize Mint traffic vehicle paint/glass for GL Compatibility.

    The Mint source exports use a single fused PBR material with scalar
    metallic=1.0/roughness=1.0.  Under Godot GL Compatibility there is no real
    image-based reflection capture, so metallic=1 bodies read either as flat
    charcoal or blown plastic depending on angle, and glass/rubber share the
    same wrong response.  A fused single-material mesh cannot split paint from
    rubber, so this pass chooses a physically plausible automotive clearcoat
    compromise: mostly dielectric with a mild metallic component, mid-low
    roughness for a glossy-but-not-mirror clearcoat, plus a very small warm
    albedo-referenced emissive bounce (identical in spirit to the pedestrian
    and train treatment) so shadow-side panels never crush into silhouettes.
    Bright white vans additionally get their albedo bound to realistic paint
    reflectance instead of clipping white.
    """
    gltf = pygltflib.GLTF2().load(str(path))
    for mat in gltf.materials:
        if mat.pbrMetallicRoughness is None:
            mat.pbrMetallicRoughness = pygltflib.PbrMetallicRoughness()
        pbr = mat.pbrMetallicRoughness
        # Bind albedo slightly below clipping: scanned white paint at 1.0
        # blows out under golden-hour key plus fill; 0.86 keeps whites white
        # while preserving highlight rolloff and texture contrast.
        pbr.baseColorFactor = [0.86, 0.86, 0.86, 1.0]
        pbr.metallicFactor = 0.22
        pbr.roughnessFactor = 0.44
        if pbr.baseColorTexture is not None:
            mat.emissiveTexture = pygltflib.TextureInfo(
                index=pbr.baseColorTexture.index,
                texCoord=pbr.baseColorTexture.texCoord or 0,
            )
            # Half the strength of the pedestrian lift: vehicles are large and
            # already catch the key light; this only floors the shadow side.
            mat.emissiveFactor = [0.016, 0.0145, 0.012]
    gltf.save(str(path))


def optimize_glb(raw: Path, final: Path) -> None:
    final.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "npx", "--yes", "@gltf-transform/cli", "optimize", str(raw), str(final),
        "--compress", "false",
        "--texture-compress", "webp",
        "--texture-size", "1024",
        "--simplify", "false",
        "--flatten", "false",
        "--join", "false",
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def verify_glb(path: Path) -> dict[str, object]:
    scene = trimesh.load(str(path), force="scene")
    extents = scene.bounds[1] - scene.bounds[0]
    return {
        "bytes": path.stat().st_size,
        "extents_xyz": [round(float(v), 4) for v in extents],
        "min_y": round(float(scene.bounds[0, 1]), 5),
        "geometry_count": len(scene.geometry),
    }



def prepare_animated_walker(final: Path) -> dict[str, object]:
    """Copy the rigged tevy CC0 casual walker and normalize its root transform.

    Direct glTF patching is essential here: trimesh would discard the skeleton
    and the idle/walk/wave animation clips.  The source is normalized to 2m;
    scale the single root to a Sri Lankan-street-appropriate 1.75m and ground
    the scaled -1..1 vertical source bounds at Y=0.  KTX2 textures, skinning
    and all four clips are preserved byte-for-byte.
    """
    src = Path("/home/ubuntu/cc0_graphics_staging/dequantized/casual-walker-lod0.dequant.glb")
    gltf = pygltflib.GLTF2().load(str(src))
    if len(gltf.scenes[0].nodes) != 1:
        raise RuntimeError("casual walker does not have the expected single-root scene")
    root = gltf.nodes[int(gltf.scenes[0].nodes[0])]
    # Evidence-facing figures are deliberately about 3% taller than the first
    # round: still ordinary adult height, but large enough for clothing, pose and
    # skin shading to resolve in a 1280x720 road-level pickup shot.
    scale = 1.80 / 2.0
    root.scale = [scale, scale, scale]
    root.translation = [0.0, scale, 0.0]
    final.parent.mkdir(parents=True, exist_ok=True)
    gltf.save(str(final))
    return {
        "method": "single-root scale/ground translation patched; skeleton, idle/look_around/walk/wave clips and KTX2 textures preserved",
        "source": "casual-walker-lod0.dequant.glb",
        "source_url": "https://tevy.dev/models/casual-walker/v1/lod0.glb",
        "license": "CC0/public domain (tevy.dev)",
        "target_height_m": 1.80,
        "animations": [a.name for a in gltf.animations],
    }

def prepare_walker_variants(base: Path) -> dict[str, dict[str, object]]:
    """Create rigged walker wardrobe/skin-tone derivatives without touching bones.

    The tevy walker uses one carefully authored PBR texture for skin and clothing,
    so independent cloth recoloring is not possible by material assignment alone.
    These restrained whole-albedo multipliers provide visibly distinct crowd
    instances while preserving the original CC0 texture detail, skeleton and all
    four animation clips byte-for-byte.  They are intended as runtime variants so
    a stop group never shows identical hoodie clones.
    """
    variants = {
        "casual_walker_animated_warm.glb": ([0.96, 0.78, 0.58, 1.0], "warm brown/ochre crowd variant", 0.965),
        "casual_walker_animated_cool.glb": ([0.66, 0.78, 0.95, 1.0], "cool blue-grey crowd variant", 1.0),
        "casual_walker_animated_deep.glb": ([0.60, 0.55, 0.48, 1.0], "deep earth-tone crowd variant", 1.035),
    }
    result: dict[str, dict[str, object]] = {}
    for filename, (factor, description, height_scale) in variants.items():
        gltf = pygltflib.GLTF2().load(str(base))
        for mat in gltf.materials:
            if mat.pbrMetallicRoughness is None:
                mat.pbrMetallicRoughness = pygltflib.PbrMetallicRoughness()
            mat.pbrMetallicRoughness.baseColorFactor = factor
        # Vary crowd height per variant so group members never share the exact
        # same silhouette scale; the root scale multiplies, it does not reskin.
        root = gltf.nodes[int(gltf.scenes[0].nodes[0])]
        if root.scale:
            root.scale = [v * height_scale for v in root.scale]
            root.translation = [root.translation[0], (root.translation[1] or 0.0) * height_scale, root.translation[2]]
        out = PASSENGER_DIR / filename
        gltf.save(str(out))
        result[str(out.relative_to(REPO_ROOT))] = {
            "kind": "rigged animated pedestrian wardrobe/skin-tone variant",
            "description": description,
            "base_color_factor": factor,
            "height_scale": height_scale,
            "animations": [a.name for a in gltf.animations],
            "license": "CC0/public domain derivative of tevy.dev casual-walker",
        }
    return result


def copy_sources() -> dict[str, dict[str, str]]:
    SOURCE_COPY_DIR.mkdir(parents=True, exist_ok=True)
    copied: dict[str, dict[str, str]] = {}
    for spec in VEHICLE_SPECS + PEDESTRIAN_SPECS:
        src = STAGING / spec["source"]
        dst = SOURCE_COPY_DIR / spec["source"]
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists() or sha256(src) != sha256(dst):
            shutil.copy2(src, dst)
        copied[spec["source"]] = {
            "sha256": sha256(src),
            "source_url": f"https://mint.gg/free-3d-models/{spec['slug']}",
            "license": "CC0 1.0 (public domain; commercial use allowed; no attribution required)",
        }
    return copied


def main() -> None:
    copied = copy_sources()
    manifest: dict[str, object] = {
        "generator": "tools/build_mint_vehicles.py",
        "coordinate_contract": "forward -Z, up +Y, X/Z centered, lowest vertex at Y=0",
        "license_summary": "All inputs are Mint.gg CC0 1.0 GLBs with embedded PBR textures.",
        "sources": copied,
        "outputs": {},
    }
    with tempfile.TemporaryDirectory(prefix="mint_normalize_") as td:
        temp = Path(td)
        for spec in VEHICLE_SPECS:
            src = STAGING / spec["source"]
            raw = temp / spec["output"]
            norm = normalize_vehicle(src, raw, float(spec["length"]), float(spec["width"]), float(spec["height"]), str(spec["output"]))
            final = spec["out_dir"] / spec["output"]  # type: ignore[operator]
            optimize_glb(raw, final)
            enhance_vehicle_materials(final)
            verification = verify_glb(final)
            print(f"[mint] {spec['output']}: {verification['extents_xyz']} minY={verification['min_y']} {verification['bytes']/1024:.0f}KiB")
            manifest["outputs"][str(final.relative_to(REPO_ROOT))] = {  # type: ignore[index]
                "kind": spec["kind"], "source": spec["source"], "normalization": norm, "verification": verification,
            }
        for spec in PEDESTRIAN_SPECS:
            src = STAGING / spec["source"]
            raw = temp / spec["output"]
            norm = normalize_pedestrian(src, raw, float(spec["height"]))
            final = PASSENGER_DIR / spec["output"]
            optimize_glb(raw, final)
            enhance_pedestrian_materials(final)
            verification = verify_glb(final)
            print(f"[mint] {spec['output']}: {verification['extents_xyz']} minY={verification['min_y']} {verification['bytes']/1024:.0f}KiB")
            manifest["outputs"][str(final.relative_to(REPO_ROOT))] = {  # type: ignore[index]
                "kind": spec["kind"], "source": spec["source"], "normalization": norm, "verification": verification,
            }

    animated = PASSENGER_DIR / "casual_walker_animated.glb"
    anim_info = prepare_animated_walker(animated)
    enhance_pedestrian_materials(animated)
    anim_scene = trimesh.load(str(animated), force="scene")
    anim_verify = {
        "bytes": animated.stat().st_size,
        "extents_xyz": [round(float(v), 4) for v in (anim_scene.bounds[1] - anim_scene.bounds[0])],
        "min_y": round(float(anim_scene.bounds[0, 1]), 5),
    }
    print(f"[mint] casual_walker_animated.glb: {anim_verify['extents_xyz']} minY={anim_verify['min_y']} {anim_verify['bytes']/1024:.0f}KiB")
    manifest["outputs"][str(animated.relative_to(REPO_ROOT))] = {  # type: ignore[index]
        "kind": "rigged animated pedestrian", "normalization": anim_info, "verification": anim_verify,
    }
    walker_variants = prepare_walker_variants(animated)
    manifest["outputs"].update(walker_variants)  # type: ignore[index]
    print(f"[mint] wrote {len(walker_variants)} rigged walker variants with preserved idle/look_around/walk/wave clips")

    manifest_path = SOURCE_COPY_DIR / "mint_asset_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"[mint] wrote {manifest_path}")


if __name__ == "__main__":
    main()
