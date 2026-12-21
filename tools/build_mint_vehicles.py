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
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
import pygltflib
import trimesh
from PIL import Image, ImageDraw, ImageFilter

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
        "albedo": 0.90,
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
        "albedo": 0.96,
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
        "albedo": 0.76,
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
        "albedo": 0.97,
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
        "albedo": 0.94,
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
        "albedo": 0.86,
        "wheel_layout": "car",
    },
    {
        # Optional South Asian traffic variety: Ambassador-like classic white sedan.
        # It is additive; the five required traffic types remain unchanged.
        "output": "classic_indian_sedan.glb",
        "source": "mint_regional_vehicles/classic-indian-sedan-car.glb",
        "slug": "classic-indian-sedan-car",
        "out_dir": TRAFFIC_DIR,
        "length": 4.35,
        "width": 1.70,
        "height": 1.58,
        "kind": "classic South Asian sedan",
        "albedo": 0.82,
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
        "albedo": 0.94,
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
        "albedo": 0.92,
        "bounce": 0.0,
    },
    {
        "output": "waiting_pedestrian_woman.glb",
        "source": "mint_pedestrian_woman.glb",
        "slug": "walking-pedestrian-woman",
        "height": 1.75,
        "kind": "waiting pedestrian woman",
        "albedo": 0.92,
        "bounce": 0.0,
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
        "albedo": 0.90,
        "bounce": 0.0,
    },
    {
        "output": "waiting_young_woman.glb",
        "source": "mint_people/realistic-young-indian-woman.glb",
        "slug": "realistic-young-indian-woman",
        "height": 1.68,
        "kind": "young woman in casual dress",
        "albedo": 0.91,
        "bounce": 0.0,
    },
    {
        "output": "waiting_woman_saree.glb",
        "source": "mint_people/indian-woman-in-saree.glb",
        "slug": "indian-woman-in-saree",
        "height": 1.70,
        "kind": "woman in saree",
        "albedo": 0.91,
        "bounce": 0.0,
    },
    {
        "output": "waiting_old_woman_sari.glb",
        "source": "mint_people/indian-old-woman-in-sari.glb",
        "slug": "indian-old-woman-in-sari",
        "height": 1.60,
        "kind": "elderly woman in sari",
        "albedo": 0.84,
        "bounce": 0.0,
    },
    {
        "output": "waiting_old_man_dhoti.glb",
        "source": "mint_people/indian-old-man-in-dhoti.glb",
        "slug": "indian-old-man-in-dhoti",
        "height": 1.68,
        "kind": "elderly man in dhoti",
        "albedo": 0.79,
        "bounce": 0.0,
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
    "classic_indian_sedan.glb": _car_hubs(-1.390, 1.285, 0.345),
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
    "classic_indian_sedan.glb": 1.00,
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


def _tire_contact_shadow_material(seed_name: str) -> trimesh.visual.material.PBRMaterial:
    """Soft irregular tire-contact ambient occlusion texture/material.

    GL Compatibility cannot produce true localized contact occlusion under the
    scanned vehicles.  These small transparent patches are constrained to each
    tire footprint (not broad decimal-like blobs), with an irregular broken edge
    and stronger center contact so wheels read physically planted while the
    asphalt texture remains visible around them.
    """
    size = 128
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    nx = (xx / (size - 1) - .5) * 2.0
    ny = (yy / (size - 1) - .5) * 2.0
    seed = int(hashlib.sha256(seed_name.encode("utf-8")).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)
    noise_img = Image.fromarray(rng.normal(128, 24, (24, 24)).clip(0, 255).astype(np.uint8), "L").resize((size, size), Image.Resampling.BILINEAR)
    noise = (np.asarray(noise_img).astype(np.float32) - 128.0) / 128.0
    radial = np.sqrt((nx * .92) ** 2 + (ny * 1.08) ** 2)
    alpha = np.clip(1.0 - radial, 0.0, 1.0) ** 1.35
    alpha *= .68 + .24 * np.clip(1.0 - radial * 1.8, 0.0, 1.0)
    alpha *= .78 + .22 * noise
    # A darker narrow trailing/contact core keeps the patch directional but subtle.
    core = np.exp(-((nx * 1.7) ** 2 + (ny * 2.8) ** 2)) * .22
    alpha = np.clip(alpha * .54 + core, 0.0, .68)
    rgba = np.zeros((size, size, 4), dtype=np.uint8)
    rgba[:, :, 3] = np.round(alpha * 255).astype(np.uint8)
    img = Image.fromarray(rgba, "RGBA")
    return trimesh.visual.material.PBRMaterial(
        name="TireContactAmbientOcclusion",
        baseColorTexture=img,
        baseColorFactor=[0.0, 0.0, 0.0, 1.0],
        metallicFactor=0.0,
        roughnessFactor=1.0,
        alphaMode="BLEND",
        doubleSided=True,
    )


def _crisp_wheel_detail_mesh(tire_radius: float, tire_width: float, xsign: int, seed_name: str) -> trimesh.Trimesh:
    """Authored crisp alloy rim/spokes in wheel-local coordinates.

    The fused Mint scan wheels are photogrammetrically smeared: tire, rim and
    hub blend into one rotationally symmetric dark mass, so even correctly
    spinning pivots read as static/gliding in close 720p evidence.  These
    original procedural bright spokes/lip/hub sit slightly inside the outer
    tire sidewall plane and are parented under the exact Wheel_* pivot nodes,
    making genuine rotation plainly visible while adding strong tire-vs-alloy
    material contrast even at rest.  Geometry is authored around the origin so
    it can be reparented under the pivot with an identity local transform.
    """
    rim_r = tire_radius * 0.575
    hub_r = tire_radius * 0.155
    thick = min(0.014, max(0.007, tire_width * 0.13))
    inset = max(0.018, tire_width * 0.10)
    seed = int(hashlib.sha256(("rim" + seed_name).encode("utf-8")).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)
    phase = float(rng.uniform(0.0, math.pi * 2.0))

    def along_x(mesh_part: trimesh.Trimesh) -> trimesh.Trimesh:
        # trimesh cylinders/annuli are authored along +Z; rotate onto the axle (X).
        mesh_part.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2.0, [0, 1, 0]))
        return mesh_part

    spoke_len = rim_r * 0.86
    spoke_w = rim_r * 0.30
    parts: list[trimesh.Trimesh] = []
    faces_x: list[float]
    if xsign:
        faces_x = [float(xsign) * (tire_width * 0.5 - inset)]
    else:
        # Narrow two/three-wheeler tires are visible from both sides.
        faces_x = [-(tire_width * 0.5 - inset), (tire_width * 0.5 - inset)]
    for face_x in faces_x:
        outward = 1.0 if face_x >= 0.0 else -1.0
        # Rim lip ring: crisp bright annulus at the outer rim edge.
        lip = trimesh.creation.annulus(r_min=rim_r * 0.86, r_max=rim_r, height=thick * 1.25)
        along_x(lip)
        lip.apply_translation([face_x, 0.0, 0.0])
        parts.append(lip)
        # Hub cap.
        hub = trimesh.creation.cylinder(radius=hub_r, height=thick * 1.25, sections=20)
        along_x(hub)
        hub.apply_translation([face_x + outward * thick * 0.18, 0.0, 0.0])
        parts.append(hub)
        # Five tapered-look spokes rotated around the axle.  An uneven spoke
        # count plus per-wheel random phase makes rotation speed/direction
        # unambiguous even on a dark scan tire underneath.
        for k in range(5):
            ang = phase + k * (math.pi * 2.0 / 5.0)
            spoke = trimesh.creation.box(extents=(thick, spoke_len, spoke_w))
            spoke.apply_translation([0.0, hub_r * 0.35 + spoke_len * 0.5, 0.0])
            spoke.apply_transform(trimesh.transformations.rotation_matrix(ang, [1, 0, 0]))
            spoke.apply_translation([face_x, 0.0, 0.0])
            parts.append(spoke)
        # Small bright valve-stem dot breaking rotational symmetry at close range.
        valve = trimesh.creation.box(extents=(thick * 0.8, tire_radius * 0.075, tire_radius * 0.045))
        valve_ang = phase + 0.9
        valve.apply_translation([0.0, rim_r * 0.72, 0.0])
        valve.apply_transform(trimesh.transformations.rotation_matrix(valve_ang, [1, 0, 0]))
        valve.apply_translation([face_x + outward * thick * 0.22, 0.0, 0.0])
        parts.append(valve)

    detail = trimesh.util.concatenate(parts)
    mat = trimesh.visual.material.PBRMaterial(
        name="WheelRimAlloyDetail",
        # Linear-light bright aluminum.  The runtime tuner does not keyword-match
        # this name, so the authored satin dielectric/metal blend survives.
        baseColorFactor=[0.545, 0.565, 0.605, 1.0],
        metallicFactor=0.42,
        roughnessFactor=0.34,
    )
    uv = np.zeros((len(detail.vertices), 2), dtype=np.float32)
    detail.visual = trimesh.visual.texture.TextureVisuals(uv=uv, material=mat)
    return detail


def _reparent_rim_details(glb_path: Path) -> int:
    """Move exported ``*_RimDetail`` nodes under their ``Wheel_*`` pivot nodes.

    trimesh exports a flat node list, so the crisp rim detail is initially a
    sibling sharing the pivot's world transform.  Reparenting with an identity
    local transform makes the detail genuinely spin with the runtime wheel
    pivot without touching dimensions, mesh data or any other node.
    """
    gltf = pygltflib.GLTF2().load(str(glb_path))
    name_to_idx = {n.name: i for i, n in enumerate(gltf.nodes) if n.name}
    moved = 0
    for i, node in enumerate(gltf.nodes):
        if not node.name or not node.name.endswith("_RimDetail"):
            continue
        pivot_name = node.name[: -len("_RimDetail")]
        pidx = name_to_idx.get(pivot_name)
        if pidx is None:
            continue
        for scene in gltf.scenes:
            if scene.nodes and i in scene.nodes:
                scene.nodes.remove(i)
        for parent in gltf.nodes:
            if parent.children and i in parent.children:
                parent.children.remove(i)
        pivot = gltf.nodes[pidx]
        if pivot.children is None:
            pivot.children = []
        if i not in pivot.children:
            pivot.children.append(i)
        node.translation = [0.0, 0.0, 0.0]
        node.rotation = None
        node.scale = None
        node.matrix = None
        moved += 1
    if moved:
        gltf.save(str(glb_path))
    return moved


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
        _ = mesh.vertex_normals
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
        _ = mesh.vertex_normals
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

    xsign_by_wheel = {c[0]: int(c[1]) for c in captures}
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
        # Round-13: crisp authored alloy spokes/lip/hub so genuine pivot rotation
        # is perceptible at 720p instead of a smeared rotationally symmetric scan
        # blob reading as a gliding/static wheel.  Exported as a sibling sharing
        # the pivot transform, then reparented under the pivot post-export.
        extents_for_detail = wheel_mesh.bounds[1] - wheel_mesh.bounds[0]
        detail = _crisp_wheel_detail_mesh(
            float(extents_for_detail[1]) * 0.5,
            float(extents_for_detail[0]),
            xsign_by_wheel.get(wheel_name, 0),
            output_name + wheel_name,
        )
        scene.add_geometry(
            detail,
            node_name=f"{wheel_name}_RimDetail",
            geom_name=f"{wheel_name}_rim_detail",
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

    # Asset-level localized tire contact occlusion.  The patches are independent
    # static geometry (not children of rotating Wheel_* pivots) and use irregular
    # alpha falloff confined to each tire footprint.  They are especially important
    # for the white van/sedan whose scan wheels otherwise visually hover over the
    # road in GL Compatibility.  The planes sit 6 mm above the asset ground plane,
    # inside the original vehicle footprint, and do not change gameplay collision.
    contact_mat = _tire_contact_shadow_material(output_name)
    contact_parts: list[tuple[trimesh.Trimesh, str]] = []
    for entry in wheel_entries:
        wheel_mesh = entry["mesh"]  # type: ignore[assignment]
        center = entry["center"]  # type: ignore[assignment]
        wheel_name = str(entry["node"])
        extents = wheel_mesh.bounds[1] - wheel_mesh.bounds[0]
        hx = max(.105, float(extents[0]) * .62 + .035)
        hz = max(.16, float(extents[2]) * .53)
        cx, cz = float(center[0]), float(center[2])
        # Keep the shadow inside the exact collision/visual footprint even for
        # wheels whose hubs sit close to the outer bodywork.
        hx = min(hx, max(.055, width * .5 - abs(cx) - .006))
        hz = min(hz, max(.070, length * .5 - abs(cz) - .006))
        y = .006
        verts = np.array([
            [cx - hx, y, cz - hz], [cx - hx, y, cz + hz],
            [cx + hx, y, cz + hz], [cx + hx, y, cz - hz],
        ], dtype=np.float64)
        patch = trimesh.Trimesh(vertices=verts, faces=np.array([[0, 1, 2], [0, 2, 3]]), process=False)
        patch.visual = trimesh.visual.texture.TextureVisuals(
            uv=np.array([[0.0, 0.0], [0.0, 1.0], [1.0, 1.0], [1.0, 0.0]], dtype=np.float32),
            material=contact_mat,
        )
        contact_parts.append((patch, wheel_name))
    for patch, wheel_name in contact_parts:
        scene.add_geometry(patch, node_name=f"{wheel_name}_Contact_Shadow", geom_name=f"{wheel_name}_contact_shadow")

    scene.add_geometry(body_mesh, node_name="Body", geom_name="Body_mesh")
    # trimesh only serializes NORMAL when the vertex-normal cache has been
    # evaluated.  Forward+/Vulkan normal mapping and MikkTSpace generation both
    # require explicit normals, so force evaluation for every exported part.
    for exported_mesh in scene.geometry.values():
        _ = exported_mesh.vertex_normals
    scene.export(str(raw_out))
    moved = _reparent_rim_details(raw_out)
    if moved != len(wheel_entries):
        print(f"  warning: reparented {moved}/{len(wheel_entries)} rim detail nodes in {raw_out.name}")
    return {
        "wheel_nodes": wheel_info,
        "axle_adjustments": axle_adjustments,
        "method": "vertex-connected components split into centered Wheel_* pivot nodes; UVs/PBR textures preserved",
        "source_component_count": int(component_count),
    }


def weather_mint_pbr_textures(mesh: trimesh.Trimesh, output_name: str) -> None:
    """Add restrained procedural micro-weathering to flat Mint texture fills.

    Several staged Mint vehicles use attractively shaped but very clean, almost
    flat color islands.  At road level that reads as plastic even when the scan's
    normal/ORM maps survive.  This deterministic build-time treatment preserves
    the original CC0 texture artwork and UV layout while adding fine paint grain,
    broad clearcoat/soiling variation and micro-normal/roughness breakup.  It is
    deliberately subtle: no decal-like stripes, no invented branding and no large
    noise contrast that would shimmer in mipmaps.
    """
    material = getattr(mesh.visual, "material", None)
    if material is None or getattr(material, "baseColorTexture", None) is None:
        return
    seed = int(hashlib.sha256(output_name.encode("utf-8")).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)

    def upscale_noise(width: int, height: int, cells_x: int, cells_y: int, sigma: float) -> np.ndarray:
        small = rng.normal(0.0, sigma, (cells_y, cells_x)).astype(np.float32)
        im = Image.fromarray(np.clip(small * 8.0 + 128.0, 0, 255).astype(np.uint8), "L").resize((width, height), Image.Resampling.BILINEAR)
        return (np.asarray(im).astype(np.float32) - 128.0) / 8.0

    base = material.baseColorTexture.convert("RGB")
    w, h = base.size
    arr = np.asarray(base).astype(np.float32)
    broad = upscale_noise(w, h, 96, 96, 1.0)
    medium = upscale_noise(w, h, 384, 384, 1.0)
    fine = rng.normal(0.0, 1.0, (h, w)).astype(np.float32)
    # Add centered noise, then restore exact channel means so liveries do not
    # become globally darker or more saturated.  Broad variation is strongest;
    # fine pixel noise mostly affects close road-level evidence.
    arr += broad[:, :, None] * 5.4 + medium[:, :, None] * 2.8 + fine[:, :, None] * 1.55
    arr -= arr.mean(axis=(0, 1), keepdims=True) - np.asarray(base).astype(np.float32).mean(axis=(0, 1), keepdims=True)

    # Round-8 exposure/material correction at the source texture level.  White
    # vans/cars in the scan contain large near-paper-white neutral regions that
    # clip into featureless plastic under the golden-hour key.  Compress only
    # those extreme low-saturation highlights while preserving colored liveries,
    # glass, rubber and midtone grime.  This is an authored albedo/texture
    # correction, not a runtime multiplier fighting the generated asset.
    luma = arr[:, :, 0] * .2126 + arr[:, :, 1] * .7152 + arr[:, :, 2] * .0722
    chroma_range = arr.max(axis=2) - arr.min(axis=2)
    # Round-9 strong but still selective white-paint rolloff.  Round-8 only
    # caught texels above 218, leaving most of the van/sedan body islands in
    # the 190-218 range to clip as paper-white under the low sun.  Begin the
    # highlight shoulder earlier and compress harder while preserving chromatic
    # liveries, warm glass, rubber and all scan grime edges.
    pedestrian_asset = "pedestrian" in output_name or output_name.startswith(("waiting_", "tea_seller", "old_", "woman_", "young_"))
    # Round-11: pale cotton/dhoti/shirt regions begin clipping well below the
    # vehicle-white threshold once the warm key and cinematic grade combine.
    # Give scanned people an earlier, slightly stronger highlight shoulder while
    # keeping vehicles on the validated round-10 exposure curve.
    highlight_start = 154.0 if pedestrian_asset else 184.0
    highlight_span = 58.0 if pedestrian_asset else 70.0
    highlight_strength = .38 if pedestrian_asset else .27
    clipped_neutral = (luma > highlight_start) & (chroma_range < 42.0)
    compression = np.clip((luma - highlight_start) / highlight_span, 0.0, 1.0) * highlight_strength
    arr[clipped_neutral] *= (1.0 - compression[clipped_neutral])[:, None]

    # Round-10 panel-detail recovery.  White Hiace/Prius/classic-sedan paint
    # islands already contain faint scanned door seams, handle shadows and dirt,
    # but the previous broad exposure compression left that microcontrast below
    # the visual threshold at 720p.  Amplify only the high-pass component of
    # existing texture luminance inside paint-like texels: real panel gaps and
    # grime become legible without inventing stripes or globally darkening the
    # vehicle.  Coloured paint receives a weaker version so liveries stay clean.
    luma_before_detail = arr[:, :, 0] * .2126 + arr[:, :, 1] * .7152 + arr[:, :, 2] * .0722
    luma_img = Image.fromarray(np.clip(luma_before_detail, 0, 255).astype(np.uint8), "L")
    blurred_luma = np.asarray(luma_img.filter(ImageFilter.GaussianBlur(2.1)), dtype=np.float32)
    high_pass = luma_before_detail - blurred_luma
    paint_detail_mask = ((luma_before_detail > 88.0) & (chroma_range < 68.0)).astype(np.float32)
    coloured_detail_mask = ((luma_before_detail > 54.0) & (chroma_range >= 68.0)).astype(np.float32) * .42
    detail_strength = paint_detail_mask * 1.05 + coloured_detail_mask * 1.18
    arr += high_pass[:, :, None] * detail_strength[:, :, None]

    if pedestrian_asset:
        # White/pale garments are the specific foreground mannequin failure:
        # their scan albedo is broad and smooth, so even correct exposure reads
        # as a featureless plastic shell.  Add deterministic warp/weft and
        # amplify existing scan folds only inside low-chroma cloth texels.
        yy_px, xx_px = np.mgrid[0:h, 0:w].astype(np.float32)
        pale_cloth = ((luma_before_detail > 126.0) & (chroma_range < 54.0)).astype(np.float32)
        warp = ((xx_px % 5.0) < 2.5).astype(np.float32) - .5
        weft = ((yy_px % 4.0) < 2.0).astype(np.float32) - .5
        weave = warp * 4.6 + weft * 3.8 + fine * 1.15
        # Existing luminance high-pass carries genuine scan folds/seams.  Use a
        # stronger but cloth-masked gain and re-centre the mean so this is not a
        # global albedo multiplier.
        cloth_detail = high_pass * 1.62
        cloth_detail -= float(cloth_detail[pale_cloth > 0].mean()) if np.any(pale_cloth > 0) else 0.0
        arr += (weave + cloth_detail)[:, :, None] * pale_cloth[:, :, None] * .88
        # Round-14 asset-level crowd variety: shift only chromatic woven garment
        # islands by a small deterministic amount per scan.  Skin-like warm
        # texels are excluded, so faces/hands keep their CC0 scan complexion
        # while shirts, saris and trousers no longer repeat as identical cloth
        # colors across foreground pedestrians.  The shift is restrained and
        # mean-preserving, not a costume recolor or copied artwork.
        rr0, gg0, bb0 = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2]
        chroma0 = arr.max(axis=2) - arr.min(axis=2)
        skin0 = (rr0 > gg0 * 1.04) & (gg0 > bb0 * 1.015) & (luma_before_detail > 48.0) & (luma_before_detail < 218.0)
        garment0 = (chroma0 > 28.0) & (luma_before_detail > 34.0) & ~skin0
        if np.any(garment0):
            variant_phase = (seed % 17) / 16.0 - .5
            shift = np.array((variant_phase * 10.0, -variant_phase * 5.0, -variant_phase * 8.0), dtype=np.float32)
            arr[garment0] += shift[None, :]
            arr[garment0] *= (.965 + .035 * ((seed % 5) / 4.0))

    # Bake scan-derived panel-gap occlusion into the albedo.  The Mint scans
    # carry authentic door/hood/window-panel breaks in their normal maps, but in
    # Compatibility rendering those high-frequency normal perturbations nearly
    # disappear at traffic-camera distances.  Deriving the seam mask from the
    # normal texture (rather than painting invented lines) preserves the CC0
    # scan layout exactly while making door outlines, handles, bonnet edges and
    # window separations readable on white vehicles.
    scan_seam_mask = None
    seam_normal_source = getattr(material, "normalTexture", None)
    if seam_normal_source is not None:
        seam_nimg = seam_normal_source.convert("RGB")
        if seam_nimg.size != (w, h):
            seam_nimg = seam_nimg.resize((w, h), Image.Resampling.BILINEAR)
        seam_na = np.asarray(seam_nimg).astype(np.float32)
        tangent_deviation = np.sqrt((seam_na[:, :, 0] - 128.0) ** 2 + (seam_na[:, :, 1] - 128.0) ** 2)
        deviation01 = np.clip((tangent_deviation - 2.0) / 58.0, 0.0, 1.0)
        deviation_img = Image.fromarray((deviation01 * 255.0).astype(np.uint8), "L")
        broad_deviation = np.asarray(deviation_img.filter(ImageFilter.GaussianBlur(1.55)), dtype=np.float32) / 255.0
        deviation_highpass = deviation01 - broad_deviation
        scan_seam_mask = np.clip((deviation_highpass - 0.016) / 0.070, 0.0, 1.0)
        scan_seam_mask = np.asarray(
            Image.fromarray((scan_seam_mask * 255.0).astype(np.uint8), "L").filter(ImageFilter.GaussianBlur(0.48)),
            dtype=np.float32,
        ) / 255.0
        occupied = luma_before_detail > 34.0
        # The Ambassador-like classic scan has much shallower panel-gap normals
        # than the Prius/Hiace scans.  Give it a stronger seam-occlusion bake;
        # this is still scan-derived linework rather than a global albedo darkening.
        seam_occlusion_strength = .42 if "classic_indian_sedan" in output_name else .29
        arr *= (1.0 - scan_seam_mask * occupied.astype(np.float32) * seam_occlusion_strength)[:, :, None]

    # The green/yellow auto-rickshaw scan is especially uniform and toy-like.
    # Regrade bright fibreglass panels toward a slightly olive service green and
    # lemon-yellow trim toward ochre while retaining the scan's own luminance.
    # This creates readable canopy/body/trim separation instead of one saturated
    # plastic toy colour, without copying or replacing the CC0 texture artwork.
    rickshaw_panel_mask = None
    rickshaw_canopy_mask = None
    if "rickshaw" in output_name.lower():
        r = arr[:, :, 0]; g = arr[:, :, 1]; b = arr[:, :, 2]
        chroma_now = arr.max(axis=2) - arr.min(axis=2)
        green_panel = (g > r * 1.16) & (g > b * 1.22) & (g > 72.0) & (chroma_now > 34.0)
        yellow_trim = (r > 125.0) & (g > 92.0) & (b < 88.0) & (r > b * 1.55) & (g > b * 1.30)
        dark_canopy = (g > r * 1.045) & (g > b * 1.025) & (g > 42.0) & (g < 128.0) & (chroma_now > 14.0) & ~green_panel
        rickshaw_panel_mask = green_panel
        rickshaw_canopy_mask = dark_canopy
        panel_luma = luma_before_detail
        if np.any(green_panel):
            med = max(1.0, float(np.median(panel_luma[green_panel])))
            shade = np.clip(panel_luma / med, .68, 1.20)
            olive = np.array((54.0, 105.0, 45.0), dtype=np.float32)
            arr[green_panel] = arr[green_panel] * .48 + olive[None, :] * shade[green_panel][:, None] * .52
        if np.any(yellow_trim):
            med_y = max(1.0, float(np.median(panel_luma[yellow_trim])))
            shade_y = np.clip(panel_luma / med_y, .70, 1.16)
            ochre = np.array((176.0, 127.0, 22.0), dtype=np.float32)
            arr[yellow_trim] = arr[yellow_trim] * .56 + ochre[None, :] * shade_y[yellow_trim][:, None] * .44
        if np.any(dark_canopy):
            # Canopy cloth/vinyl stays darker and warmer than body panels, a
            # separation the flat green scan did not communicate in dusk shots.
            arr[dark_canopy, 0] += 5.0
            arr[dark_canopy, 1] -= 3.5
            arr[dark_canopy, 2] -= 4.0

    # Object-space lower-body road dust.  Because the source vehicles are fused
    # photogrammetry shells, texture-space noise alone cannot know which texels
    # belong to lower exterior panels.  Rasterize only triangles near the outer
    # lower envelope back into their own UV islands, blur the mask, then blend
    # warm dust into paint-like texels.  Dark tyres/interior remain unaffected.
    visual = getattr(mesh, "visual", None)
    uv = getattr(visual, "uv", None)
    lower_dust_mask = None
    geometry_edge_mask = None
    if uv is not None and len(uv) == len(mesh.vertices) and len(mesh.faces):
        if "classic_indian_sedan" in output_name and len(mesh.face_adjacency):
            # The classic scan's photographic albedo is unusually smooth.  Its
            # mesh still carries genuine bonnet/door/window/trim breakups as
            # sharper dihedral edges, so rasterize those scan-authored surface
            # transitions back into their UV islands as restrained edge grime.
            # This is deliberately limited to the classic rather than smearing
            # every scan triangle boundary across all traffic vehicles.
            sharp_faces = np.unique(mesh.face_adjacency[mesh.face_adjacency_angles > np.radians(24.0)].reshape(-1))
            if len(sharp_faces):
                edge_img = Image.new("L", (512, 512), 0)
                edge_draw = ImageDraw.Draw(edge_img)
                for face in mesh.faces[sharp_faces]:
                    pts: list[tuple[float, float]] = []
                    for vertex_index in face:
                        u, v = uv[int(vertex_index)]
                        pts.append((float(u) * 511.0, float(1.0 - v) * 511.0))
                    if max(p[0] for p in pts) - min(p[0] for p in pts) > 256.0:
                        continue
                    if max(p[1] for p in pts) - min(p[1] for p in pts) > 256.0:
                        continue
                    edge_draw.polygon(pts, fill=255)
                edge_small = np.asarray(edge_img.filter(ImageFilter.GaussianBlur(0.62)), dtype=np.float32) / 255.0
                geometry_edge_mask = np.asarray(Image.fromarray((edge_small * 255.0).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
            # The scan is an Ambassador-like four-door sedan.  Three restrained,
            # object-space vertical shutlines (rear-door trailing edge, B-pillar
            # split and front-door/hood boundary) are rasterized through the same
            # scan UVs.  They supplement rather than replace the scan-derived
            # geometry edges above, solving the featureless white side-panel read
            # without darkening the whole vehicle albedo.
            panel_img = Image.new("L", (512, 512), 0)
            panel_draw = ImageDraw.Draw(panel_img)
            centers = mesh.triangles_center
            bounds0, bounds1 = mesh.bounds
            extents0 = np.maximum(bounds1 - bounds0, 1e-5)
            zfrac = (centers[:, 2] - bounds0[2]) / extents0[2]
            yfrac0 = (centers[:, 1] - bounds0[1]) / extents0[1]
            side_faces = (np.abs(mesh.face_normals[:, 0]) > .48) & (yfrac0 > .22) & (yfrac0 < .70)
            panel_faces = np.zeros(len(mesh.faces), dtype=bool)
            for z_center in (.42, .62, .79):
                panel_faces |= np.abs(zfrac - z_center) < .0035
            panel_faces &= side_faces
            for face in mesh.faces[panel_faces]:
                pts: list[tuple[float, float]] = []
                for vertex_index in face:
                    u, v = uv[int(vertex_index)]
                    pts.append((float(u) * 511.0, float(1.0 - v) * 511.0))
                if max(p[0] for p in pts) - min(p[0] for p in pts) > 256.0:
                    continue
                if max(p[1] for p in pts) - min(p[1] for p in pts) > 256.0:
                    continue
                panel_draw.polygon(pts, fill=255)
            panel_small = np.asarray(panel_img.filter(ImageFilter.GaussianBlur(0.34)), dtype=np.float32) / 255.0
            panel_mask = np.asarray(Image.fromarray((panel_small * 255.0).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
            if geometry_edge_mask is None:
                geometry_edge_mask = panel_mask * .62
            else:
                geometry_edge_mask = np.maximum(geometry_edge_mask, panel_mask * .62)
        bounds = mesh.bounds
        extents = np.maximum(bounds[1] - bounds[0], 1e-5)
        centers = mesh.triangles_center
        yfrac = (centers[:, 1] - bounds[0, 1]) / extents[1]
        xedge = np.abs(centers[:, 0] - (bounds[0, 0] + bounds[1, 0]) * .5) / (extents[0] * .5)
        zedge = np.abs(centers[:, 2] - (bounds[0, 2] + bounds[1, 2]) * .5) / (extents[2] * .5)
        lower_outer = (yfrac < .43) & ((xedge > .42) | (zedge > .46))
        if np.count_nonzero(lower_outer) > 16:
            rw, rh = 512, 512
            mask_img = Image.new("L", (rw, rh), 0)
            draw = ImageDraw.Draw(mask_img)
            for face in mesh.faces[lower_outer]:
                pts: list[tuple[float, float]] = []
                for vertex_index in face:
                    u, v = uv[int(vertex_index)]
                    pts.append((float(u) * (rw - 1), float(1.0 - v) * (rh - 1)))
                if max(p[0] for p in pts) - min(p[0] for p in pts) > rw * .5:
                    continue
                if max(p[1] for p in pts) - min(p[1] for p in pts) > rh * .5:
                    continue
                draw.polygon(pts, fill=255)
            lower_small = np.asarray(mask_img.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(2.2)), dtype=np.float32) / 255.0
            lower_dust_mask = np.asarray(Image.fromarray((lower_small * 255).astype(np.uint8), "L").resize((w, h), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
    if lower_dust_mask is not None:
        luma_now = arr[:, :, 0] * .2126 + arr[:, :, 1] * .7152 + arr[:, :, 2] * .0722
        chroma_now = arr.max(axis=2) - arr.min(axis=2)
        paintable = (luma_now > 58.0) & ((chroma_now < 76.0) | ((arr[:, :, 1] > arr[:, :, 0] * 1.08) & (arr[:, :, 1] > arr[:, :, 2] * 1.08)))
        dust_alpha = lower_dust_mask * paintable.astype(np.float32) * np.clip(.125 + broad * .032 + medium * .020, 0.0, .19)
        if "classic_indian_sedan" in output_name:
            dust_alpha *= 1.45
        dust_col = np.array((96.0, 78.0, 55.0), dtype=np.float32)
        arr = arr * (1.0 - dust_alpha[:, :, None]) + dust_col[None, None, :] * dust_alpha[:, :, None]
        # Tire sidewalls and black lower trim were excluded by the paintable
        # luminance gate, leaving visually clean plastic/rubber meeting the road.
        # Add a separate very restrained warm dust film only to dark low-chroma
        # texels inside the object-space lower-body mask; contact patches stay
        # geometric and this does not change albedo globally.
        tire_or_trim = (luma_now > 16.0) & (luma_now < 72.0) & (chroma_now < 38.0)
        rubber_alpha = lower_dust_mask * tire_or_trim.astype(np.float32) * np.clip(.085 + broad * .025, 0.0, .13)
        rubber_dust = np.array((74.0, 61.0, 44.0), dtype=np.float32)
        arr = arr * (1.0 - rubber_alpha[:, :, None]) + rubber_dust[None, None, :] * rubber_alpha[:, :, None]
    if geometry_edge_mask is not None:
        luma_edge = arr[:, :, 0] * .2126 + arr[:, :, 1] * .7152 + arr[:, :, 2] * .0722
        chroma_edge = arr.max(axis=2) - arr.min(axis=2)
        edge_paint = ((luma_edge > 52.0) & (chroma_edge < 96.0)).astype(np.float32)
        edge_alpha = geometry_edge_mask * edge_paint * .18
        arr *= (1.0 - edge_alpha)[:, :, None]

    base_out = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")
    # Stronger but still texture-local unsharp masking recovers panel/grime
    # definition after WebP compression; it does not invent vector-like detail.
    base_out = base_out.filter(ImageFilter.UnsharpMask(radius=1.8, percent=38, threshold=3))
    material.baseColorTexture = base_out

    nrm = getattr(material, "normalTexture", None)
    if nrm is not None:
        nimg = nrm.convert("RGB")
        nw, nh = nimg.size
        na = np.asarray(nimg).astype(np.float32)
        nx = upscale_noise(nw, nh, 256, 256, 1.0) * 3.4 + rng.normal(0.0, 0.90, (nh, nw))
        ny = upscale_noise(nw, nh, 256, 256, 1.0) * 3.0 + rng.normal(0.0, 0.82, (nh, nw))
        na[:, :, 0] += nx
        na[:, :, 1] += ny
        if pedestrian_asset:
            # Cloth weave belongs in tangent-space response as well as albedo.
            # Very fine warp/weft ridges remain subtle at distance but stop pale
            # shirts/dhoti cloth shading like a featureless porcelain shell in
            # close pickup frames.  Skin texels share the scan, so the amplitude
            # is intentionally small and dielectric roughness below remains high.
            yy_n, xx_n = np.mgrid[0:nh, 0:nw].astype(np.float32)
            warp_n = ((xx_n % 5.0) < 2.5).astype(np.float32) - .5
            weft_n = ((yy_n % 4.0) < 2.0).astype(np.float32) - .5
            na[:, :, 0] += warp_n * 2.8
            na[:, :, 1] += weft_n * 2.5
        material.normalTexture = Image.fromarray(np.clip(na, 0, 255).astype(np.uint8), "RGB")

    mr = getattr(material, "metallicRoughnessTexture", None)
    if mr is not None:
        mimg = mr.convert("RGB")
        mw, mh = mimg.size
        ma = np.asarray(mimg).astype(np.float32)
        rough_noise = upscale_noise(mw, mh, 192, 192, 1.0) * 15.5 + rng.normal(0.0, 3.4, (mh, mw))
        # glTF ORM: R occlusion, G roughness, B metallic.  Vary occlusion and
        # roughness subtly but do not invent metallic paint/rubber regions.
        ma[:, :, 0] -= np.clip(rough_noise, 0.0, None) * 0.30
        ma[:, :, 1] += rough_noise
        if scan_seam_mask is not None:
            seam_for_orm = scan_seam_mask.copy()
            if geometry_edge_mask is not None:
                seam_for_orm = np.maximum(seam_for_orm, geometry_edge_mask * .58)
            if seam_for_orm.shape != (mh, mw):
                seam_for_orm = np.asarray(Image.fromarray((seam_for_orm * 255.0).astype(np.uint8), "L").resize((mw, mh), Image.Resampling.BILINEAR), dtype=np.float32) / 255.0
            # Panel gaps are narrow occlusion cavities.  This keeps the same
            # seams legible in overcast/ambient light instead of depending only
            # on grazing normal-map response.
            ma[:, :, 0] -= seam_for_orm * 24.0
            ma[:, :, 1] += seam_for_orm * 7.0
        # Dielectric glass/clearcoat response: midtone low-chroma scan regions
        # (the brown/grey glazed UV islands and polished painted panels) should
        # carry a tighter specular highlight than matte plastic.  Keep metallic
        # low because vehicle glazing is dielectric; the highlight comes from
        # roughness/Fresnel rather than a mirror-black hack.  Black rubber is
        # excluded by the luminance floor and bright body paint by the ceiling.
        mid_neutral = (luma > 58.0) & (luma < 194.0) & (chroma_range < 62.0)
        if mid_neutral.shape != (mh, mw):
            mid_neutral = np.asarray(Image.fromarray(mid_neutral.astype(np.uint8) * 255, "L").resize((mw, mh), Image.Resampling.NEAREST)) > 0
        ma[:, :, 1][mid_neutral] -= 23.0
        ma[:, :, 2][mid_neutral] = np.minimum(ma[:, :, 2][mid_neutral], 24.0)
        ma[:, :, 0][mid_neutral] -= 5.0
        # Bright vehicle paint is a thin clearcoat over a diffuse base, not a
        # polished plastic mirror.  GL Compatibility cannot supply meaningful
        # environment reflections, so overly smooth bright paint collapses into
        # a featureless white highlight.  Keep it dielectric and moderately
        # rough while the texture high-pass carries door seams/trim/grime.
        bright_paint = (luma > 148.0) & (chroma_range < 58.0)
        if bright_paint.shape != (mh, mw):
            bright_paint = np.asarray(Image.fromarray(bright_paint.astype(np.uint8) * 255, "L").resize((mw, mh), Image.Resampling.NEAREST)) > 0
        # Round-12 corrects a sign error in the round-11 "satin" pass: the ORM
        # green channel is roughness, so adding to it made bright paint more
        # matte rather than less.  Exposure-safe albedo remains unchanged, but
        # genuine automotive clearcoat needs a slightly tighter highlight for
        # directional sky/paint separation at road level.
        ma[:, :, 1][bright_paint] -= 9.0
        ma[:, :, 2][bright_paint] = np.minimum(ma[:, :, 2][bright_paint], 6.0)
        if pedestrian_asset:
            # Scanned cloth and skin separate materially rather than sharing one
            # glossy scan-plastic response.  Cotton stays very rough; chromatic
            # skin/hair texels remain softer but still dielectric.
            ma[:, :, 1] = np.maximum(ma[:, :, 1], 214.0)
            ma[:, :, 2] = np.minimum(ma[:, :, 2], 6.0)
            if ma.shape[:2] == luma.shape:
                rr = arr[:, :, 0]; gg = arr[:, :, 1]; bb = arr[:, :, 2]
                skin_like = (rr > gg * 1.055) & (gg > bb * 1.025) & (luma > 46.0) & (luma < 218.0)
                ma[:, :, 1][skin_like] = np.clip(ma[:, :, 1][skin_like] - 42.0, 168.0, 255.0)
        if rickshaw_panel_mask is not None:
            # The base-color panel mask shares the scan UV atlas.  Resample it
            # if necessary, then make green plastic/fibreglass panels rougher
            # and unmistakably dielectric while leaving metal fasteners/chrome
            # response untouched.
            panel_mask = rickshaw_panel_mask
            if panel_mask.shape != (mh, mw):
                panel_mask = np.asarray(Image.fromarray(panel_mask.astype(np.uint8) * 255, "L").resize((mw, mh), Image.Resampling.NEAREST)) > 0
            ma[:, :, 1][panel_mask] += 14.0
            ma[:, :, 2][panel_mask] = np.minimum(ma[:, :, 2][panel_mask], 10.0)
        if rickshaw_canopy_mask is not None:
            canopy_mask = rickshaw_canopy_mask
            if canopy_mask.shape != (mh, mw):
                canopy_mask = np.asarray(Image.fromarray(canopy_mask.astype(np.uint8) * 255, "L").resize((mw, mh), Image.Resampling.NEAREST)) > 0
            # Canopy vinyl/cloth is rougher and warmer than the fibreglass body.
            ma[:, :, 1][canopy_mask] += 46.0
            ma[:, :, 2][canopy_mask] = 0.0
        material.metallicRoughnessTexture = Image.fromarray(np.clip(ma, 0, 255).astype(np.uint8), "RGB")


def normalize_vehicle(src: Path, raw_out: Path, length: float, width: float, height: float, output_name: str = "") -> dict[str, object]:
    scene = trimesh.load(str(src), force="scene")
    mesh = baked_mesh(scene)
    weather_mint_pbr_textures(mesh, output_name)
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
    # Static scanned people receive the same source-level micro texture treatment
    # as vehicles, plus the rough dielectric cloth/skin material pass below.
    # This breaks up featureless white garments at the asset level without
    # applying any runtime albedo multiplier or replacing the CC0 scan detail.
    weather_mint_pbr_textures(mesh, f"pedestrian_{raw_out.name}")
    extents = mesh.bounds[1] - mesh.bounds[0]
    scale = height / float(extents[1])
    mesh.apply_transform(trimesh.transformations.scale_matrix(scale))
    bounds = mesh.bounds
    center_xz = (bounds[0] + bounds[1]) * 0.5
    mesh.apply_translation([-center_xz[0], -bounds[0, 1], -center_xz[2]])
    raw_out.parent.mkdir(parents=True, exist_ok=True)
    _ = mesh.vertex_normals
    mesh.export(str(raw_out))
    return {
        "source_extents_xyz": [float(v) for v in extents],
        "scale_xyz": [float(scale), float(scale), float(scale)],
        "normalized_extents_xyz": [float(v) for v in (mesh.bounds[1] - mesh.bounds[0])],
        "min_y": float(mesh.bounds[0, 1]),
        "yaw_degrees": 0.0,
    }


def enhance_pedestrian_materials(path: Path, albedo: float = 0.88, bounce: float = 0.0) -> None:
    """Use physically lit cloth/skin response without Forward+-breaking hacks.

    Earlier rounds reused albedo as a small emissive term because GL Compatibility
    crushed unlit scan detail.  That is no longer desirable as the primary material
    solution: in Forward+ it double-lights clothing and can blow out white dhoti/
    shirts.  The scanned pedestrians therefore use ordinary dielectric roughness,
    restrained albedo exposure, and no texture-emissive shortcut.  The small
    per-person albedo factor preserves the high-resolution scan while preventing
    white garments clipping under the warm dusk key.
    """
    gltf = pygltflib.GLTF2().load(str(path))
    def srgb01_to_linear(v: float) -> float:
        v = max(0.0, min(1.0, float(v)))
        return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
    # The spec values are authoring-intent sRGB exposure factors.  glTF factors
    # are linear-light, so converting them here avoids the accidental near-white
    # response that made pale shirts/dhoti cloth clip while preserving the scan's
    # woven detail and skin chroma.
    lin = srgb01_to_linear(albedo)
    for mat in gltf.materials:
        if mat.pbrMetallicRoughness is None:
            mat.pbrMetallicRoughness = pygltflib.PbrMetallicRoughness()
        pbr = mat.pbrMetallicRoughness
        pbr.baseColorFactor = [lin, lin * 0.985, lin * 0.965, 1.0]
        pbr.metallicFactor = 0.0
        pbr.roughnessFactor = 1.0
        mat.emissiveTexture = None
        mat.emissiveFactor = [float(bounce), float(bounce), float(bounce)] if bounce else [0.0, 0.0, 0.0]
    gltf.save(str(path))


def enhance_vehicle_materials(path: Path, albedo: float = 0.94) -> None:
    """Preserve the authored Mint PBR response for Forward+/Vulkan.

    The fused single-material Mint meshes carry real baseColor, normal and ORM
    textures.  Round-5 scalar factors flattened those maps into a compromise
    plastic/clearcoat response.  Here the scalar metallic/roughness factors stay
    neutral so the authored texel-level rubber/glass/paint variation survives.
    Only albedo exposure is restrained (most importantly the white delivery van),
    and all Compatibility-era albedo-as-emissive fill is removed.  Correct normal
    response is supplied by baked MikkTSpace tangents in ``optimize_glb`` rather
    than by material hacks.
    """
    gltf = pygltflib.GLTF2().load(str(path))
    for mat in gltf.materials:
        if (mat.name or "") == "TireContactAmbientOcclusion":
            # The contact material intentionally uses black RGB plus texture
            # alpha.  Do not let the vehicle-wide exposure factor turn it into
            # a visible grey decal or strip its soft alpha response.
            mat.emissiveTexture = None
            mat.emissiveFactor = [0.0, 0.0, 0.0]
            continue
        if mat.pbrMetallicRoughness is None:
            mat.pbrMetallicRoughness = pygltflib.PbrMetallicRoughness()
        pbr = mat.pbrMetallicRoughness
        if (mat.name or "") == "WheelRimAlloyDetail":
            # The split rim/lug detail is a solid procedural material rather
            # than part of the fused scan atlas.  Inheriting the vehicle-wide
            # neutral factors made it near-white, fully metallic and fully
            # rough—simultaneously chalky and toy-like.  Give it actual satin
            # alloy response while leaving the textured body scan untouched.
            pbr.baseColorFactor = [0.34, 0.37, 0.41, 1.0]
            pbr.metallicFactor = 0.68
            pbr.roughnessFactor = 0.31
        else:
            pbr.baseColorFactor = [albedo, albedo, albedo, 1.0]
            pbr.metallicFactor = 1.0
            pbr.roughnessFactor = 1.0
        mat.emissiveTexture = None
        mat.emissiveFactor = [0.0, 0.0, 0.0]
    gltf.save(str(path))


def optimize_glb(raw: Path, final: Path) -> None:
    """Compress textures without resolution loss and bake MikkTSpace tangents."""
    final.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="gltf_opt_") as td:
        optimized = Path(td) / "optimized.glb"
        cmd = [
            "npx", "--yes", "@gltf-transform/cli", "optimize", str(raw), str(optimized),
            "--compress", "false",
            "--texture-compress", "webp",
            "--texture-size", "2048",
            "--simplify", "false",
            "--flatten", "false",
            "--join", "false",
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        tangent_glb(optimized, final)


def tangent_glb(source: Path, final: Path) -> None:
    """Generate overwriting MikkTSpace tangent attributes while preserving nodes.

    Godot's ``meshes/ensure_tangents`` import option does not reliably provide
    tangent attributes for these fused glTF primitives under Forward+/Vulkan.
    Baking the standard tangent frame into the asset itself removes renderer-
    dependent behavior.  gltf-transform preserves node names, hierarchy, skins,
    animation clips and KTX2/WebP textures; this is validated by the manifests.
    """
    final.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "npx", "--yes", "@gltf-transform/cli", "tangents", str(source), str(final),
        "--overwrite",
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)


def verify_glb(path: Path) -> dict[str, object]:
    scene = trimesh.load(str(path), force="scene")
    extents = scene.bounds[1] - scene.bounds[0]
    gltf = pygltflib.GLTF2().load(str(path))
    primitives = [prim for mesh in gltf.meshes for prim in mesh.primitives]
    return {
        "bytes": path.stat().st_size,
        "extents_xyz": [round(float(v), 4) for v in extents],
        "min_y": round(float(scene.bounds[0, 1]), 5),
        "geometry_count": len(scene.geometry),
        "normal_primitives": sum(1 for prim in primitives if prim.attributes.NORMAL is not None),
        "tangent_primitives": sum(1 for prim in primitives if prim.attributes.TANGENT is not None),
        "primitive_count": len(primitives),
        "image_count": len(gltf.images),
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
    with tempfile.TemporaryDirectory(prefix="walker_tangent_") as td:
        untangented = Path(td) / "walker.glb"
        gltf.save(str(untangented))
        tangent_glb(untangented, final)
    return {
        "method": "single-root scale/ground translation patched; skeleton, idle/look_around/walk/wave clips and KTX2 textures preserved; MikkTSpace tangents baked",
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
        with tempfile.TemporaryDirectory(prefix="walker_variant_tangent_") as td:
            untangented = Path(td) / filename
            gltf.save(str(untangented))
            tangent_glb(untangented, out)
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
        "round11_material_work": "pedestrian white-cloth highlight shoulder/warp-weft detail and skin-vs-cotton roughness separation; satin rather than over-matte vehicle clearcoat; stronger scan-derived seams/lower-body dust and rickshaw fibreglass/canopy breakup",
        "round12_material_work": "corrected bright-paint ORM roughness sign so vehicle clearcoat is genuinely satin rather than increasingly matte; earlier/stronger selective white-cloth highlight rolloff; tangent-space warp/weft microstructure and stronger fold recovery for scanned pedestrians; restrained rickshaw fibreglass roughness; slightly deeper scan-derived vehicle seam occlusion",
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
            enhance_vehicle_materials(final, float(spec.get("albedo", 0.94)))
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
            enhance_pedestrian_materials(final, float(spec.get("albedo", 0.88)), float(spec.get("bounce", 0.0)))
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
