class_name Phase1HUD
extends CanvasLayer

## Clean dark-glass blue-accent Sri Lankan Highway Driving HUD.
## Adapts dynamically between heavy air-brake buses (Ashok Leyland, SLTB)
## and three-wheeler metered taxis (Bajaj RE Tuk-Tuk).

var _loc_title: Label
var _loc_sub: Label
var _speed_label: Label
var _rpm_label: Label
var _rpm_bar: ProgressBar
var _gear_label: Label
var _trans_label: Label
var _psi_label: Label
var _fuel_label: Label
var _temp_label: Label
var _cam_label: Label
var _aux_label: Label

var _route_title: Label
var _route_next: Label
var _route_pax: Label
var _route_money: Label
var _route_prompt: Label
var _route_update_accum: float = 0.0

var _challenge_title: Label
var _challenge_detail: Label
var _challenge_score: Label
var _challenge_panel: PanelContainer
var _camera_panel: PanelContainer
var _top_panel: PanelContainer
var _route_panel: PanelContainer
var _instrument_panel: PanelContainer

var _active_vehicle_name: String = "Ashok Leyland Viking Private Bus"
var _active_route_label: String = "ROUTE 187 • PRIVATE EXPRESS"

# Transient high-visibility route event flash (route completion/loop restart,
# big fare bonuses).  While active it overrides the contextual prompt line so
# the player always sees loop/restart events instead of them passing silently.
var _flash_text: String = ""
var _flash_timer: float = 0.0


func flash_route_message(text: String, duration: float = 6.0) -> void:
	_flash_text = text
	_flash_timer = duration
	if _route_prompt != null:
		_route_prompt.text = text
		_route_prompt.add_theme_color_override("font_color", Color(1.0, 0.72, 0.20))


func _process(delta: float) -> void:
	if _flash_timer > 0.0:
		_flash_timer -= delta
		if _flash_timer <= 0.0:
			_flash_text = ""


func _ready() -> void:
	layer = 10
	_build_ui()


func _make_glass_style(accent: Color = Color(0.14, 0.56, 0.96, 0.85)) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.05, 0.08, 0.14, 0.78)
	sb.border_color = accent
	sb.border_width_left = 2
	sb.border_width_top = 2
	sb.border_width_right = 2
	sb.border_width_bottom = 2
	sb.corner_radius_top_left = 10
	sb.corner_radius_top_right = 10
	sb.corner_radius_bottom_left = 10
	sb.corner_radius_bottom_right = 10
	sb.content_margin_left = 14
	sb.content_margin_right = 14
	sb.content_margin_top = 8
	sb.content_margin_bottom = 8
	return sb


func _build_ui() -> void:
	var root := Control.new()
	root.name = "HUDRoot"
	root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(root)

	# 1. TOP-CENTER LOCATION & ACTIVE VEHICLE BANNER
	var top_panel := PanelContainer.new()
	top_panel.add_theme_stylebox_override("panel", _make_glass_style(Color(0.18, 0.62, 1.0, 0.85)))
	top_panel.anchor_left = 0.5
	top_panel.anchor_right = 0.5
	top_panel.anchor_top = 0.0
	top_panel.anchor_bottom = 0.0
	top_panel.offset_left = -290.0
	top_panel.offset_right = 290.0
	top_panel.offset_top = 14.0
	top_panel.offset_bottom = 74.0
	root.add_child(top_panel)
	_top_panel = top_panel

	var top_vbox := VBoxContainer.new()
	top_vbox.alignment = BoxContainer.ALIGNMENT_CENTER
	top_panel.add_child(top_vbox)

	_loc_title = Label.new()
	_loc_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_loc_title.add_theme_font_size_override("font_size", 18)
	_loc_title.add_theme_color_override("font_color", Color(0.95, 0.98, 1.0))
	_loc_title.text = "Galle Face Green  •  ගාලු මුවදොර"
	top_vbox.add_child(_loc_title)

	_loc_sub = Label.new()
	_loc_sub.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_loc_sub.add_theme_font_size_override("font_size", 12)
	_loc_sub.add_theme_color_override("font_color", Color(0.56, 0.82, 1.0))
	_loc_sub.text = "Ashok Leyland Viking Private Bus  |  0.00 km  |  ROUTE 187"
	top_vbox.add_child(_loc_sub)

	# 1b. TOP-CENTER ROUTE & NEXT-STOP BANNER (dark-glass blue-accent, gold LKR)
	var route_panel := PanelContainer.new()
	route_panel.add_theme_stylebox_override("panel", _make_glass_style(Color(0.16, 0.70, 1.0, 0.88)))
	route_panel.anchor_left = 0.5
	route_panel.anchor_right = 0.5
	route_panel.anchor_top = 0.0
	route_panel.anchor_bottom = 0.0
	route_panel.offset_left = -330.0
	route_panel.offset_right = 330.0
	route_panel.offset_top = 82.0
	route_panel.offset_bottom = 152.0
	root.add_child(route_panel)
	_route_panel = route_panel

	var rvbox := VBoxContainer.new()
	rvbox.add_theme_constant_override("separation", 1)
	route_panel.add_child(rvbox)

	_route_title = Label.new()
	_route_title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_route_title.add_theme_font_size_override("font_size", 14)
	_route_title.add_theme_color_override("font_color", Color(0.42, 0.86, 1.0))
	_route_title.text = "ROUTE 187  •  Colombo Fort → Katunayake"
	rvbox.add_child(_route_title)

	var mid_row := HBoxContainer.new()
	mid_row.alignment = BoxContainer.ALIGNMENT_CENTER
	mid_row.add_theme_constant_override("separation", 18)
	rvbox.add_child(mid_row)

	_route_next = Label.new()
	_route_next.add_theme_font_size_override("font_size", 13)
	_route_next.add_theme_color_override("font_color", Color(0.94, 0.97, 1.0))
	_route_next.text = "NEXT: —"
	mid_row.add_child(_route_next)

	_route_pax = Label.new()
	_route_pax.add_theme_font_size_override("font_size", 13)
	_route_pax.add_theme_color_override("font_color", Color(0.68, 0.95, 1.0))
	_route_pax.text = "PAX 0/54"
	mid_row.add_child(_route_pax)

	_route_money = Label.new()
	_route_money.add_theme_font_size_override("font_size", 13)
	_route_money.add_theme_color_override("font_color", Color(1.0, 0.80, 0.25))
	_route_money.text = "Rs. 0  |  WALLET Rs. 250000"
	mid_row.add_child(_route_money)

	_route_prompt = Label.new()
	_route_prompt.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_route_prompt.add_theme_font_size_override("font_size", 13)
	_route_prompt.add_theme_color_override("font_color", Color(0.35, 1.0, 0.55))
	_route_prompt.text = ""
	rvbox.add_child(_route_prompt)

	# 1c. TOP-RIGHT CHALLENGE OBJECTIVE PANEL (input-driven, non-overlapping)
	var ch_panel := PanelContainer.new()
	ch_panel.name = "ChallengePanel"
	ch_panel.add_theme_stylebox_override("panel", _make_glass_style(Color(0.32, 0.50, 1.0, 0.82)))
	ch_panel.anchor_left = 1.0
	ch_panel.anchor_right = 1.0
	ch_panel.anchor_top = 0.0
	ch_panel.anchor_bottom = 0.0
	ch_panel.offset_left = -382.0
	ch_panel.offset_right = -18.0
	ch_panel.offset_top = 160.0
	ch_panel.offset_bottom = 238.0
	root.add_child(ch_panel)
	_challenge_panel = ch_panel

	var ch_vbox := VBoxContainer.new()
	ch_vbox.add_theme_constant_override("separation", 1)
	ch_panel.add_child(ch_vbox)

	_challenge_title = Label.new()
	_challenge_title.add_theme_font_size_override("font_size", 13)
	_challenge_title.add_theme_color_override("font_color", Color(0.50, 0.86, 1.0))
	_challenge_title.text = "CHALLENGES  [7] TIME  [8] SMOOTH  [9] PARK"
	ch_vbox.add_child(_challenge_title)

	_challenge_detail = Label.new()
	_challenge_detail.add_theme_font_size_override("font_size", 12)
	_challenge_detail.add_theme_color_override("font_color", Color(0.91, 0.96, 1.0))
	_challenge_detail.text = "Free roam — press a challenge key"
	ch_vbox.add_child(_challenge_detail)

	_challenge_score = Label.new()
	_challenge_score.add_theme_font_size_override("font_size", 12)
	_challenge_score.add_theme_color_override("font_color", Color(1.0, 0.78, 0.26))
	_challenge_score.text = "[0] Cancel"
	ch_vbox.add_child(_challenge_score)

	# 2. BOTTOM-LEFT CAMERA & AUXILIARY STATUS STRIP
	var bl_panel := PanelContainer.new()
	bl_panel.name = "CameraStatusPanel"
	bl_panel.add_theme_stylebox_override("panel", _make_glass_style(Color(0.16, 0.54, 0.92, 0.78)))
	bl_panel.anchor_left = 0.0
	bl_panel.anchor_right = 0.0
	bl_panel.anchor_top = 1.0
	bl_panel.anchor_bottom = 1.0
	bl_panel.offset_left = 18.0
	bl_panel.offset_right = 445.0
	bl_panel.offset_top = -92.0
	bl_panel.offset_bottom = -18.0
	root.add_child(bl_panel)
	_camera_panel = bl_panel

	var bl_vbox := VBoxContainer.new()
	bl_panel.add_child(bl_vbox)

	_cam_label = Label.new()
	_cam_label.add_theme_font_size_override("font_size", 15)
	_cam_label.add_theme_color_override("font_color", Color(0.42, 0.84, 1.0))
	_cam_label.text = "CAM: [3] Third-Person Chase"
	bl_vbox.add_child(_cam_label)

	_aux_label = Label.new()
	_aux_label.add_theme_font_size_override("font_size", 13)
	_aux_label.add_theme_color_override("font_color", Color(0.84, 0.90, 0.96))
	_aux_label.text = "LIGHTS: OFF  |  DOORS: CLOSED  |  [V] Switch Fleet"
	bl_vbox.add_child(_aux_label)

	# 3. BOTTOM-RIGHT INSTRUMENT POD (SPEED, RPM, GEAR, AIR PSI / METER, FUEL, TEMP)
	var br_panel := PanelContainer.new()
	br_panel.add_theme_stylebox_override("panel", _make_glass_style(Color(0.18, 0.62, 1.0, 0.90)))
	br_panel.anchor_left = 1.0
	br_panel.anchor_right = 1.0
	br_panel.anchor_top = 1.0
	br_panel.anchor_bottom = 1.0
	br_panel.offset_left = -340.0
	br_panel.offset_right = -18.0
	br_panel.offset_top = -152.0
	br_panel.offset_bottom = -18.0
	root.add_child(br_panel)
	_instrument_panel = br_panel

	var br_vbox := VBoxContainer.new()
	br_vbox.add_theme_constant_override("separation", 5)
	br_panel.add_child(br_vbox)

	var top_row := HBoxContainer.new()
	top_row.add_theme_constant_override("separation", 12)
	br_vbox.add_child(top_row)

	_speed_label = Label.new()
	_speed_label.add_theme_font_size_override("font_size", 34)
	_speed_label.add_theme_color_override("font_color", Color(1.0, 1.0, 1.0))
	_speed_label.text = "00 km/h"
	_speed_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	top_row.add_child(_speed_label)

	var gear_box := VBoxContainer.new()
	gear_box.alignment = BoxContainer.ALIGNMENT_CENTER
	top_row.add_child(gear_box)

	_gear_label = Label.new()
	_gear_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_gear_label.add_theme_font_size_override("font_size", 26)
	_gear_label.add_theme_color_override("font_color", Color(1.0, 0.80, 0.22))
	_gear_label.text = "G1"
	gear_box.add_child(_gear_label)

	_trans_label = Label.new()
	_trans_label.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_trans_label.add_theme_font_size_override("font_size", 11)
	_trans_label.add_theme_color_override("font_color", Color(0.55, 0.84, 1.0))
	_trans_label.text = "AUTO"
	gear_box.add_child(_trans_label)

	# RPM bar + label
	var rpm_row := HBoxContainer.new()
	rpm_row.add_theme_constant_override("separation", 8)
	br_vbox.add_child(rpm_row)

	_rpm_label = Label.new()
	_rpm_label.add_theme_font_size_override("font_size", 12)
	_rpm_label.add_theme_color_override("font_color", Color(0.75, 0.88, 1.0))
	_rpm_label.text = "RPM 650"
	_rpm_label.custom_minimum_size = Vector2(78.0, 0.0)
	rpm_row.add_child(_rpm_label)

	_rpm_bar = ProgressBar.new()
	_rpm_bar.min_value = 600.0
	_rpm_bar.max_value = 2600.0
	_rpm_bar.value = 650.0
	_rpm_bar.show_percentage = false
	_rpm_bar.custom_minimum_size = Vector2(0.0, 12.0)
	_rpm_bar.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	var fill_sb := StyleBoxFlat.new()
	fill_sb.bg_color = Color(0.12, 0.72, 1.0)
	fill_sb.corner_radius_top_left = 4
	fill_sb.corner_radius_top_right = 4
	fill_sb.corner_radius_bottom_left = 4
	fill_sb.corner_radius_bottom_right = 4
	_rpm_bar.add_theme_stylebox_override("fill", fill_sb)
	rpm_row.add_child(_rpm_bar)

	# Bottom metrics row: Air Brake PSI (or Meter Fare for Tuk-Tuk) | Fuel % | Temp C
	var metrics_row := HBoxContainer.new()
	metrics_row.add_theme_constant_override("separation", 12)
	br_vbox.add_child(metrics_row)

	_psi_label = Label.new()
	_psi_label.add_theme_font_size_override("font_size", 13)
	_psi_label.add_theme_color_override("font_color", Color(0.45, 0.96, 0.65))
	_psi_label.text = "AIR 114 PSI"
	_psi_label.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	metrics_row.add_child(_psi_label)

	_fuel_label = Label.new()
	_fuel_label.add_theme_font_size_override("font_size", 13)
	_fuel_label.add_theme_color_override("font_color", Color(0.86, 0.92, 0.98))
	_fuel_label.text = "FUEL 88%"
	metrics_row.add_child(_fuel_label)

	_temp_label = Label.new()
	_temp_label.add_theme_font_size_override("font_size", 13)
	_temp_label.add_theme_color_override("font_color", Color(0.86, 0.92, 0.98))
	_temp_label.text = "78°C"
	metrics_row.add_child(_temp_label)


func set_evidence_compact(enabled: bool) -> void:
	# Beauty-evidence captures preserve the route/door/speed telemetry but remove
	# nonessential challenge chrome and collapse camera-help text.  This is only a
	# presentation mode; normal gameplay HUD functionality remains unchanged.
	if _challenge_panel != null:
		_challenge_panel.visible = not enabled
	if _camera_panel != null:
		_camera_panel.offset_top = -55.0 if enabled else -92.0
	if _cam_label != null:
		_cam_label.visible = not enabled
	# Scale the necessary evidence telemetry around each panel centre.  At 720p
	# it remains legible but no longer consumes the cinematic composition.
	for spec: Array in [[_top_panel, Vector2(290.0, 30.0), 0.48, 0.68], [_route_panel, Vector2(330.0, 35.0), 0.52, 0.72], [_instrument_panel, Vector2(161.0, 67.0), 0.64, 0.78], [_camera_panel, Vector2(213.0, 28.0), 0.62, 0.72]]:
		var panel: PanelContainer = spec[0] as PanelContainer
		if panel != null:
			panel.pivot_offset = spec[1] as Vector2
			panel.scale = Vector2.ONE * (float(spec[2]) if enabled else 1.0)
			panel.modulate = Color(1.0, 1.0, 1.0, float(spec[3]) if enabled else 1.0)


func update_telemetry(data: Dictionary) -> void:
	if _speed_label == null:
		return

	if data.has("vehicle_name"):
		_active_vehicle_name = str(data["vehicle_name"])
	if data.has("route_label"):
		_active_route_label = str(data["route_label"])

	var spd: int = int(round(float(data.get("speed_kmh", 0.0))))
	_speed_label.text = "%02d km/h" % spd

	var idle_rpm: float = float(data.get("idle_rpm", 650.0))
	var redline_rpm: float = float(data.get("redline_rpm", 2600.0))
	_rpm_bar.min_value = maxf(0.0, idle_rpm - 100.0)
	_rpm_bar.max_value = maxf(idle_rpm + 500.0, redline_rpm)

	var rpm_val: float = float(data.get("rpm", idle_rpm))
	_rpm_label.text = "RPM %d" % int(round(rpm_val))
	_rpm_bar.value = rpm_val

	var gl: String = str(data.get("gear_label", "1"))
	_gear_label.text = gl if gl in ["R", "N"] else ("G" + gl)
	_trans_label.text = str(data.get("transmission_mode", "auto")).to_upper()

	var has_air_brakes: bool = bool(data.get("has_air_brakes", true))
	if has_air_brakes:
		var psi: float = float(data.get("air_brake_psi", 115.0))
		_psi_label.text = "AIR %d PSI" % int(round(psi))
		if psi < 65.0:
			_psi_label.add_theme_color_override("font_color", Color(1.0, 0.30, 0.24))
		else:
			_psi_label.add_theme_color_override("font_color", Color(0.45, 0.96, 0.65))
	else:
		var fare_lkr: int = int(data.get("fare_lkr", 100))
		_psi_label.text = "METER Rs.%d" % fare_lkr
		_psi_label.add_theme_color_override("font_color", Color(0.32, 0.98, 0.56))

	_fuel_label.text = "FUEL %d%%" % int(round(float(data.get("fuel_percent", 88.0))))
	_temp_label.text = "%d°C" % int(round(float(data.get("coolant_temp_c", 78.0))))

	var lights_txt: String = "ON" if bool(data.get("headlights", false)) else "OFF"
	var has_doors: bool = bool(data.get("has_doors", true))
	var sig_txt: String = ""
	if bool(data.get("indicator_left", false)):
		sig_txt = "  |  ◀ LEFT"
	elif bool(data.get("indicator_right", false)):
		sig_txt = "  |  RIGHT ▶"
	var hb_txt: String = "  |  [PARK]" if bool(data.get("handbrake", false)) else ""

	if has_doors:
		var doors_txt: String = "OPEN" if bool(data.get("doors_open", false)) else "CLOSED"
		_aux_label.text = "LIGHTS: %s  |  DOORS: %s%s%s  |  [V] Fleet" % [lights_txt, doors_txt, sig_txt, hb_txt]
	else:
		_aux_label.text = "LIGHTS: %s  |  HIRE: ON%s%s  |  [V] Switch Fleet" % [lights_txt, sig_txt, hb_txt]


func update_camera_mode(mode_name: String) -> void:
	if _cam_label != null:
		_cam_label.text = "CAM: %s" % mode_name


func update_location(lm: Dictionary, dist_m: float = 0.0) -> void:
	if _loc_title == null:
		return
	var en: String = str(lm.get("name", "Galle Face Green"))
	var si: String = str(lm.get("sinhala", ""))
	_loc_title.text = "%s  •  %s" % [en, si] if not si.is_empty() else en
	var km: float = maxf(0.0, dist_m / 1000.0)
	_loc_sub.text = "%s  |  %.2f km  |  %s" % [_active_vehicle_name, km, _active_route_label]


func update_route_status(status: Dictionary) -> void:
	if _route_title == null or status.is_empty():
		return
	var num: String = str(status.get("route_number", "187"))
	var od: String = str(status.get("origin_destination", ""))
	var arrow_od: String = od.replace(" - ", " → ")
	_route_title.text = "ROUTE %s  •  %s" % [num, arrow_od]

	var dist_m: float = float(status.get("distance_m", -1.0))
	var dist_txt: String = "—"
	if dist_m >= 0.0:
		dist_txt = "%d m" % int(dist_m) if dist_m < 1000.0 else "%.1f km" % (dist_m / 1000.0)
	_route_next.text = "NEXT: %s • %s" % [str(status.get("next_stop_name", "—")), dist_txt]
	_route_pax.text = "PAX %d/%d" % [int(status.get("passengers_onboard", 0)), int(status.get("passenger_capacity", 54))]
	if str(status.get("route_id", "")) == "tuktuk_local":
		_route_money.text = "METER Rs. %d  |  INCOME Rs. %d  |  WALLET Rs. %d" % [int(status.get("meter_fare_lkr", 0)), int(status.get("income_lkr", 0)), int(status.get("wallet_lkr", 0))]
	else:
		_route_money.text = "INCOME Rs. %d  |  WALLET Rs. %d" % [int(status.get("income_lkr", 0)), int(status.get("wallet_lkr", 0))]

	var prompt_txt: String = str(status.get("prompt", ""))
	if not _flash_text.is_empty():
		# Route completion / loop-restart flash takes priority over the ordinary
		# contextual prompt for its full duration — never silently reset.
		prompt_txt = _flash_text
		_route_prompt.add_theme_color_override("font_color", Color(1.0, 0.72, 0.20))
	_route_prompt.text = prompt_txt
	if not _flash_text.is_empty():
		pass # flash colour already applied above
	elif bool(status.get("boarding", false)):
		_route_prompt.add_theme_color_override("font_color", Color(1.0, 0.82, 0.25))
	elif prompt_txt.begins_with("STOP COMPLETE"):
		_route_prompt.add_theme_color_override("font_color", Color(0.40, 1.0, 0.55))
	elif not prompt_txt.is_empty():
		_route_prompt.add_theme_color_override("font_color", Color(0.45, 0.90, 1.0))


func update_challenge_status(status: Dictionary) -> void:
	if _challenge_title == null:
		return
	if not bool(status.get("active", false)):
		_challenge_title.text = "CHALLENGES  [7] TIME  [8] SMOOTH  [9] PARK"
		_challenge_detail.text = str(status.get("hint", "Free roam"))
		var msg: String = str(status.get("message", ""))
		_challenge_score.text = msg if not msg.is_empty() else "[0] Cancel"
		return

	var cid: String = str(status.get("challenge_id", ""))
	_challenge_title.text = str(status.get("challenge_name", "CHALLENGE"))
	match cid:
		"time_trial":
			var remain: float = float(status.get("time_remaining_s", 0.0))
			_challenge_detail.text = "TIME %02d:%02d  •  NEXT %s  •  CPT %d" % [int(remain / 60.0), int(remain) % 60, str(status.get("next_checkpoint", "—")), int(status.get("checkpoint_count", 0))]
			var best: float = float(status.get("best_time_s", 0.0))
			_challenge_score.text = "BEST —" if best <= 0.0 else "BEST %02d:%02d" % [int(best / 60.0), int(best) % 60]
		"smooth_transport":
			_challenge_detail.text = "SMOOTHNESS %.0f%%  •  HARSH %d  •  COLLISIONS %d" % [float(status.get("smoothness", 100.0)), int(status.get("harsh_events", 0)), int(status.get("collisions", 0))]
			_challenge_score.text = str(status.get("objective", ""))
		"precision_parking":
			var grade: String = str(status.get("best_grade", "—"))
			_challenge_detail.text = "BEST %s %.0f%%  •  STOPS %d" % [grade, float(status.get("best_score", 0.0)), int(status.get("stops_completed", 0))]
			var fb: String = str(status.get("feedback", ""))
			_challenge_score.text = fb if not fb.is_empty() else str(status.get("objective", ""))
		_:
			_challenge_detail.text = str(status.get("objective", ""))
			_challenge_score.text = str(status.get("message", ""))
