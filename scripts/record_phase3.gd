extends Node3D

## Automated Phase 3 Gameplay Video & Keyframe Screenshot Recorder (12s @ 30fps = 360 frames).
##   0.0s - 4.5s  (frames   0..134): Silver Arrow Luxury driving through live left-hand AI traffic past a traffic light
##   4.5s - 8.5s  (frames 135..254): Pull into glowing Fort bus bay, doors open, passengers board, bell + LKR fare
##   8.5s - 12.0s (frames 255..359): 3 custom modified buses showcase + Ja-Ela railway crossing with passing train

const WORLD_SCENE: PackedScene = preload("res://scenes/world/colombo_negombo_world.tscn")
const VEHICLE_SCENE: PackedScene = preload("res://scenes/vehicles/player_vehicle.tscn")
const ARTIFACTS_DIR: String = "/home/ubuntu/repos/sri-lanka-driving-sim/artifacts"

var world: WorldBuilder
var vehicle: VehicleController
var camera_rig: CameraRig
var hud: Phase1HUD
var road_curve: Curve3D
var traffic_manager: TrafficManager
var route_manager: RouteManager
var passenger_system: PassengerSystem
var showcase_group: Node3D

var _frame_idx: int = 0
var _saved_traffic: bool = false
var _saved_pickup: bool = false
var _saved_buses: bool = false
var _saved_railway: bool = false
var _stop_trigger: Vector3 = Vector3.ZERO
var _stop_forward: Vector3 = Vector3.FORWARD
var _doors_opened: bool = false
var _boarding_seen: bool = false
var _route_hud_accum: float = 0.0


func _ready() -> void:
	DirAccess.make_dir_recursive_absolute(ARTIFACTS_DIR)

	world = WORLD_SCENE.instantiate() as WorldBuilder
	world.name = "ColomboNegomboWorld"
	add_child(world)
	road_curve = world.get_road_curve()

	vehicle = VEHICLE_SCENE.instantiate() as VehicleController
	vehicle.name = "PlayerVehicle"
	vehicle.vehicle_id = "silver_arrow_bus"
	vehicle.ai_control_enabled = true
	add_child(vehicle)

	# Phase 3 systems: traffic, routes, passengers
	traffic_manager = TrafficManager.new()
	traffic_manager.name = "TrafficManager"
	add_child(traffic_manager)
	traffic_manager.setup(road_curve, vehicle)

	# Fast-forward railway cycle so the train crosses during the 8.5-12s showcase window
	if traffic_manager.railway != null:
		traffic_manager.railway._open_time = 4.0

	route_manager = RouteManager.new()
	route_manager.name = "RouteManager"
	add_child(route_manager)
	# Target the Colombo Fort stop for the pickup segment
	var stops: Array[Dictionary] = route_manager.stops
	for i: int in range(stops.size()):
		if str(stops[i].get("id", "")) == "stop_fort":
			route_manager.current_stop_index = i
			break

	passenger_system = PassengerSystem.new()
	passenger_system.name = "PassengerSystem"
	add_child(passenger_system)
	passenger_system.setup(route_manager, vehicle)

	var stop: Dictionary = route_manager.get_current_stop()
	_stop_trigger = stop.get("trigger_pos", Vector3(0.0, 0.0, -450.0)) as Vector3
	_stop_forward = stop.get("forward", Vector3.FORWARD) as Vector3

	# Spawn the Silver Arrow bus ~95m south of the Fort stop, northbound left lane
	var stop_off: float = float(stop.get("curve_offset", 500.0))
	var spawn_off: float = maxf(20.0, stop_off - 95.0)
	var xf: Transform3D = road_curve.sample_baked_with_rotation(spawn_off, true)
	var right_v: Vector3 = xf.basis.x.normalized()
	var spawn_pos: Vector3 = xf.origin - right_v * ColomboNegomboData.LANE_OFFSET + Vector3(0.0, 0.16, 0.0)
	vehicle.global_transform = Transform3D(xf.basis, spawn_pos)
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

	# Showcase segments: freeze vehicle physics cleanly
	if _frame_idx >= 255:
		vehicle.ai_throttle = 0.0
		vehicle.ai_brake = 1.0
		vehicle.ai_steer = 0.0
		vehicle.linear_velocity = Vector3.ZERO
		vehicle.angular_velocity = Vector3.ZERO
		return

	var veh_pos: Vector3 = vehicle.global_position
	var dist_to_stop: float = veh_pos.distance_to(_stop_trigger)

	# Pure-pursuit steering along left-hand lane, blending into the bus bay near the stop
	var cur_off: float = road_curve.get_closest_offset(veh_pos)
	var lookahead_off: float = minf(cur_off + 20.0, road_curve.get_baked_length())
	var target_xf: Transform3D = road_curve.sample_baked_with_rotation(lookahead_off, true)
	var target_right: Vector3 = target_xf.basis.x.normalized()
	var lane_bias: float = -ColomboNegomboData.LANE_OFFSET

	var target_pt: Vector3 = target_xf.origin + target_right * lane_bias
	if dist_to_stop < 42.0:
		# Aim directly at the bay trigger for a smooth pull-in
		target_pt = target_pt.lerp(_stop_trigger, clampf((42.0 - dist_to_stop) / 30.0, 0.0, 0.9))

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
		vehicle.ai_steer = clampf(lateral_err * 1.9, -0.48, 0.48)
	else:
		vehicle.ai_steer = 0.0

	# Throttle/brake choreography: cruise at ~40 km/h, brake into the bay after frame 135
	if dist_to_stop > 30.0 and _frame_idx < 150:
		if vehicle.speed_kmh < 38.0:
			vehicle.ai_throttle = 0.95
			vehicle.ai_brake = 0.0
		else:
			vehicle.ai_throttle = 0.30
			vehicle.ai_brake = 0.0
	elif dist_to_stop > 3.2:
		# Braking approach into the bay
		var approach_speed: float = clampf((dist_to_stop - 2.6) * 2.7, 4.0, 26.0)
		if vehicle.speed_kmh > approach_speed:
			vehicle.ai_throttle = 0.0
			vehicle.ai_brake = 0.55
		else:
			vehicle.ai_throttle = 0.35
			vehicle.ai_brake = 0.0
	else:
		# Inside the bay: full stop for boarding until frame 225, then depart
		if _frame_idx < 236:
			vehicle.ai_throttle = 0.0
			vehicle.ai_brake = 1.0
		else:
			if vehicle.speed_kmh < 30.0:
				vehicle.ai_throttle = 0.9
				vehicle.ai_brake = 0.0
			else:
				vehicle.ai_throttle = 0.35
				vehicle.ai_brake = 0.0

	vehicle.ai_horn = (_frame_idx >= 30 and _frame_idx <= 44)


func _process(delta: float) -> void:
	_frame_idx += 1

	# HUD telemetry/location + route banner
	if world != null and vehicle != null and hud != null:
		var lm: Dictionary = world.get_nearest_landmark(vehicle.global_position)
		var dist_m: float = maxf(0.0, road_curve.get_closest_offset(vehicle.global_position) - 120.0)
		hud.update_location(lm, dist_m)
		_route_hud_accum += delta
		if _route_hud_accum >= 0.12 and passenger_system != null:
			_route_hud_accum = 0.0
			hud.update_route_status(passenger_system.get_route_status())

	# === SEGMENT 1 (0..4.5s): LIVE TRAFFIC DRIVE ===
	if _frame_idx == 1:
		camera_rig.set_camera_mode(CameraRig.CamMode.THIRD_PERSON_CHASE)
	elif _frame_idx == 62 and not _saved_traffic:
		_saved_traffic = true
		_save_screenshot("phase3_traffic_drive.png")

	# === SEGMENT 2 (4.5..8.5s): BUS STOP PICKUP ===
	if _frame_idx == 118:
		_teleport_near_stop()
	if _frame_idx == 140:
		# Swing to a slow orbit so waiting passengers & boarding are clearly visible
		camera_rig.orbit_distance = 8.5
		camera_rig.orbit_pitch = 0.14
		camera_rig.auto_orbit_speed = 0.12
		camera_rig.set_camera_mode(CameraRig.CamMode.EXTERIOR_ORBIT)
	if _frame_idx >= 136 and not _doors_opened:
		# Open the left-side doors once rolling slowly inside the bay
		if vehicle.speed_kmh < 6.0 and vehicle.global_position.distance_to(_stop_trigger) < 12.0:
			_doors_opened = true
			if not vehicle.doors_open:
				vehicle.toggle_doors()
	if _frame_idx == 224 and not _saved_pickup:
		_saved_pickup = true
		_save_screenshot("phase3_bus_stop_pickup.png")
	if _frame_idx == 240:
		camera_rig.auto_orbit_speed = 0.0
		camera_rig.set_camera_mode(CameraRig.CamMode.THIRD_PERSON_CHASE)
		if vehicle.doors_open:
			vehicle.toggle_doors()

	# === SEGMENT 3 (8.5..12s): CUSTOM BUS SHOWCASE + JA-ELA RAILWAY CROSSING ===
	if _frame_idx == 195:
		_force_boarding_fallback()
	if _frame_idx == 255:
		_setup_custom_bus_showcase()
	if _frame_idx > 255 and _frame_idx <= 318:
		var t: float = clampf(float(_frame_idx - 255) / 62.0, 0.0, 1.0)
		var cam_start := Vector3(8.6, 2.4, -63.5)
		var cam_end := Vector3(-8.2, 2.9, -62.5)
		var cam_pos: Vector3 = cam_start.lerp(cam_end, t)
		var look_target := Vector3(0.0, 1.7, -50.5)
		_set_free_cam(cam_pos, look_target)
		if _frame_idx == 283 and not _saved_buses:
			_saved_buses = true
			_save_screenshot("phase3_custom_buses.png")
	if _frame_idx == 319:
		_cut_to_railway_crossing()
	if _frame_idx > 319 and _frame_idx <= 359:
		var t2: float = clampf(float(_frame_idx - 319) / 39.0, 0.0, 1.0)
		if traffic_manager.railway != null:
			var xc_pos: Vector3 = traffic_manager.railway.global_position
			var cam_pos2: Vector3 = xc_pos + Vector3(-13.5 + t2 * 3.0, 5.8, 15.5 - t2 * 3.5)
			_set_free_cam(cam_pos2, xc_pos + Vector3(-4.0, 1.4, 0.0))
		if _frame_idx == 340 and not _saved_railway:
			_saved_railway = true
			_save_screenshot("phase3_railway_crossing.png")

	if _frame_idx == 358:
		var rs: Dictionary = passenger_system.get_route_status() if passenger_system != null else {}
		print("[record_phase3] Summary: pax=%d wallet=%d income=%d boarding_seen=%s nearby_ai=%d" % [
			int(rs.get("passengers_onboard", 0)),
			int(rs.get("wallet_lkr", 0)),
			int(rs.get("income_lkr", 0)),
			str(_boarding_seen),
			traffic_manager.get_nearby_vehicle_positions().size() if traffic_manager != null else 0,
		])


func _teleport_near_stop() -> void:
	# Cinematic cut: place the bus on final approach into the glowing Fort bus bay
	var stop: Dictionary = route_manager.get_current_stop()
	if stop.is_empty():
		return
	var stop_off: float = float(stop.get("curve_offset", 500.0))
	var approach_off: float = maxf(10.0, stop_off - 24.0)
	var xf: Transform3D = road_curve.sample_baked_with_rotation(approach_off, true)
	var right_v: Vector3 = xf.basis.x.normalized()
	var pos: Vector3 = xf.origin - right_v * (ColomboNegomboData.LANE_OFFSET + 0.8) + Vector3(0.0, 0.15, 0.0)
	vehicle.linear_velocity = Vector3.ZERO
	vehicle.angular_velocity = Vector3.ZERO
	vehicle.global_transform = Transform3D(xf.basis, pos)
	# Roll in gently at ~10 km/h
	vehicle.linear_velocity = (-xf.basis.z).normalized() * 7.5


func _force_boarding_fallback() -> void:
	# Guarantee the boarding money-shot: if not yet boarding, settle the bus exactly
	# in the bay and open the doors so the passenger system triggers.
	if passenger_system != null and (passenger_system.boarding or passenger_system._stop_processed_cooldown > 0.0):
		return
	var stop: Dictionary = route_manager.get_current_stop()
	if stop.is_empty():
		return
	var trigger: Vector3 = stop.get("trigger_pos", Vector3.ZERO) as Vector3
	if vehicle.global_position.distance_to(trigger) > 8.0 or vehicle.speed_kmh > 4.0:
		var stop_off: float = float(stop.get("curve_offset", 500.0))
		var xf: Transform3D = road_curve.sample_baked_with_rotation(stop_off, true)
		var right_v: Vector3 = xf.basis.x.normalized()
		var pos: Vector3 = trigger + Vector3(0.0, 0.15, 0.0)
		vehicle.linear_velocity = Vector3.ZERO
		vehicle.angular_velocity = Vector3.ZERO
		vehicle.global_transform = Transform3D(xf.basis, pos)
		doors_open_check_fallback()


func doors_open_check_fallback() -> void:
	if not vehicle.doors_open:
		vehicle.toggle_doors()
		_doors_opened = true


func _set_free_cam(cam_pos: Vector3, look_target: Vector3) -> void:
	var look_basis: Basis = Basis.looking_at((look_target - cam_pos).normalized(), Vector3.UP)
	var eul: Vector3 = look_basis.get_euler()
	camera_rig.free_pos = cam_pos
	camera_rig.free_yaw = eul.y
	camera_rig.free_pitch = eul.x


func _setup_custom_bus_showcase() -> void:
	hud.visible = false
	camera_rig.auto_orbit_speed = 0.0

	# Park the live Silver Arrow bus hero-center at Galle Face
	vehicle.linear_velocity = Vector3.ZERO
	vehicle.angular_velocity = Vector3.ZERO
	var bus_basis := Basis(Vector3.UP, deg_to_rad(4.0))
	vehicle.global_transform = Transform3D(bus_basis, Vector3(0.4, 0.14, -52.0))
	vehicle.set_headlights(true)

	if showcase_group != null and is_instance_valid(showcase_group):
		showcase_group.queue_free()
	showcase_group = Node3D.new()
	showcase_group.name = "CustomBusShowcase"
	add_child(showcase_group)

	# Emerald Express Modified on the left, Crimson Royal Special on the right
	_spawn_showcase_glb(
		"res://assets/models/vehicles/emerald_express_bus.glb",
		Vector3(-5.6, 0.02, -50.2),
		deg_to_rad(16.0)
	)
	_spawn_showcase_glb(
		"res://assets/models/vehicles/crimson_royal_bus.glb",
		Vector3(6.2, 0.02, -50.0),
		deg_to_rad(-14.0)
	)

	camera_rig.set_camera_mode(CameraRig.CamMode.FREE_CAM)
	_set_free_cam(Vector3(8.6, 2.4, -63.5), Vector3(0.0, 1.7, -50.5))


func _cut_to_railway_crossing() -> void:
	if traffic_manager.railway == null:
		return
	var xc_pos: Vector3 = traffic_manager.railway.global_position
	_set_free_cam(xc_pos + Vector3(-13.5, 5.8, 15.5), xc_pos + Vector3(-4.0, 1.4, 0.0))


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

	# Illuminate headlight & LED emissives for the showcase hero look
	var stack: Array[Node] = [inst]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if n is MeshInstance3D:
			var mi: MeshInstance3D = n as MeshInstance3D
			if mi.name in ["Headlights", "LED_Destination_Board", "Roof_Marker_Lamps", "Neon_Strip_Primary"]:
				var mat: Material = mi.get_active_material(0)
				if mat is StandardMaterial3D:
					var dup: StandardMaterial3D = (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
					dup.emission_enabled = true
					if mi.name == "Headlights":
						dup.emission = Color(1.0, 0.96, 0.84)
					dup.emission_energy_multiplier = 3.6
					mi.set_surface_override_material(0, dup)
		for c: Node in n.get_children():
			stack.append(c)


func _save_screenshot(filename: String) -> void:
	var img: Image = get_viewport().get_texture().get_image()
	if img != null:
		var out_path: String = ARTIFACTS_DIR.path_join(filename)
		var err: Error = img.save_png(out_path)
		if err == OK:
			print("[record_phase3] Saved screenshot: %s" % out_path)
		else:
			push_warning("[record_phase3] Failed to save %s (err=%d)" % [out_path, err])
