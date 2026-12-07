// Painted Fields blade grass. Adapted from GodotGrass by Ethan Truong (MIT, see
// third_party/godot_grass): per-blade size and clumping, noise-driven wind with
// turbulence, height-based bend, view-space thickening, rounded normals and its
// diffuse + subsurface light. Here each tile of blades (a MultiMesh that follows the
// camera) sits on our terrain via `terrain_map` (R height, G road distance, B normal y)
// and takes its colour from `color_map` (the ground's sRGB colour).
shader_type spatial;
render_mode cull_disabled;

uniform sampler2D terrain_map : filter_linear, repeat_disable;
uniform sampler2D color_map : source_color, filter_linear, repeat_disable;
uniform vec2 map_origin = vec2(-1200.0);   // world xz of the first texel's centre
uniform float map_step = 5.0;              // m per texel
uniform float road_clear = 3.1;            // no blades closer to the road centre than this
uniform float fade_start = 80.0;
uniform float fade_end = 110.0;

uniform float clumping_factor : hint_range(0.0, 1.0) = 0.3;
uniform sampler2D clump_noise;
uniform float wind_speed : hint_range(0.0, 5.0) = 1.0;
uniform sampler2D wind_noise;
uniform float blade_height = 1.0;          // scales GodotGrass's 0.4-2.0 x 0.75 m blades
uniform vec3 subsurface_scattering_color : source_color = vec3(1.0, 0.75, 0.1);

varying vec3 ground_col;

// Source: https://www.shadertoy.com/view/Xt3cDn
float hash12(vec2 x) {
	uvec2 p = floatBitsToUint(x);
	p = 1103515245U * ((p >> 1U) ^ (p.yx));
	uint h32 = 1103515245U * ((p.x) ^ (p.y >> 3U));
	uint n = h32 ^ (h32 >> 16U);
	return float(n) * (1.0 / float(0xffffffffU));
}

mat3 rotate_x(float angle) {
	float s = sin(angle), c = cos(angle);
	return mat3(vec3(1, 0, 0), vec3(0, c, s), vec3(0, -s, c));
}

mat3 rotate_y(float angle) {
	float s = sin(angle), c = cos(angle);
	return mat3(vec3(c, 0, -s), vec3(0, 1, 0), vec3(s, 0, c));
}

mat4 modelview_inverse(mat4 modelview_matrix) {
	mat3 rotation_inv = transpose(mat3(modelview_matrix));
	mat4 modelview_inv = mat4(rotation_inv);
	modelview_inv[3] = vec4(-(rotation_inv * modelview_matrix[3].xyz), 1.0);
	return modelview_inv;
}

float ease_in_quartic(float x) {
	float a = x * x;
	return a * a;
}

float ease_out_quartic(float x) {
	float a = 1.0 - x;
	float b = a * a;
	return 1.0 - b * b;
}

vec2 map_uv(vec2 xz) {
	return ((xz - map_origin) / map_step + 0.5) / vec2(textureSize(terrain_map, 0));
}

void vertex() {
	vec3 root = NODE_POSITION_WORLD;
	vec4 land = texture(terrain_map, map_uv(root.xz));
	ground_col = texture(color_map, map_uv(root.xz)).rgb;

	float height_factor = 1.0 - UV.y;
	// CUSTOM0: this blade's place in its tuft (yaw, root x, root z, height scale)
	vec2 blade_root = (rotate_y(hash12(root.zx * 1.7) * TAU) * vec3(CUSTOM0.y, 0.0, CUSTOM0.z)).xz;
	float hash0 = hash12(root.xz + blade_root);
	float hash1 = hash12(-root.zx - blade_root);
	float clump0 = texture(clump_noise, root.zx * 0.075).x;
	float clump1 = texture(clump_noise, root.xz * 0.5).x;
	float clump2 = texture(clump_noise, -root.zx * 0.035).x;

	vec3 camera_offset = vec3(root.x, land.r, root.z) - CAMERA_POSITION_WORLD;   // the tile sits at its centre's height
	float camera_distance = length(camera_offset);
	float height_offset = mix(0.4, 2.0, mix(hash0, clump0, 0.8)) * blade_height * CUSTOM0.w;
	// shorter on the verge, none on the road or the rock faces, and sinking away at the
	// edge of the field
	height_offset *= smoothstep(road_clear, road_clear + 2.5, land.g) * 0.75 + 0.25;
	float keep = step(road_clear, land.g) * smoothstep(0.74, 0.8, land.b)
		* (1.0 - smoothstep(fade_start, fade_end, camera_distance));

	VERTEX.x *= mix(0.6, 1.0, hash1) * step(0.001, keep);   // dropped blades collapse to nothing
	VERTEX.x *= 1.0 + min(ease_in_quartic(0.033 * camera_distance), 75.0);
	VERTEX.y *= height_offset * keep;
	vec3 vertex_model = VERTEX;

	float turn_angle_base = (mix(-0.15, 0.15, hash0) + clump2 * clumping_factor) * TAU;
	float wind_direction = texture(wind_noise, root.zx * 0.005 / wind_speed + TIME * 0.005 * wind_speed).x * TAU;
	float wind_strength = mix(0.25, 1.0, texture(wind_noise, root.xz * 0.025 / wind_speed + TIME * 0.05).x);
	wind_strength *= wind_strength;
	wind_strength *= mix(0.6, 0.7, hash1) * wind_speed;
	// each blade of the tuft keeps its own direction, a little less in strong wind
	float tuft_yaw = CUSTOM0.x + hash12(root.zx * 1.7) * TAU;
	mat3 grass_rotate = rotate_y(mix(turn_angle_base, wind_direction, wind_strength) + tuft_yaw * (1.0 - wind_strength * 0.4));

	float bend_angle_base = mix(0.12, 0.25, hash1 + height_offset * 0.1) * PI * height_factor;
	float wind_strength_turbulence = mix(0.25, 1.0, texture(wind_noise, root.xz * 0.025 / wind_speed + (TIME + height_factor * height_factor * 0.25) * 0.05).x);
	wind_strength_turbulence *= wind_strength_turbulence;
	wind_strength_turbulence *= mix(0.16, 0.25 * hash0, clump1) * PI * min(wind_speed, 1.0);
	mat3 grass_bend = rotate_x(bend_angle_base + wind_strength_turbulence);

	mat3 grass_rotation_matrix = grass_rotate * grass_bend;
	VERTEX = grass_rotation_matrix * VERTEX;
	NORMAL = grass_rotation_matrix * NORMAL;

	// thicken blades seen edge-on (view space), so they don't vanish
	vec3 vertex_view = (MODELVIEW_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec3 normal_world = (MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz;
	float dot_nv = dot(normalize(normal_world), normalize(camera_offset));
	float thicken_direction = sign(round((grass_rotate * vertex_model).x * 1e6));
	float thicken_factor = ease_in_quartic(1.0 - abs(dot_nv)) * abs(vertex_model.x);
	vertex_view.x += thicken_factor * thicken_direction;
	VERTEX = (modelview_inverse(MODELVIEW_MATRIX) * vec4(vertex_view, 1.0)).xyz;

	VERTEX.xz += blade_root;
	VERTEX.y += land.r - root.y - 0.03;
}

void fragment() {
	float fog_factor = exp(-length(VERTEX) * 0.017);
	mat3 normal_offset = rotate_y(mix(-0.12, 0.12, UV.x) * PI);
	NORMAL = normalize(normal_offset * NORMAL);
	NORMAL = mix((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz, NORMAL, fog_factor);

	// GodotGrass's base and tip colours, taken from the ground under each blade
	vec3 g = ground_col;
	vec3 base_color = g * vec3(0.3, 0.5, 0.22);
	vec3 tip_color = g * vec3(1.2, 1.18, 0.75) + vec3(0.07, 0.07, 0.0);
	float height_factor = 1.0 - UV.y;
	ALBEDO = mix(base_color, tip_color, ease_in_quartic(height_factor));
	ALBEDO *= mix(0.25, 1.0, height_factor * height_factor);   // AO
	ALBEDO = mix(g, ALBEDO, fog_factor);   // far off: the ground's own colour, so the field's edge blends in
	ROUGHNESS = mix(1.0, 0.5, ease_out_quartic(height_factor));
	SPECULAR = 0.25;
}

void light() {
	float diffuse_factor = pow(4.0, dot(NORMAL, LIGHT)) / 4.0;   // never 0: fakes bounce light
	float sss_factor = max(-dot(VIEW, LIGHT), 0.0) * 0.5;
	DIFFUSE_LIGHT += (diffuse_factor + sss_factor * subsurface_scattering_color) * ATTENUATION * LIGHT_COLOR * 0.55;   // GodotGrass has no 1/PI; this matches our ground
	SPECULAR_LIGHT *= diffuse_factor;
}
