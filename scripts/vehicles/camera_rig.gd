class_name CameraRig
extends Node3D

## 6-Camera Rig for the Sri Lankan Driving Simulator.
## Press C to cycle cameras, or 1–6 to jump directly to any camera mode.

enum CamMode {
	DRIVER_COCKPIT = 0,
	CLOSE_DASH = 1,
	THIRD_PERSON_CHASE = 2,
	EXTERIOR_ORBIT = 3,
	PASSENGER_CABIN = 4,
	FREE_CAM = 5,
}

const MODE_NAMES: PackedStringArray = [
	"[1] Driver Cockpit (RHD)",
	"[2] Close Dash Cockpit",
	"[3] Third-Person Chase",
	"[4] Exterior Orbit",
	"[5] Passenger Cabin",
	"[6] Free Camera",
]

signal camera_mode_changed(mode_index: int, mode_name: String)

var target_vehicle: VehicleController
var camera: Camera3D
var current_mode: int = CamMode.THIRD_PERSON_CHASE

# Orbit parameters
var orbit_yaw: float = -0.58
var orbit_pitch: float = 0.22
var orbit_distance: float = 11.2
var auto_orbit_speed: float = 0.0
var _dragging_orbit: bool = false

# Free camera parameters
var free_pos: Vector3 = Vector3(0.0, 12.0, 20.0)
var free_yaw: float = 0.0
var free_pitch: float = -0.25

# Smooth chase state
var _chase_pos: Vector3 = Vector3.ZERO
var _chase_initialized: bool = false
var _bob_time: float = 0.0


func _ready() -> void:
	camera = Camera3D.new()
	camera.name = "MainCamera"
	camera.current = true
	camera.fov = 68.0
	camera.near = 0.08
	camera.far = 2400.0
	add_child(camera)


func attach_to_vehicle(vehicle: VehicleController) -> void:
	target_vehicle = vehicle
	_chase_initialized = false
	if target_vehicle != null and target_vehicle.spec.has("cameras"):
		var c: Dictionary = target_vehicle.spec["cameras"] as Dictionary
		orbit_distance = float(c.get("orbit_radius", 11.2))
	set_camera_mode(current_mode)


func set_camera_mode(mode: int) -> void:
	current_mode = posmod(mode, MODE_NAMES.size())
	if current_mode == CamMode.FREE_CAM and camera != null:
		free_pos = camera.global_position
		var eul: Vector3 = camera.global_transform.basis.get_euler()
		free_yaw = eul.y
		free_pitch = eul.x
	if current_mode == CamMode.CLOSE_DASH:
		camera.fov = 56.0
	elif current_mode == CamMode.DRIVER_COCKPIT:
		camera.fov = 68.0
	elif current_mode == CamMode.PASSENGER_CABIN:
		camera.fov = 72.0
	else:
		camera.fov = 64.0
	_chase_initialized = false
	if target_vehicle != null and is_instance_valid(target_vehicle):
		target_vehicle.input_blocked = (current_mode == CamMode.FREE_CAM)
	camera_mode_changed.emit(current_mode, get_mode_name())


func cycle_camera() -> void:
	set_camera_mode(current_mode + 1)


func get_mode_name() -> String:
	if current_mode == CamMode.DRIVER_COCKPIT and target_vehicle != null and is_instance_valid(target_vehicle) and target_vehicle.vehicle_id == "bajaj_re_tuktuk":
		return "[1] Driver Cockpit (Center)"
	return MODE_NAMES[current_mode]


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("camera_next"):
		cycle_camera()
		return

	if event is InputEventKey and event.pressed and not event.echo:
		var k: InputEventKey = event as InputEventKey
		match k.keycode:
			KEY_1: set_camera_mode(CamMode.DRIVER_COCKPIT)
			KEY_2: set_camera_mode(CamMode.CLOSE_DASH)
			KEY_3: set_camera_mode(CamMode.THIRD_PERSON_CHASE)
			KEY_4: set_camera_mode(CamMode.EXTERIOR_ORBIT)
			KEY_5: set_camera_mode(CamMode.PASSENGER_CABIN)
			KEY_6: set_camera_mode(CamMode.FREE_CAM)

	if event is InputEventMouseButton:
		var mb: InputEventMouseButton = event as InputEventMouseButton
		if mb.button_index == MOUSE_BUTTON_RIGHT or mb.button_index == MOUSE_BUTTON_LEFT:
			_dragging_orbit = mb.pressed
		elif mb.button_index == MOUSE_BUTTON_WHEEL_UP and current_mode == CamMode.EXTERIOR_ORBIT:
			orbit_distance = clampf(orbit_distance - 0.8, 2.4, 26.0)
		elif mb.button_index == MOUSE_BUTTON_WHEEL_DOWN and current_mode == CamMode.EXTERIOR_ORBIT:
			orbit_distance = clampf(orbit_distance + 0.8, 2.4, 26.0)

	if event is InputEventMouseMotion and _dragging_orbit:
		var mm: InputEventMouseMotion = event as InputEventMouseMotion
		if current_mode == CamMode.EXTERIOR_ORBIT:
			orbit_yaw -= mm.relative.x * 0.006
			orbit_pitch = clampf(orbit_pitch + mm.relative.y * 0.005, 0.04, 1.15)
		elif current_mode == CamMode.FREE_CAM:
			free_yaw -= mm.relative.x * 0.004
			free_pitch = clampf(free_pitch - mm.relative.y * 0.004, -1.35, 1.35)


func _process(delta: float) -> void:
	if target_vehicle == null or not is_instance_valid(target_vehicle) or camera == null:
		return

	var cam_cfg: Dictionary = target_vehicle.spec.get("cameras", {}) as Dictionary
	var vxf: Transform3D = target_vehicle.global_transform
	_bob_time += delta * (2.0 + target_vehicle.speed_kmh * 0.14)

	match current_mode:
		CamMode.DRIVER_COCKPIT:
			var local_pos: Vector3 = cam_cfg.get("cockpit_pos", Vector3(0.72, 2.08, -4.02)) as Vector3
			var local_look: Vector3 = cam_cfg.get("cockpit_look", Vector3(0.72, 1.96, -14.0)) as Vector3
			var bob_y: float = sin(_bob_time) * 0.007 * clampf(target_vehicle.speed_kmh / 40.0, 0.0, 1.0)
			camera.global_position = vxf * (local_pos + Vector3(0.0, bob_y, 0.0))
			camera.look_at(vxf * local_look, vxf.basis.y)

		CamMode.CLOSE_DASH:
			var local_pos: Vector3 = cam_cfg.get("close_dash_pos", Vector3(0.72, 2.02, -4.34)) as Vector3
			var local_look: Vector3 = cam_cfg.get("close_dash_look", Vector3(0.72, 1.92, -16.0)) as Vector3
			camera.global_position = vxf * local_pos
			camera.look_at(vxf * local_look, vxf.basis.y)

		CamMode.THIRD_PERSON_CHASE:
			var offset: Vector3 = cam_cfg.get("chase_offset", Vector3(0.0, 4.15, 11.4)) as Vector3
			var look_off: Vector3 = cam_cfg.get("chase_look_offset", Vector3(0.0, 2.05, -2.5)) as Vector3
			var desired_pos: Vector3 = vxf * offset
			if not _chase_initialized:
				_chase_pos = desired_pos
				_chase_initialized = true
			else:
				_chase_pos = _chase_pos.lerp(desired_pos, clampf(delta * 7.5, 0.0, 1.0))
			camera.global_position = _chase_pos
			camera.look_at(vxf * look_off, Vector3.UP)

		CamMode.EXTERIOR_ORBIT:
			orbit_yaw += auto_orbit_speed * delta
			var center_local: Vector3 = cam_cfg.get("orbit_center", Vector3(0.0, 1.75, 0.0)) as Vector3
			var center_world: Vector3 = vxf * center_local
			var v_yaw: float = vxf.basis.get_euler().y
			var total_yaw: float = v_yaw + orbit_yaw
			var horiz: float = cos(orbit_pitch) * orbit_distance
			var cam_offset := Vector3(sin(total_yaw) * horiz, sin(orbit_pitch) * orbit_distance, cos(total_yaw) * horiz)
			camera.global_position = center_world + cam_offset
			camera.look_at(center_world, Vector3.UP)

		CamMode.PASSENGER_CABIN:
			var local_pos: Vector3 = cam_cfg.get("cabin_pos", Vector3(0.0, 2.18, 1.45)) as Vector3
			var local_look: Vector3 = cam_cfg.get("cabin_look", Vector3(0.0, 1.92, -5.2)) as Vector3
			camera.global_position = vxf * local_pos
			camera.look_at(vxf * local_look, vxf.basis.y)

		CamMode.FREE_CAM:
			var b := Basis(Vector3.UP, free_yaw) * Basis(Vector3.RIGHT, free_pitch)
			var move_dir := Vector3.ZERO
			if Input.is_action_pressed("throttle"):
				move_dir -= b.z
			if Input.is_action_pressed("brake"):
				move_dir += b.z
			if Input.is_action_pressed("steer_left"):
				move_dir -= b.x
			if Input.is_action_pressed("steer_right"):
				move_dir += b.x
			free_pos += move_dir.normalized() * 24.0 * delta
			camera.global_transform = Transform3D(b, free_pos)
