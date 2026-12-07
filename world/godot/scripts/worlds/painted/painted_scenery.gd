class_name PaintedScenery
extends RefCounted
## Puts Painted Fields together: the painted ground, the road, grass tufts, chunky rocks
## and a few round trees. The rock and tuft models are made here.

const GROUND := preload("res://shaders/painted_ground.gdshader")
const ROCK := preload("res://shaders/painted_rock.gdshader")
const TUFT := preload("res://shaders/painted_tuft.gdshader")

const ROAD_PALETTE := [Color(0.58, 0.49, 0.37), Color(0.68, 0.58, 0.44), Color(0.72, 0.63, 0.49)]

const TUFTS_PER_SAMPLE := 150     # tufts per 2 m of road, both sides
const TUFT_REACH := 170.0         # m from the road
const TUFT_CHUNK := 32.0
const TUFT_VISIBLE := 170.0
const ROCK_CHUNK := 120.0
const ROCK_VISIBLE := 1600.0
const PEBBLE_VISIBLE := 420.0
const TREE_NEAR := 250.0
const TREE_MID := 600.0
const TREE_FAR := 1100.0
const TREE_VISIBLE := 1500.0

enum { BOULDER, SLAB, SPIRE }
const ROCK_SHAPES := {
	BOULDER: {"radius": Vector3(0.62, 0.5, 0.56), "cuts": 11, "variants": 4},
	SLAB: {"radius": Vector3(0.8, 0.36, 0.62), "cuts": 9, "variants": 3},
	SPIRE: {"radius": Vector3(0.45, 0.95, 0.4), "cuts": 10, "variants": 2},
}


static func build(parent: Node3D, terrain: PaintedTerrain, route: Route, seed: int) -> void:
	for c in [["trees", 1.0], ["grass", 0.9], ["boulders", 0.7]]:
		Lod.category(c[0], c[1])
	var ground := ShaderMaterial.new()
	ground.shader = GROUND
	_mesh(parent, terrain.build_mesh(), ground, true)
	_mesh(parent, Roads.ribbon(route, PackedByteArray(), ROAD_PALETTE), ground, false)   # painted the same way
	var rng := RandomNumberGenerator.new()
	rng.seed = seed
	_tufts(parent, terrain, route, rng)
	var rock_rng := RandomNumberGenerator.new()   # own generators: one part's changes don't move the others
	rock_rng.seed = seed + 2
	_rocks(parent, terrain, route, rock_rng)
	var tree_rng := RandomNumberGenerator.new()
	tree_rng.seed = seed + 1
	_trees(parent, terrain, tree_rng)


static func _mesh(parent: Node3D, mesh: Mesh, mat: Material, shadows: bool) -> void:
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if shadows else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	parent.add_child(mi)


## A chunky low-poly rock about 1 m across (before scaling), resting on y = 0: a lumpy
## ellipsoid planed off by a few random cuts, so it has big flat faces and hard edges.
static func rock_mesh(rng: RandomNumberGenerator, shape: int) -> ArrayMesh:
	var spec: Dictionary = ROCK_SHAPES[shape]
	var radius: Vector3 = spec.radius
	var center := Vector3(0.0, radius.y * 0.75, 0.0)
	var b := MeshBuilder.new()
	Meshes.blob(b, center, radius, 6, 9, rng, 0.14, Color.WHITE, Color.WHITE)
	var cuts: Array[Vector3] = []
	if shape != BOULDER:
		cuts.append(Vector3.UP)   # slabs and spires get a flat top
	var up := Vector2(-0.15, 0.3) if shape == SPIRE else Vector2(-0.3, 1.0)   # spires: mostly upright faces
	for _k in spec.cuts:
		cuts.append(Vector3(rng.randf_range(-1.0, 1.0), rng.randf_range(up.x, up.y), rng.randf_range(-1.0, 1.0)).normalized())
	for n in cuts:
		var support := (n * radius).length()   # how far the ellipsoid reaches along n
		var d := support * (rng.randf_range(0.62, 0.72) if n == Vector3.UP else rng.randf_range(0.6, 0.85))
		for i in b.verts.size():
			var over := (b.verts[i] - center).dot(n) - d
			if over > 0.0:
				b.verts[i] -= n * over
	return b.faceted().commit()


## A tuft of broad blades leaning outwards. UV.y runs from root (0) to tip (1); UV2.x is
## how much it sways.
static func tuft_mesh(rng: RandomNumberGenerator, blades: int, height: Vector2, width: Vector2, spread: float, sway: float) -> ArrayMesh:
	var b := MeshBuilder.new()
	for i in blades:
		var a := TAU * i / blades + rng.randf_range(-0.35, 0.35)
		var dir := Vector3(cos(a), 0.0, sin(a))
		var side := Vector3(-dir.z, 0.0, dir.x).rotated(dir, rng.randf_range(-0.3, 0.3))
		var h := rng.randf_range(height.x, height.y)
		var w := rng.randf_range(width.x, width.y)
		var lean := rng.randf_range(0.25, 0.65)
		var root := dir * rng.randf_range(0.0, spread)
		var mid := root + dir * lean * h * 0.3 + Vector3.UP * h * 0.55
		var tip := root + dir * lean * h + Vector3.UP * h
		var bl := b.add(root - side * w * 0.5, Vector3.UP, Color.WHITE, Vector2(0.0, 0.0))
		var br := b.add(root + side * w * 0.5, Vector3.UP, Color.WHITE, Vector2(1.0, 0.0))
		var ml := b.add(mid - side * w * 0.38, Vector3.UP, Color.WHITE, Vector2(0.0, 0.55))
		var mr := b.add(mid + side * w * 0.38, Vector3.UP, Color.WHITE, Vector2(1.0, 0.55))
		var t := b.add(tip, Vector3.UP, Color.WHITE, Vector2(0.5, 1.0))
		b.tri_raw(bl, br, mr)
		b.tri_raw(bl, mr, ml)
		b.tri_raw(ml, mr, t)
	for _v in b.verts.size():
		b.uv2s.append(Vector2(sway, 0.0))
	return b.commit()


## Tufts along the road, densest at its edges: small ones everywhere, big lush ones in
## patches, none on rock faces.
static func _tufts(parent: Node3D, terrain: PaintedTerrain, route: Route, rng: RandomNumberGenerator) -> void:
	var small := Instancer.new(TUFT_CHUNK)
	var big := Instancer.new(TUFT_CHUNK)
	var patches := FastNoiseLite.new()
	patches.seed = 91
	patches.frequency = 0.035
	patches.fractal_octaves = 2
	var hw := Route.HALF_WIDTH
	for m in route.count():
		var p := route.points[m]
		var t := route.tangent_index(m)
		var right := Vector3(-t.z, 0.0, t.x)
		for _k in TUFTS_PER_SAMPLE:
			var u := rng.randf_range(-1.0, 1.0)
			var side := hw + 0.5 + u * u * TUFT_REACH
			var pos := p + t * rng.randf_range(-1.0, 1.0) + right * side * signf(u)
			var rd := terrain.road_distance_at(pos.x, pos.z)
			if rd < hw + 0.5:
				continue
			var ny := terrain.normal_at(pos.x, pos.z).y
			if ny < 0.8:
				continue
			pos.y = terrain.height_at(pos.x, pos.z)
			var col := terrain.color_at(pos.x, pos.z, pos.y, ny, 1e9)   # green by the road too
			var lush := smoothstep(0.05, 0.35, patches.get_noise_2d(pos.x, pos.z)) * smoothstep(hw + 1.5, hw + 4.0, rd)
			if rng.randf() < lush * 0.45:
				big.put(pos, rng.randf() * TAU, rng.randf_range(0.85, 1.3), rng.randf_range(0.8, 1.2), col)
			else:
				small.put(pos, rng.randf() * TAU, rng.randf_range(0.8, 1.3), rng.randf_range(0.7, 1.2), col)
	var mat := ShaderMaterial.new()
	mat.shader = TUFT
	var n_small := small.build(parent, tuft_mesh(rng, 8, Vector2(0.2, 0.4), Vector2(0.07, 0.11), 0.07, 1.0), mat, TUFT_VISIBLE, false, 0.0, "grass")
	var n_big := big.build(parent, tuft_mesh(rng, 11, Vector2(0.5, 0.95), Vector2(0.1, 0.16), 0.18, 0.8), mat, TUFT_VISIBLE, false, 0.0, "grass")
	print("tufts: small %d, big %d" % [n_small, n_big])
	Lod.add_param("grass", mat, "fade_start", 110.0)
	Lod.add_param("grass", mat, "fade_end", 160.0)


class RockSet:
	var meshes: Array[ArrayMesh] = []
	var near: Array[Instancer] = []   # pebbles and small rocks, drawn closer
	var far: Array[Instancer] = []

	func _init(rng: RandomNumberGenerator, shape: int) -> void:
		for _v in (ROCK_SHAPES[shape] as Dictionary).variants:
			meshes.append(PaintedScenery.rock_mesh(rng, shape))
			near.append(Instancer.new(TUFT_CHUNK * 2.0))
			far.append(Instancer.new(ROCK_CHUNK))

	## A rock of size `s` m, tilted a little, sunk a little into the ground.
	func put(rng: RandomNumberGenerator, pos: Vector3, s: float, tilt: float, col: Color) -> void:
		var v := rng.randi() % meshes.size()
		var b := Basis.from_euler(Vector3(rng.randf_range(-tilt, tilt), rng.randf() * TAU, rng.randf_range(-tilt, tilt)))
		b = b * Basis.from_scale(Vector3(s, s * rng.randf_range(0.8, 1.15), s * rng.randf_range(0.85, 1.15)))
		(near[v] if s < 1.2 else far[v]).put_basis(pos - Vector3(0.0, s * 0.12, 0.0), b, col)

	func build(parent: Node3D, mat: Material) -> int:
		var n := 0
		for v in meshes.size():
			n += near[v].build(parent, meshes[v], mat, PEBBLE_VISIBLE, false, 0.0, "boulders")
			n += far[v].build(parent, meshes[v], mat, ROCK_VISIBLE, true, 0.0, "boulders")
		return n


static func _rock_tint(rng: RandomNumberGenerator) -> Color:
	return Color(1.0, 1.0, 1.0).lerp(Color(1.05, 1.0, 0.92), rng.randf()).darkened(rng.randf() * 0.1)


## Rocks: scattered boulders in loose clusters, little groups by the road, outcrops
## clinging to the cliffs, and a few big slabs and spires standing in the field.
static func _rocks(parent: Node3D, terrain: PaintedTerrain, route: Route, rng: RandomNumberGenerator) -> void:
	var sets := {BOULDER: RockSet.new(rng, BOULDER), SLAB: RockSet.new(rng, SLAB), SPIRE: RockSet.new(rng, SPIRE)}
	var boulders: RockSet = sets[BOULDER]
	var slabs: RockSet = sets[SLAB]
	var spires: RockSet = sets[SPIRE]
	var clusters := FastNoiseLite.new()
	clusters.seed = rng.randi()
	clusters.frequency = 0.012
	var hw := Route.HALF_WIDTH
	var span := ValleyTerrain.HALF - 10.0

	# scattered in loose clusters
	for _k in 9000:
		var x := rng.randf_range(-span, span)
		var z := rng.randf_range(-span, span)
		if rng.randf() > smoothstep(0.05, 0.45, clusters.get_noise_2d(x, z)) * 0.9 + 0.05:
			continue
		if terrain.road_distance_at(x, z) < hw + 1.5:
			continue
		var s := rng.randf_range(0.3, 1.4) if rng.randf() < 0.85 else rng.randf_range(1.8, 4.0)
		var set_: RockSet = slabs if rng.randf() < 0.3 else boulders
		set_.put(rng, Vector3(x, terrain.height_at(x, z), z), s, 0.25, _rock_tint(rng))

	# little groups by the road
	for m in range(0, route.count(), 8):
		if rng.randf() > 0.55:
			continue
		var p := route.points[m]
		var right := route.tangent_index(m).cross(Vector3.UP) * (1.0 if rng.randf() < 0.5 else -1.0)
		var c := p + right * rng.randf_range(hw + 3.0, hw + 22.0)
		for r in rng.randi_range(3, 8):
			var q := c + Vector3(rng.randf_range(-3.0, 3.0), 0.0, rng.randf_range(-3.0, 3.0))
			if terrain.road_distance_at(q.x, q.z) < hw + 1.2:
				continue
			q.y = terrain.height_at(q.x, q.z)
			var first := r == 0
			boulders.put(rng, q, rng.randf_range(2.0, 4.5) if first else rng.randf_range(0.4, 1.5), 0.3, _rock_tint(rng))

	# outcrops on the cliff faces and their feet
	var placed := 0
	var tries := 0
	while placed < 2600 and tries < 200000:
		tries += 1
		var x := rng.randf_range(-span, span)
		var z := rng.randf_range(-span, span)
		var ny := terrain.normal_at(x, z).y
		if ny > 0.78 or terrain.road_distance_at(x, z) < hw + 2.0:
			continue
		placed += 1
		var s := rng.randf_range(1.0, 4.5)
		var set_: RockSet = slabs if rng.randf() < 0.5 else boulders
		set_.put(rng, Vector3(x, terrain.height_at(x, z), z), s, 0.35, _rock_tint(rng))

	# outcrops on the shelves' faces in the field, bigger
	placed = 0
	tries = 0
	while placed < 1800 and tries < 300000:
		tries += 1
		var x := rng.randf_range(-950.0, 950.0)
		var z := rng.randf_range(-950.0, 950.0)
		if terrain.knoll(x, z) < 1.0 or terrain.road_distance_at(x, z) < hw + 3.0:
			continue
		var ny := terrain.normal_at(x, z).y
		if ny > 0.85:
			continue
		placed += 1
		var set_: RockSet = slabs if rng.randf() < 0.4 else boulders
		set_.put(rng, Vector3(x, terrain.height_at(x, z), z), rng.randf_range(1.5, 6.0), 0.4, _rock_tint(rng))

	# big slabs and spires in the field, most of them on the shelves
	placed = 0
	tries = 0
	while placed < 220 and tries < 20000:
		tries += 1
		var x := rng.randf_range(-span, span)
		var z := rng.randf_range(-span, span)
		if terrain.road_distance_at(x, z) < hw + 8.0:
			continue
		var on_shelf := terrain.knoll(x, z) > 8.0
		if not on_shelf and rng.randf() < 0.75:
			continue
		placed += 1
		var pos := Vector3(x, terrain.height_at(x, z), z)
		if rng.randf() < 0.45:
			spires.put(rng, pos, rng.randf_range(3.0, 7.0), 0.12, _rock_tint(rng))
		else:
			slabs.put(rng, pos, rng.randf_range(4.0, 11.0), 0.15, _rock_tint(rng))
		for _r in rng.randi_range(1, 4):   # a few smaller ones at its foot
			var q := pos + Vector3(rng.randf_range(-6.0, 6.0), 0.0, rng.randf_range(-6.0, 6.0))
			q.y = terrain.height_at(q.x, q.z)
			boulders.put(rng, q, rng.randf_range(0.6, 2.0), 0.3, _rock_tint(rng))

	var mat := ShaderMaterial.new()
	mat.shader = ROCK
	var n := 0
	for k: int in sets:
		n += (sets[k] as RockSet).build(parent, mat)
	print("rocks: ", n)


## A few round trees, in small groves and alone in the field.
static func _trees(parent: Node3D, terrain: PaintedTerrain, rng: RandomNumberGenerator) -> void:
	var groves := FastNoiseLite.new()
	groves.seed = rng.randi()
	groves.frequency = 0.005
	groves.fractal_octaves = 2
	var broad := Instancer.new(100.0)
	var cell := 10.0
	var x := -ValleyTerrain.HALF
	while x < ValleyTerrain.HALF:
		var z := -ValleyTerrain.HALF
		while z < ValleyTerrain.HALF:
			var px := x + rng.randf() * cell
			var pz := z + rng.randf() * cell
			z += cell
			var dense := smoothstep(0.3, 0.6, groves.get_noise_2d(px, pz))
			if rng.randf() > dense * 0.4 + 0.002:
				continue
			if terrain.road_distance_at(px, pz) < Route.HALF_WIDTH + 6.0:
				continue
			if terrain.normal_at(px, pz).y < 0.85:
				continue
			var tint := Color(1.0, 1.0, 1.0).lerp(Color(1.15, 1.1, 0.8), rng.randf() * 0.6).darkened(rng.randf() * 0.12)
			var s := rng.randf_range(0.75, 1.3)
			broad.put(Vector3(px, terrain.height_at(px, pz), pz), rng.randf() * TAU, s, s * rng.randf_range(0.85, 1.1), tint)
		x += cell
	var bl := TreeGen.lods(rng, func(r: RandomNumberGenerator, lod: int) -> ArrayMesh:
		return TreeGen.branching(r, TreeGen.BROADLEAF, Meshes.LEAF_DARK, Meshes.LEAF_LIGHT, TreeGen.BARK, false, lod))
	var blob: ShaderMaterial = TreeGen.materials(3)[0]
	var n := broad.build_tiers(parent, [[bl[0], null, 0.0, TREE_NEAR, true, TreeGen.materials(0), 100.0],
		[bl[1], null, TREE_NEAR, TREE_MID, false, TreeGen.materials(1), 150.0], [bl[2], null, TREE_MID, TREE_FAR, false, TreeGen.materials(2), 300.0],
		[Meshes.broadleaf_far(rng), blob, TREE_FAR, TREE_VISIBLE, false, [blob], 500.0]], "trees")
	print("trees: ", n)
