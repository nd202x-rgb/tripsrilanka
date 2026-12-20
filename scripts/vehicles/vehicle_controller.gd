class_name VehicleController
extends VehicleBody3D

## Multi-vehicle Sri Lankan VehicleBody3D physics controller.
## Supports 4-wheel heavy buses (Ashok Leyland Viking, Red SLTB Bus) and
## genuine 3-wheel Bajaj RE Tuk-Tuk physics. Forward direction is -Z.

signal telemetry_updated(data: Dictionary)
signal vehicle_collision(body: Node, impact_speed_kmh: float)

@export var vehicle_id: String = "ashok_leyland_viking"

var spec: Dictionary = {}
var visual_root: Node3D
var wheel_nodes: Array[VehicleWheel3D] = []
var wheel_physics_by_name: Dictionary = {} # wheel_name -> VehicleWheel3D
var wheel_visuals: Dictionary = {} # wheel_name -> Node3D
var wheel_base_positions: Dictionary = {} # wheel_name -> Vector3
var steering_wheel_node: Node3D
var steering_wheel_base_basis: Basis = Basis.IDENTITY
var door_front_node: Node3D
var door_rear_node: Node3D
var door_front_base_pos: Vector3 = Vector3.ZERO
var door_rear_base_pos: Vector3 = Vector3.ZERO

var headlight_lights: Array[SpotLight3D] = []
var headlight_mesh: MeshInstance3D
var taillight_mesh: MeshInstance3D
var indicator_mesh: MeshInstance3D
var indicator_left_mesh: MeshInstance3D
var indicator_right_mesh: MeshInstance3D

# Powertrain & telemetry state
var speed_kmh: float = 0.0
var forward_speed_ms: float = 0.0
var rpm: float = 650.0
var current_gear: int = 1 # -1 = R, 0 = N, 1..N = Forward
var shift_cooldown: float = 0.0
var air_brake_psi: float = 114.0
var fuel_percent: float = 88.0
var coolant_temp_c: float = 78.0
var current_steer: float = 0.0
var wheel_spin_angle: float = 0.0
var trip_distance_km: float = 0.0
var _heavy_brake_timer: float = 0.0
var _stopped_brake_timer: float = 0.0

# Auxiliaries
var headlights_on: bool = false
var doors_open: bool = false
var door_anim_progress: float = 0.0
var indicator_left_on: bool = false
var indicator_right_on: bool = false
var indicator_blink_timer: float = 0.0
var handbrake_engaged: bool = false
var horn_active: bool = false

# Autonomous/scripted control override (used by record_phase1.gd / record_phase2.gd)
var ai_control_enabled: bool = false
var ai_throttle: float = 0.0
var ai_brake: float = 0.0
var ai_steer: float = 0.0
var ai_horn: bool = false
var audio_enabled: bool = true
var input_blocked: bool = false


func _ready() -> void:
	if vehicle_id.is_empty():
		vehicle_id = GameState.selected_vehicle_id
	setup_vehicle(vehicle_id)


func setup_vehicle(vid: String) -> void:
	vehicle_id = vid
	spec = VehicleSpecs.get_spec(vehicle_id)

	mass = float(spec["mass_kg"])
	center_of_mass_mode = RigidBody3D.CENTER_OF_MASS_MODE_CUSTOM
	center_of_mass = spec["center_of_mass"] as Vector3
	linear_damp_mode = RigidBody3D.DAMP_MODE_REPLACE
	linear_damp = 0.02
	angular_damp = 0.45 if vehicle_id == "bajaj_re_tuktuk" else 0.35

	# Reset powertrain & auxiliary state for clean fleet switching
	speed_kmh = 0.0
	forward_speed_ms = 0.0
	rpm = float(spec["idle_rpm"])
	current_gear = 1
	shift_cooldown = 0.0
	air_brake_psi = 114.0
	current_steer = 0.0
	wheel_spin_angle = 0.0
	trip_distance_km = 0.0
	_heavy_brake_timer = 0.0
	_stopped_brake_timer = 0.0
	doors_open = false
	door_anim_progress = 0.0
	indicator_left_on = false
	indicator_right_on = false
	handbrake_engaged = false
	horn_active = false

	# Collision body / impact reporting for traffic interactions and challenge scoring
	contact_monitor = true
	max_contacts_reported = 8
	if not body_entered.is_connected(_on_body_entered):
		body_entered.connect(_on_body_entered)
	var col_shape: CollisionShape3D = get_node_or_null("ChassisCollision") as CollisionShape3D
	if col_shape == null:
		col_shape = CollisionShape3D.new()
		col_shape.name = "ChassisCollision"
		add_child(col_shape)
	var box := BoxShape3D.new()
	box.size = spec["collision_size"] as Vector3
	col_shape.shape = box
	col_shape.position = spec["collision_offset"] as Vector3

	# Load 3D GLB model
	if visual_root != null and is_instance_valid(visual_root):
		visual_root.queue_free()
	visual_root = Node3D.new()
	visual_root.name = "VisualRoot"
	add_child(visual_root)

	var model_path: String = str(spec["model_path"])
	if ResourceLoader.exists(model_path):
		var packed: PackedScene = load(model_path) as PackedScene
		if packed != null:
			var inst: Node3D = packed.instantiate() as Node3D
			inst.name = "VehicleModel"
			VehicleMaterialTuner.tune_vehicle_materials(inst, model_path)
			visual_root.add_child(inst)
			var collision_size: Vector3 = spec.get("collision_size", Vector3(1.8, 2.0, 5.0)) as Vector3
			VehicleMaterialTuner.add_contact_shadow_card(visual_root, collision_size.z, collision_size.x)
			_bind_model_nodes(inst)
	else:
		push_warning("VehicleController: Model not found at %s" % model_path)

	# Build VehicleWheel3D physics nodes & headlights
	_setup_physics_wheels()
	_setup_headlights()

	if audio_enabled and AudioManager != null:
		AudioManager.set_vehicle_audio(vehicle_id)


func _bind_model_nodes(root: Node) -> void:
	wheel_visuals.clear()
	wheel_base_positions.clear()
	steering_wheel_node = null
	door_front_node = null
	door_rear_node = null
	headlight_mesh = null
	taillight_mesh = null
	indicator_mesh = null
	indicator_left_mesh = null
	indicator_right_mesh = null

	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if n is Node3D:
			var n3: Node3D = n as Node3D
			match n3.name:
				"Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR", "Wheel_F":
					wheel_visuals[n3.name] = n3
					wheel_base_positions[n3.name] = n3.position
				"SteeringWheel", "Handlebar":
					steering_wheel_node = n3
					steering_wheel_base_basis = n3.basis
				"Door_Front":
					door_front_node = n3
					door_front_base_pos = n3.position
				"Door_Rear":
					door_rear_node = n3
					door_rear_base_pos = n3.position
				"Headlights":
					if n3 is MeshInstance3D:
						headlight_mesh = n3 as MeshInstance3D
						_ensure_unique_light_material(headlight_mesh)
				"Rear_Taillights":
					if n3 is MeshInstance3D:
						taillight_mesh = n3 as MeshInstance3D
						_ensure_unique_light_material(taillight_mesh)
				"Amber_Indicators":
					if n3 is MeshInstance3D:
						indicator_mesh = n3 as MeshInstance3D
						_ensure_unique_light_material(indicator_mesh)
				"Indicator_Left", "Indicator_L":
					if n3 is MeshInstance3D:
						indicator_left_mesh = n3 as MeshInstance3D
						_ensure_unique_light_material(indicator_left_mesh)
				"Indicator_Right", "Indicator_R":
					if n3 is MeshInstance3D:
						indicator_right_mesh = n3 as MeshInstance3D
						_ensure_unique_light_material(indicator_right_mesh)
		for child: Node in n.get_children():
			stack.append(child)


func _ensure_unique_light_material(mesh_inst: MeshInstance3D) -> void:
	if mesh_inst == null:
		return
	var mat: Material = mesh_inst.get_active_material(0)
	if mat is StandardMaterial3D:
		var dup: StandardMaterial3D = (mat as StandardMaterial3D).duplicate() as StandardMaterial3D
		dup.emission_enabled = true
		mesh_inst.set_surface_override_material(0, dup)


func _setup_physics_wheels() -> void:
	for existing: VehicleWheel3D in wheel_nodes:
		if is_instance_valid(existing):
			existing.queue_free()
	wheel_nodes.clear()
	wheel_physics_by_name.clear()

	var wheels_cfg: Array = spec["wheels"] as Array
	var max_force: float = float(spec.get("suspension_max_force", 95000.0))
	var roll_inf: float = float(spec.get("wheel_roll_influence", 0.14))

	for wcfg: Dictionary in wheels_cfg:
		var w := VehicleWheel3D.new()
		var w_name: String = str(wcfg["name"])
		w.name = "Phys_" + w_name
		w.position = wcfg["pos"] as Vector3
		w.use_as_steering = bool(wcfg["steering"])
		w.use_as_traction = bool(wcfg["traction"])
		w.wheel_radius = float(spec["wheel_radius"])
		w.wheel_rest_length = float(spec["wheel_rest_length"])
		w.suspension_travel = float(spec["suspension_travel"])
		w.suspension_stiffness = float(wcfg["stiffness"])
		w.suspension_max_force = max_force
		w.damping_compression = float(wcfg["damping_comp"])
		w.damping_relaxation = float(wcfg["damping_relax"])
		w.wheel_friction_slip = float(wcfg["friction_slip"])
		w.wheel_roll_influence = roll_inf
		add_child(w)
		wheel_nodes.append(w)
		wheel_physics_by_name[w_name] = w


func _setup_headlights() -> void:
	for sl: SpotLight3D in headlight_lights:
		if is_instance_valid(sl):
			sl.queue_free()
	headlight_lights.clear()

	var positions: Array = spec.get("headlight_positions", [
		Vector3(-0.88, 1.04, -5.18),
		Vector3(0.88, 1.04, -5.18),
	]) as Array
	for i: int in range(positions.size()):
		var pos: Vector3 = positions[i] as Vector3
		var sl: SpotLight3D = _create_spot_light("Headlight_%d" % i, pos)
		headlight_lights.append(sl)
	set_headlights(false)


func _create_spot_light(node_name: String, pos: Vector3) -> SpotLight3D:
	var sl := SpotLight3D.new()
	sl.name = node_name
	sl.position = pos
	sl.light_color = Color(1.0, 0.95, 0.84)
	sl.light_energy = 3.5 if vehicle_id == "bajaj_re_tuktuk" else 4.5
	sl.spot_range = 42.0 if vehicle_id == "bajaj_re_tuktuk" else 65.0
	sl.spot_angle = 38.0 if vehicle_id == "bajaj_re_tuktuk" else 36.0
	sl.spot_attenuation = 1.15
	sl.rotation_degrees = Vector3(-6.0, 0.0, 0.0)
	add_child(sl)
	return sl


func set_headlights(enabled: bool) -> void:
	headlights_on = enabled
	for sl: SpotLight3D in headlight_lights:
		if is_instance_valid(sl):
			sl.visible = enabled
	_update_headlight_mesh_emission()


func _update_headlight_mesh_emission() -> void:
	if headlight_mesh != null and is_instance_valid(headlight_mesh):
		var hmat: Material = headlight_mesh.get_active_material(0)
		if hmat is StandardMaterial3D:
			var smat: StandardMaterial3D = hmat as StandardMaterial3D
			smat.emission_enabled = true
			smat.emission = Color(1.0, 0.96, 0.84)
			# Keep the lamp lenses slightly hot enough to read as lit at dusk, but
			# below bloom clipping; at high energy they become shapeless white cards
			# in the road-level evidence instead of physical rectangular headlamps.
			smat.emission_energy_multiplier = 1.32 if headlights_on else 0.18


func toggle_doors() -> void:
	if not bool(spec.get("has_doors", true)):
		return
	doors_open = not doors_open
	if audio_enabled and AudioManager != null:
		AudioManager.play_door()


func _unhandled_input(event: InputEvent) -> void:
	if ai_control_enabled or input_blocked:
		return
	var max_gear: int = (spec.get("gear_ratios", [1.0]) as Array).size()
	if event.is_action_pressed("headlights"):
		set_headlights(not headlights_on)
	elif event.is_action_pressed("door_toggle"):
		toggle_doors()
	elif event.is_action_pressed("bell_ding"):
		if audio_enabled and AudioManager != null:
			AudioManager.play_bell()
	elif event.is_action_pressed("indicator_left"):
		indicator_left_on = not indicator_left_on
		if indicator_left_on:
			indicator_right_on = false
	elif event.is_action_pressed("indicator_right"):
		indicator_right_on = not indicator_right_on
		if indicator_right_on:
			indicator_left_on = false
	elif event.is_action_pressed("toggle_transmission"):
		GameState.toggle_transmission_mode()
	elif event.is_action_pressed("gear_up"):
		if GameState.transmission_mode == "manual":
			current_gear = clampi(current_gear + 1, -1, max_gear)
	elif event.is_action_pressed("gear_down"):
		if GameState.transmission_mode == "manual":
			current_gear = clampi(current_gear - 1, -1, max_gear)


func _physics_process(delta: float) -> void:
	if spec.is_empty():
		return

	# Forward vector is -global_transform.basis.z
	var fwd_vec: Vector3 = -global_transform.basis.z.normalized()
	forward_speed_ms = linear_velocity.dot(fwd_vec)
	speed_kmh = absf(forward_speed_ms) * 3.6
	trip_distance_km += absf(forward_speed_ms) * delta / 1000.0

	var throttle_in: float = 0.0
	var brake_in: float = 0.0
	var steer_in: float = 0.0

	if ai_control_enabled:
		throttle_in = clampf(ai_throttle, 0.0, 1.0)
		brake_in = clampf(ai_brake, 0.0, 1.0)
		steer_in = clampf(ai_steer, -1.0, 1.0)
		handbrake_engaged = false
		horn_active = ai_horn
	elif input_blocked:
		throttle_in = 0.0
		brake_in = 0.0
		steer_in = 0.0
		handbrake_engaged = false
		horn_active = false
	else:
		throttle_in = Input.get_action_strength("throttle")
		brake_in = Input.get_action_strength("brake")
		steer_in = Input.get_action_strength("steer_left") - Input.get_action_strength("steer_right")
		handbrake_engaged = Input.is_action_pressed("handbrake")
		horn_active = Input.is_action_pressed("horn")

	# Wake sleeping VehicleBody3D whenever any driving input is applied
	if sleeping and (throttle_in > 0.01 or brake_in > 0.01 or absf(steer_in) > 0.01 or handbrake_engaged):
		sleeping = false

	# Automatic transmission logic (supports 4-, 5-, and 6-speed gearboxes)
	shift_cooldown = maxf(0.0, shift_cooldown - delta)
	var gear_ratios: Array = spec["gear_ratios"] as Array
	var max_gear: int = gear_ratios.size()
	var idle_rpm: float = float(spec["idle_rpm"])
	var redline_rpm: float = float(spec["redline_rpm"])
	var max_speed: float = float(spec["max_speed_kmh"])
	var has_air_brakes: bool = bool(spec.get("has_air_brakes", true))

	if GameState.transmission_mode == "auto" or ai_control_enabled:
		if forward_speed_ms > 0.6:
			_stopped_brake_timer = -1.0
		if brake_in > 0.1 and forward_speed_ms < 0.6 and throttle_in < 0.05 and not ai_control_enabled:
			if current_gear == -1:
				throttle_in = brake_in * 0.55
				brake_in = 0.0
			elif _stopped_brake_timer >= 0.0:
				current_gear = -1
				throttle_in = brake_in * 0.55
				brake_in = 0.0
		elif brake_in <= 0.1:
			_stopped_brake_timer = 0.0 if absf(forward_speed_ms) < 0.6 else -1.0
		if throttle_in > 0.05 and current_gear <= 0:
			current_gear = 1
			_stopped_brake_timer = -1.0

		if current_gear >= 1 and shift_cooldown <= 0.0:
			var upshift_speeds: Array = spec.get("upshift_speeds", [14.0, 26.0, 40.0, 56.0, 74.0, 999.0]) as Array
			var downshift_speeds: Array = spec.get("downshift_speeds", [0.0, 10.0, 21.0, 34.0, 49.0, 66.0]) as Array
			var up_idx: int = clampi(current_gear - 1, 0, upshift_speeds.size() - 1)
			var dn_idx: int = clampi(current_gear - 1, 0, downshift_speeds.size() - 1)
			if current_gear < max_gear and speed_kmh > float(upshift_speeds[up_idx]):
				current_gear += 1
				shift_cooldown = 0.45
			elif current_gear > 1 and speed_kmh < float(downshift_speeds[dn_idx]):
				current_gear -= 1
				shift_cooldown = 0.40

	# Compute active gear ratio & simulated engine RPM
	var ratio: float = 0.0
	if current_gear == -1:
		ratio = float(spec["reverse_ratio"])
	elif current_gear >= 1 and current_gear <= max_gear:
		ratio = float(gear_ratios[current_gear - 1])

	var target_rpm: float = idle_rpm
	if ratio != 0.0:
		var wheel_rpm: float = (absf(forward_speed_ms) / (TAU * float(spec["wheel_radius"]))) * 60.0
		var rpm_scale: float = 4.4 if has_air_brakes else 3.2
		var thr_boost: float = 420.0 if has_air_brakes else 850.0
		target_rpm = clampf(idle_rpm + wheel_rpm * absf(ratio) * rpm_scale + throttle_in * thr_boost, idle_rpm, redline_rpm)
	else:
		target_rpm = idle_rpm + throttle_in * (redline_rpm - idle_rpm) * 0.65
	rpm = lerpf(rpm, target_rpm, clampf(delta * 5.8, 0.0, 1.0))

	# Torque curve factor
	var rpm_norm: float = clampf((rpm - idle_rpm) / maxf(1.0, redline_rpm - idle_rpm), 0.0, 1.0)
	var torque_curve: float = 0.78 + 0.34 * sin(rpm_norm * PI)

	# Compute traction force (Godot VehicleWheel3D +engine_force pushes +Z, so -Z forward uses NEGATIVE force)
	var base_force: float = float(spec["base_traction_force"])
	var applied_engine_force: float = 0.0
	if current_gear >= 1 and speed_kmh < max_speed:
		applied_engine_force = -throttle_in * base_force * (0.45 + 0.28 * ratio) * torque_curve
	elif current_gear == -1 and speed_kmh < 20.0:
		applied_engine_force = throttle_in * base_force * 0.85

	# Engine braking / exhaust retarder when coasting
	var engine_drag: float = 0.0
	if throttle_in < 0.05 and brake_in < 0.05 and speed_kmh > 3.0 and current_gear >= 1:
		var drag_base: float = 28.0 if has_air_brakes else 2.2
		engine_drag = drag_base * float(max_gear + 1 - current_gear) * 0.35

	# Air brake pressure simulation (buses only) + air brake release hiss trigger
	var emergency_drag: float = 0.0
	if has_air_brakes:
		if brake_in > 0.08:
			air_brake_psi = maxf(20.0, air_brake_psi - brake_in * 6.5 * delta)
		else:
			var recharge_rate: float = 4.2 + rpm_norm * 4.8
			air_brake_psi = minf(120.0, air_brake_psi + recharge_rate * delta)

		if air_brake_psi < 40.0:
			emergency_drag = (40.0 - air_brake_psi) * 8.0

		if brake_in > 0.35:
			_heavy_brake_timer += delta
		else:
			if _heavy_brake_timer >= 0.25 and audio_enabled and AudioManager != null:
				AudioManager.play_air_brake()
			_heavy_brake_timer = 0.0

	var brake_force: float = brake_in * float(spec["max_brake_force"]) + engine_drag + emergency_drag
	if handbrake_engaged:
		applied_engine_force = 0.0
		brake_force = maxf(brake_force, float(spec["handbrake_force"]))

	# Speed-sensitive steering
	var speed_frac: float = clampf(speed_kmh / maxf(45.0, max_speed * 0.88), 0.0, 1.0)
	var max_steer: float = lerpf(float(spec["max_steer_low_speed"]), float(spec["max_steer_high_speed"]), speed_frac)
	var target_steer: float = steer_in * max_steer
	current_steer = move_toward(current_steer, target_steer, float(spec["steer_speed"]) * delta)

	# Apply to VehicleWheel3D nodes
	for w: VehicleWheel3D in wheel_nodes:
		if w.use_as_steering:
			w.steering = current_steer
		if w.use_as_traction:
			w.engine_force = applied_engine_force
		w.brake = brake_force

	# Fuel & coolant temp simulation
	fuel_percent = maxf(0.0, fuel_percent - (0.004 + throttle_in * 0.018) * delta)
	var target_temp: float = 78.0 + rpm_norm * 11.0 + throttle_in * 4.0
	coolant_temp_c = lerpf(coolant_temp_c, target_temp, delta * 0.25)

	# AudioManager real-time engine & horn updates
	if audio_enabled and AudioManager != null:
		AudioManager.update_engine(rpm_norm, throttle_in, speed_kmh)
		AudioManager.set_horn(horn_active, vehicle_id)

	# Animate visual wheels, steering wheel/handlebar, doors, and lights
	_animate_visuals(delta, brake_in > 0.08)

	telemetry_updated.emit(get_telemetry())


func _animate_visuals(delta: float, braking: bool) -> void:
	# Spin tires around local X (-forward_speed / R because moving in -Z rolls top toward -Z)
	var radius: float = float(spec["wheel_radius"])
	wheel_spin_angle += (-forward_speed_ms / maxf(radius, 0.1)) * delta

	for w_name: String in wheel_visuals.keys():
		var w_vis: Node3D = wheel_visuals[w_name] as Node3D
		if not is_instance_valid(w_vis):
			continue
		var is_front: bool = (w_name == "Wheel_FL" or w_name == "Wheel_FR" or w_name == "Wheel_F")
		var steer_y: float = current_steer if is_front else 0.0
		w_vis.basis = Basis(Vector3.UP, steer_y) * Basis(Vector3.RIGHT, wheel_spin_angle)

		# Sync visual wheel Y position to live road contact under VehicleWheel3D
		var base_pos: Vector3 = wheel_base_positions.get(w_name, w_vis.position) as Vector3
		var target_y: float = base_pos.y
		var phys_w: VehicleWheel3D = wheel_physics_by_name.get(w_name, null) as VehicleWheel3D
		if phys_w != null and is_instance_valid(phys_w):
			var max_travel: float = phys_w.suspension_travel
			var space_state: PhysicsDirectSpaceState3D = get_world_3d().direct_space_state
			if space_state != null:
				var ray_from: Vector3 = to_global(phys_w.position)
				var ray_len: float = phys_w.wheel_rest_length + phys_w.wheel_radius + 0.08
				var ray_to: Vector3 = ray_from - global_transform.basis.y.normalized() * ray_len
				var query := PhysicsRayQueryParameters3D.create(ray_from, ray_to)
				query.exclude = [get_rid()]
				var hit: Dictionary = space_state.intersect_ray(query)
				if not hit.is_empty():
					var local_hit: Vector3 = to_local(hit["position"] as Vector3)
					var hub_y: float = local_hit.y + phys_w.wheel_radius
					target_y = clampf(hub_y, base_pos.y - max_travel, base_pos.y + max_travel)
				else:
					var droop_y: float = phys_w.position.y - phys_w.wheel_rest_length
					target_y = clampf(droop_y, base_pos.y - max_travel, base_pos.y + max_travel)
		var smooth_y: float = lerpf(w_vis.position.y, target_y, clampf(delta * 24.0, 0.0, 1.0))
		w_vis.position = Vector3(base_pos.x, smooth_y, base_pos.z)

	# Rotate bus steering wheel around local Z or tuk-tuk handlebar around local Y
	if steering_wheel_node != null and is_instance_valid(steering_wheel_node):
		if str(spec.get("steering_axis", "z")) == "y":
			steering_wheel_node.basis = steering_wheel_base_basis * Basis(Vector3.UP, current_steer * 1.0)
		else:
			steering_wheel_node.basis = steering_wheel_base_basis * Basis(Vector3.BACK, current_steer * 4.8)

	# Animate left-side passenger doors sliding open/closed (buses only)
	var target_door: float = 1.0 if doors_open else 0.0
	door_anim_progress = move_toward(door_anim_progress, target_door, delta * 2.2)
	if door_front_node != null and is_instance_valid(door_front_node):
		door_front_node.position = door_front_base_pos + Vector3(-0.14 * door_anim_progress, 0.0, 0.58 * door_anim_progress)
	if door_rear_node != null and is_instance_valid(door_rear_node):
		door_rear_node.position = door_rear_base_pos + Vector3(-0.14 * door_anim_progress, 0.0, 0.58 * door_anim_progress)

	# Blink turn signals: independent left/right meshes on Phase 3 buses, legacy combined fallback otherwise
	indicator_blink_timer += delta
	var blink_phase_on: bool = fmod(indicator_blink_timer, 0.7) < 0.35
	var blink_on: bool = (indicator_left_on or indicator_right_on) and blink_phase_on
	if indicator_left_mesh != null or indicator_right_mesh != null:
		for pair: Array in [[indicator_left_mesh, indicator_left_on], [indicator_right_mesh, indicator_right_on]]:
			var side_mesh: MeshInstance3D = pair[0] as MeshInstance3D
			var side_on: bool = bool(pair[1])
			if side_mesh != null and is_instance_valid(side_mesh) and side_mesh.get_surface_override_material_count() > 0:
				var smat: Material = side_mesh.get_active_material(0)
				if smat is StandardMaterial3D:
					(smat as StandardMaterial3D).emission_energy_multiplier = 3.4 if (side_on and blink_phase_on) else 0.22
	elif indicator_mesh != null and is_instance_valid(indicator_mesh) and indicator_mesh.get_surface_override_material_count() > 0:
		var imat: Material = indicator_mesh.get_active_material(0)
		if imat is StandardMaterial3D:
			(imat as StandardMaterial3D).emission_energy_multiplier = 3.2 if blink_on else 0.25

	# Brighten brake lights when braking
	if taillight_mesh != null and is_instance_valid(taillight_mesh):
		var tmat: Material = taillight_mesh.get_active_material(0)
		if tmat is StandardMaterial3D:
			(tmat as StandardMaterial3D).emission_energy_multiplier = 3.5 if braking else (1.1 if headlights_on else 0.35)


func _on_body_entered(body: Node) -> void:
	if speed_kmh > 1.5:
		vehicle_collision.emit(body, speed_kmh)


func get_telemetry() -> Dictionary:
	var fare_lkr: int = 100 + int(floor(trip_distance_km * 120.0))
	return {
		"vehicle_id": vehicle_id,
		"vehicle_name": str(spec.get("name", vehicle_id)),
		"route_label": str(spec.get("route_label", "ROUTE 187")),
		"idle_rpm": float(spec.get("idle_rpm", 650.0)),
		"redline_rpm": float(spec.get("redline_rpm", 2600.0)),
		"has_air_brakes": bool(spec.get("has_air_brakes", true)),
		"has_doors": bool(spec.get("has_doors", true)),
		"fare_lkr": fare_lkr,
		"trip_distance_km": trip_distance_km,
		"speed_kmh": speed_kmh,
		"rpm": rpm,
		"gear": current_gear,
		"gear_label": _format_gear(current_gear),
		"transmission_mode": GameState.transmission_mode,
		"air_brake_psi": air_brake_psi,
		"fuel_percent": fuel_percent,
		"coolant_temp_c": coolant_temp_c,
		"headlights": headlights_on,
		"doors_open": doors_open,
		"indicator_left": indicator_left_on,
		"indicator_right": indicator_right_on,
		"handbrake": handbrake_engaged,
		"horn": horn_active,
	}


func _format_gear(g: int) -> String:
	if g == -1:
		return "R"
	if g == 0:
		return "N"
	return str(g)
