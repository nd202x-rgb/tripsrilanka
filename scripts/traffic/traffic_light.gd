class_name TrafficLight
extends Node3D

## Animated 3D Sri Lankan traffic signal pole: steel post, signal head housing,
## red/amber/green emissive lenses with visors. Cycle: green 18s -> amber 3s -> red 14s.

signal state_changed(new_state: StringName)

const GREEN_TIME: float = 18.0
const AMBER_TIME: float = 3.0
const RED_TIME: float = 14.0

var state: StringName = &"GREEN"
var curve_offset: float = 0.0
var phase_offset: float = 0.0
var junction_id: String = ""
var road_pos: Vector3 = Vector3.ZERO
var road_forward: Vector3 = Vector3.FORWARD
var road_right: Vector3 = Vector3.RIGHT

var _timer: float = 0.0
var _lens_red: MeshInstance3D
var _lens_amber: MeshInstance3D
var _lens_green: MeshInstance3D


static func create_light(info: Dictionary, phase: float) -> TrafficLight:
	var tl := TrafficLight.new()
	tl.junction_id = str(info.get("id", "tl"))
	tl.curve_offset = float(info.get("curve_offset", 0.0))
	tl.phase_offset = phase
	tl.position = info.get("pole_pos", Vector3.ZERO)
	tl.road_pos = info.get("road_pos", tl.position) as Vector3
	tl.road_forward = (info.get("forward", Vector3.FORWARD) as Vector3).normalized()
	tl.road_right = (info.get("right", Vector3.RIGHT) as Vector3).normalized()
	var fwd: Vector3 = info.get("forward", Vector3.FORWARD)
	# Signal head faces oncoming northbound traffic (face along -forward)
	tl.rotation.y = atan2(-fwd.x, -fwd.z) + PI
	tl._build_geometry()
	tl._timer = phase
	tl._apply_state_visuals()
	return tl


func _build_geometry() -> void:
	var steel := StandardMaterial3D.new()
	steel.albedo_color = Color(0.18, 0.19, 0.22)
	steel.metallic = 0.85
	steel.roughness = 0.42

	# Vertical steel pole
	var pole := MeshInstance3D.new()
	pole.name = "SignalPole"
	var pole_mesh := CylinderMesh.new()
	pole_mesh.top_radius = 0.07
	pole_mesh.bottom_radius = 0.09
	pole_mesh.height = 5.6
	pole_mesh.radial_segments = 10
	pole.mesh = pole_mesh
	pole.material_override = steel
	pole.position = Vector3(0.0, 2.8, 0.0)
	add_child(pole)

	# Horizontal arm reaching over the road edge
	var arm := MeshInstance3D.new()
	arm.name = "SignalArm"
	var arm_mesh := CylinderMesh.new()
	arm_mesh.top_radius = 0.05
	arm_mesh.bottom_radius = 0.05
	arm_mesh.height = 2.6
	arm_mesh.radial_segments = 8
	arm.mesh = arm_mesh
	arm.material_override = steel
	arm.rotation.z = PI * 0.5
	arm.position = Vector3(1.25, 5.45, 0.0)
	add_child(arm)

	# Signal head housing hanging at arm end
	var housing := MeshInstance3D.new()
	housing.name = "SignalHousing"
	var box := BoxMesh.new()
	box.size = Vector3(0.56, 1.62, 0.34)
	housing.mesh = box
	var hmat := StandardMaterial3D.new()
	hmat.albedo_color = Color(0.08, 0.09, 0.10)
	hmat.roughness = 0.7
	housing.material_override = hmat
	housing.position = Vector3(2.45, 4.78, 0.0)
	add_child(housing)

	# High-visibility reflective yellow backing boards (authentic Sri Lankan
	# junction signal treatment) on BOTH faces — the head is dual-faced so
	# northbound and southbound drivers each see their own legible signal.
	var backing_mat := StandardMaterial3D.new()
	backing_mat.albedo_color = Color(0.95, 0.78, 0.08)
	backing_mat.roughness = 0.5
	for face_sign: float in [1.0, -1.0]:
		var backing := MeshInstance3D.new()
		backing.name = "SignalBackingBoard"
		var back_mesh := BoxMesh.new()
		back_mesh.size = Vector3(0.72, 1.86, 0.04)
		backing.mesh = back_mesh
		backing.material_override = backing_mat
		backing.position = Vector3(2.45, 4.78, 0.20 * face_sign)
		add_child(backing)

	# Three lenses (red top, amber mid, green bottom) + visors, mirrored on both
	# faces; twin lenses SHARE one material per colour so state changes light both.
	var lens_defs: Array = [
		["red", Color(1.0, 0.10, 0.08), 5.30],
		["amber", Color(1.0, 0.62, 0.05), 4.78],
		["green", Color(0.10, 0.95, 0.30), 4.26],
	]
	for ld: Array in lens_defs:
		var lmat := StandardMaterial3D.new()
		lmat.albedo_color = (ld[1] as Color) * 0.35
		lmat.emission_enabled = true
		lmat.emission = ld[1] as Color
		lmat.emission_energy_multiplier = 0.15
		var primary_lens: MeshInstance3D = null
		for face_sign: float in [1.0, -1.0]:
			var lens := MeshInstance3D.new()
			lens.name = "Lens_%s" % str(ld[0])
			var lm := CylinderMesh.new()
			lm.top_radius = 0.155
			lm.bottom_radius = 0.155
			lm.height = 0.06
			lm.radial_segments = 14
			lens.mesh = lm
			lens.material_override = lmat
			lens.rotation.x = PI * 0.5
			lens.position = Vector3(2.45, float(ld[2]), 0.25 * face_sign)
			add_child(lens)
			if primary_lens == null:
				primary_lens = lens

			# Visor hood above each lens
			var visor := MeshInstance3D.new()
			visor.name = "Visor_%s" % str(ld[0])
			var vm := BoxMesh.new()
			vm.size = Vector3(0.34, 0.05, 0.26)
			visor.mesh = vm
			visor.material_override = hmat
			visor.position = Vector3(2.45, float(ld[2]) + 0.13, 0.31 * face_sign)
			add_child(visor)
		match str(ld[0]):
			"red": _lens_red = primary_lens
			"amber": _lens_amber = primary_lens
			"green": _lens_green = primary_lens


func _process(delta: float) -> void:
	_timer += delta
	var cycle: float = GREEN_TIME + AMBER_TIME + RED_TIME
	var t: float = fmod(_timer, cycle)
	var new_state: StringName = &"GREEN"
	if t < GREEN_TIME:
		new_state = &"GREEN"
	elif t < GREEN_TIME + AMBER_TIME:
		new_state = &"AMBER"
	else:
		new_state = &"RED"
	if new_state != state:
		state = new_state
		_apply_state_visuals()
		state_changed.emit(state)


func _apply_state_visuals() -> void:
	_set_lens(_lens_red, state == &"RED")
	_set_lens(_lens_amber, state == &"AMBER")
	_set_lens(_lens_green, state == &"GREEN")


func _set_lens(lens: MeshInstance3D, active: bool) -> void:
	if lens == null:
		return
	var mat: Material = lens.material_override
	if mat is StandardMaterial3D:
		(mat as StandardMaterial3D).emission_energy_multiplier = 3.6 if active else 0.12


func get_state() -> StringName:
	return state


func is_stop_required() -> bool:
	return state == &"RED" or state == &"AMBER"


func get_stop_curve_offset(vehicle_direction_sign: int) -> float:
	# Stop line is before the junction in the vehicle's own direction of travel.
	return curve_offset - float(signi(vehicle_direction_sign)) * 8.0


func get_stop_pose(vehicle_direction_sign: int) -> Transform3D:
	# Directional approach pose on the correct Sri Lankan left-hand lane. +1 uses
	# the increasing-curve direction, -1 uses the opposite carriageway/stop line.
	var ds: int = signi(vehicle_direction_sign)
	if ds == 0:
		ds = 1
	var travel_fwd: Vector3 = road_forward * float(ds)
	var lane_lateral: float = -float(ds) * ColomboNegomboData.LANE_OFFSET
	var stop_pos: Vector3 = road_pos - travel_fwd * 8.0 + road_right * lane_lateral
	var stop_basis := Basis.looking_at(Vector3(travel_fwd.x, 0.0, travel_fwd.z).normalized(), Vector3.UP)
	return Transform3D(stop_basis, stop_pos)
