class_name TrafficVehicle
extends Node3D

## Lightweight kinematic AI traffic vehicle following the Colombo-Negombo A3 Curve3D
## on the correct Sri Lankan LEFT-HAND lane. Brakes smoothly behind slower traffic,
## the player, red lights and the Ja-Ela railway barrier; cautious overtake logic.

var model_path: String = ""
var direction_sign: int = 1 # +1 = northbound (increasing curve offset), -1 = southbound
var base_speed_kmh: float = 45.0
var length_m: float = 4.5
var width_m: float = 1.8
var lane_edge_bias: float = 0.0 # extra meters toward left edge (tuk-tuks/motorcycles)
var driver_aggression: float = 1.0
var is_bus: bool = false
var can_filter: bool = false # motorcycles/tuk-tuks gently edge past queued traffic

var curve_offset: float = 0.0
var current_speed_kmh: float = 0.0

var _manager: Node = null
var _curve: Curve3D = null
var _visual: Node3D = null
var _wheels: Array[Node3D] = []
var _wheel_spin: float = 0.0
var _lateral: float = 0.0
var _overtake_timer: float = 0.0
var _overtake_side: float = 0.0 # 0 = none, +1 = shifting right to overtake
var _filter_active: bool = false # edge-filtering past a stopped queue
var _stop_wait: float = 0.0
var _bus_stop_cooldown: float = 0.0
var _bob_time: float = 0.0
var _collision_body: AnimatableBody3D = null
var _collision_shape: CollisionShape3D = null
var _mesh_instances: Array[MeshInstance3D] = []
var _recycle_state: int = 0 # 0 running, 1 hidden depot pause, 2 fading in
var _recycle_timer: float = 0.0


func setup(manager: Node, curve: Curve3D, mpath: String, dir_sign: int, start_offset: float, speed_kmh: float, veh_len: float, veh_width: float, edge_bias: float = 0.0) -> void:
	_manager = manager
	_curve = curve
	model_path = mpath
	direction_sign = dir_sign
	curve_offset = start_offset
	base_speed_kmh = speed_kmh
	length_m = veh_len
	width_m = veh_width
	lane_edge_bias = edge_bias
	driver_aggression = randf_range(0.9, 1.1)
	_lateral = _base_lateral()
	_create_collision_body()
	_load_model()
	_update_transform(0.0)


func _base_lateral() -> float:
	# Sri Lankan left-hand traffic: for travel in direction_sign, left side of travel direction.
	# Curve basis -Z points along increasing offset; right vector = +X.
	return -float(direction_sign) * (ColomboNegomboData.LANE_OFFSET - width_m * 0.22) - float(direction_sign) * lane_edge_bias


func _create_collision_body() -> void:
	# Kinematic visual followers still need real physics blockers so the player
	# cannot intersect them from the side/rear. AnimatableBody3D follows the
	# path-driven parent transform without requiring 28 full vehicle simulations.
	_collision_body = AnimatableBody3D.new()
	_collision_body.name = "AICollisionBody"
	_collision_body.sync_to_physics = true
	var shape := CollisionShape3D.new()
	shape.name = "ChassisShape"
	var box := BoxShape3D.new()
	var height_m: float = 2.75 if length_m > 7.0 else (2.1 if length_m > 5.2 else 1.45)
	box.size = Vector3(width_m * 0.92, height_m, length_m * 0.92)
	_collision_shape = shape
	shape.shape = box
	shape.position = Vector3(0.0, height_m * 0.5 + 0.08, 0.0)
	_collision_body.add_child(shape)
	add_child(_collision_body)


func _load_model() -> void:
	if model_path.is_empty() or not ResourceLoader.exists(model_path):
		push_warning("TrafficVehicle: missing model " + model_path)
		return
	var packed: PackedScene = load(model_path) as PackedScene
	if packed == null:
		return
	_visual = packed.instantiate() as Node3D
	VehicleMaterialTuner.tune_vehicle_materials(_visual, model_path)
	_visual.name = "TrafficModel"
	add_child(_visual)
	VehicleMaterialTuner.add_contact_shadow_card(self, length_m, width_m)
	# Collect wheel nodes for spin animation
	var stack: Array[Node] = [_visual]
	var cc0_wheel_meshes: Array[MeshInstance3D] = []
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if n is MeshInstance3D:
			_mesh_instances.append(n as MeshInstance3D)
		if n is Node3D and (n.name as String).begins_with("Wheel_"):
			# Only top-level wheel groups (not rims/hubs/spokes children)
			var nm: String = n.name
			if nm in ["Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR", "Wheel_F", "Wheel_Front", "Wheel_Rear"]:
				_wheels.append(n as Node3D)
		elif n is MeshInstance3D and (n.name as String).to_lower().begins_with("wheel_"):
			# CC0 traffic bases bake wheels as lowercase world-space meshes
			# (e.g. wheel_RR_mesh_1); collect them for pivot rebuild below.
			cc0_wheel_meshes.append(n as MeshInstance3D)
		for c: Node in n.get_children():
			stack.append(c)
	# Rebuild CC0 baked wheel meshes around their own geometric center so they
	# can genuinely spin: reparent each wheel mesh into a fresh pivot Node3D
	# placed at the wheel center, offsetting the mesh by the negative center.
	for wm: MeshInstance3D in cc0_wheel_meshes:
		if not is_instance_valid(wm) or wm.mesh == null:
			continue
		var aabb: AABB = wm.mesh.get_aabb()
		var center: Vector3 = aabb.get_center()
		# Skip degenerate/oversized meshes mistakenly tagged as wheels
		if aabb.size.length() < 0.05 or aabb.size.length() > 2.2:
			continue
		var parent: Node = wm.get_parent()
		if parent == null:
			continue
		var pivot := Node3D.new()
		pivot.name = "WheelPivot_" + wm.name
		parent.add_child(pivot)
		pivot.transform = wm.transform
		pivot.position += center
		parent.remove_child(wm)
		pivot.add_child(wm)
		wm.transform = Transform3D.IDENTITY
		wm.position = -center
		_wheels.append(pivot)


func _physics_process(delta: float) -> void:
	if _curve == null or _manager == null:
		return
	var curve_len: float = _curve.get_baked_length()

	# Corridor-end recycling uses a hidden depot pause plus fade-in. Vehicles are
	# never teleported while visible, avoiding the classic endpoint pop-in/out.
	if _recycle_state == 1:
		current_speed_kmh = 0.0
		_recycle_timer -= delta
		if _recycle_timer <= 0.0:
			# Ask the manager for a genuinely clear, jittered entry slot. If the
			# corridor entrance is occupied, remain hidden in the depot briefly and
			# retry instead of teleporting into another vehicle and causing pileups.
			var clear_offset: float = _manager.find_clear_recycle_offset(self)
			if clear_offset < 0.0:
				_recycle_timer = randf_range(0.35, 0.95)
				return
			curve_offset = clear_offset
			_lateral = _base_lateral()
			_overtake_side = 0.0
			_overtake_timer = 0.0
			_filter_active = false
			_update_transform(0.0)
			_set_fade_alpha(0.0)
			visible = true
			if _collision_shape != null:
				_collision_shape.disabled = true
			_recycle_state = 2
			_recycle_timer = 0.0
		return
	elif _recycle_state == 2:
		_recycle_timer += delta
		_set_fade_alpha(clampf(_recycle_timer / 0.9, 0.0, 1.0))
		if _recycle_timer >= 0.45 and _collision_shape != null:
			_collision_shape.disabled = false
		if _recycle_timer >= 0.9:
			_set_fade_alpha(1.0)
			_recycle_state = 0
		# Continue into normal movement below while fading in; no frozen ghost vehicle.

	# === 1. Determine target speed from obstacles ahead ===
	var scan_dist: float = clampf(current_speed_kmh * 0.55, 12.0, 35.0)
	var target_speed: float = base_speed_kmh * driver_aggression
	var blocked_hard: bool = false

	var ahead: Dictionary = _manager.scan_ahead(self, scan_dist)
	if ahead.get("blocked", false):
		var gap: float = float(ahead.get("gap_m", 10.0))
		var lead_speed: float = float(ahead.get("speed_kmh", 0.0))
		var min_gap: float = clampf(length_m * 0.55, 2.5, 4.5) + current_speed_kmh * 0.08
		if gap < min_gap:
			target_speed = 0.0
			blocked_hard = true
		else:
			target_speed = minf(target_speed, maxf(0.0, lead_speed + (gap - min_gap) * 1.6))
		# Cautious overtake of slow lorries/tuk-tuks when clear
		if bool(ahead.get("slow_lead", false)) and not can_filter and _overtake_side == 0.0 and current_speed_kmh < base_speed_kmh * 0.55:
			_overtake_timer += delta
			if _overtake_timer > 2.2 and _manager.is_opposite_lane_clear(self):
				_overtake_side = 1.0
				_overtake_timer = 0.0
		else:
			_overtake_timer = 0.0
	else:
		_overtake_timer = 0.0

	# Filtering two/three-wheelers can creep past stopped queues along the edge.
	# Crucially this also shifts them laterally toward the road edge so they
	# physically ride AROUND the queue instead of clipping through the vehicle
	# ahead; the lateral shift additionally moves them out of the same-lane
	# scan corridor so their path genuinely clears the lead vehicle.
	if can_filter and blocked_hard and current_speed_kmh < 8.0:
		target_speed = 9.0
		blocked_hard = false
		_filter_active = true
	elif not ahead.get("blocked", false):
		_filter_active = false

	# === 2. Traffic lights ===
	var tl_stop: float = _manager.red_light_stop_distance(self)
	if tl_stop >= 0.0:
		if tl_stop < 3.5:
			target_speed = 0.0
			blocked_hard = true
		else:
			target_speed = minf(target_speed, clampf((tl_stop - 2.0) * 2.2, 0.0, target_speed))

	# === 3. Railway crossing ===
	var xc_stop: float = _manager.railway_stop_distance(self)
	if xc_stop >= 0.0:
		if xc_stop < 4.5:
			target_speed = 0.0
			blocked_hard = true
		else:
			target_speed = minf(target_speed, clampf((xc_stop - 3.0) * 2.4, 0.0, target_speed))

	# === 4. AI buses pause at bus stops ===
	_bus_stop_cooldown = maxf(0.0, _bus_stop_cooldown - delta)
	if is_bus and _stop_wait <= 0.0 and _bus_stop_cooldown <= 0.0:
		var stop_d: float = _manager.bus_stop_pullin_distance(self)
		if stop_d >= 0.0 and stop_d < 26.0:
			target_speed = minf(target_speed, clampf((stop_d - 4.0) * 1.8, 0.0, target_speed))
			if stop_d < 6.5 and current_speed_kmh < 2.0:
				_stop_wait = randf_range(3.0, 7.0)
				_bus_stop_cooldown = 30.0
	if _stop_wait > 0.0:
		_stop_wait -= delta
		target_speed = 0.0
		blocked_hard = true

	# === 5. Smooth accel/brake ===
	var speed_ms: float = current_speed_kmh / 3.6
	var target_ms: float = target_speed / 3.6
	if target_ms > speed_ms:
		speed_ms = minf(target_ms, speed_ms + 4.2 * delta) # gentle acceleration
	else:
		var decel: float = 7.5 if blocked_hard else 4.8
		speed_ms = maxf(target_ms, speed_ms - decel * delta)
	current_speed_kmh = speed_ms * 3.6

	# === 6. Advance along curve, recycle at corridor ends cleanly ===
	curve_offset += float(direction_sign) * speed_ms * delta
	if curve_offset > curve_len - 2.5:
		curve_offset = curve_len - 2.5
		_begin_hidden_recycle()
	elif curve_offset < 2.5:
		curve_offset = 2.5
		_begin_hidden_recycle()

	# === 7. Lateral positioning / overtake drift ===
	# CONTINUOUS overtake safety monitoring: the pre-commit corridor check is
	# only a snapshot, so while committed we re-scan the opposing lane every
	# physics frame.  If an opposing AI vehicle or the player enters the passing
	# corridor after the overtake has started, ABORT immediately: drop back into
	# the home lane and brake behind the slow lead vehicle instead of clipping.
	if _overtake_side > 0.0:
		if not _manager.is_opposite_lane_clear(self, -14.0, 38.0):
			_overtake_side = 0.0
			_overtake_timer = -2.6 # cooling period before a re-attempt is allowed
			# Evasion braking: shed speed so the tuck-back-in happens behind the
			# vehicle being passed rather than alongside it.
			current_speed_kmh = maxf(0.0, current_speed_kmh - 26.0 * delta * 3.0)
			target_speed = minf(target_speed, base_speed_kmh * 0.4)
	var base_lat: float = _base_lateral()
	var desired_lat: float = base_lat
	if _overtake_side > 0.0:
		desired_lat = base_lat + float(direction_sign) * 2.6
		# Return to lane once ahead is clear again
		if not ahead.get("blocked", false) and current_speed_kmh > base_speed_kmh * 0.7:
			_overtake_side = 0.0
	# Buses pull slightly toward the bay when dwelling at a stop
	if _stop_wait > 0.0:
		desired_lat = base_lat - float(direction_sign) * 1.15
	# Filtering bikes/tuk-tuks hug the outer edge while creeping past a queue
	if _filter_active:
		desired_lat = base_lat - float(direction_sign) * 1.35
	_lateral = lerpf(_lateral, desired_lat, clampf(delta * 1.4, 0.0, 1.0))

	# Fade smoothly over the final approach to either corridor end; the hidden
	# depot pause above then recycles only after the vehicle is visually gone.
	var end_fade: float = 1.0
	if direction_sign > 0:
		end_fade = clampf((curve_len - 2.5 - curve_offset) / 18.0, 0.0, 1.0)
	else:
		end_fade = clampf((curve_offset - 2.5) / 18.0, 0.0, 1.0)
	if _recycle_state == 2:
		end_fade = minf(end_fade, clampf(_recycle_timer / 0.9, 0.0, 1.0))
	_set_fade_alpha(end_fade)

	_update_transform(delta)


func _update_transform(delta: float) -> void:
	var xf: Transform3D = _curve.sample_baked_with_rotation(curve_offset, true)
	var right_v: Vector3 = xf.basis.x.normalized()
	var pos: Vector3 = xf.origin + right_v * _lateral
	# Tiny suspension bob for life
	_bob_time += delta
	pos.y += 0.02 + sin(_bob_time * 7.0) * 0.008 * clampf(current_speed_kmh / 30.0, 0.0, 1.0)

	var fwd: Vector3 = (-xf.basis.z).normalized() * float(direction_sign)
	var basis := Basis.looking_at(Vector3(fwd.x, 0.0, fwd.z).normalized(), Vector3.UP)
	global_transform = Transform3D(basis, pos)

	# Spin wheels proportional to distance travelled
	if not _wheels.is_empty():
		_wheel_spin += (current_speed_kmh / 3.6) * delta / 0.34
		for w: Node3D in _wheels:
			if is_instance_valid(w):
				w.rotation.x = _wheel_spin


func _begin_hidden_recycle() -> void:
	if _recycle_state != 0:
		return
	_recycle_state = 1
	_recycle_timer = 1.15
	current_speed_kmh = 0.0
	_set_fade_alpha(0.0)
	visible = false
	if _collision_shape != null:
		_collision_shape.disabled = true


func _set_fade_alpha(alpha: float) -> void:
	# GeometryInstance3D transparency is inverted: 0 opaque, 1 fully transparent.
	var transparency_value: float = clampf(1.0 - alpha, 0.0, 1.0)
	for mi: MeshInstance3D in _mesh_instances:
		if is_instance_valid(mi):
			mi.transparency = transparency_value


func get_global_positions() -> Array[Vector3]:
	return [global_position]
