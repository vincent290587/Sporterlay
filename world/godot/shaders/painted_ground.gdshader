// Painted Fields ground: a soft hand-painted look made in the shader. The vertex colour
// (sRGB) is the grass colour; on it go broad blotches in three soft tones (domain-warped
// noise, like dabs of a wide brush) and faint directional strokes. Steep faces become
// rock in flat horizontal bands of warm stone, each band a slightly different shade, with
// a light lip on top and a dark seam below; grass creeps over the lip of each shelf.
shader_type spatial;

#include "res://shaders/toon.gdshaderinc"

uniform vec3 rock_light : source_color = vec3(0.80, 0.77, 0.69);
uniform vec3 rock_mid : source_color = vec3(0.67, 0.64, 0.58);
uniform vec3 rock_dark : source_color = vec3(0.55, 0.53, 0.50);
uniform float band_height = 4.0;   // m per stone band
// Where grass grows (off the road, not steep) the ground takes the colour the grass has
// from afar, with softer blotches, so the grass field has no visible edge (set by
// PaintedBlades; the road and rock keep their own look).
uniform sampler2D road_map : filter_linear, repeat_disable;   // R distance to the road's centre line (fine)
uniform vec2 road_origin = vec2(0.0);   // world xz of its first texel's centre
uniform float road_step = 1.0;
uniform float road_clear = -1.0;   // < 0: no grass cover (no map set)
uniform float grass_tint = 0.78;

varying vec3 wpos;
varying vec3 wnrm;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

vec3 painted_grass(vec3 base, vec2 p) {
	vec2 w = vec2(vnoise(p * 0.045), vnoise(p * 0.045 + vec2(17.3, 4.1))) - 0.5;
	float n = vnoise(p * 0.10 + w * 4.0) * 0.65 + vnoise(p * 0.33 + w * 2.0) * 0.35;
	float tone = smoothstep(0.40, 0.47, n) * 0.5 + smoothstep(0.58, 0.65, n) * 0.5;
	vec3 g = base * mix(0.8, 1.16, tone);
	g = mix(g, g * vec3(1.07, 1.05, 0.82), tone * 0.45);   // the light dabs lean warm
	// strokes: noise stretched along one direction, as if brushed
	vec2 s = mat2(vec2(0.8, 0.6), vec2(-0.6, 0.8)) * p;
	float stroke = vnoise(vec2(s.x * 0.8, s.y * 3.5)) * 0.6 + vnoise(vec2(s.x * 2.1, s.y * 9.0)) * 0.4;
	g *= 1.0 + (stroke - 0.5) * 0.13;
	return g;
}

vec3 painted_rock(vec3 p) {
	float y = p.y / band_height + (vnoise(p.xz * 0.07) - 0.5) * 1.1 + (vnoise(p.xz * 0.3) - 0.5) * 0.25;
	float b = floor(y);
	float f = y - b;
	float hb = hash12(vec2(b, 3.7));
	vec3 r = mix(rock_dark, rock_mid, step(0.2, hb));
	r = mix(r, rock_light, step(0.62, hb));
	r *= 0.94 + 0.12 * vnoise(p.xz * 0.5 + p.y);
	r = mix(r, rock_light * 1.06, smoothstep(0.86, 0.94, f) * 0.55);   // lip
	r *= mix(0.74, 1.0, smoothstep(0.0, 0.07, f));                     // seam
	return r;
}

void fragment() {
	vec3 g = painted_grass(COLOR.rgb, wpos.xz);
	if (road_clear > 0.0) {
		float rd = texture(road_map, ((wpos.xz - road_origin) / road_step + 0.5) / vec2(textureSize(road_map, 0))).r;
		float cover = smoothstep(road_clear - 0.3, road_clear + 0.6, rd);
		g = mix(g, mix(COLOR.rgb, g, 0.35) * grass_tint, cover);
	}
	float edge = (vnoise(wpos.xz * 0.6 + wpos.y) - 0.5) * 0.08;
	float steep = 1.0 - smoothstep(0.66 + edge, 0.76 + edge, wnrm.y);
	vec3 c = mix(g, painted_rock(wpos), steep);
	ALBEDO = srgb_to_linear(c);
	ROUGHNESS = 1.0;
	SPECULAR = 0.0;
}
