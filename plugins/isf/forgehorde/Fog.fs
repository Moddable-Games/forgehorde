/*{
	"CREDIT": "ForgeHorde",
	"DESCRIPTION": "Drifting fog: layered noise rolling across the picture, thickest near the ground.",
	"ISFVSN": "2",
	"CATEGORIES": ["Weather", "Generator"],
	"INPUTS": [
		{ "NAME": "inputImage", "TYPE": "image" },
		{ "NAME": "density", "LABEL": "Density", "TYPE": "float", "MIN": 0.0, "MAX": 1.0, "DEFAULT": 0.55 },
		{ "NAME": "speed", "LABEL": "Drift speed", "TYPE": "float", "MIN": 0.0, "MAX": 1.0, "DEFAULT": 0.15 },
		{ "NAME": "scale", "LABEL": "Billow size", "TYPE": "float", "MIN": 0.5, "MAX": 8.0, "DEFAULT": 2.5 },
		{ "NAME": "height", "LABEL": "How high it reaches", "TYPE": "float", "MIN": 0.05, "MAX": 1.0, "DEFAULT": 0.6 },
		{ "NAME": "tint", "LABEL": "Fog colour", "TYPE": "color", "DEFAULT": [0.72, 0.76, 0.82, 1.0] }
	]
}*/

float hash(vec2 p) {
	return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453);
}

float noise(vec2 p) {
	vec2 i = floor(p), f = fract(p);
	vec2 u = f * f * (3.0 - 2.0 * f);
	return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), u.x),
	           mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), u.x), u.y);
}

float fbm(vec2 p) {
	float v = 0.0, a = 0.5;
	for (int k = 0; k < 5; k++) {
		v += a * noise(p);
		p = p * 2.03 + vec2(1.7, 9.2);
		a *= 0.5;
	}
	return v;
}

void main() {
	vec4 base = IMG_THIS_NORM_PIXEL(inputImage);
	vec2 uv = isf_FragNormCoord;
	vec2 p = vec2(uv.x * RENDERSIZE.x / RENDERSIZE.y, uv.y) * scale;
	// two sheets drifting at different speeds, so the fog seems to roll rather than slide
	float f = fbm(p + vec2(TIME * speed, 0.0)) * 0.6 + fbm(p * 1.7 - vec2(TIME * speed * 1.6, TIME * speed * 0.2)) * 0.4;
	float ground = 1.0 - smoothstep(0.0, height, uv.y);   // thickest at the bottom
	float amount = clamp(smoothstep(0.25, 0.85, f) * density * (0.35 + 0.65 * ground) * 1.4, 0.0, 1.0);
	gl_FragColor = vec4(mix(base.rgb, tint.rgb, amount * tint.a), base.a);
}
