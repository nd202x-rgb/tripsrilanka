class_name ColomboNegomboData
extends RefCounted

const ROAD_WIDTH: float = 14.0
const LANE_OFFSET: float = 3.5
const SIDEWALK_WIDTH: float = 2.6

# Core A3 Colombo - Negombo corridor waypoints (~3,800m continuous coastal & town highway)
const LANDMARK_WAYPOINTS: Array[Dictionary] = [
	{
		"id": "galle_face",
		"name": "Galle Face Green",
		"sinhala": "ගාලු මුවදොර",
		"pos": Vector3(0.0, 0.0, 0.0),
		"description": "Iconic oceanfront promenade beside the Indian Ocean",
		"zone": "coastal_city",
	},
	{
		"id": "fort",
		"name": "Colombo Fort",
		"sinhala": "කොළඹ කොටුව",
		"pos": Vector3(0.0, 0.0, -450.0),
		"description": "Historic Clock Tower, colonial arcades and commercial skyline",
		"zone": "downtown",
	},
	{
		"id": "pettah",
		"name": "Pettah Central Bus Stand",
		"sinhala": "පිටකොටුව",
		"pos": Vector3(120.0, 0.0, -900.0),
		"description": "Bustling market hub, SLTB & Private bus terminals, Red Mosque",
		"zone": "market",
	},
	{
		"id": "kelaniya",
		"name": "Kelaniya River Bridge",
		"sinhala": "කැලණි පාලම",
		"pos": Vector3(280.0, 2.0, -1450.0),
		"description": "Elevated bridge crossing the Kelani River along the A3",
		"zone": "bridge",
	},
	{
		"id": "wattala",
		"name": "Wattala Town",
		"sinhala": "වත්තල",
		"pos": Vector3(240.0, 1.0, -2000.0),
		"description": "Lively suburban commercial strip with bakeries and shops",
		"zone": "town",
	},
	{
		"id": "ja_ela",
		"name": "Ja-Ela Junction",
		"sinhala": "ජා-ඇල",
		"pos": Vector3(150.0, 1.0, -2550.0),
		"description": "Major town junction and Puttalam-line railway level crossing",
		"zone": "junction",
	},
	{
		"id": "katunayake",
		"name": "Katunayake BIA & E03 Toll",
		"sinhala": "කටුනායක",
		"pos": Vector3(40.0, 2.0, -3100.0),
		"description": "Bandaranaike International Airport access & E03 Expressway Plaza",
		"zone": "airport",
	},
	{
		"id": "negombo",
		"name": "Negombo Bus Stand & Beach",
		"sinhala": "මීගමුව",
		"pos": Vector3(-120.0, 0.0, -3700.0),
		"description": "Coastal fishing town, lagoon views and golden beach promenade",
		"zone": "coastal_town",
	},
]


static func get_road_waypoints() -> PackedVector3Array:
	var pts := PackedVector3Array()
	# Add a brief south lead-in behind Galle Face so the road doesn't end abruptly at spawn
	pts.append(Vector3(0.0, 0.0, 120.0))
	for item: Dictionary in LANDMARK_WAYPOINTS:
		pts.append(item["pos"] as Vector3)
	# Add a brief north runoff past Negombo Bus Stand
	pts.append(Vector3(-165.0, 0.0, -3840.0))
	return pts


static func build_road_curve() -> Curve3D:
	var curve := Curve3D.new()
	curve.bake_interval = 4.0
	var pts: PackedVector3Array = get_road_waypoints()
	var count: int = pts.size()
	for i: int in range(count):
		var p: Vector3 = pts[i]
		var prev_p: Vector3 = pts[max(i - 1, 0)]
		var next_p: Vector3 = pts[min(i + 1, count - 1)]
		var tangent: Vector3 = (next_p - prev_p).normalized()
		var handle_len: float = 0.0
		if i > 0 and i < count - 1:
			var dist_prev: float = p.distance_to(prev_p)
			var dist_next: float = p.distance_to(next_p)
			handle_len = minf(dist_prev, dist_next) * 0.25
		var in_handle: Vector3 = -tangent * handle_len
		var out_handle: Vector3 = tangent * handle_len
		# Keep vertical handles gentle so road pitch transitions stay smooth for VehicleBody3D
		in_handle.y *= 0.35
		out_handle.y *= 0.35
		curve.add_point(p, in_handle, out_handle)
	return curve


static func get_landmarks() -> Array[Dictionary]:
	var result: Array[Dictionary] = []
	for item: Dictionary in LANDMARK_WAYPOINTS:
		result.append(item.duplicate(true))
	return result


static func get_bus_stops() -> Array[Dictionary]:
	var curve: Curve3D = build_road_curve()
	var stops_meta: Array[Dictionary] = [
		{"id": "stop_galle_face", "location_id": "galle_face", "name": "Galle Face Promenade", "fare_lkr": 40, "pos": Vector3(0.0, 0.0, -35.0), "side": -1},
		{"id": "stop_fort", "location_id": "fort", "name": "Colombo Fort Station", "fare_lkr": 50, "pos": Vector3(0.0, 0.0, -450.0), "side": -1},
		{"id": "stop_pettah", "location_id": "pettah", "name": "Pettah Central Bus Stand", "fare_lkr": 60, "pos": Vector3(120.0, 0.0, -900.0), "side": -1},
		{"id": "stop_peliyagoda", "location_id": "kelaniya", "name": "Peliyagoda Bridge Junction", "fare_lkr": 75, "pos": Vector3(268.0, 1.6, -1620.0), "side": -1},
		{"id": "stop_wattala", "location_id": "wattala", "name": "Wattala Town Stand", "fare_lkr": 90, "pos": Vector3(240.0, 1.0, -2000.0), "side": -1},
		{"id": "stop_ja_ela", "location_id": "ja_ela", "name": "Ja-Ela Town Bus Stop", "fare_lkr": 110, "pos": Vector3(150.0, 1.0, -2520.0), "side": -1},
		{"id": "stop_katunayake", "location_id": "katunayake", "name": "Katunayake Airport Junction", "fare_lkr": 140, "pos": Vector3(40.0, 2.0, -3100.0), "side": -1},
		{"id": "stop_negombo", "location_id": "negombo", "name": "Negombo Central Bus Stand", "fare_lkr": 180, "pos": Vector3(-120.0, 0.0, -3700.0), "side": -1},
	]

	var result: Array[Dictionary] = []
	for s: Dictionary in stops_meta:
		var closest_offset: float = curve.get_closest_offset(s["pos"] as Vector3)
		var road_xform: Transform3D = curve.sample_baked_with_rotation(closest_offset, true)
		var right_vec: Vector3 = road_xform.basis.x.normalized()
		var side_sign: float = float(s["side"])
		# Place bay on the left edge of the road (Sri Lanka left-hand traffic)
		var bay_pos: Vector3 = road_xform.origin + right_vec * (side_sign * (ROAD_WIDTH * 0.5 + 1.8))
		var stop_trigger_pos: Vector3 = road_xform.origin + right_vec * (side_sign * (ROAD_WIDTH * 0.5 - 2.0))
		result.append({
			"id": s["id"],
			"location_id": s["location_id"],
			"name": s["name"],
			"fare_lkr": s["fare_lkr"],
			"road_pos": road_xform.origin,
			"trigger_pos": stop_trigger_pos,
			"shelter_pos": bay_pos,
			"forward": (-road_xform.basis.z).normalized(),
			"right": right_vec,
			"curve_offset": closest_offset,
		})
	return result


static func get_traffic_light_positions() -> Array[Dictionary]:
	var curve: Curve3D = build_road_curve()
	var targets: Array[Dictionary] = [
		{"id": "tl_fort", "name": "Colombo Fort Clock Tower", "approx_pos": Vector3(0.0, 0.0, -420.0)},
		{"id": "tl_pettah", "name": "Pettah Bastian Mawatha", "approx_pos": Vector3(110.0, 0.0, -860.0)},
		{"id": "tl_wattala", "name": "Wattala Town Junction", "approx_pos": Vector3(242.0, 1.0, -1965.0)},
		{"id": "tl_ja_ela", "name": "Ja-Ela Main Junction", "approx_pos": Vector3(154.0, 1.0, -2505.0)},
		{"id": "tl_katunayake", "name": "Katunayake Airport Access", "approx_pos": Vector3(45.0, 2.0, -3060.0)},
		{"id": "tl_negombo", "name": "Negombo Town Entry", "approx_pos": Vector3(-100.0, 0.0, -3640.0)},
	]

	var result: Array[Dictionary] = []
	for t: Dictionary in targets:
		var offset: float = curve.get_closest_offset(t["approx_pos"] as Vector3)
		var xf: Transform3D = curve.sample_baked_with_rotation(offset, true)
		var right_vec: Vector3 = xf.basis.x.normalized()
		var pole_pos: Vector3 = xf.origin - right_vec * (ROAD_WIDTH * 0.5 + 0.9)
		result.append({
			"id": t["id"],
			"name": t["name"],
			"road_pos": xf.origin,
			"pole_pos": pole_pos,
			"forward": (-xf.basis.z).normalized(),
			"right": right_vec,
			"curve_offset": offset,
		})
	return result


static func get_railway_crossing_pos() -> Vector3:
	var curve: Curve3D = build_road_curve()
	var offset: float = curve.get_closest_offset(Vector3(145.0, 1.0, -2575.0))
	return curve.sample_baked(offset)


static func get_spawn_transform(location_id: String) -> Transform3D:
	var curve: Curve3D = build_road_curve()
	var target_pos: Vector3 = Vector3(0.0, 0.0, 0.0)
	var found: bool = false
	for item: Dictionary in LANDMARK_WAYPOINTS:
		if item["id"] == location_id:
			target_pos = item["pos"] as Vector3
			found = true
			break
	if not found:
		target_pos = LANDMARK_WAYPOINTS[0]["pos"] as Vector3

	var offset: float = curve.get_closest_offset(target_pos)
	# If spawning at Negombo (end of corridor), face southbound on the southbound left lane
	var facing_south: bool = (location_id == "negombo")
	var xf: Transform3D = curve.sample_baked_with_rotation(offset, true)
	var forward: Vector3 = (-xf.basis.z).normalized()
	var right_vec: Vector3 = xf.basis.x.normalized()

	if facing_south:
		forward = -forward
		right_vec = -right_vec

	# Left-hand driving: offset to the left side of the vehicle's travel direction
	var spawn_origin: Vector3 = xf.origin - right_vec * LANE_OFFSET + Vector3(0.0, 0.75, 0.0)
	var basis := Basis.looking_at(forward, Vector3.UP)
	return Transform3D(basis, spawn_origin)


static func get_routes() -> Dictionary:
	return {
		"route_187": {
			"id": "route_187",
			"number": "187",
			"name": "Route 187: Colombo Fort – Katunayake – Negombo",
			"operator": "Private Express / Lanka Ashok Leyland",
			"stops": ["stop_galle_face", "stop_fort", "stop_pettah", "stop_wattala", "stop_ja_ela", "stop_katunayake", "stop_negombo"],
			"reward_lkr": 4500,
		},
		"route_240": {
			"id": "route_240",
			"number": "240",
			"name": "Route 240: Pettah – Wattala – Ja-Ela – Negombo",
			"operator": "Western Province Private Bus",
			"stops": ["stop_pettah", "stop_peliyagoda", "stop_wattala", "stop_ja_ela", "stop_katunayake", "stop_negombo"],
			"reward_lkr": 6500,
		},
		"sltb_01": {
			"id": "sltb_01",
			"number": "SLTB 01",
			"name": "SLTB 01 Express Colombo – Negombo",
			"operator": "Sri Lanka Transport Board (CTB)",
			"stops": ["stop_galle_face", "stop_fort", "stop_pettah", "stop_peliyagoda", "stop_wattala", "stop_ja_ela", "stop_katunayake", "stop_negombo"],
			"reward_lkr": 7500,
		},
	}


static func get_all_sri_lanka_cities() -> Array[Dictionary]:
	# Normalized map coordinates (0..1 x, 0..1 y) for the interactive Sri Lanka Island Map UI
	return [
		# Western Province (Playable Colombo-Negombo A3 Corridor)
		{"id": "galle_face", "name": "Colombo (Galle Face)", "province": "Western", "map_pos": Vector2(0.26, 0.70), "playable": true, "spawn_id": "galle_face"},
		{"id": "fort", "name": "Colombo Fort", "province": "Western", "map_pos": Vector2(0.27, 0.68), "playable": true, "spawn_id": "fort"},
		{"id": "pettah", "name": "Pettah Central", "province": "Western", "map_pos": Vector2(0.29, 0.67), "playable": true, "spawn_id": "pettah"},
		{"id": "wattala", "name": "Wattala", "province": "Western", "map_pos": Vector2(0.28, 0.64), "playable": true, "spawn_id": "wattala"},
		{"id": "ja_ela", "name": "Ja-Ela", "province": "Western", "map_pos": Vector2(0.27, 0.61), "playable": true, "spawn_id": "ja_ela"},
		{"id": "katunayake", "name": "Katunayake BIA", "province": "Western", "map_pos": Vector2(0.26, 0.58), "playable": true, "spawn_id": "katunayake"},
		{"id": "negombo", "name": "Negombo", "province": "Western", "map_pos": Vector2(0.24, 0.55), "playable": true, "spawn_id": "negombo"},
		{"id": "gampaha", "name": "Gampaha", "province": "Western", "map_pos": Vector2(0.34, 0.61), "playable": false, "spawn_id": "ja_ela"},
		{"id": "kalutara", "name": "Kalutara", "province": "Western", "map_pos": Vector2(0.29, 0.79), "playable": false, "spawn_id": "galle_face"},

		# Southern Province
		{"id": "galle", "name": "Galle Fort", "province": "Southern", "map_pos": Vector2(0.36, 0.91), "playable": false, "spawn_id": "galle_face"},
		{"id": "matara", "name": "Matara", "province": "Southern", "map_pos": Vector2(0.46, 0.94), "playable": false, "spawn_id": "galle_face"},
		{"id": "hambantota", "name": "Hambantota", "province": "Southern", "map_pos": Vector2(0.64, 0.89), "playable": false, "spawn_id": "galle_face"},

		# Central Province
		{"id": "kandy", "name": "Kandy", "province": "Central", "map_pos": Vector2(0.48, 0.60), "playable": false, "spawn_id": "pettah"},
		{"id": "nuwara_eliya", "name": "Nuwara Eliya", "province": "Central", "map_pos": Vector2(0.51, 0.70), "playable": false, "spawn_id": "pettah"},
		{"id": "dambulla", "name": "Dambulla", "province": "Central", "map_pos": Vector2(0.50, 0.48), "playable": false, "spawn_id": "negombo"},

		# Other Provinces
		{"id": "kurunegala", "name": "Kurunegala", "province": "North Western", "map_pos": Vector2(0.40, 0.54), "playable": false, "spawn_id": "negombo"},
		{"id": "anuradhapura", "name": "Anuradhapura", "province": "North Central", "map_pos": Vector2(0.46, 0.36), "playable": false, "spawn_id": "negombo"},
		{"id": "jaffna", "name": "Jaffna", "province": "Northern", "map_pos": Vector2(0.38, 0.08), "playable": false, "spawn_id": "negombo"},
		{"id": "trincomalee", "name": "Trincomalee", "province": "Eastern", "map_pos": Vector2(0.68, 0.34), "playable": false, "spawn_id": "negombo"},
		{"id": "batticaloa", "name": "Batticaloa", "province": "Eastern", "map_pos": Vector2(0.79, 0.54), "playable": false, "spawn_id": "pettah"},
		{"id": "ella", "name": "Ella / Badulla", "province": "Uva", "map_pos": Vector2(0.60, 0.72), "playable": false, "spawn_id": "pettah"},
		{"id": "ratnapura", "name": "Ratnapura", "province": "Sabaragamuwa", "map_pos": Vector2(0.43, 0.76), "playable": false, "spawn_id": "galle_face"},
	]
