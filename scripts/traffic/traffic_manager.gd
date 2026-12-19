class_name TrafficManager
extends Node3D

## Spawns and orchestrates exactly 28 left-hand Sri Lankan AI vehicles along the
## Colombo-Negombo A3, traffic lights at major junctions and the Ja-Ela railway
## crossing. Exposes get_nearby_vehicle_positions() for the Phase 4 minimap.

const MODELS: Dictionary = {
	"prius": {"path": "res://assets/models/traffic/toyota_prius.glb", "len": 4.48, "wid": 1.76, "speed": 52.0, "edge": 0.0},
	"alto": {"path": "res://assets/models/traffic/suzuki_alto.glb", "len": 3.40, "wid": 1.48, "speed": 46.0, "edge": 0.4},
	"hiace": {"path": "res://assets/models/traffic/toyota_hiace.glb", "len": 4.70, "wid": 1.70, "speed": 48.0, "edge": 0.1},
	"lorry": {"path": "res://assets/models/traffic/lorry_truck.glb", "len": 6.20, "wid": 2.15, "speed": 34.0, "edge": 0.3},
	"motorcycle": {"path": "res://assets/models/traffic/motorcycle.glb", "len": 2.05, "wid": 0.72, "speed": 55.0, "edge": 1.9},
	"tuktuk": {"path": "res://assets/models/vehicles/mint_auto_rickshaw.glb", "len": 2.54, "wid": 1.38, "speed": 38.0, "edge": 1.6},
	"sltb": {"path": "res://assets/models/traffic/sltb_city_bus.glb", "len": 9.75, "wid": 2.38, "speed": 44.0, "edge": 0.0},
	"custom_bus": {"path": "res://assets/models/vehicles/emerald_express_bus.glb", "len": 10.40, "wid": 2.44, "speed": 47.0, "edge": 0.0},
	"classic": {"path": "res://assets/models/traffic/classic_indian_sedan.glb", "len": 4.35, "wid": 1.70, "speed": 49.0, "edge": 0.0},
}

# Deterministic spawn table: [model_key, direction_sign, approximate curve offset]
# Density weighted toward Colombo Fort/Pettah (offsets ~450-1000).
# Exactly 28 normal-gameplay vehicles, preserving the Phase 3 fleet-size
# contract while concentrating the Round-6 classic/near-corridor additions at
# Fort/Pettah.  Distant chainages still seed the long A3 corridor; the evidence
# recorder deterministically repositions a subset without adding extra vehicles.
const SPAWN_TABLE: Array = [
	["prius", 1, 200.0], ["alto", 1, 575.0], ["hiace", 1, 430.0], ["motorcycle", 1, 480.0],
	["tuktuk", 1, 492.0], ["prius", 1, 610.0], ["sltb", 1, 700.0], ["alto", 1, 2900.0],
	["lorry", 1, 900.0], ["motorcycle", 1, 655.0], ["custom_bus", 1, 3300.0], ["classic", 1, 455.0],
	["tuktuk", 1, 1600.0], ["hiace", 1, 2000.0],
	["prius", -1, 260.0], ["tuktuk", -1, 420.0], ["alto", -1, 675.0], ["hiace", -1, 640.0],
	["motorcycle", -1, 760.0], ["sltb", -1, 880.0], ["lorry", -1, 1100.0], ["prius", -1, 470.0],
	["alto", -1, 2100.0], ["motorcycle", -1, 3100.0], ["hiace", -1, 690.0], ["classic", -1, 445.0],
	["motorcycle", -1, 505.0], ["tuktuk", -1, 590.0],
]

var vehicles: Array[TrafficVehicle] = []
var traffic_lights: Array[TrafficLight] = []
var railway: RailwayCrossing = null

var _curve: Curve3D = null
var _player: Node3D = null
var _bus_stops: Array[Dictionary] = []


func setup(world_curve: Curve3D, player_vehicle: Node3D) -> void:
	_curve = world_curve
	_player = player_vehicle
	_bus_stops = ColomboNegomboData.get_bus_stops()
	_spawn_traffic_lights()
	_spawn_railway_crossing()
	_spawn_vehicles()


func set_player(player_vehicle: Node3D) -> void:
	_player = player_vehicle


func _spawn_traffic_lights() -> void:
	var infos: Array[Dictionary] = ColomboNegomboData.get_traffic_light_positions()
	var phase: float = 0.0
	for info: Dictionary in infos:
		var tl: TrafficLight = TrafficLight.create_light(info, phase)
		add_child(tl)
		traffic_lights.append(tl)
		phase += 7.3 # desynchronise junctions


func _spawn_railway_crossing() -> void:
	var center: Vector3 = ColomboNegomboData.get_railway_crossing_pos()
	var offset: float = _curve.get_closest_offset(center)
	var xf: Transform3D = _curve.sample_baked_with_rotation(offset, true)
	var fwd: Vector3 = (-xf.basis.z).normalized()
	railway = RailwayCrossing.create_crossing(center, fwd, offset)
	add_child(railway)


func _spawn_vehicles() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 42077
	for entry: Array in SPAWN_TABLE:
		var key: String = str(entry[0])
		var meta: Dictionary = MODELS[key]
		var tv := TrafficVehicle.new()
		tv.name = "AI_%s_%d" % [key, vehicles.size()]
		add_child(tv)
		var jittered_offset: float = float(entry[2]) + rng.randf_range(-18.0, 18.0)
		tv.setup(
			self, _curve, str(meta["path"]), int(entry[1]), jittered_offset,
			float(meta["speed"]), float(meta["len"]), float(meta["wid"]), float(meta["edge"])
		)
		tv.is_bus = key in ["sltb", "custom_bus"]
		tv.can_filter = key in ["motorcycle", "tuktuk"]
		tv.current_speed_kmh = float(meta["speed"]) * 0.6
		vehicles.append(tv)


func find_clear_recycle_offset(tv: TrafficVehicle) -> float:
	# Manager-mediated endpoint re-entry search. Vehicles used to reappear at a
	# fixed 14 m / end-14 m curve coordinate after a fixed pause, which could
	# eventually superimpose multiple recycled vehicles or drop one directly on
	# top of the player. Scan progressively deeper slots with deterministic jitter
	# and require longitudinal clearance from active same-direction traffic plus
	# the player before TrafficVehicle re-enables visibility/collision.
	if tv == null or _curve == null:
		return -1.0
	var curve_len: float = _curve.get_baked_length()
	var entry_base: float = 14.0 if tv.direction_sign > 0 else curve_len - 14.0
	var search_sign: float = float(tv.direction_sign)
	for step: int in range(24):
		var pseudo_jitter: float = fmod(float(tv.get_instance_id() % 89) * 0.071 + float(step) * 0.43, 4.6) - 2.3
		var candidate: float = entry_base + search_sign * (float(step) * 7.0 + pseudo_jitter)
		if candidate < 7.0 or candidate > curve_len - 7.0:
			continue
		if _is_recycle_slot_clear(tv, candidate):
			return candidate
	return -1.0


func _is_recycle_slot_clear(tv: TrafficVehicle, candidate_offset: float) -> bool:
	for other: TrafficVehicle in vehicles:
		if other == tv or not is_instance_valid(other):
			continue
		# Hidden depot vehicles have collision disabled and will themselves perform
		# this same manager-mediated scan before re-entry, so only active/visible
		# vehicles reserve physical space.
		if not other.visible:
			continue
		if other.direction_sign != tv.direction_sign:
			continue
		var longitudinal_gap: float = absf(other.curve_offset - candidate_offset) - (other.length_m + tv.length_m) * 0.5
		var lateral_gap: float = absf(other._lateral - tv._base_lateral())
		if longitudinal_gap < 9.0 and lateral_gap < 3.2:
			return false

	if _player != null and is_instance_valid(_player):
		var p_off: float = _curve.get_closest_offset(_player.global_position)
		if absf(p_off - candidate_offset) < tv.length_m * 0.5 + 16.0:
			var xf: Transform3D = _curve.sample_baked_with_rotation(candidate_offset, true)
			var right_v: Vector3 = xf.basis.x.normalized()
			var player_lat: float = (_player.global_position - xf.origin).dot(right_v)
			if absf(player_lat - tv._base_lateral()) < 3.8:
				return false
	return true


# === Queries used by TrafficVehicle ===

func scan_ahead(tv: TrafficVehicle, scan_dist: float) -> Dictionary:
	# Nearest vehicle ahead in the same direction lane, plus the player vehicle.
	var best_gap: float = 9999.0
	var best_speed: float = 0.0
	var blocked: bool = false
	var slow_lead: bool = false

	for other: TrafficVehicle in vehicles:
		if other == tv or other.direction_sign != tv.direction_sign:
			continue
		var d: float = (other.curve_offset - tv.curve_offset) * float(tv.direction_sign)
		if d <= 0.0 or d > scan_dist:
			continue
		var lateral_close: bool = absf(other._lateral - tv._lateral) < 2.6
		if not lateral_close:
			continue
		var gap: float = d - (other.length_m + tv.length_m) * 0.5
		if gap < best_gap:
			best_gap = gap
			best_speed = other.current_speed_kmh
			blocked = true
			slow_lead = other.current_speed_kmh < tv.base_speed_kmh * 0.62

	# Player vehicle as high-priority obstacle
	if _player != null and is_instance_valid(_player):
		var p_gap: float = _player_gap(tv, scan_dist)
		if p_gap >= 0.0 and p_gap < best_gap:
			best_gap = p_gap
			var p_speed: float = 0.0
			if _player is VehicleController:
				p_speed = (_player as VehicleController).speed_kmh
			best_speed = p_speed
			blocked = true
			slow_lead = false

	return {"blocked": blocked, "gap_m": best_gap, "speed_kmh": best_speed, "slow_lead": slow_lead}


func _player_gap(tv: TrafficVehicle, scan_dist: float) -> float:
	# Project the player onto the curve; only relevant when roughly ahead in our lane.
	var ppos: Vector3 = _player.global_position
	var tv_pos: Vector3 = tv.global_position
	if ppos.distance_to(tv_pos) > scan_dist + 12.0:
		return -1.0
	var p_off: float = _curve.get_closest_offset(ppos)
	var d: float = (p_off - tv.curve_offset) * float(tv.direction_sign)
	if d <= 0.5 or d > scan_dist:
		return -1.0
	# Check lateral alignment: player roughly in same lane
	var xf: Transform3D = _curve.sample_baked_with_rotation(p_off, true)
	var right_v: Vector3 = xf.basis.x.normalized()
	var p_lat: float = (ppos - xf.origin).dot(right_v)
	if absf(p_lat - tv._lateral) > 3.0:
		return -1.0

	# High-priority braking must respect the player's REAL forward direction and
	# vehicle length, not a one-size-fits-all allowance: a stationary 10.5 m bus
	# broadside across the lane needs very different clearance to a 2.5 m tuk-tuk
	# driving straight.  Measure the collision footprint from the live vehicle
	# spec and project it along the road direction using the player's heading —
	# the effective longitudinal extent shrinks to the vehicle WIDTH when the
	# player is perpendicular (e.g. mid-U-turn) and grows to the full bus length
	# when aligned with the carriageway.
	var player_half_len: float = 2.5
	var player_half_wid: float = 1.0
	var player_fwd: Vector3 = Vector3.FORWARD
	var player_speed_kmh: float = 0.0
	if _player is VehicleController:
		var vc: VehicleController = _player as VehicleController
		var csz: Vector3 = vc.spec.get("collision_size", Vector3(1.8, 2.0, 5.0)) as Vector3
		player_half_len = csz.z * 0.5
		player_half_wid = csz.x * 0.5
		player_fwd = -vc.global_transform.basis.z
		player_speed_kmh = vc.speed_kmh
	else:
		player_fwd = -_player.global_transform.basis.z
	player_fwd.y = 0.0
	if player_fwd.length_squared() < 0.001:
		player_fwd = Vector3.FORWARD
	else:
		player_fwd = player_fwd.normalized()
	var road_fwd: Vector3 = (-xf.basis.z).normalized() * float(tv.direction_sign)
	road_fwd.y = 0.0
	road_fwd = road_fwd.normalized()
	var align: float = clampf(absf(player_fwd.dot(road_fwd)), 0.0, 1.0)
	var effective_half: float = lerpf(player_half_wid, player_half_len, align)

	# A player still rolling forward eats into the gap: extend the required
	# clearance by their instantaneous stopping roll-out so a 10 m bus braking
	# ahead of AI is never clipped at the tail.
	var roll_ahead: float = 0.0
	if player_fwd.dot(road_fwd) > 0.2:
		roll_ahead = clampf(player_speed_kmh / 3.6 * 0.45, 0.0, 6.0)

	return maxf(0.0, d - tv.length_m * 0.5 - effective_half - roll_ahead - 1.0)


func is_opposite_lane_clear(tv: TrafficVehicle, rear_margin: float = -20.0, front_margin: float = 55.0) -> bool:
	for other: TrafficVehicle in vehicles:
		if other.direction_sign == tv.direction_sign:
			continue
		if not other.visible:
			continue
		var d: float = (other.curve_offset - tv.curve_offset) * float(tv.direction_sign)
		# Closing-speed aware corridor: fast oncoming traffic effectively enters
		# the passing corridor sooner, so scale the forward margin with its speed.
		var dynamic_front: float = front_margin + maxf(0.0, other.current_speed_kmh - 30.0) * 0.45
		if d > rear_margin and d < dynamic_front:
			return false
	if _player != null and is_instance_valid(_player):
		var p_off: float = _curve.get_closest_offset(_player.global_position)
		var pd: float = (p_off - tv.curve_offset) * float(tv.direction_sign)
		var p_front: float = front_margin * 0.82
		if _player is VehicleController:
			p_front += clampf((_player as VehicleController).speed_kmh, 0.0, 90.0) * 0.4
		if pd > -15.0 and pd < p_front:
			# Player could be in either lane; be conservative
			return false
	return true


func red_light_stop_distance(tv: TrafficVehicle) -> float:
	# Returns distance to stop line if a red/amber light applies ahead, else -1.
	var best: float = -1.0
	for tl: TrafficLight in traffic_lights:
		if not tl.is_stop_required():
			continue
		var stop_offset: float = tl.get_stop_curve_offset(tv.direction_sign)
		var d: float = (stop_offset - tv.curve_offset) * float(tv.direction_sign)
		if d > 1.0 and d < 60.0:
			if best < 0.0 or d < best:
				best = d
	return best


func railway_stop_distance(tv: TrafficVehicle) -> float:
	if railway == null or not is_instance_valid(railway):
		return -1.0
	if not railway.is_blocking():
		return -1.0
	var d: float = (railway.curve_offset - tv.curve_offset) * float(tv.direction_sign)
	if d > 1.0 and d < 80.0:
		return d
	return -1.0


func bus_stop_pullin_distance(tv: TrafficVehicle) -> float:
	for stop: Dictionary in _bus_stops:
		var d: float = (float(stop["curve_offset"]) - tv.curve_offset) * float(tv.direction_sign)
		if d > 0.0 and d < 26.0:
			return d
	return -1.0


# === Phase 4 minimap dependency ===

func get_nearby_vehicle_positions(center: Vector3 = Vector3.ZERO, radius: float = 250.0) -> Array[Vector3]:
	# Positions are ALWAYS radius-filtered around `center` — including legitimate
	# queries centered at/near the world origin. There is no Vector3.ZERO sentinel:
	# callers that genuinely want every AI vehicle regardless of distance pass
	# radius <= 0.0 (documented opt-out), never an implicit magic position.
	var result: Array[Vector3] = []
	var use_filter: bool = radius > 0.0
	for tv: TrafficVehicle in vehicles:
		if not is_instance_valid(tv):
			continue
		if use_filter and tv.global_position.distance_to(center) > radius:
			continue
		result.append(tv.global_position)
	return result
