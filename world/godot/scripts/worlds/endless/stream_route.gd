class_name StreamRoute
extends Route
## An endless road, generated from the seed as it's needed and dropped behind the
## rider. The same seed always gives the same road: everything is integrated from
## s = 0 (catching up to a far start takes a moment, nothing more).
##
## Heading: a slow wander of at most ±70 deg round one general direction (+x) plus
## smaller bends, so the road always moves on and can never cross itself.
## Height: it follows the land's base height (`base_height`) looked at a little ahead,
## with the grade eased in and capped at BASE_GRADE, plus the cols and hills
## (EndlessClimbs) exactly; the total is capped at MAX_GRADE_E.
##
## Only a window of points is kept: `points[0]` is global index `base`.

const MAX_GRADE_E := 0.095     # the whole road
const BASE_GRADE := 0.05       # the land's own bumps, without cols and hills
const GRADE_RATE := 0.0012     # grade change per metre (0 to 6 % in 50 m)
const LOOK := [60.0, 150.0, 280.0, 420.0]

var base := 0
var base_height: Callable     # (x, z) -> m, the land the road follows
var climb: Callable           # (s) -> m, the cols (EndlessClimbs) on top of it
var on_climb: Callable        # (s) -> 0..1, how much the land is flattened for a col
var switchback: Callable      # (s) -> EndlessClimbs.switchback
var _wander := FastNoiseLite.new()
var _bend := FastNoiseLite.new()
var _wiggle := FastNoiseLite.new()
var _next := 0
var _x := 0.0
var _z := 0.0
var _h := 0.0
var _hb := 0.0                # _h without the cols and hills
var _g := 0.0


func setup(seed: int, height: Callable, climb_at: Callable, on_climb_at: Callable, switchback_at: Callable) -> void:
	base_height = height
	switchback = switchback_at
	climb = climb_at
	on_climb = on_climb_at
	length = 1e12
	spacing = SPACING
	_wander.seed = seed + 31
	_wander.frequency = 0.00035
	_bend.seed = seed + 32
	_bend.frequency = 0.0025
	_wiggle.seed = seed + 33
	_wiggle.frequency = 0.008
	_hb = height.call(0.0, 0.0)
	_h = _hb + climb_at.call(0.0)


## In a switchback section the wander is pinned to its direction at the section's
## middle (so the legs stay parallel) and the legs and hairpins are added on top.
func heading_at(s: float) -> float:
	var h := _free_heading(s)
	var sb: Vector3 = switchback.call(s)
	if sb.z >= 0.0:
		h = lerpf(h, _free_heading(sb.z), sb.x) + sb.y
	return h


func _free_heading(s: float) -> float:
	return 1.2 * _wander.get_noise_1d(s) + 0.35 * _bend.get_noise_1d(s) + 0.12 * _wiggle.get_noise_1d(s)


## Generates points up to road distance `s`.
func ensure(s: float) -> void:
	var want := int(ceil(s / spacing)) + 2
	while _next <= want:
		var sd := _next * spacing
		if _next > 0:
			var a := heading_at(sd - spacing * 0.5)
			_x += cos(a) * spacing
			_z += sin(a) * spacing
			# the land's own bumps, looked at a little ahead and eased in (at most
			# BASE_GRADE); the cols and hills (`climb`) on top of that exactly, so a
			# short hill keeps its shape instead of being smoothed away
			var target := 0.0
			var a2 := heading_at(sd)
			for d: float in LOOK:
				target += base_height.call(_x + cos(a2) * d, _z + sin(a2) * d) * (1.0 - 0.8 * on_climb.call(sd + d))
			target /= LOOK.size()
			var want_g := clampf((target - _hb) / 260.0, -BASE_GRADE, BASE_GRADE)
			_g += clampf(want_g - _g, -GRADE_RATE * spacing, GRADE_RATE * spacing)
			var cg := (float(climb.call(sd)) - float(climb.call(sd - spacing))) / spacing
			_g = clampf(_g, -MAX_GRADE_E - cg, MAX_GRADE_E - cg)
			_hb += _g * spacing
			_h = _hb + climb.call(sd)
		points.append(Vector3(_x, _h, _z))
		_next += 1


## Drops the points before road distance `s`.
func trim(s: float) -> void:
	var k := int(floor(s / spacing)) - base
	if k > 0 and k < points.size() - 4:
		points = points.slice(k)
		base += k


func first_s() -> float:
	return base * spacing


func last_s() -> float:
	return (base + points.size() - 1) * spacing


func position_at(s: float) -> Vector3:
	ensure(s + 4.0)
	var f := maxf(s / spacing - base, 0.0)
	var i := mini(int(f), points.size() - 2)
	return points[i].lerp(points[i + 1], clampf(f - i, 0.0, 1.0))


## Points (with their road distance) within `reach` of the rectangle lo..hi (x, z).
func points_near(lo: Vector2, hi: Vector2, reach: float) -> Array:
	var out_p := PackedVector3Array()
	var out_s := PackedFloat32Array()
	for i in points.size():
		var p := points[i]
		if p.x > lo.x - reach and p.x < hi.x + reach and p.z > lo.y - reach and p.z < hi.y + reach:
			out_p.append(p)
			out_s.append((base + i) * spacing)
	return [out_p, out_s]
