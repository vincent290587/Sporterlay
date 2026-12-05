class_name EndlessWeather
extends RefCounted
## The endless road's weather: stretches of 3-7 km, each fair, cloudy, drizzle, mist
## or (alpine only) snow, picked from the seed by the biome it falls in and blended
## over BLEND m. `state(s)` gives what EndlessSky needs to draw it: how overcast the
## sky is, how hard it rains or snows, how thick the low mist is, and how strong the
## drifting cloud shadows are.

enum { FAIR, CLOUDY, DRIZZLE, MIST, SNOW }
const NAMES := ["fair", "cloudy", "drizzle", "mist", "snow"]
const BLEND := 600.0
const REACH := 2.0e6
const KEYS := ["overcast", "rain", "snow", "mist", "shadows"]
## What each kind looks like.
const LOOKS := [
	{"overcast": 0.0, "rain": 0.0, "snow": 0.0, "mist": 0.0, "shadows": 0.55},
	{"overcast": 0.55, "rain": 0.0, "snow": 0.0, "mist": 0.0, "shadows": 0.4},
	{"overcast": 1.0, "rain": 1.0, "snow": 0.0, "mist": 0.15, "shadows": 0.0},
	{"overcast": 0.35, "rain": 0.0, "snow": 0.0, "mist": 1.0, "shadows": 0.1},
	{"overcast": 0.85, "rain": 0.0, "snow": 1.0, "mist": 0.2, "shadows": 0.0},
]
## Chances of each kind per biome (EndlessBiomes order).
const ODDS := [
	[0.5, 0.25, 0.15, 0.1, 0.0],     # valley
	[0.3, 0.3, 0.25, 0.15, 0.0],     # autumn
	[0.35, 0.15, 0.15, 0.35, 0.0],   # dusk forest
	[0.75, 0.25, 0.0, 0.0, 0.0],     # canyon
	[0.25, 0.25, 0.15, 0.35, 0.0],   # wetland
	[0.45, 0.2, 0.0, 0.05, 0.3],     # alpine
]

var starts := PackedFloat32Array()
var kinds := PackedInt32Array()


func setup(seed: int, biomes: EndlessBiomes) -> void:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed + 401
	starts.append(-1e9)
	kinds.append(FAIR)   # the ride starts in fair weather
	var s := rng.randf_range(2500.0, 4500.0)
	var prev := FAIR
	while s < REACH:
		var span := rng.randf_range(3000.0, 7000.0)
		var b := biomes.kinds[biomes._segment(s + span * 0.5)]
		var k := _pick(rng, ODDS[b])
		# never the same twice in a row, unless the biome only has the one
		if k == prev and k != FAIR:
			k = _pick(rng, ODDS[b])
		starts.append(s)
		kinds.append(k)
		prev = k
		s += span


static func _pick(rng: RandomNumberGenerator, odds: Array) -> int:
	var r := rng.randf()
	for k in odds.size():
		r -= float(odds[k])
		if r <= 0.0:
			return k
	return FAIR


func _segment(s: float) -> int:
	var lo := 0
	var hi := starts.size() - 1
	while lo < hi:
		var mid := (lo + hi + 1) / 2
		if starts[mid] <= s:
			lo = mid
		else:
			hi = mid - 1
	return lo


func name_at(s: float) -> String:
	return NAMES[kinds[_segment(s)]]


## The weather at road distance `s`: KEYS -> 0..1, blended between stretches.
func state(s: float) -> Dictionary:
	var k := _segment(s)
	var a := kinds[k]
	var b := a
	var t := 0.0
	if k > 0 and s - starts[k] < BLEND * 0.5:
		a = kinds[k - 1]
		b = kinds[k]
		t = smoothstep(-BLEND * 0.5, BLEND * 0.5, s - starts[k])
	elif k + 1 < starts.size() and starts[k + 1] - s < BLEND * 0.5:
		b = kinds[k + 1]
		t = smoothstep(-BLEND * 0.5, BLEND * 0.5, s - starts[k + 1])
	var out := {}
	for key: String in KEYS:
		out[key] = lerpf(float(LOOKS[a][key]), float(LOOKS[b][key]), t)
	return out
