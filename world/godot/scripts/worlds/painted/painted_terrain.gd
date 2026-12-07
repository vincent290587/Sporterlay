class_name PaintedTerrain
extends ValleyTerrain
## The valley's height field with a different land: a gently rolling field, rocky
## shelves (knolls) standing out of it, and a ring of terraced cliffs. Terraces make the
## steep faces the ground shader paints as banded rock; their flat tops stay grassy.

const FIELD_LIGHT := Color(0.54, 0.68, 0.28)
const FIELD_MID := Color(0.39, 0.57, 0.23)
const FIELD_DEEP := Color(0.26, 0.44, 0.20)
const FIELD_DRY := Color(0.66, 0.64, 0.36)
const PATH := Color(0.62, 0.52, 0.38)

var knolls := FastNoiseLite.new()


func setup(seed: int) -> void:
	super.setup(seed)
	knolls.seed = seed + 9
	knolls.frequency = 0.0065
	knolls.fractal_octaves = 2


## `v` in flat shelves `step` m apart: 40 % of each rise is a steep face.
static func terrace(v: float, step: float) -> float:
	var t := v / step
	return (floorf(t) + smoothstep(0.3, 0.7, t - floorf(t))) * step


## How much a knoll rises here (m, before terracing).
func knoll(x: float, z: float) -> float:
	return smoothstep(0.22, 0.52, knolls.get_noise_2d(x, z)) * 26.0


func natural(x: float, z: float) -> float:
	var h := hills.get_noise_2d(x, z) * 20.0 + detail.get_noise_2d(x, z) * 1.5
	h += terrace(knoll(x, z), 6.5)
	var m := smoothstep(950.0, 1600.0, Vector2(x, z).length())
	if m > 0.0:
		h += terrace(m * (90.0 + 420.0 * (ridges.get_noise_2d(x, z) * 0.5 + 0.5)), 24.0)
	return h


func color_at(x: float, z: float, h: float, ny: float, rd: float) -> Color:
	var t := tint.get_noise_2d(x, z) * 0.5 + 0.5
	var c := FIELD_DEEP.lerp(FIELD_MID, smoothstep(0.2, 0.5, t)).lerp(FIELD_LIGHT, smoothstep(0.55, 0.8, t))
	c = c.lerp(FIELD_DRY, smoothstep(0.6, 0.8, tint.get_noise_2d(x * 2.7 + 400.0, z * 2.7)) * 0.55)
	c = c.lerp(FIELD_DEEP, smoothstep(140.0, 420.0, h) * 0.5)   # shelves high up: darker, cooler
	c = c.lerp(PATH, 1.0 - smoothstep(Route.HALF_WIDTH + 0.3, Route.HALF_WIDTH + 2.2, rd))
	return c
