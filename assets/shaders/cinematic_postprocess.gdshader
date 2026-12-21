shader_type canvas_item;

// Restrained photographic finishing pass used by the actual game viewport.
// It deliberately avoids screenshot-only manipulation: exposure stays neutral,
// the vignette/grain are subtle, and the HUD lives on a higher CanvasLayer so
// gameplay telemetry remains fully legible.
uniform sampler2D screen_texture : hint_screen_texture, repeat_disable, filter_linear;
uniform float contrast_amount : hint_range(0.9, 1.15) = 1.018;
uniform float saturation_amount : hint_range(0.8, 1.2) = 1.000;
uniform float vignette_strength : hint_range(0.0, 0.2) = 0.075;
uniform float grain_strength : hint_range(0.0, 0.02) = 0.0045;
uniform vec3 warm_highlight : source_color = vec3(1.030, 0.998, 0.945);
uniform vec3 cool_shadow : source_color = vec3(0.995, 0.994, 0.990);

float hash12(vec2 p) {
	vec3 p3 = fract(vec3(p.xyx) * 0.1031);
	p3 += dot(p3, p3.yzx + 33.33);
	return fract((p3.x + p3.y) * p3.z);
}

void fragment() {
	vec2 uv = SCREEN_UV;
	vec3 col = texture(screen_texture, uv).rgb;
	float luma = dot(col, vec3(0.2126, 0.7152, 0.0722));

	// Mild filmic contrast around mid-gray rather than a toy-like saturation push.
	col = (col - vec3(0.5)) * contrast_amount + vec3(0.5);
	float graded_luma = dot(col, vec3(0.2126, 0.7152, 0.0722));
	col = mix(vec3(graded_luma), col, saturation_amount);

	// Warm the lit golden-hour surfaces very slightly while keeping shadows from
	// becoming matte black or saturated purple.  The split is intentionally weak.
	float warm_mix = smoothstep(0.22, 0.86, luma);
	vec3 split_tint = mix(cool_shadow, warm_highlight, warm_mix);
	col *= split_tint;

	// restrained optical vignette; deliberately never crushing the centre of frame.
	vec2 centered = uv - vec2(0.5);
	float vignette = smoothstep(0.28, 0.82, dot(centered, centered) * 2.0);
	col *= 1.0 - vignette * vignette_strength;

	// Static very fine sensor grain breaks large flat tone bands without animated
	// noise shimmer in video evidence.
	float grain = (hash12(uv * vec2(1280.0, 720.0)) - 0.5) * grain_strength;
	col += vec3(grain * (0.35 + 0.65 * (1.0 - luma)));

	COLOR = vec4(clamp(col, vec3(0.0), vec3(1.0)), 1.0);
}
