class_name EndlessLeaves
extends RefCounted
## Autumn leaves falling from the trees by the road. The scatter gives each autumn tree
## near the road (and, fewer, the dusk forest's rusty beeches) a handful of leaves
## (`add_tree`, on the tile's worker thread), each letting go somewhere in the crown in
## its colours; `node()` turns a tile's leaves into one MultiMesh flown on the GPU
## (leaf_fall.gdshader: a pendulum swing or an end-over-end tumble, drifting with the
## wind, round and round for ever). A leaf is a few triangles and the CPU never
## touches it again, so the cost is the vertex count: up to ~10,000 leaves a tile, drawn only
## within the shader's fade_end (75 m) of the camera.

const REACH := 45.0              # m from the road: further out they'd not be seen
const PER_TREE := 40             # leaves in the air at once, per tree by the road
const SIZE := Vector2(0.18, 0.28)    # m long: a big maple leaf, so it reads at riding speed
const STRIDE := 11               # floats per leaf: start, size, height, time, phase, kind, colour

static var _mesh: ArrayMesh
static var _mat: ShaderMaterial


## A tree at `pos` (its foot), crown scaled by `s` across and `sy` up, `rd` m from
## the road, leaves in the colours of `pal` ([dark, light]), `odds` of a full share.
static func add_tree(out: PackedFloat32Array, rng: RandomNumberGenerator, pos: Vector3, s: float, sy: float,
		rd: float, pal: Array, odds: float) -> void:
	var n := roundi(PER_TREE * odds * (1.0 - smoothstep(REACH * 0.5, REACH, rd)) * rng.randf_range(0.6, 1.4))
	var dark: Color = pal[0]
	var light: Color = pal[1]
	for _k in n:
		var a := rng.randf() * TAU
		var r := lerpf(0.35, 1.0, sqrt(rng.randf())) * 4.2 * s
		# from the crown's underside (TreeGen.BROADLEAF hangs from ~3 m to ~8 m): a leaf
		# higher up would fall its first metres hidden in the crown
		var y := rng.randf_range(2.8, 5.5) * sy
		var col := dark.lerp(light, rng.randf_range(0.25, 1.0))
		if rng.randf() < 0.15:
			col = col.lerp(Color(0.45, 0.30, 0.16), 0.6)   # a dry brown one
		var fall := y + 0.1
		var speed := rng.randf_range(0.8, 1.3)
		var kind := rng.randf()
		if kind > 0.7:
			speed *= 1.5   # tumblers drop faster
		out.append_array(PackedFloat32Array([pos.x + cos(a) * r, pos.y + y, pos.z + sin(a) * r,
			rng.randf_range(SIZE.x, SIZE.y), fall, fall / speed, rng.randf(), kind, col.r, col.g, col.b]))


## The tile's leaves as one MultiMeshInstance3D, or null.
static func node(leaves: PackedFloat32Array) -> MultiMeshInstance3D:
	var n := leaves.size() / STRIDE
	if n == 0:
		return null
	if _mesh == null:
		_mesh = _leaf_mesh()
		_mat = ShaderMaterial.new()
		_mat.shader = load("res://shaders/leaf_fall.gdshader")
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.use_colors = true
	mm.mesh = _mesh
	mm.instance_count = n
	var lo := Vector3(1e9, 1e9, 1e9)
	var hi := -lo
	for k in n:
		var i := k * STRIDE
		var c := Vector3(leaves[i], leaves[i + 1], leaves[i + 2])
		mm.set_instance_transform(k, Transform3D(Basis().scaled(Vector3.ONE * leaves[i + 3]), c))
		mm.set_instance_custom_data(k, Color(leaves[i + 4], leaves[i + 5], leaves[i + 6], leaves[i + 7]))
		mm.set_instance_color(k, Color(leaves[i + 8], leaves[i + 9], leaves[i + 10]))
		# the swing, and the wind's drift over the longest fall (~15 s at ~0.6 m/s)
		lo = lo.min(c - Vector3(10.0, leaves[i + 4] + 1.0, 10.0))
		hi = hi.max(c + Vector3(10.0, 1.0, 10.0))
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	mi.material_override = _mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.custom_aabb = AABB(lo, hi - lo)
	return mi


## One leaf, 1 m long along x, lying flat: a pointed oval folded a little along its
## midrib (so the light catches the two halves differently as it turns), with a stalk.
static func _leaf_mesh() -> ArrayMesh:
	var mb := MeshBuilder.new()
	var w := Color.WHITE
	var tip := mb.add(Vector3(0.5, 0.0, 0.0), Vector3.UP, w)
	var base := mb.add(Vector3(-0.42, 0.0, 0.0), Vector3.UP, w)
	var mid := mb.add(Vector3(0.0, 0.0, 0.0), Vector3.UP, w)
	for side: float in [-1.0, 1.0]:
		var n := Vector3(0.0, 1.0, -side * 0.35).normalized()
		var a := mb.add(Vector3(-0.2, 0.06, side * 0.26), n, w)
		var b := mb.add(Vector3(0.18, 0.06, side * 0.27), n, w)
		mb.tri(base, a, mid)
		mb.tri(a, b, mid)
		mb.tri(b, tip, mid)
	# the stalk
	var s0 := mb.add(Vector3(-0.42, 0.0, -0.03), Vector3.UP, w)
	var s1 := mb.add(Vector3(-0.62, 0.02, -0.02), Vector3.UP, w)
	var s2 := mb.add(Vector3(-0.62, 0.02, 0.02), Vector3.UP, w)
	var s3 := mb.add(Vector3(-0.42, 0.0, 0.03), Vector3.UP, w)
	mb.quad(s0, s1, s2, s3)
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = mb.verts
	arr[Mesh.ARRAY_NORMAL] = mb.normals
	arr[Mesh.ARRAY_COLOR] = mb.colors
	arr[Mesh.ARRAY_INDEX] = mb.indices
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	return m
