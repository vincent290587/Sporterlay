class_name PaintedBlades
extends Node3D
## Blade grass around the camera, after GodotGrass by Ethan Truong (MIT, see
## third_party/godot_grass): a square of TILE-sized MultiMesh tiles that moves with the
## camera a whole tile at a time; tiles near the middle hold more blades and the finer
## blade. The shader (painted_blades.gdshader) puts each blade on the terrain from a baked
## map, so the tiles can move freely.

const SHADER := preload("res://shaders/painted_blades.gdshader")
const TILE := 5.0
const RADIUS := 100.0
const BLADES_PER_M := 10.0     # tufts per row at density 1 (GodotGrass: blades)
const TUFT_BLADES := 3
## GodotGrass's LOD rings: [up to m from the middle, density, fine blade]
const RINGS := [[12.0, 1.0, true], [40.0, 0.5, true], [70.0, 0.25, false], [RADIUS + TILE, 0.1, false]]

var terrain: PaintedTerrain
var material := ShaderMaterial.new()
var tiles: Array[MultiMeshInstance3D] = []
var offsets: Array[Vector3] = []
var _tile_id := Vector2i(1 << 30, 0)


func _init(land: PaintedTerrain) -> void:
	terrain = land
	name = "Blades"
	material.shader = SHADER
	_bake_maps()
	material.set_shader_parameter("clump_noise", _noise_texture(FastNoiseLite.TYPE_CELLULAR, 0.01, 256, false))
	material.set_shader_parameter("wind_noise", _noise_texture(FastNoiseLite.TYPE_PERLIN, 0.0275, 512, true))
	var rng := RandomNumberGenerator.new()
	rng.seed = 4242
	var lods: Array[MultiMesh] = []
	for ring: Array in RINGS:
		lods.append(_multimesh(rng, ring[1], _blade(ring[2])))
	var r := int(RADIUS / TILE)
	for i in range(-r, r):
		for j in range(-r, r):
			var off := Vector3((i + 0.5) * TILE, 0.0, (j + 0.5) * TILE)
			var d := off.length()
			if d > RADIUS:
				continue
			var mi := MultiMeshInstance3D.new()
			for k in RINGS.size():
				if d < (RINGS[k] as Array)[0]:
					mi.multimesh = lods[k]
					break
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
	material.set_shader_parameter("fade_end", RADIUS - 5.0)


## The noises of GodotGrass's grass material: cellular clumps, domain-warped wind.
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


## A tuft of TUFT_BLADES of GodotGrass's blades (0.1 m wide, 0.75 m tall), fanned out
## in different directions so the ground doesn't show between them. The fine blade
## tapers in five steps, the coarse one is a single triangle. Every blade is stored at the
## origin; CUSTOM0 holds its (yaw, root x, root z, height scale), applied in the shader so
## each blade still bends about its own axis. UV.y is 1 at the root and 0 at the tip.
static func _blade(fine: bool) -> ArrayMesh:
	var b := MeshBuilder.new()
	var rng := RandomNumberGenerator.new()
	rng.seed = 77 if fine else 78
	var half := [0.05, 0.0475, 0.0425, 0.034167, 0.023333] if fine else [0.05]
	for k in TUFT_BLADES:
		var yaw := TAU * k / TUFT_BLADES + rng.randf_range(-0.5, 0.5)
		var r := rng.randf_range(0.0, 0.06)
		var a := rng.randf() * TAU
		var blade := [yaw, cos(a) * r, sin(a) * r, rng.randf_range(0.7, 1.15)]
		var first := b.verts.size()
		for s in half.size():
			var y := s * 0.15
			b.add(Vector3(-half[s], y, 0.0), Vector3.BACK, Color.WHITE, Vector2(0.0, 1.0 - y / 0.75))
			b.add(Vector3(half[s], y, 0.0), Vector3.BACK, Color.WHITE, Vector2(1.0, 1.0 - y / 0.75))
		var tip := b.add(Vector3(0.0, 0.75, 0.0), Vector3.BACK, Color.WHITE, Vector2(0.5, 0.0))
		for s in half.size() - 1:
			var i := first + s * 2
			b.tri_raw(i, i + 1, i + 3)
			b.tri_raw(i, i + 3, i + 2)
		var last := first + (half.size() - 1) * 2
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
