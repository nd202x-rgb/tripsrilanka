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
var _stop_wait: float = 0.0
var _bus_stop_cooldown: float = 0.0
var _bob_time: float = 0.0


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
	_load_model()
	_update_transform(0.0)


func _base_lateral() -> float:
	# Sri Lankan left-hand traffic: for travel in direction_sign, left side of travel direction.
	# Curve basis -Z points along increasing offset; right vector = +X.
	return -float(direction_sign) * (ColomboNegomboData.LANE_OFFSET - width_m * 0.22) - float(direction_sign) * lane_edge_bias


func _load_model() -> void:
	if model_path.is_empty() or not ResourceLoader.exists(model_path):
		push_warning("TrafficVehicle: missing model " + model_path)
		return
	var packed: PackedScene = load(model_path) as PackedScene
	if packed == null:
		return
	_visual = packed.instantiate() as Node3D
	_visual.name = "TrafficModel"
	add_child(_visual)
	# Collect wheel nodes for spin animation
	var stack: Array[Node] = [_visual]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if n is Node3D and (n.name as String).begins_with("Wheel_"):
			# Only top-level wheel groups (not rims/hubs/spokes children)
			var nm: String = n.name
			if nm in ["Wheel_FL", "Wheel_FR", "Wheel_RL", "Wheel_RR", "Wheel_F", "Wheel_Front", "Wheel_Rear"]:
				_wheels.append(n as Node3D)
		for c: Node in n.get_children():
			stack.append(c)


func _physics_process(delta: float) -> void:
	if _curve == null or _manager == null:
		return
	var curve_len: float = _curve.get_baked_length()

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

	# Filtering two/three-wheelers can creep past stopped queues along the edge
	if can_filter and blocked_hard and current_speed_kmh < 8.0:
		target_speed = 9.0
		blocked_hard = false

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
	if curve_offset > curve_len - 12.0:
		curve_offset = 14.0
	elif curve_offset < 12.0:
		curve_offset = curve_len - 14.0

	# === 7. Lateral positioning / overtake drift ===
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
	_lateral = lerpf(_lateral, desired_lat, clampf(delta * 1.4, 0.0, 1.0))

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


func get_global_positions() -> Array[Vector3]:
	return [global_position]
