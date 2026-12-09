class_name TransStorm
extends Node3D
## A thunderstorm far off (the Unreal version's ALightningStorm): every 15-45 s lightning
## strikes 1.5-7 km away in a random direction: a flash in 2-4 pulses from a directional
## light high over the strike (it throws the trees' shadows away from it), the sky lighting
## up towards it (night_sky.gdshader's flash), a jagged bolt with a branch or three, and the
## thunder after the time sound takes to get here (capped at 9 s), quieter further off.
## The six clips, near to far, are made by tools/thunder_clips.py from the Unreal version's
## physical model; the storm plays one from the strike's third of the distance range.
## --stormhold=T strikes at T s, ahead and 2.5 km off, and holds the flash for 2 s (for screenshots).

const GAP := Vector2(15.0, 45.0)        # s between strikes
const FIRST := 6.0                      # s to the first
const DISTANCE := Vector2(1500.0, 7000.0)
const BOLT_HEIGHT := 2500.0             # m: the cloud base
const FLASH_ENERGY := 2.2
const FLASH_COLOR := Color(0.75, 0.82, 1.0)
const SPEED_OF_SOUND := 343.0
const MAX_DELAY := 9.0
const CLIPS := 6
const VOLUME := 1.0

var sky: ShaderMaterial
var _light := DirectionalLight3D.new()
var _bolt := MeshInstance3D.new()
var _player := AudioStreamPlayer.new()
var _clips: Array[AudioStream] = []
var _rng := RandomNumberGenerator.new()
var _clock := 0.0
var _next := FIRST
var _strike_at := -1e9
var _pulses: Array[Vector2] = []   # (start, length) s after the strike
var _dir := Vector3.UP             # towards the strike
var _thunder_at := -1.0
var _thunder_far := 0.0
var _thunder_gain := 1.0
var _hold_at := -1.0


func _init(sky_material: ShaderMaterial) -> void:
	sky = sky_material
	name = "Storm"


func _ready() -> void:
	_rng.randomize()
	_light.light_color = FLASH_COLOR
	_light.light_energy = 0.0
	_light.shadow_enabled = true
	_light.visible = false
	add_child(_light)
	var mat := ShaderMaterial.new()
	mat.shader = load("res://shaders/bolt.gdshader")
	_bolt.material_override = mat
	_bolt.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_bolt.visible = false
	add_child(_bolt)
	add_child(_player)
	for k in CLIPS:
		var s := _clip("res://assets/sounds/thunder_%d.ogg" % k)
		if s:
			_clips.append(s)
	for a in OS.get_cmdline_args() + OS.get_cmdline_user_args():
		if a.begins_with("--stormhold="):
			_hold_at = float(a.get_slice("=", 1))
			_next = _hold_at
	_set_flash(0.0)
	print("  storm: lightning every %d-%d s, %d thunder clips" % [GAP.x, GAP.y, _clips.size()])


## The imported clip, or the .ogg read directly when the import cache doesn't have it yet.
func _clip(path: String) -> AudioStream:
	if ResourceLoader.exists(path):
		return load(path)
	var file := ProjectSettings.globalize_path(path)
	return AudioStreamOggVorbis.load_from_file(file) if FileAccess.file_exists(file) else null


func _process(delta: float) -> void:
	_clock += delta
	var cam := get_viewport().get_camera_3d()
	var eye := cam.global_position if cam else Vector3.ZERO
	if _clock >= _next:
		var yaw := _rng.randf() * TAU
		var dist := _rng.randf_range(DISTANCE.x, DISTANCE.y)
		if _hold_at >= 0.0 and cam:   # the screenshot's strike: down the road, 2.5 km off
			var f := -cam.global_transform.basis.z
			yaw = atan2(f.z, f.x) + 0.04
			dist = 2500.0
		_strike(eye, yaw, dist)
	# the flash: each pulse rises at once and dies away over its length...
	var amount := 0.0
	var since := _clock - _strike_at
	for p in _pulses:
		var u := (since - p.x) / p.y
		if u >= 0.0 and u <= 1.0:
			amount = maxf(amount, (1.0 - u) * (1.0 - u))
	# ...then a faint afterglow in the clouds for a moment
	if not _pulses.is_empty():
		var after := since - (_pulses[-1].x + _pulses[-1].y)
		if after > 0.0 and after < 0.6:
			amount = maxf(amount, 0.12 * (1.0 - after / 0.6))
	if _hold_at >= 0.0 and since >= 0.0 and since < 2.0:
		amount = 1.0
	_light.light_energy = FLASH_ENERGY * amount
	_light.visible = amount > 0.001
	_bolt.visible = amount > 0.25
	_set_flash(amount)
	if _thunder_at > 0.0 and _clock >= _thunder_at:
		_thunder_at = -1.0
		if not _clips.is_empty():
			# near, middle and far thirds of the list: a crack close by, only the rumble far off
			var per := maxi(1, _clips.size() / 3)
			var third := mini(int(_thunder_far * 3.0), 2)
			_player.stream = _clips[mini(third * per + _rng.randi_range(0, per - 1), _clips.size() - 1)]
			_player.volume_db = linear_to_db(VOLUME * _thunder_gain)
			_player.pitch_scale = _rng.randf_range(0.94, 1.04)
			_player.play()


func _set_flash(amount: float) -> void:
	if sky:
		sky.set_shader_parameter("flash", amount)
		sky.set_shader_parameter("flash_dir", _dir)


func _strike(eye: Vector3, yaw: float, dist: float) -> void:
	var base := Vector3(eye.x + cos(yaw) * dist, 0.0, eye.z + sin(yaw) * dist)
	_dir = (base + Vector3(0.0, BOLT_HEIGHT * 0.5, 0.0) - eye).normalized()
	# the light comes from the strike, high up
	var from := Vector3(_dir.x, 0.0, _dir.z).normalized() + Vector3(0.0, 1.2, 0.0)
	_light.look_at_from_position(Vector3.ZERO, -from, Vector3.UP if absf(from.normalized().y) < 0.99 else Vector3.FORWARD)
	_build_bolt(base)
	_pulses.clear()
	var t := 0.0
	for _i in _rng.randi_range(2, 4):
		var length := _rng.randf_range(0.05, 0.14)
		_pulses.append(Vector2(t, length))
		t += length + _rng.randf_range(0.04, 0.18)
	_strike_at = _clock
	_thunder_at = _clock + minf(dist / SPEED_OF_SOUND, MAX_DELAY)
	_thunder_far = clampf((dist - DISTANCE.x) / (DISTANCE.y - DISTANCE.x), 0.0, 1.0)
	_thunder_gain = clampf(1.4 - _thunder_far, 0.35, 1.0)
	_next = _clock + _rng.randf_range(GAP.x, GAP.y)
	print("lightning %.1f km off, %d pulses, thunder in %.1f s" % [dist / 1000.0, _pulses.size(), _thunder_at - _clock])


## A jagged line from the cloud base to the ground, plus a branch or three, as thin boxes.
func _build_bolt(base: Vector3) -> void:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var top := base + Vector3(0.0, BOLT_HEIGHT, 0.0)
	_line(st, top, base, 16, BOLT_HEIGHT * 0.06, 9.0)
	for _b in _rng.randi_range(1, 3):
		var from := top.lerp(base, _rng.randf_range(0.15, 0.6))
		var to := from + Vector3(_rng.randf_range(-1.0, 1.0), -0.8, _rng.randf_range(-1.0, 1.0)) * BOLT_HEIGHT * 0.35
		_line(st, from, to, 7, BOLT_HEIGHT * 0.03, 4.5)
	_bolt.mesh = st.commit()


func _line(st: SurfaceTool, from: Vector3, to: Vector3, steps: int, wander: float, width: float) -> void:
	var a := from
	for k in range(1, steps + 1):
		var p := from.lerp(to, float(k) / steps)
		if k < steps:
			p += Vector3(_rng.randf_range(-wander, wander), 0.0, _rng.randf_range(-wander, wander))
		_box(st, a, p, width * 0.5)
		a = p


func _box(st: SurfaceTool, a: Vector3, b: Vector3, r: float) -> void:
	var d := (b - a).normalized()
	var u := d.cross(Vector3.RIGHT if absf(d.x) < 0.9 else Vector3.FORWARD).normalized() * r
	var v := d.cross(u).normalized() * r
	var ring := [u + v, u - v, -u - v, -u + v]
	for i in 4:
		var p0: Vector3 = ring[i]
		var p1: Vector3 = ring[(i + 1) % 4]
		for q: Vector3 in [a + p0, b + p0, b + p1, a + p0, b + p1, a + p1]:
			st.add_vertex(q)
