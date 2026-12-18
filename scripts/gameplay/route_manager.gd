class_name RouteManager
extends Node3D

## Authentic Sri Lankan bus routes: resolves ordered stops from ColomboNegomboData,
## tracks progress, awards completion bonuses and exposes route state for the HUD.

signal route_started(route_id: String)
signal stop_reached(stop_id: String)
signal passengers_processed(stop_id: String, boarded: int, alighted: int, fare_lkr: int)
signal route_completed(route_id: String, reward_lkr: int)

const EXTRA_ROUTES: Dictionary = {
	"tuktuk_local": {
		"id": "tuktuk_local",
		"number": "TUK",
		"name": "Tuk-Tuk Local Meter Hire",
		"operator": "Colombo Meter Taxi",
		"stops": ["stop_galle_face", "stop_fort", "stop_pettah", "stop_wattala", "stop_ja_ela"],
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
	route_started.emit(route_id)


func _rebuild_stops() -> void:
	stops.clear()
	var all_stops: Array[Dictionary] = ColomboNegomboData.get_bus_stops()
	var by_id: Dictionary = {}
	for s: Dictionary in all_stops:
		by_id[str(s["id"])] = s
	for sid: String in route_def.get("stops", []):
		if by_id.has(sid):
			stops.append((by_id[sid] as Dictionary).duplicate(true))


func get_current_stop() -> Dictionary:
	if stops.is_empty() or current_stop_index >= stops.size():
		return {}
	return stops[current_stop_index]


func advance_stop() -> void:
	if stops.is_empty():
		return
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
	# "Route 187: Colombo Fort - Katunayake Airport" -> strip prefix
	var parts: PackedStringArray = rname.split(":")
	if parts.size() > 1:
		return parts[1].strip_edges()
	return rname
