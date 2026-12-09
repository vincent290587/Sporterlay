class_name EndlessLandmarks
extends Node3D
## Set pieces along the endless road, built from asset packs where they're imported
## (VillageKit: assets/village + assets/props; the local-only Raft pack in
## assets/local/raft), each falling back or skipped when its pack is missing:
##
## - every 10-20 km, by biome: a village the road runs through (valley), a lake with
##   a jetty and a boathouse (autumn), Transylvania's castle on a crag (dusk forest),
##   a natural arch and a ruined desert fort (canyon);
## - on every col's summit: a cairn with a banner;
## - every 1-3 km, a small roadside scene by biome (a farm, a woodcutter's cabin, a
##   chapel with graves, a trading post, a fishing hut with a jetty, a mountain hut).
##
## A landmark is planned when the road reaching it is generated (6 km ahead, before
## its tiles), which registers its pads with the land (EndlessLand.pads: the ground
## levelled, raised or dug for it); it's built as the rider comes within BUILD_AT and
## freed once DROP_AT behind. Villages and lakes keep off the cols.

const BUILD_AT := 2500.0
const DROP_AT := 800.0
const CASTLE_OFF := 115.0
const CASTLE_RISE := 38.0
const VILLAGE_HALF := 150.0   # m of road either side of its middle
const LAKE_OFF := 72.0
const LAKE_R := 52.0

var route: StreamRoute
var land: EndlessLand
var rider: Rider
var seed := 0
var planned: Array = []        # [s, kind, data, node or null]
var _next_s := 0.0
var _index := 0
var _summit := 0               # next col to plan a summit marker for
var _col_sign := 0             # next col to plan its signs for
var _hill_sign := 0            # next hill to plan its sign for
var _scene_s := 0.0            # where the next roadside scene goes
var _scene_i := 0

## Made-up pass names for the signs at the foot of each col.
const COL_NAMES := ["Col de la Roche Blanche", "Col du Pré Sauvage", "Col des Trois Croix",
	"Col de Pierre Haute", "Col du Vent Froid", "Col de la Varenne", "Col des Aiguillettes",
	"Col du Mont Tessard", "Col de l'Ours", "Col des Brumes", "Col du Grand Fau",
	"Col de la Combe Noire", "Col des Sapins", "Col du Clos Martin", "Col de Bellerive",
	"Col des Chamois", "Col du Pas de l'Aigle", "Col de la Croix Rousse"]


func plan_up_to(s_max: float) -> void:
	if _next_s == 0.0:
		_next_s = _gap(0) * 0.6   # the first one comes a little sooner
	while _next_s < s_max:
		var s := _next_s
		var b := land.biomes.kinds[land.biomes._segment(s)]
		# villages and lakes want flat ground in their own biome: the nearest such spot
		# within 6 km either way, or none
		if b == EndlessBiomes.VALLEY or b == EndlessBiomes.AUTUMN:
			var found := -1.0
			for k in 25:
				for sign: float in [1.0, -1.0]:
					var t := s + sign * k * 250.0
					var clear := land.climbs.on_climb(t - VILLAGE_HALF - 100.0) + land.climbs.on_climb(t + VILLAGE_HALF + 100.0) 						+ land.climbs.on_climb(t) == 0.0
					var same := land.biomes.kinds[land.biomes._segment(t - VILLAGE_HALF - 400.0)] == b 						and land.biomes.kinds[land.biomes._segment(t + VILLAGE_HALF + 400.0)] == b
					if found < 0.0 and clear and same and t > _next_s - 6000.0:
						found = t
			if found < 0.0:
				_index += 1
				_next_s = s + _gap(_index)
				continue
			s = found
		var p := route.position_at(s)
		var right := route.right_at(s)
		var fwd := route.tangent_at(s)
		var side := -1.0 if _rand(_index, 1) < 0.5 else 1.0
		match b:
			EndlessBiomes.DUSK:
				var c := p + right * side * CASTLE_OFF
				var h := p.y + CASTLE_RISE
				land.add_pad(Vector2(c.x, c.z), 80.0, h, 38.0)
				_plan(s, "castle", {"centre": Vector3(c.x, h, c.z), "fwd": fwd, "right": right})
			EndlessBiomes.CANYON:
				_plan(s, "arch", {"at": p, "right": right, "fwd": fwd})
				if MegaKit.has_pack("local/raft"):
					var fs := s + 260.0
					var fp := route.position_at(fs)
					var fr := route.right_at(fs) * side
					var fc := fp + fr * 45.0
					land.add_pad(Vector2(fc.x, fc.z), 26.0, fp.y, 18.0)
					_plan(fs, "fort", {"centre": Vector3(fc.x, fp.y, fc.z), "out": fr})
			EndlessBiomes.VALLEY:
				if VillageKit.available():
					var a := s - VILLAGE_HALF - 30.0
					while a <= s + VILLAGE_HALF + 30.0:
						var q := route.position_at(a)
						land.add_pad(Vector2(q.x, q.z), 42.0, q.y - 0.1, 26.0)
						a += 22.0
					_plan(s, "village", {"side": side})
			EndlessBiomes.WETLAND, EndlessBiomes.ALPINE:
				pass   # their scenes come along the road (roadside scenes)
			_:
				var lc := p + right * side * LAKE_OFF
				land.add_pad(Vector2(lc.x, lc.z), LAKE_R, p.y - 7.0, 22.0)
				_plan(s, "lake", {"centre": Vector3(lc.x, p.y, lc.z), "toward": -right * side})
		_index += 1
		_next_s = s + _gap(_index)
	# a marker on every col's summit
	for c: Array in land.climbs.summits(_summit, s_max):
		var ss: float = c[1]
		var sp := route.position_at(ss)
		var sr := route.right_at(ss)
		_plan(ss, "summit", {"at": sp + sr * (Route.HALF_WIDTH + 4.5), "right": sr})
		_summit = int(c[0]) + 1
	_plan_scenes(s_max)
	# signs: a board at the foot of every col (name, length, average grade) and a
	# post every km up it (km to the summit and the next km's grade); a small board
	# at the foot of every hill
	for c: Array in land.climbs.summits(_col_sign, s_max):
		var top: float = float(c[1]) - EndlessClimbs.SUMMIT * 0.5
		var up: float = c[3]
		var foot := top - up
		var rise := route.position_at(top).y - route.position_at(foot).y
		var name: String = COL_NAMES[int(_rand(int(c[0]), 7) * COL_NAMES.size()) % COL_NAMES.size()]
		_plan(foot - 30.0, "sign", _sign_at(foot - 30.0, "%s\n%.1f km  ·  %.1f %%  ·  +%d m" % [name.to_upper(), up / 1000.0, rise / up * 100.0, int(rise)], "col"))
		var k := 1
		while up - k * 1000.0 > 300.0:
			var at := foot + k * 1000.0
			var left := (top - at) / 1000.0
			var g := (route.position_at(minf(at + 1000.0, top)).y - route.position_at(at).y) / minf(1000.0, top - at) * 100.0
			_plan(at, "sign", _sign_at(at, "%.0f km\n%.0f %%" % [ceilf(left), g], "km"))
			k += 1
		_col_sign = int(c[0]) + 1
	for h: Array in land.climbs.hills(_hill_sign, s_max):
		var foot: float = h[1]
		var hu: float = h[2]
		var rise := route.position_at(foot + hu).y - route.position_at(foot).y
		if rise > 12.0:
			_plan(foot - 20.0, "sign", _sign_at(foot - 20.0, "%d m  ·  %.0f %%" % [int(hu), rise / hu * 100.0], "hill"))
		_hill_sign = int(h[0]) + 1


func _plan(s: float, kind: String, data: Dictionary) -> void:
	planned.append([s, kind, data, null])
	if kind != "sign" and kind != "scene":
		print("  landmark: %s at %.1f km" % [kind, s / 1000.0])
	elif kind == "scene" and OS.is_debug_build():
		print("  scene: %s at %.0f m" % [EndlessBiomes.NAMES[int(data.biome)], s])


func _gap(i: int) -> float:
	return lerpf(10000.0, 20000.0, _rand(i, 0))


func _rand(i: int, k: int) -> float:
	var r := RandomNumberGenerator.new()
	r.seed = hash(Vector3i(seed, i, k))
	return r.randf()


func _process(_delta: float) -> void:
	if rider == null:
		return
	var s := rider.distance
	for p: Array in planned:
		var d: float = p[0] - s
		if p[3] == null and d < BUILD_AT and d > -DROP_AT:
			p[3] = _build(p[0], p[1], p[2])
		elif p[3] != null and (d < -DROP_AT or d > BUILD_AT + 500.0):
			(p[3] as Node).queue_free()
			p[3] = null
	planned = planned.filter(func(p: Array) -> bool: return p[3] != null or float(p[0]) - s > -DROP_AT)


func _build(s: float, kind: String, data: Dictionary) -> Node3D:
	var node := Node3D.new()
	add_child(node)
	var rng := RandomNumberGenerator.new()
	rng.seed = hash(Vector2i(seed, int(s)))
	match kind:
		"castle":
			var castle := TransCastle.new()
			castle._rng.seed = rng.randi()
			castle.centre = data.centre
			castle.fwd = data.fwd
			castle.right = data.right
			castle.build(node)
		"arch":
			var mat := ShaderMaterial.new()
			mat.shader = load("res://shaders/canyon_ground.gdshader")
			var mi := MeshInstance3D.new()
			mi.mesh = CanyonRocks._arch(rng, data.at, data.right, data.fwd)
			mi.material_override = mat
			node.add_child(mi)
		"village":
			_village(node, s, data.side, rng)
		"lake":
			_lake(node, data, rng)
		"fort":
			_fort(node, data, rng)
		"summit":
			_summit_marker(node, data, rng)
		"sign":
			_sign(node, data)
		"scene":
			_scene(node, data, rng)
	return node


## Small scenes every 1-3 km, kept off the big landmarks and the biome blends.
func _plan_scenes(s_max: float) -> void:
	if not VillageKit.available():
		return
	if _scene_s == 0.0:
		_scene_s = 900.0
	while _scene_s < s_max:
		var s := _scene_s
		_scene_i += 1
		_scene_s += lerpf(1000.0, 3000.0, _rand(_scene_i, 11))
		var busy := absf(s - _next_s) < 700.0 or land.climbs.in_switchbacks(s, 300.0)
		for pl: Array in planned:
			if pl[1] != "sign" and pl[1] != "scene" and absf(float(pl[0]) - s) < 500.0:
				busy = true
		if busy:
			continue
		var w := land.biomes.weights(s)
		var b := land.biomes.kinds[land.biomes._segment(s)]
		if w[b] < 0.95:
			continue
		var side := -1.0 if _rand(_scene_i, 12) < 0.5 else 1.0
		var p := route.position_at(s)
		var out := route.right_at(s) * side
		var off := 30.0 if b == EndlessBiomes.WETLAND else 24.0
		var c := p + out * off
		# a level yard at road height (an islet just over the water in the wetland)
		var y := p.y - (0.5 if b == EndlessBiomes.WETLAND else 0.1)
		land.add_pad(Vector2(c.x, c.z), 8.0, y, 10.0, 6.0)
		_plan(s, "scene", {"biome": b, "centre": Vector3(c.x, y, c.z), "out": out, "road": p})


## One roadside scene: buildings and props from the village and props kits, laid out
## in a frame whose -z faces the road.
func _scene(node: Node3D, data: Dictionary, rng: RandomNumberGenerator) -> void:
	var kit := VillageKit.new()
	kit.rng.seed = rng.randi()
	var out: Vector3 = data.out
	var c: Vector3 = data.centre
	var road: Vector3 = data.road
	var x := Vector3.UP.cross(out).normalized()
	var f := Transform3D(Basis(x, Vector3.UP, out), c)
	var yaw := _yaw_of(-out)
	var at := func(lx: float, lz: float) -> Vector3:
		return f * Vector3(lx, 0.0, lz)
	match int(data.biome):
		EndlessBiomes.VALLEY:
			# a farm: house, a fence along the road, a wagon and crates of produce
			kit.house(f, 6, 8, 1 + int(rng.randf() < 0.4), "Plaster")
			kit.fence(at.call(-9.0, -9.5), x, 9, func(_px: float, _pz: float) -> float: return c.y)
			kit.prop("village/Prop_Wagon", at.call(6.5, -3.0), yaw + 0.5)
			kit.prop("props/FarmCrate_Apple", at.call(-4.5, -6.0), yaw)
			kit.prop("props/FarmCrate_Carrot", at.call(-3.3, -6.2), yaw + 0.2)
			kit.prop("props/Barrel_Apples", at.call(-5.6, -5.4), 0.0)
		EndlessBiomes.AUTUMN:
			# a woodcutter's cabin with a workbench and a stack of crates
			kit.house(f, 4, 6, 1, "UnevenBrick")
			kit.prop("props/Workbench", at.call(4.0, -2.0), yaw)
			for k in 3:
				kit.prop("props/Crate_Wooden", at.call(-4.0 + k * 0.05, -1.5) + Vector3.UP * (k * 0.8), rng.randf() * 0.4)
			kit.prop("props/Barrel_Apples", at.call(3.0, -4.2), 0.0)
			kit.prop("props/Bench", at.call(0.0, -5.0), yaw)
		EndlessBiomes.DUSK:
			# a chapel with torches at its door and a few graves
			kit.house(f, 4, 6, 1, "UnevenBrick")
			kit.prop("props/Torch_Metal", at.call(-1.6, -3.6), yaw)
			kit.prop("props/Torch_Metal", at.call(1.6, -3.6), yaw)
			var grave := ShaderMaterial.new()
			grave.shader = load("res://shaders/toon_vcol.gdshader")
			for k in 6:
				var g := MeshInstance3D.new()
				var bm := BoxMesh.new()
				bm.size = Vector3(0.55, rng.randf_range(0.7, 1.0), 0.14)
				g.mesh = bm
				g.material_override = grave
				var gx := (k % 3) * 1.8 + 3.8
				var gz := (k / 3) * 2.2 - 2.0
				g.transform = Transform3D(Basis(Vector3.UP, yaw + rng.randf_range(-0.15, 0.15)).rotated(x, rng.randf_range(-0.1, 0.1)), at.call(gx, gz) + Vector3.UP * 0.3)
				node.add_child(g)
		EndlessBiomes.CANYON:
			# a trading post: a stall, barrels, crates, a table and a banner
			kit.prop("props/Stall_Cart_Empty", at.call(0.0, -2.0), yaw)
			kit.prop("props/Table_Large", at.call(-4.5, -1.0), yaw + 0.3)
			for k in 3:
				kit.prop("props/Barrel", at.call(3.5 + k * 0.9, 1.0 + (k % 2) * 0.7), 0.0)
			kit.prop("props/Crate_Wooden", at.call(-2.8, 2.0), 0.3)
			kit.prop("props/Chest_Wood", at.call(-1.6, 2.4), yaw)
			kit.put("village/Prop_Support", Transform3D(Basis(), at.call(5.5, -3.5)))
			kit.put("props/Banner_2", Transform3D(Basis(Vector3.UP, yaw - PI * 0.5), at.call(5.5, -3.5) + Vector3.UP * 3.0))
		EndlessBiomes.WETLAND:
			# a fishing hut on its islet and a jetty out to it from the road
			kit.house(f * Transform3D(Basis(), Vector3(0, 0, 2.0)), 4, 6, 1, "Plaster")
			var from := road + out * (Route.HALF_WIDTH + 0.8)
			var to: Vector3 = at.call(0.0, -1.5)
			var n := int(from.distance_to(to) / 2.0)
			for k in n + 1:
				var q := from.lerp(to, float(k) / maxf(n, 1))
				q.y = lerpf(road.y - 0.2, c.y + 0.15, float(k) / maxf(n, 1))
				kit.put("village/Floor_WoodDark", Transform3D(Basis(Vector3.UP, yaw), q))
				if k % 2 == 1:
					for sx: float in [-0.9, 0.9]:
						kit.put("village/Prop_Support", Transform3D(Basis(), q + x * sx - Vector3.UP * 2.6))
			kit.prop("props/Barrel", at.call(2.6, -2.0), 0.0)
			kit.prop("props/Bucket_Wooden_1", at.call(-2.2, -2.2), 0.0)
		_:
			# a mountain hut: benches and a table out front, a flag, a woodpile
			kit.house(f, 6, 6, 1, "UnevenBrick")
			kit.prop("props/Table_Large", at.call(0.0, -5.5), yaw)
			kit.prop("props/Bench", at.call(0.0, -4.4), yaw)
			kit.prop("props/Bench", at.call(0.0, -6.6), yaw + PI)
			kit.put("village/Prop_Support", Transform3D(Basis(), at.call(-5.0, -4.5)))
			kit.put("props/Banner_1", Transform3D(Basis(Vector3.UP, yaw - PI * 0.5), at.call(-5.0, -4.5) + Vector3.UP * 3.0))
			for k in 4:
				kit.prop("props/Crate_Wooden", at.call(4.0 + (k % 2) * 0.9, -2.0) + Vector3.UP * (k / 2) * 0.8, 0.0)
	kit.build(node, 900.0)


## Where a sign at road distance `s` goes: on the right verge, facing the rider.
func _sign_at(s: float, text: String, style: String) -> Dictionary:
	var p := route.position_at(s)
	var fwd := route.tangent_at(s)
	return {"at": p + route.right_at(s) * (Route.HALF_WIDTH + 1.6), "fwd": fwd, "text": text, "style": style}


## A roadside sign: a white board with a black border on metal posts, the text painted on
## it (Label3D, lit like the board, sized to fit inside the border), facing the rider.
## "col": a big board on two posts; "km": a small post plate like the race's km
## markers; "hill": a small board. (The board used to sit behind its posts, so the text
## ran through the metal, and the text didn't fit or take the light.)
func _sign(node: Node3D, data: Dictionary) -> void:
	var fwd: Vector3 = data.fwd
	var z := -fwd   # towards the rider
	var x := Vector3.UP.cross(z).normalized()
	var face := Basis(x, Vector3.UP, z)
	var at: Vector3 = data.at
	var style: String = data.style
	var size := Vector2(4.6, 2.0) if style == "col" else (Vector2(1.2, 1.05) if style == "km" else Vector2(2.2, 0.8))
	var height := 2.4 if style == "col" else (1.2 if style == "km" else 1.6)
	var border := 0.1 if style == "col" else 0.06
	var post_r := 0.05 if style == "col" else 0.04
	var thick := 0.04
	var post_mat := StandardMaterial3D.new()
	post_mat.albedo_color = Color(0.55, 0.57, 0.6)
	post_mat.metallic = 0.6
	post_mat.roughness = 0.45
	var top := height - 0.3 + size.y - (0.2 if style == "km" else 0.0)
	for px: float in ([-size.x * 0.32, size.x * 0.32] if style == "col" else [0.0]):
		var post := MeshInstance3D.new()
		var pm := CylinderMesh.new()
		pm.top_radius = post_r
		pm.bottom_radius = post_r
		pm.height = top + 0.25
		pm.radial_segments = 10
		post.mesh = pm
		post.material_override = post_mat
		post.transform = Transform3D(face, at + x * px + Vector3.UP * (pm.height * 0.5 - 0.3))
		node.add_child(post)
	# the board in front of the posts: black, with a white face inset by the border
	var centre := at + Vector3.UP * (top - size.y * 0.5) + z * (post_r + thick * 0.5 + 0.005)
	var black := StandardMaterial3D.new()
	black.albedo_color = Color(0.05, 0.05, 0.06)
	black.roughness = 0.7
	var white := StandardMaterial3D.new()
	white.albedo_color = Color(0.93, 0.93, 0.91)
	white.roughness = 0.75
	var corner := 0.18 if style == "col" else 0.09   # rounded like a real road sign
	var back := MeshInstance3D.new()
	back.mesh = _plate(size, corner, thick)
	back.material_override = black
	back.transform = Transform3D(face, centre)
	node.add_child(back)
	var inner := size - Vector2.ONE * border * 2.0
	var front := MeshInstance3D.new()
	front.mesh = _plate(inner, maxf(corner - border, 0.02), 0.004)   # same centre: an even border
	front.material_override = white
	front.transform = Transform3D(face, centre + z * (thick * 0.5 + 0.002))
	node.add_child(front)
	# the text, measured with the label's font and scaled to fill the white face; a col
	# board has its name big on top and the numbers smaller underneath
	var room := inner - Vector2.ONE * (0.16 if style == "col" else 0.06)
	var front_at := centre + z * (thick * 0.5 + 0.006)
	var text: String = data.text
	if style == "col" and text.contains("\n"):
		_sign_text(node, face, front_at + Vector3.UP * room.y * 0.2, text.get_slice("\n", 0), Vector2(room.x, room.y * 0.55))
		_sign_text(node, face, front_at - Vector3.UP * room.y * 0.3, text.get_slice("\n", 1), Vector2(room.x * 0.85, room.y * 0.3))
	else:
		_sign_text(node, face, front_at, text, room)


## A flat plate `size` (m) with rounded corners of radius `r`, `thick` deep, centred on
## the origin, its face towards +z.
static func _plate(size: Vector2, r: float, thick: float) -> ArrayMesh:
	var b := MeshBuilder.new()
	var outline: Array[Vector2] = []
	var outward: Array[Vector2] = []
	var half := size * 0.5 - Vector2.ONE * r
	var steps := 6
	for c in 4:
		var centre := Vector2(half.x * (1.0 if c == 0 or c == 3 else -1.0), half.y * (1.0 if c < 2 else -1.0))
		for k in steps + 1:
			var a := (c + float(k) / steps) * PI * 0.5
			var d := Vector2(cos(a), sin(a))
			outline.append(centre + d * r)
			outward.append(d)
	var n := outline.size()
	var col := Color.WHITE
	var front := b.add(Vector3(0.0, 0.0, thick * 0.5), Vector3.BACK, col)
	var back := b.add(Vector3(0.0, 0.0, -thick * 0.5), Vector3.FORWARD, col)
	var f0 := b.verts.size()
	for p in outline:
		b.add(Vector3(p.x, p.y, thick * 0.5), Vector3.BACK, col)
	var k0 := b.verts.size()
	for p in outline:
		b.add(Vector3(p.x, p.y, -thick * 0.5), Vector3.FORWARD, col)
	var s0 := b.verts.size()
	for i in n:
		var o := Vector3(outward[i].x, outward[i].y, 0.0)
		b.add(Vector3(outline[i].x, outline[i].y, thick * 0.5), o, col)
		b.add(Vector3(outline[i].x, outline[i].y, -thick * 0.5), o, col)
	for i in n:
		var j := (i + 1) % n
		b.tri(front, f0 + i, f0 + j)
		b.tri(back, k0 + i, k0 + j)
		b.quad(s0 + i * 2, s0 + j * 2, s0 + j * 2 + 1, s0 + i * 2 + 1)
	return b.commit()


## Text painted on a sign: centred at `at`, as big as fits in `room` (m).
func _sign_text(node: Node3D, face: Basis, at: Vector3, text: String, room: Vector2) -> void:
	var label := Label3D.new()
	label.text = text
	label.font_size = 64
	label.line_spacing = 4.0
	var font: Font = label.font if label.font else ThemeDB.fallback_font
	var ts := font.get_multiline_string_size(text, HORIZONTAL_ALIGNMENT_CENTER, -1, label.font_size)
	ts.y += text.count("\n") * label.line_spacing
	label.pixel_size = minf(room.x / maxf(ts.x, 1.0), room.y / maxf(ts.y, 1.0))
	label.modulate = Color(0.06, 0.06, 0.07)
	label.outline_size = 0
	label.shaded = true
	label.double_sided = false
	label.alpha_cut = Label3D.ALPHA_CUT_OPAQUE_PREPASS
	label.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	label.transform = Transform3D(face, at)
	node.add_child(label)


## A building frame at the roadside: origin `off` m out on `side`, z pointing away
## from the road, x along it (VillageKit's frame: the front faces the road).
func _frame(s: float, side: float, off: float) -> Transform3D:
	var p := route.position_at(s)
	var z := route.right_at(s) * side
	var x := Vector3.UP.cross(z).normalized()
	return Transform3D(Basis(x, Vector3.UP, z), p + z * off - Vector3.UP * 0.1)


static func _yaw_of(v: Vector3) -> float:
	return atan2(v.x, v.z)


## Houses facing the road on both sides with gaps and fences between them, the church
## set back on one side with market stalls across from it, carts and barrels about.
func _village(node: Node3D, s0: float, church_side: float, rng: RandomNumberGenerator) -> void:
	var kit := VillageKit.new()
	kit.rng.seed = rng.randi()
	for side: float in [-1.0, 1.0]:
		var s := s0 - VILLAGE_HALF
		while s < s0 + VILLAGE_HALF:
			if side == church_side and s > s0 - 26.0 and s < s0 + 14.0:
				s = s0 + 14.0   # room for the church and its tower
				continue
			var w: int = [4, 6, 6, 8][rng.randi() % 4]
			var lens: Array = VillageKit.ROOFS[w]
			var l: int = lens[rng.randi() % lens.size()]
			var floors := 2 if rng.randf() < 0.45 else 1
			var mat := "UnevenBrick" if rng.randf() < 0.3 else "Plaster"
			# Nudge each house along and away from the road and turn it a few
			# degrees, so the row never reads as a perfectly parallel grid.
			var along := s + w * 0.5 + rng.randf_range(-1.0, 1.0)
			var off := Route.HALF_WIDTH + rng.randf_range(4.0, 7.0) + l * 0.5 + rng.randf_range(-0.5, 0.5)
			var yaw := rng.randf_range(-0.08, 0.08)
			var turn := Transform3D(Basis(Vector3.UP, yaw), Vector3())
			var house := _frame(along, side, off) * turn
			kit.house(house, w, l, floors, mat)
			var door := _frame(along, side, off - l * 0.5 - 1.0) * turn
			for _k in rng.randi_range(0, 3):
				var p := door * Vector3(rng.randf_range(-w * 0.5, w * 0.5), 0.0, rng.randf_range(-0.6, 0.6))
				kit.prop(["props/Barrel", "props/Crate_Wooden", "props/Bucket_Wooden_1", "village/Prop_Crate"][rng.randi() % 4], p, rng.randf() * TAU)
			s += w + rng.randf_range(3.2, 7.0)
			if rng.randf() < 0.35:
				var a := _frame(s - 1.5, side, Route.HALF_WIDTH + 3.0)
				kit.fence(a.origin, a.basis.z, 3, func(_x: float, _z: float) -> float: return a.origin.y + 0.1)
	var church := _frame(s0 - 6.0, church_side, Route.HALF_WIDTH + 4.0 + 10.0)
	kit.church(church)
	var square := _frame(s0, -church_side, Route.HALF_WIDTH + 2.5)
	kit.prop("props/Stall_Cart_Empty", square * Vector3(-3.0, 0.0, 0.0), _yaw_of(square.basis.z) + PI)
	kit.prop("props/Stall_Empty", square * Vector3(2.5, 0.0, 0.0), _yaw_of(square.basis.z) + PI)
	kit.prop("props/Bench", church * Vector3(5.0, 0.0, -10.0), _yaw_of(church.basis.z) + PI)
	var wagon := _frame(s0 + 40.0, church_side, Route.HALF_WIDTH + 2.5)
	kit.prop("village/Prop_Wagon", wagon.origin, _yaw_of(wagon.basis.x))
	var n := kit.build(node, 1600.0)
	print("  village built: %d modules" % n)


## A lake in a hollow beside the road: water, a jetty of planks on posts from the
## near shore, a boathouse beside it, and the raft (local pack) moored there.
func _lake(node: Node3D, data: Dictionary, rng: RandomNumberGenerator) -> void:
	var c: Vector3 = data.centre
	var toward: Vector3 = data.toward   # from the lake to the road
	var level := c.y - 1.6
	var water := ShaderMaterial.new()
	water.shader = load("res://shaders/water.gdshader")
	water.set_shader_parameter("shallow", Color(0.30, 0.55, 0.50))
	water.set_shader_parameter("deep", Color(0.10, 0.26, 0.32))
	var disc := CylinderMesh.new()
	disc.top_radius = LAKE_R + 14.0
	disc.bottom_radius = LAKE_R + 14.0
	disc.height = 0.02
	disc.radial_segments = 48
	var wi := MeshInstance3D.new()
	wi.mesh = disc
	wi.material_override = water
	wi.position = Vector3(c.x, level, c.z)
	wi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	node.add_child(wi)
	if not VillageKit.available():
		return
	var kit := VillageKit.new()
	kit.rng.seed = rng.randi()
	var out := -toward
	var yaw := _yaw_of(out)
	var side := out.cross(Vector3.UP).normalized()
	var shore := c + toward * (LAKE_R - 2.0)
	shore.y = level + 0.55
	for k in 9:
		var p := shore + out * (k * 2.0)
		kit.put("village/Floor_WoodDark", Transform3D(Basis(Vector3.UP, yaw), p))
		if k % 2 == 0:
			for sx: float in [-0.9, 0.9]:
				kit.put("village/Prop_Support", Transform3D(Basis(), p + side * sx - Vector3.UP * 2.6))
	kit.prop("props/Barrel", shore + out * 16.0 + side * 0.5, rng.randf() * TAU)
	# the boathouse on the bank beside the jetty, facing the water
	var bh := c + toward * (LAKE_R + 8.0) + side * 10.0
	var z := toward
	var x := Vector3.UP.cross(z).normalized()
	kit.house(Transform3D(Basis(x, Vector3.UP, z), Vector3(bh.x, c.y - 0.3, bh.z)), 4, 6, 1, "Plaster")
	kit.prop("props/Bench", c + toward * (LAKE_R + 6.0) - side * 6.0 + Vector3.UP * (c.y - 0.2 - c.y), yaw)
	kit.build(node, 1600.0)
	if MegaKit.has_pack("local/raft"):
		var raft := MeshInstance3D.new()
		raft.mesh = MegaKit.mesh("local/raft/EA04_Wehicule_Raft_01a", MegaKit.SOLID, MegaKit.PROP)
		raft.position = shore + out * 12.0 + side * 3.5
		raft.position.y = level - 0.5
		raft.rotation.y = yaw + 0.4
		node.add_child(raft)


## A ruined desert fort: two towers joined by broken walls round a yard with a fire,
## a cauldron, barrels, a flag and a washing line (Raft pack, local only).
func _fort(node: Node3D, data: Dictionary, rng: RandomNumberGenerator) -> void:
	var c: Vector3 = data.centre
	var z: Vector3 = data.out
	var x := Vector3.UP.cross(z).normalized()
	var frame := Transform3D(Basis(x, Vector3.UP, z), c)
	var items := [
		["EA04_Bld_Tower_Main_01a", Vector3(-12, 0, -4), 0.3], ["EA04_Bld_Tower_Main_02a", Vector3(12, 0, 6), -2.6],
		["EA04_Bld_Wall_Straight_01a", Vector3(-2, 0, -9), 0.0], ["EA04_Bld_Wall_Straight_01c", Vector3(4, 0, 15), PI],
		["EA04_Bld_Wall_Straight_01e", Vector3(-15, 0, 8), PI * 0.5],
		["EA04_Prop_Fireplace_01a", Vector3(0, 0, 3), 0.0], ["EA04_Prop_cauldron_01a", Vector3(1.2, 0, 3.4), 0.0],
		["EA04_Prop_Barrel_01a", Vector3(-6, 0, 9), 0.0], ["EA04_Prop_Barrel_01a", Vector3(-5, 0, 10.2), 1.0],
		["EA04_Prop_Flag_01a", Vector3(9, 0, -6), 0.0], ["EA04_Prop_washing_Comp", Vector3(-4, 0, -2), 0.6],
		["EA04_Prop_Skull_01a", Vector3(6, 0, -10), 2.0], ["EA04_Prop_cover_01a", Vector3(-8, 0, 2), 0.2],
	]
	for it: Array in items:
		var mi := MeshInstance3D.new()
		mi.mesh = MegaKit.mesh("local/raft/" + it[0], MegaKit.SOLID, MegaKit.PROP)
		mi.transform = frame * Transform3D(Basis(Vector3.UP, it[2] + rng.randf_range(-0.1, 0.1)), it[1] - Vector3.UP * 0.2)
		node.add_child(mi)


## A cairn of stacked stones with a banner on a post, on the road's shoulder at a
## summit.
func _summit_marker(node: Node3D, data: Dictionary, rng: RandomNumberGenerator) -> void:
	var at: Vector3 = data.at - Vector3.UP * 0.2
	var mat := ShaderMaterial.new()
	mat.shader = load("res://shaders/toon_vcol.gdshader")
	for k in 4:
		var mi := MeshInstance3D.new()
		if MegaKit.available():
			mi.mesh = MegaKit.mesh("Rock_Medium_%d" % (rng.randi() % 3 + 1), MegaKit.SOLID, MegaKit.PROP)
		else:
			mi.mesh = Meshes.rock(rng)
			mi.material_override = mat
		mi.position = at + Vector3(rng.randf_range(-0.15, 0.15), k * 0.5, rng.randf_range(-0.15, 0.15))
		mi.scale = Vector3.ONE * (0.75 - k * 0.14)
		mi.rotation.y = rng.randf() * TAU
		node.add_child(mi)
	if VillageKit.available():
		var kit := VillageKit.new()
		var r: Vector3 = data.right
		var post := at + r * 1.6
		kit.put("village/Prop_Support", Transform3D(Basis(), post))
		kit.put("props/Banner_1", Transform3D(Basis(Vector3.UP, _yaw_of(r) - PI * 0.5), post + Vector3.UP * 3.0))
		kit.build(node, 1200.0)
