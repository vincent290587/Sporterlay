// A lightning bolt (TransStorm): unshaded and bright enough to bloom, seen through the fog
// (a strike 5 km off would be lost in Transylvania's haze otherwise).
shader_type spatial;
render_mode unshaded, fog_disabled, cull_disabled, shadows_disabled;

uniform vec3 color : source_color = vec3(0.80, 0.86, 1.0);
uniform float energy = 12.0;

void fragment() {
	ALBEDO = color * energy;
}
