// Painted Fields rocks: chunky faceted rocks in flat colour bands across the model
// (they turn and scale with the rock), the instance colour as a tint, and a cap of
// grass on faces that look up.
shader_type spatial;

#include "res://shaders/toon.gdshaderinc"

uniform vec3 rock_light : source_color = vec3(0.80, 0.77, 0.69);
uniform vec3 rock_mid : source_color = vec3(0.67, 0.64, 0.58);
uniform vec3 rock_dark : source_color = vec3(0.55, 0.53, 0.50);
uniform vec3 cap_color : source_color = vec3(0.40, 0.57, 0.23);
uniform float bands = 3.2;   // bands per model unit of height

varying vec3 lpos;
varying vec3 wpos;
varying vec3 wnrm;

void vertex() {
	lpos = VERTEX;
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnrm = normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz);
}

void fragment() {
	vec2 seed = MODEL_MATRIX[3].xz;   // per instance
	float y = lpos.y * bands + (vnoise(lpos.xz * 2.2 + seed) - 0.5) * 0.7;
	float b = floor(y);
	float f = y - b;
	float hb = hash12(vec2(b, 1.3) + floor(seed));
	vec3 r = mix(rock_dark, rock_mid, step(0.28, hb));
	r = mix(r, rock_light, step(0.7, hb));
	r = mix(r, rock_light * 1.06, smoothstep(0.84, 0.93, f) * 0.5);
	r *= mix(0.8, 1.0, smoothstep(0.0, 0.08, f));
	r *= COLOR.rgb;
	float cap = smoothstep(0.74, 0.86, wnrm.y + (vnoise(wpos.xz * 1.7) - 0.5) * 0.25);
	vec3 c = mix(r, cap_color * (0.9 + 0.2 * vnoise(wpos.xz * 0.8)), cap);
	ALBEDO = srgb_to_linear(c);
	ROUGHNESS = 1.0;
	SPECULAR = 0.0;
}
