class_name EndlessLand
extends RefCounted
## The endless world's ground, as functions of position: thread-safe (noise objects
## are only read), so tiles are built on worker threads.
##
## `base_height` is the gentle land the road follows. Away from the road each biome
## (EndlessBiomes) adds its own relief, blended by where along the road a point is,
## so the road always finds a way through. Near the road the tile carves its own
## flat bed from the road points it was given.

const TILE := 256.0
const STEP := 4.0
const N := 65                   # TILE / STEP + 1
const FAR_TILE := 1024.0
const FAR_STEP := 16.0
const ROAD_REACH := 48.0
const FINE := 60.0              # road distance is exact within this
const COARSE := 32.0            # elsewhere it comes from a 32 m grid
const OTHER_LEG := 90.0         # m of road apart: another switchback leg

const DIRT := Color(0.58, 0.48, 0.34)

var base_noise := FastNoiseLite.new()
var detail := FastNoiseLite.new()
var biomes := EndlessBiomes.new()
var climbs := EndlessClimbs.new()
var seed := 0
## Landmark pads [centre, radius, height, falloff]: the ground is set to `height`
## inside, blending out over `falloff`. Replaced (never changed in place) when one
## is added, so worker threads always read a whole list.
var pads: Array = []


func setup(p_seed: int) -> void:
	seed = p_seed
	base_noise.seed = seed
	base_noise.frequency = 0.0006
	base_noise.fractal_octaves = 3
	detail.seed = seed + 3
	detail.frequency = 0.02
	detail.fractal_octaves = 2
	biomes.setup(seed)
	climbs.setup(seed, biomes)


func base_height(x: float, z: float) -> float:
	return base_noise.get_noise_2d(x, z) * 45.0


## `clear`: how far round it the scatter keeps trees and rocks away (EndlessScatter
## asks for up to 90 m, which the small roadside scenes would turn into bare fields).
func add_pad(centre: Vector2, radius: float, height: float, falloff: float, clear := 1e9) -> void:
	var list := pads.duplicate()
	list.append([centre, radius, height, falloff, clear])
	pads = list


## How far (m) a point is inside a pad's flat (negative outside); for the scatter.
func pad_inside(x: float, z: float, margin: float) -> bool:
	for p: Array in pads:
		if Vector2(x, z).distance_to(p[0]) < float(p[1]) + minf(margin, float(p[4])):
			return true
	return false


## Height before the road's bed is carved, `d` m from the road, with biome weights `w`.
## `col`: the col's height there, if not climbs.height_at(s) (between switchbacks).
func natural(x: float, z: float, d: float, w: PackedFloat32Array, s: float, col := NAN) -> float:
	# the cols raise the whole country round the road with them
	# the land rises less away from the road, so a col climbs a shoulder with the
	# valley falling away below it (the mountains further out are added on top)
	var c := (climbs.height_at(s) if is_nan(col) else col) * (1.0 - 0.65 * smoothstep(60.0, 700.0, d))
	var h := base_height(x, z) * (1.0 - 0.8 * climbs.on_climb(s)) + c + detail.get_noise_2d(x, z) * 1.5
	for k in EndlessBiomes.COUNT:
		if w[k] > 0.001:
			h += w[k] * biomes.relief(k, x, z, d)
	for p: Array in pads:
		var pd := Vector2(x, z).distance_to(p[0])
		if pd < float(p[1]) + float(p[3]):
			# a crag: steep sides, a little rough
			var t := smoothstep(float(p[1]), float(p[1]) + float(p[3]), pd + detail.get_noise_2d(x * 3.0, z * 3.0) * 6.0)
			h = lerpf(p[2], minf(h, p[2]), t) if t < 1.0 else h
	return h


func color(x: float, z: float, h: float, ny: float, rd: float, w: PackedFloat32Array) -> Color:
	var c := Color(0, 0, 0, 0)
	for k in EndlessBiomes.COUNT:
		if w[k] > 0.001:
			c += biomes.color(k, x, z, h, ny) * w[k]
	var a := c.a
	c = c.lerp(DIRT, 1.0 - smoothstep(Route.HALF_WIDTH + 0.5, Route.HALF_WIDTH + 2.5, rd))
	c.a = a
	return c


## Everything a tile needs, computed off the main thread: a dictionary with the
## mesh (and, for near tiles, the heights for scattering props later).
## `road` is [points, distances] from StreamRoute.points_near.
func build_tile(key: Vector2i, far: bool, road: Array) -> Dictionary:
	var size := FAR_TILE if far else TILE
	var step := FAR_STEP if far else STEP
	var n := int(size / step) + 1
	var x0 := key.x * size
	var z0 := key.y * size
	var rp: PackedVector3Array = road[0]
	var rs: PackedFloat32Array = road[1]
	# road distance: exact near the road (stamped from every point), coarse further out
	var g := n + 2   # with a border ring for normals
	var rd := PackedFloat32Array()
	var rh := PackedFloat32Array()
	var rss := PackedFloat32Array()
	rd.resize(g * g)
	rh.resize(g * g)
	rss.resize(g * g)
	rd.fill(1e9)
	if not far:
		var reach := int(ceil(FINE / step))
		for q in rp.size():
			var p := rp[q]
			var ci := int(round((p.x - x0) / step)) + 1
			var cj := int(round((p.z - z0) / step)) + 1
			if ci < -reach or cj < -reach or ci > g + reach or cj > g + reach:
				continue
			for j in range(maxi(cj - reach, 0), mini(cj + reach, g - 1) + 1):
				var dz := z0 + (j - 1) * step - p.z
				for i in range(maxi(ci - reach, 0), mini(ci + reach, g - 1) + 1):
					var dx := x0 + (i - 1) * step - p.x
					var d := sqrt(dx * dx + dz * dz)
					var k := j * g + i
					if d < rd[k]:
						rd[k] = d
						rh[k] = p.y
						rss[k] = rs[q]
	# between switchback legs: the nearest point of another leg too, so the slope
	# between them is blended from both instead of stepping where they meet
	var rd2 := PackedFloat32Array()
	var rh2 := PackedFloat32Array()
	var rss2 := PackedFloat32Array()
	var legs := false
	if not far:
		for q in range(0, rs.size(), 8):
			if climbs.in_switchbacks(rs[q], 100.0):
				legs = true
				break
	if legs:
		rd2.resize(g * g)
		rh2.resize(g * g)
		rss2.resize(g * g)
		rd2.fill(1e9)
		var reach := int(ceil(FINE / step))
		for q in rp.size():
			var p := rp[q]
			var ci := int(round((p.x - x0) / step)) + 1
			var cj := int(round((p.z - z0) / step)) + 1
			if ci < -reach or cj < -reach or ci > g + reach or cj > g + reach:
				continue
			for j in range(maxi(cj - reach, 0), mini(cj + reach, g - 1) + 1):
				var dz := z0 + (j - 1) * step - p.z
				for i in range(maxi(ci - reach, 0), mini(ci + reach, g - 1) + 1):
					var k := j * g + i
					if absf(rs[q] - rss[k]) < OTHER_LEG:
						continue
					var dx := x0 + (i - 1) * step - p.x
					var d := sqrt(dx * dx + dz * dz)
					if d < rd2[k]:
						rd2[k] = d
						rh2[k] = p.y
						rss2[k] = rs[q]
	# coarse distance on a 32 m lattice (every 4th road point), interpolated
	var cs := COARSE if not far else 128.0
	var cn := int(size / cs) + 3
	var cd := PackedFloat32Array()
	var csd := PackedFloat32Array()
	cd.resize(cn * cn)
	csd.resize(cn * cn)
	for j in cn:
		for i in cn:
			var px := x0 + (i - 1) * cs
			var pz := z0 + (j - 1) * cs
			var best := 1e9
			var best_s := 0.0
			for q in range(0, rp.size(), 4):
				var dx := rp[q].x - px
				var dz := rp[q].z - pz
				var dd := dx * dx + dz * dz
				if dd < best:
					best = dd
					best_s = rs[q]
			cd[j * cn + i] = sqrt(best)
			csd[j * cn + i] = best_s
	var heights := PackedFloat32Array()
	heights.resize(g * g)
	var wts := []
	var dist := PackedFloat32Array()
	dist.resize(g * g)
	for j in g:
		var z := z0 + (j - 1) * step
		for i in g:
			var x := x0 + (i - 1) * step
			var k := j * g + i
			var fx := (x - x0) / cs + 1.0
			var fz := (z - z0) / cs + 1.0
			var ii := clampi(int(fx), 0, cn - 2)
			var jj := clampi(int(fz), 0, cn - 2)
			var tx := fx - ii
			var tz := fz - jj
			var d_coarse := lerpf(lerpf(cd[jj * cn + ii], cd[jj * cn + ii + 1], tx), lerpf(cd[(jj + 1) * cn + ii], cd[(jj + 1) * cn + ii + 1], tx), tz)
			var d := minf(rd[k], d_coarse) if rd[k] < FINE else maxf(d_coarse, FINE)
			dist[k] = d
			var s_near := rss[k] if rd[k] < FINE else lerpf(lerpf(csd[jj * cn + ii], csd[jj * cn + ii + 1], tx), lerpf(csd[(jj + 1) * cn + ii], csd[(jj + 1) * cn + ii + 1], tx), tz)
			var w := biomes.weights(s_near)
			wts.append(w)
			var bed := rh[k]
			var col := NAN
			if legs and rd[k] < FINE and rd2[k] < FINE:
				# symmetric in the two legs, so it's the same from either side
				var t := smoothstep(0.2, 0.8, rd[k] / (rd[k] + rd2[k]))
				bed = lerpf(rh[k], rh2[k], t)
				col = lerpf(climbs.height_at(s_near), climbs.height_at(rss2[k]), t)
			var h := natural(x, z, d, w, s_near, col)
			if rd[k] < ROAD_REACH:
				h = lerpf(bed - 0.15, h, smoothstep(Route.HALF_WIDTH + 6.0, ROAD_REACH, rd[k]))
			# far tiles sit under the near ones, well under near the road (their
			# coarse road distance can't match the near tiles' exactly)
			heights[k] = h - ((1.5 + 10.0 * (1.0 - smoothstep(500.0, 900.0, d))) if far else 0.0)
	var b := MeshBuilder.new()
	for j in range(1, g - 1):
		for i in range(1, g - 1):
			var k := j * g + i
			var nrm := Vector3(heights[k - 1] - heights[k + 1], 2.0 * step, heights[k - g] - heights[k + g]).normalized()
			var x := x0 + (i - 1) * step
			var z := z0 + (j - 1) * step
			b.add(Vector3(x, heights[k], z), nrm, color(x, z, heights[k], nrm.y, rd[k] if rd[k] < FINE else 1e9, wts[k]))
	for j in n - 1:
		for i in n - 1:
			var k := j * n + i
			b.tri(k, k + 1, k + n)
			b.tri(k + 1, k + n + 1, k + n)
	var out := {"key": key, "far": far, "mesh": b.commit(), "heights": heights, "dist": dist, "road_d": dist, "weights": wts, "g": g, "step": step, "origin": Vector2(x0, z0)}
	_water(out, rp, rs, rss, rd, csd, cn, cs)
	return out


## The wetland's water: a sheet WATER_DROP m under the road beside it (so it follows
## the road's gentle rise and fall), over the cells where the wetland is and the
## ground dips under it. Adds "water" (a mesh) and "water_y" (per vertex) to `tile`.
func _water(tile: Dictionary, rp: PackedVector3Array, rs: PackedFloat32Array, rss: PackedFloat32Array,
		rd: PackedFloat32Array, csd: PackedFloat32Array, cn: int, cs: float) -> void:
	var g: int = tile.g
	var wts: Array = tile.weights
	var any := false
	for k in range(0, g * g, 7):
		if (wts[k] as PackedFloat32Array)[EndlessBiomes.WETLAND] > 0.0:
			any = true
			break
	if not any or rp.is_empty():
		return
	var step: float = tile.step
	var o: Vector2 = tile.origin
	var heights: PackedFloat32Array = tile.heights
	var wy := PackedFloat32Array()
	wy.resize(g * g)
	for j in g:
		for i in g:
			var k := j * g + i
			var sn := rss[k]
			if rd[k] >= FINE:
				var fx := clampf(float(i - 1) * step / cs + 1.0, 0.0, cn - 1.001)
				var fz := clampf(float(j - 1) * step / cs + 1.0, 0.0, cn - 1.001)
				var ii := int(fx)
				var jj := int(fz)
				sn = lerpf(lerpf(csd[jj * cn + ii], csd[jj * cn + ii + 1], fx - ii), lerpf(csd[(jj + 1) * cn + ii], csd[(jj + 1) * cn + ii + 1], fx - ii), fz - jj)
			wy[k] = _road_y(rp, rs, sn) - EndlessBiomes.WATER_DROP
	tile["water_y"] = wy
	# coarser than the ground: every other vertex on near tiles
	var e := 1 if tile.far else 2
	var b := MeshBuilder.new()
	var idx := {}
	var j0 := 1
	while j0 < g - 1 - e:
		var i0 := 1
		while i0 < g - 1 - e:
			var ks := [j0 * g + i0, j0 * g + i0 + e, (j0 + e) * g + i0 + e, (j0 + e) * g + i0]
			var wet := false
			var under := false
			for k: int in ks:
				if (wts[k] as PackedFloat32Array)[EndlessBiomes.WETLAND] > 0.02:
					wet = true
				if heights[k] < wy[k]:
					under = true
			if wet and under:
				var vi := []
				for k: int in ks:
					if not idx.has(k):
						var x := o.x + (k % g - 1) * step
						var z := o.y + (k / g - 1) * step
						idx[k] = b.add(Vector3(x, wy[k], z), Vector3.UP, Color.WHITE)
					vi.append(idx[k])
				b.tri(vi[0], vi[1], vi[2])
				b.tri(vi[0], vi[2], vi[3])
			i0 += e
		j0 += e
	if not idx.is_empty():
		tile["water"] = b.commit()


## The road's height at road distance `s`, from the (sorted) points a tile was given.
static func _road_y(rp: PackedVector3Array, rs: PackedFloat32Array, s: float) -> float:
	var lo := 0
	var hi := rs.size() - 1
	if s <= rs[0]:
		return rp[0].y
	if s >= rs[hi]:
		return rp[hi].y
	while hi - lo > 1:
		var mid := (lo + hi) / 2
		if rs[mid] <= s:
			lo = mid
		else:
			hi = mid
	return lerpf(rp[lo].y, rp[hi].y, clampf((s - rs[lo]) / maxf(rs[hi] - rs[lo], 0.01), 0.0, 1.0))
