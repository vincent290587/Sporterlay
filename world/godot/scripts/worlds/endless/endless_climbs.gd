class_name EndlessClimbs
extends RefCounted
## The endless road's cols: every 4-10 km a climb of 150-450 m over 3-7 km (about
## 5 % on average, the steepest ramps ~9 %), a short summit, and a descent. Between
## the cols, short hills: 20-90 m over 0.5-1.6 km (3-5.5 % on average, ramps up to
## ~8.5 %), with 0.6-2.8 km of flat road between them, so the road is never flat for
## long. The profile is a function of road distance; the road follows it exactly
## (StreamRoute) and the land rises with it round the road (EndlessLand), so it's a
## pass, not a ramp. Thread-safe after setup().

const FIRST := 3000.0
const REACH := 2.0e6
const SUMMIT := 250.0
const HILL_TOP := 60.0

var starts := PackedFloat32Array()    # where each climb starts...
var ups := PackedFloat32Array()       # ...its length up
var heights := PackedFloat32Array()   # ...how high it goes
var downs := PackedFloat32Array()     # ...its descent
var hill_starts := PackedFloat32Array()   # the short hills between them, same layout
var hill_ups := PackedFloat32Array()
var hill_heights := PackedFloat32Array()
var hill_downs := PackedFloat32Array()


## The wetland stays flat (its water follows the road): cols and hills keep out of it.
var biomes: EndlessBiomes


func setup(seed: int, p_biomes: EndlessBiomes) -> void:
	biomes = p_biomes
	var rng := RandomNumberGenerator.new()
	rng.seed = seed + 55
	var s := FIRST + rng.randf_range(0.0, 3000.0)
	var prev_end := 1000.0   # where the last col ended: hills fill the gap from there
	while s < REACH:
		var up := rng.randf_range(3000.0, 7000.0)
		var grade := rng.randf_range(0.04, 0.058)   # average: the eased profile's steepest is ~1.57 x
		var h := clampf(up * grade, 150.0, 450.0)
		var down := up * rng.randf_range(0.8, 1.3)
		var wet := _wet_end(s, s + up + SUMMIT + down)
		if wet > 0.0:
			s = wet + rng.randf_range(1000.0, 3000.0)
			continue
		_hills(rng, prev_end, s)
		starts.append(s)
		ups.append(up)
		heights.append(h)
		downs.append(down)
		prev_end = s + up + SUMMIT + down
		s = prev_end + rng.randf_range(4000.0, 10000.0)


## Short hills between a col's end `a` and the next col's start `b`, clear of both
## and of the wetland.
func _hills(rng: RandomNumberGenerator, a: float, b: float) -> void:
	var t := a + rng.randf_range(600.0, 2000.0)
	while true:
		var hu := rng.randf_range(500.0, 1600.0)
		var hh := clampf(hu * rng.randf_range(0.03, 0.055), 20.0, 90.0)
		var hd := hu * rng.randf_range(0.7, 1.4)
		if t + hu + HILL_TOP + hd > b - 1200.0:
			return
		var wet := _wet_end(t, t + hu + HILL_TOP + hd)
		if wet > 0.0:
			t = wet + rng.randf_range(300.0, 1500.0)
			continue
		hill_starts.append(t)
		hill_ups.append(hu)
		hill_heights.append(hh)
		hill_downs.append(hd)
		t += hu + HILL_TOP + hd + rng.randf_range(600.0, 2800.0)


## Where the wetland that [a, b] (with a margin) runs into ends, or -1 if it doesn't.
func _wet_end(a: float, b: float) -> float:
	var margin := EndlessBiomes.BLEND
	var k := biomes._segment(a - margin)
	while k < biomes.starts.size() and biomes.starts[k] < b + margin:
		if biomes.kinds[k] == EndlessBiomes.WETLAND:
			return biomes.starts[k + 1] if k + 1 < biomes.starts.size() else 1e12
		k += 1
	return -1.0


func _index(s: float) -> int:
	return _find(starts, s)


static func _find(list: PackedFloat32Array, s: float) -> int:
	var lo := 0
	var hi := list.size() - 1
	if hi < 0 or s < list[0]:
		return -1
	while lo < hi:
		var mid := (lo + hi + 1) / 2
		if list[mid] <= s:
			lo = mid
		else:
			hi = mid - 1
	return lo


static func _profile(t: float, up: float, h: float, top: float, down: float) -> float:
	if t < 0.0:
		return 0.0
	if t < up:
		return h * (0.5 - 0.5 * cos(PI * t / up))
	t -= up
	if t < top:
		return h
	t -= top
	if t < down:
		return h * (0.5 + 0.5 * cos(PI * t / down))
	return 0.0


## Height added at road distance `s`.
func height_at(s: float) -> float:
	var out := 0.0
	var i := _index(s)
	if i >= 0:
		out += _profile(s - starts[i], ups[i], heights[i], SUMMIT, downs[i])
	var j := _find(hill_starts, s)
	if j >= 0:
		out += _profile(s - hill_starts[j], hill_ups[j], hill_heights[j], HILL_TOP, hill_downs[j])
	return out


## 1 on a col or a hill (from a little before its foot to a little after its end), 0
## away from them: the land's own bumps are flattened under it so the profile is
## clean, and villages and lakes keep off it. The wetland counts as one too: its
## land is as flat as a col's.
func on_climb(s: float) -> float:
	var out := 0.0
	var i := _index(s + 400.0)
	if i >= 0:
		var a := starts[i]
		var e := a + ups[i] + SUMMIT + downs[i]
		out = smoothstep(a - 400.0, a, s) * (1.0 - smoothstep(e, e + 400.0, s))
	var j := _find(hill_starts, s + 150.0)
	if j >= 0:
		var a := hill_starts[j]
		var e := a + hill_ups[j] + HILL_TOP + hill_downs[j]
		out = maxf(out, smoothstep(a - 150.0, a, s) * (1.0 - smoothstep(e, e + 150.0, s)))
	return maxf(out, biomes.weights(s)[EndlessBiomes.WETLAND])


## The summit (road distance of its middle) and height of each climb starting
## before `s_max`, from index `from`.
func summits(from: int, s_max: float) -> Array:
	var out := []
	for i in range(from, starts.size()):
		if starts[i] > s_max:
			break
		out.append([i, starts[i] + ups[i] + SUMMIT * 0.5, heights[i], ups[i]])
	return out


## The short hills starting before `s_max`, from index `from`: [index, start, length
## up, height].
func hills(from: int, s_max: float) -> Array:
	var out := []
	for i in range(from, hill_starts.size()):
		if hill_starts[i] > s_max:
			break
		out.append([i, hill_starts[i], hill_ups[i], hill_heights[i]])
	return out
