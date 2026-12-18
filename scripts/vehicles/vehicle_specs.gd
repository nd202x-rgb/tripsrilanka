class_name VehicleSpecs
extends RefCounted

## Canonical vehicle physics, wheel, and camera specifications for the Sri Lankan fleet.


static func get_fleet_order() -> PackedStringArray:
	return PackedStringArray([
		"ashok_leyland_viking",
		"sltb_red_bus",
		"bajaj_re_tuktuk",
		"silver_arrow_bus",
		"emerald_express_bus",
		"crimson_royal_bus",
	])


static func get_spec(vehicle_id: String) -> Dictionary:
	if vehicle_id in ["silver_arrow_bus", "emerald_express_bus", "crimson_royal_bus"]:
		return _custom_bus_spec(vehicle_id)
	match vehicle_id:
		"sltb_red_bus":
			return {
				"id": "sltb_red_bus",
				"name": "SLTB Red Bus (Colombo Depot)",
				"route_label": "ROUTE 240 • SLTB COLOMBO DEPOT",
				"model_path": "res://assets/models/vehicles/sltb_red_bus.glb",
				"mass_kg": 11500.0,
				"center_of_mass": Vector3(0.0, 0.60, 0.0),
				"collision_size": Vector3(2.38, 2.42, 9.75),
				"collision_offset": Vector3(0.0, 1.66, 0.0),
				"wheel_radius": 0.48,
				"wheel_rest_length": 0.27,
				"suspension_travel": 0.23,
				"suspension_max_force": 90000.0,
				"wheel_roll_influence": 0.16,
				"max_speed_kmh": 82.0,
				"idle_rpm": 620.0,
				"redline_rpm": 2450.0,
				"base_traction_force": 21800.0,
				"max_brake_force": 400.0,
				"handbrake_force": 500.0,
				"has_air_brakes": true,
				"has_doors": true,
				"steering_axis": "z",
				"max_steer_low_speed": 0.50,
				"max_steer_high_speed": 0.19,
				"steer_speed": 2.3,
				"gear_ratios": [4.10, 2.48, 1.58, 1.08, 0.78],
				"upshift_speeds": [14.0, 26.0, 42.0, 60.0, 999.0],
				"downshift_speeds": [0.0, 10.0, 21.0, 35.0, 52.0],
				"reverse_ratio": -3.70,
				"headlight_positions": [
					Vector3(-0.84, 1.02, -5.02),
					Vector3(0.84, 1.02, -5.02),
				],
				"wheels": [
					{
						"name": "Wheel_FL",
						"pos": Vector3(-0.98, 0.64, -3.02),
						"visual_base_y": 0.48,
						"steering": true,
						"traction": false,
						"stiffness": 46.0,
						"damping_comp": 3.7,
						"damping_relax": 4.5,
						"friction_slip": 2.9,
					},
					{
						"name": "Wheel_FR",
						"pos": Vector3(0.98, 0.64, -3.02),
						"visual_base_y": 0.48,
						"steering": true,
						"traction": false,
						"stiffness": 46.0,
						"damping_comp": 3.7,
						"damping_relax": 4.5,
						"friction_slip": 2.9,
					},
					{
						"name": "Wheel_RL",
						"pos": Vector3(-0.85, 0.64, 2.35),
						"visual_base_y": 0.48,
						"steering": false,
						"traction": true,
						"stiffness": 60.0,
						"damping_comp": 3.9,
						"damping_relax": 4.7,
						"friction_slip": 3.3,
					},
					{
						"name": "Wheel_RR",
						"pos": Vector3(0.85, 0.64, 2.35),
						"visual_base_y": 0.48,
						"steering": false,
						"traction": true,
						"stiffness": 60.0,
						"damping_comp": 3.9,
						"damping_relax": 4.7,
						"friction_slip": 3.3,
					},
				],
				"cameras": {
					"cockpit_pos": Vector3(0.70, 1.92, -3.72),
					"cockpit_look": Vector3(0.70, 1.46, -14.0),
					"close_dash_pos": Vector3(0.70, 1.90, -4.08),
					"close_dash_look": Vector3(0.70, 1.64, -16.0),
					"chase_offset": Vector3(0.0, 4.05, 11.0),
					"chase_look_offset": Vector3(0.0, 1.98, -2.4),
					"orbit_center": Vector3(0.0, 1.68, 0.0),
					"orbit_radius": 10.6,
					"cabin_pos": Vector3(0.0, 2.12, 0.40),
					"cabin_look": Vector3(0.0, 1.88, -5.0),
				},
			}

		"bajaj_re_tuktuk":
			return {
				"id": "bajaj_re_tuktuk",
				"name": "Bajaj RE Three-Wheeler Tuk-Tuk",
				"route_label": "COLOMBO METER TAXI • HIRE",
				"model_path": "res://assets/models/vehicles/bajaj_re_tuktuk.glb",
				"mass_kg": 420.0,
				"center_of_mass": Vector3(0.0, 0.28, 0.14),
				"collision_size": Vector3(1.38, 1.46, 2.54),
				"collision_offset": Vector3(0.0, 0.96, 0.0),
				"wheel_radius": 0.24,
				"wheel_rest_length": 0.14,
				"suspension_travel": 0.12,
				"suspension_max_force": 8500.0,
				"wheel_roll_influence": 0.22,
				"max_speed_kmh": 60.0,
				"idle_rpm": 1100.0,
				"redline_rpm": 6200.0,
				"base_traction_force": 1450.0,
				"max_brake_force": 42.0,
				"handbrake_force": 55.0,
				"has_air_brakes": false,
				"has_doors": false,
				"steering_axis": "y",
				"max_steer_low_speed": 0.68,
				"max_steer_high_speed": 0.28,
				"steer_speed": 3.8,
				"gear_ratios": [3.65, 2.15, 1.38, 0.95],
				"upshift_speeds": [14.0, 28.0, 44.0, 999.0],
				"downshift_speeds": [0.0, 10.0, 22.0, 36.0],
				"reverse_ratio": -3.20,
				"headlight_positions": [
					Vector3(0.0, 0.62, -1.32),
				],
				"wheels": [
					{
						"name": "Wheel_F",
						"pos": Vector3(0.0, 0.30, -1.07),
						"visual_base_y": 0.24,
						"steering": true,
						"traction": false,
						"stiffness": 42.0,
						"damping_comp": 3.2,
						"damping_relax": 4.0,
						"friction_slip": 3.2,
					},
					{
						"name": "Wheel_RL",
						"pos": Vector3(-0.63, 0.30, 0.85),
						"visual_base_y": 0.24,
						"steering": false,
						"traction": true,
						"stiffness": 48.0,
						"damping_comp": 3.5,
						"damping_relax": 4.3,
						"friction_slip": 3.6,
					},
					{
						"name": "Wheel_RR",
						"pos": Vector3(0.63, 0.30, 0.85),
						"visual_base_y": 0.24,
						"steering": false,
						"traction": true,
						"stiffness": 48.0,
						"damping_comp": 3.5,
						"damping_relax": 4.3,
						"friction_slip": 3.6,
					},
				],
				"cameras": {
					"cockpit_pos": Vector3(0.0, 1.28, -0.06),
					"cockpit_look": Vector3(0.0, 1.06, -5.0),
					"close_dash_pos": Vector3(0.0, 1.24, -0.26),
					"close_dash_look": Vector3(0.0, 1.04, -4.5),
					"chase_offset": Vector3(0.0, 1.98, 4.25),
					"chase_look_offset": Vector3(0.0, 0.94, -1.2),
					"orbit_center": Vector3(0.0, 0.88, 0.0),
					"orbit_radius": 3.75,
					"cabin_pos": Vector3(0.0, 1.26, 0.56),
					"cabin_look": Vector3(0.0, 1.06, -3.5),
				},
			}

		"ashok_leyland_viking", _:
			return {
				"id": "ashok_leyland_viking",
				"name": "Ashok Leyland Viking Private Bus",
				"route_label": "ROUTE 187 • PRIVATE EXPRESS",
				"model_path": "res://assets/models/vehicles/ashok_leyland_viking.glb",
				"mass_kg": 12000.0,
				"center_of_mass": Vector3(0.0, 0.62, 0.0),
				"collision_size": Vector3(2.42, 2.48, 10.10),
				"collision_offset": Vector3(0.0, 1.72, 0.0),
				"wheel_radius": 0.50,
				"wheel_rest_length": 0.28,
				"suspension_travel": 0.24,
				"suspension_max_force": 95000.0,
				"wheel_roll_influence": 0.14,
				"max_speed_kmh": 92.0,
				"idle_rpm": 650.0,
				"redline_rpm": 2600.0,
				"base_traction_force": 22500.0,
				"max_brake_force": 420.0,
				"handbrake_force": 520.0,
				"has_air_brakes": true,
				"has_doors": true,
				"steering_axis": "z",
				"max_steer_low_speed": 0.48,
				"max_steer_high_speed": 0.18,
				"steer_speed": 2.4,
				"gear_ratios": [3.80, 2.35, 1.55, 1.12, 0.86, 0.68],
				"upshift_speeds": [14.0, 26.0, 40.0, 56.0, 74.0, 999.0],
				"downshift_speeds": [0.0, 10.0, 21.0, 34.0, 49.0, 66.0],
				"reverse_ratio": -3.60,
				"headlight_positions": [
					Vector3(-0.88, 1.04, -5.18),
					Vector3(0.88, 1.04, -5.18),
				],
				"wheels": [
					{
						"name": "Wheel_FL",
						"pos": Vector3(-0.98, 0.66, -3.15),
						"visual_base_y": 0.50,
						"steering": true,
						"traction": false,
						"stiffness": 48.0,
						"damping_comp": 3.8,
						"damping_relax": 4.6,
						"friction_slip": 2.9,
					},
					{
						"name": "Wheel_FR",
						"pos": Vector3(0.98, 0.66, -3.15),
						"visual_base_y": 0.50,
						"steering": true,
						"traction": false,
						"stiffness": 48.0,
						"damping_comp": 3.8,
						"damping_relax": 4.6,
						"friction_slip": 2.9,
					},
					{
						"name": "Wheel_RL",
						"pos": Vector3(-0.86, 0.66, 2.45),
						"visual_base_y": 0.50,
						"steering": false,
						"traction": true,
						"stiffness": 62.0,
						"damping_comp": 4.0,
						"damping_relax": 4.8,
						"friction_slip": 3.3,
					},
					{
						"name": "Wheel_RR",
						"pos": Vector3(0.86, 0.66, 2.45),
						"visual_base_y": 0.50,
						"steering": false,
						"traction": true,
						"stiffness": 62.0,
						"damping_comp": 4.0,
						"damping_relax": 4.8,
						"friction_slip": 3.3,
					},
				],
				"cameras": {
					"cockpit_pos": Vector3(0.72, 1.96, -3.86),
					"cockpit_look": Vector3(0.72, 1.48, -14.0),
					"close_dash_pos": Vector3(0.72, 1.94, -4.22),
					"close_dash_look": Vector3(0.72, 1.66, -16.0),
					"chase_offset": Vector3(0.0, 4.15, 11.4),
					"chase_look_offset": Vector3(0.0, 2.05, -2.5),
					"orbit_center": Vector3(0.0, 1.75, 0.0),
					"orbit_radius": 11.0,
					"cabin_pos": Vector3(0.0, 2.20, 0.45),
					"cabin_look": Vector3(0.0, 1.94, -5.2),
				},
			}


## Phase 3 custom modified private buses: cloned/adapted from the proven Viking
## heavy-bus physics template with bespoke tuning, names, routes and headlight layout.
static func _custom_bus_spec(vehicle_id: String) -> Dictionary:
	var spec: Dictionary = get_spec("ashok_leyland_viking").duplicate(true)
	match vehicle_id:
		"silver_arrow_bus":
			spec["id"] = "silver_arrow_bus"
			spec["name"] = "Silver Arrow Luxury Modified Bus"
			spec["route_label"] = "ROUTE 187 • SILVER ARROW LUXURY"
			spec["model_path"] = "res://assets/models/vehicles/silver_arrow_bus.glb"
			spec["mass_kg"] = 11900.0
			spec["max_speed_kmh"] = 96.0
			spec["base_traction_force"] = 23200.0
			spec["collision_size"] = Vector3(2.46, 2.50, 10.45)
		"emerald_express_bus":
			spec["id"] = "emerald_express_bus"
			spec["name"] = "Emerald Express Modified Bus"
			spec["route_label"] = "ROUTE 240 • EMERALD EXPRESS"
			spec["model_path"] = "res://assets/models/vehicles/emerald_express_bus.glb"
			spec["mass_kg"] = 11500.0
			spec["max_speed_kmh"] = 98.0
			spec["base_traction_force"] = 23800.0
			spec["max_steer_low_speed"] = 0.52
			spec["steer_speed"] = 2.7
			spec["collision_size"] = Vector3(2.44, 2.48, 10.40)
		"crimson_royal_bus":
			spec["id"] = "crimson_royal_bus"
			spec["name"] = "Crimson Royal Special Bus"
			spec["route_label"] = "SLTB 01 • CRIMSON ROYAL SPECIAL"
			spec["model_path"] = "res://assets/models/vehicles/crimson_royal_bus.glb"
			spec["mass_kg"] = 12200.0
			spec["max_speed_kmh"] = 91.0
			spec["base_traction_force"] = 22600.0
			spec["max_brake_force"] = 450.0
			spec["collision_size"] = Vector3(2.48, 2.52, 10.50)
	spec["headlight_positions"] = [
		Vector3(-0.88, 1.04, -5.22),
		Vector3(0.88, 1.04, -5.22),
	]
	# The generated custom-bus GLBs use a single shared visual rig contract:
	# front hubs Z=-3.15 and rear hubs Z=+2.45 (X=-/+0.97 front, -/+0.85 rear).
	# Pin the cloned Viking physics ray positions to those exact visual pivots so
	# steering, suspension sync, wheels and arch cutouts remain one coherent rig.
	var rig_positions: Dictionary = {
		"Wheel_FL": Vector3(-0.97, 0.66, -3.15),
		"Wheel_FR": Vector3(0.97, 0.66, -3.15),
		"Wheel_RL": Vector3(-0.85, 0.66, 2.45),
		"Wheel_RR": Vector3(0.85, 0.66, 2.45),
	}
	for wheel_cfg: Dictionary in spec["wheels"]:
		var wheel_name: String = str(wheel_cfg.get("name", ""))
		if rig_positions.has(wheel_name):
			wheel_cfg["pos"] = rig_positions[wheel_name]
	return spec
