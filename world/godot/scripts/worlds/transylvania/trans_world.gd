class_name TransWorld
extends RefCounted
## Transylvania at late dusk: a road through dark Carpathian forest, mist in the
## hollows, torches lighting the long climb to a vampire's castle on its crag, through
## the gatehouse and the courtyard, and down the other side. The moon rises behind the
## castle as you climb to it. See TransLand, TransCastle, TransTorches, TransScenery.

const TITLE := "Transylvania"

var route := Route.new()
var land := TransLand.new()
var castle_s := 0.0   # road distance of the castle's centre
var castle: TransCastle
var fire: TransTorches
var moon_dir := Vector3.ZERO   # towards the moon
var seed_used := 0


func build(parent: Node3D, seed: int) -> void:
	land.setup(seed)
	route.build_loop(land.loop, land.natural, func(_x: float, _z: float) -> float:
		return TransLand.WATER + 1.5)
	land.carve(route)
	castle_s = _nearest_s(land.loop[land.castle_i])
	seed_used = seed
	castle = TransCastle.new()
	castle.setup(route, castle_s, seed)
	castle.level(land)

	# the moon behind the castle as seen from the climb; the sun went down off to the side
	var c := route.position_at(castle_s)
	var a := route.position_at(castle_s - 600.0)
	var v := Vector2(c.x - a.x, c.z - a.z).normalized()
	var moon_yaw := rad_to_deg(atan2(v.x, v.y)) + 8.0
	moon_dir = (Basis.from_euler(Vector3(deg_to_rad(-21.0), deg_to_rad(moon_yaw), 0.0)) * Vector3.FORWARD) * -1.0
	var glow := v.rotated(deg_to_rad(115.0))
	Look.apply(parent, {
		"sky_shader": "res://shaders/night_sky.gdshader",
		"sky_params": {"glow_dir": Vector3(glow.x, 0.0, glow.y)},
		"sky_top": Color(0.012, 0.016, 0.045),
		"sky_horizon": Color(0.07, 0.07, 0.13),
		"sky_ground": Color(0.03, 0.03, 0.05),
		"sun_color": Color(0.58, 0.66, 0.92),
		"sun_pitch": -21.0,
		"sun_yaw": moon_yaw,
		"sun_energy": 0.75,
		"ambient": Color(0.16, 0.18, 0.32),
		"ambient_energy": 0.7,
		"fog": Color(0.045, 0.05, 0.09),
		"fog_density": 0.0015,
		"fog_height": TransLand.MIST + 8.0,
		"fog_height_density": 0.012,
		"fog_aerial": 0.5,
		"saturation": 0.85,
		"exposure": 1.7,
		"glow_intensity": 0.8,
		"glow_bloom": 0.05,
		"shadow_distance": 250.0,
		# a thin damp haze everywhere (halos round the torches), the mist itself is a
		# FogVolume over the hollows (TransScenery._mist)
		"volumetric": {"density": 0.006, "albedo": Color(0.55, 0.6, 0.75), "length": 140.0, "spread": 2.0},
	})
	TransScenery.build(parent, land, route, seed, castle.blocks)
	castle.build(parent)
	TransBats.build(parent, route, castle_s, castle, seed)
	fire = TransTorches.new()
	fire.name = "Fire"
	fire.build(route, castle_s, castle, seed)
	parent.add_child(fire)
	for n in parent.get_children():
		if n is WorldEnvironment:
			parent.add_child(TransStorm.new((n as WorldEnvironment).environment.sky.sky_material))
			break


func _nearest_s(p: Vector2) -> float:
	var best := 0
	var bd := INF
	for m in route.count():
		var d := Vector2(route.points[m].x, route.points[m].z).distance_squared_to(p)
		if d < bd:
			bd = d
			best = m
	return best * route.spacing


# --- export to the Unreal version (main.gd --export=DIR; world/unreal/tools/trans_prep.py) --------

const EXPORT_FAR := 10000.0     # the far land (mountain ring) out to this, on a coarse grid
const EXPORT_FAR_STEP := 20.0


## Writes everything the Unreal build needs, in Godot's axes (metres, y up): the height field,
## the far land, the road, what was placed (trees, rocks, bats), the castle and every fixture
## (torches, braziers, brackets, crosses, flames) baked into meshes, the fires, and meta.json.
func export_data(dir: String) -> void:
	var t := Time.get_ticks_msec()
	DirAccess.make_dir_recursive_absolute(dir)
	_grid(dir + "/heights.f32", land.heights)
	_grid(dir + "/road_d.f32", land.road_d)
	var fn := int(2.0 * EXPORT_FAR / EXPORT_FAR_STEP) + 1
	var far := PackedFloat32Array()
	far.resize(fn * fn)
	for j in fn:
		for i in fn:
			far[j * fn + i] = land.natural(-EXPORT_FAR + i * EXPORT_FAR_STEP, -EXPORT_FAR + j * EXPORT_FAR_STEP)
	_grid(dir + "/far.f32", far)
	var f := FileAccess.open(dir + "/road.csv", FileAccess.WRITE)
	f.store_line("x,y,z,bridge")
	for m in route.count():
		var p := route.points[m]
		f.store_line("%.3f,%.3f,%.3f,0" % [p.x, p.y, p.z])
	f.close()
	var kinds := ["spruce", "beech", "beech_dark", "dead", "twisted"]
	f = FileAccess.open(dir + "/trees.csv", FileAccess.WRITE)
	f.store_line("x,y,z,species,scale,scale_y,yaw")
	for p: Array in TransScenery.placed_trees:
		f.store_line("%.2f,%.2f,%.2f,%s,%.3f,%.3f,%.3f" % [p[0], p[1], p[2], kinds[int(p[3])], p[4], p[5], p[6]])
	f.close()
	f = FileAccess.open(dir + "/rocks.csv", FileAccess.WRITE)
	f.store_line("x,y,z,size")
	for p: Array in TransScenery.placed_rocks:
		f.store_line("%.2f,%.2f,%.2f,%.2f" % [p[0], p[1], p[2], p[3]])
	f.close()
	f = FileAccess.open(dir + "/bats.csv", FileAccess.WRITE)
	f.store_line("x,y,z,scale,radius,speed,height,phase")
	for b: Array in TransBats.placed:
		var c: Vector3 = b[0]
		var d: Color = b[2]
		f.store_line("%.2f,%.2f,%.2f,%.3f,%.3f,%.4f,%.3f,%.3f" % [c.x, c.y, c.z, b[1], d.r, d.g, d.b, d.a])
	f.close()
	f = FileAccess.open(dir + "/fires.csv", FileAccess.WRITE)
	f.store_line("x,y,z,kind")
	for v: Vector4 in fire.fires:
		f.store_line("%.3f,%.3f,%.3f,%d" % [v.x, v.y, v.z, int(v.w)])
	f.close()
	for k: String in castle.meshes:
		_mesh(dir + "/castle_" + k, (castle.meshes[k] as Mesh).surface_get_arrays(0))
	# torches, braziers and wall brackets as placements (Unreal puts its own models there),
	# the wayside crosses baked
	f = FileAccess.open(dir + "/fixtures.csv", FileAccess.WRITE)
	f.store_line("part,m00,m01,m02,ox,m10,m11,m12,oy,m20,m21,m22,oz")   # rows of the transform: columns are the local axes
	for k: String in ["torch", "brazier", "bracket"]:
		var d: PackedFloat32Array = (fire.parts[k][0] as Instancer).data
		for o in range(0, d.size(), 16):
			f.store_line(k + "," + ",".join(Array(d.slice(o, o + 12)).map(func(x: float) -> String: return "%.4f" % x)))
	f.close()
	var fixtures := MeshBuilder.new()
	_bake(fixtures, fire.parts.cross[0], fire.parts.cross[1])
	_mesh(dir + "/fixtures", fixtures.commit().surface_get_arrays(0))
	var flames := MeshBuilder.new()
	_bake(flames, fire.parts.flame[0], fire.parts.flame[1])
	_mesh(dir + "/flames", flames.commit().surface_get_arrays(0))
	var meta := {
		"world": "transylvania", "seed": seed_used, "coords": "godot: metres, x right, y up, z towards the viewer",
		"half": TransLand.HALF, "step": TransLand.STEP, "n": TransLand.N,
		"far": EXPORT_FAR, "far_step": EXPORT_FAR_STEP, "far_n": fn,
		"mist": TransLand.MIST, "water": TransLand.WATER, "climb": TransLand.CLIMB, "snow_line": TransLand.SNOW_LINE,
		"road_half_width": Route.HALF_WIDTH, "road_length": route.length, "road_spacing": route.spacing,
		"castle_s": castle_s, "castle_centre": [castle.centre.x, castle.centre.y, castle.centre.z],
		"castle_fwd": [castle.fwd.x, castle.fwd.y, castle.fwd.z], "castle_right": [castle.right.x, castle.right.y, castle.right.z],
		"moon_dir": [moon_dir.x, moon_dir.y, moon_dir.z],
		"trees": TransScenery.placed_trees.size(), "rocks": TransScenery.placed_rocks.size(),
		"bats": TransBats.placed.size(), "fires": fire.fires.size(),
	}
	f = FileAccess.open(dir + "/meta.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(meta, "  "))
	f.close()
	print("  exported to %s: %d ms" % [dir, Time.get_ticks_msec() - t])


## Every instance of `mesh` (Instancer records: basis columns, origin, colour) baked into b,
## the instance colour multiplied into the vertex colours.
static func _bake(b: MeshBuilder, inst: Instancer, mesh: Mesh) -> void:
	var arrays := mesh.surface_get_arrays(0)
	var v: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var n: PackedVector3Array = arrays[Mesh.ARRAY_NORMAL]
	var c: PackedColorArray = arrays[Mesh.ARRAY_COLOR] if arrays[Mesh.ARRAY_COLOR] != null else PackedColorArray()
	var uv: PackedVector2Array = arrays[Mesh.ARRAY_TEX_UV] if arrays[Mesh.ARRAY_TEX_UV] != null else PackedVector2Array()
	var idx: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
	var d := inst.data
	for o in range(0, d.size(), 16):
		var basis := Basis(Vector3(d[o], d[o + 4], d[o + 8]), Vector3(d[o + 1], d[o + 5], d[o + 9]), Vector3(d[o + 2], d[o + 6], d[o + 10]))
		var xf := Transform3D(basis, Vector3(d[o + 3], d[o + 7], d[o + 11]))
		var tint := Color(d[o + 12], d[o + 13], d[o + 14], d[o + 15])
		var nb := basis.inverse().transposed()
		var base := b.verts.size()
		for k in v.size():
			b.add(xf * v[k], (nb * n[k]).normalized(), (c[k] if c.size() > k else Color.WHITE) * tint,
				uv[k] if uv.size() > k else Vector2.ZERO)
		for k in idx.size():
			b.indices.append(base + idx[k])


## A mesh's arrays as raw buffers: <prefix>_verts.f32 / _normals.f32 (x, y, z), _colors.u8
## (r, g, b, a, sRGB), _uvs.f32, _tris.i32 (Godot's winding).
static func _mesh(prefix: String, arrays: Array) -> void:
	var v: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var n: PackedVector3Array = arrays[Mesh.ARRAY_NORMAL]
	var c: PackedColorArray = arrays[Mesh.ARRAY_COLOR] if arrays[Mesh.ARRAY_COLOR] != null else PackedColorArray()
	var uv: PackedVector2Array = arrays[Mesh.ARRAY_TEX_UV] if arrays[Mesh.ARRAY_TEX_UV] != null else PackedVector2Array()
	var idx: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
	var fv := PackedFloat32Array()
	var fnn := PackedFloat32Array()
	var fuv := PackedFloat32Array()
	var col := PackedByteArray()
	for k in v.size():
		fv.append_array([v[k].x, v[k].y, v[k].z])
		fnn.append_array([n[k].x, n[k].y, n[k].z])
		fuv.append_array([uv[k].x, uv[k].y] if uv.size() > k else [0.0, 0.0])
		var cc: Color = c[k] if c.size() > k else Color.WHITE
		col.append_array([cc.r8, cc.g8, cc.b8, cc.a8])
	_grid(prefix + "_verts.f32", fv)
	_grid(prefix + "_normals.f32", fnn)
	_grid(prefix + "_uvs.f32", fuv)
	var f := FileAccess.open(prefix + "_colors.u8", FileAccess.WRITE)
	f.store_buffer(col)
	f.close()
	f = FileAccess.open(prefix + "_tris.i32", FileAccess.WRITE)
	f.store_buffer(idx.to_byte_array())
	f.close()


static func _grid(path: String, a: PackedFloat32Array) -> void:
	var f := FileAccess.open(path, FileAccess.WRITE)
	f.big_endian = false
	f.store_buffer(a.to_byte_array())
	f.close()
