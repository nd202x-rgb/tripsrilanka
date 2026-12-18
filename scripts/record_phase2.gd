extends Node3D

## Automated Phase 2 Gameplay Video & Keyframe Screenshot Recorder (12s @ 30fps = 360 frames).
##   0.0s - 4.0s (frames   0..119): Red SLTB Bus on Colombo-Negombo A3 (Chase -> RHD Cockpit)
##   4.0s - 9.0s (frames 120..269): Bajaj RE Tuk-Tuk in Colombo Fort (Chase -> Handlebar Cockpit -> Hero Orbit)
##   9.0s - 12.0s (frames 270..359): Full 3-Vehicle Sri Lankan Fleet Showcase on Galle Face A3 Highway

const WORLD_SCENE: PackedScene = preload("res://scenes/world/colombo_negombo_world.tscn")
const VEHICLE_SCENE: PackedScene = preload("res://scenes/vehicles/player_vehicle.tscn")
const ARTIFACTS_DIR: String = "/home/ubuntu/repos/sri-lanka-driving-sim/artifacts"

var world: WorldBuilder
var vehicle: VehicleController
var camera_rig: CameraRig
var hud: Phase1HUD
var road_curve: Curve3D
var showcase_group: Node3D

var _frame_idx: int = 0
var _sltb_peak_kmh: float = 0.0
var _sltb_peak_gear: int = 1
var _tuktuk_peak_kmh: float = 0.0
var _tuktuk_peak_gear: int = 1
var _tuktuk_min_y: float = 99.0
var _tuktuk_max_roll_deg: float = 0.0

var _saved_sltb_chase: bool = false
var _saved_sltb_cockpit: bool = false
var _saved_tuktuk_chase: bool = false
var _saved_tuktuk_cockpit: bool = false
var _saved_tuktuk_hero: bool = false
var _saved_fleet_showcase: bool = false


func _ready() -> void:
	DirAccess.make_dir_recursive_absolute(ARTIFACTS_DIR)

	world = WORLD_SCENE.instantiate() as WorldBuilder
	world.name = "ColomboNegomboWorld"
	add_child(world)
	road_curve = world.get_road_curve()

	vehicle = VEHICLE_SCENE.instantiate() as VehicleController
	vehicle.name = "PlayerVehicle"
	vehicle.vehicle_id = "sltb_red_bus"
	vehicle.ai_control_enabled = true
	add_child(vehicle)

	# Start Phase 2 with the Red SLTB Bus at Galle Face Green heading north along A3
	vehicle.global_transform = ColomboNegomboData.get_spawn_transform("galle_face")
	vehicle.set_headlights(true)

	camera_rig = CameraRig.new()
	camera_rig.name = "CameraRig"
	add_child(camera_rig)
	camera_rig.attach_to_vehicle(vehicle)
	camera_rig.set_camera_mode(CameraRig.CamMode.THIRD_PERSON_CHASE)

	hud = Phase1HUD.new()
	hud.name = "Phase1HUD"
	add_child(hud)
	vehicle.telemetry_updated.connect(hud.update_telemetry)
	camera_rig.camera_mode_changed.connect(_on_cam_changed)
	hud.update_camera_mode(camera_rig.get_mode_name())
	hud.update_telemetry(vehicle.get_telemetry())


func _on_cam_changed(_idx: int, mode_name: String) -> void:
	if hud != null:
		hud.update_camera_mode(mode_name)


func _physics_process(_delta: float) -> void:
	if vehicle == null or road_curve == null:
		return

	# During 9-12s fleet showcase, keep vehicle parked cleanly
	if _frame_idx >= 270:
		vehicle.ai_throttle = 0.0
		vehicle.ai_brake = 1.0
		vehicle.ai_steer = 0.0
		vehicle.ai_horn = false
		vehicle.linear_velocity = Vector3.ZERO
		vehicle.angular_velocity = Vector3.ZERO
		return

	# Pure-pursuit lookahead steering along A3 left-hand lane (-LANE_OFFSET)
	var veh_pos: Vector3 = vehicle.global_position
	var cur_off: float = road_curve.get_closest_offset(veh_pos)
	var lookahead_dist: float = 24.0 if _frame_idx < 120 else 16.0
	var lookahead_off: float = minf(cur_off + lookahead_dist, road_curve.get_baked_length())
	var target_xf: Transform3D = road_curve.sample_baked_with_rotation(lookahead_off, true)
	var target_right: Vector3 = target_xf.basis.x.normalized()

	# Add a gentle playful lane weave for the Tuk-Tuk during chase view so 3-wheel roll shines
	var lane_bias: float = -ColomboNegomboData.LANE_OFFSET
	if _frame_idx >= 132 and _frame_idx <= 172:
		var weave_t: float = float(_frame_idx - 132) / 40.0
		lane_bias += sin(weave_t * TAU) * 1.15

	var target_pt: Vector3 = target_xf.origin + target_right * lane_bias
	var to_target: Vector3 = target_pt - veh_pos
	to_target.y = 0.0
	var fwd: Vector3 = -vehicle.global_transform.basis.z
	fwd.y = 0.0
	var right_v: Vector3 = vehicle.global_transform.basis.x
	right_v.y = 0.0

	if to_target.length() > 0.1 and fwd.length() > 0.1:
		to_target = to_target.normalized()
		right_v = right_v.normalized()
		var lateral_err: float = -to_target.dot(right_v)
		var steer_gain: float = 2.1 if _frame_idx < 120 else 1.7
		var max_ai_steer: float = 0.50 if _frame_idx < 120 else 0.42
		vehicle.ai_steer = clampf(lateral_err * steer_gain, -max_ai_steer, max_ai_steer)
	else:
		vehicle.ai_steer = 0.0

	# Segment-specific throttle/brake/horn choreography
	if _frame_idx < 120:
		# SLTB Red Bus: brisk acceleration, brief air-brake tap at frames 86..96
		if _frame_idx >= 86 and _frame_idx <= 96:
			vehicle.ai_throttle = 0.0
			vehicle.ai_brake = 0.58
		elif vehicle.speed_kmh < 56.0:
			vehicle.ai_throttle = 1.0
			vehicle.ai_brake = 0.0
		else:
			vehicle.ai_throttle = 0.45
			vehicle.ai_brake = 0.0
		vehicle.ai_horn = (_frame_idx >= 36 and _frame_idx <= 52)
	else:
		# Bajaj RE Tuk-Tuk: zippy acceleration up to ~44 km/h through Colombo Fort / Pettah
		if vehicle.speed_kmh < 44.0:
			vehicle.ai_throttle = 0.92
			vehicle.ai_brake = 0.0
		else:
			vehicle.ai_throttle = 0.35
			vehicle.ai_brake = 0.0
		vehicle.ai_horn = (_frame_idx >= 145 and _frame_idx <= 156)


func _process(_delta: float) -> void:
	_frame_idx += 1

	# Telemetry tracking & HUD location updates
	if world != null and vehicle != null and hud != null:
		var lm: Dictionary = world.get_nearest_landmark(vehicle.global_position)
		var dist_m: float = maxf(0.0, road_curve.get_closest_offset(vehicle.global_position) - 120.0)
		hud.update_location(lm, dist_m)

		if _frame_idx < 120:
			_sltb_peak_kmh = maxf(_sltb_peak_kmh, vehicle.speed_kmh)
			_sltb_peak_gear = maxi(_sltb_peak_gear, vehicle.current_gear)
		elif _frame_idx < 270:
			_tuktuk_peak_kmh = maxf(_tuktuk_peak_kmh, vehicle.speed_kmh)
			_tuktuk_peak_gear = maxi(_tuktuk_peak_gear, vehicle.current_gear)
			_tuktuk_min_y = minf(_tuktuk_min_y, vehicle.global_position.y)
			var roll_deg: float = absf(rad_to_deg(vehicle.global_transform.basis.get_euler().z))
			_tuktuk_max_roll_deg = maxf(_tuktuk_max_roll_deg, roll_deg)

	# === SEGMENT 1 (0..4s): RED SLTB BUS ===
	if _frame_idx == 1:
		camera_rig.set_camera_mode(CameraRig.CamMode.THIRD_PERSON_CHASE)
	elif _frame_idx == 54 and not _saved_sltb_chase:
		_saved_sltb_chase = true
		_save_screenshot("phase2_sltb_chase.png")
	elif _frame_idx == 66:
		camera_rig.set_camera_mode(CameraRig.CamMode.DRIVER_COCKPIT)
	elif _frame_idx == 96 and not _saved_sltb_cockpit:
		_saved_sltb_cockpit = true
		_save_screenshot("phase2_sltb_cockpit.png")

	# === SEGMENT 2 (4..9s): BAJAJ RE THREE-WHEELER TUK-TUK ===
	elif _frame_idx == 120:
		_switch_to_tuktuk_colombo_fort()
	elif _frame_idx == 158 and not _saved_tuktuk_chase:
		_saved_tuktuk_chase = true
		_save_screenshot("phase2_tuktuk_chase.png")
	elif _frame_idx == 176:
		camera_rig.set_camera_mode(CameraRig.CamMode.DRIVER_COCKPIT)
	elif _frame_idx == 200 and not _saved_tuktuk_cockpit:
		_saved_tuktuk_cockpit = true
		_save_screenshot("phase2_tuktuk_cockpit.png")
	elif _frame_idx == 222:
		camera_rig.orbit_yaw = -2.42
		camera_rig.orbit_pitch = 0.17
		camera_rig.orbit_distance = 3.55
		camera_rig.auto_orbit_speed = 0.48
		camera_rig.set_camera_mode(CameraRig.CamMode.EXTERIOR_ORBIT)
	elif _frame_idx == 242 and not _saved_tuktuk_hero:
		_saved_tuktuk_hero = true
		_save_screenshot("phase2_tuktuk_hero.png")

	# === SEGMENT 3 (9..12s): FULL 3-VEHICLE SRI LANKAN FLEET SHOWCASE ===
	elif _frame_idx == 270:
		_setup_fleet_showcase()
	elif _frame_idx > 270 and _frame_idx <= 360:
		var t: float = clampf(float(_frame_idx - 270) / 89.0, 0.0, 1.0)
		var cam_start := Vector3(9.8, 3.2, -62.5)
		var cam_end := Vector3(-10.2, 3.5, -61.5)
		var cam_pos: Vector3 = cam_start.lerp(cam_end, t)
		var look_target := Vector3(0.0, 1.45, -48.0)
		var look_basis: Basis = Basis.looking_at((look_target - cam_pos).normalized(), Vector3.UP)
		var eul: Vector3 = look_basis.get_euler()
		camera_rig.free_pos = cam_pos
		camera_rig.free_yaw = eul.y
		camera_rig.free_pitch = eul.x
		if _frame_idx == 312 and not _saved_fleet_showcase:
			_saved_fleet_showcase = true
			_save_screenshot("phase2_fleet_showcase.png")

	if _frame_idx == 359:
		print("[record_phase2] Summary: sltb_peak=%.1f km/h (G%d) | tuktuk_peak=%.1f km/h (G%d) min_y=%.3f max_roll=%.1f deg | audio_streams=%d" % [
			_sltb_peak_kmh, _sltb_peak_gear,
			_tuktuk_peak_kmh, _tuktuk_peak_gear,
			_tuktuk_min_y, _tuktuk_max_roll_deg,
			AudioManager.get_loaded_stream_count() if AudioManager != null else 0,
		])


func _switch_to_tuktuk_colombo_fort() -> void:
	vehicle.linear_velocity = Vector3.ZERO
	vehicle.angular_velocity = Vector3.ZERO
	vehicle.setup_vehicle("bajaj_re_tuktuk")

	# Place Tuk-Tuk on the Colombo Fort A3 stretch approaching Clock Tower & Pettah
	var fort_xf: Transform3D = ColomboNegomboData.get_spawn_transform("fort")
	var fort_off: float = maxf(0.0, road_curve.get_closest_offset(fort_xf.origin) - 90.0)
	var sample_xf: Transform3D = road_curve.sample_baked_with_rotation(fort_off, true)
	var right_v: Vector3 = sample_xf.basis.x.normalized()
	var spawn_pos: Vector3 = sample_xf.origin - right_v * ColomboNegomboData.LANE_OFFSET + Vector3(0.0, 0.14, 0.0)
	vehicle.global_transform = Transform3D(sample_xf.basis, spawn_pos)
	vehicle.set_headlights(true)

	camera_rig.attach_to_vehicle(vehicle)
	camera_rig.set_camera_mode(CameraRig.CamMode.THIRD_PERSON_CHASE)
	hud.update_telemetry(vehicle.get_telemetry())


func _setup_fleet_showcase() -> void:
	hud.visible = false
	camera_rig.auto_orbit_speed = 0.0

	# Position the live Bajaj RE Tuk-Tuk hero-front-center on Galle Face Green A3 coastal highway
	vehicle.linear_velocity = Vector3.ZERO
	vehicle.angular_velocity = Vector3.ZERO
	var tuktuk_basis := Basis(Vector3.UP, deg_to_rad(-14.0))
	vehicle.global_transform = Transform3D(tuktuk_basis, Vector3(0.0, 0.14, -53.8))
	vehicle.set_headlights(true)

	if showcase_group != null and is_instance_valid(showcase_group):
		showcase_group.queue_free()
	showcase_group = Node3D.new()
	showcase_group.name = "FleetShowcaseProps"
	add_child(showcase_group)

	# Ashok Leyland Viking Private Bus (blue/white) on left coastal lane beside palms & ocean
	_spawn_showcase_glb(
		"res://assets/models/vehicles/ashok_leyland_viking.glb",
		Vector3(-4.0, 0.02, -46.2),
		deg_to_rad(8.0)
	)
	# Red SLTB Bus (crimson/yellow) on right lane
	_spawn_showcase_glb(
		"res://assets/models/vehicles/sltb_red_bus.glb",
		Vector3(3.9, 0.02, -46.6),
		deg_to_rad(-8.0)
	)

	camera_rig.set_camera_mode(CameraRig.CamMode.FREE_CAM)
	var cam_pos := Vector3(9.8, 3.2, -62.5)
	var look_target := Vector3(0.0, 1.45, -48.0)
	var look_basis: Basis = Basis.looking_at((look_target - cam_pos).normalized(), Vector3.UP)
	var eul: Vector3 = look_basis.get_euler()
	camera_rig.free_pos = cam_pos
	camera_rig.free_yaw = eul.y
	camera_rig.free_pitch = eul.x


func _spawn_showcase_glb(model_path: String, pos: Vector3, yaw_rad: float) -> void:
	if not ResourceLoader.exists(model_path):
		return
	var packed: PackedScene = load(model_path) as PackedScene
	if packed == null:
		return
	var inst: Node3D = packed.instantiate() as Node3D
	inst.position = pos
	inst.rotation = Vector3(0.0, yaw_rad, 0.0)
	showcase_group.add_child(inst)

	# Turn on headlight glow on showcase models
	var stack: Array[Node] = [inst]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if n is MeshInstance3D and n.name == "Headlights":
			var mi: MeshInstance3D = n as MeshInstance3D
			var mat: Material = mi.get_active_material(0)
			if mat is StandardMaterial3D:
				var dup: StandardMaterial3D = (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
				dup.emission_enabled = true
				dup.emission = Color(1.0, 0.96, 0.84)
				dup.emission_energy_multiplier = 4.0
				mi.set_surface_override_material(0, dup)
		for c: Node in n.get_children():
			stack.append(c)


func _save_screenshot(filename: String) -> void:
	var img: Image = get_viewport().get_texture().get_image()
	if img != null:
		var out_path: String = ARTIFACTS_DIR.path_join(filename)
		var err: Error = img.save_png(out_path)
		if err == OK:
			print("[record_phase2] Saved screenshot: %s" % out_path)
		else:
			push_warning("[record_phase2] Failed to save %s (err=%d)" % [out_path, err])
