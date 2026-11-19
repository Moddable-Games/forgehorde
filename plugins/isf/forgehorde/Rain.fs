/*{
	"CREDIT": "ForgeHorde",
	"DESCRIPTION": "Rain over the picture: three depths of falling streaks, slanted by the wind, with the scene dimmed under the cloud.",
	"ISFVSN": "2",
	"CATEGORIES": ["Weather", "Generator"],
	"INPUTS": [
		{ "NAME": "inputImage", "TYPE": "image" },
		{ "NAME": "amount", "LABEL": "Amount", "TYPE": "float", "MIN": 0.0, "MAX": 1.0, "DEFAULT": 0.6 },
		{ "NAME": "speed", "LABEL": "Speed", "TYPE": "float", "MIN": 0.1, "MAX": 3.0, "DEFAULT": 1.0 },
		{ "NAME": "wind", "LABEL": "Wind (slant)", "TYPE": "float", "MIN": -0.6, "MAX": 0.6, "DEFAULT": 0.15 },
		{ "NAME": "streak", "LABEL": "Streak length", "TYPE": "float", "MIN": 0.1, "MAX": 0.9, "DEFAULT": 0.45 },
		{ "NAME": "dim", "LABEL": "Darken the scene", "TYPE": "float", "MIN": 0.0, "MAX": 0.6, "DEFAULT": 0.15 },
		{ "NAME": "tint", "LABEL": "Rain colour", "TYPE": "color", "DEFAULT": [0.78, 0.86, 0.95, 0.55] }
	]
}*/

float hash(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

// One depth of rain: narrow tall cells, one streak per cell that falls through it.
// scale: columns across the picture; far layers are denser, thinner and slower.
float rainLayer(vec2 uv, float scale, float fall, float width) {
	vec2 p = vec2(uv.x * scale, uv.y * scale * 0.18);
	float col = floor(p.x);
	float r = hash(vec2(col, scale));
	p.y += TIME * speed * fall * (0.8 + 0.4 * r) + r * 37.0;
	float row = floor(p.y);
	vec2 cell = fract(p);
	float r2 = hash(vec2(col, row + scale));
	if (r2 > amount) return 0.0;                         // fewer drops when the amount is low
	float x = abs(cell.x - 0.5 - (r2 - 0.5) * 0.7);
	float across = smoothstep(width, 0.0, x);
	float along = cell.y < streak ? 1.0 - cell.y / streak : 0.0;   // bright head at the bottom, tail fading up
	return across * along * along;
}

void main() {
	vec4 base = IMG_THIS_NORM_PIXEL(inputImage);
	vec2 uv = isf_FragNormCoord;
	uv.x *= RENDERSIZE.x / RENDERSIZE.y;
	uv.x += uv.y * wind;                                  // the wind slants every streak the same way
	float rain = rainLayer(uv, 90.0, 1.6, 0.10) * 0.45
	           + rainLayer(uv + 0.31, 55.0, 2.2, 0.08) * 0.7
	           + rainLayer(uv + 0.67, 28.0, 3.0, 0.06);
	vec3 scene = base.rgb * (1.0 - dim * amount);
	gl_FragColor = vec4(mix(scene, tint.rgb, clamp(rain * tint.a, 0.0, 1.0)), base.a);
}
