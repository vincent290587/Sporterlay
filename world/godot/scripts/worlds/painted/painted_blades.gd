class_name PaintedBlades
extends Node3D
## Grass around the camera, following Ghost of Tsushima's procedural grass (GDC 2021) on
## top of GodotGrass by Ethan Truong (MIT, see third_party/godot_grass): a disc of
## TILE-sized MultiMesh tiles that moves with the camera a whole tile at a time. Tiles hold
## fewer tufts further out and coarse blades past FINE_TO; the shader
## (painted_blades.gdshader) builds each blade, drops blades down to a smooth density
## curve, and puts them on the terrain from a baked map, so the tiles can move freely.

const SHADER := preload("res://shaders/painted_blades.gdshader")
const TILE := 5.0
const RADIUS := 100.0
const BLADES_PER_M := 10.0     # tufts per row at density 1 (GodotGrass: blades)
const TUFT_BLADES := 3
const FULL_DENSITY_TO := 12.0   # m: every tuft drawn up to here, then the area density falls
const DENSITY_FALL := 1.6       # as (FULL_DENSITY_TO / d) ^ DENSITY_FALL
const FINE_TO := 35.0           # m: fine blades up to here, coarse beyond
## Tile densities (tufts per row, relative): each tile takes the lowest that still holds
## what its nearest point wants, and the shader drops blades down to the smooth curve.
const LEVELS := [1.0, 0.7, 0.5, 0.35, 0.25, 0.18]

var terrain: PaintedTerrain
var material := ShaderMaterial.new()
var tiles: Array[MultiMeshInstance3D] = []
var offsets: Array[Vector3] = []
var _tile_id := Vector2i(1 << 30, 0)


## `ground`: the ground's material, told where the grass grows so it can match it.
func _init(land: PaintedTerrain, ground: ShaderMaterial) -> void:
	terrain = land
	name = "Blades"
	material.shader = SHADER
	_bake_maps()
	for k in ["terrain_map", "map_origin", "map_step", "road_clear"]:
		ground.set_shader_parameter(k, material.get_shader_parameter(k))
	material.set_shader_parameter("wind_noise", _noise_texture(FastNoiseLite.TYPE_PERLIN, 0.0275, 512, true))
	var rng := RandomNumberGenerator.new()
	rng.seed = 4242
	var fine := _blade(true)
	var coarse := _blade(false)
	var meshes := {}   # [level, fine] -> MultiMesh
	var r := int(RADIUS / TILE)
	for i in range(-r, r):
		for j in range(-r, r):
			var off := Vector3((i + 0.5) * TILE, 0.0, (j + 0.5) * TILE)
			var d := off.length()
			if d > RADIUS:
				continue
			var near := maxf(d - TILE * 0.7072, 0.0)
			var want := minf(1.0, pow(FULL_DENSITY_TO / maxf(near, 0.1), DENSITY_FALL))
			var level := 0
			while level + 1 < LEVELS.size() and pow(LEVELS[level + 1], 2.0) >= want:
				level += 1
			var is_fine := near < FINE_TO
			var key := Vector2i(level, 1 if is_fine else 0)
			if not meshes.has(key):
				meshes[key] = _multimesh(rng, LEVELS[level], fine if is_fine else coarse)
			var mi := MultiMeshInstance3D.new()
			mi.multimesh = meshes[key]
			mi.set_instance_shader_parameter("tile_density", pow(LEVELS[level], 2.0))
			mi.material_override = material
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(mi)
			tiles.append(mi)
			offsets.append(off)


func _process(_delta: float) -> void:
	var cam := get_viewport().get_camera_3d()
	if cam == null:
		return
	var p := cam.global_position
	var id := Vector2i(floori(p.x / TILE), floori(p.z / TILE))
	if id == _tile_id:
		return
	_tile_id = id
	var centre := Vector3(id.x * TILE, 0.0, id.y * TILE)
	for k in tiles.size():
		var q := centre + offsets[k]
		q.y = terrain.height_at(q.x, q.z)
		tiles[k].position = q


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
	material.set_shader_parameter("road_clear", Route.HALF_WIDTH + 0.5)
	material.set_shader_parameter("fade_start", RADIUS - 25.0)
	material.set_shader_parameter("fade_end", RADIUS - 2.0)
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
	for k in TUFT_BLADES:
		var yaw := TAU * k / TUFT_BLADES + rng.randf_range(-0.5, 0.5)
		var r := rng.randf_range(0.0, 0.06)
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


## One tile's blades on a jittered grid, as GodotGrass lays them out.
static func _multimesh(rng: RandomNumberGenerator, density: float, mesh: Mesh) -> MultiMesh:
	var row := int(ceil(TILE * BLADES_PER_M * density))
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = mesh
	mm.instance_count = row * row
	mm.custom_aabb = AABB(Vector3(-TILE, -20.0, -TILE), Vector3(TILE * 2.0, 40.0, TILE * 2.0))
	var jitter := TILE / row * 0.45
	for i in row:
		for j in row:
			var pos := Vector3(i / float(row) - 0.5, 0.0, j / float(row) - 0.5) * TILE
			pos += Vector3(rng.randf_range(-jitter, jitter), 0.0, rng.randf_range(-jitter, jitter))
			mm.set_instance_transform(i + j * row, Transform3D(Basis(), pos))
	return mm
