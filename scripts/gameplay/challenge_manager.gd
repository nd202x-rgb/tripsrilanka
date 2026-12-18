class_name ChallengeManager
extends Node

## Fully playable Phase 3 challenges with input-visible objectives:
## [7] Time Trial, [8] Smooth Passenger Transport, [9] Precision Bus-Bay Parking,
## [0] cancel. Scoring uses checkpoints, collision/harsh-control inputs, parking
## alignment and door-open timing, then awards real LKR bonuses through GameState.

signal challenge_started(challenge_id: String)
signal challenge_completed(challenge_id: String, bonus_lkr: int)
signal challenge_failed(challenge_id: String)
signal score_updated(challenge_id: String, score: float)

const CHALLENGE_NAMES: Dictionary = {
	"time_trial": "TIME TRIAL",
	"smooth_transport": "SMOOTH PASSENGER TRANSPORT",
	"precision_parking": "PRECISION BUS-BAY PARKING",
}

# Smooth Passenger Transport completion contract: finish 4 bus stops within the
# time limit with a smoothness score; route completion also ends it early.
const SMOOTH_STOP_TARGET: int = 4
const SMOOTH_TIME_LIMIT: float = 420.0

var active_challenge: String = ""
var player: VehicleController = null
var route_manager: RouteManager = null
var passenger_system: PassengerSystem = null

var _elapsed: float = 0.0
var _time_limit: float = 420.0
var _checkpoint_count: int = 0
var _checkpoint_times: Array[float] = []
var _best_time_trial_s: float = 0.0

var _last_speed_kmh: float = 0.0
var _last_steer: float = 0.0
var _harsh_accel_events: int = 0
var _harsh_brake_events: int = 0
var _harsh_steer_events: int = 0
var _collision_events: int = 0
var _gentle_stops: int = 0
var _smooth_samples: int = 0
var _event_cooldown: float = 0.0

var _stops_completed: int = 0
var _parking_best_grade: String = ""
var _parking_best_score: float = 0.0
var _parking_feedback: String = ""
var _parking_completion_sent: bool = false
var _stop_entry_peak_speed: float = 0.0
var _player_was_in_stop_zone: bool = false
var _door_open_speed: float = 999.0
var _door_open_in_zone: bool = false
var _doors_were_open: bool = false

var _last_bonus: int = 0
var _last_message: String = ""


func setup(rm: RouteManager, ps: PassengerSystem, player_vehicle: VehicleController) -> void:
	route_manager = rm
	passenger_system = ps
	set_player(player_vehicle)
	if rm != null:
		if not rm.passengers_processed.is_connected(_on_passengers_processed):
			rm.passengers_processed.connect(_on_passengers_processed)
		if not rm.route_completed.is_connected(_on_route_completed):
			rm.route_completed.connect(_on_route_completed)
		if not rm.stop_reached.is_connected(_on_stop_reached):
			rm.stop_reached.connect(_on_stop_reached)


func set_player(player_vehicle: VehicleController) -> void:
	if player != null and is_instance_valid(player) and player.vehicle_collision.is_connected(_on_player_collision):
		player.vehicle_collision.disconnect(_on_player_collision)
	player = player_vehicle
	if player != null and is_instance_valid(player) and not player.vehicle_collision.is_connected(_on_player_collision):
		player.vehicle_collision.connect(_on_player_collision)


func start_challenge(challenge_id: String) -> void:
	if challenge_id not in CHALLENGE_NAMES:
		return
	active_challenge = challenge_id
	_elapsed = 0.0
	_checkpoint_count = 0
	_checkpoint_times.clear()
	_harsh_accel_events = 0
	_harsh_brake_events = 0
	_harsh_steer_events = 0
	_collision_events = 0
	_gentle_stops = 0
	_smooth_samples = 0
	_event_cooldown = 0.0
	_stops_completed = 0
	_parking_best_grade = ""
	_parking_best_score = 0.0
	_parking_feedback = ""
	_parking_completion_sent = false
	_stop_entry_peak_speed = 0.0
	_door_open_speed = 999.0
	_door_open_in_zone = false
	_last_bonus = 0
	_last_message = "OBJECTIVE STARTED"
	if player != null and is_instance_valid(player):
		_last_speed_kmh = player.speed_kmh
		_last_steer = player.current_steer
	challenge_started.emit(challenge_id)


func cancel_challenge() -> void:
	active_challenge = ""
	_elapsed = 0.0
	_last_message = "CHALLENGE CANCELLED"


func _on_stop_reached(_stop_id: String) -> void:
	if active_challenge != "time_trial":
		return
	_checkpoint_count += 1
	_checkpoint_times.append(_elapsed)
	score_updated.emit(active_challenge, float(_checkpoint_count))


func _on_player_collision(_body: Node, impact_speed_kmh: float) -> void:
	if active_challenge.is_empty():
		return
	_collision_events += 1
	_last_message = "COLLISION PENALTY %.0f KM/H" % impact_speed_kmh
	if active_challenge == "smooth_transport":
		score_updated.emit(active_challenge, get_smoothness_percent())


func _on_passengers_processed(_stop_id: String, boarded: int, alighted: int, fare: int) -> void:
	_stops_completed += 1

	if active_challenge == "smooth_transport":
		var gentle: bool = _stop_entry_peak_speed < 13.0 and _collision_events == 0
		if gentle:
			_gentle_stops += 1
		var bonus_s: int = int(fare * (0.75 if gentle else 0.20))
		if bonus_s > 0:
			GameState.add_money(bonus_s)
			_last_bonus = bonus_s
		_last_message = "GENTLE STOP BONUS Rs. %d" % bonus_s if gentle else "Harsh stop — reduced bonus Rs. %d" % bonus_s
		score_updated.emit(active_challenge, get_smoothness_percent())
		# Stop-count completion: the challenge has a real outcome instead of
		# running indefinitely.
		if _stops_completed >= SMOOTH_STOP_TARGET:
			_finish_smooth_transport(true)
	elif active_challenge == "precision_parking":
		_grade_precision_parking()

	_stop_entry_peak_speed = 0.0
	_player_was_in_stop_zone = false


func _grade_precision_parking() -> void:
	if player == null or not is_instance_valid(player) or route_manager == null:
		return
	var stop: Dictionary = route_manager.get_current_stop()
	if stop.is_empty():
		return
	var trigger: Vector3 = stop.get("trigger_pos", player.global_position) as Vector3
	var stop_right: Vector3 = (stop.get("right", Vector3.RIGHT) as Vector3).normalized()
	var stop_fwd: Vector3 = (stop.get("forward", Vector3.FORWARD) as Vector3).normalized()
	var rel: Vector3 = player.global_position - trigger
	rel.y = 0.0
	var lateral_err: float = absf(rel.dot(stop_right))
	var longitudinal_err: float = absf(rel.dot(stop_fwd))
	var bus_fwd: Vector3 = -player.global_transform.basis.z
	bus_fwd.y = 0.0
	bus_fwd = bus_fwd.normalized()
	var angular_err_deg: float = rad_to_deg(acos(clampf(bus_fwd.dot(stop_fwd), -1.0, 1.0)))

	var lateral_score: float = clampf(100.0 - lateral_err * 34.0, 0.0, 100.0)
	var longitudinal_score: float = clampf(100.0 - longitudinal_err * 12.0, 0.0, 100.0)
	var angle_score: float = clampf(100.0 - angular_err_deg * 3.4, 0.0, 100.0)
	var entry_score: float = clampf(100.0 - maxf(0.0, _stop_entry_peak_speed - 5.0) * 7.0, 0.0, 100.0)
	var door_score: float = 100.0 if (_door_open_in_zone and _door_open_speed < 4.5) else (55.0 if _door_open_speed < 8.0 else 10.0)
	var score: float = lateral_score * 0.24 + longitudinal_score * 0.20 + angle_score * 0.20 + entry_score * 0.16 + door_score * 0.20

	var grade: String = "BRONZE"
	var bonus: int = 250
	if score >= 86.0:
		grade = "GOLD"
		bonus = 900
	elif score >= 68.0:
		grade = "SILVER"
		bonus = 550
	GameState.add_money(bonus)
	_last_bonus = bonus
	if score > _parking_best_score:
		_parking_best_score = score
		_parking_best_grade = grade
	_parking_feedback = "%s %.0f%%  LAT %.1fm  ANG %.0f°  DOOR %.0f  +Rs.%d" % [grade, score, lateral_err, angular_err_deg, door_score, bonus]
	_last_message = _parking_feedback
	score_updated.emit(active_challenge, score)
	if _stops_completed >= 3 and not _parking_completion_sent:
		_parking_completion_sent = true
		challenge_completed.emit("precision_parking", bonus)


func _finish_smooth_transport(completed: bool) -> void:
	if active_challenge != "smooth_transport":
		return
	var smoothness: float = get_smoothness_percent()
	if completed and smoothness >= 35.0:
		# Final scoring: base completion award scaled by smoothness, plus a
		# per-gentle-stop premium. Collisions cap the achievable grade.
		var bonus: int = 400 + int(smoothness * 14.0) + _gentle_stops * 120
		if _collision_events > 0:
			bonus = int(bonus * 0.45)
		GameState.add_money(bonus)
		_last_bonus = bonus
		_last_message = "SMOOTH TRANSPORT COMPLETE %.0f%% +Rs.%d" % [smoothness, bonus]
		challenge_completed.emit("smooth_transport", bonus)
	else:
		var reason: String = "TIME EXPIRED" if not completed else "TOO ROUGH %.0f%%" % smoothness
		_last_message = "SMOOTH TRANSPORT FAILED — %s" % reason
		challenge_failed.emit("smooth_transport")
	active_challenge = ""


func _on_route_completed(_rid: String, _reward: int) -> void:
	if active_challenge == "smooth_transport":
		# Finishing the whole route early also completes the smooth challenge.
		_finish_smooth_transport(_stops_completed >= 2)
		return
	if active_challenge == "time_trial":
		var remaining: float = maxf(0.0, _time_limit - _elapsed)
		var bonus: int = 2000 + int(remaining * 25.0)
		if _best_time_trial_s <= 0.0 or _elapsed < _best_time_trial_s:
			_best_time_trial_s = _elapsed
			bonus += 1000
		GameState.add_money(bonus)
		_last_bonus = bonus
		_last_message = "TIME TRIAL COMPLETE +Rs.%d" % bonus
		challenge_completed.emit("time_trial", bonus)
		active_challenge = ""


func _process(delta: float) -> void:
	if player == null or not is_instance_valid(player):
		return
	_update_parking_inputs()
	if active_challenge.is_empty():
		return

	_elapsed += delta
	_event_cooldown = maxf(0.0, _event_cooldown - delta)

	if active_challenge == "time_trial":
		if _elapsed > _time_limit:
			_last_message = "TIME EXPIRED"
			challenge_failed.emit("time_trial")
			active_challenge = ""
	elif active_challenge == "smooth_transport":
		_sample_smoothness(delta)
		# Time-based completion/failure: never runs indefinitely.
		if _elapsed > SMOOTH_TIME_LIMIT:
			_finish_smooth_transport(_stops_completed >= 2)


func _update_parking_inputs() -> void:
	if route_manager == null:
		return
	var stop: Dictionary = route_manager.get_current_stop()
	var in_zone: bool = false
	if not stop.is_empty():
		in_zone = player.global_position.distance_to(stop.get("trigger_pos", player.global_position) as Vector3) < PassengerSystem.TRIGGER_RADIUS
	if in_zone:
		_stop_entry_peak_speed = maxf(_stop_entry_peak_speed, player.speed_kmh)
	elif _player_was_in_stop_zone:
		_stop_entry_peak_speed = 0.0
	_player_was_in_stop_zone = in_zone

	if player.doors_open and not _doors_were_open:
		_door_open_speed = player.speed_kmh
		_door_open_in_zone = in_zone
	elif not player.doors_open and _doors_were_open:
		_door_open_speed = 999.0
		_door_open_in_zone = false
	_doors_were_open = player.doors_open


func _sample_smoothness(delta: float) -> void:
	var dv_kmh: float = player.speed_kmh - _last_speed_kmh
	var accel_ms2: float = (dv_kmh / 3.6) / maxf(delta, 0.001)
	var steer_rate: float = absf(player.current_steer - _last_steer) / maxf(delta, 0.001)
	if _event_cooldown <= 0.0:
		if accel_ms2 > 3.0:
			_harsh_accel_events += 1
			_event_cooldown = 0.45
		elif accel_ms2 < -4.6:
			_harsh_brake_events += 1
			_event_cooldown = 0.45
		elif steer_rate > 1.55 and player.speed_kmh > 12.0:
			_harsh_steer_events += 1
			_event_cooldown = 0.45
	_smooth_samples += 1
	_last_speed_kmh = player.speed_kmh
	_last_steer = player.current_steer
	if _smooth_samples % 30 == 0:
		score_updated.emit(active_challenge, get_smoothness_percent())


func get_smoothness_percent() -> float:
	var penalties: float = float(_harsh_accel_events * 4 + _harsh_brake_events * 6 + _harsh_steer_events * 5 + _collision_events * 18)
	var rewards: float = float(_gentle_stops * 4)
	return clampf(100.0 - penalties + rewards, 0.0, 100.0)


func get_challenge_status() -> Dictionary:
	if active_challenge.is_empty():
		return {
			"active": false,
			"hint": "[7] TIME TRIAL   [8] SMOOTH   [9] PARKING   [0] CANCEL",
			"message": _last_message,
		}
	var status: Dictionary = {
		"active": true,
		"challenge_id": active_challenge,
		"challenge_name": str(CHALLENGE_NAMES.get(active_challenge, active_challenge)),
		"elapsed_s": _elapsed,
		"bonus_lkr": _last_bonus,
		"message": _last_message,
	}
	match active_challenge:
		"time_trial":
			var next_name: String = "—"
			if route_manager != null:
				next_name = str(route_manager.get_current_stop().get("name", "—"))
			status["time_remaining_s"] = maxf(0.0, _time_limit - _elapsed)
			status["checkpoint_count"] = _checkpoint_count
			status["next_checkpoint"] = next_name
			status["best_time_s"] = _best_time_trial_s
			status["objective"] = "COMPLETE ROUTE BEFORE TIME RUNS OUT"
		"smooth_transport":
			status["smoothness"] = get_smoothness_percent()
			status["harsh_events"] = _harsh_accel_events + _harsh_brake_events + _harsh_steer_events
			status["collisions"] = _collision_events
			status["stops_completed"] = _stops_completed
			status["stop_target"] = SMOOTH_STOP_TARGET
			status["time_remaining_s"] = maxf(0.0, SMOOTH_TIME_LIMIT - _elapsed)
			status["objective"] = "COMPLETE %d STOPS SMOOTHLY BEFORE TIME RUNS OUT" % SMOOTH_STOP_TARGET
		"precision_parking":
			status["best_grade"] = _parking_best_grade
			status["best_score"] = _parking_best_score
			status["feedback"] = _parking_feedback
			status["stops_completed"] = _stops_completed
			status["objective"] = "ALIGN, STOP GENTLY, THEN OPEN DOORS IN THE BAY"
	return status
