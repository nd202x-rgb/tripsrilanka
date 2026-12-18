class_name Phase1HUD
extends CanvasLayer

## Clean dark-glass blue-accent Sri Lankan Highway Driving HUD.
## Anchored cleanly to viewport edges so the center driving view stays unobstructed.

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

	# 1. TOP-CENTER LOCATION BANNER
	var top_panel := PanelContainer.new()
	top_panel.add_theme_stylebox_override("panel", _make_glass_style(Color(0.18, 0.62, 1.0, 0.85)))
	top_panel.anchor_left = 0.5
	top_panel.anchor_right = 0.5
	top_panel.anchor_top = 0.0
	top_panel.anchor_bottom = 0.0
	top_panel.offset_left = -210.0
	top_panel.offset_right = 210.0
	top_panel.offset_top = 14.0
	top_panel.offset_bottom = 72.0
	root.add_child(top_panel)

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
	_loc_sub.text = "A3 COLOMBO – NEGOMBO HIGHWAY  |  ROUTE 187"
	top_vbox.add_child(_loc_sub)

	# 2. BOTTOM-LEFT CAMERA & AUXILIARY STATUS STRIP
	var bl_panel := PanelContainer.new()
	bl_panel.add_theme_stylebox_override("panel", _make_glass_style(Color(0.16, 0.54, 0.92, 0.78)))
	bl_panel.anchor_left = 0.0
	bl_panel.anchor_right = 0.0
	bl_panel.anchor_top = 1.0
	bl_panel.anchor_bottom = 1.0
	bl_panel.offset_left = 18.0
	bl_panel.offset_right = 370.0
	bl_panel.offset_top = -92.0
	bl_panel.offset_bottom = -18.0
	root.add_child(bl_panel)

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
	_aux_label.text = "LIGHTS: OFF  |  DOORS: CLOSED  |  [C] Cam  [L] Lights  [O] Doors"
	bl_vbox.add_child(_aux_label)

	# 3. BOTTOM-RIGHT INSTRUMENT POD (SPEED, RPM, GEAR, AIR PSI, FUEL, TEMP)
	var br_panel := PanelContainer.new()
	br_panel.add_theme_stylebox_override("panel", _make_glass_style(Color(0.18, 0.62, 1.0, 0.90)))
	br_panel.anchor_left = 1.0
	br_panel.anchor_right = 1.0
	br_panel.anchor_top = 1.0
	br_panel.anchor_bottom = 1.0
	br_panel.offset_left = -330.0
	br_panel.offset_right = -18.0
	br_panel.offset_top = -152.0
	br_panel.offset_bottom = -18.0
	root.add_child(br_panel)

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
	_rpm_label.custom_minimum_size = Vector2(74.0, 0.0)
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

	# Bottom metrics row: Air Brake PSI | Fuel % | Temp C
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


func update_telemetry(data: Dictionary) -> void:
	if _speed_label == null:
		return
	var spd: int = int(round(float(data.get("speed_kmh", 0.0))))
	_speed_label.text = "%02d km/h" % spd

	var rpm_val: float = float(data.get("rpm", 650.0))
	_rpm_label.text = "RPM %d" % int(round(rpm_val))
	_rpm_bar.value = rpm_val

	var gl: String = str(data.get("gear_label", "1"))
	_gear_label.text = gl if gl in ["R", "N"] else ("G" + gl)
	_trans_label.text = str(data.get("transmission_mode", "auto")).to_upper()

	var psi: float = float(data.get("air_brake_psi", 115.0))
	_psi_label.text = "AIR %d PSI" % int(round(psi))
	if psi < 65.0:
		_psi_label.add_theme_color_override("font_color", Color(1.0, 0.30, 0.24))
	else:
		_psi_label.add_theme_color_override("font_color", Color(0.45, 0.96, 0.65))

	_fuel_label.text = "FUEL %d%%" % int(round(float(data.get("fuel_percent", 88.0))))
	_temp_label.text = "%d°C" % int(round(float(data.get("coolant_temp_c", 78.0))))

	var lights_txt: String = "ON" if bool(data.get("headlights", false)) else "OFF"
	var doors_txt: String = "OPEN" if bool(data.get("doors_open", false)) else "CLOSED"
	var sig_txt: String = ""
	if bool(data.get("indicator_left", false)):
		sig_txt = "  |  ◀ LEFT"
	elif bool(data.get("indicator_right", false)):
		sig_txt = "  |  RIGHT ▶"
	var hb_txt: String = "  |  [PARK]" if bool(data.get("handbrake", false)) else ""
	_aux_label.text = "LIGHTS: %s  |  DOORS: %s%s%s" % [lights_txt, doors_txt, sig_txt, hb_txt]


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
	_loc_sub.text = "A3 COLOMBO – NEGOMBO HIGHWAY  |  %.2f km  |  ROUTE 187" % km
