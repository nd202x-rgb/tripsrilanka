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
var _center: Vector3 = Vector3.ZERO


static func create_crossing(center_pos: Vector3, road_forward: Vector3, offset: float) -> RailwayCrossing:
	var xc := RailwayCrossing.new()
	xc.curve_offset = offset
	xc._center = center_pos
	xc.position = center_pos
	# Railway runs perpendicular to the road (Puttalam line)
	xc._road_right = Vector3(road_forward.z, 0.0, -road_forward.x).normalized()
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
		pivot.position = self._road_right * (side * 8.2) + Vector3(0.0, 0.0, 0.0)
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
		arm_root.position = Vector3(0.0, 1.05, 0.0)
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
		red_paint.emission_energy_multiplier = 0.16
		var white_paint := StandardMaterial3D.new()
		white_paint.albedo_color = Color(0.96, 0.95, 0.90)
		white_paint.roughness = 0.34
		var arm_length: float = 8.0
		var segment_count: int = 10
		for seg_idx: int in range(segment_count):
			var seg := MeshInstance3D.new()
			var sm := BoxMesh.new()
			var seg_len: float = arm_length / float(segment_count)
			sm.size = Vector3(0.18, seg_len + 0.018, 0.18)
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

	# Flashing warning lamps on a small post pair
	for side: int in [-1, 1]:
		var lamp_post := MeshInstance3D.new()
		var lp := CylinderMesh.new()
		lp.top_radius = 0.05
		lp.bottom_radius = 0.05
		lp.height = 2.6
		lamp_post.mesh = lp
		lamp_post.material_override = steel
		lamp_post.position = self._road_right * (side * 8.2) + Vector3(0.0, 1.3, 0.9)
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
