shader_type spatial;
render_mode cull_back, diffuse_burley, specular_schlick_ggx;

// Multi-scale photogrammetric asphalt splat used by the A3 ribbon.  All inputs
// are CC0 ambientCG derivatives or deterministic in-repo procedural maps.
uniform sampler2D albedo_primary : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D normal_primary : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D roughness_primary : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D ao_primary : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D albedo_variant : source_color, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D normal_variant : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D roughness_variant : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D ao_variant : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D macro_blend : repeat_enable, filter_linear_mipmap;
uniform sampler2D wheel_polish : repeat_enable, filter_linear_mipmap_anisotropic;
uniform vec4 albedo_tint : source_color = vec4(0.58, 0.58, 0.56, 1.0);
uniform float normal_depth : hint_range(0.0, 1.5) = 0.52;

void fragment() {
	// The road mesh UV.y advances once per 4m along the carriageway.  Scale the
	// square aggregate tile close to its authored physical size (roughly two
	// metres across/along) instead of stretching it across the whole carriageway;
	// this keeps individual aggregate and worn bitumen readable at 720p.  The
	// second warm/bleached asphalt variant uses incommensurate scale/offsets so
	// the two tiles never visibly phase-lock.
	vec2 uv_primary = vec2(UV.x * 7.0, UV.y * 2.0);
	// Rotate/flip the variant relative to the primary tile.  Together with the
	// noise-domain warp below this removes the circular/carpet-like repeat that
	// a single photogrammetric asphalt tile otherwise produces at close range.
	vec2 uv_variant = vec2((1.0 - UV.y) * 1.53 + 0.37, UV.x * 5.11 + 0.19);

	float macro_low = texture(macro_blend, vec2(UV.x * 0.047, UV.y * 0.017)).r;
	float macro_mid = texture(macro_blend, vec2(UV.x * 0.29 + 0.31, UV.y * 0.083 + 0.11)).r;
	float variant_mask = smoothstep(0.24, 0.76, macro_low * 0.72 + macro_mid * 0.28);
	// Low-frequency domain warping is subtle in centimetres but important
	// perceptually: repeated mineral blotches no longer land on a strict grid.
	vec2 tile_warp = vec2(macro_mid - 0.5, macro_low - 0.5) * 0.115;
	uv_primary += tile_warp;
	uv_variant -= tile_warp.yx * 0.73;

	vec3 albedo_a = texture(albedo_primary, uv_primary).rgb;
	vec3 albedo_b = texture(albedo_variant, uv_variant).rgb;
	vec3 albedo = mix(albedo_a, albedo_b, variant_mask * 0.78);
	// Large scale mineral-value modulation breaks the strongest remaining tiling
	// cue without painting synthetic blotches onto the carriageway.
	albedo *= 0.92 + macro_low * 0.13 + (macro_mid - 0.5) * 0.07;

	vec3 normal_tex = normalize(mix(
		texture(normal_primary, uv_primary).rgb,
		texture(normal_variant, uv_variant).rgb,
		variant_mask * 0.55
	));
	float rough_a = texture(roughness_primary, uv_primary).r;
	float rough_b = texture(roughness_variant, uv_variant).r;
	float roughness = mix(rough_a, rough_b, variant_mask * 0.50);

	// Wheel-polished lanes are a grayscale roughness strip generated with
	// wandering paired tracks.  Blend it gently at low frequency; polished
	// asphalt catches low-angle sunset highlights while aggregate stays matte.
	float polish = texture(wheel_polish, vec2(UV.x, UV.y * 0.075)).r;
	roughness = mix(roughness, polish, 0.34);
	roughness = clamp(roughness + (macro_mid - 0.5) * 0.08, 0.34, 0.98);

	float ao_a = texture(ao_primary, uv_primary).r;
	float ao_b = texture(ao_variant, uv_variant).r;
	float ao = mix(ao_a, ao_b, variant_mask * 0.5);

	ALBEDO = albedo * albedo_tint.rgb;
	NORMAL_MAP = normal_tex;
	NORMAL_MAP_DEPTH = normal_depth;
	ROUGHNESS = roughness;
	AO = clamp(ao, 0.55, 1.0);
	AO_LIGHT_AFFECT = 0.34;
	METALLIC = 0.0;
	SPECULAR = 0.42;
}
