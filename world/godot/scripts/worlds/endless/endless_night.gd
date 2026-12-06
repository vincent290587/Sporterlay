class_name EndlessNight
extends Node3D
## The dusk forest's fire and bats, like Transylvania's (TransTorches, TransBats).
##
## Torches stand in pairs along the road there and their flames are drawn with the
## tile's props (EndlessKit "torch" and "flame"); each tile hands its fires over here
## (`add`, `drop`), and a fixed pool of OmniLight3Ds follows the nearest ones, fading
## in and out by distance, with a flicker each. The cost stays the same however many
## torches there are.
##
## Bats: each tile's scatter works out groups low over the road and big flocks
## hunting over the trees (`bats` in the tile: centre, size, orbit), and `bat_node()`
## turns them into one MultiMesh flown on the GPU like Transylvania's life-size bats
## (bat_hunt.gdshader: fast loops and figures of eight round a drifting point, banked
## into the turns, a flutter on top).

const POOL := 12             # lights in the pool
const SHADOWED := 2          # the nearest this many cast shadows
const LIGHT_REACH := 80.0
const LIGHT_FADE := 25.0
const FIRE_COLOR := Color(1.0, 0.52, 0.2)
const BAT_SPAN := Vector2(0.25, 0.45)   # m wingspan, life size
const BAT_MESH_SPAN := 1.5              # m across, TransBats._mesh()

var _fires := {}             # tile key -> PackedVector3Array of flame positions
var _lights: Array[OmniLight3D] = []
var _time := 0.0
var _bat_mat: ShaderMaterial
var _bat_mesh: ArrayMesh


func _ready() -> void:
	for i in POOL:
		var l := OmniLight3D.new()
		l.light_color = FIRE_COLOR
		l.omni_range = 16.0
		l.omni_attenuation = 1.3
		l.shadow_enabled = i < SHADOWED
		l.visible = false
		add_child(l)
		_lights.append(l)
	_bat_mat = ShaderMaterial.new()
	_bat_mat.shader = load("res://shaders/bat_hunt.gdshader")
	_bat_mesh = TransBats._mesh()


func add(key: Vector3i, fires: PackedVector3Array) -> void:
	if not fires.is_empty():
		_fires[key] = fires


func drop(key: Vector3i) -> void:
	_fires.erase(key)


## The tile's bats ([centre, scale, Color(radius, angular speed, height, phase)] as 8
## floats each) as one MultiMeshInstance3D, or null.
func bat_node(bats: PackedFloat32Array) -> MultiMeshInstance3D:
	var n := bats.size() / 8
	if n == 0:
		return null
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = _bat_mesh
	mm.instance_count = n
	var lo := Vector3(1e9, 1e9, 1e9)
	var hi := -lo
	for k in n:
		var c := Vector3(bats[k * 8], bats[k * 8 + 1], bats[k * 8 + 2])
		mm.set_instance_transform(k, Transform3D(Basis().scaled(Vector3.ONE * bats[k * 8 + 3]), c))
		mm.set_instance_custom_data(k, Color(bats[k * 8 + 4], bats[k * 8 + 5], bats[k * 8 + 6], bats[k * 8 + 7]))
		# the drifting circle plus a hunting loop of up to 7.5 m
		var reach := bats[k * 8 + 4] + 9.0
		lo = lo.min(c - Vector3(reach, 4.0, reach))
		hi = hi.max(c + Vector3(reach, bats[k * 8 + 6] + 4.0, reach))
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	mi.material_override = _bat_mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	# the shader flies them off their centres: the box must hold the whole orbits
	mi.custom_aabb = AABB(lo, hi - lo)
	mi.visibility_range_end = 220.0   # 35 cm across: a dot well before this
	return mi


## Every frame: the pool's lights go to the nearest fires, nearest first (so they keep
## the shadows), each with its own flicker.
func _process(delta: float) -> void:
	_time += delta
	var cam := get_viewport().get_camera_3d()
	if cam == null:
		return
	var eye := cam.global_position
	var reach2 := LIGHT_REACH * LIGHT_REACH
	var near := []
	for key: Vector3i in _fires:
		var list: PackedVector3Array = _fires[key]
		for f: Vector3 in list:
			var d2 := f.distance_squared_to(eye)
			if d2 < reach2:
				near.append([d2, f])
	near.sort_custom(func(a: Array, b: Array) -> bool: return a[0] < b[0])
	for k in POOL:
		var l := _lights[k]
		if k >= near.size():
			l.visible = false
			continue
		var f: Vector3 = near[k][1]
		var d := sqrt(float(near[k][0]))
		var i := f.x * 0.37 + f.z * 0.11
		var flick := 0.82 + 0.12 * sin(_time * 9.0 + i) * sin(_time * 4.3 + i * 0.7) + 0.06 * sin(_time * 17.0 + i * 2.1)
		l.visible = true
		l.position = f
		l.light_energy = 3.0 * flick * (1.0 - smoothstep(LIGHT_REACH - LIGHT_FADE, LIGHT_REACH, d))
