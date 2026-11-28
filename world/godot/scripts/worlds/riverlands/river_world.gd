class_name RiverWorld
extends RefCounted
## The second world: an autumn river basin shaped by simulated water, with biomes
## read from terrain analysis maps, a road planned over the land, a cliff tool and an
## ecosystem of competing species (see RiverLand, RiverRoad, RiverCliffs, RiverEcology,
## RiverScenery, and docs/riverlands-generation.md).

const TITLE := "Riverlands"

var route := Route.new()
var land := RiverLand.new()
var eco: RiverEcology
var bridge_mask := PackedByteArray()
var seed_used := 0


func build(parent: Node3D, seed: int) -> void:
	seed_used = seed
	land.setup(seed)
	land.build()
	var t := Time.get_ticks_msec()
	var loop := RiverRoad.plan(land, seed)
	route.build_loop(loop, func(x: float, z: float) -> float: return land.field(land.ha, x, z), land.road_floor)
	print("  road planned: %d ms" % (Time.get_ticks_msec() - t))
	land.make_heights()
	land.carve(route)
	t = Time.get_ticks_msec()
	var cliffs := RiverCliffs.new()
	cliffs.setup(land, seed)
	land.strata = cliffs
	cliffs.simulate_scree(seed)
	print("  rock fall: %d ms" % (Time.get_ticks_msec() - t))
	Look.apply(parent, {
		"sky_top": Color(0.40, 0.58, 0.86),
		"sky_horizon": Color(0.93, 0.87, 0.78),
		"sky_ground": Color(0.75, 0.70, 0.66),
		"sun_color": Color(1.0, 0.90, 0.74),
		"sun_sky_color": Color(1.0, 0.86, 0.62),
		"cloud_shade": Color(0.80, 0.74, 0.76),
		"sun_pitch": RiverLand.SUN_PITCH,
		"sun_yaw": RiverLand.SUN_YAW,
		"sun_energy": 1.2,
		"ambient": Color(0.66, 0.66, 0.80),
		"fog": Color(0.88, 0.82, 0.76),
		"fog_density": 0.00036,
		"saturation": 1.1,
	})
	var bridges := _bridges()
	var spans := []
	for m in route.count():
		if bridges[m] != 0 and bridges[(m - 1 + route.count()) % route.count()] == 0:
			spans.append("%d m" % int(m * route.spacing))
	print("  bridges at: ", ", ".join(spans))
	bridge_mask = bridges
	eco = RiverScenery.build(parent, land, route, bridges, cliffs, seed)
	# the land and the cliff tool point at each other: break the loop once built, or
	# neither is ever freed (a leak on every world switch, reported at exit)
	land.strata = null
	cliffs.land = null


## Route points over water or high above the ground beside it, widened a little for
## the abutments.
func _bridges() -> PackedByteArray:
	var n := route.count()
	var wet := PackedByteArray()
	wet.resize(n)
	for m in n:
		var p := route.points[m]
		# over water, or near it and well above the natural ground (the approach spans)
		if land.water_at(p.x, p.z) != RiverLand.DRY or \
				(land.field(land.dw, p.x, p.z) < 20.0 and p.y - land.field(land.ha, p.x, p.z) > 1.0):
			wet[m] = 1
	var out := PackedByteArray()
	out.resize(n)
	for m in n:
		if wet[m] != 0:
			for k in range(-4, 5):
				out[(m + k + n) % n] = 1
	return out


func save_map(path: String) -> void:
	land.save_map(path, route)


## --export=DIR: the generated data for other engines (world/unreal/tools/riverlands_import.py).
## Godot coordinates, metres, y up. Grids are little-endian float32, row by row (z, then x),
## from (-HALF, -HALF); dry water cells are NaN. See meta.json for sizes.
const EXPORT_FAR := 10000.0
const EXPORT_FAR_STEP := 20.0


func export_data(dir: String) -> void:
	var t := Time.get_ticks_msec()
	DirAccess.make_dir_recursive_absolute(dir + "/maps")
	_grid(dir + "/heights.f32", land.heights)
	var water := land.wl.duplicate()
	for c in water.size():
		if water[c] == RiverLand.DRY:
			water[c] = NAN
	_grid(dir + "/water.f32", water)
	var maps := {"ground": land.ha, "acc": land.acc, "dw": land.dw, "slope": land.slope, "conc": land.conc,
		"sun": land.sun, "moist": land.moist, "occl": land.occl, "forest": land.forest, "conifer": land.conifer,
		"wet": land.wet, "heath": land.heath, "alpine": land.alpine, "scree": land.scree,
		"canopy_broad": land.canopy_broad, "canopy_conifer": land.canopy_conifer, "road_d": land.road_d}
	for k: String in maps:
		_grid(dir + "/maps/%s.f32" % k, maps[k])
	# the land outside the basin (mountains on the horizon), from the base function
	var fn := int(2.0 * EXPORT_FAR / EXPORT_FAR_STEP) + 1
	var far := PackedFloat32Array()
	far.resize(fn * fn)
	for j in fn:
		for i in fn:
			far[j * fn + i] = land.base(-EXPORT_FAR + i * EXPORT_FAR_STEP, -EXPORT_FAR + j * EXPORT_FAR_STEP)
	_grid(dir + "/far.f32", far)
	# the water sheet (RiverLand.water_mesh): vertices as float32 x, y, z, triangles as int32
	var arrays := land.water_mesh().surface_get_arrays(0)
	var wv: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var wi: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
	var flat := PackedFloat32Array()
	flat.resize(wv.size() * 3)
	for k in wv.size():
		flat[3 * k] = wv[k].x
		flat[3 * k + 1] = wv[k].y
		flat[3 * k + 2] = wv[k].z
	_grid(dir + "/water_verts.f32", flat)
	var fi := FileAccess.open(dir + "/water_tris.i32", FileAccess.WRITE)
	fi.store_buffer(wi.to_byte_array())
	fi.close()
	var f := FileAccess.open(dir + "/road.csv", FileAccess.WRITE)
	f.store_line("x,y,z,bridge")
	for m in route.count():
		var p := route.points[m]
		f.store_line("%.3f,%.3f,%.3f,%d" % [p.x, p.y, p.z, bridge_mask[m]])
	f.close()
	var names := ["broadleaf", "pine", "spruce", "birch", "dead", "twisted"]
	f = FileAccess.open(dir + "/trees.csv", FileAccess.WRITE)
	f.store_line("x,y,z,species,scale,hue")
	for p: Array in eco.placed:
		f.store_line("%.2f,%.2f,%.2f,%s,%.3f,%.3f" % [p[0], land.height_at(p[0], p[1]), p[1], names[int(p[2])], p[3], p[4]])
	f.close()
	var sun := land.sun_dir
	var meta := {
		"world": "riverlands", "seed": seed_used, "coords": "godot: metres, x right, y up, z towards the viewer",
		"half": RiverLand.HALF, "step": RiverLand.STEP, "n": RiverLand.N,
		"a_step": RiverLand.A_STEP, "na": RiverLand.NA, "river_acc": RiverLand.RIVER_ACC,
		"far": EXPORT_FAR, "far_step": EXPORT_FAR_STEP, "far_n": fn,
		"road_half_width": Route.HALF_WIDTH, "road_length": route.length, "road_spacing": route.spacing,
		"sun_dir": [sun.x, sun.y, sun.z], "sun_pitch": RiverLand.SUN_PITCH, "sun_yaw": RiverLand.SUN_YAW,
		"trees": eco.placed.size(), "maps": maps.keys(), "water_verts": wv.size(), "water_tris": wi.size() / 3,
	}
	f = FileAccess.open(dir + "/meta.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(meta, "  "))
	f.close()
	print("  exported to %s: %d ms" % [dir, Time.get_ticks_msec() - t])


static func _grid(path: String, a: PackedFloat32Array) -> void:
	var f := FileAccess.open(path, FileAccess.WRITE)
	f.big_endian = false
	f.store_buffer(a.to_byte_array())
	f.close()
