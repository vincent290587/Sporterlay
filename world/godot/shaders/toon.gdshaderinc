// Shared toon lighting: the sun gives a soft-edged lit band (cut by shadows), a narrow
// brighter band facing it, and a thin rim. Ambient light fills the shadow side.
// Point lights (torches) light softly, in a few broad bands of their falloff.
// Drifting cloud shadows dim the sun where `cloud_shadow` (a global, 0 = none) is set.
// A shader that #defines TOON_GLINT before including this adds glints of the lights
// in small facets: it provides `float toon_glint(vec3 light, vec3 view)` (view space),
// called for every light, times the light's colour and its lit amount.

global uniform float cloud_shadow;
global uniform vec2 cloud_wind;

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

float vnoise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash12(i), hash12(i + vec2(1.0, 0.0)), u.x),
		mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), u.x), u.y);
}

vec3 srgb_to_linear(vec3 c) {
	return pow(max(c, vec3(0.0)), vec3(2.2));
}

void light() {
	float ndl = dot(NORMAL, LIGHT);
	if (!LIGHT_IS_DIRECTIONAL) {
		float a = ATTENUATION;
		// fires are drawn in soft bands; a light with no specular (the bike light) stays smooth
		float banded = SPECULAR_AMOUNT > 0.0 ? mix(a, floor(a * 8.0 + 0.6) / 8.0, 0.35) : a;
		DIFFUSE_LIGHT += LIGHT_COLOR / PI * smoothstep(-0.15, 0.35, ndl) * banded;
#ifdef TOON_GLINT
		SPECULAR_LIGHT += LIGHT_COLOR * toon_glint(LIGHT, VIEW) * a * 0.5;
#endif
	} else {
		float lit = smoothstep(0.0, 0.08, ndl) * smoothstep(0.3, 0.7, ATTENUATION);
		if (cloud_shadow > 0.001) {
			// light() has no VERTEX: the point back from the fragment's depth
			vec4 vp = INV_PROJECTION_MATRIX * vec4(SCREEN_UV * 2.0 - 1.0, FRAGCOORD.z, 1.0);
			vec2 q = (INV_VIEW_MATRIX * vec4(vp.xyz / vp.w, 1.0)).xz * 0.006 + cloud_wind;
			float n = vnoise(q) * 0.65 + vnoise(q * 2.3 + vec2(5.1, 1.7)) * 0.35;
			lit *= 1.0 - cloud_shadow * smoothstep(0.6, 0.7, n);   // ~as much sky as the clouds cover
		}
		float high = smoothstep(0.55, 0.63, ndl) * lit;
		float rim = smoothstep(0.66, 0.76, 1.0 - max(dot(NORMAL, VIEW), 0.0)) * lit;
		DIFFUSE_LIGHT += LIGHT_COLOR / PI * (lit * 0.85 + high * 0.15 + rim * 0.2);
#ifdef TOON_GLINT
		SPECULAR_LIGHT += LIGHT_COLOR * toon_glint(LIGHT, VIEW) * lit;
#endif
	}
}
