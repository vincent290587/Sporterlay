class_name EndlessScatter
extends RefCounted
## Where plants and rocks go on a near tile, worked out on the tile's worker thread
## from its heights, road distances and biome weights. Each spot picks a biome by
## its weights, then that biome's rules choose what grows there. Returns one
## Instancer per kind (see EndlessKit).

const CELL := 7.0
const TORCH_GAP := 40.0           # m of road between torch pairs in the dusk forest
const GRASS_PER_SAMPLE := 450     # clumps tried per 4 m of road (was 30: far too thin)
const GRASS_REACH := 150.0
const FAR_GRASS_PER_SAMPLE := 70  # big far clumps from GRASS_REACH out to here
const FAR_GRASS_REACH := 420.0
## The far clumps' tint per biome (EndlessBiomes order; canyon has none).
const GRASS_TINT := [Color(0.55, 0.72, 0.30), Color(0.80, 0.64, 0.33), Color(0.28, 0.36, 0.20),
	Color(0.88, 0.75, 0.48), Color(0.48, 0.60, 0.27), Color(0.58, 0.66, 0.30)]
## Falling leaves' colours ([dark, light]) per autumn tree kind: their crowns' own,
## a touch brighter (a single leaf against the light), and the green broadleaf turning.
const LEAF_COLORS := {
	"orange": [Color(0.70, 0.32, 0.10), Color(1.0, 0.62, 0.22)],
	"red": [Color(0.58, 0.14, 0.08), Color(0.92, 0.34, 0.16)],
	"yellow": [Color(0.70, 0.55, 0.12), Color(1.0, 0.86, 0.30)],
	"birch": [Color(0.75, 0.60, 0.14), Color(1.0, 0.90, 0.40)],
	"broad": [Color(0.55, 0.55, 0.16), Color(0.86, 0.74, 0.26)],
	"beech": [Color(0.40, 0.21, 0.10), Color(0.62, 0.36, 0.16)],
}


static func scatter(tile: Dictionary, road: Array, land: EndlessLand, seed: int) -> Dictionary:
	var biomes := land.biomes
	var key: Vector2i = tile.key
	var rng := RandomNumberGenerator.new()
	rng.seed = hash(Vector3i(key.x, key.y, seed))
	var sets := {}
	var put := func(kind: String, pos: Vector3, yaw: float, sxz: float, sy: float, col: Color) -> void:
		if not sets.has(kind):
			sets[kind] = Instancer.new(128.0)
		(sets[kind] as Instancer).put(pos, yaw, sxz, sy, col)
	var o: Vector2 = tile.origin
	var forest := FastNoiseLite.new()
	forest.seed = seed + 900
	forest.frequency = 0.004
	forest.fractal_octaves = 3
	var leaves := PackedFloat32Array()
	var leaf_rng := RandomNumberGenerator.new()   # its own, so the leaves don't move the trees
	leaf_rng.seed = hash(Vector3i(key.x, key.y, seed + 77))

	# trees, shrubs, cacti, rocks: one candidate per cell
	var x := 0.0
	while x < EndlessLand.TILE:
		var z := 0.0
		while z < EndlessLand.TILE:
			var px := o.x + x + rng.randf() * CELL
			var pz := o.y + z + rng.randf() * CELL
			z += CELL
			var at := _sample(tile, px, pz)
			if at.is_empty():
				continue
			var rd: float = at.rd
			var ny: float = at.ny
			if rd < Route.HALF_WIDTH + 4.0 or ny < 0.78:
				continue
			if land.pad_inside(px, pz, 90.0):   # a clearing round each landmark, so it's seen
				continue
			var b := _pick(rng, at.w)
			if float(at.wy) - float(at.h) > 0.1:
				b = EndlessBiomes.WETLAND   # under the wetland's water (where it meets the next biome): water plants
			var dense := smoothstep(-0.15, 0.35, forest.get_noise_2d(px, pz))
			var pos := Vector3(px, float(at.h) - 0.1, pz)
			var yaw := rng.randf() * TAU
			var tint := Color(1, 1, 1).darkened(rng.randf() * 0.15)
			var r := rng.randf()
			match b:
				EndlessBiomes.VALLEY:
					if r < dense * 0.45 + 0.004:
						var s := rng.randf_range(0.7, 1.35)
						put.call(("pine%d" if rng.randf() < 0.3 else "broad%d") % (rng.randi() % 3), pos, yaw, s, s * rng.randf_range(0.9, 1.2), tint)
					elif r < 0.52 and rng.randf() < 0.05:
						_rock(put, rng, pos, rd)
				EndlessBiomes.AUTUMN:
					if r < dense * 0.55 + 0.006:
						var s := rng.randf_range(0.7, 1.3)
						var pick := rng.randf()
						var kind := "orange" if pick < 0.35 else ("red" if pick < 0.55 else ("yellow" if pick < 0.75 else ("birch" if pick < 0.9 else "broad")))
						var sy := s * rng.randf_range(0.9, 1.15)
						put.call("%s%d" % [kind, rng.randi() % 3], pos, yaw, s, sy, tint)
						if rd < EndlessLeaves.REACH:
							EndlessLeaves.add_tree(leaves, leaf_rng, pos, s, sy, rd, LEAF_COLORS[kind], 0.5 if kind == "broad" else 1.0)
					elif r < 0.65 and rng.randf() < 0.12:
						put.call("bush", pos, yaw, rng.randf_range(0.8, 1.4), rng.randf_range(0.7, 1.1), Color(0.75, 0.55, 0.3).darkened(rng.randf() * 0.2))
				EndlessBiomes.DUSK:
					if r < dense * 0.6 + 0.03:
						var s := rng.randf_range(0.75, 1.3)
						var pick := rng.randf()
						if pick < 0.14:
							put.call("dead%d" % (rng.randi() % 5), pos, yaw, s * 0.8, s * 0.8, Color(0.8, 0.8, 0.85))
						elif pick < 0.22:
							put.call("twisted%d" % (rng.randi() % 5), pos, yaw, s, s, tint)
						elif pick < 0.4:
							var sy := s * rng.randf_range(0.9, 1.1)
							put.call("beech%d" % (rng.randi() % 3), pos, yaw, s, sy, tint.darkened(0.1))
							if rd < EndlessLeaves.REACH:
								EndlessLeaves.add_tree(leaves, leaf_rng, pos, s, sy, rd, LEAF_COLORS["beech"], 0.6)
						else:
							put.call("spruce%d" % (rng.randi() % 3), pos, yaw, s, s * rng.randf_range(0.95, 1.2), tint)
					elif rng.randf() < 0.05:
						_rock(put, rng, pos, rd)
				EndlessBiomes.WETLAND:
					var depth: float = float(at.wy) - float(at.h)
					if depth > 0.1:
						# in the water: lily pads, reeds in the shallows, a drowned tree
						if depth < 1.8 and r < 0.4:
							put.call("lily", Vector3(px, float(at.wy) - 0.02, pz), yaw, rng.randf_range(0.8, 1.6), 1.0, Color.WHITE)
						elif depth < 0.7 and r < 0.75:
							put.call("reeds", pos, yaw, rng.randf_range(1.0, 1.8), rng.randf_range(0.8, 1.3), Color(0.52, 0.60, 0.30).darkened(rng.randf() * 0.2))
						elif r > 0.985:
							put.call("dead%d" % (rng.randi() % 5), pos - Vector3(0, 0.6, 0), yaw, 0.8, 0.8, Color(0.75, 0.75, 0.72))
					elif depth > -0.5 and r < 0.6:
						put.call("reeds", pos, yaw, rng.randf_range(1.0, 1.6), rng.randf_range(0.8, 1.2), Color(0.56, 0.62, 0.32).darkened(rng.randf() * 0.2))
					elif r < dense * 0.5 + 0.05:
						var s := rng.randf_range(0.75, 1.3)
						var pick := rng.randf()
						if pick < 0.45:
							put.call("broad%d" % (rng.randi() % 3), pos, yaw, s * 1.15, s * 0.85, tint.darkened(0.08))
						elif pick < 0.8:
							put.call("birch%d" % (rng.randi() % 3), pos, yaw, s, s, tint)
						else:
							put.call("dead%d" % (rng.randi() % 5), pos, yaw, s * 0.8, s * 0.8, Color(0.75, 0.75, 0.72))
					elif rng.randf() < 0.08:
						put.call("bush", pos, yaw, rng.randf_range(0.8, 1.4), rng.randf_range(0.7, 1.1), Color(0.42, 0.52, 0.26).darkened(rng.randf() * 0.2))
				EndlessBiomes.ALPINE:
					if r < dense * 0.16 + 0.01:
						# stunted spruce, thinning out higher up
						var s := rng.randf_range(0.4, 0.85)
						put.call("spruce%d" % (rng.randi() % 3), pos, yaw, s, s * rng.randf_range(0.9, 1.2), tint)
					elif r < 0.2:
						_rock(put, rng, pos, rd)
					elif r < 0.24:
						put.call("bush", pos, yaw, rng.randf_range(0.6, 1.0), rng.randf_range(0.5, 0.8), Color(0.46, 0.54, 0.30).darkened(rng.randf() * 0.2))
				_:
					if ny < 0.86:
						continue
					if r < 0.04:
						var s := rng.randf_range(0.35, 0.7)
						put.call("juniper%d" % (rng.randi() % 3), pos, yaw, s, s, tint)
					elif r < 0.08:
						var s := rng.randf_range(0.5, 1.1)
						put.call("bush", pos, yaw, s * 1.3, s * 0.8, Color(0.62, 0.66, 0.52).darkened(rng.randf() * 0.2))
					elif r < 0.1 and rd > Route.HALF_WIDTH + 6.0:
						var s := rng.randf_range(0.65, 1.35)
						put.call("saguaro%d" % (rng.randi() % 4), pos, yaw, s, s, tint)
					elif r < 0.13:
						var s := rng.randf_range(0.6, 1.3)
						put.call(("barrel%d" if rng.randf() < 0.5 else "pear%d") % (rng.randi() % 2), pos, yaw, s, s, tint)
					elif r < 0.135 and rd > 20.0:
						var h := rng.randf_range(5.0, 15.0)
						put.call("hoodoo%d" % (rng.randi() % 2), pos - Vector3(0, 0.5, 0), yaw, rng.randf_range(1.6, 3.0) * (0.6 + h / 25.0), h, tint)
					elif r < 0.15:
						_rock(put, rng, pos, rd)
		x += CELL
	if not leaves.is_empty():
		tile["leaves"] = leaves

	# grass and flowers by the road, thinning out to GRASS_REACH (a carpet near the
	# road, as dense as the giant world's); ferns in the dusk forest
	var rp: PackedVector3Array = road[0]
	var patches := FastNoiseLite.new()
	patches.seed = seed + 901
	patches.frequency = 0.03
	patches.fractal_octaves = 2
	for q in range(0, rp.size(), 2):
		var p := rp[q]
		if p.x < o.x - FAR_GRASS_REACH or p.z < o.y - FAR_GRASS_REACH or p.x > o.x + EndlessLand.TILE + FAR_GRASS_REACH or p.z > o.y + EndlessLand.TILE + FAR_GRASS_REACH:
			continue
		# beyond the carpet: fewer, bigger clumps, so the land further out isn't bare
		for _k in FAR_GRASS_PER_SAMPLE:
			var a := rng.randf() * TAU
			var dist := rng.randf_range(GRASS_REACH - 30.0, FAR_GRASS_REACH)
			var px := p.x + cos(a) * dist
			var pz := p.z + sin(a) * dist
			if px < o.x or pz < o.y or px >= o.x + EndlessLand.TILE or pz >= o.y + EndlessLand.TILE:
				continue
			var at := _sample(tile, px, pz)
			if at.is_empty() or float(at.ny) < 0.82 or float(at.wy) > float(at.h) - 0.2 or float(at.rd) < GRASS_REACH - 60.0:
				continue   # (the road may wind back near this point further along)
			var b := _pick(rng, at.w)
			if b == EndlessBiomes.CANYON or (b == EndlessBiomes.DUSK and rng.randf() < 0.5):
				continue
			var tall := smoothstep(-0.3, 0.4, patches.get_noise_2d(px, pz))
			put.call("grass_far", Vector3(px, float(at.h) - 0.1, pz), rng.randf() * TAU, rng.randf_range(2.6, 3.4),
				lerpf(0.6, 1.2, tall) * rng.randf_range(0.85, 1.1), (GRASS_TINT[b] as Color).darkened(rng.randf() * 0.15))
		if p.x < o.x - GRASS_REACH or p.z < o.y - GRASS_REACH or p.x > o.x + EndlessLand.TILE + GRASS_REACH or p.z > o.y + EndlessLand.TILE + GRASS_REACH:
			continue
		# across the road from this point (a random direction would also land on the
		# road itself, along it)
		# (the tile's road points can have gaps where the road leaves and comes back)
		var rs: PackedFloat32Array = road[1]
		var tg := Vector2.ZERO
		if q + 1 < rp.size() and rs[q + 1] - rs[q] < 3.0:
			tg = Vector2(rp[q + 1].x - p.x, rp[q + 1].z - p.z).normalized()
		elif q > 0 and rs[q] - rs[q - 1] < 3.0:
			tg = Vector2(p.x - rp[q - 1].x, p.z - rp[q - 1].z).normalized()
		else:
			continue
		var rt := Vector2(-tg.y, tg.x)
		for _k in GRASS_PER_SAMPLE:
			var u := rng.randf()
			var dist := (Route.HALF_WIDTH + 0.6 + u * u * GRASS_REACH) * (1.0 if rng.randf() < 0.5 else -1.0)
			var along := rng.randf_range(-2.0, 2.0)
			var px := p.x + rt.x * dist + tg.x * along
			var pz := p.z + rt.y * dist + tg.y * along
			if absf(dist) < 12.0 and _near_road(rp, q, px, pz, Route.HALF_WIDTH + 0.5):
				continue   # on a bend: it would fall on the road further along
			if px < o.x or pz < o.y or px >= o.x + EndlessLand.TILE or pz >= o.y + EndlessLand.TILE:
				continue
			var at := _sample(tile, px, pz)
			if at.is_empty() or float(at.rd) < Route.HALF_WIDTH + 0.6 or float(at.ny) < 0.8:
				continue
			if land.pad_inside(px, pz, 4.0):
				continue   # no grass through the village houses or in the lake
			var b := _pick(rng, at.w)
			if float(at.wy) - float(at.h) > 0.1:
				b = EndlessBiomes.WETLAND
			var pos := Vector3(px, float(at.h) - 0.03, pz)
			var yaw := rng.randf() * TAU
			var r := rng.randf()
			match b:
				EndlessBiomes.VALLEY:
					var tall := smoothstep(-0.3, 0.4, patches.get_noise_2d(px, pz))
					if r < 0.35:
						put.call("grass_short", pos, yaw, rng.randf_range(1.0, 1.6), rng.randf_range(0.7, 1.1), Color(0.62, 0.78, 0.36).darkened(rng.randf() * 0.2))
					elif r < 0.85:
						put.call("grass_mid", pos, yaw, rng.randf_range(1.0, 1.6), lerpf(0.7, 1.3, tall) * rng.randf_range(0.85, 1.1), Color(0.55, 0.72, 0.30).darkened(rng.randf() * 0.2))
					elif r < 0.93:
						put.call("grass_tall", pos, yaw, rng.randf_range(0.8, 1.2), rng.randf_range(0.7, 1.0), Color(0.62, 0.74, 0.34))
					else:
						put.call("flowers_y" if rng.randf() < 0.5 else "flowers_p", pos, yaw, 1.0, rng.randf_range(0.7, 1.1), Color.WHITE)
				EndlessBiomes.AUTUMN:
					if r < 0.55:
						put.call("grass_mid", pos, yaw, rng.randf_range(0.8, 1.3), rng.randf_range(0.7, 1.1), Color(0.84, 0.70, 0.36).darkened(rng.randf() * 0.2))
					elif r < 0.9:
						put.call("grass_tall", pos, yaw, rng.randf_range(0.8, 1.2), rng.randf_range(0.7, 1.0), Color(0.78, 0.56, 0.30).darkened(rng.randf() * 0.2))
					else:
						put.call("grass_short", pos, yaw, 1.2, 0.8, Color(0.70, 0.62, 0.32))
				EndlessBiomes.DUSK:
					if r < 0.25 and float(at.rd) > Route.HALF_WIDTH + 1.8:
						put.call("fern", pos, yaw, rng.randf_range(0.7, 1.3), rng.randf_range(0.7, 1.3), Color(0.45, 0.5, 0.42).darkened(rng.randf() * 0.3))
					elif r < 0.6:
						put.call("grass_mid", pos, yaw, rng.randf_range(0.8, 1.2), rng.randf_range(0.7, 1.0), Color(0.30, 0.38, 0.22).darkened(rng.randf() * 0.2))
				EndlessBiomes.WETLAND:
					var depth: float = float(at.wy) - float(at.h)
					if depth > 0.5:
						if r < 0.3:
							put.call("lily", Vector3(px, float(at.wy) - 0.02, pz), yaw, rng.randf_range(0.6, 1.2), 1.0, Color.WHITE)
					elif depth > -0.4:
						if r < 0.55:
							put.call("reeds", pos, yaw, rng.randf_range(0.9, 1.5), rng.randf_range(0.8, 1.3), Color(0.54, 0.62, 0.30).darkened(rng.randf() * 0.2))
					elif r < 0.5:
						put.call("grass_tall", pos, yaw, rng.randf_range(0.8, 1.2), rng.randf_range(0.7, 1.1), Color(0.52, 0.62, 0.28).darkened(rng.randf() * 0.2))
					elif r < 0.85:
						put.call("grass_mid", pos, yaw, rng.randf_range(0.8, 1.3), rng.randf_range(0.7, 1.1), Color(0.46, 0.58, 0.26).darkened(rng.randf() * 0.2))
					elif r < 0.9:
						put.call("flowers_y", pos, yaw, 1.0, rng.randf_range(0.6, 0.9), Color.WHITE)
				EndlessBiomes.ALPINE:
					if r < 0.45:
						put.call("grass_short", pos, yaw, rng.randf_range(0.8, 1.3), rng.randf_range(0.6, 0.9), Color(0.58, 0.66, 0.30).darkened(rng.randf() * 0.2))
					elif r < 0.65:
						put.call("grass_mid", pos, yaw, rng.randf_range(0.8, 1.2), rng.randf_range(0.5, 0.8), Color(0.62, 0.66, 0.34).darkened(rng.randf() * 0.2))
					elif r < 0.8:
						put.call("flowers_p" if rng.randf() < 0.6 else "flowers_y", pos, yaw, 1.0, rng.randf_range(0.5, 0.8), Color.WHITE)
					elif r < 0.84:
						_rock(put, rng, pos, float(at.rd))
				_:
					if rng.randf() < 0.65:
						continue   # the desert stays sparse
					if r < 0.35:
						put.call("grass_short", pos, yaw, rng.randf_range(0.8, 1.5), rng.randf_range(0.6, 1.2), Color(0.88, 0.75, 0.48).darkened(rng.randf() * 0.2))
					elif r < 0.55:
						put.call("grass_tall", pos, yaw, rng.randf_range(0.7, 1.1), rng.randf_range(0.5, 0.85), Color(0.92, 0.80, 0.52).darkened(rng.randf() * 0.15))
					elif r < 0.62:
						put.call("flowers_y", pos, yaw, 1.0, rng.randf_range(0.6, 0.9), Color.WHITE)
	_night(tile, road, biomes, put, rng)
	return sets


## The dusk forest's torches (a pair every TORCH_GAP m of road, each flame recorded in
## tile["fires"] for EndlessNight's lights) and bats (tile["bats"]): groups low over
## the road every ~30 m and a big flock hunting over the trees every ~300 m. Life size
## (25-45 cm across, EndlessNight.BAT_SPAN), flown in bat_hunt.gdshader.
static func _night(tile: Dictionary, road: Array, biomes: EndlessBiomes, put: Callable, rng: RandomNumberGenerator) -> void:
	var rp: PackedVector3Array = road[0]
	var rs: PackedFloat32Array = road[1]
	var o: Vector2 = tile.origin
	var fires := PackedVector3Array()
	var bats := PackedFloat32Array()
	var add_bat := func(c: Vector3, r: float, h: float) -> void:
		var w := rng.randf_range(4.5, 8.0) / r * (-1.0 if rng.randf() < 0.3 else 1.0)
		var size := rng.randf_range(EndlessNight.BAT_SPAN.x, EndlessNight.BAT_SPAN.y) / EndlessNight.BAT_MESH_SPAN
		bats.append_array(PackedFloat32Array([c.x, c.y, c.z, size, r, w, h, rng.randf() * TAU]))
	for q in rp.size():
		var p := rp[q]
		if p.x < o.x or p.z < o.y or p.x >= o.x + EndlessLand.TILE or p.z >= o.y + EndlessLand.TILE:
			continue   # each road point belongs to one tile
		var dusk := biomes.weights(rs[q])[EndlessBiomes.DUSK]
		if dusk < 0.5:
			continue
		var tg := Vector2.ZERO
		if q + 1 < rp.size() and rs[q + 1] - rs[q] < 3.0:
			tg = Vector2(rp[q + 1].x - p.x, rp[q + 1].z - p.z).normalized()
		elif q > 0 and rs[q] - rs[q - 1] < 3.0:
			tg = Vector2(p.x - rp[q - 1].x, p.z - rp[q - 1].z).normalized()
		else:
			continue
		var rt := Vector3(-tg.y, 0.0, tg.x)
		var step := int(rs[q] / 2.0)
		if step % int(TORCH_GAP / 2.0) == 0:
			for side: float in [-1.0, 1.0]:
				var base := p + rt * side * (Route.HALF_WIDTH + 1.1) + Vector3.DOWN * 0.1
				put.call("torch", base, rng.randf() * TAU, 1.0, rng.randf_range(0.95, 1.08), Color.WHITE)
				put.call("flame", base + Vector3.UP * 2.45, rng.randf() * TAU, 1.0, 1.0, Color.WHITE)
				fires.append(base + Vector3.UP * 2.75)
		# bats: a group of 5-20 hunting low over the road, through the torchlight (a
		# black bat against the night sky can't be seen)...
		if rng.randf() < 2.0 / 30.0 * dusk:
			var c := p + rt * rng.randf_range(-12.0, 12.0)
			for _j in rng.randi_range(5, 20):
				add_bat.call(c, rng.randf_range(4.0, 14.0), rng.randf_range(3.0, 9.0))
		# ...and now and then a big flock over the trees by the road
		if rng.randf() < 2.0 / 300.0 * dusk:
			var c := p + rt * rng.randf_range(-25.0, 25.0)
			for _j in rng.randi_range(30, 50):
				add_bat.call(c, rng.randf_range(10.0, 30.0), rng.randf_range(6.0, 16.0))
	if not fires.is_empty():
		tile["fires"] = fires
	if not bats.is_empty():
		tile["bats"] = bats


static func _rock(put: Callable, rng: RandomNumberGenerator, pos: Vector3, rd: float) -> void:
	var big := rng.randf() < 0.1
	var s := (rng.randf_range(2.5, 6.0) if big else rng.randf_range(0.5, 1.5)) * 0.6
	if rd < Route.HALF_WIDTH + 1.0 + s * 1.4:
		return
	put.call("rock%d" % (rng.randi() % 3), pos - Vector3(0, s * 0.15, 0), rng.randf() * TAU, s, s * rng.randf_range(0.6, 1.0), Color(1, 1, 1).darkened(rng.randf() * 0.2))


## Whether (x, z) is within `d` of the road points a few either side of `q`.
static func _near_road(rp: PackedVector3Array, q: int, x: float, z: float, d: float) -> bool:
	for j in range(maxi(q - 6, 0), mini(q + 7, rp.size())):
		var dx := rp[j].x - x
		var dz := rp[j].z - z
		if dx * dx + dz * dz < d * d:
			return true
	return false


## Picks a biome by the weights.
static func _pick(rng: RandomNumberGenerator, w: PackedFloat32Array) -> int:
	var r := rng.randf()
	for b in EndlessBiomes.COUNT:
		r -= w[b]
		if r <= 0.0:
			return b
	return EndlessBiomes.COUNT - 1


## Height, slope, road distance and biome weights at a point of the tile.
static func _sample(tile: Dictionary, x: float, z: float) -> Dictionary:
	var g: int = tile.g
	var step: float = tile.step
	var o: Vector2 = tile.origin
	var fx := (x - o.x) / step + 1.0
	var fz := (z - o.y) / step + 1.0
	var i := int(fx)
	var j := int(fz)
	if i < 1 or j < 1 or i >= g - 2 or j >= g - 2:
		return {}
	var hs: PackedFloat32Array = tile.heights
	var k := j * g + i
	var tx := fx - i
	var tz := fz - j
	var h := lerpf(lerpf(hs[k], hs[k + 1], tx), lerpf(hs[k + g], hs[k + g + 1], tx), tz)
	var nrm := Vector3(hs[k - 1] - hs[k + 1], 2.0 * step, hs[k - g] - hs[k + g]).normalized()
	var rd: PackedFloat32Array = tile.road_d
	var wy := -1e9
	if tile.has("water_y"):
		wy = (tile.water_y as PackedFloat32Array)[k]
	return {"h": h, "ny": nrm.y, "rd": rd[k], "w": tile.weights[k], "wy": wy}
