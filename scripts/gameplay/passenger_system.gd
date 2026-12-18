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

var _beacon_ring: MeshInstance3D
var _beacon_shaft: MeshInstance3D
var _beacon_arrow: MeshInstance3D
var _beacon_mat: StandardMaterial3D
var _waiting_group: Node3D
var _passenger_figures: Array[Node3D] = []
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
	_beacon_mat = StandardMaterial3D.new()
	_beacon_mat.albedo_color = Color(0.1, 0.85, 1.0, 0.65)
	_beacon_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	_beacon_mat.emission_enabled = true
	_beacon_mat.emission = Color(0.15, 0.85, 1.0)
	_beacon_mat.emission_energy_multiplier = 2.2
	_beacon_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED

	# Glowing cyan bus-bay ring
	_beacon_ring = MeshInstance3D.new()
	_beacon_ring.name = "BusBayBeaconRing"
	var torus := TorusMesh.new()
	torus.inner_radius = 0.28
	torus.outer_radius = 4.6
	torus.rings = 48
	torus.ring_segments = 10
	_beacon_ring.mesh = torus
	_beacon_ring.material_override = _beacon_mat
	add_child(_beacon_ring)

	# Vertical holographic light shaft
	_beacon_shaft = MeshInstance3D.new()
	_beacon_shaft.name = "BusBayLightShaft"
	var cyl := CylinderMesh.new()
	cyl.top_radius = 0.22
	cyl.bottom_radius = 0.38
	cyl.height = 6.4
	cyl.radial_segments = 16
	_beacon_shaft.mesh = cyl
	var shaft_mat: StandardMaterial3D = _beacon_mat.duplicate() as StandardMaterial3D
	shaft_mat.albedo_color = Color(0.2, 0.8, 1.0, 0.07)
	shaft_mat.emission_energy_multiplier = 0.45
	_beacon_shaft.material_override = shaft_mat
	add_child(_beacon_shaft)

	# Floating gold arrow marker
	_beacon_arrow = MeshInstance3D.new()
	_beacon_arrow.name = "BusBayArrow"
	var prism := PrismMesh.new()
	prism.size = Vector3(1.1, 0.8, 1.1)
	_beacon_arrow.mesh = prism
	var arrow_mat := StandardMaterial3D.new()
	arrow_mat.albedo_color = Color(1.0, 0.78, 0.15)
	arrow_mat.emission_enabled = true
	arrow_mat.emission = Color(1.0, 0.72, 0.1)
	arrow_mat.emission_energy_multiplier = 2.6
	_beacon_arrow.material_override = arrow_mat
	_beacon_arrow.rotation.x = PI
	add_child(_beacon_arrow)


func _build_waiting_group() -> void:
	_waiting_group = Node3D.new()
	_waiting_group.name = "WaitingPassengers"
	add_child(_waiting_group)


func _make_passenger_figure(seed_val: int) -> Node3D:
	# Original low-poly Sri Lankan waiting passenger: head, torso, arms, legs.
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_val
	var root := Node3D.new()
	root.name = "Passenger"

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
	return root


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
		return

	# Position beacon around the stop trigger zone
	var trigger: Vector3 = stop.get("trigger_pos", Vector3.ZERO) as Vector3
	_beacon_ring.visible = true
	_beacon_shaft.visible = true
	_beacon_arrow.visible = true
	_beacon_ring.position = trigger + Vector3(0.0, 0.12, 0.0)
	_beacon_shaft.position = trigger + Vector3(0.0, 3.5, 0.0)
	_beacon_arrow.position = trigger + Vector3(0.0, 5.6, 0.0)
	_last_stop_id = str(stop.get("id", ""))

	# Cluster waiting passengers at the shelter position
	for fig: Node3D in _passenger_figures:
		if is_instance_valid(fig):
			fig.queue_free()
	_passenger_figures.clear()

	var shelter: Vector3 = stop.get("shelter_pos", trigger) as Vector3
	var fwd: Vector3 = stop.get("forward", Vector3.FORWARD) as Vector3
	var count: int = 3 + (abs(hash(_last_stop_id)) % 3)
	if str(stop.get("job_phase", "")) == "dropoff":
		count = 0
	for i: int in range(count):
		var fig: Node3D = _make_passenger_figure(hash(_last_stop_id) + i * 77)
		var spread: Vector3 = fwd * (float(i) * 0.9 - 1.0) + Vector3(0, 0, (float(i % 2) - 0.5) * 0.5)
		fig.position = shelter + spread + Vector3(0.0, 0.0, 0.0)
		fig.rotation.y = atan2(-fwd.x, -fwd.z) + PI + randf_range(-0.4, 0.4)
		_waiting_group.add_child(fig)
		_passenger_figures.append(fig)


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
	var pulse: float = 1.0 + sin(_pulse_time * 2.6) * 0.07
	_beacon_ring.scale = Vector3(pulse, 1.0, pulse)
	_beacon_arrow.position.y = 5.6 + sin(_pulse_time * 2.1) * 0.35
	_beacon_arrow.rotation.y = _pulse_time * 1.4

	# Turn ring gold/green when the player is correctly positioned
	var correctly_positioned: bool = false
	if player != null and is_instance_valid(player) and route_manager != null:
		var stop: Dictionary = route_manager.get_current_stop()
		if not stop.is_empty():
			var trigger: Vector3 = stop.get("trigger_pos", Vector3.ZERO) as Vector3
			correctly_positioned = player.global_position.distance_to(trigger) < TRIGGER_RADIUS and player.speed_kmh < 4.5
	if correctly_positioned:
		_beacon_mat.emission = Color(0.3, 1.0, 0.35)
		_beacon_mat.albedo_color = Color(0.3, 1.0, 0.4, 0.7)
	else:
		_beacon_mat.emission = Color(0.15, 0.85, 1.0)
		_beacon_mat.albedo_color = Color(0.1, 0.85, 1.0, 0.65)


func _animate_passengers(_delta: float) -> void:
	# Gentle idle sway on waiting figures
	for i: int in range(_passenger_figures.size()):
		var fig: Node3D = _passenger_figures[i]
		if is_instance_valid(fig) and fig not in _boarding_passengers:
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
		for k: int in range(alight_count):
			var fig: Node3D = _make_passenger_figure(hash(_last_stop_id) * 3 + k * 131 + 17)
			fig.position = door_pos + Vector3(0.0, 0.0, 0.0)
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
