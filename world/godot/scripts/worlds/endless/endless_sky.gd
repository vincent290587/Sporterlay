class_name EndlessSky
extends Node3D
## The endless world's sky, sun (or moon), ambient light and fog, blended every frame
## from the biomes' looks by where the rider is on the road (EndlessBiomes.weights),
## with the time of day (the sun climbs from mid-morning to noon and sinks to a golden
## evening over DAY_S (1 h 30) of riding, then stays there; the dusk forest keeps its moon) and
## the weather (EndlessWeather) laid over them.

## Per biome: sky top/horizon/ground, light colour/energy/pitch/yaw, sun-in-sky
## colour, cloud shade, ambient colour/energy, fog colour/density, saturation, night.
const LOOKS := [
	{"top": Color(0.36, 0.60, 0.90), "horizon": Color(0.80, 0.89, 0.96), "ground": Color(0.62, 0.72, 0.80),
	 "light": Color(1.0, 0.96, 0.88), "energy": 1.15, "pitch": -38.0, "yaw": -35.0, "sun_sky": Color(1.0, 0.95, 0.82),
	 "cloud": Color(0.74, 0.80, 0.90), "ambient": Color(0.62, 0.70, 0.86), "ambient_energy": 0.55,
	 "fog": Color(0.70, 0.80, 0.93), "fog_density": 0.00032, "saturation": 1.08, "night": 0.0},
	{"top": Color(0.40, 0.58, 0.86), "horizon": Color(0.93, 0.87, 0.78), "ground": Color(0.75, 0.70, 0.66),
	 "light": Color(1.0, 0.90, 0.74), "energy": 1.2, "pitch": -28.0, "yaw": -55.0, "sun_sky": Color(1.0, 0.86, 0.62),
	 "cloud": Color(0.80, 0.74, 0.76), "ambient": Color(0.66, 0.66, 0.80), "ambient_energy": 0.55,
	 "fog": Color(0.88, 0.82, 0.76), "fog_density": 0.00036, "saturation": 1.1, "night": 0.0},
	{"top": Color(0.012, 0.016, 0.045), "horizon": Color(0.07, 0.07, 0.13), "ground": Color(0.03, 0.03, 0.05),
	 "light": Color(0.58, 0.66, 0.92), "energy": 0.5, "pitch": -21.0, "yaw": 95.0, "sun_sky": Color(0.95, 0.93, 0.85),
	 "cloud": Color(0.10, 0.10, 0.14), "ambient": Color(0.16, 0.18, 0.32), "ambient_energy": 0.45,
	 "fog": Color(0.045, 0.05, 0.09), "fog_density": 0.0015, "saturation": 0.85, "night": 1.0},
	{"top": Color(0.33, 0.50, 0.78), "horizon": Color(0.99, 0.80, 0.56), "ground": Color(0.80, 0.62, 0.46),
	 "light": Color(1.0, 0.74, 0.46), "energy": 1.45, "pitch": -24.0, "yaw": 70.0, "sun_sky": Color(1.0, 0.70, 0.38),
	 "cloud": Color(0.92, 0.62, 0.50), "ambient": Color(0.52, 0.52, 0.70), "ambient_energy": 0.5,
	 "fog": Color(0.96, 0.76, 0.56), "fog_density": 0.00032, "saturation": 1.12, "night": 0.0},
	# wetland: a soft, hazy morning over still water
	{"top": Color(0.42, 0.57, 0.72), "horizon": Color(0.82, 0.86, 0.82), "ground": Color(0.62, 0.68, 0.64),
	 "light": Color(1.0, 0.94, 0.82), "energy": 1.0, "pitch": -30.0, "yaw": 20.0, "sun_sky": Color(1.0, 0.92, 0.78),
	 "cloud": Color(0.82, 0.84, 0.86), "ambient": Color(0.62, 0.70, 0.74), "ambient_energy": 0.6,
	 "fog": Color(0.78, 0.84, 0.80), "fog_density": 0.0008, "saturation": 1.0, "night": 0.0},
	# alpine: deep blue, crisp and clear, a high sun
	{"top": Color(0.16, 0.40, 0.86), "horizon": Color(0.70, 0.84, 0.97), "ground": Color(0.70, 0.76, 0.84),
	 "light": Color(1.0, 0.98, 0.94), "energy": 1.25, "pitch": -46.0, "yaw": -10.0, "sun_sky": Color(1.0, 0.97, 0.9),
	 "cloud": Color(0.88, 0.90, 0.95), "ambient": Color(0.60, 0.70, 0.90), "ambient_energy": 0.55,
	 "fog": Color(0.78, 0.86, 0.97), "fog_density": 0.00022, "saturation": 1.1, "night": 0.0},
]

var biomes: EndlessBiomes
var weather: EndlessWeather
var rider: Rider
var rain := GPUParticles3D.new()
var snow := GPUParticles3D.new()
var _wind := Vector2.ZERO
## Time of day, 0 morning, 0.5 noon, 1 golden evening; `--tod=0.9` fixes it.
var tod := TOD_START
var _tod_fixed := false
const DAY_S := 5400.0          # riding time from TOD_START to evening (1 h 30)
const TOD_START := 0.05
const MORNING := Color(1.0, 0.84, 0.70)
const EVENING := Color(1.0, 0.70, 0.42)
var _rain_mat: StandardMaterial3D
var env := Environment.new()
var sun := DirectionalLight3D.new()
var sky_mat := ShaderMaterial.new()


func _ready() -> void:
	sky_mat.shader = load("res://shaders/journey_sky.gdshader")
	var sky := Sky.new()
	sky.sky_material = sky_mat
	sky.radiance_size = Sky.RADIANCE_SIZE_64
	sky.process_mode = Sky.PROCESS_MODE_INCREMENTAL
	env.background_mode = Environment.BG_SKY
	env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED
	env.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	env.fog_enabled = true
	env.fog_aerial_perspective = 0.35
	env.fog_sky_affect = 0.0
	env.glow_enabled = true
	env.glow_intensity = 0.5
	env.glow_hdr_threshold = 1.0
	env.adjustment_enabled = true
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)
	sun.shadow_enabled = true
	sun.directional_shadow_max_distance = 350.0
	sun.shadow_blur = 1.5
	add_child(sun)
	_make_precipitation()
	for a: String in OS.get_cmdline_user_args():
		if a.begins_with("--tod="):
			tod = clampf(float(a.substr(6)), 0.0, 1.0)
			_tod_fixed = true
	update(0.0)


func _exit_tree() -> void:
	RenderingServer.global_shader_parameter_set("cloud_shadow", 0.0)


## Rain streaks and snowflakes in a box round the camera, moved with it every frame
## (world-space particles, so they don't slide sideways when the rider turns).
func _make_precipitation() -> void:
	for p: GPUParticles3D in [rain, snow]:
		var is_rain := p == rain
		var pm := ParticleProcessMaterial.new()
		pm.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
		pm.emission_box_extents = Vector3(28.0, 1.0, 28.0) if is_rain else Vector3(22.0, 8.0, 22.0)
		pm.direction = Vector3(0.12, -1.0, 0.05)
		pm.spread = 3.0 if is_rain else 25.0
		pm.initial_velocity_min = 13.0 if is_rain else 1.0
		pm.initial_velocity_max = 16.0 if is_rain else 2.0
		pm.gravity = Vector3.ZERO if is_rain else Vector3(0.15, -0.4, 0.0)
		if not is_rain:
			pm.turbulence_enabled = true
			pm.turbulence_noise_strength = 0.6
			pm.turbulence_noise_scale = 6.0
		var mat := StandardMaterial3D.new()
		mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		mat.albedo_color = Color(0.82, 0.86, 0.92, 0.2) if is_rain else Color(1.0, 1.0, 1.0, 0.9)
		if is_rain:
			_rain_mat = mat
		else:
			# a soft round flake
			var g := Gradient.new()
			g.set_color(0, Color(1, 1, 1, 1))
			g.set_color(1, Color(1, 1, 1, 0))
			var tex := GradientTexture2D.new()
			tex.gradient = g
			tex.fill = GradientTexture2D.FILL_RADIAL
			tex.fill_from = Vector2(0.5, 0.5)
			tex.fill_to = Vector2(0.5, 0.0)
			tex.width = 32
			tex.height = 32
			mat.albedo_texture = tex
		mat.billboard_mode = BaseMaterial3D.BILLBOARD_FIXED_Y if is_rain else BaseMaterial3D.BILLBOARD_PARTICLES
		mat.disable_receive_shadows = true
		var q := QuadMesh.new()
		q.size = Vector2(0.018, 0.7) if is_rain else Vector2(0.11, 0.11)
		q.material = mat
		p.process_material = pm
		p.draw_pass_1 = q
		p.amount = 5000 if is_rain else 7000
		p.lifetime = 1.6 if is_rain else 9.0
		p.preprocess = p.lifetime
		p.local_coords = false
		p.visibility_aabb = AABB(Vector3(-40, -40, -40), Vector3(80, 80, 80))
		p.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		p.emitting = false
		add_child(p)


func _process(delta: float) -> void:
	_wind += Vector2(0.006, 0.0025) * delta   # cloud shadows drift ~20 m/s
	RenderingServer.global_shader_parameter_set("cloud_wind", _wind)
	if rider != null:
		if not _tod_fixed and rider.speed > 0.5:
			tod = minf(tod + delta / DAY_S * (1.0 - TOD_START), 1.0)
		update(rider.distance)
		var cam := get_viewport().get_camera_3d()
		if cam != null:
			var at := cam.global_position
			rain.global_position = at + Vector3(-2.0, 16.0, -1.0)
			snow.global_position = at + Vector3(-2.0, 6.0, 0.0) + cam.global_basis.z * -8.0


func _dir(pitch: float, yaw: float) -> Vector3:
	return Basis.from_euler(Vector3(deg_to_rad(pitch), deg_to_rad(yaw), 0.0)) * Vector3.FORWARD


func update(s: float) -> void:
	var w := biomes.weights(s)
	var v := {}
	var pitch := 0.0
	var yaw := 0.0
	for b in EndlessBiomes.COUNT:
		if w[b] <= 0.0:
			continue
		var look: Dictionary = LOOKS[b]
		for key: String in look:
			if key == "pitch" or key == "yaw":
				continue
			v[key] = look[key] * w[b] + v.get(key, look[key] * 0.0)
		pitch += float(look.pitch) * w[b]
		yaw += float(look.yaw) * w[b]
	# time of day (not under the dusk forest's moon): the sun's height and bearing,
	# and warm low light morning and evening
	var day := 1.0 - float(v.night)
	var high := sin(PI * tod)
	var low := pow(1.0 - high, 1.5) * day
	pitch = lerpf(pitch, -(9.0 + 50.0 * high) + (pitch + 35.0) * 0.25, 0.8 * day)
	yaw += lerpf(-75.0, 75.0, tod) * day
	var warm := MORNING.lerp(EVENING, smoothstep(0.3, 0.9, tod))
	v.light = (v.light as Color).lerp(warm, low * 0.8)
	v.energy = float(v.energy) * lerpf(1.0, 0.85, low)
	v.horizon = (v.horizon as Color).lerp(warm.lerp(Color(1, 1, 1), 0.15), low * 0.65)
	v.top = (v.top as Color).lerp(Color(0.30, 0.42, 0.70), low * 0.4)
	v.sun_sky = (v.sun_sky as Color).lerp(warm, low * 0.85)
	v.cloud = (v.cloud as Color).lerp(warm.darkened(0.05), low * 0.5)
	v.fog = (v.fog as Color).lerp(warm.lerp(Color(1, 1, 1), 0.2), low * 0.45)
	v.ambient = (v.ambient as Color).lerp(Color(0.56, 0.56, 0.74), low * 0.4)
	var dir := _dir(pitch, yaw)
	sun.transform = Transform3D(Basis.looking_at(dir, Vector3.UP), Vector3.ZERO)
	sun.light_color = v.light
	sun.light_energy = v.energy
	sky_mat.set_shader_parameter("top_color", v.top)
	sky_mat.set_shader_parameter("horizon_color", v.horizon)
	sky_mat.set_shader_parameter("ground_color", v.ground)
	sky_mat.set_shader_parameter("sun_color", v.sun_sky)
	sky_mat.set_shader_parameter("moon_color", v.sun_sky)
	sky_mat.set_shader_parameter("cloud_shade", v.cloud)
	sky_mat.set_shader_parameter("night", v.night)
	sky_mat.set_shader_parameter("glow_dir", Vector3(-dir.z, 0.0, dir.x))
	env.ambient_light_color = v.ambient
	env.ambient_light_energy = v.ambient_energy
	env.fog_light_color = v.fog
	env.fog_density = v.fog_density
	env.adjustment_saturation = v.saturation
	env.glow_intensity = lerpf(0.4, 0.8, v.night)
	_apply_weather(s, v)


## Puts the weather over the biome's look `v`: a grey sky and flat light when it's
## overcast, thicker and greyer fog, rain or snow, low mist and cloud shadows.
func _apply_weather(s: float, v: Dictionary) -> void:
	if weather == null:
		return
	var w := weather.state(s)
	var oc: float = w.overcast
	var night: float = v.night
	sky_mat.set_shader_parameter("overcast", oc)
	var grey: Color = v.fog
	var lum := grey.get_luminance()
	grey = grey.lerp(Color(lum, lum * 1.02, lum * 1.06), 0.7)
	grey = grey.lerp(Color(0.66, 0.70, 0.76), 0.6 * (1.0 - night))
	sky_mat.set_shader_parameter("overcast_color", grey)
	sun.light_energy = float(v.energy) * (1.0 - 0.6 * oc)
	sun.shadow_opacity = 1.0 - 0.7 * oc
	env.ambient_light_energy = float(v.ambient_energy) * (1.0 + 0.35 * oc)
	env.fog_light_color = (v.fog as Color).lerp(grey, oc)   # the far land melts into the grey sky
	env.fog_density = float(v.fog_density) * (1.0 + 1.2 * oc + 2.5 * float(w.rain) + 4.0 * float(w.snow) + 1.5 * float(w.mist))
	env.adjustment_saturation = float(v.saturation) * (1.0 - 0.22 * oc)
	# low mist: height fog thick in the hollows, thinning just over the rider's head
	var mist: float = w.mist
	env.fog_height = (rider.global_position.y if rider != null else 0.0) - 1.0
	env.fog_height_density = 0.08 * mist
	RenderingServer.global_shader_parameter_set("cloud_shadow", float(w.shadows) * (1.0 - night))
	rain.emitting = w.rain > 0.02
	rain.amount_ratio = clampf(float(w.rain), 0.0, 1.0)
	_rain_mat.albedo_color = Color(0.82, 0.86, 0.92, 0.2).lerp(Color(0.5, 0.52, 0.6, 0.12), night)
	snow.emitting = w.snow > 0.02
	snow.amount_ratio = clampf(float(w.snow), 0.0, 1.0)
