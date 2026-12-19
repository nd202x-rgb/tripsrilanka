extends Node

## Central Sri Lankan Vehicle & Ambience Soundscape Manager (Autoload: AudioManager).
## Loads all 11 synthesized PCM WAV assets from res://assets/audio/ and provides
## smooth RPM/throttle-modulated engine loops, horns, air brake hiss, door slide,
## conductor bell ding, Colombo street ambience, and tropical monsoon rain.

const AUDIO_PATHS: Dictionary = {
	"ashok_leyland_diesel": "res://assets/audio/ashok_leyland_diesel.wav",
	"sltb_diesel": "res://assets/audio/sltb_diesel.wav",
	"tuktuk_engine": "res://assets/audio/tuktuk_engine.wav",
	"car_engine": "res://assets/audio/car_engine.wav",
	"air_brake": "res://assets/audio/air_brake.wav",
	"bus_air_horn": "res://assets/audio/bus_air_horn.wav",
	"tuktuk_horn": "res://assets/audio/tuktuk_horn.wav",
	"door_open": "res://assets/audio/door_open.wav",
	"bell_ding": "res://assets/audio/bell_ding.wav",
	"street_ambience": "res://assets/audio/street_ambience.wav",
	"rain_loop": "res://assets/audio/rain_loop.wav",
}

const LOOPING_KEYS: PackedStringArray = [
	"ashok_leyland_diesel",
	"sltb_diesel",
	"tuktuk_engine",
	"car_engine",
	"street_ambience",
	"rain_loop",
]

var _streams: Dictionary = {} # key -> AudioStream
var _active_vehicle_id: String = "ashok_leyland_viking"
var _rain_intensity: float = 0.0
var _horn_playing: bool = false
var _last_air_brake_msec: int = -10000

var engine_player: AudioStreamPlayer
var horn_player: AudioStreamPlayer
var sfx_air_brake_player: AudioStreamPlayer
var sfx_door_player: AudioStreamPlayer
var sfx_bell_player: AudioStreamPlayer
var ambience_player: AudioStreamPlayer
var rain_player: AudioStreamPlayer


func _ready() -> void:
	# Dummy/headless validation cannot mix audio and otherwise leaves active WAV
	# playback objects allocated at immediate --quit shutdown. Interactive runs
	# initialize the complete soundscape normally.
	if DisplayServer.get_name() == "headless":
		return
	_load_all_streams()
	_create_players()
	_start_ambience()
	set_vehicle_audio(GameState.selected_vehicle_id)


func _exit_tree() -> void:
	# Explicitly release active playback objects before autoload teardown; this
	# avoids spurious ObjectDB leak warnings when movie recordings quit cleanly.
	for p: AudioStreamPlayer in [engine_player, horn_player, sfx_air_brake_player, sfx_door_player, sfx_bell_player, ambience_player, rain_player]:
		if p != null and is_instance_valid(p):
			p.stop()
			p.stream = null
	_streams.clear()


func _load_all_streams() -> void:
	for key: String in AUDIO_PATHS.keys():
		var path: String = str(AUDIO_PATHS[key])
		if not ResourceLoader.exists(path):
			push_warning("AudioManager: Missing audio asset at %s" % path)
			continue
		var res: Resource = load(path)
		if res is AudioStream:
			var stream: AudioStream = res
			if key in LOOPING_KEYS and stream is AudioStreamWAV:
				var wav_dup: AudioStreamWAV = (stream as AudioStreamWAV).duplicate() as AudioStreamWAV
				wav_dup.loop_mode = AudioStreamWAV.LOOP_FORWARD
				wav_dup.loop_begin = 0
				var bytes_per_sample: int = 2 if wav_dup.format == AudioStreamWAV.FORMAT_16_BITS else 1
				var channels: int = 2 if wav_dup.stereo else 1
				var total_frames: int = int(wav_dup.data.size() / maxi(1, bytes_per_sample * channels))
				if total_frames > 0:
					wav_dup.loop_end = total_frames
				stream = wav_dup
			_streams[key] = stream


func _create_players() -> void:
	engine_player = _make_player("EnginePlayer")
	horn_player = _make_player("HornPlayer")
	sfx_air_brake_player = _make_player("AirBrakePlayer")
	sfx_door_player = _make_player("DoorPlayer")
	sfx_bell_player = _make_player("BellPlayer")
	ambience_player = _make_player("AmbiencePlayer")
	rain_player = _make_player("RainPlayer")


func _make_player(node_name: String) -> AudioStreamPlayer:
	var p := AudioStreamPlayer.new()
	p.name = node_name
	p.bus = "Master"
	add_child(p)
	return p


func _start_ambience() -> void:
	var amb_stream: AudioStream = _streams.get("street_ambience", null) as AudioStream
	if ambience_player != null and amb_stream != null:
		ambience_player.stream = amb_stream
		ambience_player.volume_db = _linear_to_db_safe(GameState.master_volume * GameState.ambience_volume * 0.42)
		ambience_player.play()

	var rain_stream: AudioStream = _streams.get("rain_loop", null) as AudioStream
	if rain_player != null and rain_stream != null:
		rain_player.stream = rain_stream
		rain_player.volume_db = -80.0


func _linear_to_db_safe(lin: float) -> float:
	if lin <= 0.0005:
		return -80.0
	return clampf(linear_to_db(lin), -80.0, 6.0)


func _engine_key_for_vehicle(vehicle_id: String) -> String:
	match vehicle_id:
		"sltb_red_bus":
			return "sltb_diesel"
		"bajaj_re_tuktuk":
			return "tuktuk_engine"
		"car", "commuter_car":
			return "car_engine"
		"ashok_leyland_viking", _:
			return "ashok_leyland_diesel"


func _horn_key_for_vehicle(vehicle_id: String) -> String:
	match vehicle_id:
		"bajaj_re_tuktuk":
			return "tuktuk_horn"
		_:
			return "bus_air_horn"


func set_vehicle_audio(vehicle_id: String) -> void:
	_active_vehicle_id = vehicle_id
	if engine_player == null:
		return
	var eng_key: String = _engine_key_for_vehicle(vehicle_id)
	var eng_stream: AudioStream = _streams.get(eng_key, null) as AudioStream
	if eng_stream != null:
		if engine_player.stream != eng_stream:
			engine_player.stream = eng_stream
			engine_player.pitch_scale = 0.80
			engine_player.volume_db = _linear_to_db_safe(GameState.master_volume * GameState.engine_volume * 0.35)
			engine_player.play()
		elif not engine_player.playing:
			engine_player.play()


## Alias matching Phase 2 spec wording.
func set_vehicle_profile(vehicle_id: String) -> void:
	set_vehicle_audio(vehicle_id)


func update_engine(rpm_norm: float, throttle: float, speed_kmh: float) -> void:
	if engine_player == null or engine_player.stream == null:
		return
	var rn: float = clampf(rpm_norm, 0.0, 1.0)
	var thr: float = clampf(throttle, 0.0, 1.0)
	var spd_factor: float = clampf(speed_kmh / 80.0, 0.0, 1.0)

	var min_pitch: float = 0.72
	var max_pitch: float = 1.85
	if _active_vehicle_id == "bajaj_re_tuktuk":
		min_pitch = 0.78
		max_pitch = 2.15

	var target_pitch: float = lerpf(min_pitch, max_pitch, rn * 0.85 + spd_factor * 0.15)
	engine_player.pitch_scale = lerpf(engine_player.pitch_scale, clampf(target_pitch, 0.5, 2.6), 0.18)

	var base_gain: float = GameState.master_volume * GameState.engine_volume
	var load_gain: float = 0.34 + thr * 0.44 + rn * 0.22
	var target_db: float = _linear_to_db_safe(base_gain * load_gain)
	engine_player.volume_db = lerpf(engine_player.volume_db, target_db, 0.18)

	if not engine_player.playing:
		engine_player.play()


func update_engine_from_rpm(rpm: float, idle_rpm: float, redline_rpm: float, throttle: float, speed_kmh: float) -> void:
	var span: float = maxf(1.0, redline_rpm - idle_rpm)
	var rpm_norm: float = clampf((rpm - idle_rpm) / span, 0.0, 1.0)
	update_engine(rpm_norm, throttle, speed_kmh)


func play_horn(vehicle_id: String = "") -> void:
	if horn_player == null:
		return
	var vid: String = vehicle_id if not vehicle_id.is_empty() else _active_vehicle_id
	var key: String = _horn_key_for_vehicle(vid)
	var st: AudioStream = _streams.get(key, null) as AudioStream
	if st == null:
		return
	horn_player.stream = st
	horn_player.volume_db = _linear_to_db_safe(GameState.master_volume * 0.92)
	horn_player.play()


func set_horn(active: bool, vehicle_id: String = "") -> void:
	if active and not _horn_playing:
		_horn_playing = true
		play_horn(vehicle_id)
	elif not active and _horn_playing:
		_horn_playing = false
		if horn_player != null and horn_player.playing:
			horn_player.stop()


func play_air_brake() -> void:
	if sfx_air_brake_player == null:
		return
	var now: int = Time.get_ticks_msec()
	if now - _last_air_brake_msec < 1200:
		return
	_last_air_brake_msec = now
	var st: AudioStream = _streams.get("air_brake", null) as AudioStream
	if st == null:
		return
	sfx_air_brake_player.stream = st
	sfx_air_brake_player.volume_db = _linear_to_db_safe(GameState.master_volume * GameState.engine_volume * 0.85)
	sfx_air_brake_player.play()


func play_door() -> void:
	if sfx_door_player == null:
		return
	var st: AudioStream = _streams.get("door_open", null) as AudioStream
	if st == null:
		return
	sfx_door_player.stream = st
	sfx_door_player.volume_db = _linear_to_db_safe(GameState.master_volume * 0.80)
	sfx_door_player.play()


func play_bell() -> void:
	if sfx_bell_player == null:
		return
	var st: AudioStream = _streams.get("bell_ding", null) as AudioStream
	if st == null:
		return
	sfx_bell_player.stream = st
	sfx_bell_player.volume_db = _linear_to_db_safe(GameState.master_volume * 0.85)
	sfx_bell_player.play()


func set_rain_intensity(val: float) -> void:
	_rain_intensity = clampf(val, 0.0, 1.0)
	if rain_player == null or rain_player.stream == null:
		return
	if _rain_intensity <= 0.01:
		rain_player.volume_db = -80.0
		if rain_player.playing:
			rain_player.stop()
	else:
		rain_player.volume_db = _linear_to_db_safe(GameState.master_volume * GameState.ambience_volume * _rain_intensity * 0.65)
		if not rain_player.playing:
			rain_player.play()


func get_loaded_stream_count() -> int:
	return _streams.size()
