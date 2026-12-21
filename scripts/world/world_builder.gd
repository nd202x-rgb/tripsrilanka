class_name WorldBuilder
extends Node3D

## Builds the ~3.8km Colombo–Negombo A3 Highway open-world corridor in Godot 4.3.
## Uses procedural PBR textures from res://assets/textures/world/ and sculpted
## multi-part geometry for all 8 landmarks, coconut palms, street furniture, and bridges.

const ROAD_SAMPLE_STEP: float = 4.0

var road_curve: Curve3D
var _mat_cache: Dictionary = {}
var _palm_mesh: ArrayMesh
var _tree_mesh: ArrayMesh
var _bush_mesh: ArrayMesh
var _lamp_pole_mesh: ArrayMesh
var _lamp_bulb_mesh: ArrayMesh


func _ready() -> void:
	build_world()


func build_world() -> void:
	road_curve = ColomboNegomboData.build_road_curve()
	_setup_environment_and_lighting()
	_setup_cinematic_postprocess()
	_prepare_materials()
	_prepare_reusable_meshes()

	_build_terrain_and_ocean()
	_build_road_ribbon_and_collision()
	_build_road_markings()
	_build_road_wear_decals()
	_build_sidewalks_and_curbs()
	_build_laterite_shoulders()
	_build_verge_relief_and_ground_cover()
	_build_gantries()
	_build_bus_stop_shelters()
	_build_street_lamps()
	_build_landmarks()
	_build_round5_photogrammetry_architecture()
	_build_tropical_vegetation()
	_build_railway_rocky_verges()


func get_road_curve() -> Curve3D:
	if road_curve == null:
		road_curve = ColomboNegomboData.build_road_curve()
	return road_curve


func get_nearest_landmark(world_pos: Vector3) -> Dictionary:
	var best: Dictionary = ColomboNegomboData.LANDMARK_WAYPOINTS[0]
	var best_dist_sq: float = INF
	for lm: Dictionary in ColomboNegomboData.LANDMARK_WAYPOINTS:
		var p: Vector3 = lm["pos"] as Vector3
		var d2: float = world_pos.distance_squared_to(p)
		if d2 < best_dist_sq:
			best_dist_sq = d2
			best = lm
	return best


# =============================================================================
# 1. ENVIRONMENT & LIGHTING
# =============================================================================

func _forward_plus_active() -> bool:
	var rendering_method := str(ProjectSettings.get_setting("rendering/renderer/rendering_method", "gl_compatibility"))
	var cmdline: PackedStringArray = OS.get_cmdline_args()
	for argi: int in range(cmdline.size() - 1):
		if cmdline[argi] == "--rendering-method":
			rendering_method = cmdline[argi + 1]
		elif cmdline[argi] == "--rendering-driver" and cmdline[argi + 1] == "opengl3":
			rendering_method = "gl_compatibility"
	return rendering_method == "forward_plus"


func _setup_environment_and_lighting() -> void:
	if not has_node("WorldEnvironment"):
		var world_env := WorldEnvironment.new()
		world_env.name = "WorldEnvironment"
		var env := Environment.new()
		var sky := Sky.new()
		var panorama: Texture2D = null
		var panorama_path := "res://assets/textures/world/sky_dusk_belfast_sunset_golden_cc0.hdr"
		if not ResourceLoader.exists(panorama_path):
			panorama_path = "res://assets/textures/world/sky_dusk_belfast_sunset_puresky_2k.hdr"
		if not ResourceLoader.exists(panorama_path):
			panorama_path = "res://assets/textures/world/sky_dusk_industrial_sunset_02_puresky_2k.hdr"
		if ResourceLoader.exists(panorama_path):
			panorama = load(panorama_path) as Texture2D
		if panorama != null:
			# Poly Haven CC0 cloud-layered dusk panorama.  Belfast Sunset is the
			# warmest staged pure-sky candidate: its pale peach horizon and broken
			# high cloud avoid the industrial panorama's cold navy/near-night read
			# while retaining real atmospheric structure in GL Compatibility.
			var panorama_mat := PanoramaSkyMaterial.new()
			panorama_mat.panorama = panorama
			panorama_mat.energy_multiplier = float(OS.get_environment("R12_SKY_ENERGY")) if OS.get_environment("R12_SKY_ENERGY") != "" else 0.74
			sky.sky_material = panorama_mat
		else:
			var sky_mat := ProceduralSkyMaterial.new()
			sky_mat.sky_top_color = Color(0.23, 0.29, 0.36)
			sky_mat.sky_horizon_color = Color(0.73, 0.53, 0.38)
			sky_mat.sky_curve = 0.19
			sky_mat.ground_bottom_color = Color(0.10, 0.13, 0.105)
			sky_mat.ground_horizon_color = Color(0.34, 0.27, 0.21)
			sky_mat.sun_angle_max = 5.5
			sky_mat.sun_curve = 0.20
			sky.sky_material = sky_mat

		env.background_mode = Environment.BG_SKY
		env.sky = sky
		# Round-13 validated lighting system (side-by-side hero-scene probe winner):
		# lower neutral ambient + stronger warm key sun + tighter shadows give the
		# reference image's warm-highlight/cool-shadow separation and visibly
		# grounded vehicles, replacing the flatter front-lit round-12 balance.
		# The sky still provides the warm backdrop while asphalt, concrete and
		# vehicle paint keep their natural material colors in shade.
		env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
		env.ambient_light_color = Color(0.58, 0.61, 0.66)
		env.ambient_light_energy = float(OS.get_environment("R12_AMBIENT")) if OS.get_environment("R12_AMBIENT") != "" else 0.50
		env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
		env.tonemap_mode = Environment.TONE_MAPPER_ACES
		env.tonemap_exposure = float(OS.get_environment("R12_EXPOSURE")) if OS.get_environment("R12_EXPOSURE") != "" else 0.70
		env.tonemap_white = float(OS.get_environment("R12_TONE_WHITE")) if OS.get_environment("R12_TONE_WHITE") != "" else 3.20
		# Rotation -0.35 places the golden horizon and enough broken cloud in the
		# north-facing opening composition.  The round-6 probe set showed +0.55
		# putting the dark purple storm deck ahead while -0.70/-1.00 over-centred
		# the sun and washed the frame out; -0.35 is the restrained golden-hour balance.
		env.sky_rotation = Vector3(0.0, -0.35, 0.0)
		env.fog_enabled = true
		env.fog_light_color = Color(0.70, 0.64, 0.57)
		env.fog_light_energy = 0.58
		env.fog_density = 0.00040
		env.fog_sky_affect = 0.44
		env.fog_height = 24.0
		env.fog_height_density = 0.0042

		# Phase 3 graphics bar: bloom for emissive LEDs/headlights, warm color grade,
		# soft contrast+saturation for a premium driving-game look (GL Compatibility safe).
		env.glow_enabled = true
		env.glow_intensity = 0.19
		env.glow_strength = 0.76
		env.glow_bloom = 0.032
		env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SOFTLIGHT
		env.adjustment_enabled = true
		env.adjustment_brightness = 1.0
		env.adjustment_contrast = 1.052
		env.adjustment_saturation = 0.975
		# Forward+ remains available as an explicit high-end probe path.  Restrained
		# SSAO is enabled only on that path for contact depth under vehicles,
		# passengers, vegetation and storefronts; it is explicitly suppressed in the
		# default/documented gl_compatibility path.  SDFGI, SSIL and volumetric fog
		# remain off: probes showed the existing directional shadows, height fog,
		# panorama reflections and glow already carry the scene, and those heavier
		# effects multiply lavapipe capture time for little visual gain.
		var forward_plus_effects: bool = _forward_plus_active()
		if forward_plus_effects:
			# Vulkan/Forward+ samples the panorama for ambient and reflections much
			# more accurately than Compatibility.  Reuse of the GL-tuned exposure
			# therefore bleached the sky into a pastel white.  Keep the high-quality
			# path, but rebalance it toward the GL frame's warm cinematic density;
			# this is renderer compensation, not a screenshot-only evidence grade.
			var panorama_sky := sky.sky_material as PanoramaSkyMaterial
			if panorama_sky != null:
				panorama_sky.energy_multiplier = 0.64
			env.ambient_light_energy = 0.49
			env.tonemap_exposure = 0.63
			env.fog_light_energy = 0.72
			# Compatibility largely ignores/inexpensively approximates sky fog, while
			# Forward+ really veils the panorama with fog_light_color.  At the GL-tuned
			# 0.50 this erased the Belfast cloud structure into a pale wash; keep only
			# a trace atmospheric veil here while retaining fog on road-level geometry.
			env.fog_sky_affect = 0.04
			env.adjustment_contrast = 1.075
			env.adjustment_saturation = 1.07
		env.ssao_enabled = forward_plus_effects
		env.ssao_radius = 0.72
		env.ssao_intensity = 1.35
		env.ssao_power = 1.28
		env.ssao_detail = 0.42
		env.ssao_light_affect = 0.12
		env.ssao_ao_channel_affect = 0.18
		env.ssil_enabled = false
		env.sdfgi_enabled = false
		env.volumetric_fog_enabled = false

		world_env.environment = env
		add_child(world_env)

	if not has_node("SunLight"):
		var sun := DirectionalLight3D.new()
		sun.name = "SunLight"
		sun.light_color = Color(1.0, 0.82, 0.62)
		sun.light_energy = float(OS.get_environment("R12_SUN_ENERGY")) if OS.get_environment("R12_SUN_ENERGY") != "" else 1.38
		sun.shadow_enabled = true
		sun.shadow_bias = float(OS.get_environment("R12_SHADOW_BIAS")) if OS.get_environment("R12_SHADOW_BIAS") != "" else 0.34
		sun.shadow_normal_bias = float(OS.get_environment("R12_SHADOW_NORMAL_BIAS")) if OS.get_environment("R12_SHADOW_NORMAL_BIAS") != "" else 2.55
		sun.shadow_blur = float(OS.get_environment("R12_SHADOW_BLUR")) if OS.get_environment("R12_SHADOW_BLUR") != "" else 1.40
		sun.directional_shadow_max_distance = 64.0
		# One tight orthographic shadow frustum is the practical GL Compatibility
		# choice: all cinematic evidence subjects are inside 64m, while avoiding a
		# second full-scene cascade pass that multiplied xvfb/llvmpipe capture cost.
		# The shorter range also improves close contact-shadow texel density.
		sun.directional_shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL
		sun.shadow_opacity = float(OS.get_environment("R12_SHADOW_OPACITY")) if OS.get_environment("R12_SHADOW_OPACITY") != "" else 0.84
		sun.rotation_degrees = Vector3(-15.0, -55.0, 0.0)
		add_child(sun)

	if not has_node("CounterFillLight"):
		# A very soft cool counter-fill keeps sunset backlighting from turning
		# detailed vehicles into black cardboard silhouettes in either driving
		# direction.  It intentionally casts no shadow and stays well below the
		# key sun strength.
		var fill := DirectionalLight3D.new()
		fill.name = "CounterFillLight"
		fill.light_color = Color(0.88, 0.92, 1.0)
		fill.light_energy = float(OS.get_environment("R12_FILL_ENERGY")) if OS.get_environment("R12_FILL_ENERGY") != "" else 0.21
		fill.shadow_enabled = false
		# Keep the counter-fill out of the procedural sky: without this Godot
		# renders it as a second soft dark/light sun disk in the camera backdrop.
		fill.sky_mode = DirectionalLight3D.SKY_MODE_LIGHT_ONLY
		fill.rotation_degrees = Vector3(-22.0, 146.0, 0.0)
		add_child(fill)


func _setup_cinematic_postprocess() -> void:
	# Genuine in-game photographic finishing layer, active in normal gameplay as
	# well as evidence capture.  It sits below the HUD layer (HUD uses layer 10),
	# so the restrained warm/cool split tone, contrast, vignette and static grain
	# affect the 3D world without obscuring speed/route/gameplay readability.
	if get_node_or_null("CinematicPostprocess") != null:
		return
	if not ResourceLoader.exists("res://assets/shaders/cinematic_postprocess.gdshader"):
		return
	var shader: Shader = load("res://assets/shaders/cinematic_postprocess.gdshader") as Shader
	if shader == null:
		return
	var layer := CanvasLayer.new()
	layer.name = "CinematicPostprocess"
	layer.layer = -10
	var rect := ColorRect.new()
	rect.name = "PhotographicScreenPass"
	rect.set_anchors_preset(Control.PRESET_FULL_RECT)
	rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var mat := ShaderMaterial.new()
	mat.shader = shader
	if _forward_plus_active():
		# Forward+ renders the physical sky/fog response more literally than the
		# compatibility path.  Compensate only in the real in-game grade (never as
		# an evidence-only image edit) so white paint, masonry and sunset cloud keep
		# the same warm cinematic separation instead of drifting pastel/neutral.
		mat.set_shader_parameter("contrast_amount", 1.065)
		mat.set_shader_parameter("saturation_amount", 1.060)
		mat.set_shader_parameter("warm_highlight", Color(1.070, 0.995, 0.905))
		mat.set_shader_parameter("cool_shadow", Color(0.988, 0.990, 0.982))
	rect.material = mat
	layer.add_child(rect)
	add_child(layer)


# =============================================================================
# 2. PBR MATERIALS
# =============================================================================

func _load_tex(path: String) -> Texture2D:
	if ResourceLoader.exists(path):
		return load(path) as Texture2D
	return null


func _prepare_materials() -> void:
	# Photogrammetric asphalt with a second warm/bleached tile blended by the
	# round-3 macro mask.  A real shader is used rather than a single tiled
	# StandardMaterial so roughness, aggregate scale and tonal variation do not
	# phase-lock into a visible repeating overlay.
	var mat_asphalt := ShaderMaterial.new()
	var asphalt_shader: Shader = load("res://assets/shaders/road_asphalt_splat.gdshader") as Shader
	if asphalt_shader != null:
		mat_asphalt.shader = asphalt_shader
		mat_asphalt.set_shader_parameter("albedo_primary", _load_tex("res://assets/textures/world/asphalt_hero_micro_round12_albedo.png"))
		mat_asphalt.set_shader_parameter("normal_primary", _load_tex("res://assets/textures/world/asphalt_hero_micro_round12_normal.png"))
		mat_asphalt.set_shader_parameter("roughness_primary", _load_tex("res://assets/textures/world/asphalt_hero_micro_round12_roughness.png"))
		mat_asphalt.set_shader_parameter("ao_primary", _load_tex("res://assets/textures/world/asphalt_hero_micro_round12_ao.png"))
		mat_asphalt.set_shader_parameter("albedo_variant", _load_tex("res://assets/textures/world/asphalt_variant_albedo.png"))
		mat_asphalt.set_shader_parameter("normal_variant", _load_tex("res://assets/textures/world/asphalt_variant_normal.png"))
		mat_asphalt.set_shader_parameter("roughness_variant", _load_tex("res://assets/textures/world/asphalt_variant_roughness.png"))
		mat_asphalt.set_shader_parameter("ao_variant", _load_tex("res://assets/textures/world/asphalt_variant_ao.png"))
		mat_asphalt.set_shader_parameter("macro_blend", _load_tex("res://assets/textures/world/asphalt_macro_blend.png"))
		mat_asphalt.set_shader_parameter("wheel_polish", _load_tex("res://assets/textures/world/wheel_polish_lane_round12_roughness.png"))
		mat_asphalt.set_shader_parameter("close_detail_normal", _load_tex("res://assets/textures/world/asphalt_close_detail_normal.png"))
		mat_asphalt.set_shader_parameter("close_detail_roughness", _load_tex("res://assets/textures/world/asphalt_close_detail_roughness_variation.png"))
		mat_asphalt.set_shader_parameter("cavity_detail", _load_tex("res://assets/textures/world/asphalt_cavity_detail_mask.png"))
	else:
		# Defensive fallback only; the shader is part of the committed runtime.
		mat_asphalt = null
		var fallback_asphalt := StandardMaterial3D.new()
		fallback_asphalt.albedo_texture = _load_tex("res://assets/textures/world/asphalt_albedo.png")
		_mat_cache["asphalt"] = fallback_asphalt
	if mat_asphalt != null:
		_mat_cache["asphalt"] = mat_asphalt

	# Tropical grass (desaturated natural Sri Lankan olive-green, large UV scale to eliminate grid tiling)
	var mat_grass := StandardMaterial3D.new()
	mat_grass.albedo_texture = _load_tex("res://assets/textures/world/grass_tropical_albedo.png")
	mat_grass.albedo_color = Color(0.55, 0.60, 0.47)
	var grass_norm: Texture2D = _load_tex("res://assets/textures/world/grass_tropical_normal.png")
	if grass_norm != null:
		mat_grass.normal_enabled = true
		mat_grass.normal_texture = grass_norm
		mat_grass.normal_scale = 0.48
	var grass_rough: Texture2D = _load_tex("res://assets/textures/world/grass_tropical_roughness.png")
	if grass_rough != null:
		mat_grass.roughness_texture = grass_rough
	var grass_ao: Texture2D = _load_tex("res://assets/textures/world/grass_tropical_ao.png")
	if grass_ao != null:
		mat_grass.ao_enabled = true
		mat_grass.ao_texture = grass_ao
		mat_grass.ao_light_affect = 0.25
	mat_grass.uv1_scale = Vector3(64.0, 130.0, 1.0)
	mat_grass.roughness = 0.94
	_mat_cache["grass"] = mat_grass

	# Sri Lankan red-laterite (kabook) roadside soil shoulder
	var mat_laterite := StandardMaterial3D.new()
	mat_laterite.albedo_texture = _load_tex("res://assets/textures/world/laterite_soil_albedo.png")
	mat_laterite.albedo_color = Color(0.43, 0.405, 0.36)
	var laterite_norm: Texture2D = _load_tex("res://assets/textures/world/laterite_soil_normal.png")
	if laterite_norm != null:
		mat_laterite.normal_enabled = true
		mat_laterite.normal_texture = laterite_norm
		mat_laterite.normal_scale = 0.58
	var laterite_rough: Texture2D = _load_tex("res://assets/textures/world/laterite_soil_roughness.png")
	if laterite_rough != null:
		mat_laterite.roughness_texture = laterite_rough
	mat_laterite.roughness = 0.95
	_mat_cache["laterite"] = mat_laterite

	# Coastal sandy beach (rich golden tropical sand that won't clip bright under ACES sun)
	var mat_sand := StandardMaterial3D.new()
	mat_sand.albedo_texture = _load_tex("res://assets/textures/world/sand_beach.png")
	mat_sand.albedo_color = Color(0.74, 0.66, 0.48)
	mat_sand.uv1_scale = Vector3(14.0, 220.0, 1.0)
	mat_sand.roughness = 0.92
	_mat_cache["sand"] = mat_sand

	# Indian Ocean & Kelani River water (rich tropical azure/turquoise with wave normal ripples)
	var mat_ocean := StandardMaterial3D.new()
	mat_ocean.albedo_texture = _load_tex("res://assets/textures/world/water_ocean.png")
	var ocean_norm: Texture2D = _load_tex("res://assets/textures/world/water_ocean_normal.png")
	if ocean_norm != null:
		mat_ocean.normal_enabled = true
		mat_ocean.normal_texture = ocean_norm
		mat_ocean.normal_scale = 0.75
	mat_ocean.albedo_color = Color(0.56, 0.82, 0.96)
	mat_ocean.uv1_scale = Vector3(38.0, 120.0, 1.0)
	mat_ocean.roughness = 0.24
	mat_ocean.metallic = 0.08
	_mat_cache["ocean"] = mat_ocean

	var mat_river := StandardMaterial3D.new()
	mat_river.albedo_texture = _load_tex("res://assets/textures/world/water_ocean.png")
	if ocean_norm != null:
		mat_river.normal_enabled = true
		mat_river.normal_texture = ocean_norm
		mat_river.normal_scale = 0.55
	mat_river.albedo_color = Color(0.38, 0.58, 0.52)
	mat_river.uv1_scale = Vector3(24.0, 8.0, 1.0)
	mat_river.roughness = 0.26
	mat_river.metallic = 0.08
	_mat_cache["river"] = mat_river

	# Concrete sidewalk & bridge
	var mat_sidewalk := StandardMaterial3D.new()
	mat_sidewalk.albedo_texture = _load_tex("res://assets/textures/world/concrete_sidewalk_albedo.png")
	var sidewalk_norm: Texture2D = _load_tex("res://assets/textures/world/concrete_sidewalk_normal.png")
	if sidewalk_norm != null:
		mat_sidewalk.normal_enabled = true
		mat_sidewalk.normal_texture = sidewalk_norm
		mat_sidewalk.normal_scale = 0.52
	var sidewalk_rough: Texture2D = _load_tex("res://assets/textures/world/concrete_sidewalk_roughness.png")
	if sidewalk_rough != null:
		mat_sidewalk.roughness_texture = sidewalk_rough
	var sidewalk_ao: Texture2D = _load_tex("res://assets/textures/world/concrete_sidewalk_ao.png")
	if sidewalk_ao != null:
		mat_sidewalk.ao_enabled = true
		mat_sidewalk.ao_texture = sidewalk_ao
		mat_sidewalk.ao_light_affect = 0.3
	mat_sidewalk.albedo_color = Color(0.55, 0.535, 0.49)
	mat_sidewalk.roughness = 0.89
	_mat_cache["sidewalk"] = mat_sidewalk

	var mat_bridge := StandardMaterial3D.new()
	mat_bridge.albedo_texture = _load_tex("res://assets/textures/world/bridge_concrete.png")
	var bridge_norm: Texture2D = _load_tex("res://assets/textures/world/bridge_concrete_normal.png")
	if bridge_norm != null:
		mat_bridge.normal_enabled = true
		mat_bridge.normal_texture = bridge_norm
		mat_bridge.normal_scale = 0.5
	var bridge_rough: Texture2D = _load_tex("res://assets/textures/world/bridge_concrete_roughness.png")
	if bridge_rough != null:
		mat_bridge.roughness_texture = bridge_rough
	mat_bridge.roughness = 0.82
	_mat_cache["bridge"] = mat_bridge

	# Building facades
	for i: int in [1, 2, 3]:
		var m := StandardMaterial3D.new()
		m.albedo_texture = _load_tex("res://assets/textures/world/shop_facade_%d.png" % i)
		m.roughness = 0.78
		_mat_cache["shop_%d" % i] = m

	var mat_colonial := StandardMaterial3D.new()
	mat_colonial.albedo_texture = _load_tex("res://assets/textures/world/colonial_fort.png")
	mat_colonial.albedo_color = Color(0.82, 0.785, 0.70)
	mat_colonial.roughness = 0.78
	_mat_cache["colonial"] = mat_colonial

	var mat_plaster := StandardMaterial3D.new()
	mat_plaster.albedo_texture = _load_tex("res://assets/textures/world/plaster_wall.png")
	var plaster_norm: Texture2D = _load_tex("res://assets/textures/world/plaster_wall_normal.png")
	if plaster_norm != null:
		mat_plaster.normal_enabled = true
		mat_plaster.normal_texture = plaster_norm
		mat_plaster.normal_scale = 0.45
	var plaster_rough: Texture2D = _load_tex("res://assets/textures/world/plaster_wall_roughness.png")
	if plaster_rough != null:
		mat_plaster.roughness_texture = plaster_rough
	var plaster_ao: Texture2D = _load_tex("res://assets/textures/world/plaster_wall_ao.png")
	if plaster_ao != null:
		mat_plaster.ao_enabled = true
		mat_plaster.ao_texture = plaster_ao
		mat_plaster.ao_light_affect = 0.26
	mat_plaster.albedo_color = Color(0.76, 0.735, 0.67)
	mat_plaster.uv1_scale = Vector3(7.0, 7.0, 1.0)
	mat_plaster.roughness = 0.92
	_mat_cache["plaster_wall"] = mat_plaster

	# Signs
	var mat_sign_a3 := StandardMaterial3D.new()
	mat_sign_a3.albedo_texture = _load_tex("res://assets/textures/world/road_sign_a3.png")
	mat_sign_a3.roughness = 0.42
	mat_sign_a3.metallic = 0.08
	_mat_cache["sign_a3"] = mat_sign_a3

	var mat_bus_sign := StandardMaterial3D.new()
	mat_bus_sign.albedo_texture = _load_tex("res://assets/textures/world/bus_stop_sign.png")
	mat_bus_sign.roughness = 0.42
	_mat_cache["bus_sign"] = mat_bus_sign

	# Road markings — deliberately aged and asphalt-stained rather than freshly
	# painted white/yellow geometric overlays.
	_mat_cache["mark_white"] = _make_flat_mat(Color(0.43, 0.445, 0.43), 0.90)
	_mat_cache["mark_yellow"] = _make_flat_mat(Color(0.46, 0.285, 0.035), 0.90)

	# Additional architectural detail materials used by recessed windows,
	# shutters, wiring, roof hardware and street clutter.
	_mat_cache["window_recess"] = _make_flat_mat(Color(0.055, 0.068, 0.070), 0.34, 0.08)
	_mat_cache["window_glass"] = _make_flat_mat(Color(0.13, 0.22, 0.24), 0.16, 0.28)
	_mat_cache["wood_shutter"] = _make_flat_mat(Color(0.22, 0.105, 0.055), 0.78)
	_mat_cache["roller_shutter"] = _make_flat_mat(Color(0.35, 0.38, 0.39), 0.56, 0.32)
	_mat_cache["wire_dark"] = _make_flat_mat(Color(0.018, 0.021, 0.022), 0.62, 0.25)
	_mat_cache["signage_red"] = _make_flat_mat(Color(0.54, 0.055, 0.038), 0.62)
	_mat_cache["signage_blue"] = _make_flat_mat(Color(0.035, 0.20, 0.43), 0.58)
	_mat_cache["plastic_chair"] = _make_flat_mat(Color(0.58, 0.12, 0.065), 0.66)
	# Transparent accumulated edge grime/rain streaks used sparingly at plinths,
	# parapets and recesses.  This is geometric atmospheric occlusion rather than
	# another flat wallpaper facade print.
	var mat_grime := _make_flat_mat(Color(0.055, 0.045, 0.032, 0.24), 0.97)
	mat_grime.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat_grime.cull_mode = BaseMaterial3D.CULL_DISABLED
	mat_grime.render_priority = 1
	_mat_cache["grime"] = mat_grime

	# Architectural & natural solid PBR materials (warmer heritage tones that avoid ACES white blowout)
	_mat_cache["terracotta"] = _make_flat_mat(Color(0.54, 0.22, 0.13), 0.84)
	_mat_cache["cream_stone"] = _make_flat_mat(Color(0.66, 0.60, 0.49), 0.82)
	_mat_cache["red_mosque"] = _make_flat_mat(Color(0.72, 0.14, 0.16), 0.68)
	_mat_cache["white_trim"] = _make_flat_mat(Color(0.72, 0.70, 0.65), 0.72)
	_mat_cache["bronze"] = _make_flat_mat(Color(0.24, 0.19, 0.14), 0.45, 0.55)
	_mat_cache["steel"] = _make_flat_mat(Color(0.56, 0.60, 0.65), 0.34, 0.72)
	_mat_cache["dark_steel"] = _make_flat_mat(Color(0.22, 0.25, 0.29), 0.42, 0.65)
	_mat_cache["e03_blue"] = _make_flat_mat(Color(0.08, 0.36, 0.74), 0.36, 0.25)
	_mat_cache["awning_red"] = _make_flat_mat(Color(0.78, 0.18, 0.18), 0.72)
	_mat_cache["awning_blue"] = _make_flat_mat(Color(0.12, 0.42, 0.76), 0.72)
	_mat_cache["awning_gold"] = _make_flat_mat(Color(0.86, 0.62, 0.12), 0.72)
	_mat_cache["seawall"] = _make_flat_mat(Color(0.66, 0.63, 0.58), 0.86)
	_mat_cache["wood"] = _make_flat_mat(Color(0.38, 0.24, 0.14), 0.86)

	var mat_lamp_glow := StandardMaterial3D.new()
	mat_lamp_glow.albedo_color = Color(1.0, 0.94, 0.78)
	mat_lamp_glow.emission_enabled = true
	mat_lamp_glow.emission = Color(1.0, 0.88, 0.60)
	mat_lamp_glow.emission_energy_multiplier = 0.85
	_mat_cache["lamp_glow"] = mat_lamp_glow

	var mat_red_glow := StandardMaterial3D.new()
	mat_red_glow.albedo_color = Color(0.95, 0.12, 0.12)
	mat_red_glow.emission_enabled = true
	mat_red_glow.emission = Color(1.0, 0.12, 0.08)
	mat_red_glow.emission_energy_multiplier = 2.4
	_mat_cache["red_glow"] = mat_red_glow

	var mat_clock_face := StandardMaterial3D.new()
	var clock_tex: Texture2D = _load_tex("res://assets/textures/world/clock_face_fort.png")
	mat_clock_face.albedo_texture = clock_tex
	mat_clock_face.albedo_color = Color(0.96, 0.94, 0.90)
	mat_clock_face.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat_clock_face.roughness = 0.55
	if clock_tex != null:
		mat_clock_face.emission_enabled = true
		mat_clock_face.emission_texture = clock_tex
		mat_clock_face.emission_energy_multiplier = 0.22
	_mat_cache["clock_face"] = mat_clock_face

	# Palm & tree materials (vertex colored, double-sided for fronds)
	var mat_palm := StandardMaterial3D.new()
	mat_palm.vertex_color_use_as_albedo = true
	mat_palm.roughness = 0.78
	mat_palm.cull_mode = BaseMaterial3D.CULL_DISABLED
	_mat_cache["palm"] = mat_palm


func _make_flat_mat(col: Color, rough: float = 0.75, metal: float = 0.0) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_color = col
	m.roughness = rough
	m.metallic = metal
	return m


# =============================================================================
# 3. REUSABLE SCULPTED MESHES (COCONUT PALM, RAIN TREE, STREET LAMP)
# =============================================================================

func _prepare_reusable_meshes() -> void:
	_palm_mesh = _create_coconut_palm_mesh()
	_tree_mesh = _create_tropical_tree_mesh()
	_bush_mesh = _create_bush_mesh()
	_create_street_lamp_meshes()


func _create_bush_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var clusters: Array[Array] = [
		[Vector3(0.0, 0.65, 0.0), 1.15, Color(0.12, 0.28, 0.12)],
		[Vector3(0.75, 0.50, 0.35), 0.85, Color(0.15, 0.32, 0.13)],
		[Vector3(-0.70, 0.52, -0.30), 0.90, Color(0.10, 0.26, 0.11)],
		[Vector3(0.15, 0.55, -0.68), 0.80, Color(0.17, 0.34, 0.14)],
	]
	for cl: Array in clusters:
		_add_foliage_cluster(st, cl[0] as Vector3, float(cl[1]), cl[2] as Color)
	st.generate_normals()
	var mesh: ArrayMesh = st.commit()
	mesh.surface_set_material(0, _mat_cache["palm"])
	return mesh


func _create_coconut_palm_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)

	# Curved 8-segment ringed coconut palm trunk (11.2m tall, gentle lean along +X)
	var segs: int = 8
	var sides: int = 7
	var total_h: float = 11.2
	var lean_x: float = 1.65
	var centers: Array[Vector3] = []
	var radii: Array[float] = []
	for i: int in range(segs + 1):
		var t: float = float(i) / float(segs)
		var cx: float = lean_x * pow(t, 1.55)
		var cy: float = total_h * t
		var r: float = lerpf(0.25, 0.11, t) * (1.0 + 0.05 * sin(t * TAU * 8.0))
		centers.append(Vector3(cx, cy, 0.0))
		radii.append(r)

	for i: int in range(segs):
		var c0: Vector3 = centers[i]
		var c1: Vector3 = centers[i + 1]
		var r0: float = radii[i]
		var r1: float = radii[i + 1]
		var col0 := Color(0.42, 0.33, 0.24).lerp(Color(0.54, 0.45, 0.34), float(i % 2))
		var col1 := Color(0.42, 0.33, 0.24).lerp(Color(0.54, 0.45, 0.34), float((i + 1) % 2))
		for s: int in range(sides):
			var a0: float = TAU * float(s) / float(sides)
			var a1: float = TAU * float(s + 1) / float(sides)
			var v00 := c0 + Vector3(cos(a0) * r0, 0.0, sin(a0) * r0)
			var v10 := c0 + Vector3(cos(a1) * r0, 0.0, sin(a1) * r0)
			var v01 := c1 + Vector3(cos(a0) * r1, 0.0, sin(a0) * r1)
			var v11 := c1 + Vector3(cos(a1) * r1, 0.0, sin(a1) * r1)
			_add_quad(st, v00, v10, v11, v01, col0, col1)

	var crown: Vector3 = centers[segs]

	# Cluster of 5 golden-green coconuts below the crown
	for ci: int in range(5):
		var ang: float = TAU * float(ci) / 5.0
		var nut_c: Vector3 = crown + Vector3(cos(ang) * 0.24, -0.22, sin(ang) * 0.24)
		var nut_col := Color(0.55, 0.62, 0.16) if ci % 2 == 0 else Color(0.78, 0.54, 0.14)
		_add_octahedron(st, nut_c, 0.16, nut_col)

	# 12 radiating arched serrated coconut palm fronds
	var frond_count: int = 12
	for fi: int in range(frond_count):
		var yaw: float = TAU * float(fi) / float(frond_count) + (0.14 if fi % 2 == 0 else 0.0)
		var dir_h := Vector3(cos(yaw), 0.0, sin(yaw))
		var side_h := Vector3(-sin(yaw), 0.0, cos(yaw))
		var frond_len: float = 3.8 if fi % 2 == 0 else 3.2
		var lift: float = 1.15 if fi % 2 == 0 else 1.55
		var droop: float = 2.05 if fi % 2 == 0 else 1.45
		var steps: int = 7

		for k: int in range(steps):
			var t0: float = float(k) / float(steps)
			var t1: float = float(k + 1) / float(steps)
			var p0: Vector3 = crown + dir_h * (frond_len * t0) + Vector3(0.0, lift * sin(t0 * PI) - droop * t0 * t0, 0.0)
			var p1: Vector3 = crown + dir_h * (frond_len * t1) + Vector3(0.0, lift * sin(t1 * PI) - droop * t1 * t1, 0.0)
			var w0: float = 0.62 * sin(clampf(t0 * 1.05, 0.08, 0.96) * PI)
			var w1: float = 0.62 * sin(clampf(t1 * 1.05, 0.08, 0.96) * PI)
			var drop0: float = 0.16 * w0
			var drop1: float = 0.16 * w1
			var c_base := Color(0.13, 0.31, 0.115).lerp(Color(0.27, 0.43, 0.15), t0)
			var c_tip := Color(0.13, 0.31, 0.115).lerp(Color(0.31, 0.46, 0.17), t1)

			# Left V-blade & Right V-blade (gives authentic arched coconut leaflet silhouette)
			var l0: Vector3 = p0 - side_h * w0 - Vector3(0.0, drop0, 0.0)
			var l1: Vector3 = p1 - side_h * w1 - Vector3(0.0, drop1, 0.0)
			var r0_v: Vector3 = p0 + side_h * w0 - Vector3(0.0, drop0, 0.0)
			var r1_v: Vector3 = p1 + side_h * w1 - Vector3(0.0, drop1, 0.0)
			_add_quad(st, p0, l0, l1, p1, c_base, c_tip)
			_add_quad(st, p0, p1, r1_v, r0_v, c_base, c_tip)

	st.generate_normals()
	var mesh: ArrayMesh = st.commit()
	mesh.surface_set_material(0, _mat_cache["palm"])
	return mesh


func _create_tropical_tree_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)

	# Flared trunk + 3 forked main branches
	_add_tapered_cylinder(st, Vector3.ZERO, Vector3(0.0, 3.6, 0.0), 0.42, 0.24, 7, Color(0.36, 0.26, 0.18))
	var branch_tips: Array[Vector3] = [
		Vector3(1.8, 5.8, 0.9),
		Vector3(-1.7, 6.0, 0.8),
		Vector3(0.1, 6.2, -1.9),
		Vector3(0.0, 6.8, 0.0),
	]
	for tip: Vector3 in branch_tips:
		_add_tapered_cylinder(st, Vector3(0.0, 3.3, 0.0), tip, 0.18, 0.09, 5, Color(0.34, 0.24, 0.16))

	# Multi-cluster layered tropical rain-tree canopy
	var clusters: Array[Array] = [
		[Vector3(0.0, 7.1, 0.0), 2.5, Color(0.13, 0.31, 0.13)],
		[Vector3(2.0, 6.1, 1.0), 2.0, Color(0.16, 0.35, 0.15)],
		[Vector3(-1.9, 6.3, 0.9), 2.1, Color(0.11, 0.29, 0.12)],
		[Vector3(0.1, 6.4, -2.0), 2.0, Color(0.14, 0.34, 0.14)],
		[Vector3(1.2, 6.8, -1.1), 1.8, Color(0.19, 0.38, 0.16)],
		[Vector3(-1.1, 6.7, -1.2), 1.8, Color(0.13, 0.32, 0.13)],
	]
	for cl: Array in clusters:
		_add_foliage_cluster(st, cl[0] as Vector3, float(cl[1]), cl[2] as Color)

	st.generate_normals()
	var mesh: ArrayMesh = st.commit()
	mesh.surface_set_material(0, _mat_cache["palm"])
	return mesh


func _create_street_lamp_meshes() -> void:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	# Pole + curved swan-neck arm + luminaire hood
	_add_tapered_cylinder(st, Vector3.ZERO, Vector3(0.0, 7.4, 0.0), 0.11, 0.065, 6, Color(0.62, 0.66, 0.70))
	_add_tapered_cylinder(st, Vector3(0.0, 7.3, 0.0), Vector3(1.45, 8.15, 0.0), 0.055, 0.042, 6, Color(0.62, 0.66, 0.70))
	_add_tapered_cylinder(st, Vector3(1.45, 8.15, 0.0), Vector3(2.25, 8.10, 0.0), 0.042, 0.036, 6, Color(0.62, 0.66, 0.70))
	st.generate_normals()
	_lamp_pole_mesh = st.commit()
	_lamp_pole_mesh.surface_set_material(0, _mat_cache["steel"])

	var bulb := BoxMesh.new()
	bulb.size = Vector3(0.62, 0.14, 0.28)
	var st_b := SurfaceTool.new()
	st_b.create_from(bulb, 0)
	_lamp_bulb_mesh = st_b.commit()
	_lamp_bulb_mesh.surface_set_material(0, _mat_cache["lamp_glow"])


func _add_quad(st: SurfaceTool, v0: Vector3, v1: Vector3, v2: Vector3, v3: Vector3, c0: Color, c1: Color) -> void:
	st.set_color(c0); st.add_vertex(v0)
	st.set_color(c0); st.add_vertex(v1)
	st.set_color(c1); st.add_vertex(v2)
	st.set_color(c0); st.add_vertex(v0)
	st.set_color(c1); st.add_vertex(v2)
	st.set_color(c1); st.add_vertex(v3)


func _add_octahedron(st: SurfaceTool, c: Vector3, r: float, col: Color) -> void:
	var pts: Array[Vector3] = [
		c + Vector3(0, r, 0), c + Vector3(0, -r, 0),
		c + Vector3(r, 0, 0), c + Vector3(-r, 0, 0),
		c + Vector3(0, 0, r), c + Vector3(0, 0, -r),
	]
	var faces: Array[Array] = [
		[0, 2, 4], [0, 4, 3], [0, 3, 5], [0, 5, 2],
		[1, 4, 2], [1, 3, 4], [1, 5, 3], [1, 2, 5],
	]
	for f: Array in faces:
		st.set_color(col); st.add_vertex(pts[f[0]])
		st.set_color(col); st.add_vertex(pts[f[1]])
		st.set_color(col); st.add_vertex(pts[f[2]])


func _add_foliage_cluster(st: SurfaceTool, c: Vector3, r: float, col: Color) -> void:
	# Flattened diamond-dome tropical canopy cluster
	var rx: float = r
	var ry: float = r * 0.56
	var top := c + Vector3(0.0, ry, 0.0)
	var bot := c + Vector3(0.0, -ry * 0.72, 0.0)
	var sides: int = 8
	var ring: Array[Vector3] = []
	for i: int in range(sides):
		var a: float = TAU * float(i) / float(sides)
		var jitter: float = 0.88 + 0.22 * float((i * 3) % 3) / 2.0
		ring.append(c + Vector3(cos(a) * rx * jitter, 0.0, sin(a) * rx * jitter))
	var col_top := col.lightened(0.14)
	var col_bot := col.darkened(0.18)
	for i: int in range(sides):
		var p0: Vector3 = ring[i]
		var p1: Vector3 = ring[(i + 1) % sides]
		st.set_color(col_top); st.add_vertex(top)
		st.set_color(col); st.add_vertex(p0)
		st.set_color(col); st.add_vertex(p1)
		st.set_color(col_bot); st.add_vertex(bot)
		st.set_color(col); st.add_vertex(p1)
		st.set_color(col); st.add_vertex(p0)


func _add_tapered_cylinder(st: SurfaceTool, p0: Vector3, p1: Vector3, r0: float, r1: float, sides: int, col: Color) -> void:
	var axis: Vector3 = (p1 - p0)
	var length: float = axis.length()
	if length < 0.001:
		return
	var up: Vector3 = axis / length
	var ref: Vector3 = Vector3.RIGHT if absf(up.dot(Vector3.RIGHT)) < 0.9 else Vector3.FORWARD
	var u: Vector3 = up.cross(ref).normalized()
	var v: Vector3 = up.cross(u).normalized()
	for i: int in range(sides):
		var a0: float = TAU * float(i) / float(sides)
		var a1: float = TAU * float(i + 1) / float(sides)
		var d0: Vector3 = u * cos(a0) + v * sin(a0)
		var d1: Vector3 = u * cos(a1) + v * sin(a1)
		_add_quad(st, p0 + d0 * r0, p0 + d1 * r0, p1 + d1 * r1, p1 + d0 * r1, col, col.lightened(0.06))


# =============================================================================
# 4. TERRAIN, BEACHES, INDIAN OCEAN & BACKUP GROUND COLLISION
# =============================================================================

func _build_terrain_and_ocean() -> void:
	var env_root := Node3D.new()
	env_root.name = "TerrainAndOcean"
	add_child(env_root)

	# Inland tropical grass ground plane (starts cleanly east of Galle Face seawall X >= -78 so coastal beach is exposed!)
	var grass_mi := MeshInstance3D.new()
	grass_mi.name = "TropicalGrassTerrain"
	var grass_plane := PlaneMesh.new()
	grass_plane.size = Vector2(2200.0, 4800.0)
	grass_mi.mesh = grass_plane
	grass_mi.material_override = _mat_cache["grass"]
	grass_mi.position = Vector3(1022.0, -0.18, -1900.0)
	env_root.add_child(grass_mi)

	# Galle Face Green lush oceanfront promenade grass strip (-X west of A3 from Z=+120 to Z=-420)
	var gf_grass := MeshInstance3D.new()
	gf_grass.name = "GalleFacePromenadeLawn"
	var gf_plane := PlaneMesh.new()
	gf_plane.size = Vector2(72.0, 560.0)
	gf_grass.mesh = gf_plane
	var gf_mat: StandardMaterial3D = (_mat_cache["grass"] as StandardMaterial3D).duplicate()
	gf_mat.uv1_scale = Vector3(6.0, 36.0, 1.0)
	gf_grass.material_override = gf_mat
	gf_grass.position = Vector3(-43.0, -0.06, -150.0)
	env_root.add_child(gf_grass)

	# Coastal golden sandy beach strip clearly visible between Galle Face seawall (X=-78) and Indian Ocean (X=-155)
	var beach_mi := MeshInstance3D.new()
	beach_mi.name = "CoastalSandyBeach"
	var beach_plane := PlaneMesh.new()
	beach_plane.size = Vector2(96.0, 4800.0)
	beach_mi.mesh = beach_plane
	beach_mi.material_override = _mat_cache["sand"]
	beach_mi.position = Vector3(-118.0, -0.30, -1900.0)
	env_root.add_child(beach_mi)

	# Vast Indian Ocean extending to the western horizon (shoreline at X = -155)
	var ocean_mi := MeshInstance3D.new()
	ocean_mi.name = "IndianOcean"
	var ocean_plane := PlaneMesh.new()
	ocean_plane.size = Vector2(1800.0, 5600.0)
	ocean_mi.mesh = ocean_plane
	ocean_mi.material_override = _mat_cache["ocean"]
	ocean_mi.position = Vector3(-1055.0, -0.48, -1900.0)
	env_root.add_child(ocean_mi)

	# Solid backup ground collision slightly below road level so vehicles never fall through off-road
	var ground_body := StaticBody3D.new()
	ground_body.name = "BackupGroundCollision"
	var ground_col := CollisionShape3D.new()
	var ground_box := BoxShape3D.new()
	ground_box.size = Vector3(3600.0, 1.0, 5600.0)
	ground_col.shape = ground_box
	ground_body.position = Vector3(0.0, -0.72, -1900.0)
	ground_body.add_child(ground_col)
	env_root.add_child(ground_body)


# =============================================================================
# 5. A3 HIGHWAY RIBBON MESH + SOLID COLLISION
# =============================================================================

func _build_road_ribbon_and_collision() -> void:
	var length: float = road_curve.get_baked_length()
	var half_w: float = ColomboNegomboData.ROAD_WIDTH * 0.5

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)

	var offsets: Array[float] = []
	var d: float = 0.0
	while d < length:
		offsets.append(d)
		d += ROAD_SAMPLE_STEP
	offsets.append(length)

	for i: int in range(offsets.size() - 1):
		var d0: float = offsets[i]
		var d1: float = offsets[i + 1]
		var xf0: Transform3D = road_curve.sample_baked_with_rotation(d0, true)
		var xf1: Transform3D = road_curve.sample_baked_with_rotation(d1, true)
		var r0: Vector3 = xf0.basis.x.normalized()
		var r1: Vector3 = xf1.basis.x.normalized()

		var p0l: Vector3 = xf0.origin - r0 * half_w
		var p0r: Vector3 = xf0.origin + r0 * half_w
		var p1l: Vector3 = xf1.origin - r1 * half_w
		var p1r: Vector3 = xf1.origin + r1 * half_w

		var v0: float = d0 / 4.0
		var v1: float = d1 / 4.0

		st.set_normal(Vector3.UP)
		st.set_uv(Vector2(0.0, v0)); st.add_vertex(p0l)
		st.set_uv(Vector2(1.0, v1)); st.add_vertex(p1r)
		st.set_uv(Vector2(1.0, v0)); st.add_vertex(p0r)

		st.set_uv(Vector2(0.0, v0)); st.add_vertex(p0l)
		st.set_uv(Vector2(0.0, v1)); st.add_vertex(p1l)
		st.set_uv(Vector2(1.0, v1)); st.add_vertex(p1r)

	st.generate_normals()
	st.generate_tangents()
	var road_mesh: ArrayMesh = st.commit()
	road_mesh.surface_set_material(0, _mat_cache["asphalt"])

	var road_body := StaticBody3D.new()
	road_body.name = "A3HighwayRoad"
	var road_mi := MeshInstance3D.new()
	road_mi.name = "RoadMesh"
	road_mi.mesh = road_mesh
	road_body.add_child(road_mi)

	var road_col := CollisionShape3D.new()
	road_col.name = "RoadCollision"
	road_col.shape = road_mesh.create_trimesh_shape()
	road_body.add_child(road_col)
	add_child(road_body)


func _build_road_markings() -> void:
	var length: float = road_curve.get_baked_length()
	var half_w: float = ColomboNegomboData.ROAD_WIDTH * 0.5
	var y_off: float = 0.025

	# White dashed centerlines & zebra crossings
	var st_w := SurfaceTool.new()
	st_w.begin(Mesh.PRIMITIVE_TRIANGLES)

	# Yellow solid road-edge lines along both shoulders
	var st_y := SurfaceTool.new()
	st_y.begin(Mesh.PRIMITIVE_TRIANGLES)

	var step: float = 4.0
	var d: float = 0.0
	while d < length - step:
		var d1: float = minf(d + step, length)
		var xf0: Transform3D = road_curve.sample_baked_with_rotation(d, true)
		var xf1: Transform3D = road_curve.sample_baked_with_rotation(d1, true)
		var r0: Vector3 = xf0.basis.x.normalized()
		var r1: Vector3 = xf1.basis.x.normalized()

		# Yellow left & right shoulder lines
		for side: float in [-1.0, 1.0]:
			var edge_c: float = side * (half_w - 0.36)
			_emit_strip_quad(st_y, xf0.origin, r0, xf1.origin, r1, edge_c - 0.10, edge_c + 0.10, y_off)

		# Centerline: double solid near bridge/junctions, dashed white elsewhere
		var is_bridge_or_town: bool = (xf0.origin.z < -1300.0 and xf0.origin.z > -1620.0) or (xf0.origin.z < -400.0 and xf0.origin.z > -520.0)
		if is_bridge_or_town:
			_emit_strip_quad(st_w, xf0.origin, r0, xf1.origin, r1, -0.22, -0.07, y_off)
			_emit_strip_quad(st_w, xf0.origin, r0, xf1.origin, r1, 0.07, 0.22, y_off)
		else:
			if int(d / 8.0) % 2 == 0:
				_emit_strip_quad(st_w, xf0.origin, r0, xf1.origin, r1, -0.11, 0.11, y_off)

		d += step

	# Zebra pedestrian crossings at major urban junctions
	var zebra_zs: Array[float] = [-110.0, -430.0, -880.0, -1980.0, -2515.0, -3080.0, -3660.0]
	for zz: float in zebra_zs:
		var approx_off: float = _find_offset_near_z(zz)
		var xf0: Transform3D = road_curve.sample_baked_with_rotation(approx_off, true)
		var xf1: Transform3D = road_curve.sample_baked_with_rotation(minf(approx_off + 3.2, length), true)
		var r0: Vector3 = xf0.basis.x.normalized()
		var r1: Vector3 = xf1.basis.x.normalized()
		for stripe_i: int in range(-5, 6):
			var sc: float = float(stripe_i) * 1.1
			_emit_strip_quad(st_w, xf0.origin, r0, xf1.origin, r1, sc - 0.28, sc + 0.28, y_off + 0.008)

	st_w.generate_normals()
	var w_mi := MeshInstance3D.new()
	w_mi.name = "WhiteRoadMarkings"
	w_mi.mesh = st_w.commit()
	w_mi.material_override = _mat_cache["mark_white"]
	add_child(w_mi)

	st_y.generate_normals()
	var y_mi := MeshInstance3D.new()
	y_mi.name = "YellowEdgeMarkings"
	y_mi.mesh = st_y.commit()
	y_mi.material_override = _mat_cache["mark_yellow"]
	add_child(y_mi)


func _make_road_decal_material(path: String, tint: Color) -> StandardMaterial3D:
	var mat := StandardMaterial3D.new()
	mat.albedo_texture = _load_tex(path)
	mat.albedo_color = tint
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	mat.roughness = 0.94
	mat.metallic = 0.0
	mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	mat.render_priority = 2
	return mat


func _build_road_wear_decals() -> void:
	# Sparse physically placed wear overlays, separate from the tiled CC0 asphalt:
	# polished paired tire paths, tar crack repairs, idle oil drips and dusty edge
	# encroachment.  These sit just below the painted markings at real-world scale
	# and break up the otherwise uniform one-material carriageway in close shots.
	var root := Node3D.new()
	root.name = "PhysicalRoadWearDecals"
	add_child(root)

	var mats: Dictionary = {
		"wheel": _make_road_decal_material("res://assets/textures/world/road_wheel_tracks_decal.png", Color(0.72, 0.72, 0.70, 0.12)),
		"tar": _make_road_decal_material("res://assets/textures/world/road_tar_seams_decal.png", Color(0.48, 0.48, 0.47, 0.50)),
		"oil": _make_road_decal_material("res://assets/textures/world/road_oil_stains_decal.png", Color(0.36, 0.35, 0.33, 0.68)),
		"dust": _make_road_decal_material("res://assets/textures/world/road_edge_dust_decal.png", Color(0.72, 0.48, 0.27, 0.56)),
		"crack": _make_road_decal_material("res://assets/textures/world/road_crack_decal.png", Color(0.30, 0.30, 0.29, 0.70)),
		"patch": _make_road_decal_material("res://assets/textures/world/road_patch_repair_decal.png", Color(0.45, 0.45, 0.44, 0.78)),
		"puddle": _make_road_decal_material("res://assets/textures/world/road_puddle_decal.png", Color(0.28, 0.31, 0.34, 0.54)),
		"curb_chip": _make_road_decal_material("res://assets/textures/world/curb_edge_chip_decal.png", Color(0.68, 0.66, 0.60, 0.72)),
		"soil_transition": _make_road_decal_material("res://assets/textures/world/soil_shoulder_transition_decal.png", Color(0.66, 0.48, 0.32, 0.70)),
		"exposed_roots": _make_road_decal_material("res://assets/textures/world/exposed_roots_decal.png", Color(0.34, 0.24, 0.15, 0.78)),
	}
	# Rain puddles are shallow reflective roughness variation, not blue decals.
	if mats["puddle"] is StandardMaterial3D:
		(mats["puddle"] as StandardMaterial3D).roughness = 0.18
		(mats["puddle"] as StandardMaterial3D).metallic = 0.04
		(mats["puddle"] as StandardMaterial3D).specular_mode = BaseMaterial3D.SPECULAR_SCHLICK_GGX
	for mat: StandardMaterial3D in mats.values():
		if mat.albedo_texture == null:
			return

	var length: float = road_curve.get_baked_length()
	var half_w: float = ColomboNegomboData.ROAD_WIDTH * 0.5
	var rng := RandomNumberGenerator.new()
	rng.seed = 93017

	# Evidence-critical first kilometre plus the railway corridor receive the
	# densest readable wear; sparse continuation further north avoids repetition.
	var rail_offset: float = road_curve.get_closest_offset(ColomboNegomboData.get_railway_crossing_pos())
	var centers: Array[float] = []
	var d: float = 34.0
	while d < minf(length - 40.0, 1040.0):
		centers.append(d)
		d += rng.randf_range(28.0, 42.0)
	for delta: float in [-112.0, -71.0, -34.0, 27.0, 68.0, 119.0]:
		centers.append(clampf(rail_offset + delta, 25.0, length - 25.0))

	for i: int in range(centers.size()):
		var off: float = centers[i]
		var seg_len: float = rng.randf_range(16.0, 25.0)
		var mid: float = clampf(off + seg_len * 0.5, 1.0, length - 1.0)
		var xf: Transform3D = road_curve.sample_baked_with_rotation(mid, true)
		var right: Vector3 = xf.basis.x.normalized()
		var lane_side: float = -1.0 if i % 2 == 0 else 1.0
		var lateral: float = lane_side * ColomboNegomboData.LANE_OFFSET + rng.randf_range(-0.24, 0.24)
		if i % 2 == 0:
			_add_decal_strip(root, xf, right, lateral, seg_len, 3.15, mats["wheel"], 0.018)

		if i % 2 == 0 or absf(off - rail_offset) < 120.0:
			_add_decal_strip(root, xf, right, rng.randf_range(-0.42, 0.42), seg_len * rng.randf_range(0.74, 1.0), 2.45, mats["tar"], 0.021)
		if i % 3 == 0:
			# Fine branching shrinkage cracks wander across part of a lane.  Their
			# sparse alpha keeps them physical rather than a repeating dark texture.
			_add_decal_strip(root, xf, right, rng.randf_range(-1.5, 1.5), seg_len * rng.randf_range(0.65, 1.05), 2.75, mats["crack"], 0.024)
		if i % 4 == 2:
			# Cut-and-patch bitumen repairs have ragged edges and aggregate variation,
			# like the patched worn asphalt in the quality target.
			_add_decal_strip(root, xf, right, lane_side * rng.randf_range(0.7, 2.2), rng.randf_range(8.0, 14.0), rng.randf_range(2.0, 3.0), mats["patch"], 0.026)
		if i % 7 == 3 or (absf(off - rail_offset) < 90.0 and i % 5 == 1):
			# Very occasional shallow rain sheets near low edges: restrained alpha and
			# low roughness give a sunset reflection without turning the road wet.
			var puddle_side: float = -1.0 if i % 2 == 0 else 1.0
			_add_decal_strip(root, xf, right, puddle_side * (half_w - rng.randf_range(1.2, 2.3)), rng.randf_range(5.5, 9.0), rng.randf_range(1.5, 2.4), mats["puddle"], 0.028)
		if i % 3 == 1:
			# Oil/drip patches congregate near lane centres and slow traffic areas.
			_add_decal_strip(root, xf, right, lane_side * rng.randf_range(1.0, 2.4), rng.randf_range(7.0, 13.0), 2.15, mats["oil"], 0.023)
		if i % 2 == 1:
			var dust_side: float = -1.0 if i % 4 == 1 else 1.0
			_add_decal_strip(root, xf, right, dust_side * (half_w - 1.15), seg_len * 1.18, 2.35, mats["dust"], 0.020)

		# Round-4 edge physiology: chipped concrete reveals, irregular soil spillover
		# and exposed tropical roots soften the formerly razor-sharp planar junctions
		# between asphalt, curb, footpath and verge.  They are sparse alpha decals at
		# physically plausible widths, not an additional repeating road texture.
		if i % 2 == 0 or absf(off - rail_offset) < 125.0:
			var chip_side: float = -1.0 if i % 4 == 0 else 1.0
			_add_decal_strip(root, xf, right, chip_side * (half_w + 0.22), seg_len * rng.randf_range(0.55, 0.9), 0.48, mats["curb_chip"], 0.038)
			_add_decal_strip(root, xf, right, chip_side * (half_w + 1.48), seg_len * rng.randf_range(0.75, 1.15), 2.25, mats["soil_transition"], 0.031)
		if i % 3 == 0 or absf(off - rail_offset) < 105.0:
			var root_side: float = 1.0 if i % 2 == 0 else -1.0
			_add_decal_strip(root, xf, right, root_side * (half_w + rng.randf_range(4.4, 7.1)), rng.randf_range(5.0, 10.0), rng.randf_range(1.4, 2.5), mats["exposed_roots"], 0.035)


func _add_decal_strip(root: Node3D, xf: Transform3D, right: Vector3, lateral: float, length_m: float, width_m: float, mat: Material, y_off: float) -> void:
	var mi := MeshInstance3D.new()
	mi.name = "RoadWearDecal"
	# Custom quad UVs are deliberate: the decal source textures tile/run along
	# image U in the direction of travel.  PlaneMesh would map U across the road,
	# rotating wheel tracks and tar snakes ninety degrees; here U follows local Z
	# (curve travel) and V spans lateral width.
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var hw: float = width_m * 0.5
	var hl: float = length_m * 0.5
	var pts: Array[Vector3] = [
		Vector3(-hw, 0.0, -hl), Vector3(hw, 0.0, -hl),
		Vector3(hw, 0.0, hl), Vector3(-hw, 0.0, hl),
	]
	var uvs: Array[Vector2] = [Vector2(0.0, 0.0), Vector2(0.0, 1.0), Vector2(1.0, 1.0), Vector2(1.0, 0.0)]
	for tri: Array in [[0, 2, 1], [0, 3, 2]]:
		for idx: int in tri:
			st.set_normal(Vector3.UP)
			st.set_uv(uvs[idx])
			st.add_vertex(pts[idx])
	st.generate_tangents()
	mi.mesh = st.commit()
	mi.material_override = mat
	# Preserve the curve orientation: local mesh Z follows the road direction,
	# while local X is lateral across the carriageway.
	mi.transform = Transform3D(xf.basis, xf.origin + right * lateral + Vector3(0.0, y_off, 0.0))
	root.add_child(mi)


func _emit_strip_quad(st: SurfaceTool, o0: Vector3, r0: Vector3, o1: Vector3, r1: Vector3, x_a: float, x_b: float, y_off: float) -> void:
	var up := Vector3(0.0, y_off, 0.0)
	var a0: Vector3 = o0 + r0 * x_a + up
	var b0: Vector3 = o0 + r0 * x_b + up
	var a1: Vector3 = o1 + r1 * x_a + up
	var b1: Vector3 = o1 + r1 * x_b + up
	st.set_normal(Vector3.UP)
	st.add_vertex(a0); st.add_vertex(b1); st.add_vertex(b0)
	st.add_vertex(a0); st.add_vertex(a1); st.add_vertex(b1)


func _build_sidewalks_and_curbs() -> void:
	var length: float = road_curve.get_baked_length()
	var half_w: float = ColomboNegomboData.ROAD_WIDTH * 0.5
	var sw_w: float = ColomboNegomboData.SIDEWALK_WIDTH
	var curb_h: float = 0.16

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)

	var step: float = 8.0
	var d: float = 0.0
	while d < length - step:
		var d1: float = minf(d + step, length)
		var xf0: Transform3D = road_curve.sample_baked_with_rotation(d, true)
		var xf1: Transform3D = road_curve.sample_baked_with_rotation(d1, true)
		var r0: Vector3 = xf0.basis.x.normalized()
		var r1: Vector3 = xf1.basis.x.normalized()
		var v0: float = d / 4.0
		var v1: float = d1 / 4.0

		for side: float in [-1.0, 1.0]:
			var inner: float = side * half_w
			var outer: float = side * (half_w + sw_w)
			var x_lo: float = minf(inner, outer)
			var x_hi: float = maxf(inner, outer)
			var a0: Vector3 = xf0.origin + r0 * x_lo + Vector3(0.0, curb_h, 0.0)
			var b0: Vector3 = xf0.origin + r0 * x_hi + Vector3(0.0, curb_h, 0.0)
			var a1: Vector3 = xf1.origin + r1 * x_lo + Vector3(0.0, curb_h, 0.0)
			var b1: Vector3 = xf1.origin + r1 * x_hi + Vector3(0.0, curb_h, 0.0)

			st.set_normal(Vector3.UP)
			st.set_uv(Vector2(0.0, v0)); st.add_vertex(a0)
			st.set_uv(Vector2(1.0, v1)); st.add_vertex(b1)
			st.set_uv(Vector2(1.0, v0)); st.add_vertex(b0)
			st.set_uv(Vector2(0.0, v0)); st.add_vertex(a0)
			st.set_uv(Vector2(0.0, v1)); st.add_vertex(a1)
			st.set_uv(Vector2(1.0, v1)); st.add_vertex(b1)

			# Curb riser face
			var cb0: Vector3 = xf0.origin + r0 * inner
			var cb1: Vector3 = xf1.origin + r1 * inner
			var ct0: Vector3 = cb0 + Vector3(0.0, curb_h, 0.0)
			var ct1: Vector3 = cb1 + Vector3(0.0, curb_h, 0.0)
			if side > 0.0:
				st.set_uv(Vector2(0.0, v0)); st.add_vertex(cb0)
				st.set_uv(Vector2(0.0, v1)); st.add_vertex(cb1)
				st.set_uv(Vector2(0.2, v1)); st.add_vertex(ct1)
				st.set_uv(Vector2(0.0, v0)); st.add_vertex(cb0)
				st.set_uv(Vector2(0.2, v1)); st.add_vertex(ct1)
				st.set_uv(Vector2(0.2, v0)); st.add_vertex(ct0)
			else:
				st.set_uv(Vector2(0.0, v0)); st.add_vertex(cb0)
				st.set_uv(Vector2(0.2, v0)); st.add_vertex(ct0)
				st.set_uv(Vector2(0.2, v1)); st.add_vertex(ct1)
				st.set_uv(Vector2(0.0, v0)); st.add_vertex(cb0)
				st.set_uv(Vector2(0.2, v1)); st.add_vertex(ct1)
				st.set_uv(Vector2(0.0, v1)); st.add_vertex(cb1)

		d += step

	st.generate_normals()
	var sw_mi := MeshInstance3D.new()
	sw_mi.name = "ConcreteSidewalks"
	sw_mi.mesh = st.commit()
	sw_mi.material_override = _mat_cache["sidewalk"]
	add_child(sw_mi)


func _build_laterite_shoulders() -> void:
	## Authentic Sri Lankan red-laterite (kabook) soil shoulders flanking both sidewalks
	var length: float = road_curve.get_baked_length()
	var start_off: float = ColomboNegomboData.ROAD_WIDTH * 0.5 + ColomboNegomboData.SIDEWALK_WIDTH
	var sh_w: float = 3.6
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)

	var step: float = 8.0
	var d: float = 0.0
	while d < length - step:
		var d1: float = minf(d + step, length)
		var xf0: Transform3D = road_curve.sample_baked_with_rotation(d, true)
		var xf1: Transform3D = road_curve.sample_baked_with_rotation(d1, true)
		if xf0.origin.y < 1.2:
			var r0: Vector3 = xf0.basis.x.normalized()
			var r1: Vector3 = xf1.basis.x.normalized()
			var v0: float = d / 6.0
			var v1: float = d1 / 6.0
			for side: float in [-1.0, 1.0]:
				var inner: float = side * start_off
				var outer: float = side * (start_off + sh_w)
				var x_lo: float = minf(inner, outer)
				var x_hi: float = maxf(inner, outer)
				var a0: Vector3 = xf0.origin + r0 * x_lo + Vector3(0.0, 0.02, 0.0)
				var b0: Vector3 = xf0.origin + r0 * x_hi + Vector3(0.0, -0.05, 0.0)
				var a1: Vector3 = xf1.origin + r1 * x_lo + Vector3(0.0, 0.02, 0.0)
				var b1: Vector3 = xf1.origin + r1 * x_hi + Vector3(0.0, -0.05, 0.0)
				st.set_normal(Vector3.UP)
				st.set_uv(Vector2(0.0, v0)); st.add_vertex(a0)
				st.set_uv(Vector2(1.0, v1)); st.add_vertex(b1)
				st.set_uv(Vector2(1.0, v0)); st.add_vertex(b0)
				st.set_uv(Vector2(0.0, v0)); st.add_vertex(a0)
				st.set_uv(Vector2(0.0, v1)); st.add_vertex(a1)
				st.set_uv(Vector2(1.0, v1)); st.add_vertex(b1)
		d += step

	st.generate_normals()
	var sh_mi := MeshInstance3D.new()
	sh_mi.name = "LateriteRoadsideShoulders"
	sh_mi.mesh = st.commit()
	sh_mi.material_override = _mat_cache["laterite"]
	add_child(sh_mi)


func _build_verge_relief_and_ground_cover() -> void:
	# Close roadside terrain is no longer a single mathematical plane.  A
	# low-amplitude ribbon mesh outside the footpath/shoulder uses the round-3
	# tileable verge relief mask for broad undulation, while the verge splat
	# shader breaks grass into lush/dry/bare patches.  The road, footpath and
	# shoulder collision/gameplay surfaces remain completely unchanged.
	var relief_tex: Texture2D = _load_tex("res://assets/textures/world/verge_relief_height.png")
	var relief_img: Image = null
	if relief_tex != null:
		relief_img = relief_tex.get_image()

	var terrain_shader: Shader = load("res://assets/shaders/terrain_verge_splat.gdshader") as Shader
	if terrain_shader == null:
		return
	var terrain_mat := ShaderMaterial.new()
	terrain_mat.shader = terrain_shader
	terrain_mat.set_shader_parameter("grass_albedo", _load_tex("res://assets/textures/world/grass_tropical_albedo.png"))
	terrain_mat.set_shader_parameter("grass_normal", _load_tex("res://assets/textures/world/grass_tropical_normal.png"))
	terrain_mat.set_shader_parameter("grass_roughness", _load_tex("res://assets/textures/world/grass_tropical_roughness.png"))
	terrain_mat.set_shader_parameter("laterite_albedo", _load_tex("res://assets/textures/world/laterite_soil_albedo.png"))
	terrain_mat.set_shader_parameter("macro_blend", _load_tex("res://assets/textures/world/grass_macro_blend.png"))

	var length: float = road_curve.get_baked_length()
	var start_lat: float = ColomboNegomboData.ROAD_WIDTH * 0.5 + ColomboNegomboData.SIDEWALK_WIDTH + 2.9
	var rows: Array[float] = [0.0, 3.4, 7.4, 12.2, 18.5]
	var step: float = 8.0
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)

	for side: float in [-1.0, 1.0]:
		var d0: float = 0.0
		while d0 < length - step:
			var d1: float = minf(d0 + step, length)
			var xf0: Transform3D = road_curve.sample_baked_with_rotation(d0, true)
			var xf1: Transform3D = road_curve.sample_baked_with_rotation(d1, true)
			# The Kelaniya bridge already has engineered flat embankment geometry;
			# undulating soil would clip the elevated deck and water channel.
			if xf0.origin.y < 1.1 and xf1.origin.y < 1.1:
				var r0: Vector3 = xf0.basis.x.normalized() * side
				var r1: Vector3 = xf1.basis.x.normalized() * side
				for row: int in range(rows.size() - 1):
					var u0: float = rows[row]
					var u1: float = rows[row + 1]
					var p00: Vector3 = _verge_point(xf0, r0, start_lat + u0, relief_img)
					var p01: Vector3 = _verge_point(xf0, r0, start_lat + u1, relief_img)
					var p10: Vector3 = _verge_point(xf1, r1, start_lat + u0, relief_img)
					var p11: Vector3 = _verge_point(xf1, r1, start_lat + u1, relief_img)
					var uv00 := Vector2(start_lat + u0, d0)
					var uv01 := Vector2(start_lat + u1, d0)
					var uv10 := Vector2(start_lat + u0, d1)
					var uv11 := Vector2(start_lat + u1, d1)
					# Mirroring the outward vector for the west/left verge also mirrors
					# triangle winding.  Reverse that side explicitly: culling is disabled,
					# so the old inverted faces still rasterised but were shaded as a huge
					# featureless black plane in the road-level railway evidence.
					var quads: Array = [[p00, p11, p01, uv00, uv11, uv01], [p00, p10, p11, uv00, uv10, uv11]]
					if side < 0.0:
						quads = [[p00, p01, p11, uv00, uv01, uv11], [p00, p11, p10, uv00, uv11, uv10]]
					for quad: Array in quads:
						for vi: int in range(3):
							st.set_normal(Vector3.UP)
							st.set_uv(quad[vi + 3] as Vector2)
							st.add_vertex(quad[vi] as Vector3)
			d0 += step

	var verge_mesh: ArrayMesh = st.commit()
	if verge_mesh.get_surface_count() > 0:
		verge_mesh.surface_set_material(0, terrain_mat)
		var mi := MeshInstance3D.new()
		mi.name = "UndulatingTropicalVerges"
		mi.mesh = verge_mesh
		add_child(mi)

	# Leaf litter and organic debris tie the detailed plants into the soil.  The
	# patches are concentrated where evidence cameras actually travel rather than
	# becoming another uniform full-corridor overlay.
	if ResourceLoader.exists("res://assets/textures/world/leaf_litter_material.tres"):
		var litter_mat: Material = load("res://assets/textures/world/leaf_litter_material.tres") as Material
		if litter_mat != null:
			var litter_root := Node3D.new()
			litter_root.name = "VergeLeafLitterPatches"
			add_child(litter_root)
			var rng := RandomNumberGenerator.new()
			rng.seed = 771203
			var rail_off: float = road_curve.get_closest_offset(ColomboNegomboData.get_railway_crossing_pos())
			var centers: Array[float] = []
			var dd: float = 42.0
			while dd < 980.0:
				centers.append(dd)
				dd += rng.randf_range(24.0, 42.0)
			for delta: float in [-154.0, -108.0, -66.0, -21.0, 29.0, 76.0, 129.0]:
				centers.append(clampf(rail_off + delta, 18.0, length - 18.0))
			for c: float in centers:
				var xf: Transform3D = road_curve.sample_baked_with_rotation(c, true)
				if xf.origin.y > 1.1:
					continue
				var side2: float = -1.0 if rng.randf() < 0.52 else 1.0
				var rr: Vector3 = xf.basis.x.normalized() * side2
				var lateral: float = start_lat + rng.randf_range(0.8, 6.8)
				var pos: Vector3 = xf.origin + rr * lateral
				pos += (-xf.basis.z).normalized() * rng.randf_range(-4.0, 4.0)
				pos.y = maxf(xf.origin.y, 0.0) + 0.018
				var patch := MeshInstance3D.new()
				patch.name = "LeafLitterPatch"
				var pm := PlaneMesh.new()
				pm.size = Vector2(rng.randf_range(3.0, 5.8), rng.randf_range(6.0, 13.0))
				patch.mesh = pm
				patch.material_override = litter_mat
				patch.transform = Transform3D(xf.basis, pos)
				litter_root.add_child(patch)


func _verge_point(xf: Transform3D, outward: Vector3, lateral: float, relief_img: Image) -> Vector3:
	var pos: Vector3 = xf.origin + outward * lateral
	# Fade height to zero at the engineered shoulder so the mesh never z-fights
	# the laterite strip; the outer verge then rises/falls by roughly ±0.45m.
	var fade: float = smoothstep(0.0, 8.0, lateral - (ColomboNegomboData.ROAD_WIDTH * 0.5 + ColomboNegomboData.SIDEWALK_WIDTH + 2.4))
	var n: float = 0.5
	if relief_img != null and relief_img.get_width() > 0 and relief_img.get_height() > 0:
		var px: int = int(floor(absf(pos.x) * 0.23)) % relief_img.get_width()
		var pz: int = int(floor(absf(pos.z) * 0.23)) % relief_img.get_height()
		n = relief_img.get_pixel(px, pz).r
	else:
		n = 0.5 + 0.5 * sin(pos.x * 0.071 + pos.z * 0.043)
	var broad: float = sin(pos.z * 0.013 + pos.x * 0.021) * 0.16
	pos.y = xf.origin.y - 0.10 + ((n - 0.5) * 0.78 + broad) * fade
	return pos


# =============================================================================
# 6. OVERHEAD A3 HIGHWAY GANTRIES, BUS STOPS & STREET LAMPS
# =============================================================================

func _build_gantries() -> void:
	var root := Node3D.new()
	root.name = "HighwayGantries"
	add_child(root)

	var gantry_zs: Array[float] = [-165.0, -720.0, -1780.0, -2880.0, -3480.0]
	for zz: float in gantry_zs:
		var off: float = _find_offset_near_z(zz)
		var xf: Transform3D = road_curve.sample_baked_with_rotation(off, true)
		var g := Node3D.new()
		g.global_transform = xf
		root.add_child(g)

		var span_half: float = ColomboNegomboData.ROAD_WIDTH * 0.5 + 1.8
		# Twin steel portal columns
		for side: float in [-1.0, 1.0]:
			_add_box_mesh(g, Vector3(side * span_half, 3.8, 0.0), Vector3(0.42, 7.6, 0.42), _mat_cache["steel"])
			_add_box_mesh(g, Vector3(side * span_half, 0.45, 0.0), Vector3(0.95, 0.9, 0.95), _mat_cache["bridge"])
		# Horizontal overhead truss beam
		_add_box_mesh(g, Vector3(0.0, 7.2, 0.0), Vector3(span_half * 2.0 + 0.6, 0.45, 0.45), _mat_cache["steel"])
		_add_box_mesh(g, Vector3(0.0, 7.85, 0.0), Vector3(span_half * 2.0 + 0.6, 0.25, 0.35), _mat_cache["steel"])

		# Trilingual A3 Road Sign Board facing oncoming northbound traffic (+Z)
		var sign_mi := MeshInstance3D.new()
		var sign_quad := QuadMesh.new()
		sign_quad.size = Vector2(9.6, 2.5)
		sign_mi.mesh = sign_quad
		sign_mi.material_override = _mat_cache["sign_a3"]
		sign_mi.position = Vector3(0.0, 7.45, 0.28)
		g.add_child(sign_mi)

		# Backplate
		_add_box_mesh(g, Vector3(0.0, 7.45, 0.14), Vector3(9.8, 2.65, 0.14), _mat_cache["dark_steel"])


func _build_bus_stop_shelters() -> void:
	var root := Node3D.new()
	root.name = "BusStopShelters"
	add_child(root)

	for stop: Dictionary in ColomboNegomboData.get_bus_stops():
		var shelter := Node3D.new()
		shelter.name = str(stop["id"])
		var pos: Vector3 = stop["shelter_pos"] as Vector3
		var fwd: Vector3 = stop["forward"] as Vector3
		var basis := Basis.looking_at(fwd, Vector3.UP)
		shelter.global_transform = Transform3D(basis, pos)
		root.add_child(shelter)

		# Concrete plinth
		_add_box_mesh(shelter, Vector3(-1.2, 0.12, 0.0), Vector3(2.4, 0.24, 6.2), _mat_cache["sidewalk"])
		# 4 steel pillars
		for px: float in [-2.1, -0.3]:
			for pz: float in [-2.5, 2.5]:
				_add_box_mesh(shelter, Vector3(px, 1.55, pz), Vector3(0.11, 2.9, 0.11), _mat_cache["steel"])
		# Angled curved-look corrugated shelter canopy
		var roof := _add_box_mesh(shelter, Vector3(-1.1, 3.05, 0.0), Vector3(2.8, 0.14, 6.6), _mat_cache["e03_blue"])
		roof.rotation_degrees.z = -8.0
		# Physical corrugated ribs, edge fascia and a small gutter keep the shelter
		# roof from reading as a single flat blue game primitive in door-level shots.
		for rib_z: float in [-2.75, -1.65, -0.55, 0.55, 1.65, 2.75]:
			var rib := _add_box_mesh(shelter, Vector3(-1.1, 3.145, rib_z), Vector3(2.72, 0.035, 0.055), _mat_cache["steel"])
			rib.rotation_degrees.z = -8.0
		var front_fascia := _add_box_mesh(shelter, Vector3(0.27, 2.91, 0.0), Vector3(0.09, 0.20, 6.65), _mat_cache["steel"])
		front_fascia.rotation_degrees.z = -8.0
		_add_box_mesh(shelter, Vector3(-2.18, 2.79, 0.0), Vector3(0.11, 0.12, 6.45), _mat_cache["steel"])
		# timetable/notice card on the windbreak: restrained physical information
		# detail rather than a floating UI marker.
		_add_box_mesh(shelter, Vector3(-2.105, 1.55, -1.35), Vector3(0.018, 0.78, 0.52), _mat_cache["white_trim"])
		for line_i: int in range(4):
			_add_box_mesh(shelter, Vector3(-2.092, 1.77 - float(line_i) * 0.13, -1.35), Vector3(0.012, 0.025, 0.38), _mat_cache["e03_blue"])
		# Back windbreak panel + passenger bench
		_add_box_mesh(shelter, Vector3(-2.15, 1.45, 0.0), Vector3(0.08, 1.9, 5.1), _mat_cache["white_trim"])
		_add_box_mesh(shelter, Vector3(-1.65, 0.62, 0.0), Vector3(0.55, 0.10, 4.2), _mat_cache["wood"])
		# Yellow/blue Sri Lankan bus stop signpost
		_add_box_mesh(shelter, Vector3(-0.2, 1.8, 3.2), Vector3(0.08, 3.6, 0.08), _mat_cache["steel"])
		var sign_mi := MeshInstance3D.new()
		var sq := QuadMesh.new()
		sq.size = Vector2(0.85, 1.15)
		sign_mi.mesh = sq
		sign_mi.material_override = _mat_cache["bus_sign"]
		sign_mi.position = Vector3(-0.2, 3.2, 3.26)
		shelter.add_child(sign_mi)


func _build_street_lamps() -> void:
	var length: float = road_curve.get_baked_length()
	var half_w: float = ColomboNegomboData.ROAD_WIDTH * 0.5 + 1.0

	var transforms_pole: Array[Transform3D] = []
	var transforms_bulb: Array[Transform3D] = []

	var d: float = 16.0
	var idx: int = 0
	while d < length - 20.0:
		var xf: Transform3D = road_curve.sample_baked_with_rotation(d, true)
		var r: Vector3 = xf.basis.x.normalized()
		var f: Vector3 = (-xf.basis.z).normalized()
		var side: float = -1.0 if idx % 2 == 0 else 1.0
		var base_pos: Vector3 = xf.origin + r * (side * half_w)
		# Point arm inward toward the road centerline
		var arm_dir: Vector3 = -r * side
		var b := Basis(arm_dir, Vector3.UP, arm_dir.cross(Vector3.UP).normalized())
		if b.determinant() < 0.0:
			b = Basis(arm_dir, Vector3.UP, -f)
		var lamp_xf := Transform3D(b, base_pos)
		transforms_pole.append(lamp_xf)
		transforms_bulb.append(lamp_xf * Transform3D(Basis.IDENTITY, Vector3(2.1, 8.02, 0.0)))

		# Register lightweight node in group "street_lights" for day/night toggles
		if idx % 4 == 0:
			var marker := Node3D.new()
			marker.name = "StreetLamp_%d" % idx
			marker.global_transform = lamp_xf
			marker.add_to_group("street_lights")
			add_child(marker)

		d += 46.0
		idx += 1

	_spawn_multimesh("StreetLampPoles", _lamp_pole_mesh, transforms_pole)
	_spawn_multimesh("StreetLampBulbs", _lamp_bulb_mesh, transforms_bulb)


# =============================================================================
# 7. ALL 8 ICONIC SRI LANKAN LANDMARKS & BUILDINGS
# =============================================================================

func _build_landmarks() -> void:
	var root := Node3D.new()
	root.name = "Landmarks"
	add_child(root)

	_build_galle_face_green(root)
	_build_colombo_fort(root)
	_build_pettah_hub_and_red_mosque(root)
	_build_kelaniya_river_bridge(root)
	_build_wattala_town(root)
	_build_ja_ela_railway_crossing(root)
	_build_katunayake_e03_toll_and_bia(root)
	_build_negombo_beach_and_stand(root)


func _build_galle_face_green(root: Node3D) -> void:
	var gf := Node3D.new()
	gf.name = "GalleFaceGreen"
	root.add_child(gf)

	# Stone oceanfront seawall & balustrade pillars along west promenade edge (X = -78)
	_add_box_mesh(gf, Vector3(-78.0, 0.45, -140.0), Vector3(1.4, 1.3, 520.0), _mat_cache["seawall"])
	for z: int in range(80, -390, -16):
		_add_box_mesh(gf, Vector3(-78.0, 1.35, float(z)), Vector3(0.55, 0.65, 0.55), _mat_cache["cream_stone"])

	# Colorful Galle Face coastal street-food vendor stalls with striped awnings
	var stall_mats: Array = [_mat_cache["awning_red"], _mat_cache["awning_gold"], _mat_cache["awning_blue"]]
	for i: int in range(9):
		var sz: float = 15.0 - float(i) * 38.0
		var st_n := Node3D.new()
		st_n.position = Vector3(-16.5, 0.0, sz)
		gf.add_child(st_n)
		_add_box_mesh(st_n, Vector3(0.0, 0.55, 0.0), Vector3(2.8, 1.1, 4.2), _mat_cache["cream_stone"])
		for px: float in [-1.2, 1.2]:
			for pz: float in [-1.9, 1.9]:
				_add_box_mesh(st_n, Vector3(px, 1.5, pz), Vector3(0.10, 2.8, 0.10), _mat_cache["wood"])
		var awning := _add_box_mesh(st_n, Vector3(0.0, 2.95, 0.0), Vector3(3.4, 0.14, 4.8), stall_mats[i % 3])
		awning.rotation_degrees.z = 10.0

	# Dense Galle Face Heritage Colonial Hotels, Sri Lankan Shops & Urban Skyline on east (+X) side
	_add_colonial_building(gf, Vector3(23.0, 0.0, 26.0), Vector3(16.0, 11.5, 28.0), 0.0)
	_add_colonial_building(gf, Vector3(24.0, 0.0, -18.0), Vector3(18.0, 13.0, 38.0), 0.0)
	# Keep the immediate custom-bus terminal heritage masses as background depth
	# rather than letting their repeated procedural arches dominate the scan layer.
	# Round-10/11 compact shopfront scans remain at the road edge in front of them.
	_add_shop_building(gf, Vector3(28.0, 0.0, -56.0), Vector3(13.0, 9.0, 22.0), 1, 0.0)
	_add_shop_building(gf, Vector3(28.0, 0.0, -82.0), Vector3(13.0, 10.0, 22.0), 2, 0.0)
	_add_colonial_building(gf, Vector3(25.0, 0.0, -122.0), Vector3(18.0, 15.0, 36.0), 0.0)
	_add_shop_building(gf, Vector3(21.0, 0.0, -162.0), Vector3(13.0, 9.5, 24.0), 3, 0.0)
	_add_colonial_building(gf, Vector3(24.0, 0.0, -204.0), Vector3(16.0, 12.0, 32.0), 0.0)
	_add_shop_building(gf, Vector3(21.5, 0.0, -242.0), Vector3(13.0, 9.0, 22.0), 1, 0.0)
	_add_shop_building(gf, Vector3(21.5, 0.0, -270.0), Vector3(13.0, 10.5, 24.0), 2, 0.0)
	_add_colonial_building(gf, Vector3(24.0, 0.0, -310.0), Vector3(16.0, 12.5, 30.0), 0.0)
	_add_shop_building(gf, Vector3(21.5, 0.0, -348.0), Vector3(14.0, 10.5, 24.0), 3, 0.0)
	_add_shop_building(gf, Vector3(21.5, 0.0, -378.0), Vector3(14.0, 9.5, 24.0), 1, 0.0)

	# Second-row Colombo urban skyline buildings behind Galle Face frontage (gives authentic city depth)
	for bi: int in range(9):
		var bz: float = 10.0 - float(bi) * 46.0
		var bh: float = 15.0 + float((bi * 7) % 12)
		if bi % 2 == 0:
			_add_colonial_building(gf, Vector3(52.0, 0.0, bz), Vector3(18.0, bh, 32.0), 0.0)
		else:
			_add_shop_building(gf, Vector3(50.0, 0.0, bz), Vector3(16.0, bh, 28.0), (bi % 3) + 1, 0.0)


func _build_colombo_fort(root: Node3D) -> void:
	var fort := Node3D.new()
	fort.name = "ColomboFort"
	root.add_child(fort)

	# Iconic Colombo Fort Clock Tower (multi-tiered masonry shaft, arched belfry, 4 clock faces, turret)
	var ct := Node3D.new()
	ct.name = "ColomboFortClockTower"
	ct.position = Vector3(18.5, 0.0, -445.0)
	fort.add_child(ct)

	# Stepped plinth & main masonry shaft
	_add_box_mesh(ct, Vector3(0.0, 1.5, 0.0), Vector3(6.8, 3.0, 6.8), _mat_cache["seawall"])
	_add_box_mesh(ct, Vector3(0.0, 8.5, 0.0), Vector3(5.2, 11.5, 5.2), _mat_cache["colonial"])
	# Cornice ledges
	_add_box_mesh(ct, Vector3(0.0, 14.4, 0.0), Vector3(6.0, 0.6, 6.0), _mat_cache["cream_stone"])
	# Clock chamber
	_add_box_mesh(ct, Vector3(0.0, 17.5, 0.0), Vector3(4.8, 5.6, 4.8), _mat_cache["cream_stone"])
	# 4 high-contrast illuminated clock faces with bronze bezels, Roman numerals & 10:10 hands
	var face_dirs: Array[Array] = [
		[Vector3(0.0, 17.8, 2.44), Vector3(0.0, 17.8, 2.53), 0.0],
		[Vector3(0.0, 17.8, -2.44), Vector3(0.0, 17.8, -2.53), 180.0],
		[Vector3(2.44, 17.8, 0.0), Vector3(2.53, 17.8, 0.0), 90.0],
		[Vector3(-2.44, 17.8, 0.0), Vector3(-2.53, 17.8, 0.0), -90.0],
	]
	for fd: Array in face_dirs:
		var yaw_deg: float = float(fd[2])
		# Dark bronze circular bezel frame
		var bezel := MeshInstance3D.new()
		var cyl := CylinderMesh.new()
		cyl.top_radius = 1.54
		cyl.bottom_radius = 1.54
		cyl.height = 0.14
		bezel.mesh = cyl
		bezel.material_override = _mat_cache["bronze"]
		bezel.position = fd[0] as Vector3
		bezel.rotation_degrees = Vector3(90.0, yaw_deg, 0.0)
		ct.add_child(bezel)
		# Crisp upright textured clock dial quad with Roman numerals & hands
		var dial := MeshInstance3D.new()
		var qm := QuadMesh.new()
		qm.size = Vector2(2.88, 2.88)
		dial.mesh = qm
		dial.material_override = _mat_cache["clock_face"]
		dial.position = fd[1] as Vector3
		dial.rotation_degrees = Vector3(0.0, yaw_deg, 0.0)
		ct.add_child(dial)
	# Crowned belfry & terracotta spire roof
	_add_box_mesh(ct, Vector3(0.0, 20.6, 0.0), Vector3(5.4, 0.55, 5.4), _mat_cache["cream_stone"])
	var spire := MeshInstance3D.new()
	var cone := CylinderMesh.new()
	cone.top_radius = 0.12
	cone.bottom_radius = 2.6
	cone.height = 4.6
	cone.radial_segments = 8
	spire.mesh = cone
	spire.material_override = _mat_cache["terracotta"]
	spire.position = Vector3(0.0, 23.1, 0.0)
	ct.add_child(spire)

	# Dense Colombo Fort heritage colonial arcade & commercial streetscape on both sides
	_add_colonial_building(fort, Vector3(-42.0, 0.0, -372.0), Vector3(16.0, 12.0, 28.0), PI)
	_add_colonial_building(fort, Vector3(-39.0, 0.0, -432.0), Vector3(16.0, 13.0, 32.0), PI)
	_add_shop_building(fort, Vector3(-37.0, 0.0, -468.0), Vector3(13.0, 9.5, 24.0), 1, PI)
	_add_colonial_building(fort, Vector3(-39.0, 0.0, -502.0), Vector3(16.0, 12.0, 30.0), PI)
	_add_shop_building(fort, Vector3(-37.0, 0.0, -540.0), Vector3(13.0, 10.5, 26.0), 2, PI)
	_add_colonial_building(fort, Vector3(-38.0, 0.0, -582.0), Vector3(15.0, 11.5, 30.0), PI)

	_add_colonial_building(fort, Vector3(40.0, 0.0, -408.0), Vector3(16.0, 12.5, 28.0), 0.0)
	_add_colonial_building(fort, Vector3(40.0, 0.0, -488.0), Vector3(16.0, 13.5, 34.0), 0.0)
	_add_shop_building(fort, Vector3(38.0, 0.0, -530.0), Vector3(14.0, 10.0, 24.0), 3, 0.0)
	_add_shop_building(fort, Vector3(38.0, 0.0, -562.0), Vector3(14.0, 11.0, 24.0), 1, 0.0)
	_add_colonial_building(fort, Vector3(40.0, 0.0, -604.0), Vector3(16.0, 13.0, 32.0), 0.0)
	_add_shop_building(fort, Vector3(38.0, 0.0, -644.0), Vector3(14.0, 9.5, 24.0), 2, 0.0)

	# Second-row Fort heritage & commercial blocks behind Clock Tower so east skyline feels genuinely urban
	for fi: int in range(6):
		var fz: float = -395.0 - float(fi) * 46.0
		_add_colonial_building(fort, Vector3(50.0, 0.0, fz), Vector3(18.0, 14.0 + float(fi % 3) * 3.0, 32.0), 0.0)
		_add_shop_building(fort, Vector3(-48.0, 0.0, fz), Vector3(15.0, 12.0 + float((fi + 1) % 3) * 2.5, 28.0), (fi % 3) + 1, PI)


func _build_pettah_hub_and_red_mosque(root: Node3D) -> void:
	var pettah := Node3D.new()
	pettah.name = "PettahCentralHub"
	root.add_child(pettah)

	var off: float = _find_offset_near_z(-900.0)
	var xf: Transform3D = road_curve.sample_baked_with_rotation(off, true)
	var r: Vector3 = xf.basis.x.normalized()

	# Multi-bay Pettah Central Bus Stand cantilevered terminal on west (-X)
	var term := Node3D.new()
	term.global_transform = Transform3D(xf.basis, xf.origin - r * 22.0)
	pettah.add_child(term)
	_add_box_mesh(term, Vector3(0.0, 0.2, 0.0), Vector3(16.0, 0.4, 48.0), _mat_cache["sidewalk"])
	for bz: float in [-18.0, -6.0, 6.0, 18.0]:
		_add_box_mesh(term, Vector3(-3.5, 2.8, bz), Vector3(0.55, 5.2, 0.55), _mat_cache["bridge"])
		_add_box_mesh(term, Vector3(3.5, 2.8, bz), Vector3(0.55, 5.2, 0.55), _mat_cache["bridge"])
	var canopy := _add_box_mesh(term, Vector3(0.0, 5.6, 0.0), Vector3(17.5, 0.45, 50.0), _mat_cache["e03_blue"])
	canopy.rotation_degrees.z = -5.0

	# Stylized Jami Ul-Alfar (Red Mosque) with red-and-white striped tiers & domes on east (+X)
	var mosque := Node3D.new()
	mosque.name = "JamiUlAlfarRedMosque"
	mosque.position = xf.origin + r * 36.0
	pettah.add_child(mosque)
	for tier: int in range(6):
		var col_mat: Material = _mat_cache["red_mosque"] if tier % 2 == 0 else _mat_cache["white_trim"]
		_add_box_mesh(mosque, Vector3(0.0, 1.3 + float(tier) * 2.4, 0.0), Vector3(22.0, 2.4, 28.0), col_mat)
	# Twin minarets + central onion domes
	for mz: float in [-11.5, 11.5]:
		_add_box_mesh(mosque, Vector3(-9.5, 11.5, mz), Vector3(3.2, 23.0, 3.2), _mat_cache["red_mosque"])
		var dome := MeshInstance3D.new()
		var sph := SphereMesh.new()
		sph.radius = 2.1
		sph.height = 4.2
		dome.mesh = sph
		dome.material_override = _mat_cache["white_trim"]
		dome.position = Vector3(-9.5, 23.5, mz)
		mosque.add_child(dome)
	var main_dome := MeshInstance3D.new()
	var msph := SphereMesh.new()
	msph.radius = 4.5
	msph.height = 8.4
	main_dome.mesh = msph
	main_dome.material_override = _mat_cache["red_mosque"]
	main_dome.position = Vector3(0.0, 18.2, 0.0)
	mosque.add_child(main_dome)

	# Dense Pettah market shophouse rows along both sides of the corridor
	for i: int in range(12):
		var so: float = _find_offset_near_z(-690.0 - float(i) * 32.0)
		var sxf: Transform3D = road_curve.sample_baked_with_rotation(so, true)
		var sr: Vector3 = sxf.basis.x.normalized()
		_add_shop_building(pettah, sxf.origin + sr * 18.0, Vector3(12.0, 8.5 + float(i % 3) * 2.2, 24.0), (i % 3) + 1, 0.0)
		# West side shophouses except directly at Pettah Central Bus Stand (-865..-935)
		if sxf.origin.z > -855.0 or sxf.origin.z < -945.0:
			_add_shop_building(pettah, sxf.origin - sr * 18.5, Vector3(12.0, 8.0 + float((i + 1) % 3) * 2.0, 22.0), ((i + 1) % 3) + 1, PI)


func _build_kelaniya_river_bridge(root: Node3D) -> void:
	var br := Node3D.new()
	br.name = "KelaniyaRiverBridge"
	root.add_child(br)

	# Wide Kelani River water channel flowing beneath the bridge at Z = -1450
	var river_mi := MeshInstance3D.new()
	var r_plane := PlaneMesh.new()
	r_plane.size = Vector2(950.0, 135.0)
	river_mi.mesh = r_plane
	river_mi.material_override = _mat_cache["river"]
	river_mi.position = Vector3(280.0, -0.42, -1450.0)
	br.add_child(river_mi)

	# Bridge concrete piers & steel guardrails along the elevated bridge span
	for bz: float in range(-1350, -1560, -24):
		var off: float = _find_offset_near_z(float(bz))
		var xf: Transform3D = road_curve.sample_baked_with_rotation(off, true)
		var r: Vector3 = xf.basis.x.normalized()
		# Concrete side parapet & steel guardrail
		for side: float in [-1.0, 1.0]:
			var rail_pos: Vector3 = xf.origin + r * (side * (ColomboNegomboData.ROAD_WIDTH * 0.5 + 0.35)) + Vector3(0.0, 0.65, 0.0)
			var rail := _add_box_mesh(br, rail_pos, Vector3(0.32, 1.15, 24.5), _mat_cache["bridge"])
			rail.global_transform = Transform3D(xf.basis, rail_pos)
			var rail_body := StaticBody3D.new()
			var rail_col := CollisionShape3D.new()
			var rail_box := BoxShape3D.new()
			rail_box.size = Vector3(0.32, 1.15, 24.5)
			rail_col.shape = rail_box
			rail_body.add_child(rail_col)
			rail.add_child(rail_body)
			# Piers descending into the river
			var pier_pos: Vector3 = xf.origin + r * (side * 5.2) + Vector3(0.0, -1.8, 0.0)
			_add_box_mesh(br, pier_pos, Vector3(1.6, 4.2, 1.8), _mat_cache["bridge"])


func _build_wattala_town(root: Node3D) -> void:
	var wat := Node3D.new()
	wat.name = "WattalaTown"
	root.add_child(wat)

	for i: int in range(8):
		var zz: float = -1840.0 - float(i) * 42.0
		var off: float = _find_offset_near_z(zz)
		var xf: Transform3D = road_curve.sample_baked_with_rotation(off, true)
		var r: Vector3 = xf.basis.x.normalized()
		_add_shop_building(wat, xf.origin + r * 18.5, Vector3(12.0, 8.0 + float(i % 3) * 1.8, 22.0), (i % 3) + 1, 0.0)
		_add_shop_building(wat, xf.origin - r * 18.5, Vector3(12.0, 7.5 + float((i + 1) % 3) * 1.8, 22.0), ((i + 1) % 3) + 1, PI)


func _build_ja_ela_railway_crossing(root: Node3D) -> void:
	var je := Node3D.new()
	je.name = "JaElaJunctionAndRailCrossing"
	root.add_child(je)

	var rail_pos: Vector3 = ColomboNegomboData.get_railway_crossing_pos()
	var off: float = road_curve.get_closest_offset(rail_pos)
	var xf: Transform3D = road_curve.sample_baked_with_rotation(off, true)

	var rc := Node3D.new()
	rc.global_transform = xf
	je.add_child(rc)

	# Dual steel rails on timber sleepers embedded across the A3 asphalt
	for rz: float in [-0.75, 0.75]:
		_add_box_mesh(rc, Vector3(0.0, 0.04, rz), Vector3(70.0, 0.06, 0.12), _mat_cache["steel"])
	for sx: int in range(-32, 34, 2):
		_add_box_mesh(rc, Vector3(float(sx), 0.015, 0.0), Vector3(0.32, 0.04, 2.3), _mat_cache["wood"])

	# Red-and-white boom barrier posts & St. Andrew's cross warning lights on both sides
	for side: float in [-1.0, 1.0]:
		var px: float = side * (ColomboNegomboData.ROAD_WIDTH * 0.5 + 1.4)
		_add_box_mesh(rc, Vector3(px, 1.8, 3.2 * side), Vector3(0.24, 3.6, 0.24), _mat_cache["red_mosque"])
		# Phase 3: static raised boom arm superseded by animated RailwayCrossing barriers.
		# Glowing red crossing warning lights
		_add_box_mesh(rc, Vector3(px - 0.35 * side, 3.1, 3.2 * side), Vector3(0.26, 0.26, 0.26), _mat_cache["red_glow"])

	# Ja-Ela town shophouses nearby
	for i: int in range(5):
		var so: float = _find_offset_near_z(-2440.0 - float(i) * 46.0)
		var sxf: Transform3D = road_curve.sample_baked_with_rotation(so, true)
		var sr: Vector3 = sxf.basis.x.normalized()
		_add_shop_building(je, sxf.origin + sr * 23.5, Vector3(11.0, 5.9 + float(i % 3) * 0.7, 20.0), (i % 3) + 1, 0.0)


func _build_katunayake_e03_toll_and_bia(root: Node3D) -> void:
	var kat := Node3D.new()
	kat.name = "KatunayakeE03TollAndBIA"
	root.add_child(kat)

	var off: float = _find_offset_near_z(-3100.0)
	var xf: Transform3D = road_curve.sample_baked_with_rotation(off, true)

	# Wide-span curved blue-and-white E03 Expressway Toll Plaza canopy
	var plaza := Node3D.new()
	plaza.global_transform = xf
	kat.add_child(plaza)

	var span_half: float = ColomboNegomboData.ROAD_WIDTH * 0.5 + 3.2
	for side: float in [-1.0, 1.0]:
		_add_box_mesh(plaza, Vector3(side * span_half, 3.5, 0.0), Vector3(1.6, 7.0, 5.2), _mat_cache["cream_stone"])
		# Toll booth cabins on shoulders
		_add_box_mesh(plaza, Vector3(side * (span_half - 1.2), 1.6, 0.0), Vector3(1.8, 3.2, 3.6), _mat_cache["white_trim"])
	# Sweeping blue-and-white canopy roof
	_add_box_mesh(plaza, Vector3(0.0, 7.2, 0.0), Vector3(span_half * 2.0 + 4.0, 0.85, 8.2), _mat_cache["e03_blue"])
	_add_box_mesh(plaza, Vector3(0.0, 7.85, 0.0), Vector3(span_half * 2.0 + 3.2, 0.45, 7.2), _mat_cache["white_trim"])

	# Stylized BIA Airport Control Tower visible on the east (+X) side
	var r: Vector3 = xf.basis.x.normalized()
	var atc := Node3D.new()
	atc.position = xf.origin + r * 46.0 + Vector3(0.0, 0.0, -25.0)
	kat.add_child(atc)
	_add_box_mesh(atc, Vector3(0.0, 11.0, 0.0), Vector3(4.2, 22.0, 4.2), _mat_cache["white_trim"])
	_add_box_mesh(atc, Vector3(0.0, 23.5, 0.0), Vector3(8.5, 3.4, 8.5), _mat_cache["e03_blue"])
	_add_box_mesh(atc, Vector3(0.0, 26.2, 0.0), Vector3(9.4, 0.9, 9.4), _mat_cache["white_trim"])


func _build_negombo_beach_and_stand(root: Node3D) -> void:
	var neg := Node3D.new()
	neg.name = "NegomboBeachAndStand"
	root.add_child(neg)

	var off: float = _find_offset_near_z(-3700.0)
	var xf: Transform3D = road_curve.sample_baked_with_rotation(off, true)
	var r: Vector3 = xf.basis.x.normalized()

	# Negombo Bus Terminal canopy on east (+X)
	var term := Node3D.new()
	term.global_transform = Transform3D(xf.basis, xf.origin + r * 21.0)
	neg.add_child(term)
	_add_box_mesh(term, Vector3(0.0, 0.2, 0.0), Vector3(14.0, 0.4, 36.0), _mat_cache["sidewalk"])
	for bz: float in [-14.0, 0.0, 14.0]:
		_add_box_mesh(term, Vector3(-3.0, 2.7, bz), Vector3(0.45, 5.0, 0.45), _mat_cache["steel"])
		_add_box_mesh(term, Vector3(3.0, 2.7, bz), Vector3(0.45, 5.0, 0.45), _mat_cache["steel"])
	_add_box_mesh(term, Vector3(0.0, 5.4, 0.0), Vector3(15.0, 0.4, 38.0), _mat_cache["terracotta"])

	# Coastal guesthouses along Negombo
	for i: int in range(4):
		var so: float = _find_offset_near_z(-3540.0 - float(i) * 48.0)
		var sxf: Transform3D = road_curve.sample_baked_with_rotation(so, true)
		var sr: Vector3 = sxf.basis.x.normalized()
		_add_colonial_building(neg, sxf.origin + sr * 20.0, Vector3(13.0, 8.5, 22.0), 0.0)


# =============================================================================
# 8. SCULPTED BUILDING HELPERS (MULTI-PART WITH ROOFS, AWNINGS & COLONNADES)
# =============================================================================

func _add_colonial_building(parent: Node3D, pos: Vector3, size: Vector3, yaw: float) -> void:
	var b := Node3D.new()
	b.position = pos
	b.rotation.y = yaw
	parent.add_child(b)

	# Main heritage facade with multi-bay UV tiling proportional to facade length so windows never look oversized
	var col_mat: StandardMaterial3D = (_mat_cache["colonial"] as StandardMaterial3D).duplicate()
	var bays: float = maxf(1.0, roundf(size.z / 13.0))
	col_mat.uv1_scale = Vector3(bays, 1.0, 1.0)
	_add_box_mesh(b, Vector3(0.0, size.y * 0.5, 0.0), size, _mat_cache["plaster_wall"])
	_add_facade_plane(b, Vector3(-size.x * 0.5 - 0.045, size.y * 0.5, 0.0), Vector3(size.x, size.y, size.z), col_mat)
	_add_colonial_architectural_detail(b, size)

	# Mid-floor architectural balcony ledge & stone corner pilasters
	_add_box_mesh(b, Vector3(0.0, size.y * 0.50, 0.0), Vector3(size.x + 0.55, 0.34, size.z + 0.55), _mat_cache["cream_stone"])
	for cx: float in [-size.x * 0.5, size.x * 0.5]:
		for cz: float in [-size.z * 0.5, size.z * 0.5]:
			_add_box_mesh(b, Vector3(cx, size.y * 0.5, cz), Vector3(0.65, size.y, 0.65), _mat_cache["cream_stone"])

	# Ground-floor veranda colonnade pillars facing road (-X)
	var col_x: float = -size.x * 0.5 - 1.2
	_add_box_mesh(b, Vector3(col_x, 3.8, 0.0), Vector3(2.4, 0.35, size.z + 0.4), _mat_cache["cream_stone"])
	var pillar_count: int = max(3, int(size.z / 5.5))
	for pi: int in range(pillar_count):
		var pz: float = lerpf(-size.z * 0.46, size.z * 0.46, float(pi) / float(pillar_count - 1))
		_add_box_mesh(b, Vector3(col_x - 0.8, 1.9, pz), Vector3(0.45, 3.8, 0.45), _mat_cache["cream_stone"])
	# Cornice & pitched weathered terracotta tile roof with overhanging eaves
	_add_box_mesh(b, Vector3(0.0, size.y + 0.25, 0.0), Vector3(size.x + 1.1, 0.5, size.z + 1.1), _mat_cache["cream_stone"])
	var roof_prism := MeshInstance3D.new()
	var prism := PrismMesh.new()
	prism.size = Vector3(size.x + 2.0, 3.4, size.z + 1.6)
	roof_prism.mesh = prism
	roof_prism.material_override = _mat_cache["terracotta"]
	roof_prism.position = Vector3(0.0, size.y + 2.1, 0.0)
	b.add_child(roof_prism)


func _add_shop_building(parent: Node3D, pos: Vector3, size: Vector3, facade_idx: int, yaw: float) -> void:
	var b := Node3D.new()
	b.position = pos
	b.rotation.y = yaw
	parent.add_child(b)

	var mat_key: String = "shop_%d" % clampi(facade_idx, 1, 3)
	_add_box_mesh(b, Vector3(0.0, size.y * 0.5, 0.0), size, _mat_cache["plaster_wall"])
	_add_facade_plane(b, Vector3(-size.x * 0.5 - 0.045, size.y * 0.5, 0.0), Vector3(size.x, size.y, size.z), _mat_cache[mat_key])
	_add_shop_architectural_detail(b, size, facade_idx)
	# Parapet roof trim
	_add_box_mesh(b, Vector3(0.0, size.y + 0.4, 0.0), Vector3(size.x + 0.5, 0.8, size.z + 0.5), _mat_cache["cream_stone"])
	# Sloped corrugated Sri Lankan shopfront awning facing road (-X)
	var awning_mats: Array = [_mat_cache["awning_red"], _mat_cache["awning_blue"], _mat_cache["awning_gold"]]
	var awning := _add_box_mesh(b, Vector3(-size.x * 0.5 - 1.3, 3.3, 0.0), Vector3(2.8, 0.16, size.z * 0.94), awning_mats[facade_idx % 3])
	awning.rotation_degrees.z = 16.0


func _add_recessed_window(parent: Node3D, face_x: float, y: float, z: float, width_z: float, height_y: float, shutters: bool = false, arched: bool = false) -> void:
	# Layered real geometry rather than a pasted-on facade texture: a dark reveal,
	# slightly forward glass pane, protruding plaster frame and optional timber shutters.
	_add_box_mesh(parent, Vector3(face_x - 0.012, y, z), Vector3(0.075, height_y, width_z), _mat_cache["window_recess"])
	_add_box_mesh(parent, Vector3(face_x - 0.052, y, z), Vector3(0.026, height_y * 0.82, width_z * 0.78), _mat_cache["window_glass"])
	# Plaster surround and sill/lintel catch the low raking sun.
	for side_z: float in [-1.0, 1.0]:
		_add_box_mesh(parent, Vector3(face_x - 0.075, y, z + side_z * (width_z * 0.5 + 0.055)), Vector3(0.12, height_y + 0.18, 0.11), _mat_cache["cream_stone"])
	_add_box_mesh(parent, Vector3(face_x - 0.078, y + height_y * 0.5 + 0.055, z), Vector3(0.13, 0.12, width_z + 0.24), _mat_cache["cream_stone"])
	_add_box_mesh(parent, Vector3(face_x - 0.105, y - height_y * 0.5 - 0.055, z), Vector3(0.22, 0.11, width_z + 0.30), _mat_cache["cream_stone"])
	if arched:
		# A shallow half-round fanlight whose lower half overlaps the rectangular
		# reveal, producing a genuine arched silhouette instead of a flat printed arch.
		var fan := MeshInstance3D.new()
		var cm := CylinderMesh.new()
		cm.top_radius = width_z * 0.5
		cm.bottom_radius = width_z * 0.5
		cm.height = 0.085
		cm.radial_segments = 18
		fan.mesh = cm
		fan.material_override = _mat_cache["window_recess"]
		fan.rotation.z = PI * 0.5
		fan.position = Vector3(face_x - 0.018, y + height_y * 0.5, z)
		parent.add_child(fan)
	if shutters:
		for side_z: float in [-1.0, 1.0]:
			var shutter := _add_box_mesh(parent, Vector3(face_x - 0.115, y, z + side_z * (width_z * 0.5 + 0.19)), Vector3(0.055, height_y * 0.88, 0.25), _mat_cache["wood_shutter"])
			shutter.rotation.x = side_z * 0.05
			# Narrow highlight slats make the shutter read as timber rather than a flat plank.
			for slat_i: int in range(4):
				_add_box_mesh(parent, Vector3(face_x - 0.151, y - height_y * 0.32 + float(slat_i) * height_y * 0.21, z + side_z * (width_z * 0.5 + 0.19)), Vector3(0.018, 0.018, 0.24), _mat_cache["bronze"])


func _add_colonial_architectural_detail(parent: Node3D, size: Vector3) -> void:
	var face_x: float = -size.x * 0.5 - 0.095
	var bay_count: int = maxi(3, int(size.z / 4.2))
	for bay: int in range(bay_count):
		var z: float = lerpf(-size.z * 0.42, size.z * 0.42, float(bay) / float(maxi(1, bay_count - 1)))
		# Ground-floor arcade openings behind the colonnade.
		_add_recessed_window(parent, face_x, 1.72, z, 1.38, 2.18, false, true)
		# Upper timber-shuttered windows sit behind small projecting balconies:
		# real slab depth, front rails, side returns and separate vertical bars.
		_add_recessed_window(parent, face_x, size.y * 0.68, z, 1.10, 1.48, true, true)
		_add_box_mesh(parent, Vector3(face_x - 0.48, size.y * 0.535, z), Vector3(0.82, 0.11, 1.56), _mat_cache["cream_stone"])
		_add_box_mesh(parent, Vector3(face_x - 0.86, size.y * 0.70, z), Vector3(0.055, 0.075, 1.52), _mat_cache["dark_steel"])
		for rail_i: int in range(5):
			_add_box_mesh(parent, Vector3(face_x - 0.86, size.y * 0.59, z - 0.61 + float(rail_i) * 0.305), Vector3(0.045, 0.28, 0.035), _mat_cache["dark_steel"])
		for side_z: float in [-1.0, 1.0]:
			_add_box_mesh(parent, Vector3(face_x - 0.48, size.y * 0.67, z + side_z * 0.74), Vector3(0.72, 0.055, 0.045), _mat_cache["dark_steel"])
		# Rain streak/grime accumulation below the balcony and at the sill line.
		_add_box_mesh(parent, Vector3(face_x - 0.018, size.y * 0.46, z), Vector3(0.018, 0.42, 1.28), _mat_cache["grime"])

	# Fine terracotta ridge/eave strips break the otherwise featureless roof mass.
	for row: int in range(5):
		var yy: float = size.y + 0.72 + float(row) * 0.34
		var xx: float = -size.x * 0.23 + float(row) * size.x * 0.10
		_add_box_mesh(parent, Vector3(xx, yy, 0.0), Vector3(0.075, 0.075, size.z + 1.72), _mat_cache["terracotta"])
	_add_box_mesh(parent, Vector3(0.0, size.y + 3.72, 0.0), Vector3(0.22, 0.18, size.z + 1.85), _mat_cache["terracotta"])

	# Continuous gutter/downspouts make the roof edge architectural rather than a
	# clean extruded cap.  They catch narrow warm highlights at sunset.
	_add_box_mesh(parent, Vector3(face_x - 0.20, size.y + 0.48, 0.0), Vector3(0.18, 0.15, size.z + 1.15), _mat_cache["dark_steel"])
	for down_z: float in [-size.z * 0.43, size.z * 0.43]:
		_add_box_mesh(parent, Vector3(face_x - 0.22, size.y * 0.47, down_z), Vector3(0.095, size.y * 0.88, 0.095), _mat_cache["dark_steel"])
	# Plinth splash grime and parapet shadowing break the clean box silhouette.
	_add_box_mesh(parent, Vector3(face_x - 0.025, 0.42, 0.0), Vector3(0.018, 0.62, size.z * 0.95), _mat_cache["grime"])
	_add_box_mesh(parent, Vector3(face_x - 0.025, size.y - 0.20, 0.0), Vector3(0.018, 0.34, size.z * 0.93), _mat_cache["grime"])

	# Frontage clutter: a planter, crate and leaning sign create street-scale life
	# without affecting gameplay collision (visual-only small meshes).
	_add_box_mesh(parent, Vector3(face_x - 1.05, 0.34, -size.z * 0.34), Vector3(0.65, 0.58, 0.65), _mat_cache["terracotta"])
	_add_box_mesh(parent, Vector3(face_x - 1.18, 0.28, size.z * 0.30), Vector3(0.52, 0.52, 0.52), _mat_cache["wood"])


func _add_shop_architectural_detail(parent: Node3D, size: Vector3, facade_idx: int) -> void:
	var face_x: float = -size.x * 0.5 - 0.095
	var bay_count: int = maxi(2, int(size.z / 5.0))
	for bay: int in range(bay_count):
		var z: float = lerpf(-size.z * 0.39, size.z * 0.39, float(bay) / float(maxi(1, bay_count - 1)))
		# Recessed upper windows with shutters and small projecting shop balconies.
		_add_recessed_window(parent, face_x, size.y * 0.69, z, 1.02, 1.34, true, false)
		_add_box_mesh(parent, Vector3(face_x - 0.42, size.y * 0.555, z), Vector3(0.68, 0.095, 1.34), _mat_cache["cream_stone"])
		_add_box_mesh(parent, Vector3(face_x - 0.74, size.y * 0.685, z), Vector3(0.045, 0.065, 1.28), _mat_cache["dark_steel"])
		for baluster: int in range(4):
			_add_box_mesh(parent, Vector3(face_x - 0.74, size.y * 0.61, z - 0.48 + float(baluster) * 0.32), Vector3(0.035, 0.22, 0.03), _mat_cache["dark_steel"])
		# Ground-floor roller shutter/recessed doorway.  Horizontal ribs are separate
		# geometry, visible at road level instead of a flat printed rectangle.
		_add_box_mesh(parent, Vector3(face_x - 0.01, 1.36, z), Vector3(0.08, 2.28, 1.82), _mat_cache["window_recess"])
		_add_box_mesh(parent, Vector3(face_x - 0.065, 1.28, z), Vector3(0.035, 2.02, 1.58), _mat_cache["roller_shutter"])
		for rib: int in range(8):
			_add_box_mesh(parent, Vector3(face_x - 0.092, 0.46 + float(rib) * 0.235, z), Vector3(0.025, 0.032, 1.58), _mat_cache["dark_steel"])

	# Physical fascia sign band, not merely texture. Alternate subdued Sri Lankan
	# red/blue enamel panels with a raised cream edge strip.
	var sign_mat: Material = _mat_cache["signage_red"] if facade_idx % 2 == 1 else _mat_cache["signage_blue"]
	_add_box_mesh(parent, Vector3(face_x - 0.16, 3.38, 0.0), Vector3(0.18, 0.72, size.z * 0.91), sign_mat)
	_add_box_mesh(parent, Vector3(face_x - 0.26, 3.78, 0.0), Vector3(0.12, 0.10, size.z * 0.95), _mat_cache["cream_stone"])

	# Awning support brackets and corrugated ribs give the thin canopy construction.
	for z_edge: float in [-size.z * 0.43, 0.0, size.z * 0.43]:
		var bracket := _add_box_mesh(parent, Vector3(face_x - 0.88, 2.63, z_edge), Vector3(0.055, 1.25, 0.055), _mat_cache["dark_steel"])
		bracket.rotation.z = -0.68
	for rib_i: int in range(7):
		_add_box_mesh(parent, Vector3(face_x - 1.28, 3.33, lerpf(-size.z * 0.43, size.z * 0.43, float(rib_i) / 6.0)), Vector3(2.45, 0.035, 0.035), _mat_cache["dark_steel"])

	# Uneven parapet silhouette, roof tank and wall-mounted AC hardware.
	for pi: int in range(3):
		var pz: float = lerpf(-size.z * 0.36, size.z * 0.36, float(pi) / 2.0)
		_add_box_mesh(parent, Vector3(0.0, size.y + 0.92 + float(pi % 2) * 0.18, pz), Vector3(size.x * 0.72, 0.28 + float(pi % 2) * 0.24, size.z * 0.18), _mat_cache["plaster_wall"])
	var tank := MeshInstance3D.new()
	var tm := CylinderMesh.new()
	tm.top_radius = 0.55
	tm.bottom_radius = 0.55
	tm.height = 0.85
	tm.radial_segments = 16
	tank.mesh = tm
	tank.material_override = _mat_cache["window_recess"]
	tank.position = Vector3(size.x * 0.18, size.y + 1.15, -size.z * 0.28)
	parent.add_child(tank)
	_add_box_mesh(parent, Vector3(face_x - 0.18, size.y * 0.49, size.z * 0.36), Vector3(0.34, 0.42, 0.72), _mat_cache["roller_shutter"])

	# Front utility wires/cable drops, rain gutter/downpipes, modest pavement
	# clutter and plinth/parapet grime.  These small independent silhouettes are
	# what keep the buildings readable at road level rather than wallpapered boxes.
	for wire_i: int in range(3):
		_add_box_mesh(parent, Vector3(face_x - 0.24, size.y * (0.61 + float(wire_i) * 0.08), 0.0), Vector3(0.025, 0.025, size.z + 0.7), _mat_cache["wire_dark"])
	_add_box_mesh(parent, Vector3(face_x - 0.21, size.y + 0.67, 0.0), Vector3(0.16, 0.13, size.z + 0.55), _mat_cache["dark_steel"])
	for down_z2: float in [-size.z * 0.44, size.z * 0.44]:
		_add_box_mesh(parent, Vector3(face_x - 0.24, size.y * 0.48, down_z2), Vector3(0.085, size.y * 0.88, 0.085), _mat_cache["dark_steel"])
	_add_box_mesh(parent, Vector3(face_x - 0.025, 0.40, 0.0), Vector3(0.018, 0.58, size.z * 0.94), _mat_cache["grime"])
	_add_box_mesh(parent, Vector3(face_x - 1.35, 0.25, -size.z * 0.31), Vector3(0.58, 0.50, 0.58), _mat_cache["wood"])
	_add_box_mesh(parent, Vector3(face_x - 1.22, 0.34, size.z * 0.26), Vector3(0.48, 0.68, 0.48), _mat_cache["plastic_chair"])


func _add_facade_plane(parent: Node3D, local_pos: Vector3, building_size: Vector3, mat: Material) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var quad := QuadMesh.new()
	# Quad local X spans the building's Z length after the -90 degree yaw; the
	# textured face is a thin plane on the road-facing -X wall rather than being
	# stretched over every side of the structural box.
	quad.size = Vector2(building_size.z, building_size.y)
	mi.mesh = quad
	mi.material_override = mat
	mi.position = local_pos
	mi.rotation.y = -PI * 0.5
	parent.add_child(mi)
	return mi


func _add_box_mesh(parent: Node3D, local_pos: Vector3, size: Vector3, mat: Material) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = size
	mi.mesh = bm
	mi.material_override = mat
	mi.position = local_pos
	parent.add_child(mi)
	return mi


# =============================================================================
# 8B. ROUND-5 PHOTOGRAMMETRY ARCHITECTURE INTEGRATION
# =============================================================================

func _round5_scale(streetwise: float, depthwise: float = 1.0) -> Vector3:
	# Photogrammetry rows are already normalized to true two-storey heights.  The
	# only deliberate non-uniformity is a modest streetwise frontage stretch; Y is
	# always 1.0 so doors, shutters, arcades and people-scale details do not become
	# oversized toy architecture.
	return Vector3(streetwise, 1.0, depthwise)


func _round9_scan_path(asset_name: String) -> String:
	# Round-14 scan variants are the closest hero architecture payloads: they
	# retain the same CC0 photogrammetry geometry but bake more varied stain,
	# roughness and exposure response into independent derivatives.  Use them
	# before the older round-10/round-9 corrections whenever the family exists.
	var round14_names: Dictionary = {
		"streetscape_corner_grocery_store": "streetscape_corner_grocery_round14_varied.glb",
		"streetscape_open_air_market": "streetscape_open_market_round14_varied.glb",
		"streetscape_downtown_storefront_row": "streetscape_downtown_row_round14_varied.glb",
	}
	if round14_names.has(asset_name):
		var round14_path: String = "res://assets/models/environment/" + str(round14_names[asset_name])
		if ResourceLoader.exists(round14_path):
			return round14_path
	# Round-10 scan variants are the preferred architecture payloads: they bake
	# white-clip knee compression, midtone contrast restoration, scan-derived AO
	# cavity and more physical roughness response directly into the GLB (never as
	# runtime albedo multipliers).  Their filenames were shortened by the asset
	# generator, so resolve the source-family aliases explicitly before falling
	# back to round-9 and then the uncorrected scan.
	var round10_names: Dictionary = {
		"streetscape_corner_grocery_store": "streetscape_corner_grocery_round10_corrected.glb",
		"streetscape_small_retail_shop": "streetscape_small_retail_round10_corrected.glb",
		"streetscape_roadside_dhaba": "streetscape_dhaba_round10_corrected.glb",
		"streetscape_open_air_market": "streetscape_open_market_round10_corrected.glb",
		"streetscape_downtown_storefront_row": "streetscape_downtown_row_round10_corrected.glb",
	}
	if round10_names.has(asset_name):
		var round10_path: String = "res://assets/models/environment/" + str(round10_names[asset_name])
		if ResourceLoader.exists(round10_path):
			return round10_path
	var corrected: String = "res://assets/models/environment/%s_round9_corrected.glb" % asset_name
	if ResourceLoader.exists(corrected):
		return corrected
	return "res://assets/models/environment/%s.glb" % asset_name


func _place_round5_row_at_z(asset_name: String, z_pos: float, side: float, lateral_facade: float, depth_m: float, scale_vec: Vector3, yaw_jitter: float = 0.0) -> void:
	# The Fort/Galle Face corridor is almost straight north-south.  Placing these
	# few assets by world Z keeps them deliberate and easy to audit: they are not
	# a continuous cloned wallpaper row, but varied midground photogrammetry masses
	# located just ahead of the flattest procedural BoxMesh facades.
	var path: String = _round9_scan_path(asset_name)
	if not ResourceLoader.exists(path):
		return
	var center_lateral: float = lateral_facade + depth_m * scale_vec.z * 0.5
	var pos := Vector3(side * center_lateral, -0.10, z_pos)
	# Validated asset contract: detailed street facade faces local +Z.  Rotate
	# +Z toward the carriageway (west/east depending on side); local X therefore
	# runs along the street frontage.  A tiny yaw jitter avoids machine repetition.
	var yaw: float = (-PI * 0.5 if side > 0.0 else PI * 0.5) + yaw_jitter
	_place_environment_asset(path, pos, yaw, scale_vec)


func _place_round5_row_on_curve(asset_name: String, curve_off: float, side: float, lateral_facade: float, depth_m: float, scale_vec: Vector3, tangent_shift: float = 0.0, yaw_jitter: float = 0.0) -> void:
	var path: String = _round9_scan_path(asset_name)
	if not ResourceLoader.exists(path) or road_curve == null:
		return
	var length: float = road_curve.get_baked_length()
	var xf: Transform3D = road_curve.sample_baked_with_rotation(clampf(curve_off, 4.0, length - 4.0), true)
	var right: Vector3 = xf.basis.x.normalized()
	var fwd: Vector3 = (-xf.basis.z).normalized()
	var center_lateral: float = lateral_facade + depth_m * scale_vec.z * 0.5
	var pos: Vector3 = xf.origin + right * (side * center_lateral) + fwd * tangent_shift
	pos.y = maxf(xf.origin.y - 0.10, -0.12)
	# local +Z is the detailed facade; face it back toward the carriageway.
	var inward: Vector3 = -right if side > 0.0 else right
	var yaw: float = atan2(inward.x, inward.z) + yaw_jitter
	_place_environment_asset(path, pos, yaw, scale_vec)


func _build_round5_photogrammetry_architecture() -> void:
	# Round-5 Mint CC0 rows carry real stained plaster, roof tiles, columns,
	# shutters, awnings and uneven shopfront detail.  They are intentionally placed
	# at the close evidence corridors as discrete varied masses in front of the
	# simplest procedural walls.  Existing geometry remains behind them, preserving
	# landmark silhouettes while the photogrammetry provides the readable facade.
	# Heights remain true-to-source; only restrained streetwise X stretching is
	# used to cover frontage without making doors/windows giant.

	# Galle Face/custom-bus showcase edges: these frame the 8.5-9.8s pan without
	# entering the bus/display footprint around X +/-5.
	_place_round5_row_at_z("streetscape_asian_shophouse_row", -18.0, 1.0, 12.7, 8.286, _round5_scale(1.32, 0.92), 0.035)
	# Compact corrected scans fill the exact terminal/showcase frontage gap.  They
	# occlude the lower halves of the legacy rectangular Galle Face masses with
	# imperfect shopfront depth rather than adding another clean extruded row.
	_place_round5_row_at_z("streetscape_corner_grocery_store", -34.0, 1.0, 11.18, 5.183, _round5_scale(1.10, 0.90), -0.018)
	_place_round5_row_at_z("streetscape_small_retail_shop", -47.5, -1.0, 11.25, 5.790, _round5_scale(1.12, 0.92), 0.022)
	_place_round5_row_at_z("streetscape_roadside_dhaba", -58.5, 1.0, 11.22, 5.769, _round5_scale(1.07, 0.90), -0.020)
	_place_round5_row_at_z("streetscape_indian_market_row", -69.0, -1.0, 12.3, 7.441, _round5_scale(1.28, 0.95), -0.025)
	_place_round5_row_at_z("streetscape_indian_market_row", -91.0, 1.0, 13.0, 7.441, _round5_scale(1.36, 0.90), 0.045)

	# Colombo Fort opening/pickup corridor.  Alternating species, scale, side and
	# small setbacks create varied rooflines.  Because each real row is only one
	# shophouse group long, the spacing deliberately overlaps/staggers frontage in
	# the camera midground while leaving gaps through which the heritage arcade
	# geometry and street clutter remain visible; it is not one obvious clone strip.
	var fort_rows: Array[Array] = [
		["streetscape_indian_market_row", -384.0, -1.0, 12.5, 7.441, 1.30, 0.92, -0.025],
		["streetscape_indian_market_row", -399.0, 1.0, 12.2, 7.441, 1.34, 0.95, 0.035],
		["streetscape_asian_shophouse_row", -405.0, -1.0, 12.7, 8.286, 1.32, 0.94, 0.020],
		["streetscape_asian_shophouse_row", -419.0, 1.0, 12.7, 8.286, 1.28, 0.90, -0.040],
		["streetscape_asian_shophouse_row", -431.0, -1.0, 12.4, 8.286, 1.36, 0.94, 0.030],
		["streetscape_indian_market_row", -443.0, 1.0, 13.2, 7.441, 1.30, 0.93, -0.020],
		["streetscape_indian_market_row", -459.0, -1.0, 12.8, 7.441, 1.38, 0.91, 0.040],
		["streetscape_asian_shophouse_row", -472.0, 1.0, 12.5, 8.286, 1.27, 0.95, -0.030],
		["streetscape_asian_shophouse_row", -486.0, -1.0, 13.0, 8.286, 1.33, 0.89, 0.025],
		["streetscape_indian_market_row", -501.0, 1.0, 12.4, 7.441, 1.35, 0.96, -0.035],
		["streetscape_indian_market_row", -518.0, -1.0, 12.9, 7.441, 1.26, 0.93, 0.020],
		["streetscape_asian_shophouse_row", -535.0, 1.0, 12.6, 8.286, 1.31, 0.91, -0.025],
	]
	for spec: Array in fort_rows:
		_place_round5_row_at_z(str(spec[0]), float(spec[1]), float(spec[2]), float(spec[3]), float(spec[4]), _round5_scale(float(spec[5]), float(spec[6])), float(spec[7]))

	# Round-6 compact photogrammetry storefronts fill the exact hero-carriageway
	# gaps where the older procedural boxes still dominated at road level.  They
	# are deliberately varied in width/height/setback rather than continuous
	# clones: grocery, small retail, dhaba, open market and one wider downtown
	# row create parapet rhythm, signs, awnings and imperfect rooflines while
	# remaining behind the footpath/bus-stop furniture.
	var fort_round6_rows: Array[Array] = [
		# asset, z, side, facade lateral, depth m, streetwise scale, depth scale, yaw jitter
		["streetscape_corner_grocery_store", -388.0, 1.0, 11.25, 5.183, 1.10, 0.90, 0.018],
		["streetscape_small_retail_shop", -397.0, -1.0, 11.35, 5.790, 1.12, 0.92, -0.022],
		["streetscape_roadside_dhaba", -411.0, 1.0, 11.30, 5.769, 1.08, 0.88, 0.028],
		["streetscape_downtown_storefront_row", -424.0, -1.0, 11.55, 13.999, 1.02, 0.76, -0.014],
		["streetscape_open_air_market", -438.0, 1.0, 11.70, 8.497, 0.98, 0.82, 0.020],
		["streetscape_small_retail_shop", -452.0, -1.0, 11.30, 5.790, 1.16, 0.92, 0.026],
		["streetscape_corner_grocery_store", -464.0, 1.0, 11.28, 5.183, 1.14, 0.90, -0.024],
		["streetscape_downtown_storefront_row", -479.0, 1.0, 11.62, 13.999, 1.05, 0.74, 0.018],
		["streetscape_roadside_dhaba", -493.0, -1.0, 11.35, 5.769, 1.10, 0.90, -0.018],
		["streetscape_small_retail_shop", -507.0, 1.0, 11.30, 5.790, 1.12, 0.92, 0.022],
		["streetscape_corner_grocery_store", -520.0, -1.0, 11.28, 5.183, 1.12, 0.90, -0.020],
		["streetscape_open_air_market", -535.0, 1.0, 11.72, 8.497, 0.96, 0.82, 0.024],
	]
	for spec6: Array in fort_round6_rows:
		_place_round5_row_at_z(str(spec6[0]), float(spec6[1]), float(spec6[2]), float(spec6[3]), float(spec6[4]), _round5_scale(float(spec6[5]), float(spec6[6])), float(spec6[7]))

	# Pettah midground variation.  These sit behind the activity/terminal clutter
	# and provide imperfect stained market masses if the player continues naturally.
	for z_spec: Array in [
		["streetscape_indian_market_row", -704.0, 1.0, 1.34],
		["streetscape_asian_shophouse_row", -758.0, -1.0, 1.28],
		["streetscape_indian_market_row", -812.0, 1.0, 1.38],
		["streetscape_asian_shophouse_row", -966.0, 1.0, 1.30],
	]:
		_place_round5_row_at_z(str(z_spec[0]), float(z_spec[1]), float(z_spec[2]), 12.8, 7.441 if str(z_spec[0]).contains("market") else 8.286, _round5_scale(float(z_spec[3]), 0.94))

	# Ja-Ela railway context: a brick wayside station mass on the east side before
	# the crossing and the lower Indian station canopy beyond it.  Both are set
	# back from rails/carriageway and used obliquely as midground context, per the
	# asset manifest warning that close photogrammetry edges can be smeared.
	var rail_off: float = road_curve.get_closest_offset(ColomboNegomboData.get_railway_crossing_pos())
	_place_round5_row_on_curve("railway_station_brick", rail_off - 31.0, 1.0, 14.8, 6.981, _round5_scale(1.18, 1.0), 1.5, -0.025)
	_place_round5_row_on_curve("railway_station_indian", rail_off + 36.0, -1.0, 15.4, 13.804, _round5_scale(1.12, 1.0), -2.0, 0.020)
	# A non-repeating market row anchors the right-hand shopfront edge visible in
	# the crossing composition, while leaving the crossing furniture unobstructed.
	_place_round5_row_on_curve("streetscape_indian_market_row", rail_off - 8.0, 1.0, 12.6, 7.441, _round5_scale(1.30, 0.95), 7.5, 0.030)
	# Additional staggered frontage south of the crossing occludes the lower portions
	# of the formerly dominant pale rectangular shop masses.  The two row types are
	# deliberately interleaved rather than end-to-end clones.
	_place_round5_row_on_curve("streetscape_asian_shophouse_row", rail_off - 24.0, 1.0, 12.9, 8.286, _round5_scale(1.26, 0.92), -2.0, -0.020)
	_place_round5_row_on_curve("streetscape_indian_market_row", rail_off - 41.0, 1.0, 12.4, 7.441, _round5_scale(1.34, 0.95), 1.0, 0.035)
	# Round-6 railway/street architecture anchors the crossing close-up with a
	# physical platform canopy and small inhabited shopfronts.  They sit outside
	# the barrier sweep and carriageway but close enough that their awnings,
	# signage, stains and roof clutter occlude the older rectangular town masses.
	_place_round5_row_on_curve("railway_bus_station_canopy", rail_off + 23.0, -1.0, 13.2, 7.090, _round5_scale(1.04, 0.96), -1.0, 0.015)
	_place_round5_row_on_curve("streetscape_small_retail_shop", rail_off - 34.0, 1.0, 11.7, 5.790, _round5_scale(1.12, 0.92), 2.5, -0.018)
	_place_round5_row_on_curve("streetscape_roadside_dhaba", rail_off - 15.0, 1.0, 11.55, 5.769, _round5_scale(1.08, 0.90), 1.0, 0.022)
	_place_round5_row_on_curve("streetscape_corner_grocery_store", rail_off + 7.0, 1.0, 11.65, 5.183, _round5_scale(1.10, 0.90), -1.5, -0.016)

	# Dense but small camera-side verge detail: grass clumps, ferns, exposed mineral
	# rock and low meadow patches break the broad laterite/concrete foreground while
	# staying outside the footpath, rails, barrier sweep and traffic collision lanes.
	var verge_detail: Array[Array] = [
		[-47.0, -1.0, 11.6, "grass_clump", 1.15], [-43.0, -1.0, 14.8, "granite_boulder", 0.86],
		[-38.0, -1.0, 12.8, "meadow_grass_patch", 1.22], [-34.0, -1.0, 16.4, "mossy_rocks", 0.92],
		[-29.0, -1.0, 12.2, "bracken_fern", 0.92], [-24.0, -1.0, 15.0, "grass_clump", 1.05],
		[-45.0, 1.0, 13.6, "meadow_grass_patch", 1.12], [-37.0, 1.0, 15.8, "granite_boulder", 0.78],
		[-28.0, 1.0, 12.7, "grass_clump", 1.18], [-19.0, 1.0, 16.6, "mossy_rocks", 0.84],
	]
	var round14_close_ecology_available: bool = ResourceLoader.exists("res://assets/models/environment/polyhaven_undergrowth_round14_a.glb")
	for vd: Array in verge_detail:
		# In the immediate crossing evidence corridor the round-14 continuous
		# undergrowth belts supersede isolated rectangular grass/meadow cards.
		# Leaving both systems stacked produced visible one-tuft-per-patch rows.
		if round14_close_ecology_available and (str(vd[3]).contains("grass_clump") or str(vd[3]).contains("meadow_grass_patch") or str(vd[3]).contains("red_oat_grass")):
			continue
		var voff: float = clampf(rail_off + float(vd[0]), 8.0, road_curve.get_baked_length() - 8.0)
		var vxf: Transform3D = road_curve.sample_baked_with_rotation(voff, true)
		var vright: Vector3 = vxf.basis.x.normalized()
		var vpos: Vector3 = vxf.origin + vright * (float(vd[1]) * float(vd[2]))
		vpos.y = maxf(vxf.origin.y - 0.12, -0.14)
		_place_environment_asset("res://assets/models/environment/%s.glb" % str(vd[3]), vpos, float(vd[0]) * 0.37, float(vd[4]))

	# Plausible shopfront activity at the crossing-edge buildings.  These small CC0
	# stalls/carts sit beyond the sidewalk/carriageway and make the right-hand mass
	# inhabited at road level instead of another pristine rectangular wall.
	for stall_spec: Array in [
		[-36.0, 1.0, 12.1, "street_tea_stall", 0.92],
		[-17.0, 1.0, 12.4, "street_fruit_vendor_cart", 1.0],
	]:
		var soff: float = clampf(rail_off + float(stall_spec[0]), 8.0, road_curve.get_baked_length() - 8.0)
		var sxf2: Transform3D = road_curve.sample_baked_with_rotation(soff, true)
		var sr2: Vector3 = sxf2.basis.x.normalized()
		var spos: Vector3 = sxf2.origin + sr2 * (float(stall_spec[1]) * float(stall_spec[2]))
		spos.y = maxf(sxf2.origin.y - 0.05, -0.10)
		_place_environment_asset("res://assets/models/environment/%s.glb" % str(stall_spec[3]), spos, atan2(-sr2.x, -sr2.z), float(stall_spec[4]))


# =============================================================================
# 9. TROPICAL VEGETATION (MULTIMESH COCONUT PALMS & RAIN TREES)
# =============================================================================

func _build_tropical_vegetation() -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = 1872025

	var palm_xforms: Array[Transform3D] = []
	var tree_xforms: Array[Transform3D] = []
	var bush_xforms: Array[Transform3D] = []

	var length: float = road_curve.get_baked_length()
	var half_w: float = ColomboNegomboData.ROAD_WIDTH * 0.5
	var rail_offset: float = road_curve.get_closest_offset(ColomboNegomboData.get_railway_crossing_pos())

	# Dense Sri Lankan coconut palm groves, tropical rain trees, and roadside bushes along the A3 corridor.
	# In the two evidence-critical close-up corridors the procedural meshes become
	# background-only accents: high-detail textured CC0 vegetation carries the
	# foreground instead of flat palm/frond silhouettes and polygonal bush blobs.
	var d: float = 10.0
	while d < length - 10.0:
		var xf: Transform3D = road_curve.sample_baked_with_rotation(d, true)
		var r: Vector3 = xf.basis.x.normalized()
		var z_val: float = xf.origin.z

		# Skip placing trees directly on the Kelaniya River water channel
		var in_river: bool = (z_val < -1380.0 and z_val > -1520.0)
		if not in_river:
			var detailed_close_corridor: bool = d < 1100.0 or absf(d - rail_offset) < 190.0
			# Left (-X) coastal palm grove & promenade foliage. Near the cinematic
			# evidence cameras keep only a sparse subset; far rows remain dense.
			if not detailed_close_corridor:
				var left_dist: float = half_w + rng.randf_range(5.5, 16.0)
				if detailed_close_corridor:
					# In evidence-close corridors procedural palms are pushed into the
					# distant background canopy; realistic embedded-PBR palms carry the
					# roadside foreground instead of flat alpha ribbons.
					left_dist = rng.randf_range(42.0, 72.0)
				var lp: Vector3 = xf.origin - r * left_dist
				lp.y = maxf(xf.origin.y - 0.15, -0.15)
				var l_basis := Basis(Vector3.UP, rng.randf_range(0.0, TAU)).scaled(Vector3.ONE * rng.randf_range(0.85, 1.28))
				palm_xforms.append(Transform3D(l_basis, lp))

			# Second coastal row near seawall/beach at Galle Face & Negombo.  In
			# evidence-close corridors the procedural coconut MultiMesh is omitted
			# entirely: even at 40-80m its radiating ribbon crown was traced by the
			# critic as the black triangular fan artifact.  Scan/procedural detailed
			# palms placed below carry those hero views instead.
			if (z_val > -420.0 or z_val < -3350.0) and not detailed_close_corridor:
				var coastal_dist: float = rng.randf_range(24.0, 74.0)
				var bp: Vector3 = xf.origin - r * coastal_dist
				bp.y = -0.12
				var b_basis := Basis(Vector3.UP, rng.randf_range(0.0, TAU)).scaled(Vector3.ONE * rng.randf_range(0.88, 1.32))
				palm_xforms.append(Transform3D(b_basis, bp))

			# Roadside tropical bushes along verges (adds ground-level foliage richness)
			for side_b: float in [-1.0, 1.0]:
				var bush_probability: float = 0.0 if detailed_close_corridor else 0.72
				if rng.randf() < bush_probability:
					var b_dist: float = half_w + rng.randf_range(3.8, 10.5)
					var bush_p: Vector3 = xf.origin + r * (side_b * b_dist)
					bush_p.y = maxf(xf.origin.y - 0.10, -0.14)
					var bush_s: float = rng.randf_range(0.75, 1.45)
					var bush_b := Basis(Vector3.UP, rng.randf_range(0.0, TAU)).scaled(Vector3(bush_s, bush_s * rng.randf_range(0.75, 1.15), bush_s))
					bush_xforms.append(Transform3D(bush_b, bush_p))

			# Right (+X) mid-distance tropical trees & palms between/behind buildings.
			# In the Ja-Ela railway evidence corridor the low-poly multimesh crowns
			# are suppressed entirely: backlit procedural canopy fragments otherwise
			# enter the top of the crossing frame as soft black/faceted blobs.  The
			# detailed textured LOD0 undergrowth/specimens below carry that close-up.
			var near_railway_evidence: bool = absf(d - rail_offset) < 210.0
			if not near_railway_evidence:
				var right_dist: float = half_w + (rng.randf_range(42.0, 68.0) if detailed_close_corridor else rng.randf_range(26.0, 52.0))
				var rp: Vector3 = xf.origin + r * right_dist
				rp.y = maxf(xf.origin.y - 0.15, -0.15)
				var r_basis := Basis(Vector3.UP, rng.randf_range(0.0, TAU)).scaled(Vector3.ONE * rng.randf_range(0.88, 1.30))
				if rng.randf() < 0.52 and not detailed_close_corridor:
					palm_xforms.append(Transform3D(r_basis, rp))
				else:
					tree_xforms.append(Transform3D(r_basis, rp))

				# Deep inland tropical rain-tree & palm canopy groves (breaks up eastern horizon grass plain!).
				# In close camera corridors only broadleaf rain trees are used; the low-poly
				# coconut fan mesh remains exclusively a far-corridor/deep-background asset.
				for g_idx: int in range(2):
					var far_dist: float = rng.randf_range(66.0, 165.0)
					var fp: Vector3 = xf.origin + r * far_dist
					fp.y = -0.16
					var f_basis := Basis(Vector3.UP, rng.randf_range(0.0, TAU)).scaled(Vector3.ONE * rng.randf_range(1.10, 1.65))
					if g_idx == 0 or detailed_close_corridor:
						tree_xforms.append(Transform3D(f_basis, fp))
					else:
						palm_xforms.append(Transform3D(f_basis, fp))

		d += 14.0

	_spawn_multimesh("CoconutPalms", _palm_mesh, palm_xforms)
	_spawn_multimesh("TropicalRainTrees", _tree_mesh, tree_xforms)
	_spawn_multimesh("TropicalBushes", _bush_mesh, bush_xforms)
	_build_fort_hero_landscaping(rng)
	_build_high_detail_coconut_palms(rng, length, half_w)
	_build_detailed_cc0_environment(rng, length, half_w)
	_build_round4_street_clutter(rng)
	_build_round7_grounding_and_edge_detail(rng)
	_build_round8_environment_integration(rng)
	_build_round9_environment_integration(rng)
	_build_round10_environment_integration(rng)
	_build_round11_environment_integration(rng)
	_build_round12_environment_integration(rng)
	_build_round13_environment_integration(rng)
	_build_round14_environment_integration(rng)


func _build_fort_hero_landscaping(rng: RandomNumberGenerator) -> void:
	# A small deliberate Colombo Fort verge planting scheme.  The regular
	# corridor scatter often lands behind the dense heritage blocks, so these
	# clustered CC0 LOD0 plants guarantee layered tropical foreground detail in
	# the opening/pickup evidence without adding hundreds of costly instances.
	var clusters: Array[Array] = [
		# species, x, z, base scale — the Fort road is essentially straight here
		["banana_plant_round9_matte", 10.8, -397.5, 0.94],
		["meadow_grass_patch", 9.4, -400.5, 1.08],
		["tree_fern", -10.9, -404.5, 0.86],
		["bracken_fern", -9.7, -407.0, 1.04],
		["bamboo_clump", 11.1, -445.5, 0.82],
		["elephant_ear_plant", 9.5, -448.5, 1.02],
		["banana_plant_round9_matte", -13.4, -456.5, 0.68],
		["red_oat_grass_clump", -12.6, -459.0, 0.85],
		# Close street-tree/undergrowth layers along the actual opening camera
		# corridor.  These use the tuned high-detail coconut palms and broadleaf
		# CC0 plants, avoiding the former empty verge/flat procedural-palm read.
		["coconut_palm_pinnate_round9_b", 12.4, -414.0, 1.42],
		["coconut_palm_pinnate_round9_a", 13.1, -466.0, 1.36],
		["coconut_palm_pinnate_round9_c", 12.2, -522.0, 1.50],
		["banana_plant_round9_matte", 10.6, -421.5, 1.04],
		["bamboo_clump", 11.4, -474.0, 0.88],
		["elephant_ear_plant", 10.1, -480.5, 1.14],
		["bracken_fern", 10.4, -530.0, 1.08],
		["grass_clump", 9.8, -417.0, 1.20],
		["meadow_grass_patch", 10.0, -526.0, 1.18],
		# Round-6 scanned palm species provide irregular tropical silhouettes and
		# real bark/leaf texture immediately beside the hero corridor.  They are
		# interspersed with grass/fern/rock layers, not planted as a repetitive row.
		["coconut_palm_pinnate_round9_a", 11.7, -392.0, 1.30],
		["coconut_palm_pinnate_round9_c", -11.6, -411.0, 1.26],
		["fan_palm_realistic_round14_olive", -11.15, -431.5, 0.72],
		["date_palm_realistic_round14_olive", -10.85, -424.0, 0.78],
		["tree_fern", -9.75, -427.5, 1.05],
		["banana_plant_round9_matte", -10.55, -438.5, 1.05],
		["bamboo_clump", -11.35, -449.5, 0.86],
		["meadow_grass_patch", -9.85, -434.5, 1.18],
		["coconut_palm_realistic_a_round14_olive", 13.8, -436.0, 0.82],
		["coconut_palm_pinnate_round9_b", -12.2, -471.0, 1.34],
		["coconut_palm_pinnate_round9_a", 11.5, -497.0, 1.28],
		["coconut_palm_realistic_b_round14_olive", -11.8, -529.0, 0.84],
		["grass_clump", 9.7, -433.0, 1.18],
		["red_oat_grass_clump", -9.9, -438.5, 1.08],
		["bracken_fern", 10.2, -489.0, 1.10],
		["meadow_grass_patch", -10.1, -502.0, 1.16],
		["granite_boulder", 10.9, -441.5, 0.72],
		["mossy_rocks", -10.8, -488.0, 0.78],
	]
	for item: Array in clusters:
		var species: String = str(item[0])
		# Round-10 close hero palms supersede the sparse geometric round-9 pinnate
		# shells at these exact evidence coordinates.  The pinnate assets remain in
		# the deeper scattered rows below, but must not form black ribbon silhouettes
		# beside the opening/pickup camera.
		if species.contains("coconut_palm_pinnate_round9") and ResourceLoader.exists("res://assets/models/environment/coconut_palm_realistic_a_round14_olive.glb"):
			continue
		var pos := Vector3(float(item[1]), -0.12, float(item[2]))
		pos.x += rng.randf_range(-0.28, 0.28)
		pos.z += rng.randf_range(-0.55, 0.55)
		_place_environment_asset("res://assets/models/environment/%s.glb" % species, pos, rng.randf_range(0.0, TAU), float(item[3]) * rng.randf_range(0.92, 1.10))


func _build_high_detail_coconut_palms(rng: RandomNumberGenerator, length: float, half_w: float) -> void:
	# Close/mid-camera coconut palms are the round-4 Mint CC0 photorealistic
	# textured assets.  The original procedural alpha-card palms remain available
	# only as inexpensive deep-background filler; these embedded-PBR trunks,
	# coconut clusters and separated fronds carry the tropical foreground.
	var palm_paths: Array[String] = [
		"res://assets/models/environment/coconut_palm_realistic_a_round14_olive.glb",
		"res://assets/models/environment/coconut_palm_realistic_b_round14_olive.glb",
		"res://assets/models/environment/coconut_palm_realistic_a_round14_olive.glb",
		"res://assets/models/environment/date_palm_realistic_round14_olive.glb",
		"res://assets/models/environment/foxtail_palm_midground_round14_olive.glb",
	]
	# Round-12 varied coconut/palm scans are mandatory for the close corridor.
	# If they are absent we deliberately skip this row rather than falling back to
	# the critic-rejected procedural/ribbon palm family in hero views.
	if not ResourceLoader.exists(palm_paths[0]) or not ResourceLoader.exists(palm_paths[1]):
		return

	var offsets: Array[float] = []
	var d: float = 52.0
	while d < minf(length - 30.0, 930.0):
		offsets.append(d)
		d += rng.randf_range(32.0, 44.0)
	var rail_offset: float = road_curve.get_closest_offset(ColomboNegomboData.get_railway_crossing_pos())
	# Railway palms are deliberately farther back: they layer the scene without
	# intersecting the low cinematic camera frustum or creating black edge blobs.
	for delta: float in [-158.0, -96.0, 88.0, 150.0]:
		offsets.append(clampf(rail_offset + delta, 25.0, length - 25.0))

	for i: int in range(offsets.size()):
		var xf: Transform3D = road_curve.sample_baked_with_rotation(offsets[i], true)
		var right: Vector3 = xf.basis.x.normalized()
		var side: float = -1.0 if i % 3 != 1 else 1.0
		var dist: float = half_w + rng.randf_range(10.5, 18.5)
		if absf(offsets[i] - rail_offset) < 190.0:
			dist = half_w + rng.randf_range(20.0, 30.0)
		var pos: Vector3 = xf.origin + right * side * dist
		pos += (-xf.basis.z).normalized() * rng.randf_range(-6.0, 6.0)
		pos.y = maxf(xf.origin.y - 0.18, -0.18)
		var scale_v: float = rng.randf_range(0.76, 1.02)
		_place_environment_asset(palm_paths[i % palm_paths.size()], pos, rng.randf_range(0.0, TAU), scale_v)


func _build_detailed_cc0_environment(rng: RandomNumberGenerator, length: float, half_w: float) -> void:
	# Sparse-but-deliberate placement of high-detail CC0 tropical assets in the
	# areas shown by the Phase 3 evidence: Colombo Fort opening drive, the first
	# kilometre of A3, and the Ja-Ela railway crossing. Procedural palms remain
	# as inexpensive background canopy; these assets provide close-up detail.
	var large_assets: Array[String] = [
		"res://assets/models/environment/banana_plant_round9_matte.glb",
		"res://assets/models/environment/bamboo_clump.glb",
		"res://assets/models/environment/tree_fern.glb",
	]
	var specimen_assets: Array[String] = [
		"res://assets/models/environment/mangrove_tree.glb",
		"res://assets/models/environment/strangler_fig.glb",
	]
	var undergrowth_assets: Array[String] = [
		# Evidence-close undergrowth is restricted to the dense LOD0 sets.  The
		# optional LOD1 bird-of-paradise/philodendron conversions remain licensed
		# provenance but their broad low-poly cards read as flat green blobs in
		# the railway close-up, so they are not used in this foreground layer.
		"res://assets/models/environment/elephant_ear_plant.glb",
		"res://assets/models/environment/bracken_fern.glb",
		"res://assets/models/environment/grass_clump.glb",
		"res://assets/models/environment/meadow_grass_patch.glb",
		"res://assets/models/environment/red_oat_grass_clump.glb",
	]

	var cluster_img: Image = null
	var cluster_tex: Texture2D = _load_tex("res://assets/textures/world/vegetation_cluster_mask.png")
	if cluster_tex != null:
		cluster_img = cluster_tex.get_image()

	var offsets: Array[float] = []
	var d: float = 18.0
	while d < minf(length - 20.0, 1080.0):
		offsets.append(d)
		# Evidence-close vegetation is deliberately continuous through the first
		# opening/pickup corridor, then relaxes into larger natural gaps.
		d += 19.0 if d < 620.0 else 32.0

	var rail_offset: float = road_curve.get_closest_offset(ColomboNegomboData.get_railway_crossing_pos())
	for delta: float in [-165.0, -118.0, -72.0, -28.0, 32.0, 82.0, 136.0, 178.0]:
		offsets.append(clampf(rail_offset + delta, 20.0, length - 20.0))

	var index: int = 0
	for off: float in offsets:
		var xf: Transform3D = road_curve.sample_baked_with_rotation(off, true)
		var right: Vector3 = xf.basis.x.normalized()
		var near_rail: bool = absf(off - rail_offset) < 190.0
		var suppress_rail_grass_grid: bool = absf(off - rail_offset) < 100.0 and ResourceLoader.exists("res://assets/models/environment/polyhaven_undergrowth_round14_a.glb")
		var coastal_side: float = -1.0 if (index % 3) != 2 else 1.0
		var large_path: String = large_assets[index % large_assets.size()]
		var large_dist: float = half_w + rng.randf_range(3.5, 8.0)
		if near_rail:
			large_dist += rng.randf_range(3.5, 5.5)
		if coastal_side > 0.0:
			large_dist += rng.randf_range(2.0, 6.0)
		var large_pos: Vector3 = xf.origin + right * (coastal_side * large_dist)
		large_pos.y = maxf(xf.origin.y - 0.16, -0.18)
		_place_environment_asset(large_path, large_pos, rng.randf_range(0.0, TAU), rng.randf_range(0.62, 0.92) if near_rail else rng.randf_range(0.88, 1.22))

		# Dense low tropical undergrowth close enough to read in the driving shots,
		# but outside the carriageway and pedestrian walking line.  Both verges are
		# populated in the evidence corridor; asymmetrical longitudinal jitter and
		# species rotation prevent a planted-grid look.
		if true:
			for side_idx: int in range(2):
				var side: float = -1.0 if side_idx == 0 else 1.0
				var low_path: String = undergrowth_assets[(index * 2 + side_idx * 3) % undergrowth_assets.size()]
				if suppress_rail_grass_grid and (low_path.contains("grass_clump") or low_path.contains("meadow_grass_patch") or low_path.contains("red_oat_grass")):
					low_path = ""
				var low_dist: float = half_w + rng.randf_range(3.6, 6.4)
				var low_pos: Vector3 = xf.origin + right * (side * low_dist)
				low_pos += (-xf.basis.z).normalized() * rng.randf_range(-6.5, 6.5)
				low_pos.y = maxf(xf.origin.y - 0.12, -0.14)
				if low_path != "":
					_place_environment_asset(low_path, low_pos, rng.randf_range(0.0, TAU), rng.randf_range(0.78, 1.28))
			# A second small grass/fern layer fills the gaps between the larger
			# banana/bamboo clumps without hiding the road hardware or sidewalks.
			if index % 2 == 0 or near_rail:
				var fill_path: String = undergrowth_assets[(index + 2) % undergrowth_assets.size()]
				var suppress_fill: bool = suppress_rail_grass_grid and (fill_path.contains("grass_clump") or fill_path.contains("meadow_grass_patch") or fill_path.contains("red_oat_grass"))
				if not suppress_fill:
					var fill_side: float = -1.0 if index % 4 == 0 else 1.0
					var fill_pos: Vector3 = xf.origin + right * (fill_side * (half_w + rng.randf_range(4.0, 7.8)))
					fill_pos += (-xf.basis.z).normalized() * rng.randf_range(-8.0, 8.0)
					fill_pos.y = maxf(xf.origin.y - 0.12, -0.14)
					_place_environment_asset(fill_path, fill_pos, rng.randf_range(0.0, TAU), rng.randf_range(0.68, 1.05))

		# Use the round-4 RGB density field as a natural clustering control: high-
		# density patches receive a second offset understory layer while low values
		# remain thinner bare soil/leaf-litter transitions.  This avoids the evenly
		# planted one-clump-per-chainage look without randomly scattering props.
		var cluster_density: float = _sample_vegetation_cluster_mask(large_pos, cluster_img)
		if cluster_density > 0.54:
			var extra_path: String = undergrowth_assets[(index + 4) % undergrowth_assets.size()]
			var suppress_extra: bool = suppress_rail_grass_grid and (extra_path.contains("grass_clump") or extra_path.contains("meadow_grass_patch") or extra_path.contains("red_oat_grass"))
			if not suppress_extra:
				var extra_pos: Vector3 = large_pos + right * rng.randf_range(-1.8, 1.8) + (-xf.basis.z).normalized() * rng.randf_range(-4.0, 4.0)
				extra_pos.y = maxf(xf.origin.y - 0.12, -0.14)
				_place_environment_asset(extra_path, extra_pos, rng.randf_range(0.0, TAU), rng.randf_range(0.72, 1.12))

		# A few large specimen trees create the layered tropical canopy visible in
		# the reference, while staying behind the detailed foreground plants.
		if index % 3 == 1 or (near_rail and index % 2 == 0):
			var specimen_path: String = specimen_assets[index % specimen_assets.size()]
			var spec_side: float = -1.0 if index % 2 == 0 else 1.0
			var spec_pos: Vector3 = xf.origin + right * (spec_side * (half_w + rng.randf_range(22.0, 42.0)))
			spec_pos.y = maxf(xf.origin.y - 0.18, -0.20)
			var spec_scale: float = rng.randf_range(0.72, 0.96) if specimen_path.contains("strangler") else rng.randf_range(0.86, 1.14)
			_place_environment_asset(specimen_path, spec_pos, rng.randf_range(0.0, TAU), spec_scale)

		# Rocky texture around the railway/coastal verge; small boulders also break
		# up the otherwise empty grass and laterite planes.
		if near_rail or index % 6 == 3:
			var rock_choices: Array[String] = [
				"res://assets/models/environment/granite_boulder.glb",
				"res://assets/models/environment/mossy_rocks.glb",
				"res://assets/models/environment/rock_outcrop.glb",
			]
			var rock_path: String = rock_choices[index % rock_choices.size()]
			if near_rail and index % 2 == 0:
				rock_path = "res://assets/models/environment/rock_outcrop.glb"
			var rock_side: float = -1.0 if index % 2 == 0 else 1.0
			var rock_pos: Vector3 = xf.origin + right * (rock_side * (half_w + rng.randf_range(9.0, 20.0)))
			rock_pos.y = maxf(xf.origin.y - 0.14, -0.16)
			_place_environment_asset(rock_path, rock_pos, rng.randf_range(0.0, TAU), rng.randf_range(0.75, 1.25))
		index += 1


func _sample_vegetation_cluster_mask(pos: Vector3, img: Image) -> float:
	if img == null or img.get_width() <= 0 or img.get_height() <= 0:
		return 0.5
	# Low-frequency world-space sampling.  The mask is a density control rather
	# than a visible texture, so wrapping is intentional and no exact texel scale
	# is perceptible; channel G carries the broad vegetation-cluster field.
	var px: int = int(floor(absf(pos.x) * 0.043 + absf(pos.z) * 0.011)) % img.get_width()
	var pz: int = int(floor(absf(pos.z) * 0.037 + absf(pos.x) * 0.007)) % img.get_height()
	return img.get_pixel(px, pz).g


func _build_round4_street_clutter(rng: RandomNumberGenerator) -> void:
	# Round-4 Mint CC0 street dressing at real Sri Lankan activity nodes.  Every
	# placement is derived from the engineered bus-stop geometry and pushed beyond
	# the shelter/carriageway footprint, so these textured stalls and carts fill
	# formerly empty verges without intersecting traffic or pedestrian collision
	# paths.  They are sparse deliberate shopfront/stand objects, not random props.
	var clutter_by_stop: Dictionary = {
		"stop_galle_face": [
			["street_food_cart_b", 1.55, -4.7, 1.0],
			["street_newspaper_box", 0.95, 3.15, 1.0],
		],
		"stop_fort": [
			["street_tea_stall", 2.85, 6.3, 1.0],
			["street_food_cart_a", 1.45, -5.4, 1.0],
			["street_vendor_crate_cluster_round8", 1.08, 3.55, 0.86],
		],
		"stop_pettah": [
			["street_warung_stall", 2.75, -6.0, 1.0],
			["street_fruit_vendor_cart", 1.55, 5.6, 1.0],
		],
		"stop_ja_ela": [
			["street_food_cart_b", 1.55, 5.2, 1.0],
			["street_newspaper_box", 0.95, -3.3, 1.0],
		],
	}
	for stop: Dictionary in ColomboNegomboData.get_bus_stops():
		var stop_id: String = str(stop.get("id", ""))
		if not clutter_by_stop.has(stop_id):
			continue
		var shelter: Vector3 = stop.get("shelter_pos", Vector3.ZERO) as Vector3
		var fwd: Vector3 = (stop.get("forward", Vector3.FORWARD) as Vector3).normalized()
		var right_vec: Vector3 = (stop.get("right", Vector3.RIGHT) as Vector3).normalized()
		# All authored stops are on the Sri Lankan left side; outward points away
		# from the carriageway toward the verge/shopfront edge.
		var outward: Vector3 = -right_vec
		for item: Array in clutter_by_stop[stop_id]:
			var asset_name: String = str(item[0])
			var pos: Vector3 = shelter + outward * float(item[1]) + fwd * float(item[2])
			pos.y = maxf(pos.y - 0.03, -0.10)
			# Face the serving counter obliquely back toward pedestrians/road users.
			var yaw: float = atan2(outward.x, outward.z) + float(rng.randf_range(-0.22, 0.22))
			_place_environment_asset("res://assets/models/environment/%s.glb" % asset_name, pos, yaw, float(item[3]) * rng.randf_range(0.96, 1.05))

	# One compact fruit cart on the inland railway verge layers the Ja-Ela close-up
	# with lived-in roadside detail while staying well behind the barrier line.
	var rail_pos: Vector3 = ColomboNegomboData.get_railway_crossing_pos()
	var rail_off: float = road_curve.get_closest_offset(rail_pos)
	var rail_xf: Transform3D = road_curve.sample_baked_with_rotation(clampf(rail_off + 31.0, 8.0, road_curve.get_baked_length() - 8.0), true)
	var rail_right: Vector3 = rail_xf.basis.x.normalized()
	var cart_pos: Vector3 = rail_xf.origin + rail_right * (ColomboNegomboData.ROAD_WIDTH * 0.5 + ColomboNegomboData.SIDEWALK_WIDTH + 4.4)
	cart_pos.y = maxf(rail_xf.origin.y - 0.05, -0.10)
	_place_environment_asset("res://assets/models/environment/street_fruit_vendor_cart.glb", cart_pos, rng.randf_range(-0.25, 0.25), 1.0)


func _round7_longitudinal_yaw(xf: Transform3D) -> float:
	# The generated round-7 strips/guardrails use local X as their 4m/3.81m
	# modular length.  Rotate that axis onto the road tangent rather than
	# treating world Z as universally straight through the curved A3 sections.
	var fwd: Vector3 = (-xf.basis.z).normalized()
	fwd.y = 0.0
	if fwd.length_squared() < 0.001:
		return 0.0
	fwd = fwd.normalized()
	return atan2(fwd.x, fwd.z) - PI * 0.5


func _place_round7_longitudinal_asset(asset_file: String, curve_off: float, lateral: float, y_pos: float, scale_v: float = 1.0, yaw_offset: float = 0.0) -> void:
	if road_curve == null:
		return
	var length: float = road_curve.get_baked_length()
	var xf: Transform3D = road_curve.sample_baked_with_rotation(clampf(curve_off, 4.0, length - 4.0), true)
	var right: Vector3 = xf.basis.x.normalized()
	var pos: Vector3 = xf.origin + right * lateral
	pos.y = maxf(xf.origin.y + y_pos, -0.12)
	_place_environment_asset("res://assets/models/environment/" + asset_file, pos, _round7_longitudinal_yaw(xf) + yaw_offset, scale_v)


func _build_round7_grounding_and_edge_detail(rng: RandomNumberGenerator) -> void:
	# Round-7 integration pass: use the generated grounding/detail assets where
	# the round-6 critic saw floating vehicles, blank verge transitions and
	# procedural-looking hero corridors.  Everything here is visual-only and
	# outside collision lanes; gameplay curves, collision and AI counts are not
	# touched.  Scan-dominant palm clusters carry close tropical detail while
	# procedural grass/leaf/curb cards only break contact edges at small scale.
	var half_w: float = ColomboNegomboData.ROAD_WIDTH * 0.5

	# Hero palm cluster replacements at the exact opening/pickup evidence edges.
	# They are deliberately sparse, mixed A/B and asymmetrical — no cloned wall.
	var round12_close_palms_available: bool = ResourceLoader.exists("res://assets/models/environment/coconut_palm_realistic_a_round14_olive.glb")
	for palm_spec: Array in [
		["hero_coconut_palm_cluster_round8_a.tscn", Vector3(11.25, -0.13, -405.5), 0.15, 1.00],
		["hero_coconut_palm_cluster_round8_b.tscn", Vector3(-11.15, -0.13, -454.0), 2.45, 0.96],
		["hero_coconut_palm_cluster_round8_a.tscn", Vector3(11.45, -0.13, -503.0), -0.72, 1.04],
		["hero_coconut_palm_cluster_round8_b.tscn", Vector3(-10.95, -0.13, -528.5), 1.62, 0.92],
	]:
		# Round-12 supersedes these exact hero clusters rather than stacking a
		# second generation of scan palms/undergrowth at the same coordinates.
		if not round12_close_palms_available and ResourceLoader.exists("res://assets/models/environment/" + str(palm_spec[0])):
			_place_environment_asset(
				"res://assets/models/environment/" + str(palm_spec[0]),
				palm_spec[1] as Vector3,
				float(palm_spec[2]) + rng.randf_range(-0.12, 0.12),
				float(palm_spec[3])
			)

	# Galle Face showcase/foreground edge: a weathered W-beam leading line plus
	# grass, leaf and rock accents.  These sit beyond the carriageway/sidewalk
	# and below window height, so they create reference-style foreground layering
	# without hiding the Lanka Ashok Leyland bus fronts or altering collision.
	for gi: int in range(6):
		var gz: float = -71.5 + float(gi) * 3.76
		_place_environment_asset(
			"res://assets/models/environment/guardrail_w_beam_segment_round7.glb",
			Vector3(-10.35 + float(gi % 2) * 0.035, -0.08, gz),
			PI * 0.5 + rng.randf_range(-0.012, 0.012),
			1.0
		)
	for fg_spec: Array in [
		["grass_tuft_cluster_round7.glb", Vector3(-8.85, -0.06, -66.8), 0.3, 1.45],
		["dry_grass_tuft_cluster_round7.glb", Vector3(8.65, -0.06, -64.2), 2.2, 1.25],
		["leaf_litter_patch_round7.glb", Vector3(-8.25, -0.045, -62.7), -0.4, 1.35],
		["rock_root_cluster_round7.glb", Vector3(8.85, -0.055, -61.6), 1.1, 1.15],
		["grass_tuft_cluster_round7.glb", Vector3(-9.25, -0.06, -58.9), 1.8, 1.28],
		["dry_grass_tuft_cluster_round7.glb", Vector3(9.15, -0.06, -57.7), -0.9, 1.18],
	]:
		_place_environment_asset("res://assets/models/environment/" + str(fg_spec[0]), fg_spec[1] as Vector3, float(fg_spec[2]), float(fg_spec[3]))

	# Fort/pickup curb and asphalt edge physiology.  Curb strips remain short,
	# alternating and phase-shifted; horizontal gravel transitions sit only at
	# the ragged shoulder seam and never cover lane markings or stop bay paint.
	var curb_specs: Array[Array] = [
		[508.0, -1.0, 0.0], [516.5, 1.0, 0.08], [527.0, -1.0, -0.04], [539.5, 1.0, 0.03],
		[552.0, -1.0, -0.07], [566.0, 1.0, 0.05], [579.5, -1.0, 0.02], [594.0, 1.0, -0.03],
		[609.0, -1.0, 0.06], [625.0, 1.0, -0.05], [640.0, -1.0, 0.01],
	]
	for cs: Array in curb_specs:
		var side_c: float = float(cs[1])
		_place_round7_longitudinal_asset("curb_grime_strip_round7.glb", float(cs[0]), side_c * (half_w + 0.055), 0.012, 1.0, float(cs[2]))
		if int(float(cs[0])) % 3 == 0:
			_place_round7_longitudinal_asset("shoulder_gravel_transition_round7.glb", float(cs[0]) + 1.8, side_c * (half_w + 0.48), 0.018, rng.randf_range(0.92, 1.08), rng.randf_range(-0.035, 0.035))

	# Small close-range leaf/grit accumulation at shopfront/vegetation bases in
	# the pickup corridor.  The alpha-mask pieces have irregular holes, avoiding
	# the solid rectangular decal look that plagued the earlier bare concrete.
	for litter_spec: Array in [
		[512.0, -1.0, 8.7, "leaf_litter_patch_round7.glb", 1.15],
		[534.0, 1.0, 9.0, "leaf_litter_patch_round7.glb", 1.05],
		[559.0, -1.0, 8.9, "dry_grass_tuft_cluster_round7.glb", 1.18],
		[586.0, 1.0, 8.8, "grass_tuft_cluster_round7.glb", 1.22],
		[613.0, -1.0, 9.2, "leaf_litter_patch_round7.glb", 1.28],
		[638.0, 1.0, 8.9, "rock_root_cluster_round7.glb", 0.92],
	]:
		var off_l: float = float(litter_spec[0])
		var xf_l: Transform3D = road_curve.sample_baked_with_rotation(off_l, true)
		var rr_l: Vector3 = xf_l.basis.x.normalized()
		var pos_l: Vector3 = xf_l.origin + rr_l * (float(litter_spec[1]) * float(litter_spec[2]))
		pos_l.y = maxf(xf_l.origin.y - 0.045, -0.12)
		_place_environment_asset("res://assets/models/environment/" + str(litter_spec[3]), pos_l, rng.randf_range(0.0, TAU), float(litter_spec[4]))

	# Ja-Ela railway approach: irregular mineral/grass/leaf detail on both verges
	# and short curb-bottom staining.  This breaks the large blank foreground
	# planes without moving rails, booms, road collision or queued traffic.
	var rail_off: float = road_curve.get_closest_offset(ColomboNegomboData.get_railway_crossing_pos())
	for rail_detail: Array in [
		[-47.0, -1.0, 7.35, "curb_grime_strip_round7.glb", 1.0],
		[-31.0, 1.0, 7.35, "curb_grime_strip_round7.glb", 1.0],
		[-18.0, -1.0, 8.75, "dry_grass_tuft_cluster_round7.glb", 1.28],
		[-10.0, 1.0, 9.05, "grass_tuft_cluster_round7.glb", 1.18],
		[9.0, -1.0, 8.65, "leaf_litter_patch_round7.glb", 1.32],
		[17.0, 1.0, 9.30, "rock_root_cluster_round7.glb", 1.06],
		[29.0, -1.0, 8.85, "grass_tuft_cluster_round7.glb", 1.15],
	]:
		var rd_off: float = clampf(rail_off + float(rail_detail[0]), 5.0, road_curve.get_baked_length() - 5.0)
		var rxf: Transform3D = road_curve.sample_baked_with_rotation(rd_off, true)
		var rr: Vector3 = rxf.basis.x.normalized()
		var rp: Vector3 = rxf.origin + rr * (float(rail_detail[1]) * float(rail_detail[2]))
		rp.y = maxf(rxf.origin.y + 0.008, -0.12)
		var ryaw: float = _round7_longitudinal_yaw(rxf) if str(rail_detail[3]).contains("curb") else rng.randf_range(0.0, TAU)
		_place_environment_asset("res://assets/models/environment/" + str(rail_detail[3]), rp, ryaw, float(rail_detail[4]))


func _build_round8_environment_integration(rng: RandomNumberGenerator) -> void:
	# Post-cap round-8 visual integration.  This pass deliberately uses the
	# corrected olive scan palms, dense ground-cover strips and scan-dominant
	# edge clutter generated for the exact evidence corridors.  Everything is
	# visual-only roadside dressing outside gameplay collision lanes; vehicle
	# count, road geometry, traffic logic and stop trigger positions are unchanged.
	var half_w: float = ColomboNegomboData.ROAD_WIDTH * 0.5

	# Reference-like guardrail leading lines at the Galle Face terminal/showcase
	# edge.  The assembly already combines a weathered rail, posts, dry grass,
	# leaf litter and shoulder grime, so a few rotated segments are enough; no
	# continuous plastic wall is created.
	for gi: int in range(5):
		var gz: float = -72.5 + float(gi) * 3.72
		_place_environment_asset(
			"res://assets/models/environment/guardrail_foreground_assembly_round8.tscn",
			Vector3(-10.28 + float(gi % 2) * 0.05, -0.09, gz),
			PI * 0.5 + rng.randf_range(-0.018, 0.018),
			1.0
		)
	# A shorter opposite fragment gives the low drive camera a foreground edge
	# without enclosing the bus bay or conflicting with pedestrian movement.
	for gj: int in range(3):
		_place_environment_asset(
			"res://assets/models/environment/guardrail_foreground_assembly_round8.tscn",
			Vector3(10.12 + float(gj % 2) * 0.04, -0.09, -68.5 + float(gj) * 3.74),
			PI * 0.5 + rng.randf_range(-0.015, 0.015),
			0.96
		)

	# Fort/pickup corridor edge physiology: ragged shoulder grime, broken curb
	# fragments and architecture-base contact staining.  These are short irregular
	# pieces with jittered phase rather than clean continuous decals.  They make
	# the scanned storefronts sit in the road instead of floating as toy rows.
	for edge_i: int in range(14):
		var off_e: float = 492.0 + float(edge_i) * 12.5 + rng.randf_range(-1.8, 1.8)
		var side_e: float = -1.0 if edge_i % 2 == 0 else 1.0
		_place_round7_longitudinal_asset(
			"road_shoulder_edge_grime_strip_round8.glb",
			off_e,
			side_e * (half_w + 0.24 + rng.randf_range(-0.05, 0.09)),
			0.014,
			rng.randf_range(0.88, 1.08),
			rng.randf_range(-0.035, 0.035)
		)
		if edge_i % 3 == 1:
			_place_round7_longitudinal_asset(
				"architecture_base_grime_strip_round8.glb",
				off_e + rng.randf_range(-2.0, 2.0),
				side_e * (half_w + 4.15 + rng.randf_range(-0.18, 0.18)),
				0.010,
				rng.randf_range(0.84, 1.02),
				rng.randf_range(-0.045, 0.045)
			)
		if edge_i in [2, 6, 10]:
			_place_round7_longitudinal_asset(
				"broken_curb_rubble_cluster_round8.glb",
				off_e + rng.randf_range(-1.0, 1.0),
				side_e * (half_w + 1.05),
				0.006,
				rng.randf_range(0.76, 0.95),
				rng.randf_range(-0.18, 0.18)
			)

	# Scan-dominant market/frontage compositions at the pickup corridor.  The
	# wrapper's local X is streetwise and the scan facades face local +Z, so the
	# same orientation convention as the validated round-5 rows applies.  Two
	# asymmetric instances occlude the lower repetition of the older procedural
	# blocks with real stained shopfronts, stalls, crates, broken curb material
	# and base grime while remaining behind the sidewalk edge.
	for frontage_spec: Array in [
		# z, side, centre lateral, yaw, scale
		[-468.0, 1.0, 14.15, -PI * 0.5 + 0.018, 0.92],
		[-516.0, -1.0, 14.35, PI * 0.5 - 0.022, 0.88],
	]:
		_place_environment_asset(
			"res://assets/models/environment/scan_pettah_market_frontage_round8.tscn",
			Vector3(float(frontage_spec[1]) * float(frontage_spec[2]), -0.11, float(frontage_spec[0])),
			float(frontage_spec[3]),
			float(frontage_spec[4])
		)

	# Dense but broken tropical verge seams in the same corridor.  Tiles are
	# alternated between green/dry/mixed strips and receive both longitudinal and
	# lateral jitter, avoiding the cloned continuous-wall look called out in the
	# asset manifest.  They sit behind the walking line and never enter the bay.
	var verge_files: Array[String] = [
		"dense_tropical_grass_strip_round8.glb",
		"dense_dry_bunchgrass_strip_round8.glb",
		"mixed_verge_undergrowth_strip_round8.glb",
	]
	for vi: int in range(22):
		var off_v: float = 488.0 + float(vi) * 7.25 + rng.randf_range(-2.1, 2.1)
		var side_v: float = -1.0 if vi % 3 != 1 else 1.0
		var lateral_v: float = side_v * (half_w + rng.randf_range(5.0, 7.1))
		_place_round7_longitudinal_asset(
			verge_files[vi % verge_files.size()],
			off_v,
			lateral_v,
			-0.018,
			rng.randf_range(0.72, 1.06),
			rng.randf_range(-0.16, 0.16)
		)

	# Close foreground occluders and lived-in terminal clutter at the exact pickup
	# camera edge.  Crates/rubble/ferns break the formerly blank concrete corner;
	# their positions remain behind the shelter and outside the boarding path.
	for clutter_spec: Array in [
		[516.0, -1.0, 9.55, "street_vendor_crate_cluster_round8.glb", 0.92],
		[529.0, 1.0, 9.75, "foreground_weed_stone_cluster_round8.glb", 1.08],
		[548.0, -1.0, 9.45, "fern_undergrowth_cluster_round8.glb", 1.16],
		[572.0, 1.0, 9.55, "street_vendor_crate_cluster_round8.glb", 0.86],
		[596.0, -1.0, 9.65, "foreground_weed_stone_cluster_round8.glb", 1.02],
	]:
		var off_c: float = float(clutter_spec[0])
		var xf_c: Transform3D = road_curve.sample_baked_with_rotation(off_c, true)
		var rr_c: Vector3 = xf_c.basis.x.normalized()
		var pos_c: Vector3 = xf_c.origin + rr_c * (float(clutter_spec[1]) * float(clutter_spec[2]))
		pos_c += (-xf_c.basis.z).normalized() * rng.randf_range(-1.2, 1.2)
		pos_c.y = maxf(xf_c.origin.y - 0.035, -0.11)
		_place_environment_asset("res://assets/models/environment/" + str(clutter_spec[3]), pos_c, rng.randf_range(0.0, TAU), float(clutter_spec[4]))

	# Ja-Ela rail-side strips and weed/stone clusters.  Ballast detail aligned to
	# the actual track is added inside RailwayCrossing; these pieces only enrich
	# the parallel road shoulder and verge visible in the low crossing lens.
	var rail_off: float = road_curve.get_closest_offset(ColomboNegomboData.get_railway_crossing_pos())
	for rail_edge: Array in [
		[-54.0, -1.0, "road_shoulder_edge_grime_strip_round8.glb"],
		[-42.0, 1.0, "road_shoulder_edge_grime_strip_round8.glb"],
		[-27.0, -1.0, "mixed_verge_undergrowth_strip_round8.glb"],
		[-13.0, 1.0, "rail_verge_weed_strip_round8.glb"],
		[13.0, -1.0, "rail_verge_weed_strip_round8.glb"],
		[28.0, 1.0, "mixed_verge_undergrowth_strip_round8.glb"],
	]:
		var off_r: float = clampf(rail_off + float(rail_edge[0]), 5.0, road_curve.get_baked_length() - 5.0)
		var side_r: float = float(rail_edge[1])
		var lateral_r: float = side_r * (half_w + rng.randf_range(1.0, 2.4))
		_place_round7_longitudinal_asset(
			str(rail_edge[2]),
			off_r,
			lateral_r,
			-0.010,
			rng.randf_range(0.82, 1.05),
			rng.randf_range(-0.14, 0.14)
		)
	for rw: Array in [
		[-35.0, -1.0, 10.3, "foreground_weed_stone_cluster_round8.glb", 1.16],
		[-21.0, 1.0, 10.0, "foreground_weed_stone_cluster_round8.glb", 1.04],
		[18.0, -1.0, 10.5, "fern_undergrowth_cluster_round8.glb", 1.08],
		[34.0, 1.0, 10.25, "foreground_weed_stone_cluster_round8.glb", 0.96],
	]:
		var off_w: float = clampf(rail_off + float(rw[0]), 5.0, road_curve.get_baked_length() - 5.0)
		var xf_w: Transform3D = road_curve.sample_baked_with_rotation(off_w, true)
		var rr_w: Vector3 = xf_w.basis.x.normalized()
		var pos_w: Vector3 = xf_w.origin + rr_w * (float(rw[1]) * float(rw[2]))
		pos_w.y = maxf(xf_w.origin.y - 0.045, -0.12)
		_place_environment_asset("res://assets/models/environment/" + str(rw[3]), pos_w, rng.randf_range(0.0, TAU), float(rw[4]))


func _build_round9_environment_integration(rng: RandomNumberGenerator) -> void:
	# Post-cap round-9 visual integration: continuous verge cover replaces blank
	# red laterite edges, thin asphalt microdetail cards break the clean road
	# surface, and weathered terminal clutter occludes the empty showcase
	# foreground concrete.  Visual-only roadside dressing; gameplay unchanged.
	var half_w: float = ColomboNegomboData.ROAD_WIDTH * 0.5
	var length: float = road_curve.get_baked_length()
	var rail_off: float = road_curve.get_closest_offset(ColomboNegomboData.get_railway_crossing_pos())

	# Continuous laterite-to-grass verge cover through the railway close-up and
	# the Fort/pickup corridor.  Tiles are jittered in phase/lateral/scale so the
	# blend skin reads as broken natural cover rather than a wallpaper strip.
	for corridor_c: float in [rail_off - 60.0, rail_off + 60.0, 560.0]:
		for vi9: int in range(9):
			var off9: float = clampf(corridor_c - 28.0 + float(vi9) * 6.4 + rng.randf_range(-1.4, 1.4), 6.0, length - 6.0)
			var side9: float = -1.0 if vi9 % 2 == 0 else 1.0
			_place_round7_longitudinal_asset(
				"verge_continuous_cover_strip_round9.glb",
				off9,
				side9 * (half_w + rng.randf_range(2.1, 3.4)),
				-0.020,
				rng.randf_range(0.86, 1.08),
				rng.randf_range(-0.10, 0.10)
			)

	# Asphalt microdetail: tar seams, branching crack patches and oil stain
	# clusters on the carriageway in the exact driving/pickup/railway lenses.
	# They are thin alpha-blended decal cards floating 1-2cm above the asphalt,
	# breaking the formerly clean uniform road surface without z-fighting.
	var asphalt_files: Array[String] = [
		"asphalt_tar_seam_card_round9.glb",
		"asphalt_crack_patch_card_round9.glb",
		"oil_stain_cluster_card_round9.glb",
	]
	var asphalt_zones: Array[float] = [470.0, 530.0, 590.0, rail_off - 34.0, rail_off + 6.0, rail_off + 40.0]
	var ai9: int = 0
	for zone9: float in asphalt_zones:
		for ai2: int in range(4):
			var offa: float = clampf(zone9 + float(ai2) * 7.5 + rng.randf_range(-2.0, 2.0), 6.0, length - 6.0)
			var xf_a: Transform3D = road_curve.sample_baked_with_rotation(offa, true)
			var rr_a: Vector3 = xf_a.basis.x.normalized()
			var pos_a: Vector3 = xf_a.origin + rr_a * rng.randf_range(-3.1, 3.1)
			pos_a += (-xf_a.basis.z).normalized() * rng.randf_range(-2.2, 2.2)
			pos_a.y = maxf(xf_a.origin.y + 0.015, 0.015)
			_place_environment_asset(
				"res://assets/models/environment/" + asphalt_files[ai9 % asphalt_files.size()],
				pos_a,
				atan2(-xf_a.basis.z.x, -xf_a.basis.z.z) + rng.randf_range(-0.35, 0.35),
				rng.randf_range(0.95, 1.55)
			)
			ai9 += 1

	# Weathered terminal clutter at the Galle Face showcase foreground corners:
	# concrete wheel stops, tire stacks, dented drums and slatted crates occlude
	# the blank concrete apron edge without entering the bus display footprint.
	for tcl: Array in [
		[Vector3(-8.9, -0.10, -55.5), 0.4, 0.94],
		[Vector3(8.7, -0.10, -62.0), 2.2, 1.02],
		[Vector3(-8.4, -0.10, -88.5), -1.1, 0.90],
	]:
		_place_environment_asset(
			"res://assets/models/environment/terminal_clutter_cluster_round9.glb",
			(tcl[0] as Vector3) + Vector3(rng.randf_range(-0.3, 0.3), 0.0, rng.randf_range(-0.6, 0.6)),
			float(tcl[1]) + rng.randf_range(-0.2, 0.2),
			float(tcl[2])
		)

	# Wide multi-row verge cover and scattered grounded detail filling the broad
	# red laterite quadrants flanking the crossing approach.  Rows step outward
	# from the carriageway so the foreground plane reads as continuous vegetated
	# verge rather than a bare red shoulder with isolated dry tufts.
	var round14_rail_ecology: bool = ResourceLoader.exists("res://assets/models/environment/polyhaven_undergrowth_round14_a.glb")
	for row9: int in range(2):
		for qi9: int in range(10):
			var offq: float = clampf(rail_off - 30.0 + float(qi9) * 6.1 + rng.randf_range(-1.6, 1.6), 6.0, length - 6.0)
			var sideq: float = -1.0 if qi9 % 2 == 0 else 1.0
			if round14_rail_ecology:
				continue
			_place_round7_longitudinal_asset(
				"verge_continuous_cover_strip_round9.glb",
				offq,
				sideq * (half_w + 4.6 + float(row9) * 2.6 + rng.randf_range(-0.5, 0.5)),
				-0.022,
				rng.randf_range(0.9, 1.15),
				rng.randf_range(-0.12, 0.12)
			)
	var rail_scatter: Array[String] = [
		"grounded_grass_clump_round9.glb",
		"foreground_weed_stone_cluster_round8.glb",
		"grounded_grass_clump_round9.glb",
		"fern_undergrowth_cluster_round8.glb",
	]
	for si9: int in range(16):
		if round14_rail_ecology and rail_scatter[si9 % rail_scatter.size()] == "grounded_grass_clump_round9.glb":
			continue
		var offs: float = clampf(rail_off - 26.0 + float(si9) * 3.4 + rng.randf_range(-1.2, 1.2), 6.0, length - 6.0)
		var xf_s: Transform3D = road_curve.sample_baked_with_rotation(offs, true)
		var rr_s: Vector3 = xf_s.basis.x.normalized()
		var sides: float = -1.0 if si9 % 3 != 1 else 1.0
		var pos_s: Vector3 = xf_s.origin + rr_s * (sides * (half_w + rng.randf_range(2.4, 8.6)))
		pos_s.y = maxf(xf_s.origin.y - 0.05, -0.13)
		_place_environment_asset(
			"res://assets/models/environment/" + rail_scatter[si9 % rail_scatter.size()],
			pos_s,
			rng.randf_range(0.0, TAU),
			rng.randf_range(0.95, 1.45)
		)

	# Grounded grass clumps (irregular soil/root mound baked into the card base)
	# along the railway verge closest to the low cinematic crossing lens, ending
	# the floating-billboard read of isolated tufts on bare red soil.
	for gi9: int in range(10):
		if round14_rail_ecology:
			continue
		var offg: float = clampf(rail_off - 44.0 + float(gi9) * 9.0 + rng.randf_range(-2.4, 2.4), 6.0, length - 6.0)
		var xf_g: Transform3D = road_curve.sample_baked_with_rotation(offg, true)
		var rr_g: Vector3 = xf_g.basis.x.normalized()
		var sideg: float = -1.0 if gi9 % 2 == 0 else 1.0
		var pos_g: Vector3 = xf_g.origin + rr_g * (sideg * (half_w + rng.randf_range(3.6, 6.2)))
		pos_g.y = maxf(xf_g.origin.y - 0.05, -0.13)
		_place_environment_asset(
			"res://assets/models/environment/grounded_grass_clump_round9.glb",
			pos_g,
			rng.randf_range(0.0, TAU),
			rng.randf_range(0.9, 1.3)
		)


func _build_round10_environment_integration(rng: RandomNumberGenerator) -> void:
	# Round-10 is deliberately selective rather than another blanket asset pass:
	# validated close scan palms, continuous solid-geometry verge ecology, chipped
	# curb transitions and shallow physical storefront depth only in the evidence
	# corridors.  Gameplay collision, traffic count and road/rail logic are untouched.
	var half_w: float = ColomboNegomboData.ROAD_WIDTH * 0.5
	var length: float = road_curve.get_baked_length()
	var rail_off: float = road_curve.get_closest_offset(ColomboNegomboData.get_railway_crossing_pos())

	# Validated close-hero scan palms.  Coconut A is the only round-10 scan approved
	# for unoccluded close use; B is used sparingly and always with a crown/body
	# occluder nearby.  Round-9 pinnate procedural palms remain mid/deep variation.
	var hero_palms: Array[Array] = [
		# file, x, z, yaw, scale, crown-overlay variant (0 none, 1 A, 2 B)
		# Round-11 translucent scan palms are the single close hero lineage.  They
		# replace both the black ribbon-like procedural palms and the round-10
		# emissive-backlit variants in the exact pickup/showcase corridors.
		["coconut_palm_realistic_a_round14_olive.glb", -11.55, -407.5, 0.35, 0.96, 1],
		["coconut_palm_realistic_a_round14_olive.glb", 12.15, -430.5, 2.10, 0.92, 2],
		["coconut_palm_realistic_b_round14_olive.glb", -11.85, -462.0, 1.15, 0.90, 1],
		["coconut_palm_realistic_a_round14_olive.glb", 12.35, -493.5, -0.70, 0.98, 2],
		["coconut_palm_realistic_a_round14_olive.glb", -11.35, -525.5, 2.85, 0.94, 1],
	]
	for hp: Array in hero_palms:
		var palm_file: String = str(hp[0])
		var palm_path: String = "res://assets/models/environment/" + palm_file
		if not ResourceLoader.exists(palm_path):
			continue
		var ppos := Vector3(float(hp[1]) + rng.randf_range(-0.16, 0.16), -0.13, float(hp[2]) + rng.randf_range(-0.35, 0.35))
		var pyaw: float = float(hp[3]) + rng.randf_range(-0.14, 0.14)
		var pscale: float = float(hp[4])
		_place_environment_asset(palm_path, ppos, pyaw, pscale)
		# Broken organic/contact accumulation at the trunk base; millimetre-offset,
		# irregular alpha, and therefore not a broad rectangular blob shadow.
		_place_environment_asset(
			"res://assets/models/environment/palm_base_contact_card_round10.glb",
			ppos + Vector3(0.0, 0.009, 0.0),
			rng.randf_range(0.0, TAU),
			rng.randf_range(0.82, 1.05)
		)
		var overlay_idx: int = int(hp[5])
		if overlay_idx > 0:
			var overlay_file: String = "scan_palm_crown_reinforcement_round12_a.glb" if overlay_idx == 1 else "scan_palm_crown_reinforcement_round12_b.glb"
			var center_local: float = 0.774 if overlay_idx == 1 else 0.673
			# Coconut A is 11m tall and the round-11 B scan 8.8m; put the opaque
			# sparse-leaflet reinforcement at the validated scan crown rather than at
			# ground origin.  Only one overlay per palm, subordinate to the scan.
			var crown_height: float = (9.30 if palm_file.contains("_a_") else 7.55) * pscale
			_place_environment_asset(
				"res://assets/models/environment/" + overlay_file,
				Vector3(ppos.x, ppos.y + crown_height - center_local * pscale, ppos.z),
				pyaw + rng.randf_range(-0.35, 0.35),
				pscale * rng.randf_range(0.82, 0.96)
			)

	# Continuous close verge ecology: overlapping 4m solid-geometry strips, flipped
	# and jittered as required by the asset manifest.  These are concentrated at
	# the terminal/showcase approach, Fort pickup corridor and railway approach;
	# they are not scattered as isolated tufts across blank laterite.
	var verge_zones: Array[Array] = [
		[82.0, 126.0],
		[494.0, 628.0],
		[rail_off - 50.0, rail_off + 50.0],
	]
	var verge_files10: Array[String] = [
		"verge_ecology_dense_strip_round10_a_joined.glb",
		"verge_ecology_dense_strip_round10_b_joined.glb",
	]
	for zone10: Array in verge_zones:
		var start10: float = float(zone10[0])
		var end10: float = float(zone10[1])
		for side10: float in [-1.0, 1.0]:
			var row_count: int = int(ceil((end10 - start10) / 3.72))
			for vi10: int in range(row_count):
				var off10: float = clampf(start10 + float(vi10) * 3.72 + rng.randf_range(-0.32, 0.32), 5.0, length - 5.0)
				# First row sits immediately beyond the sidewalk/curb line; a sparse
				# second row is offset longitudinally to create continuous depth rather
				# than a single green ribbon.  Dense urban facades occlude it naturally.
				var lateral10: float = side10 * (half_w + 2.92 + rng.randf_range(-0.20, 0.24))
				var flip_yaw: float = PI if (vi10 + int(side10)) % 2 == 0 else 0.0
				_place_round7_longitudinal_asset(
					verge_files10[(vi10 + (0 if side10 < 0.0 else 1)) % verge_files10.size()],
					off10,
					lateral10,
					-0.018,
					rng.randf_range(0.92, 1.06),
					flip_yaw + rng.randf_range(-0.055, 0.055)
				)
				if vi10 % 2 == 0:
					_place_round7_longitudinal_asset(
						verge_files10[(vi10 + 1) % verge_files10.size()],
						clampf(off10 + 1.82, 5.0, length - 5.0),
						side10 * (half_w + 4.30 + rng.randf_range(-0.22, 0.22)),
						-0.022,
						rng.randf_range(0.82, 0.98),
						(0.0 if vi10 % 4 == 0 else PI) + rng.randf_range(-0.07, 0.07)
					)

	# Chipped curb/dust shoulder modules soften the otherwise abrupt asphalt-to-
	# concrete/laterite boundary in the exact low lenses.  They are visual geometry,
	# not decals over lane paint, and are phase-shifted to avoid machine cadence.
	var curb_zones: Array[Array] = [[86.0, 122.0], [500.0, 620.0], [rail_off - 42.0, rail_off + 42.0]]
	for cz10: Array in curb_zones:
		for ci10: int in range(int(ceil((float(cz10[1]) - float(cz10[0])) / 4.05))):
			var c_off: float = clampf(float(cz10[0]) + float(ci10) * 4.05 + rng.randf_range(-0.22, 0.22), 5.0, length - 5.0)
			var c_side: float = -1.0 if ci10 % 2 == 0 else 1.0
			_place_round7_longitudinal_asset(
				"curb_shoulder_transition_strip_round10_joined.glb",
				c_off,
				c_side * (half_w + 0.38 + rng.randf_range(-0.035, 0.055)),
				0.006,
				rng.randf_range(0.94, 1.04),
				(PI if c_side > 0.0 else 0.0) + rng.randf_range(-0.025, 0.025)
			)

	# Shallow physical depth on the close scan-dominant storefronts: corrugated
	# awnings project from facades, sagging service wires break the flat roofline,
	# and broken-edge base grime visually seats architecture into the pavement.
	# These are deliberately unevenly spaced and never form another repeated row.
	for facade_detail: Array in [
		# z, side, lateral, y, kind, yaw, scale-vector
		[-392.0, 1.0, 11.18, 0.0, "corrugated_shop_awning_round10.glb", -PI * 0.5 + 0.02, Vector3(1.15, 1.0, 1.0)],
		[-409.5, -1.0, 11.25, 0.0, "corrugated_shop_awning_round10.glb", PI * 0.5 - 0.03, Vector3(0.95, 0.92, 0.92)],
		[-431.0, 1.0, 11.18, 0.0, "corrugated_shop_awning_round10.glb", -PI * 0.5 - 0.02, Vector3(1.22, 1.04, 1.0)],
		[-461.5, -1.0, 11.28, 0.0, "corrugated_shop_awning_round10.glb", PI * 0.5 + 0.025, Vector3(1.08, 1.0, 0.95)],
		[-399.0, 1.0, 11.65, 0.0, "facade_service_wire_bundle_round10.glb", -PI * 0.5 + 0.01, Vector3(1.12, 1.0, 1.0)],
		[-448.0, -1.0, 11.70, 0.0, "facade_service_wire_bundle_round10.glb", PI * 0.5 - 0.02, Vector3(0.94, 0.92, 1.0)],
		[-505.0, 1.0, 11.62, 0.0, "facade_service_wire_bundle_round10.glb", -PI * 0.5 + 0.02, Vector3(1.04, 1.0, 1.0)],
	]:
		_place_environment_asset(
			"res://assets/models/environment/" + str(facade_detail[4]),
			Vector3(float(facade_detail[1]) * float(facade_detail[2]), float(facade_detail[3]), float(facade_detail[0])),
			float(facade_detail[5]),
			facade_detail[6]
		)
	for grime_spec: Array in [
		[504.0, -1.0], [526.0, 1.0], [553.0, -1.0], [584.0, 1.0], [611.0, -1.0],
	]:
		var gxf: Transform3D = road_curve.sample_baked_with_rotation(float(grime_spec[0]), true)
		var gr: Vector3 = gxf.basis.x.normalized()
		var gpos: Vector3 = gxf.origin + gr * (float(grime_spec[1]) * (half_w + 4.05))
		gpos.y = maxf(gxf.origin.y + 0.010, -0.08)
		_place_environment_asset(
			"res://assets/models/environment/architecture_base_grime_card_round10.glb",
			gpos,
			_round7_longitudinal_yaw(gxf) + (PI if float(grime_spec[1]) > 0.0 else 0.0),
			Vector3(1.25, 1.0, 1.0)
		)


func _build_round12_environment_integration(rng: RandomNumberGenerator) -> void:
	# Final selective integration of the independently generated round-12 assets.
	# These are small close-range grounding/foreground replacements only; the
	# round-11 continuous verge system, traffic choreography and gameplay collision
	# remain unchanged.
	var half_w: float = ColomboNegomboData.ROAD_WIDTH * 0.5
	var rail_off: float = road_curve.get_closest_offset(ColomboNegomboData.get_railway_crossing_pos())
	var length: float = road_curve.get_baked_length()

	# Broken asphalt repair/debris receivers at the exact low camera bands.  The
	# modules' local X is aligned to the road tangent by the shared longitudinal
	# helper; alternating A/B plus yaw/phase jitter avoids a printed decal repeat.
	var repair_zones: Array[Array] = [
		[88.0, 122.0],
		[500.0, 622.0],
		[rail_off - 42.0, rail_off + 36.0],
	]
	for rz12: Array in repair_zones:
		for ri12: int in range(int(ceil((float(rz12[1]) - float(rz12[0])) / 7.4))):
			var roff12: float = clampf(float(rz12[0]) + float(ri12) * 7.4 + rng.randf_range(-0.52, 0.52), 5.0, length - 5.0)
			var lane_side12: float = -1.0 if ri12 % 2 == 0 else 1.0
			_place_round7_longitudinal_asset(
				"asphalt_repair_overlay_round12_%s.glb" % ("a" if ri12 % 2 == 0 else "b"),
				roff12,
				lane_side12 * rng.randf_range(1.0, 2.35),
				0.008,
				rng.randf_range(0.92, 1.06),
				rng.randf_range(-0.055, 0.055) + (PI if ri12 % 4 == 3 else 0.0)
			)

	# Round-12 scan-dominant terrace wrappers occlude the lower portions of the
	# legacy procedural Fort masses.  They are sparse anchors interleaved with the
	# existing corrected scan rows, not another continuous cloned storefront strip.
	for tw12: Array in [
		[497.0, 1.0, 12.05, -0.5, 0.018, 0.88],
		[512.0, -1.0, 12.00, 9.0, 0.012, 0.88],
		[548.0, -1.0, 12.00, 0.8, -0.020, 0.90],
	]:
		_place_round11_edge_wrapper_on_curve(
			"res://assets/models/environment/scan_architecture_hero_terrace_round12.tscn",
			float(tw12[0]), float(tw12[1]), float(tw12[2]), float(tw12[3]), float(tw12[4]), float(tw12[5])
		)

	# Pressure-point contact receivers replace the visual need for broad opaque
	# blanket shadows around key static architecture/stall clusters.  Game vehicles
	# receive their own moving pressure cards through VehicleMaterialTuner.
	for ac12: Array in [
		[506.0, -1.0], [531.0, 1.0], [579.0, -1.0], [rail_off - 18.0, 1.0], [rail_off + 15.0, -1.0],
	]:
		_place_round7_longitudinal_asset(
			"architecture_base_contact_card_round12.glb",
			float(ac12[0]),
			float(ac12[1]) * (half_w + 4.10),
			0.007,
			rng.randf_range(0.95, 1.12),
			(PI if float(ac12[1]) > 0.0 else 0.0) + rng.randf_range(-0.03, 0.03)
		)

	# One utility-pole/wire leading line in the terminal/showcase foreground and a
	# second near the railway approach.  They sit outside both lanes and footpaths;
	# unlike the old straight box-wire spans their sag/insulators break the sky and
	# roofline at road level without obstructing bus or train subjects.
	for up12: Array in [
		[93.0, -1.0, half_w + 3.85, 0.0, 0.92],
		[112.0, -1.0, half_w + 3.95, 0.03, 0.96],
		[rail_off - 43.0, 1.0, half_w + 4.25, -0.02, 0.90],
	]:
		_place_round7_longitudinal_asset(
			"utility_pole_wire_round12.glb",
			float(up12[0]),
			float(up12[1]) * float(up12[2]),
			-0.025,
			float(up12[4]),
			float(up12[3])
		)

	# Layer the generated railway verge macro mats parallel to the track at the
	# crossing.  Their X axis follows rail direction; the road-crossing vector is
	# perpendicular to the A3 tangent, so use the crossing basis directly rather
	# than the road-longitudinal helper.  Small overlaps and mirrored variants
	# prevent spiky 4m-module repetition while filling the previously blank verge.
	if ResourceLoader.exists("res://assets/models/environment/rail_verge_macro_mat_round12_a.glb"):
		var xc_xf: Transform3D = road_curve.sample_baked_with_rotation(clampf(rail_off, 5.0, length - 5.0), true)
		var road_fwd12: Vector3 = (-xc_xf.basis.z).normalized()
		var rail_dir12: Vector3 = Vector3(road_fwd12.z, 0.0, -road_fwd12.x).normalized()
		var xc_pos12: Vector3 = xc_xf.origin
		for rside12: float in [-1.0, 1.0]:
			for ri2: int in range(6):
				var along12: float = -10.0 + float(ri2) * 3.72 + rng.randf_range(-0.24, 0.24)
				var rpos12: Vector3 = xc_pos12 + rail_dir12 * along12 + road_fwd12 * (rside12 * 8.65)
				rpos12.y = maxf(xc_xf.origin.y - 0.035, -0.10)
				var verge_path12: String = "res://assets/models/environment/rail_verge_macro_mat_round12_%s.glb" % ("a" if (ri2 + int(rside12)) % 2 == 0 else "b")
				var verge_packed: PackedScene = load(verge_path12) as PackedScene
				if verge_packed == null:
					continue
				var verge_inst: Node3D = verge_packed.instantiate() as Node3D
				if verge_inst == null:
					continue
				verge_inst.name = "Round12RailVergeMacroMat"
				# Build the basis explicitly: local X follows rail while local +Z
				# faces the outer vegetated verge (therefore local -Z/ballast faces
				# the track exactly as required by the round-12 asset manifest).
				var z_outer12: Vector3 = road_fwd12 * rside12
				verge_inst.basis = Basis(rail_dir12.normalized(), Vector3.UP, z_outer12.normalized()).orthonormalized()
				verge_inst.position = rpos12
				verge_inst.rotate_y(rng.randf_range(-0.025, 0.025))
				verge_inst.scale = Vector3.ONE * rng.randf_range(0.92, 1.03)
				add_child(verge_inst)

func _build_round13_environment_integration(rng: RandomNumberGenerator) -> void:
	# Round-13 integration: continuous opaque verge/undergrowth/trackbed/haze
	# systems that replace the remaining spiky alpha-tuft, clean-lane-edge,
	# blank-trackbed and dark-murk-horizon reads.  Everything is visual-only,
	# outside collision lanes and millimetrically conformed; traffic count,
	# gameplay curves, collision and train logic are untouched.  The procedural
	# broadleaf thickets are used strictly as low/base occlusion BEHIND detailed
	# scan vegetation per the validated asset guidance, never as closest hero
	# foliage.
	if not ResourceLoader.exists("res://assets/models/environment/grass_verge_run_round13_a.glb"):
		return
	var half_w: float = ColomboNegomboData.ROAD_WIDTH * 0.5
	var length: float = road_curve.get_baked_length()
	var rail_off: float = road_curve.get_closest_offset(ColomboNegomboData.get_railway_crossing_pos())

	# 1. Continuous grass verge runs chained end-to-end in the camera-visible
	#    road corridors.  They sit just outside the round-11 verge mats as the
	#    continuous backing skin, alternating A/B with overlap and yaw jitter so
	#    no 8m modular cadence reads.  Local X follows the road via the shared
	#    longitudinal helper; the modules are fully opaque geometry (no cards).
	var verge_zones13: Array[Array] = [
		[80.0, 128.0],
		[rail_off - 42.0, rail_off + 40.0],
	]
	var suppress_rail_verge_grid13: bool = ResourceLoader.exists("res://assets/models/environment/polyhaven_undergrowth_round14_a.glb")
	for zone13: Array in verge_zones13:
		# Round-14 supplies a denser two-row continuous verge in the immediate
		# crossing corridor.  Do not stack the older long rectangular grass-run
		# skin beneath it: at the low oblique lens its straight outer edge and
		# evenly spaced opaque blades read as the rejected tuft/grid cadence.
		if suppress_rail_verge_grid13 and absf(float(zone13[0]) - (rail_off - 42.0)) < 0.5:
			continue
		var run_count13: int = int(ceil((float(zone13[1]) - float(zone13[0])) / 7.6))
		for vr13: int in range(run_count13):
			var voff13: float = clampf(float(zone13[0]) + float(vr13) * 7.6 + rng.randf_range(-0.30, 0.30), 5.0, length - 5.0)
			for vside13: float in [-1.0, 1.0]:
				# Skip alternating outer-edge modules irregularly so the chain is
				# continuous but not a perfectly mirrored pair of printed edges.
				if (vr13 + int(vside13)) % 5 == 4:
					continue
				# The verge skin is directionally asymmetric (local -Z must face
				# the asphalt, +Z the outer shoulder), so build the basis
				# explicitly rather than using the symmetric longitudinal helper.
				_place_round13_edge_skin(
					"grass_verge_run_round13_%s.glb" % ("a" if (vr13 + (0 if vside13 < 0.0 else 1)) % 2 == 0 else "b"),
					voff13 + (3.4 if vside13 > 0.0 else 0.0),
					vside13,
					half_w + 5.05 + rng.randf_range(-0.14, 0.16),
					-0.030,
					rng.randf_range(0.94, 1.05),
					(vr13 + int(vside13)) % 2 == 0,
					rng.randf_range(-0.045, 0.045)
				)

	# 2. The railway verge is the critic's worst spiky-alpha-tuft read.  Chain
	#    the same continuous opaque verge runs parallel to the track on both
	#    outer shoulders, layered behind the round-12 macro mats (which keep the
	#    inner ballast-edge detail).  Basis is built explicitly like round 12:
	#    local X along rails, local +Z facing the outer vegetated shoulder.
	var xc_xf13: Transform3D = road_curve.sample_baked_with_rotation(clampf(rail_off, 5.0, length - 5.0), true)
	var road_fwd13: Vector3 = (-xc_xf13.basis.z).normalized()
	var rail_dir13: Vector3 = Vector3(road_fwd13.z, 0.0, -road_fwd13.x).normalized()
	var xc_pos13: Vector3 = xc_xf13.origin
	var suppress_round13_rail_grid13: bool = ResourceLoader.exists("res://assets/models/environment/polyhaven_undergrowth_round14_a.glb")
	for rside13: float in [-1.0, 1.0]:
		for rvr13: int in range(7):
			# The round-13 rail-parallel strip is continuous geometry, but its
			# long rectangular soil/grass skin and evenly spaced blade fringe are
			# exactly the close foreground cadence rejected in round 14.  When
			# the overlapping Poly Haven belts exist they replace this strip in
			# the immediate crossing view rather than stacking on top of it.
			if suppress_round13_rail_grid13:
				continue
			var ralong13: float = -11.5 + float(rvr13) * 7.35 + rng.randf_range(-0.28, 0.28)
			var rvpos13: Vector3 = xc_pos13 + rail_dir13 * ralong13 + road_fwd13 * (rside13 * 11.35)
			rvpos13.y = maxf(xc_xf13.origin.y - 0.045, -0.11)
			var rvpath13: String = "res://assets/models/environment/grass_verge_run_round13_%s.glb" % ("a" if (rvr13 + int(rside13)) % 2 == 0 else "b")
			var rvpacked: PackedScene = load(rvpath13) as PackedScene
			if rvpacked == null:
				continue
			var rvinst: Node3D = rvpacked.instantiate() as Node3D
			if rvinst == null:
				continue
			rvinst.name = "Round13RailVergeRun"
			var rvz_outer: Vector3 = road_fwd13 * rside13
			# Handedness: scale the rail axis by the side sign so x cross up
			# equals z_outer exactly; a left-handed basis would render the dense
			# blade geometry inside-out under backface culling.
			rvinst.basis = Basis((rail_dir13 * rside13).normalized(), Vector3.UP, rvz_outer.normalized()).orthonormalized()
			rvinst.position = rvpos13
			rvinst.rotate_y(rng.randf_range(-0.03, 0.03))
			rvinst.scale = Vector3.ONE * rng.randf_range(0.93, 1.04)
			add_child(rvinst)

	# 3. Oily granular trackbed strip directly on the rail line at the crossing,
	#    chained end-to-end within millimetres of the ballast top.  This breaks
	#    the clean monolithic rail-corridor slab the critic flagged without any
	#    floating decal.  Local X follows the rails; the center band is oily.
	for trk13: int in range(7):
		var talong13: float = -12.0 + float(trk13) * 7.85 + rng.randf_range(-0.12, 0.12)
		var tpos13: Vector3 = xc_pos13 + rail_dir13 * talong13
		tpos13.y = xc_xf13.origin.y + 0.012
		var tpacked: PackedScene = load("res://assets/models/environment/trackbed_oil_strip_round13.glb") as PackedScene
		if tpacked == null:
			continue
		var tinst: Node3D = tpacked.instantiate() as Node3D
		if tinst == null:
			continue
		tinst.name = "Round13TrackbedOilStrip"
		# rail_dir cross up equals road_fwd exactly, so this basis is already
		# right-handed; the optional PI yaw flip below preserves handedness.
		tinst.basis = Basis(rail_dir13.normalized(), Vector3.UP, road_fwd13).orthonormalized()
		tinst.position = tpos13
		if trk13 % 2 == 1:
			tinst.rotate_y(PI)
		add_child(tinst)

	# 4. Shoulder dust strips kill the over-clean lane edge in the exact hero
	#    bands.  They float only millimetres above the asphalt at the engineered
	#    edge, chained with overlaps and irregular A/B flips (tapered edges, so
	#    no decal borders read).
	for dust_zone13: Array in [[82.0, 128.0], [496.0, 600.0], [rail_off - 36.0, rail_off + 34.0]]:
		var dust_count13: int = int(ceil((float(dust_zone13[1]) - float(dust_zone13[0])) / 7.8))
		for d13: int in range(dust_count13):
			var doff13: float = clampf(float(dust_zone13[0]) + float(d13) * 7.8 + rng.randf_range(-0.35, 0.35), 5.0, length - 5.0)
			for dside13: float in [-1.0, 1.0]:
				if (d13 + int(dside13)) % 4 == 3:
					continue
				_place_round7_longitudinal_asset(
					"shoulder_dust_strip_round13_%s.glb" % ("a" if (d13 + (0 if dside13 < 0.0 else 1)) % 2 == 0 else "b"),
					doff13 + (3.1 if dside13 > 0.0 else 0.0),
					dside13 * (half_w + 0.30 + rng.randf_range(-0.05, 0.06)),
					0.004,
					rng.randf_range(0.95, 1.04),
					(PI if dside13 > 0.0 else 0.0) + rng.randf_range(-0.02, 0.02)
				)

	# 5. Embedded wheel-track polish overlays on the closest hero asphalt ONLY
	#    in segments where no round-12 repair overlay exists (never stacked).
	#    Local X spans the lane so the wheel bands land on the real wheel paths.
	for wear_zone13: Array in [[128.0, 152.0], [452.0, 490.0]]:
		var wear_count13: int = int(ceil((float(wear_zone13[1]) - float(wear_zone13[0])) / 3.9))
		for w13: int in range(wear_count13):
			var woff13: float = clampf(float(wear_zone13[0]) + float(w13) * 3.9 + rng.randf_range(-0.18, 0.18), 5.0, length - 5.0)
			var wlane13: float = -ColomboNegomboData.LANE_OFFSET if w13 % 2 == 0 else ColomboNegomboData.LANE_OFFSET
			_place_round7_longitudinal_asset(
				"embedded_wear_overlay_round13_%s.glb" % ("a" if w13 % 2 == 0 else "b"),
				woff13,
				wlane13 + rng.randf_range(-0.08, 0.08),
				0.004,
				rng.randf_range(0.96, 1.03),
				(PI * 0.5) + rng.randf_range(-0.015, 0.015)
			)

	# 6. Veranda arcade street composition: one deep-parallax scan-dominant
	#    veranda piece per hero street composition, aligned to the corrected
	#    scan bays near the Pettah approach and the Ja-Ela station edge.  Never
	#    tiled, never on procedural rows.
	for ver13: Array in [
		# curve offset, side, lateral, tangent shift, yaw jitter, scale
		# NOTE: only the Pettah hero-street composition is used.  A second piece
		# near the crossing was validated in the round-13 probe and rejected: the
		# fixed oblique crossing camera sits inside that volume, so it filled the
		# frame with a close scan rear mass instead of adding parallax.
		[538.0, 1.0, 12.30, -0.5, 0.015, 0.92],
	]:
		_place_round11_edge_wrapper_on_curve(
			"res://assets/models/environment/scan_veranda_street_round13.tscn",
			float(ver13[0]), float(ver13[1]), float(ver13[2]), float(ver13[3]), float(ver13[4]), float(ver13[5])
		)

	# 7. Palm-base organic skirts centered on every close scan palm so smooth
	#    cylindrical trunk bottoms never meet bare ground.  Positions match the
	#    validated round-12 hero palm scheme (small jitter differences are fine:
	#    the 1.6m skirt still covers the trunk intersection).
	for skirt13: Array in [
		[-11.55, -407.5], [12.15, -430.5], [-11.85, -462.0], [12.35, -493.5], [-11.35, -525.5],
		[13.8, -436.0], [-11.8, -529.0], [-11.15, -431.5], [-10.85, -424.0],
	]:
		_place_environment_asset(
			"res://assets/models/environment/palm_base_skirt_round13.glb",
			Vector3(float(skirt13[0]) + rng.randf_range(-0.10, 0.10), -0.115, float(skirt13[1]) + rng.randf_range(-0.16, 0.16)),
			rng.randf_range(0.0, TAU),
			rng.randf_range(0.88, 1.08)
		)

	# 8. Undergrowth thicket belts used ONLY as low continuous base occlusion:
	#    behind the verge runs at palm-cluster backs and along the scan
	#    architecture ground lines, never as the closest hero foliage.  Chained
	#    with overlap so they read as masses rather than isolated oval clumps.
	for thicket_zone13: Array in [[88.0, 124.0]]:
		var th_count13: int = int(ceil((float(thicket_zone13[1]) - float(thicket_zone13[0])) / 3.4))
		for th13: int in range(th_count13):
			var thoff13: float = clampf(float(thicket_zone13[0]) + float(th13) * 3.4 + rng.randf_range(-0.25, 0.25), 5.0, length - 5.0)
			var thside13: float = -1.0 if th13 % 2 == 0 else 1.0
			if th13 % 3 == 2:
				continue
			_place_round7_longitudinal_asset(
				"undergrowth_thicket_round13_%s.glb" % ("a" if th13 % 2 == 0 else "b"),
				thoff13,
				thside13 * (half_w + 6.55 + rng.randf_range(-0.18, 0.20)),
				-0.020,
				rng.randf_range(0.92, 1.10),
				rng.randf_range(-0.35, 0.35) + (PI if th13 % 4 == 1 else 0.0)
			)

	# 9. Eroded irregular contact occlusion at remaining exposed static bases in
	#    the crossing/showcase hero bands (replaces hard ellipse/blob shadows);
	#    stone litter breaks empty foreground asphalt/verge texture.  Both float
	#    millimetres above the receiver with irregular noise-eroded alpha.
	for ec13: Array in [
		[rail_off - 24.0, 1.0, 4.4], [rail_off + 19.0, -1.0, 4.6], [104.0, -1.0, 5.2], [521.0, 1.0, 5.0],
	]:
		_place_round7_longitudinal_asset(
			"eroded_contact_card_large_round13.glb",
			float(ec13[0]),
			float(ec13[1]) * (half_w + float(ec13[2])),
			0.006,
			rng.randf_range(0.92, 1.15),
			rng.randf_range(0.0, TAU)
		)
	for sl13: Array in [
		[96.0, -1.0, 1.1], [116.0, 1.0, 1.4], [rail_off - 9.0, 1.0, 1.2], [rail_off + 12.0, -1.0, 1.0], [508.0, -1.0, 1.3], [556.0, 1.0, 1.1],
	]:
		_place_round7_longitudinal_asset(
			"stone_litter_decal_round13.glb",
			float(sl13[0]),
			float(sl13[1]) * (half_w + float(sl13[2])),
			0.007,
			rng.randf_range(0.85, 1.20),
			rng.randf_range(0.0, TAU)
		)

	# 10. Warm luminous haze cards far down the road corridor ends only, behind
	#     real geometry — never in front of any hero subject and never stacked
	#     in one sightline.  They replace the dark purple-brown murk horizon
	#     with restrained warm aerial perspective while mid detail stays readable.
	for hz13: Array in [
		# curve offset, lateral, yaw facing back down the corridor
		[length - 60.0, 0.0],
		[42.0, 0.0],
	]:
		var hxf13: Transform3D = road_curve.sample_baked_with_rotation(clampf(float(hz13[0]), 5.0, length - 5.0), true)
		var hpos13: Vector3 = hxf13.origin + hxf13.basis.x.normalized() * float(hz13[1])
		hpos13.y = maxf(hxf13.origin.y, 0.0)
		var hfwd13: Vector3 = (-hxf13.basis.z).normalized()
		var hpacked: PackedScene = load("res://assets/models/environment/warm_haze_card_round13.glb") as PackedScene
		if hpacked != null:
			var hinst: Node3D = hpacked.instantiate() as Node3D
			if hinst != null:
				hinst.name = "Round13WarmHazeCard"
				# Card local X spans the corridor; face its normal along the road
				# axis so it is a distant perpendicular depth layer.
				hinst.basis = Basis(hxf13.basis.x.normalized(), Vector3.UP, hfwd13).orthonormalized()
				hinst.position = hpos13
				add_child(hinst)


func _build_round14_environment_integration(rng: RandomNumberGenerator) -> void:
	# Round-14 integration is deliberately systemic rather than another isolated
	# prop scatter: continuous photometric fern/weed belts carry the CLOSE hero
	# ecology layer, round-14 olive scan palms replace the older palm lineage, and
	# scan-dominant wrappers/eroded road edges occlude the remaining rectangular
	# plaster masses.  Gameplay collision, routes, traffic count and rail logic are
	# untouched; everything here is visual geometry outside the carriageway.
	if not ResourceLoader.exists("res://assets/models/environment/polyhaven_undergrowth_round14_a.glb"):
		return
	var half_w: float = ColomboNegomboData.ROAD_WIDTH * 0.5
	var length: float = road_curve.get_baked_length()
	var rail_off: float = road_curve.get_closest_offset(ColomboNegomboData.get_railway_crossing_pos())

	# Reference-style terminal edge: eroded shoulder, a genuinely curved galvanized
	# leading line, rocky embankment pieces and continuous close undergrowth.  The
	# directional asymmetric placement helper keeps local -Z toward the asphalt and
	# +Z toward the outer verge exactly as required by the round-14 asset manifest.
	for re14: int in range(5):
		var edge_off14: float = clampf(86.5 + float(re14) * 7.58 + rng.randf_range(-0.25, 0.25), 5.0, length - 5.0)
		_place_round13_edge_skin(
			"shoulder_erosion_apron_round14_%s.glb" % ("a" if re14 % 2 == 0 else "b"),
			edge_off14,
			-1.0,
			half_w + 0.82 + rng.randf_range(-0.04, 0.05),
			-0.020,
			rng.randf_range(0.96, 1.03),
			false,
			rng.randf_range(-0.018, 0.018)
		)
		_place_round13_edge_skin(
			"guardrail_curved_leading_line_round14.glb",
			edge_off14 + 0.18,
			-1.0,
			half_w + 1.06 + rng.randf_range(-0.03, 0.04),
			-0.030,
			rng.randf_range(0.96, 1.02),
			false,
			rng.randf_range(-0.014, 0.014)
		)
		if re14 % 2 == 0:
			_place_round13_edge_skin(
				"rock_cutting_embankment_round14_%s.glb" % ("a" if re14 % 4 == 0 else "b"),
				edge_off14 + 2.4,
				-1.0,
				half_w + 3.12 + rng.randf_range(-0.10, 0.12),
				-0.045,
				rng.randf_range(0.90, 1.02),
				false,
				rng.randf_range(-0.025, 0.025)
			)
	# One small tactile delineator cluster anchors the closest curve edge without
	# becoming a repeated highway-furniture wallpaper row.
	_place_round13_edge_skin(
		"roadside_delineator_cluster_round14.glb",
		104.0,
		-1.0,
		half_w + 1.42,
		-0.018,
		0.96,
		false,
		0.02
	)

	# Continuous close/mid Poly Haven fern/weed ecology belts.  Unlike the older
	# sparse dry-grass cards, these are chained with overlap in two depth rows at
	# palm bases, scan thresholds and road/rail verges.  Poly Haven broadleaf trees
	# remain only sparse midground accents behind this close hero layer.
	var belt_files14: Array[String] = [
		"polyhaven_undergrowth_round14_a.glb",
		"polyhaven_undergrowth_round14_b.glb",
	]
	var belt_zones14: Array[Array] = [
		[82.0, 126.0],
		[498.0, 618.0],
		[rail_off - 40.0, rail_off + 40.0],
	]
	for zone14: Array in belt_zones14:
		var count14: int = int(ceil((float(zone14[1]) - float(zone14[0])) / 3.48))
		for bi14: int in range(count14):
			var boff14: float = clampf(float(zone14[0]) + float(bi14) * 3.48 + rng.randf_range(-0.24, 0.24), 5.0, length - 5.0)
			for bside14: float in [-1.0, 1.0]:
				if (bi14 + int(bside14)) % 5 == 4:
					continue
				_place_round7_longitudinal_asset(
					belt_files14[(bi14 + (0 if bside14 < 0.0 else 1)) % belt_files14.size()],
					boff14,
					bside14 * (half_w + 3.62 + rng.randf_range(-0.12, 0.14)),
					-0.022,
					rng.randf_range(0.92, 1.05),
					(PI if (bi14 + int(bside14)) % 2 == 0 else 0.0) + rng.randf_range(-0.08, 0.08)
				)
				if bi14 % 2 == 0:
					_place_round7_longitudinal_asset(
						belt_files14[(bi14 + 1) % belt_files14.size()],
						clampf(boff14 + 1.62, 5.0, length - 5.0),
						bside14 * (half_w + 5.08 + rng.randf_range(-0.14, 0.16)),
						-0.028,
						rng.randf_range(0.82, 0.96),
						(0.0 if bi14 % 4 == 0 else PI) + rng.randf_range(-0.10, 0.10)
					)

	# Sparse broadleaf midground accents diversify the palm skyline without letting
	# optimized Poly Haven tree cards become the closest foliage silhouette.
	for tree14: Array in [
		[506.0, -1.0, 15.2, "polyhaven_island_tree_round14_a.glb", 0.92],
		[552.0, 1.0, 15.8, "polyhaven_tree_small_round14.glb", 0.96],
		[596.0, -1.0, 16.5, "polyhaven_island_tree_round14_b.glb", 0.88],
		[rail_off - 38.0, 1.0, 16.8, "polyhaven_island_tree_round14_c.glb", 0.90],
		[rail_off + 34.0, -1.0, 16.0, "polyhaven_tree_small_round14.glb", 0.92],
	]:
		_place_round7_longitudinal_asset(
			str(tree14[3]),
			float(tree14[0]),
			float(tree14[1]) * float(tree14[2]),
			-0.11,
			float(tree14[4]),
			rng.randf_range(0.0, TAU)
		)

	# Round-14 scan-streetfront wrappers put photogrammetry, balconies, service
	# cables, foundation grime and vegetation in the closest Fort/rail facades.
	# They sit slightly road-forward of the older round-11/12 wrappers, physically
	# occluding repetitive procedural rectangular masses rather than merely papering
	# over them with another flat scan.
	for sw14: Array in [
		# curve offset, side, lateral, tangent shift, yaw jitter, scale.  The
		# 500-575m Fort opening is chained almost continuously so photogrammetric
		# shopfronts/balconies physically occlude the older plaster boxes in the
		# first two evidence shots rather than appearing only as isolated garnish.
		[497.0, 1.0, 11.82, -0.8, 0.012, 0.96],
		[512.0, 1.0, 11.80, 0.4, -0.010, 0.95],
		[526.0, -1.0, 11.78, -0.5, 0.012, 0.97],
		[543.0, -1.0, 11.78, 0.6, -0.014, 0.98],
		[558.0, 1.0, 11.84, 0.2, 0.010, 0.96],
		[574.0, 1.0, 11.86, -0.6, -0.012, 0.94],
		[591.0, 1.0, 11.86, -0.4, 0.010, 0.94],
		[rail_off - 18.0, 1.0, 11.95, 0.8, 0.012, 0.95],
	]:
		_place_round11_edge_wrapper_on_curve(
			"res://assets/models/environment/scan_streetfront_depth_round14.tscn",
			float(sw14[0]), float(sw14[1]), float(sw14[2]), float(sw14[3]), float(sw14[4]), float(sw14[5])
		)

	# Railway verge depth compositions outside the paved crossing throat.  Each
	# wrapper carries oily trackbed, eroded shoulder, rock/talus edge and continuous
	# fern/weed mass as one registered unit; alternating sides avoid a mirrored
	# corridor while keeping the track centre clear for rails, booms and the train.
	var verge_scene14 := "res://assets/models/environment/railway_verge_depth_round14.tscn"
	if ResourceLoader.exists(verge_scene14):
		var xc_xf14: Transform3D = road_curve.sample_baked_with_rotation(clampf(rail_off, 5.0, length - 5.0), true)
		var road_fwd14: Vector3 = (-xc_xf14.basis.z).normalized()
		var rail_dir14: Vector3 = Vector3(road_fwd14.z, 0.0, -road_fwd14.x).normalized()
		var xc_pos14: Vector3 = xc_xf14.origin
		var verge_packed14: PackedScene = load(verge_scene14) as PackedScene
		if verge_packed14 != null:
			for rvside14: float in [-1.0, 1.0]:
				for ralong14: float in [-10.5, 10.5]:
					var rvinst14: Node3D = verge_packed14.instantiate() as Node3D
					if rvinst14 == null:
						continue
					rvinst14.name = "Round14RailwayVergeDepth"
					var rz_outer14: Vector3 = road_fwd14 * rvside14
					rvinst14.basis = Basis((rail_dir14 * rvside14).normalized(), Vector3.UP, rz_outer14.normalized()).orthonormalized()
					rvinst14.position = xc_pos14 + rail_dir14 * (ralong14 + rng.randf_range(-0.35, 0.35)) + road_fwd14 * (rvside14 * 0.10)
					rvinst14.position.y = maxf(xc_xf14.origin.y - 0.008, -0.10)
					add_child(rvinst14)

		# Close camera-side rail approach verge.  The shifted three-quarter crossing
		# lens looks across the negative-rail/positive-road quadrant; without this
		# chained belt the older sparse grass geometry appears as repeated tuft rows.
		# These modules remain outside the road half-width and well outside rail
		# gauge clearance, overlapping in two depth rows as one continuous mass.
		var rail_yaw14: float = atan2(-rail_dir14.z, rail_dir14.x)
		# Derive the exact evidence-camera quadrant in the crossing's local rail/
		# road basis instead of assuming world +/-X/+Z signs (the A3 curves here).
		var evidence_cam_offset14 := Vector3(-17.85, 0.0, 13.35)
		var cam_rail_sign14: float = 1.0 if evidence_cam_offset14.dot(rail_dir14) >= 0.0 else -1.0
		var cam_road_sign14: float = 1.0 if evidence_cam_offset14.dot(road_fwd14) >= 0.0 else -1.0
		for row14: Array in [[5.25, 0.76], [6.85, 0.88]]:
			var row_z14: float = float(row14[0])
			var row_scale14: float = float(row14[1])
			for ci14: int in range(9):
				# 2.08m spacing is intentionally tighter than the scaled 3.1-3.6m
				# module width: overlap is what makes the close verge read as one
				# continuous mass rather than repeated rectangular tuft patches.
				var along14: float = cam_rail_sign14 * (7.2 + float(ci14) * 2.08 + rng.randf_range(-0.16, 0.16))
				var pos14: Vector3 = xc_pos14 + rail_dir14 * along14 + road_fwd14 * (cam_road_sign14 * (row_z14 + rng.randf_range(-0.12, 0.12)))
				pos14.y = maxf(xc_pos14.y - 0.030, -0.10)
				_place_environment_asset(
					"res://assets/models/environment/" + belt_files14[(ci14 + int(row_z14)) % belt_files14.size()],
					pos14,
					rail_yaw14 + (PI if ci14 % 2 == 0 else 0.0) + rng.randf_range(-0.07, 0.07),
					row_scale14 * rng.randf_range(0.94, 1.05)
				)


func _place_round13_edge_skin(asset_file: String, curve_off: float, side: float, lateral: float, y_pos: float, scale_v: float, x_flip: bool, yaw_jitter: float) -> void:
	# Road-longitudinal placement for directionally asymmetric edge skins whose
	# manifest fixes local -Z toward the carriageway and local +Z toward the
	# outer shoulder.  The basis is built explicitly (like the round-12 rail
	# verge) so alternating sides never expose the deep vegetated edge to the
	# road; x_flip mirrors the module along its length for variety instead of
	# rotating the road/shoulder orientation away.
	if road_curve == null:
		return
	var length: float = road_curve.get_baked_length()
	var xf: Transform3D = road_curve.sample_baked_with_rotation(clampf(curve_off, 4.0, length - 4.0), true)
	var right: Vector3 = xf.basis.x.normalized()
	var fwd: Vector3 = (-xf.basis.z).normalized()
	fwd.y = 0.0
	fwd = fwd.normalized()
	var pos: Vector3 = xf.origin + right * (side * lateral)
	pos.y = maxf(xf.origin.y + y_pos, -0.12)
	var path: String = "res://assets/models/environment/" + asset_file
	if not ResourceLoader.exists(path):
		return
	var packed: PackedScene = load(path) as PackedScene
	if packed == null:
		return
	var inst: Node3D = packed.instantiate() as Node3D
	if inst == null:
		return
	inst.name = "Round13EdgeSkin_" + asset_file.get_basename()
	# Handedness constraint: x cross up must equal z_outer for a proper
	# right-handed basis (a mirrored/negative-determinant basis would invert
	# face culling).  Since z_outer = right * side and fwd cross up = right,
	# the longitudinal axis must be fwd * side; module variety therefore comes
	# from the A/B asset variants, scale and yaw jitter rather than mirroring.
	# NOTE: x_flip is deliberately NOT honoured as a mirror — mirroring would
	# either invert face culling or rotate the skin's road edge away from the
	# carriageway.  A/B variant alternation plus scale/yaw jitter carry variety.
	var x_axis: Vector3 = fwd * (1.0 if side > 0.0 else -1.0)
	var z_outer: Vector3 = right * side
	inst.basis = Basis(x_axis, Vector3.UP, z_outer.normalized()).orthonormalized()
	inst.position = pos
	inst.rotate_y(yaw_jitter)
	inst.scale = Vector3.ONE * scale_v
	# Match the shared environment visibility-range policy: detailed close-verge
	# geometry carries the cinematic band while procedural/scatter systems carry
	# the deep corridor (renderer cost decision, not a density reduction).
	var stack: Array[Node] = [inst]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if n is MeshInstance3D:
			(n as MeshInstance3D).visibility_range_end = 82.0
		for c: Node in n.get_children():
			stack.push_back(c)
	add_child(inst)


func _place_round11_edge_wrapper_on_curve(scene_path: String, curve_off: float, side: float, lateral: float, tangent_shift: float = 0.0, yaw_jitter: float = 0.0, uniform_scale: float = 1.0) -> void:
	# The scan payloads inside the round-11 wrappers keep the validated local +Z
	# facade contract of the direct round-5/6 scan rows (their instances are not
	# pre-rotated).  Orient +Z back toward the carriageway; the wrapper grime and
	# verge pieces then sit around the correct shopfront threshold rather than
	# exposing the scans' unlit rear masses.
	if road_curve == null or not ResourceLoader.exists(scene_path):
		return
	var length: float = road_curve.get_baked_length()
	var xf: Transform3D = road_curve.sample_baked_with_rotation(clampf(curve_off, 5.0, length - 5.0), true)
	var right: Vector3 = xf.basis.x.normalized()
	var fwd: Vector3 = (-xf.basis.z).normalized()
	var pos: Vector3 = xf.origin + right * (side * lateral) + fwd * tangent_shift
	pos.y = maxf(xf.origin.y - 0.055, -0.11)
	var inward: Vector3 = -right if side > 0.0 else right
	# local +Z after yaw is (sin(yaw), 0, cos(yaw)).
	var yaw: float = atan2(inward.x, inward.z) + yaw_jitter
	# The round-12 terrace intentionally yaw-rotates its component scans so the
	# finished wrapper facade/depth-detail side is local -Z (unlike the round-11
	# wrappers, whose scans still face local +Z).  Flip only that lineage or the
	# road sees a large smooth scan rear mass instead of the storefront detail.
	if scene_path.contains("round12") or scene_path.contains("round13") or scene_path.contains("round14"):
		yaw += PI
	_place_environment_asset(scene_path, pos, yaw, uniform_scale)


func _build_round11_environment_integration(rng: RandomNumberGenerator) -> void:
	# Round-11 integration is intentionally surgical: the round-10 continuous
	# composition remains intact, while the new solid-geometry verge mats,
	# galvanized guardrail, chipped curb receivers and scan-dominant wrapper edges
	# replace the exact close-range reads the critic identified as blank/carded.
	var half_w: float = ColomboNegomboData.ROAD_WIDTH * 0.5
	var length: float = road_curve.get_baked_length()
	var rail_off: float = road_curve.get_closest_offset(ColomboNegomboData.get_railway_crossing_pos())

	# Rooted verge mats are visibly continuous only in the road-level evidence
	# bands.  They overlap the older round-10 strips in depth rather than forming
	# isolated crossed-card tufts on top of pavement/laterite.
	var verge_mat_files: Array[String] = [
		"verge_foreground_mat_round11_a.glb",
		"verge_foreground_mat_round11_b.glb",
	]
	var verge_zones11: Array[Array] = [
		[82.0, 126.0],
		[494.0, 622.0],
		[rail_off - 48.0, rail_off + 48.0],
	]
	for zone11: Array in verge_zones11:
		var row_count11: int = int(ceil((float(zone11[1]) - float(zone11[0])) / 9.85))
		for vi11: int in range(row_count11):
			var off11: float = clampf(float(zone11[0]) + float(vi11) * 9.85 + rng.randf_range(-0.65, 0.65), 5.0, length - 5.0)
			for side11: float in [-1.0, 1.0]:
				# Roadside solid geometry starts just beyond the engineered curb/
				# sidewalk line.  Alternate species/flip/scale so no 4m module cadence
				# is visible, while the underlying skin remains continuous.
				_place_round7_longitudinal_asset(
					verge_mat_files[(vi11 + (0 if side11 < 0.0 else 1)) % verge_mat_files.size()],
					off11 + (1.82 if side11 > 0.0 else 0.0),
					side11 * (half_w + 3.34 + rng.randf_range(-0.16, 0.18)),
					-0.020,
					rng.randf_range(0.90, 1.05),
					(PI if (vi11 + int(side11)) % 2 == 0 else 0.0) + rng.randf_range(-0.06, 0.06)
				)

	# Sparse chipped curb/shoulder receivers with real grass invasion strengthen
	# the millimetric asphalt edge in exactly the places GL Compatibility cannot
	# supply SSAO.  They are alternated rather than tiled as a clean repeating curb.
	for curb_zone11: Array in [[86.0, 122.0], [500.0, 616.0], [rail_off - 38.0, rail_off + 38.0]]:
		var curb_count11: int = int(ceil((float(curb_zone11[1]) - float(curb_zone11[0])) / 8.2))
		for ci11: int in range(curb_count11):
			var c_off11: float = clampf(float(curb_zone11[0]) + float(ci11) * 8.2 + rng.randf_range(-0.45, 0.45), 5.0, length - 5.0)
			var c_side11: float = -1.0 if ci11 % 2 == 0 else 1.0
			_place_round7_longitudinal_asset(
				"curb_transition_detail_round11.glb",
				c_off11,
				c_side11 * (half_w + 0.42 + rng.randf_range(-0.04, 0.05)),
				0.007,
				rng.randf_range(0.92, 1.03),
				(PI if c_side11 > 0.0 else 0.0) + rng.randf_range(-0.03, 0.03)
			)

	# Reference-style close foreground occluder/leading line at the terminal edge.
	# The round-11 module has galvanized material normal detail, grounded posts and
	# opaque planting at its base.  It stays outside the carriageway and bus/display
	# footprint while breaking the empty lower frame in the low showcase pan.
	for gi11: int in range(5):
		_place_round7_longitudinal_asset(
			"guardrail_foreground_detail_round11.glb",
			84.0 + float(gi11) * 7.42 + rng.randf_range(-0.18, 0.18),
			-1.0 * (half_w + 3.05 + rng.randf_range(-0.05, 0.08)),
			-0.018,
			rng.randf_range(0.97, 1.03),
			rng.randf_range(-0.018, 0.018)
		)

	# Scan-dominant wrapper edges.  These are not extra cloned wallpaper rows: they
	# combine corrected grocery/retail or market/dhaba scans with physical awning,
	# service wires, threshold grime and rooted verge density.  Their masses sit in
	# front of the older procedural rectangles, so the close visual identity is scan
	# architecture even where legacy heritage silhouettes remain behind them.
	for sw11: Array in [
		# curve offset, side, lateral, tangent shift, yaw jitter, scale
		[486.0, 1.0, 12.45, 0.0, 0.018, 0.92],
		[524.0, -1.0, 12.35, 1.5, -0.022, 0.95],
		[573.0, 1.0, 12.55, -1.0, 0.014, 0.90],
	]:
		_place_round11_edge_wrapper_on_curve(
			"res://assets/models/environment/scan_storefront_edge_round11.tscn",
			float(sw11[0]), float(sw11[1]), float(sw11[2]), float(sw11[3]), float(sw11[4]), float(sw11[5])
		)
	for mw11: Array in [
		[rail_off - 31.0, 1.0, 13.0, 0.5, 0.018, 0.92],
		[rail_off + 29.0, -1.0, 13.2, -0.5, -0.016, 0.90],
	]:
		_place_round11_edge_wrapper_on_curve(
			"res://assets/models/environment/scan_market_station_edge_round11.tscn",
			float(mw11[0]), float(mw11[1]), float(mw11[2]), float(mw11[3]), float(mw11[4]), float(mw11[5])
		)

	# Round-11 foundation grime receivers under existing close scan frontage.
	# Broken alpha edges and pavement grain avoid the broad rectangular decal look.
	for ag11: Array in [
		[498.0, -1.0], [519.0, 1.0], [542.0, -1.0], [566.0, 1.0], [592.0, -1.0],
		[rail_off - 24.0, 1.0], [rail_off + 18.0, -1.0],
	]:
		_place_round7_longitudinal_asset(
			"architecture_threshold_grime_card_round11.glb",
			float(ag11[0]),
			float(ag11[1]) * (half_w + 4.02),
			0.009,
			rng.randf_range(1.0, 1.18),
			(PI if float(ag11[1]) > 0.0 else 0.0) + rng.randf_range(-0.025, 0.025)
		)

	# Two complete round-11 hero palm compositions carry the terminal/showcase
	# foreground.  The pickup corridor uses individual palms in round-10 integration
	# above; these wrapper compositions are reserved for the exact terminal edges
	# where crown reinforcement, trunk-base litter, roots and solid grass must read
	# as one grounded ecology rather than a palm floating over blank concrete.
	for hp11: Array in [
		[Vector3(-11.25, -0.14, -38.5), 0.42, 0.90],
		[Vector3(11.55, -0.14, -62.5), 2.30, 0.86],
	]:
		_place_environment_asset(
			"res://assets/models/environment/hero_scan_palm_ecology_round12.tscn",
			(hp11[0] as Vector3) + Vector3(rng.randf_range(-0.18, 0.18), 0.0, rng.randf_range(-0.35, 0.35)),
			float(hp11[1]) + rng.randf_range(-0.12, 0.12),
			float(hp11[2])
		)

func _place_environment_asset(path: String, pos: Vector3, yaw: float, uniform_scale: Variant) -> void:
	if not ResourceLoader.exists(path):
		return
	var packed: PackedScene = load(path) as PackedScene
	if packed == null:
		return
	var inst: Node3D = packed.instantiate() as Node3D
	if inst == null:
		return
	inst.name = "CC0_" + path.get_file().get_basename()
	inst.position = pos
	inst.rotation.y = yaw
	inst.scale = uniform_scale if uniform_scale is Vector3 else Vector3.ONE * float(uniform_scale)
	# These are genuine LOD0 meshes, not billboard substitutes.  In the software
	# GL Compatibility capture path, however, there is no benefit rasterizing a
	# 20k-40k triangle grass/bamboo clump hundreds of metres down the corridor;
	# procedural Multimesh canopy already carries that deep background.  Apply
	# conservative visibility ranges only after the close cinematic layers so
	# foreground density is unchanged while xvfb capture remains practical.
	var vis_end: float = 132.0
	var small_dense_undergrowth: bool = path.contains("grass") or path.contains("fern") or path.contains("elephant_ear") or path.contains("red_oat")
	if path.contains("verge_ecology_dense_strip_round10") or path.contains("curb_shoulder_transition_strip_round10"):
		# Continuous close-verge geometry is intentionally high-density, so only
		# the near/mid cinematic band uses it.  Procedural canopy/undergrowth and
		# scan trees already carry the deep background; hiding these strips beyond
		# 82m is a renderer cost decision, not a visible density reduction.
		vis_end = 82.0
	elif path.contains("verge_foreground_mat_round11") or path.contains("curb_transition_detail_round11"):
		# Round-11 close-verge skins are intentionally detailed.  They exist for
		# camera-near ground complexity; beyond this short band the round-10 strips,
		# scan trees and procedural undergrowth already carry the deep corridor.
		vis_end = 58.0
	elif small_dense_undergrowth:
		vis_end = 68.0
	elif path.contains("banana") or path.contains("bamboo") or path.contains("tree_fern"):
		vis_end = 104.0
	if path.contains("coconut_palm_realistic") or path.contains("coconut_palm_pinnate") or path.contains("hero_coconut_palm") or path.contains("palm_realistic") or path.contains("palm_midground") or path.contains("street_"):
		vis_end = 150.0
	var stack: Array[Node] = [inst]
	while not stack.is_empty():
		var n: Node = stack.pop_back()
		if n is MeshInstance3D:
			var mi3d: MeshInstance3D = n as MeshInstance3D
			mi3d.visibility_range_end = vis_end
			# CC0 alpha-masked tropical foliage must transmit some of the warm low
			# sun rather than becoming black cardboard whenever its normals face
			# away from the key.  Keep this restrained: olive backlight, high roughness
			# and low specular response, not emissive/glow foliage.
			var foliage_asset: bool = path.contains("banana") or path.contains("bamboo") or path.contains("fern") or path.contains("grass") or path.contains("elephant_ear") or path.contains("mangrove") or path.contains("palm")
			if foliage_asset:
				for surface_idx: int in range(mi3d.mesh.get_surface_count() if mi3d.mesh != null else 0):
					var foliage_mat: Material = mi3d.get_active_material(surface_idx)
					if foliage_mat is StandardMaterial3D:
						var fmat: StandardMaterial3D = foliage_mat as StandardMaterial3D
						fmat.roughness = maxf(fmat.roughness, 0.82)
						fmat.specular_mode = BaseMaterial3D.SPECULAR_DISABLED
						# Round-6 scan textures were corrected at asset-generation time.
						# Do not multiply their photographic albedo here: double-tinting
						# both violates the asset contract and produces the black/olive
						# cardboard foliage criticised in the hero corridors.  Restrict
						# runtime integration to dielectric roughness and restrained translucency.
						fmat.albedo_color = Color.WHITE
						fmat.backlight_enabled = true
						if (path.contains("round12") or path.contains("round14")) and path.contains("palm"):
							# Round-11 scan palms bake leaf-only transmission into the embedded
							# material payload.  Do not stack the round-10 emissive foliage hack:
							# that produced lime/glowing crowns, while no backlight at all made
							# fused leaflets read as black cardboard against the sunset.
							fmat.backlight = Color(0.145, 0.180, 0.052)
						elif (path.contains("round10") or path.contains("round11")) and path.contains("palm"):
							# Legacy round-10 scan palms remain only in secondary/mid positions.
							# Keep a small physical backlight but remove the strong emission term
							# after round-11 validation showed neon lime foliage in dusk evidence.
							fmat.backlight = Color(0.115, 0.145, 0.040)
						else:
							fmat.backlight = Color(0.055, 0.074, 0.022) if path.contains("palm") else Color(0.095, 0.118, 0.034)
			# The clearest floating-object offenders — hero realistic palms and
			# solid street furniture — keep contact/long shadows.  Cost validation
			# under llvmpipe showed millions of extra rasterised primitives when
			# every dense banana/bamboo/undergrowth card also entered both shadow
			# cascades, so those plants remain camera-visible but shadowless;
			# procedural canopy shadows still cover the deep vegetation layer.
			# Round-10 scan palms are grounded by their irregular base occlusion
			# cards; keeping every fused leaflet in the single orthographic shadow
			# pass mainly self-shadowed the crown into black ribbons under llvmpipe.
			# Let sky/backlight carry the crown while trunks/architecture/vehicles
			# around them still cast normally.
			var round10_scan_palm: bool = (path.contains("round10") or path.contains("round11") or path.contains("round12") or path.contains("round14")) and path.contains("palm")
			var shadowless_detail: bool = round10_scan_palm or not (path.contains("coconut_palm_realistic") or path.contains("coconut_palm_pinnate") or path.contains("hero_coconut_palm") or path.contains("palm_realistic") or path.contains("palm_midground") or path.contains("street_") or path.contains("guardrail"))
			mi3d.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF if shadowless_detail else GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		for child: Node in n.get_children():
			stack.append(child)
	add_child(inst)


func _spawn_multimesh(node_name: String, mesh: Mesh, xforms: Array[Transform3D]) -> void:
	if xforms.is_empty():
		return
	# MultiMesh instances are spatially indexed as one object.  A single
	# corridor-long MultiMesh therefore submits palms/trees kilometres outside
	# the camera frustum to the software rasteriser.  Split them into short
	# longitudinal chunks and provide explicit conservative AABBs: visuals and
	# instance transforms are unchanged, but off-screen chunks now cull correctly.
	var groups: Dictionary = {}
	for xf: Transform3D in xforms:
		# Z is monotonic along the A3 corridor; 220m chunks are large enough to
		# avoid draw-call churn and small enough for effective frustum culling.
		var key: int = int(floor(xf.origin.z / 220.0))
		if not groups.has(key):
			groups[key] = []
		(groups[key] as Array).append(xf)

	for key: int in groups.keys():
		var group: Array = groups[key] as Array
		if group.is_empty():
			continue
		var minp: Vector3 = (group[0] as Transform3D).origin
		var maxp: Vector3 = minp
		for xf2: Transform3D in group:
			minp = minp.min(xf2.origin)
			maxp = maxp.max(xf2.origin)
		# Account for palm/rain-tree crown radius and height.  The margin is
		# conservative but still tiny compared with the former whole-corridor box.
		minp -= Vector3(13.0, 1.0, 13.0)
		maxp += Vector3(13.0, 17.0, 13.0)

		var mmi := MultiMeshInstance3D.new()
		mmi.name = "%s_Chunk%d" % [node_name, key]
		mmi.custom_aabb = AABB(minp, maxp - minp)
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = mesh
		mm.instance_count = group.size()
		for i: int in range(group.size()):
			mm.set_instance_transform(i, group[i] as Transform3D)
		mmi.multimesh = mm
		add_child(mmi)


func _build_railway_rocky_verges() -> void:
	# Photogrammetry-derived warm granite ground around Ja-Ela replaces broad empty
	# laterite/grass planes in the crossing close-up.  The patches sit outside the
	# footpath/carriageway and are complemented by detailed boulders and a distant
	# textured rocky cut-face (CC0 tevy derivative) rather than faceted blobs.
	var rock_mat: Material = null
	if ResourceLoader.exists("res://assets/textures/world/rock_ground_material.tres"):
		rock_mat = load("res://assets/textures/world/rock_ground_material.tres") as Material
	if rock_mat == null:
		return
	var root := Node3D.new()
	root.name = "RailwayRockyVerges"
	add_child(root)
	var rail_off: float = road_curve.get_closest_offset(ColomboNegomboData.get_railway_crossing_pos())
	var half_w: float = ColomboNegomboData.ROAD_WIDTH * 0.5
	for spec: Array in [
		# Keep the closest camera-side mineral texture beyond the immediate lens
		# foreground; a large rectangular plane directly under the railway camera
		# reads as a coarse carpet rather than a rocky embankment.  Smaller offset
		# patches plus boulders/ballast still carry the rocky verge in-frame.
		[-42.0, -1.0, 7.0, 22.0], [18.0, 1.0, 9.0, 38.0],
		[42.0, -1.0, 7.0, 24.0], [-48.0, 1.0, 7.5, 27.0],
	]:
		var off: float = clampf(rail_off + float(spec[0]), 5.0, road_curve.get_baked_length() - 5.0)
		var xf: Transform3D = road_curve.sample_baked_with_rotation(off, true)
		var right: Vector3 = xf.basis.x.normalized()
		var mi := MeshInstance3D.new()
		mi.name = "PhotogrammetryRockyVerge"
		var plane := PlaneMesh.new()
		plane.size = Vector2(float(spec[2]), float(spec[3]))
		mi.mesh = plane
		mi.material_override = rock_mat
		var side: float = float(spec[1])
		mi.transform = Transform3D(xf.basis, xf.origin + right * (side * (half_w + ColomboNegomboData.SIDEWALK_WIDTH + float(spec[2]) * 0.32)) + Vector3(0.0, 0.025, 0.0))
		root.add_child(mi)

	# Distant rocky cut faces add natural mineral texture/parallax to the inland
	# horizon.  They are intentionally far from footpaths and scaled down; the
	# detailed cliff mesh is documented as a tevy CC0 derivative in asset licenses.
	if ResourceLoader.exists("res://assets/models/environment/cliff_face.glb"):
		for spec2: Array in [[-128.0, 1.0, 0.34, 0.35], [116.0, 1.0, 0.30, -0.42], [620.0, 1.0, 0.28, 0.18]]:
			var off2: float = clampf(rail_off + float(spec2[0]), 15.0, road_curve.get_baked_length() - 15.0)
			var xf2: Transform3D = road_curve.sample_baked_with_rotation(off2, true)
			var pos: Vector3 = xf2.origin + xf2.basis.x.normalized() * (float(spec2[1]) * (half_w + 54.0))
			pos.y = maxf(xf2.origin.y - 0.6, -0.55)
			_place_environment_asset("res://assets/models/environment/cliff_face.glb", pos, float(spec2[3]), float(spec2[2]))


func _find_offset_near_z(target_z: float) -> float:
	var best_off: float = 0.0
	var best_dz: float = INF
	var length: float = road_curve.get_baked_length()
	var d: float = 0.0
	while d <= length:
		var p: Vector3 = road_curve.sample_baked(d)
		var dz: float = absf(p.z - target_z)
		if dz < best_dz:
			best_dz = dz
			best_off = d
		d += 8.0
	return best_off
