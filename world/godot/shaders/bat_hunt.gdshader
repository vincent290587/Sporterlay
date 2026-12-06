// Transylvania's bats hunting, flown entirely on the GPU (the Unreal version's ABatSwarm):
// INSTANCE_CUSTOM = (radius, angular speed, height, phase) of a circle round the instance's
// position. The hunting ground drifts slowly round that circle (round a tower, along the
// road), and the bat hunts round it in fast loops: a circle or a figure of eight 6-15 m
// across at 10.5-15.5 m/s, a bob, now and then a dive, a flutter. It points along its
// smooth flight and banks into the turn. The instance's scale sizes the bat only (its
// span in m / the mesh's 1.5 m); the wings beat by lifting with |x|.
shader_type spatial;
render_mode cull_disabled;

#include "res://shaders/toon.gdshaderinc"

// dark leathery brown: black against the sky, caught by the torches and the moon
uniform vec3 color : source_color = vec3(0.10, 0.07, 0.065);
uniform float roam_pace = 0.3;    // how fast the hunting ground drifts, x the orbit's speed
uniform float max_bank = 1.0;     // rad
uniform float beat_rate = 44.0;   // wingbeats (rad/s): ~7 a second
uniform float beat_amp = 0.7;     // how far the wings lift, per metre out

vec3 flight(vec4 c, float t) {
	float r = c.x;
	float w = c.y;
	float ph = c.w;
	float a = ph + w * roam_pace * t;
	vec3 ground = vec3(cos(a) * r, c.z, sin(a) * r);
	float seed = fract(ph * 7.31);
	float l = clamp(r * 0.4, 3.0, 7.5);
	float speed = mix(10.5, 15.5, fract(seed * 13.7));
	bool eight = seed >= 0.45;
	// an eight's path is ~1.5x a circle's per turn of u (same speed: slower u)
	float u = (w >= 0.0 ? 1.0 : -1.0) * speed / (l * (eight ? 1.5 : 1.0)) * t + ph;
	vec2 loop = eight ? vec2(sin(u) * l, sin(2.0 * u) * l * 0.55) : vec2(cos(u), sin(u)) * l;
	float turn = seed * TAU;
	loop = vec2(loop.x * cos(turn) - loop.y * sin(turn), loop.x * sin(turn) + loop.y * cos(turn));
	float p = ph * 3.0;
	float dive = -1.5 * pow(max(0.0, sin(t * 0.9 + p)), 12.0);
	float bob = 0.5 * sin(t * 1.7 + p) + 0.25 * sin(t * 3.1 + 1.7 * p);
	return ground + vec3(loop.x, bob + dive, loop.y);
}

void vertex() {
	vec4 c = INSTANCE_CUSTOM;
	float t = TIME;
	const float dt = 0.05;
	vec3 p0 = flight(c, t - dt);
	vec3 p1 = flight(c, t);
	vec3 p2 = flight(c, t + dt);
	vec3 fwd = normalize(p2 - p0);
	vec3 acc = (p2 - 2.0 * p1 + p0) / (dt * dt);
	vec3 side = normalize(cross(vec3(0.0, 1.0, 0.0), fwd));
	vec3 up = cross(fwd, side);
	// banked into the turn: the lift leans towards the turn's centre
	float bank = clamp(atan(dot(acc, side), 9.81), -max_bank, max_bank);
	vec3 up_b = up * cos(bank) + side * sin(bank);
	vec3 side_b = side * cos(bank) - up * sin(bank);
	// the erratic flutter of a hunting bat: a small sideways twitch, the heading left alone
	float q = c.w * 5.0;
	vec3 flutter = side * (0.12 * sin(t * 17.0 + q) + 0.08 * sin(t * 29.0 + 2.0 * q))
		+ vec3(0.0, 0.08 * sin(t * 23.0 + q), 0.0);
	vec3 v = VERTEX;
	v.y += sin(t * beat_rate + c.w * 11.0) * abs(v.x) * beat_amp;
	// the model matrix scales by the bat's size: the flight is in metres
	float s = length(MODEL_MATRIX[0].xyz);
	VERTEX = (p1 + flutter) / s + side_b * v.x + up_b * v.y + fwd * v.z;
	NORMAL = up_b;
}

void fragment() {
	ALBEDO = srgb_to_linear(color);
	ROUGHNESS = 1.0;
	SPECULAR = 0.0;
}
