// Painted Fields grass tufts: broad blades in three flat tones from root to tip, in the
// ground's colour (instance colour), swaying in gusts that roll across the field. Tufts
// sink into the ground towards fade_end, so the chunk's visibility cut-off never pops.
shader_type spatial;
render_mode cull_disabled, world_vertex_coords;

#include "res://shaders/toon.gdshaderinc"

uniform vec2 wind_dir = vec2(0.8, 0.6);
uniform float fade_start = 110.0;
uniform float fade_end = 160.0;
uniform float sink = 1.2;

varying vec3 wpos;

void vertex() {
	float k = UV.y * UV.y;
	float sway = UV2.x > 0.0 ? UV2.x : 1.0;
	vec2 d = normalize(wind_dir);
	float gust = sin(dot(VERTEX.xz, d) * 0.08 - TIME * 1.3) * 0.5 + 0.5;
	gust *= 0.55 + 0.45 * sin(dot(VERTEX.xz, vec2(-d.y, d.x)) * 0.025 + TIME * 0.35);
	float flutter = sin(TIME * 2.9 + VERTEX.x * 1.1 + VERTEX.z * 0.7);
	VERTEX.xz += d * (gust * 0.22 + flutter * 0.035) * k * sway;
	VERTEX.y -= gust * 0.07 * k * sway;
	VERTEX.y -= smoothstep(fade_start, fade_end, distance(VERTEX, CAMERA_POSITION_WORLD)) * UV.y * sink;
	NORMAL = vec3(0.0, 1.0, 0.0);
	wpos = VERTEX;
}

void fragment() {
	vec3 base = COLOR.rgb;
	float t = UV.y + (vnoise(wpos.xz * 4.0) - 0.5) * 0.12;
	vec3 c = mix(base * 0.7, base * 1.0, smoothstep(0.22, 0.34, t));
	c = mix(c, base * vec3(1.12, 1.16, 0.95) + vec3(0.02, 0.035, 0.0), smoothstep(0.66, 0.72, t));
	c *= 1.0 + (vnoise(wpos.xz * 0.06) - 0.5) * 0.14;
	ALBEDO = srgb_to_linear(c);
	NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
	ROUGHNESS = 1.0;
	SPECULAR = 0.0;
}
