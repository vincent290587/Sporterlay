class_name GiantWorld
extends RefCounted
## A giant flooded world: a wooden boardwalk over water, islands and a
## mountain skirt, with trees at 10x normal size. See GiantLand and GiantScenery.

const TITLE := "Giant Wetland"
const SKY_TOP := Color(0.20, 0.42, 0.55)
const SKY_HORIZON := Color(0.72, 0.86, 0.82)

var route := Route.new()
var land := GiantLand.new()
var seed_used := 0
var sun_dir := Vector3.UP


func build(parent: Node3D, seed: int) -> void:
	seed_used = seed
	land.setup(seed)
	var loop := _loop(seed)
	route.build_loop(loop, land.natural, func(_x: float, _z: float) -> float:
		return GiantLand.WATER + 1.4)
	var sun := Look.apply(parent, {
		"sky_top": SKY_TOP,
		"sky_horizon": SKY_HORIZON,
		"sky_ground": Color(0.28, 0.38, 0.34),
		"sun_color": Color(1.0, 0.92, 0.72),
		"sun_sky_color": Color(1.0, 0.88, 0.62),
		"cloud_shade": Color(0.68, 0.80, 0.82),
		"sun_pitch": -22.0,
		"sun_yaw": -35.0,
		"sun_energy": 1.15,
		"ambient": Color(0.48, 0.62, 0.68),
		"ambient_energy": 0.55,
		"fog": Color(0.74, 0.84, 0.82),
		"fog_density": 0.00045,
		"saturation": 1.05,
		"shadow_distance": 900.0,
	})
	sun_dir = sun.transform.basis.z   # towards the sun
	GiantScenery.build(parent, land, route, seed, sun)


## A circle whose radius wobbles with periodic noise, so it can't cross itself:
## broad lobes plus a faster meander, ~16 km around, inside the mountain ring.
func _loop(seed: int) -> PackedVector2Array:
	var shape := FastNoiseLite.new()
	shape.seed = seed + 20
	shape.frequency = 0.45
	shape.fractal_octaves = 3
	var meander := FastNoiseLite.new()
	meander.seed = seed + 21
	meander.frequency = 0.45
	meander.fractal_octaves = 2
	var raw := PackedVector2Array()
	var n := 2400
	for k in n:
		var a := TAU * k / n
		var c := Vector2(cos(a), sin(a))
		var r := 2150.0 + 480.0 * shape.get_noise_2dv(c * 1.6) + 130.0 * meander.get_noise_2dv(c * 9.0)
		raw.append(c * minf(r, GiantLand.RING - 220.0))
	for _i in 3:
		raw = Route.smooth_loop2(raw, 3)
	return raw


const EXPORT_STEP := 4.0          # the land for Unreal: `natural` on a finer grid than the mesh's
const EXPORT_FAR := 12000.0       # the mountain skirt out to here, on a coarse grid
const EXPORT_FAR_STEP := 20.0


## Everything world/unreal/tools/giant_prep.py needs to rebuild this world in Unreal: the
## uncarved land (prep carves the boardwalk in at its own resolution), the boardwalk's line,
## and where the scenery put its trees, roots, ferns, reeds and lily pads (GiantScenery.placed).
func export_data(dir: String) -> void:
	var t := Time.get_ticks_msec()
	DirAccess.make_dir_recursive_absolute(dir)
	var n := int(2.0 * GiantLand.HALF / EXPORT_STEP) + 1
	var a := PackedFloat32Array()
	a.resize(n * n)
	for j in n:
		for i in n:
			a[j * n + i] = land.natural(-GiantLand.HALF + i * EXPORT_STEP, -GiantLand.HALF + j * EXPORT_STEP)
	TransWorld._grid(dir + "/heights.f32", a)
	var fn := int(2.0 * EXPORT_FAR / EXPORT_FAR_STEP) + 1
	var far := PackedFloat32Array()
	far.resize(fn * fn)
	for j in fn:
		for i in fn:
			far[j * fn + i] = land.natural(-EXPORT_FAR + i * EXPORT_FAR_STEP, -EXPORT_FAR + j * EXPORT_FAR_STEP)
	TransWorld._grid(dir + "/far.f32", far)
	var f := FileAccess.open(dir + "/road.csv", FileAccess.WRITE)
	f.store_line("x,y,z,water")   # water: the land under this point is below the deck's water height
	for m in route.count():
		var p := route.points[m]
		f.store_line("%.3f,%.3f,%.3f,%d" % [p.x, p.y, p.z, 1 if land.natural(p.x, p.z) < GiantLand.WATER + 1.4 else 0])
	f.close()
	# what GiantScenery placed, from its Instancers' records (12 floats of transform by rows, then
	# the colour): upright instances, so the scale across is the first column's length, the
	# scale up its y, and the yaw from that column (cos, -sin)
	f = FileAccess.open(dir + "/trees.csv", FileAccess.WRITE)
	f.store_line("x,y,z,species,scale,scale_y,yaw")
	for kind: String in ["broadleaf", "pine", "swamp", "snag"]:
		for r: PackedFloat32Array in _records(kind):
			f.store_line("%.2f,%.2f,%.2f,%s,%.3f,%.3f,%.3f" % [r[3], r[7], r[11], kind, _sxz(r), r[5], _yaw(r)])
	f.close()
	f = FileAccess.open(dir + "/roots.csv", FileAccess.WRITE)
	f.store_line("x,y,z,variant,scale,scale_y,yaw")
	for k in GiantScenery.root_meshes.size():
		for r: PackedFloat32Array in _records("roots_%d" % k):
			f.store_line("%.2f,%.2f,%.2f,%d,%.3f,%.3f,%.3f" % [r[3], r[7], r[11], k, _sxz(r), r[5], _yaw(r)])
		TransWorld._mesh(dir + "/roots_%d" % k, GiantScenery.root_meshes[k].surface_get_arrays(0))
	f.close()
	for name: String in ["ferns", "reeds"]:
		f = FileAccess.open(dir + "/" + name + ".csv", FileAccess.WRITE)
		f.store_line("x,y,z,scale,scale_y,yaw")
		for r: PackedFloat32Array in _records(name):
			f.store_line("%.2f,%.2f,%.2f,%.3f,%.3f,%.3f" % [r[3], r[7], r[11], _sxz(r), r[5], _yaw(r)])
		f.close()
	for name: String in ["pads", "blooms"]:   # scale: the width in m; colour sRGB
		f = FileAccess.open(dir + "/" + name + ".csv", FileAccess.WRITE)
		f.store_line("x,y,z,width,yaw,r,g,b")
		for r: PackedFloat32Array in _records(name):
			f.store_line("%.2f,%.3f,%.2f,%.3f,%.3f,%.3f,%.3f,%.3f" % [r[3], r[7], r[11], _sxz(r), _yaw(r), r[12], r[13], r[14]])
		f.close()
	var meta := {
		"world": "giant", "seed": seed_used, "coords": "godot: metres, x right, y up, z towards the viewer",
		"half": GiantLand.HALF, "step": EXPORT_STEP, "n": n,
		"far": EXPORT_FAR, "far_step": EXPORT_FAR_STEP, "far_n": fn,
		"water": GiantLand.WATER, "deck_over_water": GiantLand.WATER + 1.4, "ring": GiantLand.RING,
		"carve_full": GiantLand.CARVE_FULL, "carve_reach": GiantLand.CARVE_REACH,
		"road_half_width": Route.HALF_WIDTH, "road_length": route.length, "road_spacing": route.spacing,
		"sun_dir": [sun_dir.x, sun_dir.y, sun_dir.z],
		"sky_top": [SKY_TOP.r, SKY_TOP.g, SKY_TOP.b], "sky_horizon": [SKY_HORIZON.r, SKY_HORIZON.g, SKY_HORIZON.b],
		"placed": GiantScenery.placed.keys().map(func(k: String) -> String:
			return "%s %d" % [k, (GiantScenery.placed[k] as Instancer).count()]),
	}
	f = FileAccess.open(dir + "/meta.json", FileAccess.WRITE)
	f.store_string(JSON.stringify(meta, "  "))
	f.close()
	print("  exported to %s: %d ms" % [dir, Time.get_ticks_msec() - t])


static func _records(name: String) -> Array:
	var out := []
	var inst: Instancer = GiantScenery.placed.get(name)
	if inst != null:
		for o in range(0, inst.data.size(), 16):
			out.append(inst.data.slice(o, o + 16))
	return out


static func _sxz(r: PackedFloat32Array) -> float:
	return Vector2(r[0], r[8]).length()


static func _yaw(r: PackedFloat32Array) -> float:
	return atan2(-r[8], r[0])
