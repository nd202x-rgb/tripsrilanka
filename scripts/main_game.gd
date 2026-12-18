extends Node3D

## Main playable scene: Colombo–Negombo A3 Highway + Live Sri Lankan Fleet
## (Ashok Leyland Viking Private Bus, Red SLTB Bus, Bajaj RE Three-Wheeler Tuk-Tuk).

const WORLD_SCENE: PackedScene = preload("res://scenes/world/colombo_negombo_world.tscn")
const VEHICLE_SCENE: PackedScene = preload("res://scenes/vehicles/player_vehicle.tscn")

var world: WorldBuilder
var vehicle: VehicleController
var camera_rig: CameraRig
var hud: Phase1HUD
var traffic_manager: TrafficManager
var route_manager: RouteManager
var passenger_system: PassengerSystem
var challenge_manager: ChallengeManager
var _route_hud_accum: float = 0.0


func _ready() -> void:
	world = WORLD_SCENE.instantiate() as WorldBuilder
	world.name = "ColomboNegomboWorld"
	add_child(world)

	vehicle = VEHICLE_SCENE.instantiate() as VehicleController
	vehicle.name = "PlayerVehicle"
	vehicle.vehicle_id = GameState.selected_vehicle_id
	add_child(vehicle)
	vehicle.global_transform = ColomboNegomboData.get_spawn_transform(GameState.spawn_location_id)

	camera_rig = CameraRig.new()
	camera_rig.name = "CameraRig"
	add_child(camera_rig)
	camera_rig.attach_to_vehicle(vehicle)

	hud = Phase1HUD.new()
	hud.name = "Phase1HUD"
	add_child(hud)

	vehicle.telemetry_updated.connect(hud.update_telemetry)
	camera_rig.camera_mode_changed.connect(_on_camera_mode_changed)
	hud.update_camera_mode(camera_rig.get_mode_name())
	hud.update_telemetry(vehicle.get_telemetry())

	# Phase 3: AI traffic, routes, passengers & challenges
	traffic_manager = TrafficManager.new()
	traffic_manager.name = "TrafficManager"
	add_child(traffic_manager)
	traffic_manager.setup(world.get_road_curve(), vehicle)

	route_manager = RouteManager.new()
	route_manager.name = "RouteManager"
	add_child(route_manager)

	passenger_system = PassengerSystem.new()
	passenger_system.name = "PassengerSystem"
	add_child(passenger_system)
	passenger_system.setup(route_manager, vehicle)

	challenge_manager = ChallengeManager.new()
	challenge_manager.name = "ChallengeManager"
	add_child(challenge_manager)
	challenge_manager.setup(route_manager, passenger_system, vehicle)


func _unhandled_input(event: InputEvent) -> void:
	if event.is_action_pressed("vehicle_switch"):
		cycle_vehicle()


func cycle_vehicle() -> void:
	var fleet: PackedStringArray = VehicleSpecs.get_fleet_order()
	var idx: int = fleet.find(vehicle.vehicle_id)
	var next_id: String = fleet[(idx + 1) % fleet.size()]
	switch_vehicle(next_id)


func switch_vehicle(vehicle_id: String) -> void:
	if vehicle == null or not is_instance_valid(vehicle):
		return

	# Preserve current XZ position & yaw heading, clamped safely above the road surface
	var cur_pos: Vector3 = vehicle.global_position
	var fwd: Vector3 = -vehicle.global_transform.basis.z
	fwd.y = 0.0
	if fwd.length_squared() < 0.001:
		fwd = Vector3.FORWARD
	else:
		fwd = fwd.normalized()

	var safe_y: float = maxf(cur_pos.y, 0.14)
	if world != null:
		var space_state: PhysicsDirectSpaceState3D = get_world_3d().direct_space_state
		if space_state != null:
			var query := PhysicsRayQueryParameters3D.create(
				Vector3(cur_pos.x, cur_pos.y + 3.0, cur_pos.z),
				Vector3(cur_pos.x, cur_pos.y - 4.0, cur_pos.z)
			)
			query.exclude = [vehicle.get_rid()]
			var hit: Dictionary = space_state.intersect_ray(query)
			if not hit.is_empty():
				safe_y = (hit["position"] as Vector3).y + 0.14

	var new_basis: Basis = Basis.looking_at(fwd, Vector3.UP)
	vehicle.linear_velocity = Vector3.ZERO
	vehicle.angular_velocity = Vector3.ZERO
	vehicle.setup_vehicle(vehicle_id)
	vehicle.global_transform = Transform3D(new_basis, Vector3(cur_pos.x, safe_y, cur_pos.z))

	GameState.selected_vehicle_id = vehicle_id
	if camera_rig != null:
		camera_rig.attach_to_vehicle(vehicle)
	if hud != null:
		hud.update_telemetry(vehicle.get_telemetry())
	if traffic_manager != null:
		traffic_manager.set_player(vehicle)
	if passenger_system != null:
		passenger_system.set_player(vehicle)
	if challenge_manager != null:
		challenge_manager.player = vehicle


func _on_camera_mode_changed(_idx: int, mode_name: String) -> void:
	if hud != null:
		hud.update_camera_mode(mode_name)


func _process(delta: float) -> void:
	if world != null and vehicle != null and hud != null:
		var lm: Dictionary = world.get_nearest_landmark(vehicle.global_position)
		var curve: Curve3D = world.get_road_curve()
		var dist_m: float = maxf(0.0, curve.get_closest_offset(vehicle.global_position) - 120.0)
		hud.update_location(lm, dist_m)

		_route_hud_accum += delta
		if _route_hud_accum >= 0.15 and passenger_system != null:
			_route_hud_accum = 0.0
			hud.update_route_status(passenger_system.get_route_status())
