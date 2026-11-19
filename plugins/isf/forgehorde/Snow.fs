/*{
	"CREDIT": "ForgeHorde",
	"DESCRIPTION": "Snow over the picture: three depths of soft flakes drifting down and swaying in the wind.",
	"ISFVSN": "2",
	"CATEGORIES": ["Weather", "Generator"],
	"INPUTS": [
		{ "NAME": "inputImage", "TYPE": "image" },
		{ "NAME": "amount", "LABEL": "Amount", "TYPE": "float", "MIN": 0.0, "MAX": 1.0, "DEFAULT": 0.6 },
		{ "NAME": "speed", "LABEL": "Speed", "TYPE": "float", "MIN": 0.05, "MAX": 2.0, "DEFAULT": 0.5 },
		{ "NAME": "wind", "LABEL": "Wind", "TYPE": "float", "MIN": -1.0, "MAX": 1.0, "DEFAULT": 0.2 },
		{ "NAME": "flake", "LABEL": "Flake size", "TYPE": "float", "MIN": 0.3, "MAX": 3.0, "DEFAULT": 1.0 },
		{ "NAME": "tint", "LABEL": "Snow colour", "TYPE": "color", "DEFAULT": [1.0, 1.0, 1.0, 0.9] }
	]
}*/

float hash(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

// One depth of snow: a flake in some cells, placed at random in its cell, swaying.
float snowLayer(vec2 uv, float scale, float fall, float radius, float seed) {
	vec2 p = uv * scale;
	p.y += TIME * speed * fall;
	p.x += TIME * speed * wind * fall * 0.6;
	vec2 id = floor(p);
	vec2 cell = fract(p) - 0.5;
	float r = hash(id + seed);
	if (r > amount) return 0.0;
	vec2 at = vec2(hash(id + seed + 3.1), hash(id + seed + 7.7)) - 0.5;
	at *= 0.6;
	at.x += sin(TIME * (0.6 + r) + r * 6.2831) * 0.15;   // each flake sways at its own pace
	float d = length(cell - at);
	return smoothstep(radius * flake, radius * flake * 0.35, d);
}

void main() {
	vec4 base = IMG_THIS_NORM_PIXEL(inputImage);
	vec2 uv = isf_FragNormCoord;
	uv.x *= RENDERSIZE.x / RENDERSIZE.y;
	float snow = snowLayer(uv, 26.0, 0.5, 0.06, 1.0) * 0.55
	           + snowLayer(uv, 15.0, 0.8, 0.08, 2.0) * 0.8
	           + snowLayer(uv, 8.0, 1.2, 0.09, 3.0);
	gl_FragColor = vec4(mix(base.rgb, tint.rgb, clamp(snow * tint.a, 0.0, 1.0)), base.a);
}
