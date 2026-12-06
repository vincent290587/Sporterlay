// The endless road: its vertex colours (edges, wheel tracks, centre) kept as they are,
// with a fine gravel surface on top: a mottle of small stones (faded out with
// distance before it can shimmer) and glints of the sun, moon and torches in the
// stones' facets. A grid of GRAIN m cells in world space, each maybe a shiny stone
// with its own tilted facet; a facet glints when it mirrors the light into the eye.
shader_type spatial;

#define TOON_GLINT

uniform float paint = 0.08;
uniform float mottle = 0.07;       // the stones' light and dark, near
uniform float grain = 0.045;       // m, one stone
uniform float shiny = 0.5;         // share of stones with a facet that can glint
uniform float tilt = 0.8;          // how far the facets lean (radius in normal xz)
uniform float sharpness = 0.986;   // cos of the glint's cone (narrower: fewer, crisper)
uniform float glint_energy = 2.5;
uniform float glint_far = 28.0;    // m: glints fade out by here

varying vec3 wpos;
varying vec3 facet;                // view space, its length the glint's strength (0: none)

float toon_glint(vec3 light, vec3 view) {
	float a = length(facet);
	if (a < 0.01) {
		return 0.0;
	}
	float d = dot(reflect(-light, facet / a), view);
	return smoothstep(sharpness, mix(sharpness, 1.0, 0.6), d) * glint_energy * a;
}

#include "res://shaders/toon.gdshaderinc"

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
}

void fragment() {
	float dist = length(wpos - CAMERA_POSITION_WORLD);
	float n = vnoise(wpos.xz * 0.06) * 0.6 + vnoise(wpos.xz * 0.45) * 0.4;
	vec3 c = COLOR.rgb * (1.0 + (n - 0.5) * paint * 2.0);
	// the stones: each cell a stone with its own shade, round-ish inside the cell
	vec2 g = wpos.xz / grain;
	vec2 cell = floor(g);
	vec2 f = fract(g) - 0.5;
	float h1 = hash12(cell);
	float h2 = hash12(cell + vec2(17.3, 5.1));
	float h3 = hash12(cell + vec2(3.7, 41.9));
	vec2 centre = (vec2(h2, h3) - 0.5) * 0.3;
	float r = mix(0.22, 0.42, hash12(cell + vec2(8.3, 61.2)));
	float stone = 1.0 - smoothstep(r - 0.1, r, length((f - centre) * vec2(1.0, mix(0.7, 1.3, h3))));
	float near = 1.0 - smoothstep(4.0, 14.0, dist);
	// coarser clumps of lighter and darker grit carry on further
	float clump = vnoise(wpos.xz * 2.2) - 0.5;
	c *= 1.0 + (h1 - 0.5) * 2.0 * mottle * stone * near + clump * 0.08 * (1.0 - smoothstep(20.0, 60.0, dist));
	ALBEDO = srgb_to_linear(c);
	ROUGHNESS = 1.0;
	SPECULAR = 0.0;
	facet = vec3(0.0);
	float far = 1.0 - smoothstep(glint_far * 0.6, glint_far, dist);
	if (h1 < shiny && stone > 0.5 && far > 0.0) {
		vec2 lean = (vec2(hash12(cell + 9.1), hash12(cell + 23.7)) - 0.5) * 2.0 * tilt;
		vec3 nw = normalize(vec3(lean.x, 1.0, lean.y));
		facet = normalize((VIEW_MATRIX * vec4(nw, 0.0)).xyz) * far;
	}
}
