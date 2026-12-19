class_name VehicleMaterialTuner
extends RefCounted

## Runtime integration pass for generated/CC0 vehicle GLBs.  Several converted
## paint/livery materials import with implausibly high metallic or chalky roughness;
## in GL Compatibility that makes otherwise detailed buses read as matte vector
## shells.  This pass preserves every mesh/rig node and only corrects physical
## material response: painted metal is dielectric with a restrained clearcoat,
## rubber is diffuse, and glass/chrome keep distinct reflectance.


static func tune_vehicle_materials(root: Node) -> void:
	if root == null:
		return
	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var node: Node = stack.pop_back()
		if node is MeshInstance3D:
			var mesh_inst: MeshInstance3D = node as MeshInstance3D
			_repair_custom_bus_livery_uvs(mesh_inst)
			if mesh_inst.mesh != null:
				var white_photogrammetry_vehicle: bool = str(root.name) in ["toyota_prius", "toyota_hiace"]
				for surface_idx: int in range(mesh_inst.mesh.get_surface_count()):
					var mat: Material = mesh_inst.get_active_material(surface_idx)
					if mat is StandardMaterial3D:
						_tune_standard_material(mat as StandardMaterial3D, white_photogrammetry_vehicle)
		for child: Node in node.get_children():
			stack.append(child)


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


static func _tune_standard_material(mat: StandardMaterial3D, white_photogrammetry_vehicle: bool = false) -> void:
	var n: String = mat.resource_name.to_lower()
	var painted: bool = n.contains("livery") or n.contains("vinyl") or n.contains("paint") or n.contains("trim_gloss")
	var rubber: bool = n.contains("rubber") or n.contains("tire") or n.contains("tyre")
	var glass: bool = n.contains("glass") or n.begins_with("screen")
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
		# Prius/Hiace use one atlas material.  Their near-white body paint was
		# effectively 0.86-0.94 reflective plus a small emissive bounce, so panel
		# shading disappeared even though the texture contains it.  Pull the base
		# paint into a physically plausible white-car range once (never compounding
		# across repeated AI spawns) and make the coating dielectric with clearcoat.
		mat.metallic = minf(mat.metallic, 0.07)
		mat.roughness = clampf(mat.roughness, 0.34, 0.46)
		mat.clearcoat_enabled = true
		mat.clearcoat = 0.30
		mat.clearcoat_roughness = 0.26
		if not mat.has_meta("round5_white_balance_applied"):
			mat.albedo_color = Color(mat.albedo_color.r * 0.84, mat.albedo_color.g * 0.84, mat.albedo_color.b * 0.84, mat.albedo_color.a)
			mat.set_meta("round5_white_balance_applied", true)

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
		mat.metallic = minf(mat.metallic, 0.08)
		mat.roughness = clampf(mat.roughness, 0.045, 0.11)
	elif bright_metal:
		mat.metallic = maxf(mat.metallic, 0.72)
		mat.roughness = clampf(mat.roughness, 0.14, 0.30)

	# Imported emissive lenses occasionally carry energy values tuned for another
	# renderer.  Keep them present but restrained in the gameplay lighting rig.
	if n.contains("headlight") or n.contains("taillight") or n.contains("amberlamp"):
		if mat.emission_enabled:
			mat.emission_energy_multiplier = minf(mat.emission_energy_multiplier, 1.25)
