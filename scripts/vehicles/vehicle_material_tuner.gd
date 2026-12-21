class_name VehicleMaterialTuner
extends RefCounted

## Runtime integration pass for generated/CC0 vehicle GLBs.  Several converted
## paint/livery materials import with implausibly high metallic or chalky roughness;
## in GL Compatibility that makes otherwise detailed buses read as matte vector
## shells.  This pass preserves every mesh/rig node and only corrects physical
## material response: painted metal is dielectric with a restrained clearcoat,
## rubber is diffuse, and glass/chrome keep distinct reflectance.


static func tune_vehicle_materials(root: Node, source_model_path: String = "") -> void:
	if root == null:
		return
	# Headless dummy-renderer validation only parses/instantiates scripts: visual
	# material tuning has no effect there but emits hundreds of null-mesh surface
	# warnings.  Skip the pass in that mode only; xvfb/GL rendering is unchanged.
	if DisplayServer.get_name() == "headless":
		return
	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var node: Node = stack.pop_back()
		if node is MeshInstance3D:
			var mesh_inst: MeshInstance3D = node as MeshInstance3D
			_repair_custom_bus_livery_uvs(mesh_inst)
			if mesh_inst.mesh != null:
				var white_photogrammetry_vehicle: bool = str(root.name) in ["toyota_prius", "toyota_hiace"] or source_model_path.contains("toyota_prius") or source_model_path.contains("toyota_hiace")
				for surface_idx: int in range(mesh_inst.mesh.get_surface_count()):
					var mat: Material = mesh_inst.get_active_material(surface_idx)
					if mat is StandardMaterial3D:
						_tune_standard_material(mat as StandardMaterial3D, white_photogrammetry_vehicle, source_model_path)
		for child: Node in node.get_children():
			stack.append(child)


static func add_contact_shadow_card(parent: Node3D, length_m: float, width_m: float) -> void:
	# Round-7 procedural local-occlusion card.  It is deliberately small and
	# vehicle-following: this represents the real persistent underside contact
	# darkening that GL Compatibility cannot otherwise produce without SSAO,
	# not a fake directional cast shadow.  The generated card's long axis is
	# local X while project vehicles use local Z as their longitudinal axis.
	if parent == null or parent.get_node_or_null("VehicleContactShadow") != null:
		return
	var bus_like: bool = length_m > 7.0
	var path: String = "res://assets/models/environment/vehicle_tire_pressure_contact_round14.glb" if bus_like else "res://assets/models/environment/tire_pressure_contact_card_round12.glb"
	if bus_like and not ResourceLoader.exists(path):
		path = "res://assets/models/environment/tire_pressure_contact_card_round12.glb"
	if not ResourceLoader.exists(path):
		path = "res://assets/models/environment/%s_round8.glb" % ("bus_contact_shadow_card" if bus_like else "vehicle_contact_shadow_card")
	if not bus_like and not path.contains("round12") and not path.contains("round14") and ResourceLoader.exists("res://assets/models/environment/vehicle_contact_shadow_card_round11.glb"):
		path = "res://assets/models/environment/vehicle_contact_shadow_card_round11.glb"
	if not ResourceLoader.exists(path):
		return
	var packed: PackedScene = load(path) as PackedScene
	if packed == null:
		return
	var card: Node3D = packed.instantiate() as Node3D
	if card == null:
		return
	card.name = "VehicleContactShadow"
	card.rotation.y = PI * 0.5
	card.position.y = 0.043
	var round10_car_card: bool = path.contains("round10") or path.contains("round11") or path.contains("round12")
	var pressure_card: bool = path.contains("round12") or path.contains("round14")
	var round14_bus_card: bool = path.contains("round14")
	var nominal_len: float = (11.8 if round14_bus_card else 2.85) if pressure_card else (11.85 if bus_like else (2.8 if round10_car_card else 4.7))
	var nominal_width: float = (2.65 if round14_bus_card else 1.48) if pressure_card else (2.58 if bus_like else (1.45 if round10_car_card else 2.02))
	# Keep the alpha footprint slightly inside the body outline so it reads as
	# wheel/underbody occlusion rather than a dark rectangular halo around paint.
	card.scale = Vector3(maxf(0.25, length_m / nominal_len * 0.94), 1.0, maxf(0.25, width_m / nominal_width * 0.92))
	parent.add_child(card)


static func _repair_custom_bus_livery_uvs(mesh_inst: MeshInstance3D) -> void:
	# The generated round-5 side-vinyl meshes are full-length rectangular side
	# panels, but their imported UV transform samples only a narrow corner crop
	# of the 2048px procedural livery sheet.  That hides the route lettering and
	# most weathered paint even though the licensed/procedural texture is present.
	# Re-map those flat side panels from their physical Z/Y bounds onto the full
	# livery sheet at runtime.  This is an integration repair only: mesh positions,
	# node names, door/wheel rig contracts and collision dimensions are untouched.
	if mesh_inst == null or mesh_inst.mesh == null:
		return
	var mesh_name: String = str(mesh_inst.name)
	if not (mesh_name == "Original_Livery_Vinyl_R" or mesh_name == "Original_Livery_Vinyl_L"):
		return
	for surface_idx: int in range(mesh_inst.mesh.get_surface_count()):
		var arrays: Array = mesh_inst.mesh.surface_get_arrays(surface_idx)
		var uvs: PackedVector2Array = arrays[Mesh.ARRAY_TEX_UV]
		if uvs.size() < 4:
			continue
		var min_uv := Vector2(9999.0, 9999.0)
		var max_uv := Vector2(-9999.0, -9999.0)
		for uv0: Vector2 in uvs:
			min_uv.x = minf(min_uv.x, uv0.x)
			min_uv.y = minf(min_uv.y, uv0.y)
			max_uv.x = maxf(max_uv.x, uv0.x)
			max_uv.y = maxf(max_uv.y, uv0.y)
		# Idempotence: once repaired the panel spans nearly the whole sheet.
		if max_uv.x - min_uv.x > 0.8 and max_uv.y - min_uv.y > 0.8:
			continue
		var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
		if vertices.size() < 4:
			continue
		var min_pos := Vector3(9999.0, 9999.0, 9999.0)
		var max_pos := Vector3(-9999.0, -9999.0, -9999.0)
		for p0: Vector3 in vertices:
			min_pos.x = minf(min_pos.x, p0.x); min_pos.y = minf(min_pos.y, p0.y); min_pos.z = minf(min_pos.z, p0.z)
			max_pos.x = maxf(max_pos.x, p0.x); max_pos.y = maxf(max_pos.y, p0.y); max_pos.z = maxf(max_pos.z, p0.z)
		var z_span: float = maxf(max_pos.z - min_pos.z, 0.001)
		var y_span: float = maxf(max_pos.y - min_pos.y, 0.001)
		var repaired_uvs := PackedVector2Array()
		repaired_uvs.resize(vertices.size())
		for vi2: int in range(vertices.size()):
			var p1: Vector3 = vertices[vi2]
			# U runs front-to-rear in the same direction as the generated sheet;
			# V runs downward so the text is upright on the vertical bus flank.
			var u: float = clampf((max_pos.z - p1.z) / z_span, 0.0, 1.0)
			var v: float = clampf((max_pos.y - p1.y) / y_span, 0.0, 1.0)
			repaired_uvs[vi2] = Vector2(u, v)
		var arrays_copy: Array = arrays.duplicate(true)
		arrays_copy[Mesh.ARRAY_TEX_UV] = repaired_uvs
		var repaired_mesh := ArrayMesh.new()
		repaired_mesh.add_surface_from_arrays(mesh_inst.mesh.surface_get_primitive_type(surface_idx), arrays_copy)
		var source_material: Material = mesh_inst.mesh.surface_get_material(surface_idx)
		if source_material != null:
			repaired_mesh.surface_set_material(surface_idx, source_material)
		mesh_inst.mesh = repaired_mesh


static func _tune_standard_material(mat: StandardMaterial3D, white_photogrammetry_vehicle: bool = false, source_model_path: String = "") -> void:
	var n: String = mat.resource_name.to_lower()
	var painted: bool = n.contains("livery") or n.contains("vinyl") or n.contains("paint") or n.contains("trim_gloss")
	var rubber: bool = n.contains("rubber") or n.contains("tire") or n.contains("tyre")
	var glass: bool = n.contains("glass") or n.begins_with("screen") or mat.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED
	var bright_metal: bool = n.contains("chrome") or n.contains("mirror") or n.contains("polished") or n.contains("reflector")

	# The Mint photogrammetry conversions carry a tiny baked emissive bounce map.
	# It is additive in addition to the already raised golden-hour ambient rig and
	# is enough to push white cloth/paint over the ACES shoulder.  Real vehicle
	# paint and cloth are not emitters; intentional lamp/LED materials are handled
	# separately below and are not affected because their emissive color/energy is
	# materially stronger or they do not reuse the albedo as a bounce texture.
	if mat.emission_enabled and mat.emission_texture != null and mat.emission_texture == mat.albedo_texture:
		var emissive_peak: float = maxf(mat.emission.r, maxf(mat.emission.g, mat.emission.b)) * mat.emission_energy_multiplier
		if emissive_peak <= 0.06:
			mat.emission_enabled = false

	if white_photogrammetry_vehicle and not painted and not glass and not rubber:
		# Round-6 Mint conversions already bake corrected photographic albedo and
		# remove the old emissive bounce.  Do not multiply their paint again here:
		# the retired round-5 0.84 white-balance factor double-darkened the new
		# textures and flattened panel shading.  Restrict runtime tuning to the
		# physically necessary dielectric/clearcoat response.
		mat.metallic = minf(mat.metallic, 0.07)
		mat.roughness = clampf(mat.roughness, 0.34, 0.46)
		mat.clearcoat_enabled = true
		mat.clearcoat = 0.30
		mat.clearcoat_roughness = 0.26

	var unified_scan_traffic: bool = source_model_path.contains("/traffic/") and n.is_empty()
	if unified_scan_traffic and not rubber:
		# Mint/tevy traffic scans often import as one unnamed material because the
		# photogrammetry mesh fuses painted panels, lamps and trim.  Keep the baked
		# corrected albedo untouched, but give the unified surface a restrained
		# dielectric coating so low-sky highlights read coherently instead of flat
		# matte plastic.  This is deliberately weaker than the custom-bus clearcoat.
		mat.metallic = minf(mat.metallic, 0.055)
		mat.roughness = clampf(mat.roughness, 0.30, 0.44)
		mat.clearcoat_enabled = true
		mat.clearcoat = 0.18
		mat.clearcoat_roughness = 0.32

	if painted:
		# Bus paint/vinyl is a dielectric coating over metal; metalness must remain
		# low or ambient-lit sides turn black/flat.  A modest clearcoat supplies the
		# golden-hour highlight while the albedo texture/livery remains visible.
		mat.metallic = minf(mat.metallic, 0.08)
		mat.roughness = clampf(mat.roughness, 0.28, 0.42)
		mat.clearcoat_enabled = true
		mat.clearcoat = 0.38
		mat.clearcoat_roughness = 0.24
	elif rubber:
		mat.metallic = 0.0
		mat.roughness = maxf(mat.roughness, 0.84)
		mat.specular_mode = BaseMaterial3D.SPECULAR_DISABLED
	elif glass:
		mat.metallic = minf(mat.metallic, 0.06)
		mat.roughness = clampf(mat.roughness, 0.035, 0.095)
		mat.clearcoat_enabled = true
		mat.clearcoat = 0.22
		mat.clearcoat_roughness = 0.12
	elif bright_metal:
		mat.metallic = maxf(mat.metallic, 0.72)
		mat.roughness = clampf(mat.roughness, 0.14, 0.30)

	# Imported emissive lenses occasionally carry energy values tuned for another
	# renderer.  Keep them present but restrained in the gameplay lighting rig.
	if n.contains("headlight") or n.contains("taillight") or n.contains("amberlamp"):
		if mat.emission_enabled:
			mat.emission_energy_multiplier = minf(mat.emission_energy_multiplier, 1.25)
