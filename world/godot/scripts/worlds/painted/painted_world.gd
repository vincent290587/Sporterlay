class_name PaintedWorld
extends RefCounted
## Painted Fields: a wide open field in warm hazy light, ringed by terraced cliffs, with
## rocky shelves rising out of the grass. The look is the point: a soft hand-painted
## ground, chunky low-poly rocks in flat colour bands, and swaying tufts of grass. Every
## texture, mesh and colour here is generated in code (no outside art).

const TITLE := "Painted Fields"

var route := Route.new()


func build(parent: Node3D, seed: int) -> void:
	var terrain := PaintedTerrain.new()
	terrain.setup(seed)
	route.build_loop(_loop(seed), terrain.natural, func(_x: float, _z: float) -> float:
		return -1000.0)
	terrain.carve(route)
	Look.apply(parent, {
		"sky_top": Color(0.42, 0.62, 0.88),
		"sky_horizon": Color(0.98, 0.91, 0.78),
		"sky_ground": Color(0.86, 0.80, 0.66),
		"sun_color": Color(1.0, 0.90, 0.74),
		"sun_sky_color": Color(1.0, 0.92, 0.74),
		"cloud_shade": Color(0.86, 0.82, 0.84),
		"sun_pitch": -32.0,
		"sun_yaw": -125.0,
		"sun_energy": 1.0,
		"ambient": Color(0.74, 0.72, 0.80),
		"ambient_energy": 0.7,
		"fog": Color(0.96, 0.88, 0.74),
		"fog_density": 0.0011,
		"fog_aerial": 0.55,
		"saturation": 1.0,
		"glow_intensity": 0.55,
		"glow_bloom": 0.04,
		"shadow_distance": 300.0,
	})
	PaintedScenery.build(parent, terrain, route, seed)


## A circle whose radius wobbles with periodic noise, so it can't cross itself.
func _loop(seed: int) -> PackedVector2Array:
	var shape := FastNoiseLite.new()
	shape.seed = seed + 40
	shape.frequency = 0.5
	shape.fractal_octaves = 3
	var raw := PackedVector2Array()
	var raw_n := 900
	for n in raw_n:
		var a := TAU * n / raw_n
		var c := Vector2(cos(a), sin(a))
		raw.append(c * (600.0 + 200.0 * shape.get_noise_2dv(c * 1.7)))
	for _i in 4:
		raw = Route.smooth_loop2(raw, 3)
	return raw
