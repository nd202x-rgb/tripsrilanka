class_name RouteManager
extends Node3D

## Authentic Sri Lankan bus routes plus true point-to-point metered tuk-tuk hires.
## Resolves canonical ColomboNegomboData bus stops, tracks progress, emits the
## public route contract and exposes HUD-ready route state.

signal route_started(route_id: String)
signal stop_reached(stop_id: String)
signal passengers_processed(stop_id: String, boarded: int, alighted: int, fare_lkr: int)
signal route_completed(route_id: String, reward_lkr: int)

const TUKTUK_JOB_DEFS: Array[Dictionary] = [
	{"pickup": "stop_fort", "dropoff": "stop_pettah", "label": "Fort Station → Pettah Market"},
	{"pickup": "stop_pettah", "dropoff": "stop_galle_face", "label": "Pettah → Galle Face Hotel"},
	{"pickup": "stop_wattala", "dropoff": "stop_ja_ela", "label": "Wattala Junction → Ja-Ela Town"},
	{"pickup": "stop_ja_ela", "dropoff": "stop_negombo", "label": "Ja-Ela → Negombo Beach"},
]

const EXTRA_ROUTES: Dictionary = {
	"tuktuk_local": {
		"id": "tuktuk_local",
		"number": "TUK",
		"name": "Tuk-Tuk Local Meter Hire: Colombo - Negombo Local Jobs",
		"operator": "Colombo Meter Taxi",
		"stops": [],
		"reward_lkr": 1200,
	},
}

var route_id: String = "route_187"
var route_def: Dictionary = {}
var stops: Array[Dictionary] = []
var current_stop_index: int = 0
var route_active: bool = false
var route_done: bool = false
var income_lkr: int = 0
var loop_routes: bool = true

var _last_reached_key: String = ""


func _ready() -> void:
	select_route(GameState.selected_route_id)


func select_route(rid: String) -> void:
	var all_routes: Dictionary = ColomboNegomboData.get_routes()
	if all_routes.has(rid):
		route_def = (all_routes[rid] as Dictionary).duplicate(true)
	elif EXTRA_ROUTES.has(rid):
		route_def = (EXTRA_ROUTES[rid] as Dictionary).duplicate(true)
	else:
		route_def = (all_routes.get("route_187", {}) as Dictionary).duplicate(true)
		rid = "route_187"
	route_id = rid
	_rebuild_stops()
	current_stop_index = 0
	route_done = false
	income_lkr = 0
	route_active = true
	_last_reached_key = ""
	route_started.emit(route_id)


func _rebuild_stops() -> void:
	stops.clear()
	var all_stops: Array[Dictionary] = ColomboNegomboData.get_bus_stops()
	var by_id: Dictionary = {}
	for s: Dictionary in all_stops:
		by_id[str(s["id"])] = s

	if route_id == "tuktuk_local":
		_build_tuktuk_job_stops(by_id)
		return

	for sid: String in route_def.get("stops", []):
		if by_id.has(sid):
			stops.append((by_id[sid] as Dictionary).duplicate(true))


func _build_tuktuk_job_stops(by_id: Dictionary) -> void:
	# Point-to-point metered hires use roadside pickup/dropoff landmarks rather
	# than treating bus bays as ordinary fixed bus stops.  Positions are nudged
	# off the bus-bay trigger so each job reads as a local street hire.
	for job_idx: int in range(TUKTUK_JOB_DEFS.size()):
		var job: Dictionary = TUKTUK_JOB_DEFS[job_idx]
		var pick_id: String = str(job["pickup"])
		var drop_id: String = str(job["dropoff"])
		if not by_id.has(pick_id) or not by_id.has(drop_id):
			continue
		var pbase: Dictionary = (by_id[pick_id] as Dictionary).duplicate(true)
		var dbase: Dictionary = (by_id[drop_id] as Dictionary).duplicate(true)
		var p_fwd: Vector3 = pbase.get("forward", Vector3.FORWARD) as Vector3
		var p_right: Vector3 = pbase.get("right", Vector3.RIGHT) as Vector3
		var d_fwd: Vector3 = dbase.get("forward", Vector3.FORWARD) as Vector3
		var d_right: Vector3 = dbase.get("right", Vector3.RIGHT) as Vector3

		var pickup_pos: Vector3 = (pbase["trigger_pos"] as Vector3) + p_fwd * 7.0 + p_right * 1.2
		var drop_pos: Vector3 = (dbase["trigger_pos"] as Vector3) - d_fwd * 9.0 + d_right * 1.4
		var trip_dist: float = maxf(120.0, pickup_pos.distance_to(drop_pos))
		var label: String = str(job.get("label", "Local Hire"))
		var est_fare: int = calculate_tuktuk_fare(trip_dist)

		stops.append({
			"id": "job%d_pickup" % job_idx,
			"name": "PICKUP %d: %s" % [job_idx + 1, label.split("→")[0].strip_edges()],
			"job_label": label,
			"job_phase": "pickup",
			"job_index": job_idx,
			"fare_lkr": 0,
			"estimated_fare_lkr": est_fare,
			"trip_distance_m": trip_dist,
			"trigger_pos": pickup_pos,
			"shelter_pos": pickup_pos + p_right * 1.8,
			"forward": p_fwd,
			"right": p_right,
			"curve_offset": float(pbase.get("curve_offset", 0.0)) + 7.0,
		})
		stops.append({
			"id": "job%d_dropoff" % job_idx,
			"name": "DROPOFF %d: %s" % [job_idx + 1, label.split("→")[-1].strip_edges()],
			"job_label": label,
			"job_phase": "dropoff",
			"job_index": job_idx,
			"fare_lkr": est_fare,
			"estimated_fare_lkr": est_fare,
			"trip_distance_m": trip_dist,
			"trigger_pos": drop_pos,
			"shelter_pos": drop_pos + d_right * 1.8,
			"forward": d_fwd,
			"right": d_right,
			"curve_offset": float(dbase.get("curve_offset", 0.0)) - 9.0,
		})


static func calculate_tuktuk_fare(distance_m: float) -> int:
	# Colombo meter-taxi style: Rs.100 flagfall then Rs.110/km, rounded to Rs.10.
	var km: float = maxf(0.0, distance_m / 1000.0)
	return int(round((100.0 + km * 110.0) / 10.0)) * 10


func get_current_stop() -> Dictionary:
	if stops.is_empty() or current_stop_index >= stops.size():
		return {}
	return stops[current_stop_index]


func mark_stop_reached(stop_id: String) -> void:
	var key: String = "%d:%s" % [current_stop_index, stop_id]
	if key == _last_reached_key:
		return
	_last_reached_key = key
	stop_reached.emit(stop_id)


func advance_stop() -> void:
	if stops.is_empty():
		return
	_last_reached_key = ""
	current_stop_index += 1
	if current_stop_index >= stops.size():
		var reward: int = int(route_def.get("reward_lkr", 2000))
		GameState.add_money(reward)
		income_lkr += reward
		GameState.completed_trips += 1
		route_completed.emit(route_id, reward)
		if loop_routes:
			current_stop_index = 0
		else:
			route_done = true
			route_active = false


func get_stop_distance(player_pos: Vector3) -> float:
	var stop: Dictionary = get_current_stop()
	if stop.is_empty():
		return -1.0
	return player_pos.distance_to(stop.get("trigger_pos", player_pos) as Vector3)


func get_route_number() -> String:
	return str(route_def.get("number", "187"))


func get_origin_destination() -> String:
	var rname: String = str(route_def.get("name", ""))
	var parts: PackedStringArray = rname.split(":")
	if parts.size() > 1:
		return parts[1].strip_edges()
	return rname
