extends Node

signal money_changed(new_amount: int)
signal graphics_changed(preset: String)
signal customization_changed(vehicle_id: String)

const VALID_GRAPHICS_PRESETS: PackedStringArray = ["low", "medium", "high", "ultra"]
const VALID_TRANSMISSION_MODES: PackedStringArray = ["auto", "manual"]

var selected_vehicle_id: String = "ashok_leyland_viking"
var selected_mode: String = "free_roam"
var selected_route_id: String = "route_187"
var spawn_location_id: String = "galle_face"

var money_lkr: int = 250000

var owned_vehicles: Dictionary = {
	"ashok_leyland_viking": true,
	"sltb_red_bus": true,
	"bajaj_re_tuktuk": true,
	"silver_arrow_bus": true,
	"emerald_express_bus": true,
	"crimson_royal_bus": true,
}

var customizations: Dictionary = {
	"ashok_leyland_viking": {
		"paint_color": "#1A52B8",
		"wheel_color": "#D4D8DE",
		"interior_light_color": "#00D4FF",
		"destination_text": "187 COLOMBO - NEGOMBO",
		"engine_level": 1,
		"brake_level": 1,
		"suspension_level": 1,
	},
	"sltb_red_bus": {
		"paint_color": "#B81D24",
		"wheel_color": "#C8CCD2",
		"interior_light_color": "#FFE082",
		"destination_text": "SLTB 01 FORT - NEGOMBO",
		"engine_level": 1,
		"brake_level": 1,
		"suspension_level": 1,
	},
	"bajaj_re_tuktuk": {
		"paint_color": "#E6A817",
		"wheel_color": "#2E3238",
		"interior_light_color": "#FF6D00",
		"destination_text": "COLOMBO HIRE",
		"engine_level": 1,
		"brake_level": 1,
		"suspension_level": 1,
	},
	"silver_arrow_bus": {
		"paint_color": "#C9D2DC",
		"wheel_color": "#E8EEF4",
		"interior_light_color": "#00D4FF",
		"destination_text": "187 SILVER ARROW LUXURY",
		"engine_level": 1,
		"brake_level": 1,
		"suspension_level": 1,
	},
	"emerald_express_bus": {
		"paint_color": "#2BD82B",
		"wheel_color": "#7B2FBE",
		"interior_light_color": "#B13BFF",
		"destination_text": "240 EMERALD EXPRESS",
		"engine_level": 1,
		"brake_level": 1,
		"suspension_level": 1,
	},
	"crimson_royal_bus": {
		"paint_color": "#A81212",
		"wheel_color": "#D4A017",
		"interior_light_color": "#FF5030",
		"destination_text": "01 CRIMSON ROYAL SPECIAL",
		"engine_level": 1,
		"brake_level": 1,
		"suspension_level": 1,
	},
}

var graphics_preset: String = "high"
var transmission_mode: String = "auto"

var master_volume: float = 0.85
var engine_volume: float = 0.80
var ambience_volume: float = 0.70

var total_distance_km: float = 0.0
var total_passengers_carried: int = 0
var completed_trips: int = 0


func add_money(amount: int) -> void:
	if amount == 0:
		return
	money_lkr = max(0, money_lkr + amount)
	money_changed.emit(money_lkr)


func spend_money(amount: int) -> bool:
	if amount < 0 or money_lkr < amount:
		return false
	money_lkr -= amount
	money_changed.emit(money_lkr)
	return true


func set_graphics_preset(preset: String) -> void:
	var normalized: String = preset.to_lower()
	if normalized not in VALID_GRAPHICS_PRESETS:
		return
	if graphics_preset == normalized:
		return
	graphics_preset = normalized
	graphics_changed.emit(graphics_preset)


func toggle_transmission_mode() -> String:
	transmission_mode = "manual" if transmission_mode == "auto" else "auto"
	return transmission_mode


func is_vehicle_owned(vehicle_id: String) -> bool:
	return bool(owned_vehicles.get(vehicle_id, false))


func unlock_vehicle(vehicle_id: String) -> void:
	owned_vehicles[vehicle_id] = true


func get_vehicle_customization(vehicle_id: String) -> Dictionary:
	if not customizations.has(vehicle_id):
		customizations[vehicle_id] = {
			"paint_color": "#1A52B8",
			"wheel_color": "#D4D8DE",
			"interior_light_color": "#FFE082",
			"destination_text": "COLOMBO - NEGOMBO",
			"engine_level": 1,
			"brake_level": 1,
			"suspension_level": 1,
		}
	return customizations[vehicle_id]


func update_vehicle_customization(vehicle_id: String, key: String, value: Variant) -> void:
	var cust: Dictionary = get_vehicle_customization(vehicle_id)
	cust[key] = value
	customizations[vehicle_id] = cust
	customization_changed.emit(vehicle_id)


func to_dict() -> Dictionary:
	return {
		"selected_vehicle_id": selected_vehicle_id,
		"selected_mode": selected_mode,
		"selected_route_id": selected_route_id,
		"spawn_location_id": spawn_location_id,
		"money_lkr": money_lkr,
		"owned_vehicles": owned_vehicles.duplicate(true),
		"customizations": customizations.duplicate(true),
		"graphics_preset": graphics_preset,
		"transmission_mode": transmission_mode,
		"master_volume": master_volume,
		"engine_volume": engine_volume,
		"ambience_volume": ambience_volume,
		"total_distance_km": total_distance_km,
		"total_passengers_carried": total_passengers_carried,
		"completed_trips": completed_trips,
	}


func from_dict(data: Dictionary) -> void:
	selected_vehicle_id = str(data.get("selected_vehicle_id", selected_vehicle_id))
	selected_mode = str(data.get("selected_mode", selected_mode))
	selected_route_id = str(data.get("selected_route_id", selected_route_id))
	spawn_location_id = str(data.get("spawn_location_id", spawn_location_id))
	money_lkr = int(data.get("money_lkr", money_lkr))

	if data.has("owned_vehicles") and data["owned_vehicles"] is Dictionary:
		for vid: String in data["owned_vehicles"].keys():
			owned_vehicles[vid] = bool(data["owned_vehicles"][vid])

	if data.has("customizations") and data["customizations"] is Dictionary:
		for vid: String in data["customizations"].keys():
			if data["customizations"][vid] is Dictionary:
				var merged: Dictionary = get_vehicle_customization(vid).duplicate(true)
				for k: String in data["customizations"][vid].keys():
					merged[k] = data["customizations"][vid][k]
				customizations[vid] = merged

	var loaded_preset: String = str(data.get("graphics_preset", graphics_preset)).to_lower()
	if loaded_preset in VALID_GRAPHICS_PRESETS:
		graphics_preset = loaded_preset

	var loaded_trans: String = str(data.get("transmission_mode", transmission_mode)).to_lower()
	if loaded_trans in VALID_TRANSMISSION_MODES:
		transmission_mode = loaded_trans

	master_volume = clampf(float(data.get("master_volume", master_volume)), 0.0, 1.0)
	engine_volume = clampf(float(data.get("engine_volume", engine_volume)), 0.0, 1.0)
	ambience_volume = clampf(float(data.get("ambience_volume", ambience_volume)), 0.0, 1.0)

	total_distance_km = float(data.get("total_distance_km", total_distance_km))
	total_passengers_carried = int(data.get("total_passengers_carried", total_passengers_carried))
	completed_trips = int(data.get("completed_trips", completed_trips))

	money_changed.emit(money_lkr)
	graphics_changed.emit(graphics_preset)
