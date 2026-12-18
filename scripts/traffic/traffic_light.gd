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
	box.size = Vector3(0.42, 1.28, 0.30)
	housing.mesh = box
	var hmat := StandardMaterial3D.new()
	hmat.albedo_color = Color(0.08, 0.09, 0.10)
	hmat.roughness = 0.7
	housing.material_override = hmat
	housing.position = Vector3(2.45, 4.78, 0.0)
	add_child(housing)

	# Three lenses (red top, amber mid, green bottom) + visors
	var lens_defs: Array = [
		["red", Color(1.0, 0.10, 0.08), 5.18],
		["amber", Color(1.0, 0.62, 0.05), 4.78],
		["green", Color(0.10, 0.95, 0.30), 4.38],
	]
	for ld: Array in lens_defs:
		var lens := MeshInstance3D.new()
		lens.name = "Lens_%s" % str(ld[0])
		var lm := CylinderMesh.new()
		lm.top_radius = 0.115
		lm.bottom_radius = 0.115
		lm.height = 0.06
		lm.radial_segments = 12
		lens.mesh = lm
		var lmat := StandardMaterial3D.new()
		lmat.albedo_color = (ld[1] as Color) * 0.35
		lmat.emission_enabled = true
		lmat.emission = ld[1] as Color
		lmat.emission_energy_multiplier = 0.15
		lens.material_override = lmat
		lens.rotation.x = PI * 0.5
		lens.position = Vector3(2.45, float(ld[2]), 0.16)
		add_child(lens)
		match str(ld[0]):
			"red": _lens_red = lens
			"amber": _lens_amber = lens
			"green": _lens_green = lens

		# Visor hood above each lens
		var visor := MeshInstance3D.new()
		visor.name = "Visor_%s" % str(ld[0])
		var vm := BoxMesh.new()
		vm.size = Vector3(0.26, 0.05, 0.22)
		visor.mesh = vm
		visor.material_override = hmat
		visor.position = Vector3(2.45, float(ld[2]) + 0.10, 0.22)
		add_child(visor)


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
