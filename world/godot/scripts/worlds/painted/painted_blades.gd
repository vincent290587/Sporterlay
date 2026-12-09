class_name PaintedBlades
extends Node3D
## Grass around the camera, following Ghost of Tsushima's procedural grass (GDC 2021) on
## top of GodotGrass by Ethan Truong (MIT, see third_party/godot_grass): two grids of
## MultiMesh tiles (NEAR_TILE and FAR_TILE) that move with the camera a whole tile at a
## time. Tiles hold fewer tufts further out and single coarse blades past FINE_TO; the shader
## (painted_blades.gdshader) builds each blade, drops blades down to a smooth density
## curve, and puts them on the terrain from a baked map, so the tiles can move freely.

const SHADER := preload("res://shaders/painted_blades.gdshader")
const BLADES_PER_M := 10.0     # tufts per row at density 1 (GodotGrass: blades)
const TUFT_BLADES := 3          # blades per tuft near; far tufts are one wider blade
const FULL_DENSITY_TO := 15.0   # m: every tuft drawn up to here, then the area density falls
const DENSITY_FALL := 1.3       # as (FULL_DENSITY_TO / d) ^ DENSITY_FALL
const FINE_TO := 35.0           # m: fine 3-blade tufts up to here, single coarse blades beyond
const RADIUS := 250.0           # grass ends here (fading over the last FADE m)
const FADE := 35.0
## Two grids that follow the camera: small tiles near, big ones far (fewer draw calls).
## The near grid draws blades closer than SPLIT to the camera, the far grid the rest.
const NEAR_TILE := 5.0
const FAR_TILE := 20.0
const SPLIT := 47.0
## Tile densities (tufts per row, relative): each tile takes the lowest that still holds
## what its nearest point wants, and the shader drops blades down to the smooth curve.
const LEVELS := [1.0, 0.7, 0.5, 0.35, 0.25, 0.18, 0.13]
## The road distance map: exact distances to the road's centre line on a fine grid around
## the route. The terrain's own road distance is on its 5 m grid, and blended between
## those points it put the grass edge a metre or two off the road ribbon (blades on the
## road in one place, a bare strip in the next).
const ROAD_STEP := 1.0
const ROAD_REACH := 8.0          # m: past this the map just says "far"

var terrain: PaintedTerrain
var material := ShaderMaterial.new()
var grids: Array[Grid] = []


## Tiles of one size that move with the camera a whole tile at a time.
class Grid:
	var size := 5.0
	var tiles: Array[MultiMeshInstance3D] = []
	var offsets: Array[Vector3] = []
	var id := Vector2i(1 << 30, 0)

	func follow(p: Vector3, terrain: PaintedTerrain) -> void:
		var now := Vector2i(floori(p.x / size), floori(p.z / size))
		if now == id:
			return
		id = now
		var centre := Vector3(id.x * size, 0.0, id.y * size)
		for k in tiles.size():
			var q := centre + offsets[k]
			q.y = terrain.height_at(q.x, q.z)
			tiles[k].position = q


## `ground`: the ground's material, told where the grass grows so it can match it.
func _init(land: PaintedTerrain, route: Route, ground: ShaderMaterial) -> void:
	terrain = land
	name = "Blades"
	material.shader = SHADER
	_bake_maps()
	_bake_road_map(route)
	for k in ["road_clear", "road_map", "road_origin", "road_step"]:
		ground.set_shader_parameter(k, material.get_shader_parameter(k))
	material.set_shader_parameter("wind_noise", _noise_texture(FastNoiseLite.TYPE_PERLIN, 0.0275, 512, true))
	var rng := RandomNumberGenerator.new()
	rng.seed = 4242
	var meshes := {}
	# near tiles cover the split plus the grid's snap; far tiles skip what the near grid draws
	grids.append(_grid(rng, meshes, NEAR_TILE, 0.0, SPLIT + NEAR_TILE * 1.5, 0.0, SPLIT))
	grids.append(_grid(rng, meshes, FAR_TILE, SPLIT - FAR_TILE * 1.5, RADIUS + FAR_TILE, SPLIT, 1e9))


## A grid of `size` m tiles whose centres lie from `inner` to `outer` m from its middle,
## drawing blades from `keep_from` to `keep_to` m from the camera.
func _grid(rng: RandomNumberGenerator, meshes: Dictionary, size: float, inner: float, outer: float,
		keep_from: float, keep_to: float) -> Grid:
	var grid := Grid.new()
	grid.size = size
	var fine := _blade(true)
	var coarse := _blade(false)
	var r := int(ceil(outer / size))
	for i in range(-r, r):
		for j in range(-r, r):
			var off := Vector3((i + 0.5) * size, 0.0, (j + 0.5) * size)
			var d := off.length()
			if d > outer or d + size * 0.7072 < inner:
				continue
			var near := maxf(d - size * 0.7072 - size * 0.7072, 0.0)   # tile corner, and the camera's snap
			var want := minf(1.0, pow(FULL_DENSITY_TO / maxf(near, 0.1), DENSITY_FALL))
			var level := 0
			while level + 1 < LEVELS.size() and pow(LEVELS[level + 1], 2.0) >= want:
				level += 1
			var is_fine := near < FINE_TO
			var key := Vector3i(level, 1 if is_fine else 0, int(size))
			if not meshes.has(key):
				meshes[key] = _multimesh(rng, size, LEVELS[level], fine if is_fine else coarse)
			var mi := MultiMeshInstance3D.new()
			mi.multimesh = meshes[key]
			mi.set_instance_shader_parameter("tile_density", pow(LEVELS[level], 2.0))
			mi.set_instance_shader_parameter("tuft_blades", float(TUFT_BLADES if is_fine else 1))
			mi.set_instance_shader_parameter("keep_from", keep_from)
			mi.set_instance_shader_parameter("keep_to", keep_to)
			mi.material_override = material
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(mi)
			grid.tiles.append(mi)
			grid.offsets.append(off)
	return grid


func _process(_delta: float) -> void:
	var cam := get_viewport().get_camera_3d()
	if cam == null:
		return
	for grid in grids:
		grid.follow(cam.global_position, terrain)


## Distance to the road's centre line (segments between route points) every ROAD_STEP m,
## over the route's bounds plus ROAD_REACH, capped at ROAD_REACH.
func _bake_road_map(route: Route) -> void:
	var pts := route.points
	var lo := Vector2(INF, INF)
	var hi := Vector2(-INF, -INF)
	for p in pts:
		lo = Vector2(minf(lo.x, p.x), minf(lo.y, p.z))
		hi = Vector2(maxf(hi.x, p.x), maxf(hi.y, p.z))
	lo -= Vector2.ONE * (ROAD_REACH + ROAD_STEP)
	hi += Vector2.ONE * (ROAD_REACH + ROAD_STEP)
	var w := int(ceil((hi.x - lo.x) / ROAD_STEP)) + 1
	var h := int(ceil((hi.y - lo.y) / ROAD_STEP)) + 1
	var d := PackedFloat32Array()
	d.resize(w * h)
	d.fill(ROAD_REACH)
	var reach := int(ceil(ROAD_REACH / ROAD_STEP))
	var n := pts.size()
	for m in n:
		var a := Vector2(pts[m].x, pts[m].z)
		var b := Vector2(pts[(m + 1) % n].x, pts[(m + 1) % n].z)   # a loop: the last joins the first
		var ab := b - a
		var len2 := maxf(ab.length_squared(), 1e-6)
		var i0 := maxi(int(floor((minf(a.x, b.x) - lo.x) / ROAD_STEP)) - reach, 0)
		var i1 := mini(int(ceil((maxf(a.x, b.x) - lo.x) / ROAD_STEP)) + reach, w - 1)
		var j0 := maxi(int(floor((minf(a.y, b.y) - lo.y) / ROAD_STEP)) - reach, 0)
		var j1 := mini(int(ceil((maxf(a.y, b.y) - lo.y) / ROAD_STEP)) + reach, h - 1)
		for j in range(j0, j1 + 1):
			var z := lo.y + j * ROAD_STEP
			for i in range(i0, i1 + 1):
				var q := Vector2(lo.x + i * ROAD_STEP, z)
				var t := clampf((q - a).dot(ab) / len2, 0.0, 1.0)
				var dist := q.distance_to(a + ab * t)
				var k := j * w + i
				if dist < d[k]:
					d[k] = dist
	var img := Image.create_from_data(w, h, false, Image.FORMAT_RF, d.to_byte_array())
	material.set_shader_parameter("road_map", ImageTexture.create_from_image(img))
	material.set_shader_parameter("road_origin", lo)
	material.set_shader_parameter("road_step", ROAD_STEP)


## The terrain as two textures: (height, road distance, normal y) and the ground colour.
func _bake_maps() -> void:
	var n := ValleyTerrain.N
	var land := Image.create_empty(n, n, false, Image.FORMAT_RGBAF)
	var col := Image.create_empty(n, n, false, Image.FORMAT_RGBA8)
	for j in n:
		var z := -ValleyTerrain.HALF + j * ValleyTerrain.STEP
		for i in n:
			var x := -ValleyTerrain.HALF + i * ValleyTerrain.STEP
			var k := j * n + i
			var h := terrain.heights[k]
			var ny := terrain.normal_at(x, z).y
			land.set_pixel(i, j, Color(h, terrain.road_d[k], ny, 1.0))
			col.set_pixel(i, j, terrain.color_at(x, z, h, ny, 1e9))
	material.set_shader_parameter("terrain_map", ImageTexture.create_from_image(land))
	material.set_shader_parameter("color_map", ImageTexture.create_from_image(col))
	material.set_shader_parameter("map_origin", Vector2(-ValleyTerrain.HALF, -ValleyTerrain.HALF))
	material.set_shader_parameter("map_step", ValleyTerrain.STEP)
	material.set_shader_parameter("road_clear", Route.HALF_WIDTH + 0.1)   # the road map is exact to a few cm
	material.set_shader_parameter("fade_start", RADIUS - FADE)
	material.set_shader_parameter("fade_end", RADIUS)
	material.set_shader_parameter("full_density_to", FULL_DENSITY_TO)
	material.set_shader_parameter("density_fall", DENSITY_FALL)


## The wind noise of GodotGrass's grass material (domain-warped Perlin).
static func _noise_texture(kind: FastNoiseLite.NoiseType, freq: float, size: int, warp: bool) -> NoiseTexture2D:
	var noise := FastNoiseLite.new()
	noise.noise_type = kind
	noise.frequency = freq
	if warp:
		noise.fractal_gain = 0.1
		noise.domain_warp_enabled = true
		noise.domain_warp_amplitude = 20.0
		noise.domain_warp_frequency = 0.005
	var tex := NoiseTexture2D.new()
	tex.width = size
	tex.height = size
	tex.seamless = true
	tex.noise = noise
	return tex


## A tuft of TUFT_BLADES blades fanned out in different directions, so the ground
## doesn't show between them. The shader builds each blade as a Bézier curve, so the mesh
## only says where each vertex sits: UV.y along the blade (1 root, 0 tip, rows closer
## together towards the tip, where it bends most), UV.x the side (0 left, 1 right, 0.5 the
## tip), CUSTOM0 the blade's (yaw, root x, root z, height scale). Fine blades have 15
## vertices (7 rows + tip), coarse ones 7 (3 rows + tip), as in Ghost of Tsushima.
static func _blade(fine: bool) -> ArrayMesh:
	var b := MeshBuilder.new()
	var rng := RandomNumberGenerator.new()
	rng.seed = 77 if fine else 78
	var rows := 7 if fine else 3
	for k in (TUFT_BLADES if fine else 1):
		var yaw := TAU * k / TUFT_BLADES + rng.randf_range(-0.5, 0.5)
		var r := rng.randf_range(0.0, 0.06) if fine else 0.0
		var a := rng.randf() * TAU
		var blade := [yaw, cos(a) * r, sin(a) * r, rng.randf_range(0.7, 1.15)]
		var first := b.verts.size()
		for s in rows:
			var t := 1.0 - pow(1.0 - float(s) / rows, 1.4)
			b.add(Vector3(-0.05, t, 0.0), Vector3.BACK, Color.WHITE, Vector2(0.0, 1.0 - t))
			b.add(Vector3(0.05, t, 0.0), Vector3.BACK, Color.WHITE, Vector2(1.0, 1.0 - t))
		var tip := b.add(Vector3(0.0, 1.0, 0.0), Vector3.BACK, Color.WHITE, Vector2(0.5, 0.0))
		for s in rows - 1:
			var i := first + s * 2
			b.tri_raw(i, i + 1, i + 3)
			b.tri_raw(i, i + 3, i + 2)
		var last := first + (rows - 1) * 2
		b.tri_raw(last, last + 1, tip)
		for _v in tip - first + 1:
			b.custom.append_array(PackedFloat32Array(blade))
	return b.commit()


## One tile's tufts on a jittered grid, as GodotGrass lays them out.
static func _multimesh(rng: RandomNumberGenerator, size: float, density: float, mesh: Mesh) -> MultiMesh:
	var row := int(ceil(size * BLADES_PER_M * density))
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = mesh
	mm.instance_count = row * row
	mm.custom_aabb = AABB(Vector3(-size, -30.0, -size), Vector3(size * 2.0, 60.0, size * 2.0))
	var jitter := size / row * 0.45
	for i in row:
		for j in row:
			var pos := Vector3(i / float(row) - 0.5, 0.0, j / float(row) - 0.5) * size
			pos += Vector3(rng.randf_range(-jitter, jitter), 0.0, rng.randf_range(-jitter, jitter))
			mm.set_instance_transform(i + j * row, Transform3D(Basis(), pos))
	return mm
