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
uniform sampler2D close_detail_normal : hint_normal, repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D close_detail_roughness : repeat_enable, filter_linear_mipmap_anisotropic;
uniform sampler2D cavity_detail : repeat_enable, filter_linear_mipmap_anisotropic;
uniform vec4 albedo_tint : source_color = vec4(0.94, 0.93, 0.89, 1.0);
uniform float normal_depth : hint_range(0.0, 1.5) = 1.18;

void fragment() {
	// The road mesh UV.y advances once per 4m along the carriageway.  Scale the
	// square aggregate tile close to its authored physical size (roughly two
	// metres across/along) instead of stretching it across the whole carriageway;
	// this keeps individual aggregate and worn bitumen readable at 720p.  The
	// second warm/bleached asphalt variant uses incommensurate scale/offsets so
	// the two tiles never visibly phase-lock.
	vec2 uv_primary = vec2(UV.x * 6.2, UV.y * 1.55);
	// Rotate/flip the variant relative to the primary tile.  Together with the
	// noise-domain warp below this removes the circular/carpet-like repeat that
	// a single photogrammetric asphalt tile otherwise produces at close range.
	vec2 uv_variant = vec2((1.0 - UV.y) * 1.28 + 0.37, UV.x * 4.70 + 0.19);

	float macro_low = texture(macro_blend, vec2(UV.x * 0.047, UV.y * 0.017)).r;
	float macro_mid = texture(macro_blend, vec2(UV.x * 0.29 + 0.31, UV.y * 0.083 + 0.11)).r;
	float variant_mask = smoothstep(0.24, 0.76, macro_low * 0.72 + macro_mid * 0.28);
	// Low-frequency domain warping is subtle in centimetres but important
	// perceptually: repeated mineral blotches no longer land on a strict grid.
	vec2 tile_warp = vec2(macro_mid - 0.5, macro_low - 0.5) * 0.115;
	uv_primary += tile_warp;
	uv_variant -= tile_warp.yx * 0.73;

	vec3 albedo_a_scan = texture(albedo_primary, uv_primary).rgb;
	// The round-12 scan derivative is exposure-normalized, which is correct for
	// lighting but over-compresses its tiny aggregate luminance deviations.  Expand
	// them around the measured neutral mean only (no hue shift or global darkening)
	// so individual mineral facets survive 720p minification without synthetic noise.
	vec3 albedo_a = clamp(mix(vec3(0.330, 0.323, 0.306), albedo_a_scan, 1.85), vec3(0.0), vec3(1.0));
	vec3 albedo_b = texture(albedo_variant, uv_variant).rgb;
	vec3 albedo = mix(albedo_a, albedo_b, variant_mask * 0.42);
	// Large scale mineral-value modulation breaks the strongest remaining tiling
	// cue without painting synthetic blotches onto the carriageway.
	albedo *= 0.92 + macro_low * 0.13 + (macro_mid - 0.5) * 0.07;

	vec3 normal_tex = normalize(mix(
		texture(normal_primary, uv_primary).rgb,
		texture(normal_variant, uv_variant).rgb,
		variant_mask * 0.55
	));
	// Scan-correlated close detail supplies the road-level bitumen grain missing
	// from the broad photogrammetry tile.  It is deliberately incommensurate with
	// both base tiles and modulated by the cavity mask so it reads as mineral
	// aggregate/polishing rather than an overlaid procedural noise pattern.
	vec2 uv_close = vec2(UV.x * 31.0 + macro_mid * 0.11, UV.y * 17.0 + macro_low * 0.07);
	vec3 close_normal = texture(close_detail_normal, uv_close).rgb;
	float cavity = texture(cavity_detail, vec2(UV.x * 23.0, UV.y * 13.0)).r;
	normal_tex = normalize(mix(normal_tex, close_normal, 0.46));
	albedo *= 0.85 + cavity * 0.26;
	// A coarser correlated mineral-passband survives 720p minification.  Without
	// this mid-frequency term the very fine close detail above averages back to a
	// flat vector-gray carriageway in road-level chase shots even though the PBR
	// inputs themselves are correct.
	float mid_cavity = texture(cavity_detail, vec2(UV.x * 5.3 + 0.17, UV.y * 2.1 + macro_mid * 0.09)).r;
	// Center the scanned cavity response on its measured mean; the raw 0.5
	// assumption previously compressed the useful mineral variation to only a
	// few percent and made the close road read as smooth filler.
	float mid_mineral_contrast = (mid_cavity - 0.46) * 0.72;
	// Reuse the scan-correlated roughness/grain map as a restrained luminance
	// modulation.  GL minification otherwise throws away the centimetre-scale
	// aggregate at exactly the road-level distances used by the evidence camera.
	float close_grain = texture(close_detail_roughness, uv_close * vec2(0.23, 0.29)).r;
	float close_mineral_contrast = (close_grain - 0.58) * 0.72;
	albedo *= 0.932 * (1.0 + mid_mineral_contrast) * (1.0 + close_mineral_contrast);
	float rough_a = texture(roughness_primary, uv_primary).r;
	float rough_b = texture(roughness_variant, uv_variant).r;
	float roughness = mix(rough_a, rough_b, variant_mask * 0.50);

	// Wheel-polished lanes are a grayscale roughness strip generated with
	// wandering paired tracks.  Blend it gently at low frequency; polished
	// asphalt catches low-angle sunset highlights while aggregate stays matte.
	float polish = texture(wheel_polish, vec2(UV.x, UV.y * 0.075)).r;
	roughness = mix(roughness, polish, 0.22);
	float close_rough = close_grain;
	roughness = clamp(roughness + (macro_mid - 0.5) * 0.08 + (close_rough - 0.5) * 0.13, 0.34, 0.98);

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
	SPECULAR = 0.46;
}
