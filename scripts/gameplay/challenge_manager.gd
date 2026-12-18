class_name ChallengeManager
extends Node

## Playable challenge modes: Time Trial, Smooth Passenger Transport and
## Precision Bus-Bay Parking, with timers, scoring and LKR bonuses.

signal challenge_started(challenge_id: String)
signal challenge_completed(challenge_id: String, bonus_lkr: int)
signal challenge_failed(challenge_id: String)
signal score_updated(challenge_id: String, score: float)

var active_challenge: String = ""
var player: VehicleController = null
var route_manager: RouteManager = null
var passenger_system: PassengerSystem = null

var _elapsed: float = 0.0
var _time_limit: float = 0.0
var _smooth_events: int = 0
var _smooth_samples: int = 0
var _last_speed: float = 0.0
var _stops_completed: int = 0
var _parking_best_grade: String = ""


func setup(rm: RouteManager, ps: PassengerSystem, player_vehicle: VehicleController) -> void:
	route_manager = rm
	passenger_system = ps
	player = player_vehicle
	if rm != null:
		rm.passengers_processed.connect(_on_passengers_processed)
		rm.route_completed.connect(_on_route_completed)


func start_challenge(challenge_id: String) -> void:
	active_challenge = challenge_id
	_elapsed = 0.0
	_smooth_events = 0
	_smooth_samples = 0
	_stops_completed = 0
	_parking_best_grade = ""
	match challenge_id:
		"time_trial":
			_time_limit = 420.0 # full route within 7 minutes
		"smooth_transport":
			_time_limit = 0.0
		"precision_parking":
			_time_limit = 0.0
	challenge_started.emit(challenge_id)


func cancel_challenge() -> void:
	active_challenge = ""
	_elapsed = 0.0


func _on_passengers_processed(_stop_id: String, _b: int, _a: int, fare: int) -> void:
	_stops_completed += 1
	if active_challenge == "precision_parking" and player != null:
		# Grade parking: entry speed + alignment inside zone
		var grade: String = "BRONZE"
		var bonus: int = 250
		if player.speed_kmh < 1.5:
			grade = "GOLD"
			bonus = 750
		elif player.speed_kmh < 3.0:
			grade = "SILVER"
			bonus = 450
		_parking_best_grade = grade
		GameState.add_money(bonus)
		score_updated.emit(active_challenge, float(bonus))
	elif active_challenge == "smooth_transport":
		var bonus_s: int = int(fare * 0.5)
		GameState.add_money(bonus_s)


func _on_route_completed(_rid: String, _reward: int) -> void:
	if active_challenge == "time_trial":
		var remaining: float = maxf(0.0, _time_limit - _elapsed)
		var bonus: int = 2000 + int(remaining * 25.0)
		GameState.add_money(bonus)
		challenge_completed.emit("time_trial", bonus)
		active_challenge = ""


func _process(delta: float) -> void:
	if active_challenge.is_empty() or player == null or not is_instance_valid(player):
		return
	_elapsed += delta

	if active_challenge == "time_trial":
		if _elapsed > _time_limit:
			challenge_failed.emit("time_trial")
			active_challenge = ""
	elif active_challenge == "smooth_transport":
		# Sample harsh acceleration/braking events
		var dv: float = absf(player.speed_kmh - _last_speed)
		if dv / maxf(delta, 0.001) > 240.0: # harsh delta-v km/h per second
			_smooth_events += 1
		_smooth_samples += 1
		_last_speed = player.speed_kmh
		if _smooth_samples % 30 == 0:
			score_updated.emit(active_challenge, get_smoothness_percent())


func get_smoothness_percent() -> float:
	if _smooth_samples == 0:
		return 100.0
	return clampf(100.0 - float(_smooth_events) / maxf(1.0, float(_smooth_samples) / 20.0) * 8.0, 0.0, 100.0)


func get_challenge_status() -> Dictionary:
	if active_challenge.is_empty():
		return {"active": false}
	var status: Dictionary = {
		"active": true,
		"challenge_id": active_challenge,
		"elapsed_s": _elapsed,
	}
	match active_challenge:
		"time_trial":
			status["time_remaining_s"] = maxf(0.0, _time_limit - _elapsed)
			status["objective"] = "COMPLETE THE ROUTE BEFORE TIME RUNS OUT"
		"smooth_transport":
			status["smoothness"] = get_smoothness_percent()
			status["objective"] = "DRIVE SMOOTHLY — AVOID HARSH BRAKING"
		"precision_parking":
			status["best_grade"] = _parking_best_grade
			status["stops_completed"] = _stops_completed
			status["objective"] = "PARK PRECISELY IN THE GLOWING BUS BAY"
	return status
