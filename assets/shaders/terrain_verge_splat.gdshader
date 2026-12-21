shader_type spatial;
render_mode cull_disabled, diffuse_burley, specular_schlick_ggx;

uniform sampler2D grass_albedo : source_color, repeat_enable;
uniform sampler2D grass_normal : hint_normal, repeat_enable;
uniform sampler2D grass_roughness : repeat_enable;
uniform sampler2D laterite_albedo : source_color, repeat_enable;
uniform sampler2D macro_blend : repeat_enable;
uniform vec4 lush_tint : source_color = vec4(0.50, 0.56, 0.38, 1.0);
uniform vec4 dry_tint : source_color = vec4(0.58, 0.49, 0.31, 1.0);

void fragment() {
	// UV is authored in metre-like units by the verge mesh.  The low frequency
	// CC0/procedural macro mask creates patchy lush/dry/bare tropical verge
	// instead of a uniform flat green carpet.
	vec2 base_uv = UV * 0.24;
	float macro_low = texture(macro_blend, UV * 0.012).r;
	float macro_mid = texture(macro_blend, UV * 0.071 + vec2(0.23, 0.41)).r;
	float dry_mask = smoothstep(0.36, 0.78, macro_low * 0.72 + macro_mid * 0.28);

	vec3 grass = texture(grass_albedo, base_uv).rgb * lush_tint.rgb;
	vec3 dry_grass = texture(grass_albedo, base_uv * vec2(0.73, 1.31) + 0.17).rgb * dry_tint.rgb;
	vec3 soil = texture(laterite_albedo, base_uv * 0.58 + 0.29).rgb * vec3(0.48, 0.43, 0.36);
	vec3 albedo = mix(grass, dry_grass, dry_mask * 0.74);
	albedo = mix(albedo, soil, smoothstep(0.70, 0.94, macro_low) * 0.34);
	albedo *= 0.90 + macro_mid * 0.16;

	ALBEDO = albedo;
	NORMAL_MAP = texture(grass_normal, base_uv).rgb;
	NORMAL_MAP_DEPTH = 0.36;
	ROUGHNESS = clamp(texture(grass_roughness, base_uv).r + dry_mask * 0.04, 0.72, 0.98);
	METALLIC = 0.0;
	SPECULAR = 0.30;
}
