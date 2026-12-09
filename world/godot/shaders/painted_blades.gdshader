// Painted Fields grass, following "Procedural Grass in Ghost of Tsushima" (Eric
// Wohllaib, GDC 2021), on top of GodotGrass by Ethan Truong (MIT, see
// third_party/godot_grass: camera-following tiles, view-space thickening, its light).
//
// - Each blade is a cubic Bézier curve built here from its height, tilt and bend; the
//   mesh only carries where a vertex sits along the blade (UV.y: 1 root, 0 tip) and on
//   which side (UV.x), plus the blade's place in its tuft (CUSTOM0: yaw, root x, root z,
//   height scale).
// - Clumps: Voronoi cells over the field; a clump shares height, tilt, how much its blades
//   face away from its centre, a pull towards its centre and a tint.
// - Wind: one steady direction for the field; gusts are bands of a smooth noise (computed
//   here, quintic, so a blade's lean has no kinks) travelling downwind, longer across the
//   wind than along it, so they sweep over the field. They turn blades towards the wind and
//   lean the tip control point, and turn their upper part pale; a small flutter rides
//   along with them, nearly in step between neighbours (independent per-blade bobs made
//   the field look alive).
// - Level of detail: the area density falls smoothly with distance and each blade keeps or
//   drops itself by its hash, so there are no ring jumps; kept blades widen to keep the
//   cover. At the far edge blades drop out one by one (no flattened slivers).
// - Far away the normals turn to the ground's and the shine fades, so nothing glitters.
shader_type spatial;
render_mode cull_disabled;

uniform sampler2D terrain_map : filter_linear, repeat_disable;   // R height, G road distance, B normal y
uniform sampler2D color_map : source_color, filter_linear, repeat_disable;
uniform vec2 map_origin = vec2(-1200.0);   // world xz of the first texel's centre
uniform float map_step = 5.0;              // m per texel
uniform sampler2D road_map : filter_linear, repeat_disable;   // R distance to the road's centre line (fine)
uniform vec2 road_origin = vec2(0.0);   // world xz of its first texel's centre
uniform float road_step = 1.0;
uniform float road_clear = 3.1;            // no blades closer to the road centre than this
uniform float fade_start = 215.0;
uniform float fade_end = 250.0;
uniform float full_density_to = 15.0;      // m: every tuft drawn up to here
uniform float density_fall = 1.3;          // then the area density falls as (full / d) ^ this
uniform float max_widen = 9.0;

uniform float wind_speed : hint_range(0.0, 5.0) = 1.0;   // overall strength
uniform sampler2D gust_lattice : filter_linear, repeat_enable;   // R: a random value per texel (PaintedBlades)
uniform vec2 wind_dir = vec2(0.94, 0.34);   // where the wind blows to (unit, xz); fixed: a
                                            // turning one moves far-off gust bands fast
uniform float gust_speed = 4.0;     // m/s the gust bands travel downwind
uniform float gust_length = 8.0;    // m: band size along the wind
uniform float gust_width = 22.0;    // m: band size across it
uniform float gust_lean = 0.9;     // rad the tip leans downwind in a full gust (was 0.55)
uniform float gust_white = 0.25;    // how pale a blade turns in a full gust (its upper part)
uniform vec3 gust_sheen : source_color = vec3(0.78, 0.9, 0.62);   // the pale it turns to
uniform float clump_size = 1.6;            // m between clump centres
uniform float blade_height = 1.0;
uniform vec3 subsurface_scattering_color : source_color = vec3(1.0, 0.75, 0.1);

instance uniform float tile_density = 1.0;   // tufts per area in this tile, 1 = the finest level
instance uniform float tuft_blades = 3.0;    // blades per tuft in this tile
instance uniform float keep_from = 0.0;      // this tile draws blades from here...
instance uniform float keep_to = 1e9;        // ...to here (m from the camera)

varying vec3 blade_col;
varying float near_k;
varying float sway;   // 0..1: how hard the gust bends this blade

// Source: https://www.shadertoy.com/view/Xt3cDn
float hash12(vec2 x) {
	uvec2 p = floatBitsToUint(x);
	p = 1103515245U * ((p >> 1U) ^ (p.yx));
	uint h32 = 1103515245U * ((p.x) ^ (p.y >> 3U));
	uint n = h32 ^ (h32 >> 16U);
	return float(n) * (1.0 / float(0xffffffffU));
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

// value noise with quintic easing: smooth in space and time (a plain bilinear texture
// lookup made each blade's lean speed jump at every texel the gusts crossed: stutter).
// The lattice values are a texture (one random value per texel, repeating); moving the
// sample point to i + quintic(f) lets the hardware's bilinear filter do the smooth
// interpolation in one fetch instead of four hashes.
float value_noise(vec2 p) {
	vec2 i = floor(p);
	vec2 f = fract(p);
	vec2 u = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
	return textureLod(gust_lattice, (i + u + 0.5) / vec2(textureSize(gust_lattice, 0)), 0.0).r;
}

// 0..1 gust strength at `along`, `across` (m in the wind's frame) now
float gust(float along, float across) {
	vec2 p = vec2((along - TIME * gust_speed) / gust_length, across / gust_width + TIME * 0.02);
	float n = value_noise(p) * 0.65 + value_noise(p * 2.03 + vec2(17.1, 3.7)) * 0.35;
	return smoothstep(0.3, 0.75, n);
}

float ease_in_quartic(float x) {
	float a = x * x;
	return a * a;
}

float road_distance(vec2 xz) {
	return texture(road_map, ((xz - road_origin) / road_step + 0.5) / vec2(textureSize(road_map, 0))).r;
}

vec2 map_uv(vec2 xz) {
	return ((xz - map_origin) / map_step + 0.5) / vec2(textureSize(terrain_map, 0));
}

// nearest Voronoi centre (xy) and its cell's id (z)
vec3 clump_of(vec2 p) {
	vec2 g = floor(p / clump_size);
	float best = 1e9;
	vec3 out_c = vec3(0.0);
	for (int i = -1; i <= 1; i++) {
		for (int j = -1; j <= 1; j++) {
			vec2 cell = g + vec2(float(i), float(j));
			vec2 c = (cell + vec2(hash12(cell), hash12(cell + 19.19)) * 0.8 + 0.1) * clump_size;
			float d = distance(p, c);
			if (d < best) {
				best = d;
				out_c = vec3(c, hash12(cell * 1.31 + 7.7));
			}
		}
	}
	return out_c;
}

vec3 bezier(vec3 a, vec3 b, vec3 c, vec3 d, float t) {
	float u = 1.0 - t;
	return u * u * u * a + 3.0 * u * u * t * b + 3.0 * u * t * t * c + t * t * t * d;
}

vec3 bezier_d(vec3 a, vec3 b, vec3 c, vec3 d, float t) {
	float u = 1.0 - t;
	return 3.0 * u * u * (b - a) + 6.0 * u * t * (c - b) + 3.0 * t * t * (d - c);
}

void vertex() {
	vec3 root = NODE_POSITION_WORLD;   // this instance (tuft)
	float tuft_turn = hash12(root.zx * 1.7) * TAU;
	vec2 rb = root.xz + (rotate_y(tuft_turn) * vec3(CUSTOM0.y, 0.0, CUSTOM0.z)).xz;   // blade root
	float hash0 = hash12(rb);
	float hash1 = hash12(-rb.yx);
	float hash2 = hash12(rb * 3.1 + 0.7);

	// clump
	vec3 clump = clump_of(rb);
	float cid = clump.z;
	vec2 to_c = clump.xy - rb;
	rb += to_c * mix(0.0, 0.15, hash12(vec2(cid, 1.0)));

	vec4 land = texture(terrain_map, map_uv(rb));
	float road_d = road_distance(rb);
	blade_col = texture(color_map, map_uv(rb)).rgb;
	float hc = hash12(vec2(cid, 4.0)) - 0.5;
	blade_col *= vec3(1.0 + 0.1 * hc, 1.0 + 0.04 * hc, 1.0 - 0.12 * hc) * (1.0 + (hash1 - 0.5) * 0.12);

	float dist = distance(vec3(rb.x, land.r, rb.y), CAMERA_POSITION_WORLD);
	near_k = exp(-dist * 0.008);

	// level of detail: smooth area density, each blade keeps itself by its hash
	float want = min(1.0, pow(full_density_to / max(dist, 0.1), density_fall));
	float keep_p = want / tile_density * (1.0 - smoothstep(fade_start, fade_end, dist));
	bool keep = hash2 < keep_p && dist >= keep_from && dist < keep_to && road_d > road_clear && land.b > 0.76 + hash0 * 0.04;
	float widen = clamp(inversesqrt(max(want, 1e-4)) * 3.0 / tuft_blades, 1.0, max_widen);   // keep the cover

	// shape: height, tilt, bend per clump and per blade
	float verge = smoothstep(road_clear, road_clear + 2.5, road_d) * 0.7 + 0.3;
	float h = blade_height * mix(0.5, 0.95, mix(hash12(vec2(cid, 2.0)), hash0, 0.4)) * mix(0.85, 1.15, hash1) * CUSTOM0.w * verge;
	float half_w = 0.045 * mix(0.7, 1.2, hash1) * widen;
	float tilt = mix(0.12, 0.5, hash12(vec2(cid, 3.0)) * 0.5 + hash1 * 0.5);
	float bend = mix(0.1, 0.35, hash0);

	// facing: random within the tuft, partly away from the clump centre, then into the wind
	float yaw = CUSTOM0.x + tuft_turn + hash0 * 0.6;
	vec2 f = vec2(cos(yaw), sin(yaw));
	vec2 away = -to_c / max(length(to_c), 1e-3);
	f = normalize(mix(f, away, hash12(vec2(cid, 5.0)) * 0.55) + 1e-4);
	float along = dot(rb, wind_dir);
	float g = gust(along, dot(rb, vec2(-wind_dir.y, wind_dir.x)));
	float wind_s = mix(0.15, 1.0, g) * wind_speed;
	sway = smoothstep(0.25, 1.0, g);
	f = normalize(mix(f, wind_dir, 0.15 + wind_s * 0.25) + 1e-4);
	float lean_wind = dot(f, wind_dir) * wind_s * gust_lean;
	float bob = sin(TIME * 2.6 - along * 0.8 + hash0 * 1.2) * 0.035 * (0.2 + wind_s);

	// the Bézier blade, in its own frame (y up, z forward)
	float lean = tilt + lean_wind + bob;
	vec3 p0 = vec3(0.0);
	vec3 p1 = vec3(0.0, h * 0.45, 0.0);
	vec3 p3 = h * vec3(0.0, cos(lean), sin(lean));
	vec3 p2 = mix(p1, p3, 0.6) + vec3(0.0, bend * h * 0.25, -bend * h * 0.1);
	float t = 1.0 - UV.y;
	vec3 pos = bezier(p0, p1, p2, p3, t);
	vec3 tang = normalize(bezier_d(p0, p1, p2, p3, max(t, 0.001)));
	float side = UV.x * 2.0 - 1.0;
	float width = half_w * pow(1.0 - t, 0.7);
	vec3 local = pos + vec3(side * width, 0.0, 0.0);
	vec3 n = normalize(cross(vec3(1.0, 0.0, 0.0), tang));

	vec3 fw = vec3(f.x, 0.0, f.y);
	mat3 frame = mat3(vec3(f.y, 0.0, -f.x), vec3(0.0, 1.0, 0.0), fw);
	VERTEX = frame * local;
	NORMAL = frame * n;

	// thicken blades seen edge-on (view space), so they don't vanish (GodotGrass)
	vec3 to_cam = vec3(rb.x, land.r, rb.y) - CAMERA_POSITION_WORLD;
	vec3 vertex_view = (MODELVIEW_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float dot_nv = dot(normalize((MODEL_MATRIX * vec4(NORMAL, 0.0)).xyz), normalize(to_cam));
	float thicken_dir = sign(round((frame * vec3(side, 0.0, 0.0)).x * 1e6));
	vertex_view.x += ease_in_quartic(1.0 - abs(dot_nv)) * width * thicken_dir;
	VERTEX = (modelview_inverse(MODELVIEW_MATRIX) * vec4(vertex_view, 1.0)).xyz;

	VERTEX.xz += rb - root.xz;
	VERTEX.y += land.r - root.y - 0.02;
	if (!keep) {
		VERTEX = vec3(0.0, -1000.0, 0.0);   // dropped: collapsed out of sight
	}
}

void fragment() {
	// rounded blade: normals tilted outwards across its width, flattened to the ground's
	// with distance (less shimmer)
	float a = mix(-0.35, 0.35, UV.x);
	NORMAL = normalize(NORMAL + cross(NORMAL, (VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz) * a);
	NORMAL = normalize(mix((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz, NORMAL, near_k));

	vec3 g = blade_col;
	vec3 base_color = g * vec3(0.3, 0.5, 0.22);
	vec3 tip_color = g * vec3(1.2, 1.18, 0.75) + vec3(0.07, 0.07, 0.0);
	float t = 1.0 - UV.y;
	ALBEDO = mix(base_color, tip_color, ease_in_quartic(t));
	ALBEDO *= mix(0.25, 1.0, t * t);   // ambient occlusion low in the grass
	ALBEDO = mix(g * 0.78, ALBEDO, 0.35 + 0.65 * near_k);   // far off: towards the colour the ground matches
	// gusts turn the bent blades pale (their sheen and lighter side), so the bands read
	// from afar as well
	ALBEDO = mix(ALBEDO, gust_sheen * mix(0.8, 1.0, near_k), gust_white * sway * smoothstep(0.15, 0.9, t));
	ROUGHNESS = mix(1.0, 0.5, t);
	SPECULAR = 0.25 * near_k;
}

void light() {
	float diffuse_factor = pow(4.0, dot(NORMAL, LIGHT)) / 4.0;   // never 0: fakes bounce light
	float sss_factor = max(-dot(VIEW, LIGHT), 0.0) * 0.5;
	DIFFUSE_LIGHT += (diffuse_factor + sss_factor * subsurface_scattering_color) * ATTENUATION * LIGHT_COLOR * 0.55;
	SPECULAR_LIGHT *= diffuse_factor;
}
