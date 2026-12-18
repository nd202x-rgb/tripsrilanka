extends Node

const SAVE_PATH: String = "user://sri_lanka_sim_save.json"

signal game_saved(success: bool)
signal game_loaded(success: bool)


func _ready() -> void:
	load_game()


func save_game() -> bool:
	var data: Dictionary = GameState.to_dict()
	data["save_version"] = 1
	data["saved_at_unix"] = int(Time.get_unix_time_from_system())

	var json_text: String = JSON.stringify(data, "\t")
	var file: FileAccess = FileAccess.open(SAVE_PATH, FileAccess.WRITE)
	if file == null:
		push_warning("SaveManager: Could not open %s for writing (err=%d)" % [SAVE_PATH, FileAccess.get_open_error()])
		game_saved.emit(false)
		return false

	file.store_string(json_text)
	file.close()
	game_saved.emit(true)
	return true


func load_game() -> bool:
	if not FileAccess.file_exists(SAVE_PATH):
		game_loaded.emit(false)
		return false

	var file: FileAccess = FileAccess.open(SAVE_PATH, FileAccess.READ)
	if file == null:
		push_warning("SaveManager: Could not open %s for reading (err=%d)" % [SAVE_PATH, FileAccess.get_open_error()])
		game_loaded.emit(false)
		return false

	var content: String = file.get_as_text()
	file.close()

	var json := JSON.new()
	var err: Error = json.parse(content)
	if err != OK:
		push_warning("SaveManager: Failed to parse JSON save file: %s" % json.get_error_message())
		game_loaded.emit(false)
		return false

	if not (json.data is Dictionary):
		push_warning("SaveManager: Save data root is not a Dictionary.")
		game_loaded.emit(false)
		return false

	GameState.from_dict(json.data as Dictionary)
	game_loaded.emit(true)
	return true


func has_save_file() -> bool:
	return FileAccess.file_exists(SAVE_PATH)


func delete_save_file() -> void:
	if FileAccess.file_exists(SAVE_PATH):
		DirAccess.remove_absolute(ProjectSettings.globalize_path(SAVE_PATH))
