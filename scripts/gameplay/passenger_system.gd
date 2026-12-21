class_name PassengerSystem
extends Node3D

## Visible Sri Lankan passengers, glowing bus-bay beacon, door-triggered boarding
## with bell + LKR fares. Works with RouteManager and the player VehicleController.

const TRIGGER_RADIUS: float = 9.5
const BOARD_TIME: float = 2.1

var route_manager: RouteManager = null
var player: VehicleController = null

var passengers_onboard: int = 0
var passenger_capacity: int = 54
var boarding: bool = false
var can_board: bool = false
var prompt: String = ""

var _beacon_ring: Node3D
var _beacon_shaft: MeshInstance3D
var _beacon_arrow: MeshInstance3D
var _beacon_mat: StandardMaterial3D
var _waiting_group: Node3D
var _passenger_figures: Array[Node3D] = []
var _vendor_figures: Array[Node3D] = []
var _board_timer: float = 0.0
var _boarding_passengers: Array[Node3D] = []
var _stop_processed_cooldown: float = 0.0
var _pulse_time: float = 0.0
var _last_stop_id: String = ""
var _pending_boarded: int = 0
var _pending_alighted: int = 0
var _alighting_passengers: Array[Node3D] = []
var _alighting_targets: Array[Vector3] = []
var _stop_complete_hold: float = 0.0
var _tuktuk_hire_active: bool = false
var _tuktuk_pickup_trip_km: float = 0.0
var _tuktuk_meter_fare_lkr: int = 0
var _tuktuk_planned_distance_m: float = 0.0


func setup(rm: RouteManager, player_vehicle: VehicleController) -> void:
	route_manager = rm
	set_player(player_vehicle)
	_build_beacon()
	_build_waiting_group()
	if route_manager != null:
		route_manager.route_started.connect(_on_route_started)
	_refresh_stop_scene()


func _build_beacon() -> void:
	# Restrained physical stop-zone treatment: a thin reflective painted bay
	# outline plus one small illuminated bollard.  It replaces the earlier large
	# translucent green holographic blob; passengers, the shelter and the bus
	# doors carry the gameplay evidence instead of a volumetric beacon.
	_beacon_mat = StandardMaterial3D.new()
	# Worn reflective thermoplastic road paint, physically integrated with the
	# asphalt/concrete bay rather than a cyan holographic gameplay outline.
	_beacon_mat.albedo_color = Color(0.58, 0.53, 0.38)
	_beacon_mat.emission_enabled = false
	_beacon_mat.roughness = 0.88
	_beacon_mat.metallic = 0.0

	_beacon_ring = Node3D.new()
	_beacon_ring.name = "BusBayPhysicalOutline"
	add_child(_beacon_ring)
	var strip_specs: Array[Array] = [
		# local x center, z center, x width, z length — a 3.4 x 7.4m bus-bay frame
		[-1.70, 0.0, 0.11, 7.40],
		[1.70, 0.0, 0.11, 7.40],
		[0.0, -3.68, 3.48, 0.11],
		[0.0, 3.68, 3.48, 0.11],
	]
	for spec: Array in strip_specs:
		var strip := MeshInstance3D.new()
		strip.name = "ReflectiveBayPaint"
		var bm := BoxMesh.new()
		bm.size = Vector3(float(spec[2]), 0.026, float(spec[3]))
		strip.mesh = bm
		strip.material_override = _beacon_mat
		strip.position = Vector3(float(spec[0]), 0.035, float(spec[1]))
		_beacon_ring.add_child(strip)

	# Short steel/amber lighted bollard at one rear corner of the stop zone.
	_beacon_shaft = MeshInstance3D.new()
	_beacon_shaft.name = "BusBayLightedBollard"
	var cyl := CylinderMesh.new()
	cyl.top_radius = 0.065
	cyl.bottom_radius = 0.075
	cyl.height = 1.24
	cyl.radial_segments = 16
	_beacon_shaft.mesh = cyl
	var bollard_mat := StandardMaterial3D.new()
	bollard_mat.albedo_color = Color(0.12, 0.17, 0.19)
	bollard_mat.metallic = 0.55
	bollard_mat.roughness = 0.38
	_beacon_shaft.material_override = bollard_mat
	add_child(_beacon_shaft)
	# A rectangular amber service lamp plus a physical trilingual bus-stop sign
	# replace the former orange orb-on-a-post.  The pole remains slim and the
	# lamp output is restrained: this is street furniture, not an abstract beacon.
	var lamp_housing := MeshInstance3D.new()
	lamp_housing.name = "BollardServiceLamp"
	var housing_mesh := BoxMesh.new()
	housing_mesh.size = Vector3(0.16, 0.11, 0.13)
	lamp_housing.mesh = housing_mesh
	var housing_mat := StandardMaterial3D.new()
	housing_mat.albedo_color = Color(0.075, 0.085, 0.082)
	housing_mat.metallic = 0.52
	housing_mat.roughness = 0.35
	lamp_housing.material_override = housing_mat
	lamp_housing.position = Vector3(0.0, 0.65, 0.0)
	_beacon_shaft.add_child(lamp_housing)
	var lamp_slit := MeshInstance3D.new()
	lamp_slit.name = "WarmLampSlit"
	var slit_mesh := BoxMesh.new()
	slit_mesh.size = Vector3(0.115, 0.026, 0.012)
	lamp_slit.mesh = slit_mesh
	var slit_mat := StandardMaterial3D.new()
	slit_mat.albedo_color = Color(0.46, 0.25, 0.065)
	slit_mat.emission_enabled = true
	slit_mat.emission = Color(0.88, 0.42, 0.09)
	slit_mat.emission_energy_multiplier = 0.28
	lamp_slit.material_override = slit_mat
	lamp_slit.position = Vector3(0.0, 0.0, -0.069)
	lamp_housing.add_child(lamp_slit)

	var sign_back := MeshInstance3D.new()
	sign_back.name = "PhysicalBusStopSignBack"
	var back_mesh := BoxMesh.new()
	back_mesh.size = Vector3(0.56, 0.98, 0.028)
	sign_back.mesh = back_mesh
	var back_mat := StandardMaterial3D.new()
	back_mat.albedo_color = Color(0.055, 0.075, 0.09)
	back_mat.metallic = 0.45
	back_mat.roughness = 0.38
	sign_back.material_override = back_mat
	sign_back.position = Vector3(0.0, 1.02, 0.0)
	_beacon_shaft.add_child(sign_back)
	var sign_mat := StandardMaterial3D.new()
	if ResourceLoader.exists("res://assets/textures/world/bus_stop_sign.png"):
		sign_mat.albedo_texture = load("res://assets/textures/world/bus_stop_sign.png") as Texture2D
	sign_mat.roughness = 0.42
	sign_mat.metallic = 0.08
	sign_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	# Real enamel signs are legible from both approach directions.  Mirrored
	# textured faces eliminate the unexplained black rectangle visible in the
	# pickup evidence while preserving the physical steel backing plate edge.
	for face_side: float in [-1.0, 1.0]:
		var sign_face := MeshInstance3D.new()
		sign_face.name = "TrilingualBusStopSignFace"
		var face_mesh := QuadMesh.new()
		face_mesh.size = Vector2(0.52, 0.94)
		sign_face.mesh = face_mesh
		sign_face.material_override = sign_mat
		sign_face.position = Vector3(0.0, 0.0, face_side * 0.016)
		if face_side > 0.0:
			sign_face.rotation.y = PI
		sign_back.add_child(sign_face)

	# Legacy arrow node retained only for interface/scene compatibility; it is
	# deliberately hidden so the evidence uses a physical stop rather than a
	# floating game-like marker.
	_beacon_arrow = MeshInstance3D.new()
	_beacon_arrow.name = "BusBayArrowLegacyHidden"
	var prism := PrismMesh.new()
	prism.size = Vector3(0.28, 0.18, 0.28)
	_beacon_arrow.mesh = prism
	_beacon_arrow.visible = false
	add_child(_beacon_arrow)


func _build_waiting_group() -> void:
	_waiting_group = Node3D.new()
	_waiting_group.name = "WaitingPassengers"
	add_child(_waiting_group)


func _tune_scanned_pedestrian_materials(instance: Node3D) -> void:
	# Mint scanned people use photographic albedo.  Round-6 conversion already
	# removes the old baked emissive bounce, while the retired round-5 per-outfit
	# multipliers double-darkened those corrected textures.  Runtime treatment is
	# therefore limited to rough dielectric cloth/skin response; albedo texture
	# detail is left untouched.
	if instance == null:
		return
	var stack: Array[Node] = [instance]
	while not stack.is_empty():
		var node: Node = stack.pop_back()
		if node is MeshInstance3D:
			var mesh_inst: MeshInstance3D = node as MeshInstance3D
			if mesh_inst.mesh != null:
				for surface_idx: int in range(mesh_inst.mesh.get_surface_count()):
					var mat: Material = mesh_inst.get_active_material(surface_idx)
					if mat is StandardMaterial3D:
						var smat: StandardMaterial3D = mat as StandardMaterial3D
						smat.metallic = 0.0
						smat.roughness = maxf(smat.roughness, 0.86)
						smat.specular_mode = BaseMaterial3D.SPECULAR_DISABLED
						if smat.emission_texture != null and smat.emission_texture == smat.albedo_texture:
							smat.emission_enabled = false
		for child: Node in node.get_children():
			stack.append(child)


func _make_passenger_figure(seed_val: int, prefer_animated: bool = false, queue_index: int = -1) -> Node3D:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_val
	var root := Node3D.new()
	root.name = "Passenger"

	# Use the rigged tevy CC0 casual walker sparingly for the closest/moving
	# figures.  It carries real idle/walk clips, so even the short boarding and
	# alighting walks read as people rather than sliding statues.  Static Mint
	# pedestrians remain cheaper and provide crowd variety.
	var animated_paths: Array[String] = [
		"res://assets/models/passengers/casual_walker_animated.glb",
		"res://assets/models/passengers/casual_walker_animated_warm.glb",
		"res://assets/models/passengers/casual_walker_animated_cool.glb",
		"res://assets/models/passengers/casual_walker_animated_deep.glb",
	]
	var clothing_paths: Array[String] = [
		"res://assets/textures/passengers/casual_walker_clothes_ochre.png",
		"res://assets/textures/passengers/casual_walker_clothes_teal.png",
		"res://assets/textures/passengers/casual_walker_clothes_cream.png",
		"res://assets/textures/passengers/casual_walker_clothes_maroon.png",
	]
	if prefer_animated:
		var animated_path: String = animated_paths[absi(seed_val) % animated_paths.size()]
		if ResourceLoader.exists(animated_path):
			var anim_packed: PackedScene = load(animated_path) as PackedScene
			if anim_packed != null:
				var walker: Node3D = anim_packed.instantiate() as Node3D
				if walker != null:
					walker.name = "AnimatedPassengerModel"
					# tevy/Mint people face +Z; passenger roots use project forward -Z.
					walker.rotation.y = PI
					# The converted GLB retains a 0.9m intermediate `skeleton` node offset
					# even though its skinned mesh bind pose already occupies the 0..1.8m
					# body volume.  Godot applies that node transform to the animated skin,
					# so unmodified walkers levitate nearly a metre above every pavement.
					# Re-register the conversion at runtime: skeleton/bone pose verification
					# puts toe bones back at ground level while all walk/idle clips remain intact.
					var rig_offset_node: Node3D = walker.get_node_or_null("skeleton") as Node3D
					if rig_offset_node != null:
						rig_offset_node.position.y = 0.0
					root.add_child(walker)
					root.set_meta("animated_passenger", true)
					# The rigged walker variants share one base silhouette.  Add restrained
					# carry items/headwear and a random animation phase so simultaneous
					# boarding/alighting pedestrians no longer read as synchronized hoodie
					# clones while the underlying skeleton, scale and walk clips are kept.
					root.set_meta("anim_phase", rng.randf())
					var clothing_path: String = clothing_paths[absi(seed_val) % clothing_paths.size()]
					if ResourceLoader.exists(clothing_path):
						var clothing_tex: Texture2D = load(clothing_path) as Texture2D
						if clothing_tex != null:
							_apply_passenger_clothing_variant(walker, clothing_tex)
					_add_animated_passenger_variation(root, rng)
					_play_passenger_clip(root, "idle")
					root.scale = Vector3.ONE * rng.randf_range(0.91, 1.06)
					_add_passenger_contact_card(root)
					return root

	# Prefer the realistic CC0 scanned South Asian pedestrians generated by
	# tools/build_mint_vehicles.py.  Round 5 supplies genuinely different ages,
	# clothing silhouettes and body types rather than a male/female pair of clones.
	# The primitive capsule figure below remains only as a defensive fallback.
	var static_paths: Array[String] = [
		"res://assets/models/passengers/waiting_young_woman.glb",
		"res://assets/models/passengers/waiting_pedestrian_man.glb",
		"res://assets/models/passengers/waiting_woman_saree.glb",
		"res://assets/models/passengers/waiting_old_man_dhoti.glb",
		"res://assets/models/passengers/waiting_pedestrian_woman.glb",
		"res://assets/models/passengers/waiting_old_woman_sari.glb",
		"res://assets/models/passengers/waiting_young_woman.glb",
		"res://assets/models/passengers/waiting_pedestrian_man.glb",
	]
	var ped_path: String = static_paths[absi(seed_val + int(rng.randi())) % static_paths.size()]
	if queue_index >= 0:
		# Foreground queue slots deliberately favour the darker/coloured scanned
		# garments.  Pale white dhoti/sari variants remain in the wider random pool,
		# but no longer dominate the closest pickup evidence as featureless cloth.
		var foreground_paths: Array[String] = [
			"res://assets/models/passengers/waiting_pedestrian_woman.glb",
			"res://assets/models/passengers/waiting_pedestrian_man.glb",
			"res://assets/models/passengers/waiting_woman_saree.glb",
			"res://assets/models/passengers/waiting_young_woman.glb",
			"res://assets/models/passengers/waiting_pedestrian_woman.glb",
		]
		ped_path = foreground_paths[queue_index % foreground_paths.size()]
	if ResourceLoader.exists(ped_path):
		var packed: PackedScene = load(ped_path) as PackedScene
		if packed != null:
			var realistic: Node3D = packed.instantiate() as Node3D
			if realistic != null:
				_tune_scanned_pedestrian_materials(realistic)
				realistic.name = "RealisticPassengerModel"
				# Mint people face +Z; the walking logic drives roots with the
				# project-wide -Z forward convention.
				realistic.rotation.y = PI
				root.add_child(realistic)
				root.scale = Vector3.ONE * rng.randf_range(0.94, 1.04)
				_add_passenger_contact_card(root)
				return root

	# Original low-poly Sri Lankan waiting passenger fallback: head, torso, arms, legs.

	var skin := StandardMaterial3D.new()
	skin.albedo_color = Color(0.42, 0.28, 0.18) * rng.randf_range(0.85, 1.2)
	skin.roughness = 0.75

	var shirt_colors: Array[Color] = [
		Color(0.85, 0.20, 0.15), Color(0.10, 0.45, 0.80), Color(0.95, 0.75, 0.10),
		Color(0.20, 0.65, 0.30), Color(0.90, 0.90, 0.88), Color(0.55, 0.20, 0.60),
		Color(0.95, 0.45, 0.10),
	]
	var shirt := StandardMaterial3D.new()
	shirt.albedo_color = shirt_colors[rng.randi() % shirt_colors.size()]
	shirt.roughness = 0.8
	var wrap := StandardMaterial3D.new()
	wrap.albedo_color = shirt_colors[rng.randi() % shirt_colors.size()] * 0.7
	wrap.roughness = 0.85

	# Torso (capsule-ish box)
	var torso := MeshInstance3D.new()
	torso.name = "Torso"
	var tm := CapsuleMesh.new()
	tm.radius = 0.16
	tm.height = 0.62
	torso.mesh = tm
	torso.material_override = shirt
	torso.position = Vector3(0.0, 1.05, 0.0)
	root.add_child(torso)

	# Head
	var head := MeshInstance3D.new()
	head.name = "Head"
	var hm := SphereMesh.new()
	hm.radius = 0.115
	hm.height = 0.23
	head.mesh = hm
	head.material_override = skin
	head.position = Vector3(0.0, 1.52, 0.0)
	root.add_child(head)

	# Arms
	for side: float in [-1.0, 1.0]:
		var arm := MeshInstance3D.new()
		arm.name = "Arm_L" if side < 0.0 else "Arm_R"
		var am := CapsuleMesh.new()
		am.radius = 0.05
		am.height = 0.5
		arm.mesh = am
		arm.material_override = shirt
		arm.position = Vector3(side * 0.23, 1.05, 0.0)
		arm.rotation.z = side * 0.12
		root.add_child(arm)

	# Legs / sarong wrap
	var legs := MeshInstance3D.new()
	legs.name = "Legs"
	var lm := CylinderMesh.new()
	lm.top_radius = 0.13
	lm.bottom_radius = 0.16
	lm.height = 0.78
	legs.mesh = lm
	legs.material_override = wrap
	legs.position = Vector3(0.0, 0.42, 0.0)
	root.add_child(legs)

	var scale_v: float = rng.randf_range(0.92, 1.06)
	root.scale = Vector3.ONE * scale_v
	_add_passenger_contact_card(root)
	return root


func _add_passenger_contact_card(root: Node3D) -> void:
	# Round-7 foot-contact occlusion.  The tiny alpha card is procedural local
	# ambient occlusion rather than a painted directional shadow, and it keeps
	# scanned pedestrians grounded on the bright concrete/asphalt in GL mode.
	if root == null or root.get_node_or_null("PassengerContactShadow") != null:
		return
	var path := "res://assets/models/environment/pedestrian_foot_contact_round14.glb"
	if not ResourceLoader.exists(path):
		path = "res://assets/models/environment/pedestrian_pressure_contact_card_round12.glb"
	if not ResourceLoader.exists(path):
		path = "res://assets/models/environment/pedestrian_contact_shadow_card_round10.glb"
	if not ResourceLoader.exists(path):
		path = "res://assets/models/environment/pedestrian_contact_shadow_card_round8.glb"
	if not ResourceLoader.exists(path):
		path = "res://assets/models/environment/pedestrian_contact_shadow_card_round7.glb"
	if not ResourceLoader.exists(path):
		return
	var packed: PackedScene = load(path) as PackedScene
	if packed == null:
		return
	var card: Node3D = packed.instantiate() as Node3D
	if card != null:
		card.name = "PassengerContactShadow"
		card.position.y = 0.014
		root.add_child(card)


func _apply_passenger_clothing_variant(node: Node, clothing_tex: Texture2D) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		var base_material: Material = mi.material_override
		if base_material == null and mi.mesh != null and mi.mesh.get_surface_count() > 0:
			base_material = mi.mesh.surface_get_material(0)
		if base_material is StandardMaterial3D:
			var unique_material := (base_material as StandardMaterial3D).duplicate() as StandardMaterial3D
			unique_material.albedo_texture = clothing_tex
			# The warm/cool/deep GLB factors were useful before the garment-specific
			# recolors existed, but they would now multiply and muddy the clothing
			# texture.  Normal, roughness, skeleton and all embedded texture detail
			# are otherwise preserved.
			unique_material.albedo_color = Color.WHITE
			mi.material_override = unique_material
	for child: Node in node.get_children():
		_apply_passenger_clothing_variant(child, clothing_tex)


func _add_animated_passenger_variation(root: Node3D, rng: RandomNumberGenerator) -> void:
	var variant: int = rng.randi() % 4
	if variant == 0:
		return
	var cloth := StandardMaterial3D.new()
	cloth.roughness = 0.78
	var leather := StandardMaterial3D.new()
	leather.albedo_color = Color(0.20, 0.105, 0.045)
	leather.roughness = 0.62
	if variant == 1:
		# Compact leather shoulder satchel, common for office commuters at Fort.
		var bag := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(0.19, 0.27, 0.095)
		bag.mesh = bm
		bag.material_override = leather
		bag.position = Vector3(0.31, 0.82, 0.02)
		bag.rotation.z = -0.08
		root.add_child(bag)
		var strap := MeshInstance3D.new()
		var sm := BoxMesh.new()
		sm.size = Vector3(0.026, 0.47, 0.024)
		strap.mesh = sm
		strap.material_override = leather
		strap.position = Vector3(0.23, 1.13, 0.025)
		strap.rotation.z = -0.42
		root.add_child(strap)
	elif variant == 2:
		# Soft market/shopping bag in a saturated Sri Lankan fabric colour.
		cloth.albedo_color = [Color(0.72, 0.12, 0.10), Color(0.06, 0.34, 0.42), Color(0.83, 0.48, 0.08)][rng.randi() % 3]
		var shop := MeshInstance3D.new()
		var cm := BoxMesh.new()
		cm.size = Vector3(0.22, 0.30, 0.105)
		shop.mesh = cm
		shop.material_override = cloth
		shop.position = Vector3(-0.31, 0.64, 0.04)
		shop.rotation.z = 0.07
		root.add_child(shop)
		var handle := MeshInstance3D.new()
		var hm2 := BoxMesh.new()
		hm2.size = Vector3(0.12, 0.026, 0.025)
		handle.mesh = hm2
		handle.material_override = leather
		handle.position = Vector3(-0.31, 0.82, 0.04)
		root.add_child(handle)
	else:
		# Low-profile cloth cap/head covering.  It deliberately remains small so it
		# reads as apparel rather than a primitive replacement for the rigged head.
		cloth.albedo_color = [Color(0.82, 0.78, 0.66), Color(0.12, 0.20, 0.28), Color(0.54, 0.08, 0.08)][rng.randi() % 3]
		var cap := MeshInstance3D.new()
		var capm := CylinderMesh.new()
		capm.top_radius = 0.105
		capm.bottom_radius = 0.118
		capm.height = 0.052
		cap.mesh = capm
		cap.material_override = cloth
		cap.position = Vector3(0.0, 1.755, 0.0)
		root.add_child(cap)
		var brim := MeshInstance3D.new()
		var brim_mesh := BoxMesh.new()
		brim_mesh.size = Vector3(0.16, 0.018, 0.075)
		brim.mesh = brim_mesh
		brim.material_override = cloth
		brim.position = Vector3(0.0, 1.745, -0.105)
		root.add_child(brim)


func _find_passenger_animation_player(node: Node) -> AnimationPlayer:
	if node is AnimationPlayer:
		return node as AnimationPlayer
	for child: Node in node.get_children():
		var found: AnimationPlayer = _find_passenger_animation_player(child)
		if found != null:
			return found
	return null


func _play_passenger_clip(fig: Node3D, clip: String) -> void:
	if fig == null or not is_instance_valid(fig) or not bool(fig.get_meta("animated_passenger", false)):
		return
	var ap: AnimationPlayer = _find_passenger_animation_player(fig)
	if ap == null or not ap.has_animation(clip):
		return
	var anim: Animation = ap.get_animation(clip)
	if anim != null:
		anim.loop_mode = Animation.LOOP_LINEAR
	if ap.current_animation != clip or not ap.is_playing():
		ap.play(clip)
		# Offset duplicate walkers deterministically in their clips.  Without this,
		# two simultaneous boarding passengers cycle legs/arms in lockstep even
		# when their materials differ.
		if anim != null and anim.length > 0.01:
			var phase: float = float(fig.get_meta("anim_phase", 0.0))
			ap.seek(fposmod(phase * anim.length, anim.length), true)


func _on_route_started(_rid: String) -> void:
	passengers_onboard = 0
	boarding = false
	can_board = false
	_tuktuk_hire_active = false
	_tuktuk_meter_fare_lkr = 0
	_stop_processed_cooldown = 0.0
	_refresh_stop_scene()


func _refresh_stop_scene() -> void:
	if route_manager == null:
		return
	var stop: Dictionary = route_manager.get_current_stop()
	if stop.is_empty():
		_beacon_ring.visible = false
		_beacon_shaft.visible = false
		_beacon_arrow.visible = false
		for fig: Node3D in _passenger_figures:
			if is_instance_valid(fig):
				fig.queue_free()
		_passenger_figures.clear()
		for vendor: Node3D in _vendor_figures:
			if is_instance_valid(vendor):
				vendor.queue_free()
		_vendor_figures.clear()
		return

	# Position beacon around the stop trigger zone
	var trigger: Vector3 = stop.get("trigger_pos", Vector3.ZERO) as Vector3
	_beacon_ring.visible = true
	_beacon_shaft.visible = true
	_beacon_arrow.visible = false
	var stop_fwd: Vector3 = stop.get("forward", Vector3.FORWARD) as Vector3
	stop_fwd.y = 0.0
	if stop_fwd.length_squared() < 0.001:
		stop_fwd = Vector3.FORWARD
	stop_fwd = stop_fwd.normalized()
	_beacon_ring.position = trigger + Vector3(0.0, 0.045, 0.0)
	_beacon_ring.rotation.y = atan2(stop_fwd.x, stop_fwd.z)
	var lateral: Vector3 = Vector3(stop_fwd.z, 0.0, -stop_fwd.x)
	_beacon_shaft.position = trigger + lateral * 1.70 - stop_fwd * 3.68 + Vector3(0.0, 0.62, 0.0)
	_beacon_shaft.rotation.y = atan2(stop_fwd.x, stop_fwd.z)
	_beacon_arrow.position = trigger + Vector3(0.0, 3.65, 0.0)
	_last_stop_id = str(stop.get("id", ""))

	# Cluster waiting passengers at the shelter position
	for fig: Node3D in _passenger_figures:
		if is_instance_valid(fig):
			fig.queue_free()
	_passenger_figures.clear()
	for old_vendor: Node3D in _vendor_figures:
		if is_instance_valid(old_vendor):
			old_vendor.queue_free()
	_vendor_figures.clear()

	var shelter: Vector3 = stop.get("shelter_pos", trigger) as Vector3
	var fwd: Vector3 = stop.get("forward", Vector3.FORWARD) as Vector3
	var count: int = 3 + (abs(hash(_last_stop_id)) % 3)
	if str(stop.get("job_phase", "")) == "dropoff":
		count = 0
	for i: int in range(count):
		# The rigged round-3 walker variants are the visible default.  Warm/cool/deep
		# material variants prevent the cloned-hoodie crowd problem while the same
		# preserved skeleton supplies correct idle/walk contact and arm motion.
		# Keep the first three queue positions rigged/animated: those are the
		# figures actually selected for foreground boarding, so they must walk with
		# correct leg/arm contact rather than glide as rigid scans.  Static Mint
		# bodies remain mid/background diversity where their lack of articulation
		# is not exposed at close range.
		var fig: Node3D = _make_passenger_figure(hash(_last_stop_id) + i * 77, i < 3, i)
		var spread: Vector3 = fwd * (float(i) * 0.9 - 1.0) + Vector3(0, 0, (float(i % 2) - 0.5) * 0.5)
		fig.position = shelter + spread + Vector3(0.0, 0.0, 0.0)
		fig.rotation.y = atan2(-fwd.x, -fwd.z) + PI + randf_range(-0.4, 0.4)
		_waiting_group.add_child(fig)
		_passenger_figures.append(fig)

	# Static scanned vendors/background passengers enrich the stop without entering
	# the boarding queue.  The tea seller belongs beside the physical stall/sign at
	# Colombo Fort; other major stops receive one restrained bystander variant.  All
	# are real scene characters lit/grounded like the queue rather than billboard UI.
	var vendor_path: String = ""
	if _last_stop_id == "stop_fort" and ResourceLoader.exists("res://assets/models/passengers/waiting_tea_seller.glb"):
		vendor_path = "res://assets/models/passengers/waiting_tea_seller.glb"
	elif _last_stop_id in ["stop_pettah", "stop_ja_ela"] and ResourceLoader.exists("res://assets/models/passengers/waiting_old_man_dhoti.glb"):
		vendor_path = "res://assets/models/passengers/waiting_old_man_dhoti.glb"
	if vendor_path != "" and str(stop.get("job_phase", "")) != "dropoff":
		var vendor_packed: PackedScene = load(vendor_path) as PackedScene
		if vendor_packed != null:
			var vendor: Node3D = vendor_packed.instantiate() as Node3D
			if vendor != null:
				_tune_scanned_pedestrian_materials(vendor)
				var right_vec: Vector3 = (stop.get("right", Vector3.RIGHT) as Vector3).normalized()
				# Outward from the left-side bay is negative road-right.  Keep the vendor
				# behind the stall/shelter line and slightly down the frontage: close enough
				# to read as a working tea seller, but never the huge perpendicular foreground
				# mannequin that dominated earlier pickup evidence.
				vendor.position = shelter - right_vec * 2.62 + fwd * 4.25
				vendor.rotation.y = atan2(right_vec.x, right_vec.z) + 0.28
				vendor.scale = Vector3.ONE * 0.94
				_add_passenger_contact_card(vendor)
				_waiting_group.add_child(vendor)
				_vendor_figures.append(vendor)


func _process(delta: float) -> void:
	_pulse_time += delta
	_animate_beacon(delta)
	_animate_passengers(delta)

	if route_manager == null or player == null or not is_instance_valid(player):
		return

	_stop_processed_cooldown = maxf(0.0, _stop_processed_cooldown - delta)

	var stop: Dictionary = route_manager.get_current_stop()
	if stop.is_empty():
		can_board = false
		prompt = ""
		return

	var trigger: Vector3 = stop.get("trigger_pos", Vector3.ZERO) as Vector3
	var dist: float = player.global_position.distance_to(trigger)
	var is_bus: bool = bool(player.spec.get("has_doors", false))
	var in_zone: bool = dist < TRIGGER_RADIUS
	var slow: bool = player.speed_kmh < 4.5
	if in_zone:
		route_manager.mark_stop_reached(str(stop.get("id", "")))

	# Hold the stop-completion/hire-completion prompt so the boarding prompt
	# logic below cannot overwrite it while the player is still in the bay.
	if _stop_complete_hold > 0.0:
		_stop_complete_hold -= delta
		if not boarding:
			return

	if boarding:
		_board_timer -= delta
		_update_boarding_animation(delta)
		if _board_timer <= 0.0:
			_finish_boarding()
			# Return immediately: _finish_boarding() has already set the
			# 'STOP COMPLETE — PROCEED TO NEXT STOP' prompt; never overwrite it.
		else:
			if not _alighting_passengers.is_empty():
				prompt = "PASSENGERS ALIGHTING..."
			else:
				prompt = "BOARDING PASSENGERS..."
		return

	if is_bus:
		if in_zone and slow and not player.doors_open:
			prompt = "PULL INTO STOP & PRESS [O] TO BOARD PASSENGERS"
		elif in_zone and slow and player.doors_open:
			prompt = "BOARDING PASSENGERS..."
		elif in_zone and not slow:
			prompt = "SLOW DOWN BELOW 5 KM/H TO BOARD"
		else:
			prompt = ""
	else:
		# Tuk-tuk point-to-point meter hire: no doors required. Pickup and
		# dropoff are distinct job phases rather than ordinary bus stops.
		if in_zone and slow:
			if str(stop.get("job_phase", "")) == "dropoff":
				prompt = "TUK-TUK DROPOFF: STOP TO COMPLETE METERED HIRE"
			else:
				prompt = "TUK-TUK FARE: STOP TO PICK UP PASSENGER"
		elif in_zone:
			prompt = "TUK-TUK HIRE: SLOW BELOW 5 KM/H"
		else:
			prompt = ""

	can_board = in_zone and slow and (player.doors_open or not is_bus) and _stop_processed_cooldown <= 0.0
	if can_board:
		_start_boarding(stop, is_bus)


func _animate_beacon(_delta: float) -> void:
	if _beacon_ring == null or not _beacon_ring.visible:
		return
	# The bay is intentionally static street paint: passengers, the shelter,
	# open doors and HUD state communicate the interaction rather than a pulsing
	# or color-changing game marker.


func _animate_passengers(_delta: float) -> void:
	# Gentle idle sway on waiting figures
	for i: int in range(_passenger_figures.size()):
		var fig: Node3D = _passenger_figures[i]
		if is_instance_valid(fig) and fig not in _boarding_passengers:
			if bool(fig.get_meta("animated_passenger", false)):
				_play_passenger_clip(fig, "idle")
			else:
				fig.rotation.z = sin(_pulse_time * 1.7 + float(i) * 1.3) * 0.03


func _start_boarding(stop: Dictionary, is_bus: bool) -> void:
	boarding = true
	_boarding_passengers.clear()

	var is_tuktuk_job: bool = route_manager != null and route_manager.route_id == "tuktuk_local" and not is_bus
	if is_tuktuk_job:
		_board_timer = 1.15 if str(stop.get("job_phase", "")) == "pickup" else 0.85
		_pending_alighted = 0
		_pending_boarded = 0
		if str(stop.get("job_phase", "")) == "pickup" and not _passenger_figures.is_empty():
			_pending_boarded = 1
			_boarding_passengers.append(_passenger_figures[0])
		return

	_board_timer = BOARD_TIME
	var alight_count: int = 0
	if passengers_onboard > 0:
		# Passengers visibly alight at every stop before new ones board.
		alight_count = mini(passengers_onboard, 1 + abs(hash(_last_stop_id + "a")) % 3)
	_pending_alighted = alight_count
	_pending_boarded = mini(_passenger_figures.size(), passenger_capacity - passengers_onboard + alight_count)

	# Visible alighting FIRST: passenger figures step out of the front door and
	# walk toward the shelter/roadside before any waiting figure boards.
	_alighting_passengers.clear()
	_alighting_targets.clear()
	if alight_count > 0 and player != null and is_instance_valid(player):
		var door_pos: Vector3 = player.global_position + player.global_transform.basis.x * -1.3 - player.global_transform.basis.z * 2.2
		var shelter: Vector3 = stop.get("shelter_pos", player.global_position) as Vector3
		# VehicleBody3D origins sit at suspension/chassis height rather than at the
		# road surface.  Alighting passengers therefore use only the horizontal door
		# position and the stop/shelter ground height; copying door_pos.y wholesale
		# made walkers glide waist-high through the air toward the pavement.
		var grounded_door_pos: Vector3 = door_pos
		grounded_door_pos.y = shelter.y
		var door_outward: Vector3 = -player.global_transform.basis.x
		door_outward.y = 0.0
		if door_outward.length_squared() < 0.001:
			door_outward = Vector3.RIGHT
		door_outward = door_outward.normalized()
		var bus_backward: Vector3 = player.global_transform.basis.z
		bus_backward.y = 0.0
		if bus_backward.length_squared() < 0.001:
			bus_backward = Vector3.BACK
		bus_backward = bus_backward.normalized()
		for k: int in range(alight_count):
			var fig: Node3D = _make_passenger_figure(hash(_last_stop_id) * 3 + k * 131 + 17, true)
			# Stagger simultaneous walkers into a short outward/rearward stream so
			# they read as successive passengers leaving the stepwell instead of a
			# cluster of overlapping bodies spawned at one point.
			fig.position = grounded_door_pos + door_outward * (0.16 * float(k)) + bus_backward * (0.42 * float(k))
			_waiting_group.add_child(fig)
			_alighting_passengers.append(fig)
			var spread: Vector3 = Vector3(randf_range(-1.2, 1.2), 0.0, randf_range(-1.2, 1.2))
			_alighting_targets.append(shelter + spread + Vector3(0.0, 0.0, 0.0))

	# Mark waiting figures for boarding walk animation
	for i: int in range(mini(_pending_boarded, _passenger_figures.size())):
		_boarding_passengers.append(_passenger_figures[i])


func _update_boarding_animation(delta: float) -> void:
	# Walking passengers toward the bus front door, shrinking/fading in
	if player == null or not is_instance_valid(player):
		return
	var door_pos: Vector3 = player.global_position + player.global_transform.basis.x * -1.3 - player.global_transform.basis.z * 2.2
	if not bool(player.spec.get("has_doors", false)):
		# Bajaj rear bench entry: passenger steps into the open rear seat.
		door_pos = player.global_position + player.global_transform.basis.z * 0.62 + Vector3(0.0, 0.35, 0.0)
	# Alighting passengers walk OUT of the bus toward the shelter first.
	var alight_done: bool = true
	for ai: int in range(_alighting_passengers.size()):
		var afig: Node3D = _alighting_passengers[ai]
		if not is_instance_valid(afig):
			continue
		var target: Vector3 = _alighting_targets[ai]
		var to_t: Vector3 = target - afig.global_position
		to_t.y = 0.0
		if to_t.length() > 0.35:
			alight_done = false
			afig.global_position += to_t.normalized() * 1.9 * delta
			afig.rotation.y = atan2(-to_t.x, -to_t.z)
			_play_passenger_clip(afig, "walk")
		else:
			# Arrived at the roadside: remove the alighted figure from the scene.
			afig.queue_free()
			_alighting_passengers.remove_at(ai)
			_alighting_targets.remove_at(ai)
			break

	# Waiting figures only begin walking to the door once the alighting flow
	# has visibly cleared the doorway (first phase of the stop dwell time).
	if not alight_done or not _alighting_passengers.is_empty():
		if _board_timer > BOARD_TIME * 0.55:
			return
	for fig: Node3D in _boarding_passengers:
		if not is_instance_valid(fig):
			continue
		var to_door: Vector3 = door_pos - fig.global_position
		to_door.y = 0.0
		if to_door.length() > 0.4:
			fig.global_position += to_door.normalized() * 2.2 * delta
			fig.rotation.y = atan2(-to_door.x, -to_door.z)
			_play_passenger_clip(fig, "walk")
		var t: float = 1.0 - clampf(_board_timer / BOARD_TIME, 0.0, 1.0)
		fig.scale = Vector3.ONE * clampf(1.0 - t * 0.55, 0.4, 1.0)


func _finish_boarding() -> void:
	boarding = false
	_stop_processed_cooldown = 6.0

	if route_manager != null and route_manager.route_id == "tuktuk_local" and not bool(player.spec.get("has_doors", false)):
		_finish_tuktuk_job()
		return

	# Remove boarded figures
	for fig: Node3D in _boarding_passengers:
		if is_instance_valid(fig):
			fig.queue_free()
			_passenger_figures.erase(fig)
	_boarding_passengers.clear()

	# Remove any remaining alighting figures still walking out
	for afig: Node3D in _alighting_passengers:
		if is_instance_valid(afig):
			afig.queue_free()
	_alighting_passengers.clear()
	_alighting_targets.clear()

	var boarded: int = _pending_boarded
	var alighted: int = _pending_alighted
	passengers_onboard = clampi(passengers_onboard - alighted + boarded, 0, passenger_capacity)
	GameState.total_passengers_carried += boarded

	# LKR fare calculation from route/stop metadata
	var stop: Dictionary = route_manager.get_current_stop()
	var fare_each: int = int(stop.get("fare_lkr", 50))
	# Fares are only ever charged for passengers who actually boarded: a
	# zero-boarding stop (e.g. pure alighting or an empty bay) earns nothing.
	var fare_total: int = fare_each * boarded
	if fare_total > 0:
		GameState.add_money(fare_total)
		route_manager.income_lkr += fare_total

	if AudioManager != null:
		AudioManager.play_bell()

	route_manager.passengers_processed.emit(str(stop.get("id", "")), boarded, alighted, fare_total)
	route_manager.advance_stop()
	prompt = "STOP COMPLETE — PROCEED TO NEXT STOP"
	_stop_complete_hold = 3.2
	_refresh_stop_scene()


func _finish_tuktuk_job() -> void:
	# Pickup phase: passenger visibly enters rear seat, meter starts, no money yet.
	var stop: Dictionary = route_manager.get_current_stop()
	var phase: String = str(stop.get("job_phase", "pickup"))

	for fig: Node3D in _boarding_passengers:
		if is_instance_valid(fig):
			fig.queue_free()
			_passenger_figures.erase(fig)
	_boarding_passengers.clear()

	if phase == "pickup":
		passengers_onboard = 1
		_tuktuk_hire_active = true
		_tuktuk_pickup_trip_km = player.trip_distance_km
		_tuktuk_planned_distance_m = float(stop.get("trip_distance_m", 300.0))
		_tuktuk_meter_fare_lkr = 100
		route_manager.passengers_processed.emit(str(stop.get("id", "")), 1, 0, 0)
		route_manager.advance_stop()
		prompt = "PASSENGER ABOARD — FOLLOW METER TO DROPOFF"
		_stop_complete_hold = 3.2
		_refresh_stop_scene()
		return

	# Dropoff phase: calculate meter from driven trip distance and credit once.
	var driven_m: float = maxf(0.0, (player.trip_distance_km - _tuktuk_pickup_trip_km) * 1000.0)
	if driven_m < 30.0:
		driven_m = float(stop.get("trip_distance_m", _tuktuk_planned_distance_m))
	var fare_total: int = RouteManager.calculate_tuktuk_fare(driven_m)
	_tuktuk_meter_fare_lkr = fare_total
	_tuktuk_hire_active = false
	passengers_onboard = 0
	GameState.total_passengers_carried += 1
	GameState.add_money(fare_total)
	route_manager.income_lkr += fare_total
	if AudioManager != null:
		AudioManager.play_door() # soft confirmation rather than a bus bell
	route_manager.passengers_processed.emit(str(stop.get("id", "")), 0, 1, fare_total)
	route_manager.advance_stop()
	prompt = "HIRE COMPLETE — METER Rs. %d" % fare_total
	_stop_complete_hold = 3.2
	_refresh_stop_scene()


func set_player(player_vehicle: VehicleController) -> void:
	player = player_vehicle
	if player != null and is_instance_valid(player):
		passenger_capacity = 2 if not bool(player.spec.get("has_doors", true)) else 54


func get_route_status() -> Dictionary:
	if route_manager == null:
		return {}
	var stop: Dictionary = route_manager.get_current_stop()
	var dist: float = -1.0
	if player != null and is_instance_valid(player) and not stop.is_empty():
		dist = player.global_position.distance_to(stop.get("trigger_pos", Vector3.ZERO) as Vector3)
	return {
		"route_id": route_manager.route_id,
		"route_number": route_manager.get_route_number(),
		"origin_destination": route_manager.get_origin_destination(),
		"origin": route_manager.get_origin_destination().split(" - ")[0] if not route_manager.get_origin_destination().is_empty() else "",
		"destination": route_manager.get_origin_destination().split(" - ")[-1] if not route_manager.get_origin_destination().is_empty() else "",
		"next_stop_id": str(stop.get("id", "")),
		"next_stop_name": str(stop.get("name", "—")),
		"distance_m": dist,
		"passengers_onboard": passengers_onboard,
		"passenger_capacity": passenger_capacity,
		"income_lkr": route_manager.income_lkr,
		"wallet_lkr": GameState.money_lkr,
		"job_phase": str(stop.get("job_phase", "")),
		"job_label": str(stop.get("job_label", "")),
		"meter_fare_lkr": get_current_meter_fare(),
		"hire_active": _tuktuk_hire_active,
		"can_board": can_board,
		"boarding": boarding,
		"prompt": prompt,
		"route_completed": route_manager.route_done,
	}


func get_current_meter_fare() -> int:
	if route_manager == null or route_manager.route_id != "tuktuk_local":
		return 0
	if not _tuktuk_hire_active or player == null or not is_instance_valid(player):
		return _tuktuk_meter_fare_lkr
	var stop: Dictionary = route_manager.get_current_stop()
	var driven_m: float = maxf(0.0, (player.trip_distance_km - _tuktuk_pickup_trip_km) * 1000.0)
	if driven_m < 30.0:
		var planned_m: float = float(stop.get("trip_distance_m", _tuktuk_planned_distance_m))
		var remaining_m: float = player.global_position.distance_to(stop.get("trigger_pos", player.global_position) as Vector3)
		driven_m = clampf(planned_m - remaining_m, 0.0, planned_m)
	return RouteManager.calculate_tuktuk_fare(driven_m)
