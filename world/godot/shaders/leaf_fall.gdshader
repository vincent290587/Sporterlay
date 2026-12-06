// Autumn leaves falling from the trees by the road, flown entirely on the GPU like the bats.
// Each instance is one leaf, its transform at the spot in the crown where it lets go
// (scaled by the leaf's size). INSTANCE_CUSTOM = (fall height, fall time, phase, kind):
// it drops `height` m in `time` s, then starts again at the top, for ever. On the way down
// it swings from side to side like a pendulum, tipping into each swing and slowing at
// the ends, and drifts with the wind; a "tumbler" (kind > 0.7) spins end over end and
// falls faster instead. It grows in as it leaves the branch, shrinks away as it lands,
// and isn't drawn past `fade_end` m from the camera.
shader_type spatial;
render_mode cull_disabled;

#include "res://shaders/toon.gdshaderinc"

uniform vec2 wind = vec2(0.45, 0.2);   // m/s of drift
uniform float fade_start = 55.0;
uniform float fade_end = 75.0;

varying vec3 tint;

mat3 rot_x(float a) { float c = cos(a); float s = sin(a); return mat3(vec3(1, 0, 0), vec3(0, c, s), vec3(0, -s, c)); }
mat3 rot_y(float a) { float c = cos(a); float s = sin(a); return mat3(vec3(c, 0, -s), vec3(0, 1, 0), vec3(s, 0, c)); }
mat3 rot_z(float a) { float c = cos(a); float s = sin(a); return mat3(vec3(c, s, 0), vec3(-s, c, 0), vec3(0, 0, 1)); }

void vertex() {
	vec4 c = INSTANCE_CUSTOM;
	float h = c.x;
	float period = c.y;
	float ph = c.z;
	bool tumbler = c.w > 0.7;
	float seed = fract(ph * 17.13);
	float t = TIME + ph * period;
	float u = fract(t / period);
	float lt = u * period;                 // seconds since it let go
	// the pendulum: a swing across a per-leaf direction
	float w = mix(2.2, 3.4, seed);
	float amp = tumbler ? 0.12 : mix(0.3, 0.6, fract(seed * 7.7));
	float sw = sin(w * lt + ph * 40.0);
	vec2 dir = vec2(cos(ph * 60.0), sin(ph * 60.0));
	vec3 pos = vec3(dir.x * sw * amp, -h * u, dir.y * sw * amp);
	// faster through the bottom of each swing, a little lift at its ends
	pos.y += 0.08 * cos(2.0 * (w * lt + ph * 40.0));
	pos.xz += wind * lt * mix(0.7, 1.3, fract(seed * 3.1));
	// orientation: spin slowly round the vertical, tip into the swing (or tumble)
	mat3 r = rot_y(ph * 25.0 + lt * mix(-0.8, 0.8, fract(seed * 5.3)));
	if (tumbler) {
		r = r * rot_x(lt * mix(5.0, 9.0, seed)) * rot_z(0.4 * sin(lt * 2.0 + ph));
	} else {
		r = r * rot_z(0.9 * cos(w * lt + ph * 40.0)) * rot_x(0.25 * sin(w * 0.5 * lt + ph));
	}
	float s = length(MODEL_MATRIX[0].xyz);
	// grows in as it leaves the branch, shrinks away on the ground
	float grow = smoothstep(0.0, 0.04, u) * (1.0 - smoothstep(0.93, 1.0, u));
	vec3 origin = MODEL_MATRIX[3].xyz;
	float d = distance(origin + pos, CAMERA_POSITION_WORLD);
	grow *= 1.0 - smoothstep(fade_start, fade_end, d);
	VERTEX = pos / s + r * VERTEX * grow;
	NORMAL = r * NORMAL;
	tint = COLOR.rgb;
}

void fragment() {
	ALBEDO = srgb_to_linear(tint);
	if (!FRONT_FACING) {
		NORMAL = -NORMAL;
	}
	ROUGHNESS = 1.0;
	SPECULAR = 0.0;
	BACKLIGHT = vec3(0.35) * ALBEDO;   // the sun shines through a thin leaf
}
