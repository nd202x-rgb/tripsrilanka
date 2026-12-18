extends Node3D

## Automated Phase 1 Gameplay Video & Keyframe Screenshot Recorder.
## Drives the Ashok Leyland Viking bus autonomously along the Colombo–Negombo A3 highway:
##   0.0s - 4.0s (frames   0..119): Third-Person Chase Camera
##   4.0s - 7.0s (frames 120..209): First-Person RHD Driver Cockpit Camera
##   7.0s - 10.0s (frames 210..299): Exterior Orbit Hero Front-3/4 Showcase

const WORLD_SCENE: PackedScene = preload("res://scenes/world/colombo_negombo_world.tscn")
const VEHICLE_SCENE: PackedScene = preload("res://scenes/vehicles/player_vehicle.tscn")
const ARTIFACTS_DIR: String = "/home/ubuntu/repos/sri-lanka-driving-sim/artifacts"

var world: WorldBuilder
var vehicle: VehicleController
var camera_rig: CameraRig
var hud: Phase1HUD
var road_curve: Curve3D

var _frame_idx: int = 0
var _peak_speed_kmh: float = 0.0
var _peak_gear: int = 1
var _overview_mode: bool = false
var _saved_chase: bool = false
var _saved_cockpit: bool = false
var _saved_hero: bool = false
var _saved_overview: bool = false
var _saved_cabin: bool = false
var _saved_landmarks: bool = false


func _ready() -> void:
	DirAccess.make_dir_recursive_absolute(ARTIFACTS_DIR)
	_overview_mode = OS.get_cmdline_user_args().has("--overview")

	world = WORLD_SCENE.instantiate() as WorldBuilder
	world.name = "ColomboNegomboWorld"
	add_child(world)
	road_curve = world.get_road_curve()

	vehicle = VEHICLE_SCENE.instantiate() as VehicleController
	vehicle.name = "PlayerBus"
	vehicle.vehicle_id = "ashok_leyland_viking"
	vehicle.ai_control_enabled = true
	add_child(vehicle)

	# Spawn at Galle Face Green facing north along A3 left-hand lane
	vehicle.global_transform = ColomboNegomboData.get_spawn_transform("galle_face")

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

	if _overview_mode:
		hud.visible = false
		camera_rig.set_camera_mode(CameraRig.CamMode.FREE_CAM)
		camera_rig.free_pos = Vector3(-42.0, 28.0, 36.0)
		camera_rig.free_yaw = -0.36
		camera_rig.free_pitch = -0.34


func _on_cam_changed(_idx: int, mode_name: String) -> void:
	if hud != null:
		hud.update_camera_mode(mode_name)


func _physics_process(_delta: float) -> void:
	if _overview_mode or vehicle == null or road_curve == null:
		return

	# Pure-pursuit lookahead steering along the A3 left-hand lane (-LANE_OFFSET)
	var bus_pos: Vector3 = vehicle.global_position
	var cur_off: float = road_curve.get_closest_offset(bus_pos)
	var lookahead_off: float = minf(cur_off + 26.0, road_curve.get_baked_length())
	var target_xf: Transform3D = road_curve.sample_baked_with_rotation(lookahead_off, true)
	var target_right: Vector3 = target_xf.basis.x.normalized()
	var target_pt: Vector3 = target_xf.origin - target_right * ColomboNegomboData.LANE_OFFSET

	var to_target: Vector3 = (target_pt - bus_pos)
	to_target.y = 0.0
	var fwd: Vector3 = -vehicle.global_transform.basis.z
	fwd.y = 0.0
	var right_v: Vector3 = vehicle.global_transform.basis.x
	right_v.y = 0.0
	if to_target.length() > 0.1 and fwd.length() > 0.1:
		to_target = to_target.normalized()
		fwd = fwd.normalized()
		right_v = right_v.normalized()
		# Positive steer turns left (-right_v), negative turns right (+right_v)
		var lateral_err: float = -to_target.dot(right_v)
		vehicle.ai_steer = clampf(lateral_err * 2.2, -0.55, 0.55)
	else:
		vehicle.ai_steer = 0.0

	# Smooth acceleration with choreographed air-brake & passenger-door demonstrations:
	# - Frames 96..106 (Chase Cam): brief air-brake tap so brake lights flare & air PSI visibly responds
	#   while keeping momentum for G3/G4 acceleration to ~48-55 km/h through Cockpit Cam
	# - Frames 236..270 (Exterior Orbit): slow for bus stop while left passenger doors animate open/closed
	if (_frame_idx >= 96 and _frame_idx <= 106):
		vehicle.ai_throttle = 0.0
		vehicle.ai_brake = 0.60
	elif (_frame_idx >= 236 and _frame_idx <= 270):
		vehicle.ai_throttle = 0.0
		vehicle.ai_brake = 0.68
	elif vehicle.speed_kmh < 62.0:
		vehicle.ai_throttle = 1.0
		vehicle.ai_brake = 0.0
	else:
		vehicle.ai_throttle = 0.40
		vehicle.ai_brake = 0.0


func _process(_delta: float) -> void:
	_frame_idx += 1

	if _overview_mode:
		if _frame_idx == 6 and not _saved_overview:
			_saved_overview = true
			_save_screenshot("phase1_world_overview.png")
			# Switch to Cam 5 Passenger Cabin for cabin evidence shot
			hud.visible = true
			camera_rig.set_camera_mode(CameraRig.CamMode.PASSENGER_CABIN)
			var lm_gf: Dictionary = world.get_nearest_landmark(vehicle.global_position)
			hud.update_location(lm_gf, 0.0)
		elif _frame_idx == 14 and not _saved_cabin:
			_saved_cabin = true
			_save_screenshot("phase1_cabin.png")
			# Position bus & free camera at Colombo Fort to showcase Clock Tower & colonial arcades
			hud.visible = false
			var fort_xf: Transform3D = ColomboNegomboData.get_spawn_transform("fort")
			fort_xf.origin = Vector3(-3.5, 0.35, -432.0)
			vehicle.global_transform = fort_xf
			vehicle.linear_velocity = Vector3.ZERO
			vehicle.angular_velocity = Vector3.ZERO
			vehicle.set_headlights(true)
			camera_rig.set_camera_mode(CameraRig.CamMode.FREE_CAM)
			var cam_pos := Vector3(-15.5, 8.2, -396.0)
			var look_target := Vector3(7.5, 9.8, -445.0)
			var look_basis := Basis.looking_at((look_target - cam_pos).normalized(), Vector3.UP)
			var eul: Vector3 = look_basis.get_euler()
			camera_rig.free_pos = cam_pos
			camera_rig.free_yaw = eul.y
			camera_rig.free_pitch = eul.x
		elif _frame_idx == 22 and not _saved_landmarks:
			_saved_landmarks = true
			_save_screenshot("phase1_landmarks.png")
			get_tree().quit()
		return

	# Update HUD location banner
	if world != null and vehicle != null and hud != null:
		var lm: Dictionary = world.get_nearest_landmark(vehicle.global_position)
		var dist_m: float = maxf(0.0, road_curve.get_closest_offset(vehicle.global_position) - 120.0)
		hud.update_location(lm, dist_m)
		_peak_speed_kmh = maxf(_peak_speed_kmh, vehicle.speed_kmh)
		_peak_gear = maxi(_peak_gear, vehicle.current_gear)
		if _frame_idx == 299:
			var fl_vis: Node3D = vehicle.wheel_visuals.get("Wheel_FL", null) as Node3D
			var fl_y: float = fl_vis.position.y if fl_vis != null else -1.0
			print("[record_phase1] Summary: peak_speed=%.1f km/h peak_gear=G%d dist=%.1f m body_y=%.3f wheel_fl_y=%.3f" % [_peak_speed_kmh, _peak_gear, dist_m, vehicle.global_position.y, fl_y])

	# Auxiliary lighting & passenger door demos
	if _frame_idx == 35:
		vehicle.set_headlights(true)
		vehicle.indicator_left_on = true
	elif _frame_idx == 90:
		vehicle.indicator_left_on = false
	elif _frame_idx == 235:
		vehicle.toggle_doors()
	elif _frame_idx == 275:
		vehicle.toggle_doors()

	# Choreographed 10s camera sequence @ 30 FPS (300 frames)
	if _frame_idx == 1:
		camera_rig.set_camera_mode(CameraRig.CamMode.THIRD_PERSON_CHASE)
	elif _frame_idx == 70 and not _saved_chase:
		_saved_chase = true
		_save_screenshot("phase1_chase.png")
	elif _frame_idx == 120:
		camera_rig.set_camera_mode(CameraRig.CamMode.DRIVER_COCKPIT)
	elif _frame_idx == 165 and not _saved_cockpit:
		_saved_cockpit = true
		_save_screenshot("phase1_cockpit.png")
	elif _frame_idx == 210:
		# Front-left 3/4 orbit so both front LED/headlights and left-side passenger doors are visible
		camera_rig.orbit_yaw = -2.50
		camera_rig.orbit_pitch = 0.16
		camera_rig.orbit_distance = 10.6
		camera_rig.auto_orbit_speed = 0.28
		camera_rig.set_camera_mode(CameraRig.CamMode.EXTERIOR_ORBIT)
	elif _frame_idx == 224 and not _saved_hero:
		_saved_hero = true
		_save_screenshot("phase1_hero_bus.png")


func _save_screenshot(filename: String) -> void:
	var img: Image = get_viewport().get_texture().get_image()
	if img != null:
		var out_path: String = ARTIFACTS_DIR.path_join(filename)
		var err: Error = img.save_png(out_path)
		if err == OK:
			print("[record_phase1] Saved screenshot: %s" % out_path)
		else:
			push_warning("[record_phase1] Failed to save %s (err=%d)" % [out_path, err])
