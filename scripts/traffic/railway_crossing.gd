class_name RailwayCrossing
extends Node3D

## Ja-Ela level crossing: red/white striped lowering barrier arms, flashing red
## warning lamps and an animated Sri Lankan train (locomotive + carriages).
## State machine: OPEN -> WARNING -> CLOSING -> CLOSED/TRAIN_PASSING -> OPENING -> OPEN.

enum XState { OPEN, WARNING, CLOSING, CLOSED, OPENING }

var curve_offset: float = 0.0
var state: int = XState.OPEN

var _timer: float = 0.0
var _barrier_left: Node3D
var _barrier_right: Node3D
var _lamp_a: MeshInstance3D
var _lamp_b: MeshInstance3D
var _train: Node3D
var _train_progress: float = 0.0
var _train_active: bool = false
var _open_time: float = 22.0
var warning_duration: float = 2.0
var closing_duration: float = 2.5
var train_start_offset: float = -62.0
var train_speed: float = 14.5
var _rail_dir: Vector3 = Vector3.RIGHT
var _road_right: Vector3 = Vector3.RIGHT
var _road_forward: Vector3 = Vector3.FORWARD
var _center: Vector3 = Vector3.ZERO


static func create_crossing(center_pos: Vector3, road_forward: Vector3, offset: float) -> RailwayCrossing:
	var xc := RailwayCrossing.new()
	xc.curve_offset = offset
	xc._center = center_pos
	xc.position = center_pos
	# Railway runs perpendicular to the road (Puttalam line)
	xc._road_right = Vector3(road_forward.z, 0.0, -road_forward.x).normalized()
	xc._road_forward = road_forward.normalized()
	xc._rail_dir = xc._road_right
	xc._build_geometry()
	return xc


func _build_geometry() -> void:
	var steel := StandardMaterial3D.new()
	steel.albedo_color = Color(0.22, 0.23, 0.26)
	steel.metallic = 0.7
	steel.roughness = 0.5

	# Barrier pivots on both sides of the road (both directions)
	for side: int in [-1, 1]:
		var pivot := Node3D.new()
		pivot.name = "BarrierPivot_%d" % side
		# Gate line sits several metres before the railhead on the evidence/approach
		# side instead of exactly through the locomotive body.  Real crossings use
		# this separation; it also keeps the striped booms readable against the
		# train rather than perfectly overlapping its yellow handrails.
		pivot.position = self._road_right * (side * 8.2) - self._road_forward * 3.55
		add_child(pivot)

		# Pivot post
		var post := MeshInstance3D.new()
		var pm := BoxMesh.new()
		pm.size = Vector3(0.34, 1.15, 0.34)
		post.mesh = pm
		post.material_override = steel
		post.position = Vector3(0.0, 0.57, 0.0)
		pivot.add_child(post)

		# Striped boom arm, rotates around pivot Z from vertical(open) to horizontal(closed)
		var arm_root := Node3D.new()
		arm_root.name = "BoomArm"
		arm_root.position = Vector3(0.0, 1.12, 0.0)
		pivot.add_child(arm_root)
		# Alternating solid red/white segments are used instead of relying only on
		# box UVs; this keeps the boom unmistakably striped from every gameplay
		# angle and at video resolution. The boom is deliberately a little stouter
		# than a thin prototype pole so the CLOSED state reads clearly on screen.
		var red_paint := StandardMaterial3D.new()
		red_paint.albedo_color = Color(0.88, 0.025, 0.025)
		red_paint.roughness = 0.38
		red_paint.emission_enabled = true
		red_paint.emission = Color(0.45, 0.0, 0.0)
		red_paint.emission_energy_multiplier = 0.30
		var white_paint := StandardMaterial3D.new()
		white_paint.albedo_color = Color(0.96, 0.95, 0.90)
		white_paint.roughness = 0.34
		# Reflective white tape retains a restrained warm return under the flashing
		# crossing lamps, so CLOSED remains legible at 720p without neon glow.
		white_paint.emission_enabled = true
		white_paint.emission = Color(0.30, 0.285, 0.24)
		white_paint.emission_energy_multiplier = 0.16
		var arm_length: float = 8.0
		var segment_count: int = 10
		for seg_idx: int in range(segment_count):
			var seg := MeshInstance3D.new()
			var sm := BoxMesh.new()
			var seg_len: float = arm_length / float(segment_count)
			sm.size = Vector3(0.23, seg_len + 0.024, 0.23)
			seg.mesh = sm
			seg.material_override = red_paint if seg_idx % 2 == 0 else white_paint
			seg.position = Vector3(0.0, (float(seg_idx) + 0.5) * seg_len, 0.0)
			arm_root.add_child(seg)
		# Red tip lamp/reflector at the free end of the boom.
		var tip := MeshInstance3D.new()
		var tm := SphereMesh.new()
		tm.radius = 0.14
		tm.height = 0.28
		tip.mesh = tm
		var tip_mat := StandardMaterial3D.new()
		tip_mat.albedo_color = Color(0.9, 0.02, 0.02)
		tip_mat.emission_enabled = true
		tip_mat.emission = Color(1.0, 0.02, 0.01)
		tip_mat.emission_energy_multiplier = 1.8
		tip.material_override = tip_mat
		tip.position = Vector3(0.0, arm_length + 0.05, 0.0)
		arm_root.add_child(tip)
		# Counterweight
		var cw := MeshInstance3D.new()
		var cm := BoxMesh.new()
		cm.size = Vector3(0.22, 0.5, 0.22)
		cw.mesh = cm
		cw.material_override = steel
		cw.position = Vector3(0.0, -0.3, 0.0)
		arm_root.add_child(cw)
		# Orient arm across the road: boom extends along -side road_right when horizontal.
		# Vertical axis of the boom mesh is Y; rotating pivot about Z-ish axis perpendicular to road.
		pivot.rotation.y = atan2(self._road_right.x * side, self._road_right.z * side) + PI * 0.5

		if side == -1:
			_barrier_left = arm_root
		else:
			_barrier_right = arm_root
		# Start fully open (vertical)
		arm_root.rotation.z = 0.0

	# Permanent engineered trackway: the detailed train no longer glides across
	# open grass/laterite.  The bed uses photogrammetric rock texture, individual
	# ballast stones, timber sleepers and polished steel rails extending well
	# beyond the cinematic frame in both directions.
	_build_permanent_trackway()
	_build_crossing_furniture()

	# Flashing warning lamps on a small post pair
	for side: int in [-1, 1]:
		var lamp_post := MeshInstance3D.new()
		var lp := CylinderMesh.new()
		lp.top_radius = 0.05
		lp.bottom_radius = 0.05
		lp.height = 2.6
		lamp_post.mesh = lp
		lamp_post.material_override = steel
		lamp_post.position = self._road_right * (side * 8.2) - self._road_forward * 3.55 + Vector3(0.0, 1.3, 0.9)
		add_child(lamp_post)
		for i: int in range(2):
			var lamp := MeshInstance3D.new()
			var lm := SphereMesh.new()
			lm.radius = 0.11
			lm.height = 0.22
			lamp.mesh = lm
			var lmat := StandardMaterial3D.new()
			lmat.albedo_color = Color(0.6, 0.05, 0.05)
			lmat.emission_enabled = true
			lmat.emission = Color(1.0, 0.08, 0.05)
			lmat.emission_energy_multiplier = 0.1
			lamp.material_override = lmat
			lamp.position = self._road_right * (side * 8.2) + Vector3((float(i) - 0.5) * 0.34, 2.55, 0.9)
			add_child(lamp)
			if side == -1 and i == 0:
				_lamp_a = lamp
			elif side == 1 and i == 0:
				_lamp_b = lamp

	_build_train()


func _build_permanent_trackway() -> void:
	var track_root := Node3D.new()
	track_root.name = "EngineeredBallastedTrackway"
	# Local +Z follows the rail corridor.  Individual children can therefore use
	# ordinary railway dimensions rather than world-axis guesses.
	track_root.transform = Transform3D(Basis.looking_at(-_rail_dir, Vector3.UP), Vector3.ZERO)
	add_child(track_root)
	_integrate_round8_track_detail(track_root)
	# The round-8 scan railway-node wrapper is intentionally not instanced at the
	# live crossing: its large station/canopy reference composition is not yet
	# registered reliably to the track/platform orientation and in validation it
	# formed a static wall across the crossing throat.  Small ballast/weed/grime
	# detail above remains; large scan architecture stays in the Fort frontage
	# where its orientation is verified.

	var ballast_mat: StandardMaterial3D = null
	if ResourceLoader.exists("res://assets/textures/world/rail_ballast_close_round12_material.tres"):
		# Round-10 angular crushed-ballast PBR: stronger aggregate normal/roughness
		# response and oil/grime breakup in the exact close crossing lens.
		ballast_mat = (load("res://assets/textures/world/rail_ballast_close_round12_material.tres") as StandardMaterial3D).duplicate() as StandardMaterial3D
	elif ResourceLoader.exists("res://assets/textures/world/ballast_stones_material.tres"):
		# Fallback round-4 coarse crushed-stone ballast.
		ballast_mat = (load("res://assets/textures/world/ballast_stones_material.tres") as StandardMaterial3D).duplicate() as StandardMaterial3D
	if ballast_mat == null:
		ballast_mat = StandardMaterial3D.new()
		if ResourceLoader.exists("res://assets/textures/world/rock_ground_albedo.png"):
			ballast_mat.albedo_texture = load("res://assets/textures/world/rock_ground_albedo.png") as Texture2D
		ballast_mat.uv1_scale = Vector3(2.8, 42.0, 1.0)
	ballast_mat.albedo_color = Color(0.92, 0.88, 0.82)
	ballast_mat.roughness = 0.94
	ballast_mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC

	# The bed is split at the carriageway.  Across the A3 itself the crossing is
	# paved nearly flush (the small embedded crossing strips are built with the
	# road); outside the carriageway it becomes normal raised ballasted track.
	for bed_side: float in [-1.0, 1.0]:
		var bed := MeshInstance3D.new()
		bed.name = "TexturedBallastBed"
		var bed_mesh := BoxMesh.new()
		bed_mesh.size = Vector3(4.7, 0.20, 45.0)
		bed.mesh = bed_mesh
		bed.material_override = ballast_mat
		bed.position = Vector3(0.0, 0.01, bed_side * 30.5)
		track_root.add_child(bed)

	# Timber sleepers, instanced along the full visible railway.
	var timber := StandardMaterial3D.new()
	timber.albedo_color = Color(0.20, 0.125, 0.070)
	timber.roughness = 0.88
	var sleeper_mesh := BoxMesh.new()
	sleeper_mesh.size = Vector3(2.35, 0.11, 0.22)
	sleeper_mesh.material = timber
	var sleeper_mmi := MultiMeshInstance3D.new()
	sleeper_mmi.name = "TrackSleepers"
	var sleeper_mm := MultiMesh.new()
	sleeper_mm.transform_format = MultiMesh.TRANSFORM_3D
	sleeper_mm.mesh = sleeper_mesh
	var sleeper_count: int = 132
	sleeper_mm.instance_count = sleeper_count
	for i: int in range(sleeper_count):
		var zz: float = -52.0 + float(i) * (104.0 / float(sleeper_count - 1))
		if absf(zz) < 8.0:
			# Leave the paved level-crossing throat clear; reflect would-be throat
			# sleepers outward so spacing remains continuous instead of stacking.
			zz = (16.0 - absf(zz)) * (1.0 if zz >= 0.0 else -1.0)
		var xf := Transform3D(Basis(Vector3.UP, (0.012 if i % 2 == 0 else -0.009)), Vector3(0.0, 0.15, zz))
		sleeper_mm.set_instance_transform(i, xf)
	sleeper_mmi.multimesh = sleeper_mm
	track_root.add_child(sleeper_mmi)

	# Sharp sunset-catching rail heads.  A darker lower web/base layer keeps the
	# section legible instead of reading as two floating chrome strips.
	var rail_shine := StandardMaterial3D.new()
	rail_shine.albedo_color = Color(0.43, 0.46, 0.49)
	rail_shine.metallic = 0.88
	rail_shine.roughness = 0.19
	var rail_dark := StandardMaterial3D.new()
	rail_dark.albedo_color = Color(0.095, 0.085, 0.075)
	rail_dark.metallic = 0.55
	rail_dark.roughness = 0.42
	for gx: float in [-0.75, 0.75]:
		for rail_side: float in [-1.0, 1.0]:
			var web := MeshInstance3D.new()
			var wm := BoxMesh.new()
			wm.size = Vector3(0.105, 0.17, 45.0)
			web.mesh = wm
			web.material_override = rail_dark
			web.position = Vector3(gx, 0.27, rail_side * 30.5)
			track_root.add_child(web)
			var head := MeshInstance3D.new()
			var hm := BoxMesh.new()
			hm.size = Vector3(0.145, 0.055, 45.0)
			head.mesh = hm
			head.material_override = rail_shine
			head.position = Vector3(gx, 0.375, rail_side * 30.5)
			track_root.add_child(head)
		# Flush continuation across the paved crossing throat: only a few
		# millimetres of polished rail crown show above the asphalt/concrete.
		var flush_head := MeshInstance3D.new()
		var fm := BoxMesh.new()
		fm.size = Vector3(0.13, 0.025, 16.5)
		flush_head.mesh = fm
		flush_head.material_override = rail_shine
		flush_head.position = Vector3(gx, 0.055, 0.0)
		track_root.add_child(flush_head)

	# Irregular physical ballast stones concentrated along shoulders of the bed.
	# They are tiny in frame but break the perfectly smooth textured box edge.
	var stone_mat := StandardMaterial3D.new()
	stone_mat.vertex_color_use_as_albedo = true
	stone_mat.roughness = 0.96
	var stone_mesh := BoxMesh.new()
	stone_mesh.size = Vector3.ONE
	stone_mesh.material = stone_mat
	var stones := MultiMeshInstance3D.new()
	stones.name = "BallastStoneInstances"
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = stone_mesh
	var count: int = 170
	mm.instance_count = count
	var rng := RandomNumberGenerator.new()
	rng.seed = 90210
	for i: int in range(count):
		var side_band: float = -1.0 if i % 2 == 0 else 1.0
		var x: float = side_band * rng.randf_range(1.28, 2.10) + rng.randf_range(-0.12, 0.12)
		var z: float = rng.randf_range(-52.0, 52.0)
		if absf(z) < 8.3:
			z = (8.3 + rng.randf_range(0.0, 4.0)) * (1.0 if z >= 0.0 else -1.0)
		var sc := Vector3(rng.randf_range(0.065, 0.15), rng.randf_range(0.035, 0.085), rng.randf_range(0.065, 0.16))
		var b := Basis(Vector3.UP, rng.randf_range(0.0, TAU)).scaled(sc)
		mm.set_instance_transform(i, Transform3D(b, Vector3(x, 0.18, z)))
		var v: float = rng.randf_range(0.34, 0.56)
		mm.set_instance_color(i, Color(v, v * rng.randf_range(0.90, 1.04), v * rng.randf_range(0.82, 0.98)))
	stones.multimesh = mm
	track_root.add_child(stones)


func _integrate_round8_track_detail(track_root: Node3D) -> void:
	# Close ballast/weed/oil detail authored for this crossing.  The source strips
	# are 4m long along local X, so they are yawed a quarter turn to follow the
	# track-root longitudinal Z axis.  They remain outside the running rails in
	# the paved throat and never alter train movement, collision or barrier logic.
	if track_root == null:
		return
	var specs: Array[Array] = [
		# file, x lateral, z along track, yaw jitter, scale
		["rail_ballast_detail_strip_round8.glb", -1.28, -19.5, -0.025, 1.00],
		["rail_ballast_detail_strip_round8.glb", 1.28, -15.4, 0.020, 0.96],
		["rail_ballast_detail_strip_round8.glb", -1.28, 14.8, 0.018, 0.98],
		["rail_ballast_detail_strip_round8.glb", 1.28, 19.2, -0.022, 1.02],
		["rail_ballast_oil_grime_strip_round8.glb", 0.0, -12.0, 0.012, 1.00],
		["rail_ballast_oil_grime_strip_round8.glb", 0.0, 12.2, -0.014, 0.97],
		["rail_verge_weed_strip_round8.glb", -2.30, -17.1, 0.045, 1.04],
		["rail_verge_weed_strip_round8.glb", 2.28, 17.4, -0.040, 0.98],
	]
	for spec: Array in specs:
		var path: String = "res://assets/models/environment/" + str(spec[0])
		if not ResourceLoader.exists(path):
			continue
		var packed: PackedScene = load(path) as PackedScene
		if packed == null:
			continue
		var detail: Node3D = packed.instantiate() as Node3D
		if detail == null:
			continue
		detail.name = "Round8" + str(spec[0]).get_basename().capitalize().replace(" ", "")
		detail.position = Vector3(float(spec[1]), 0.035, float(spec[2]))
		detail.rotation.y = PI * 0.5 + float(spec[3])
		detail.scale = Vector3.ONE * float(spec[4])
		track_root.add_child(detail)

	# Round-10 hero-track detail: continuous overlapping/flipped angular-ballast
	# and embankment-ecology modules in the only close railway lens.  The modules
	# are solid narrow geometry rather than alpha-card grass, so the verge cannot
	# mip into the black rectangular fragments criticised in earlier rounds.
	var rng10 := RandomNumberGenerator.new()
	rng10.seed = 187322
	for zi10: int in range(-12, 13):
		var z10: float = float(zi10) * 3.78 + rng10.randf_range(-0.22, 0.22)
		# Keep the paved crossing throat flush; ballast macro stones resume just
		# beyond the carriageway, while ecology rows may continue farther out.
		if absf(z10) > 8.4 and absf(z10) < 25.5:
			for xb10: float in [-1.28, 1.28]:
				_add_track_detail_instance(
					track_root,
					"rail_ballast_macro_detail_strip_round10_joined.glb",
					xb10 + rng10.randf_range(-0.055, 0.055),
					z10,
					PI * 0.5 + (PI if zi10 % 2 == 0 else 0.0) + rng10.randf_range(-0.035, 0.035),
					rng10.randf_range(0.94, 1.04)
				)
		for xe10: float in [-2.38, 2.38]:
			if (zi10 + int(xe10)) % 2 == 0 or absf(z10) < 32.0:
				_add_track_detail_instance(
					track_root,
					"rail_embankment_ecology_strip_round10_joined.glb",
					xe10 + rng10.randf_range(-0.09, 0.09),
					z10 + (1.82 if xe10 > 0.0 else -0.35),
					PI * 0.5 + (0.0 if zi10 % 2 == 0 else PI) + rng10.randf_range(-0.07, 0.07),
					rng10.randf_range(0.88, 1.06)
				)


func _add_track_detail_instance(track_root: Node3D, file_name: String, x_pos: float, z_pos: float, yaw: float, scale_v: float) -> void:
	var path: String = "res://assets/models/environment/" + file_name
	if track_root == null or not ResourceLoader.exists(path):
		return
	var packed: PackedScene = load(path) as PackedScene
	if packed == null:
		return
	var inst: Node3D = packed.instantiate() as Node3D
	if inst == null:
		return
	inst.name = "Round10" + file_name.get_basename().capitalize().replace(" ", "")
	inst.position = Vector3(x_pos, 0.040, z_pos)
	inst.rotation.y = yaw
	inst.scale = Vector3.ONE * scale_v
	# Dense strip modules are near-camera microdetail.  Cull the far tails and
	# keep them out of the single close orthographic sun-shadow pass; their role
	# is texture/grain and edge breakup, not casting kilometres of additional
	# vegetation shadow into the software rasteriser.  Rails, train, posts and
	# vehicles still cast.
	var detail_stack: Array[Node] = [inst]
	while not detail_stack.is_empty():
		var dn: Node = detail_stack.pop_back()
		if dn is MeshInstance3D:
			var dmi: MeshInstance3D = dn as MeshInstance3D
			dmi.visibility_range_end = 58.0
			dmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		for dc: Node in dn.get_children():
			detail_stack.append(dc)
	track_root.add_child(inst)



func _build_crossing_furniture() -> void:
	# Crossbuck warning signs and roadside utility drops make the crossing read
	# as inhabited infrastructure in the road-level evidence composition.
	var post_mat := StandardMaterial3D.new()
	post_mat.albedo_color = Color(0.28, 0.30, 0.31)
	post_mat.metallic = 0.48
	post_mat.roughness = 0.43
	var cross_white := StandardMaterial3D.new()
	cross_white.albedo_color = Color(0.78, 0.77, 0.70)
	cross_white.roughness = 0.46
	cross_white.metallic = 0.10
	var cross_red := StandardMaterial3D.new()
	cross_red.albedo_color = Color(0.58, 0.025, 0.018)
	cross_red.roughness = 0.42
	for side: float in [-1.0, 1.0]:
		var root := Node3D.new()
		root.name = "RailwayCrossbuck"
		root.position = _road_right * (side * 7.7) + Vector3(0.0, 0.0, 2.65 * side)
		root.rotation.y = atan2(_road_right.x, _road_right.z) + (PI if side < 0.0 else 0.0)
		add_child(root)
		_add_local_box(root, Vector3(0.0, 1.55, 0.0), Vector3(0.12, 3.1, 0.12), post_mat)
		for rot_sign: float in [-1.0, 1.0]:
			var blade := _add_local_box(root, Vector3(0.0, 2.85, 0.0), Vector3(0.13, 1.45, 0.075), cross_white)
			blade.rotation.z = rot_sign * PI * 0.25
			# Small red reflective end caps physically explain the high-visibility
			# crossing crossbuck without resorting to a floating game beacon.
			for end_y: float in [-0.59, 0.59]:
				_add_local_box(blade, Vector3(0.0, end_y, 0.043), Vector3(0.16, 0.11, 0.025), cross_red)

	# Utility poles/cable spans beside the crossing corridor.  They remain far
	# enough from the track and road to be purely visual dressing.
	var wire_mat := StandardMaterial3D.new()
	wire_mat.albedo_color = Color(0.018, 0.020, 0.021)
	wire_mat.metallic = 0.38
	wire_mat.roughness = 0.50
	var road_dir: Vector3 = _road_right.cross(Vector3.UP).normalized()
	var wire_basis := Basis.looking_at(-road_dir, Vector3.UP)
	for side2: float in [-1.0, 1.0]:
		# road_right at Ja-Ela points towards negative-X coastal/western ground,
		# so the positive side is the camera-side western verge and the negative
		# side is inland/east.
		var side_label: String = "East" if side2 < 0.0 else "West"
		for along: float in [-26.0, 25.0]:
			var along_label: String = "North" if along > 0.0 else "South"
			var base: Vector3 = _road_right * (side2 * 10.8) + road_dir * along
			var pole := _add_local_box(self, base + Vector3(0.0, 3.05, 0.0), Vector3(0.14, 6.1, 0.14), post_mat)
			pole.name = "UtilityPole_%s_%s" % [side_label, along_label]
			var crossarm := _add_local_box(self, base + Vector3(0.0, 5.72, 0.0), Vector3(1.35, 0.09, 0.09), post_mat)
			crossarm.name = "UtilityCrossarm_%s_%s" % [side_label, along_label]
		for wire_y: float in [5.62, 5.91]:
			var wire := MeshInstance3D.new()
			wire.name = "UtilityWire_%s_%d" % [side_label, int(wire_y * 100.0)]
			var wm := BoxMesh.new()
			wm.size = Vector3(0.025, 0.025, 51.0)
			wire.mesh = wm
			wire.material_override = wire_mat
			wire.transform = Transform3D(wire_basis, _road_right * (side2 * 10.8) + Vector3(0.0, wire_y, 0.0))
			add_child(wire)


func _add_train_contact_strips(train_part: Node3D) -> void:
	# Persistent wheel/rail local occlusion for the detailed consist.  Round-14
	# uses discrete pressure-shaped bogie patches rather than a continuous dark
	# rail strip: two patches per vehicle sit at the real truck/wheelset zones and
	# move with the train, while the weak oily film still bridges the rail seat.
	var round14_path := "res://assets/models/environment/train_bogie_pressure_contact_round14.glb"
	if train_part != null and ResourceLoader.exists(round14_path):
		var round14_packed: PackedScene = load(round14_path) as PackedScene
		if round14_packed != null:
			for bogie_z: float in [-6.35, 6.35]:
				var bogie_contact: Node3D = round14_packed.instantiate() as Node3D
				if bogie_contact == null:
					continue
				bogie_contact.name = "TrainBogiePressureContact"
				bogie_contact.rotation.y = PI * 0.5
				bogie_contact.position = Vector3(0.0, 0.392, bogie_z)
				train_part.add_child(bogie_contact)
			return
	# Fallback continuous/narrow procedural alpha strips stay centred on the two
	# wheel lines for older generated assets if the round-14 receiver is missing.
	var path := "res://assets/models/environment/train_rail_pressure_contact_card_round12.glb"
	if not ResourceLoader.exists(path):
		path = "res://assets/models/environment/train_bogie_contact_shadow_strip_round8.glb"
	if not ResourceLoader.exists(path):
		path = "res://assets/models/environment/train_wheel_contact_shadow_strip_round7.glb"
	if train_part == null or not ResourceLoader.exists(path):
		return
	var packed: PackedScene = load(path) as PackedScene
	if packed == null:
		return
	for wheel_x: float in [-0.74, 0.74]:
		var strip: Node3D = packed.instantiate() as Node3D
		if strip == null:
			continue
		strip.name = "TrainWheelContactShadow"
		strip.rotation.y = PI * 0.5
		strip.position = Vector3(wheel_x, 0.395, 0.0)
		strip.scale = Vector3(1.28, 1.0, 0.82)
		train_part.add_child(strip)


func _apply_detailed_train_readability(node: Node, is_locomotive: bool) -> void:
	# Round-11 train GLBs bake the exposure-safe weathered albedo, roughness,
	# glazing, panel/underbody grime and dielectric response directly into the
	# assets.  In particular the old metro-car emissive bounce is no longer
	# reintroduced here: it washed pale sidewalls into flat extrusions under the
	# sunset rig and fought the corrected scan materials.
	if is_locomotive or node == null or node.get_node_or_null("MetroPanelReadability") != null:
		return
	# The metro scan's large pale side island is physically plausible paint, but
	# at the crossing camera distance its true panel gaps minify away in GL.  Add
	# very thin physical seam/grime geometry rather than multiplying the corrected
	# scan albedo: these are the recessed panel joints and lower dirt receiver
	# that a real welded passenger car exterior visibly has.
	var detail_root := Node3D.new()
	detail_root.name = "MetroPanelReadability"
	var seam_mat := StandardMaterial3D.new()
	seam_mat.albedo_color = Color(0.075, 0.070, 0.062, 1.0)
	seam_mat.roughness = 0.90
	seam_mat.metallic = 0.0
	var grime_mat := StandardMaterial3D.new()
	grime_mat.albedo_color = Color(0.115, 0.095, 0.068, 0.34)
	grime_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	grime_mat.roughness = 0.96
	grime_mat.metallic = 0.0
	for side_x: float in [-1.431, 1.431]:
		for y_spec: Array in [[1.035, 0.020], [2.905, 0.016]]:
			var seam := MeshInstance3D.new()
			var seam_mesh := BoxMesh.new()
			seam_mesh.size = Vector3(0.012, float(y_spec[1]), 18.25)
			seam.mesh = seam_mesh
			seam.material_override = seam_mat
			seam.position = Vector3(side_x, float(y_spec[0]), 0.0)
			detail_root.add_child(seam)
		var grime := MeshInstance3D.new()
		var grime_mesh := BoxMesh.new()
		# Broken visually by the bogies/underframe already present in the scan;
		# its low alpha and narrow height prevent a painted black band read.
		grime_mesh.size = Vector3(0.010, 0.115, 17.65)
		grime.mesh = grime_mesh
		grime.material_override = grime_mat
		grime.position = Vector3(side_x, 0.735, 0.0)
		detail_root.add_child(grime)
	node.add_child(detail_root)


func _apply_metro_car_bounce_recursive(node: Node) -> void:
	if node is MeshInstance3D:
		var mi := node as MeshInstance3D
		var base_material: Material = mi.material_override
		if base_material == null and mi.mesh != null and mi.mesh.get_surface_count() > 0:
			base_material = mi.mesh.surface_get_material(0)
		if base_material is StandardMaterial3D:
			var mat := (base_material as StandardMaterial3D).duplicate() as StandardMaterial3D
			if mat.emission_texture != null:
				# Restore the intended low-level metro-car bounce factor lost by the
				# importer; pale car paint needs only a small lift.  No albedo texture
				# is substituted and the locomotive never enters this path.
				mat.emission = Color(1.0, 0.95, 0.86)
				mat.emission_energy_multiplier = 0.075
			mi.material_override = mat
	for child: Node in node.get_children():
		_apply_metro_car_bounce_recursive(child)


func _add_local_box(parent: Node3D, local_pos: Vector3, size: Vector3, mat: Material) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	var bm := BoxMesh.new()
	bm.size = size
	mi.mesh = bm
	mi.material_override = mat
	mi.position = local_pos
	parent.add_child(mi)
	return mi


func _build_train() -> void:
	_train = Node3D.new()
	_train.name = "SriLankanTrain"
	add_child(_train)

	# Prefer the detailed CC0 LOD0 diesel/metro train generated by
	# tools/build_train_assets.py.  The procedural consist below remains as a
	# fallback only if those runtime GLBs are unavailable.
	var loco_path := "res://assets/models/train/diesel_locomotive.glb"
	var car_path := "res://assets/models/train/metro_train_car.glb"
	if ResourceLoader.exists(loco_path) and ResourceLoader.exists(car_path):
		var loco_scene := load(loco_path) as PackedScene
		var car_scene := load(car_path) as PackedScene
		if loco_scene != null and car_scene != null:
			var travel_basis := Basis.looking_at(-_rail_dir, Vector3.UP)
			for car: int in range(3):
				var packed: PackedScene = loco_scene if car == 0 else car_scene
				var detailed: Node3D = packed.instantiate() as Node3D
				detailed.name = "DetailedLocomotive" if car == 0 else "DetailedCarriage_%d" % car
				# Positive rail-direction offsets place following cars behind the
				# locomotive while the complete consist travels toward -_rail_dir.
				detailed.position = _rail_dir * (float(car) * 20.35)
				detailed.basis = travel_basis
				_apply_detailed_train_readability(detailed, car == 0)
				_add_train_contact_strips(detailed)
				_train.add_child(detailed)
			_train.visible = false
			return

	var blue := StandardMaterial3D.new()
	blue.albedo_color = Color(0.06, 0.22, 0.55)
	blue.metallic = 0.3
	blue.roughness = 0.45
	var white := StandardMaterial3D.new()
	white.albedo_color = Color(0.92, 0.93, 0.95)
	white.roughness = 0.5
	var red := StandardMaterial3D.new()
	red.albedo_color = Color(0.75, 0.08, 0.10)
	red.roughness = 0.5
	var dark := StandardMaterial3D.new()
	dark.albedo_color = Color(0.10, 0.10, 0.12)
	dark.roughness = 0.7
	var glass := StandardMaterial3D.new()
	glass.albedo_color = Color(0.08, 0.14, 0.20)
	glass.metallic = 0.6
	glass.roughness = 0.15

	# Locomotive + 3 carriages aligned along rail dir
	var rail_basis := Basis.looking_at(_rail_dir, Vector3.UP)
	for car: int in range(4):
		var car_root := Node3D.new()
		car_root.name = "Locomotive" if car == 0 else "Carriage_%d" % car
		car_root.position = _rail_dir * (float(car) * 13.4)
		car_root.basis = rail_basis
		_train.add_child(car_root)

		var body := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(2.9, 2.7, 12.6)
		body.mesh = bm
		body.material_override = blue if car == 0 else white
		body.position = Vector3(0.0, 2.1, 0.0)
		car_root.add_child(body)

		# Livery stripe
		var stripe := MeshInstance3D.new()
		var sm := BoxMesh.new()
		sm.size = Vector3(2.94, 0.5, 12.64)
		stripe.mesh = sm
		stripe.material_override = red if car == 0 else blue
		stripe.position = Vector3(0.0, 1.65, 0.0)
		car_root.add_child(stripe)

		# Window band
		var win := MeshInstance3D.new()
		var wm := BoxMesh.new()
		wm.size = Vector3(2.95, 0.75, 11.6)
		win.mesh = wm
		win.material_override = glass
		win.position = Vector3(0.0, 2.75, 0.0)
		car_root.add_child(win)

		# Roof
		var roof := MeshInstance3D.new()
		var rm := BoxMesh.new()
		rm.size = Vector3(2.8, 0.28, 12.4)
		roof.mesh = rm
		roof.material_override = dark
		roof.position = Vector3(0.0, 3.55, 0.0)
		car_root.add_child(roof)

		# Bogies + wheels
		for bogie_z: float in [-4.2, 4.2]:
			var bogie := MeshInstance3D.new()
			var bg := BoxMesh.new()
			bg.size = Vector3(2.2, 0.5, 2.6)
			bogie.mesh = bg
			bogie.material_override = dark
			bogie.position = Vector3(0.0, 0.55, bogie_z)
			car_root.add_child(bogie)
			for wx: float in [-0.95, 0.95]:
				for wz: float in [-0.9, 0.9]:
					var wheel := MeshInstance3D.new()
					var wmsh := CylinderMesh.new()
					wmsh.top_radius = 0.42
					wmsh.bottom_radius = 0.42
					wmsh.height = 0.16
					wmsh.radial_segments = 12
					wheel.mesh = wmsh
					wheel.material_override = dark
					wheel.rotation.z = PI * 0.5
					wheel.position = Vector3(wx, 0.42, bogie_z + wz)
					car_root.add_child(wheel)

		# Headlight on locomotive front
		if car == 0:
			var head := MeshInstance3D.new()
			var hm := SphereMesh.new()
			hm.radius = 0.16
			hm.height = 0.32
			head.mesh = hm
			var hmat := StandardMaterial3D.new()
			hmat.emission_enabled = true
			hmat.emission = Color(1.0, 0.95, 0.8)
			hmat.emission_energy_multiplier = 4.0
			head.material_override = hmat
			head.position = Vector3(0.0, 1.6, -6.4)
			car_root.add_child(head)

	_train.visible = false
	# Rotate the whole train consist so it travels along _rail_dir; car offsets already along rail.


func _process(delta: float) -> void:
	_timer += delta
	match state:
		XState.OPEN:
			if _timer >= _open_time:
				state = XState.WARNING
				_timer = 0.0
		XState.WARNING:
			_update_lamps(true)
			if _timer >= warning_duration:
				state = XState.CLOSING
				_timer = 0.0
		XState.CLOSING:
			_update_lamps(true)
			var t: float = clampf(_timer / closing_duration, 0.0, 1.0)
			_set_barrier_angle(t)
			if t >= 1.0:
				state = XState.CLOSED
				_timer = 0.0
				_start_train()
		XState.CLOSED:
			_update_lamps(true)
			_update_train(delta)
			if _timer >= 9.5:
				state = XState.OPENING
				_timer = 0.0
		XState.OPENING:
			_update_lamps(false)
			var t: float = clampf(_timer / 2.5, 0.0, 1.0)
			_set_barrier_angle(1.0 - t)
			if t >= 1.0:
				state = XState.OPEN
				_timer = 0.0


func _set_barrier_angle(t: float) -> void:
	# t=0 -> vertical (open), t=1 -> horizontal (closed); rotate about local Z
	var angle: float = -t * PI * 0.5
	if is_instance_valid(_barrier_left):
		_barrier_left.rotation.z = angle
	if is_instance_valid(_barrier_right):
		_barrier_right.rotation.z = angle


func _update_lamps(active: bool) -> void:
	var flash_on: bool = active and fmod(_timer * 2.2, 2.0) < 1.0
	for pair: Array in [[_lamp_a, flash_on], [_lamp_b, active and not flash_on]]:
		var lamp: MeshInstance3D = pair[0] as MeshInstance3D
		if lamp != null and is_instance_valid(lamp):
			var mat: Material = lamp.material_override
			if mat is StandardMaterial3D:
				(mat as StandardMaterial3D).emission_energy_multiplier = 4.2 if bool(pair[1]) else 0.08


func _start_train() -> void:
	_train_active = true
	_train.visible = true
	_train_progress = 0.0


func _update_train(delta: float) -> void:
	if not _train_active:
		return
	# Train sweeps across the road perpendicular; total travel ~110m over ~8s
	_train_progress += delta * train_speed
	var travel: float = train_start_offset + _train_progress
	# Move the whole consist opposite to its car-offset direction so loco leads
	_train.position = -_rail_dir * travel
	_train.position.y = 0.0
	if _train_progress > 130.0:
		_train_active = false
		_train.visible = false


func force_warning_sequence() -> void:
	# Recording/debug hook: restart a complete WARNING -> CLOSING -> CLOSED
	# sequence deterministically, with booms initially vertical and no stale train
	# transform/visibility from a prior cycle.
	state = XState.WARNING
	_timer = 0.0
	_train_active = false
	_train_progress = 0.0
	if is_instance_valid(_train):
		_train.visible = false
	_set_barrier_angle(0.0)
	_update_lamps(true)


func is_blocking() -> bool:
	return state == XState.CLOSING or state == XState.CLOSED or (state == XState.WARNING and _timer > warning_duration * 0.5)


func is_closed_or_closing() -> bool:
	return is_blocking()
