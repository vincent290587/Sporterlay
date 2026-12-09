class_name Rider
extends Node3D
## First-person rider. This world's own bike physics turn power into speed along the
## route: climbs slow you down on screen, but nothing reaches the trainer.

const GRAVITY := 9.81
const WHEEL_INERTIA_KG := 1.5     # both wheels' rotational inertia, as extra mass (50-55 mm tyres)
const MIN_DRIVE_SPEED := 0.25     # m/s; caps the push force P / v when starting off. At 1.0 the
                                  # cap (P / 1 m/s) was below what a climb takes at low power: 30 W
                                  # on 6.5 % never got going, nor anything under ~60 W from a stop
const MAX_SPEED := 38.0 / 3.6     # m/s: 38 km/h, downhill too
const STEP := 1.0 / 120.0

var total_mass_kg := 86.0         # rider + a ~10 kg gravel bike
var cda := 0.39                   # gravel bike: upright on flared bars, fat tyres
var crr := 0.010                  # 50-55 mm gravel tyres on a mixed road
var air_density := 1.225
var drivetrain_efficiency := 0.976
var eye_height := 1.55
var lane_offset := 1.0            # keep right
var look_ahead := 14.0

var route: Route
var speed := 0.0
var distance := 0.0
var odometer := 0.0
var grade := 0.0
var camera := Camera3D.new()
## A handlebar light, off until L is pressed.
var bike_light := SpotLight3D.new()
var _placed := false


func _ready() -> void:
	camera.fov = 72.0
	camera.near = 0.1
	camera.far = 12000.0
	add_child(camera)
	camera.make_current()
	# on the bars, ~1.05 m up and 0.5 m ahead of the eye, lighting the road ahead
	bike_light.position = Vector3(0.0, -0.5, -0.5)
	bike_light.rotation = Vector3(deg_to_rad(-1.5), 0.0, 0.0)
	bike_light.light_color = Color(0.92, 0.95, 1.0)
	bike_light.light_energy = 10.0
	bike_light.spot_range = 60.0
	bike_light.spot_attenuation = 1.2
	bike_light.spot_angle = 30.0
	bike_light.spot_angle_attenuation = 2.5
	bike_light.light_specular = 0.0   # toon.gdshaderinc: no bands, so no ring in the beam
	bike_light.shadow_enabled = true
	bike_light.visible = false
	add_child(bike_light)


## Forget the camera's smoothing, for a jump to another road.
func reset() -> void:
	_placed = false
	grade = 0.0


func _integrate(watts: float, dt: float) -> void:
	# m dv/dt = P/v - m g (sin a + Crr cos a) - 1/2 rho CdA v^2
	var a := atan(grade / 100.0)
	var drive := watts * drivetrain_efficiency / maxf(speed, MIN_DRIVE_SPEED)
	var resist := total_mass_kg * GRAVITY * (sin(a) + crr * cos(a)) + 0.5 * air_density * cda * speed * speed
	speed = clampf(speed + (drive - resist) / (total_mass_kg + WHEEL_INERTIA_KG) * dt, 0.0, MAX_SPEED)
	# rolling resistance can't push you backwards
	if speed < 0.05 and watts <= 0.0 and grade >= 0.0:
		speed = 0.0


func advance(watts: float, dt: float) -> void:
	# grade follows the road with ~1 s lag, so a kink isn't a jolt
	grade = lerpf(grade, clampf(route.grade_at(distance), -25.0, 25.0), 1.0 - exp(-dt))
	var left := minf(dt, 0.25)
	while left > 0.0:
		var h := minf(left, STEP)
		_integrate(watts, h)
		distance += speed * h
		odometer += speed * h
		left -= h
	distance = fposmod(distance, route.length)
	_place(dt)


func _place(dt: float) -> void:
	var ground := route.position_at(distance) + route.right_at(distance) * lane_offset
	var ahead_s := distance + look_ahead
	var ahead := route.position_at(ahead_s) + route.right_at(ahead_s) * lane_offset
	var eye := ground + Vector3.UP * eye_height
	var target := Transform3D(Basis(), eye).looking_at(ahead + Vector3.UP * eye_height * 0.7, Vector3.UP)
	var q := target.basis.get_rotation_quaternion()
	if _placed:
		q = basis.get_rotation_quaternion().slerp(q, 1.0 - exp(-4.0 * dt))
	transform = Transform3D(Basis(q), eye)
	_placed = true
