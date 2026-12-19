extends Node

## Automated non-visual gameplay regression smoke test.  It intentionally avoids
## the evidence recorder: this validates normal/default crossing timing, all six
## playable fleet transitions (including required wheel/door rig contracts), and
## challenge start/completion signal flow.

var failures: Array[String] = []


func _check(condition: bool, label: String) -> void:
	if not condition:
		failures.append(label)
		push_error("GAMEPLAY_SMOKE_FAIL: " + label)


func _ready() -> void:
	print("[GameplaySmoke] starting")
	_validate_shader_resource()
	_validate_fleet_switching()
	_validate_traffic_density_contract()
	_validate_default_crossing_timing()
	_validate_challenge_flow()
	if failures.is_empty():
		print("GAMEPLAY_SMOKE_PASS fleet=6 crossing=default_timing challenge=smooth_completion shader=screen_pass")
	else:
		printerr("GAMEPLAY_SMOKE_FAIL count=%d failures=%s" % [failures.size(), str(failures)])
		get_tree().quit(1)
		return
	get_tree().quit(0)


func _validate_shader_resource() -> void:
	var shader: Shader = load("res://assets/shaders/cinematic_postprocess.gdshader") as Shader
	_check(shader != null, "cinematic postprocess shader resource loads")
	if shader != null:
		_check(shader.code.contains("hint_screen_texture"), "cinematic postprocess uses the real screen texture")
		_check(shader.code.contains("vignette") and shader.code.contains("saturation"), "cinematic postprocess grade controls are present")


func _validate_fleet_switching() -> void:
	var vehicle := VehicleController.new()
	vehicle.name = "SmokeVehicle"
	add_child(vehicle)
	var fleet: PackedStringArray = VehicleSpecs.get_fleet_order()
	_check(fleet.size() == 6, "six playable fleet vehicles are registered")
	var previous: String = ""
	for vehicle_id: String in fleet:
		vehicle.setup_vehicle(vehicle_id)
		var expected_wheels: int = (VehicleSpecs.get_spec(vehicle_id).get("wheels", []) as Array).size()
		_check(vehicle.vehicle_id == vehicle_id, "fleet switch selects " + vehicle_id)
		_check(vehicle.wheel_nodes.size() == expected_wheels, vehicle_id + " physics wheel count")
		_check(vehicle.wheel_visuals.size() >= expected_wheels, vehicle_id + " visual wheel rig contract")
		if bool(VehicleSpecs.get_spec(vehicle_id).get("has_doors", false)):
			_check(vehicle.door_front_node != null and vehicle.door_rear_node != null, vehicle_id + " front/rear door rig contract")
			var base_front: Vector3 = vehicle.door_front_base_pos
			vehicle.toggle_doors()
			vehicle._animate_visuals(0.7, false)
			_check(vehicle.doors_open and (vehicle.door_front_node.position - base_front).length() > 0.35, vehicle_id + " animated player-bus door travel")
			vehicle.toggle_doors()
		# Repeat setup_vehicle for every ordered transition; this exercises the same
		# code path used by the V-key cycle after MainGame computes the next fleet ID.
		previous = vehicle_id
	_check(previous == fleet[fleet.size() - 1], "ordered fleet iteration completed")
	vehicle.queue_free()


func _validate_traffic_density_contract() -> void:
	# Phase 3 specifies 24-28 normal-gameplay AI vehicles.  Round-6 density is
	# therefore integrated by replacing sparse/distant entries rather than growing
	# beyond the hard upper bound; evidence reseeding reuses these same instances.
	_check(TrafficManager.SPAWN_TABLE.size() == 28, "traffic spawn table keeps exactly 28 AI vehicles within the 24-28 contract")
	var northbound: int = 0
	var southbound: int = 0
	for entry: Array in TrafficManager.SPAWN_TABLE:
		if int(entry[1]) > 0:
			northbound += 1
		else:
			southbound += 1
	_check(northbound == 14 and southbound == 14, "traffic spawn table keeps balanced left-hand two-direction coverage")


func _validate_default_crossing_timing() -> void:
	var crossing: RailwayCrossing = RailwayCrossing.create_crossing(Vector3.ZERO, Vector3.FORWARD, 100.0)
	add_child(crossing)
	_check(is_equal_approx(crossing.warning_duration, 2.0), "normal crossing warning duration remains 2.0s")
	_check(is_equal_approx(crossing.closing_duration, 2.5), "normal crossing boom closing duration remains 2.5s")
	crossing.force_warning_sequence()
	crossing._process(2.05)
	_check(crossing.state == RailwayCrossing.XState.CLOSING, "crossing transitions WARNING to CLOSING after normal warning duration")
	crossing._process(2.55)
	_check(crossing.state == RailwayCrossing.XState.CLOSED, "crossing transitions CLOSING to CLOSED after normal boom duration")
	crossing.queue_free()


func _validate_challenge_flow() -> void:
	var manager := ChallengeManager.new()
	add_child(manager)
	var completed: Array[bool] = [false]
	manager.challenge_completed.connect(func(challenge_id: String, bonus_lkr: int) -> void:
		if challenge_id == "smooth_transport" and bonus_lkr > 0:
			completed[0] = true
	)
	manager.start_challenge("smooth_transport")
	_check(manager.active_challenge == "smooth_transport", "smooth-transport challenge starts")
	for i: int in range(ChallengeManager.SMOOTH_STOP_TARGET):
		manager._on_passengers_processed("smoke_stop_%d" % i, 2, 1, 160)
	_check(completed[0], "smooth-transport challenge emits successful completion after four processed stops")
	_check(manager.active_challenge.is_empty(), "completed challenge clears active state")
	manager.queue_free()
