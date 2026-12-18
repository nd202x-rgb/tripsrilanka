extends Node3D

## Main playable Phase 1 scene: Colombo–Negombo A3 Highway + Ashok Leyland Viking Bus.

const WORLD_SCENE: PackedScene = preload("res://scenes/world/colombo_negombo_world.tscn")
const VEHICLE_SCENE: PackedScene = preload("res://scenes/vehicles/player_vehicle.tscn")

var world: WorldBuilder
var vehicle: VehicleController
var camera_rig: CameraRig
var hud: Phase1HUD


func _ready() -> void:
	world = WORLD_SCENE.instantiate() as WorldBuilder
	world.name = "ColomboNegomboWorld"
	add_child(world)

	vehicle = VEHICLE_SCENE.instantiate() as VehicleController
	vehicle.name = "PlayerBus"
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


func _on_camera_mode_changed(_idx: int, mode_name: String) -> void:
	if hud != null:
		hud.update_camera_mode(mode_name)


func _process(_delta: float) -> void:
	if world != null and vehicle != null and hud != null:
		var lm: Dictionary = world.get_nearest_landmark(vehicle.global_position)
		var curve: Curve3D = world.get_road_curve()
		var dist_m: float = maxf(0.0, curve.get_closest_offset(vehicle.global_position) - 120.0)
		hud.update_location(lm, dist_m)
