/*{
	"CREDIT": "ForgeHorde",
	"DESCRIPTION": "Reaction-diffusion (Gray-Scott): living patterns of spots, stripes or coral grow out of the picture's bright edges and keep moving. Builds up over time, so it shows in video, not on a still.",
	"ISFVSN": "2",
	"CATEGORIES": ["Generator", "Feedback", "Stylize"],
	"INPUTS": [
		{ "NAME": "inputImage", "TYPE": "image" },
		{ "NAME": "pattern", "LABEL": "Pattern", "TYPE": "long", "VALUES": [0, 1, 2, 3], "LABELS": ["Coral", "Spots", "Stripes", "Worms"], "DEFAULT": 0 },
		{ "NAME": "grain", "LABEL": "Pattern size", "TYPE": "float", "MIN": 1.0, "MAX": 8.0, "DEFAULT": 3.0 },
		{ "NAME": "seed", "LABEL": "Grows from the picture", "TYPE": "float", "MIN": 0.0, "MAX": 1.0, "DEFAULT": 0.5 },
		{ "NAME": "amount", "LABEL": "Amount", "TYPE": "float", "MIN": 0.0, "MAX": 1.0, "DEFAULT": 0.85 },
		{ "NAME": "low", "LABEL": "Colour", "TYPE": "color", "DEFAULT": [0.02, 0.9, 0.85, 1.0] },
		{ "NAME": "high", "LABEL": "Edge colour", "TYPE": "color", "DEFAULT": [0.95, 0.1, 0.7, 1.0] }
	],
	"PASSES": [
		{ "TARGET": "stateA", "PERSISTENT": true, "FLOAT": true, "WIDTH": "floor($WIDTH/$grain)", "HEIGHT": "floor($HEIGHT/$grain)" },
		{ "TARGET": "stateB", "PERSISTENT": true, "FLOAT": true, "WIDTH": "floor($WIDTH/$grain)", "HEIGHT": "floor($HEIGHT/$grain)" },
		{ "TARGET": "stateC", "PERSISTENT": true, "FLOAT": true, "WIDTH": "floor($WIDTH/$grain)", "HEIGHT": "floor($HEIGHT/$grain)" },
		{ "TARGET": "stateD", "PERSISTENT": true, "FLOAT": true, "WIDTH": "floor($WIDTH/$grain)", "HEIGHT": "floor($HEIGHT/$grain)" },
		{ }
	]
}*/

// Four simulation steps a frame, each pass reading the one before (the first reads the
// last pass of the frame before). State: r = 1 - U (so empty buffers start as U = 1),
// g = V. Feed and kill rates for each pattern from Pearson's map of Gray-Scott.

vec2 state(int from, vec2 uv) {
	vec4 s;
	if (from == 0) s = IMG_NORM_PIXEL(stateD, uv);
	else if (from == 1) s = IMG_NORM_PIXEL(stateA, uv);
	else if (from == 2) s = IMG_NORM_PIXEL(stateB, uv);
	else s = IMG_NORM_PIXEL(stateC, uv);
	return vec2(1.0 - s.r, s.g);
}

float luma(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }

void main() {
	vec2 uv = isf_FragNormCoord;
	if (PASSINDEX < 4) {
		vec2 px = 1.0 / RENDERSIZE;
		// the picture's edges (where brightness changes), to seed and to keep feeding V
		float e = abs(luma(IMG_NORM_PIXEL(inputImage, uv + vec2(px.x, 0.0)).rgb) - luma(IMG_NORM_PIXEL(inputImage, uv - vec2(px.x, 0.0)).rgb))
		        + abs(luma(IMG_NORM_PIXEL(inputImage, uv + vec2(0.0, px.y)).rgb) - luma(IMG_NORM_PIXEL(inputImage, uv - vec2(0.0, px.y)).rgb));
		float bright = smoothstep(0.55, 0.9, luma(IMG_NORM_PIXEL(inputImage, uv).rgb));
		vec2 c = state(PASSINDEX, uv);
		if (FRAMEINDEX == 0 || TIMEDELTA < 0.0) {
			// a fresh start (first frame, or time went back: a seek or a replay): V planted on the
			// picture's edges and bright parts, plus scattered 5 x 5 seeds so a plain picture grows too
			// (single pixels die out before they spread)
			float r = fract(sin(dot(floor(uv * RENDERSIZE / 5.0), vec2(12.9898, 78.233))) * 43758.5453);
			float v = max(step(0.12, e + bright * 0.3), step(0.97, r));
			gl_FragColor = vec4(1.0 - 0.5 * v, 0.25 * v, 0.0, 1.0);
			return;
		}
		// five-point Laplacian plus diagonals (weights 0.2 and 0.05)
		vec2 lap = -c
			+ 0.2 * (state(PASSINDEX, uv + vec2(px.x, 0.0)) + state(PASSINDEX, uv - vec2(px.x, 0.0))
			       + state(PASSINDEX, uv + vec2(0.0, px.y)) + state(PASSINDEX, uv - vec2(0.0, px.y)))
			+ 0.05 * (state(PASSINDEX, uv + px) + state(PASSINDEX, uv - px)
			        + state(PASSINDEX, uv + vec2(px.x, -px.y)) + state(PASSINDEX, uv + vec2(-px.x, px.y)));
		vec2 fk = pattern == 1 ? vec2(0.0367, 0.0649) : pattern == 2 ? vec2(0.029, 0.057) : pattern == 3 ? vec2(0.078, 0.061) : vec2(0.0545, 0.062);
		float uvv = c.x * c.y * c.y;
		vec2 next = c + vec2(1.0 * lap.x - uvv + fk.x * (1.0 - c.x), 0.5 * lap.y + uvv - (fk.x + fk.y) * c.y);
		next.y += seed * (e + bright * 0.2) * 0.05;   // the picture keeps feeding it
		next = clamp(next, 0.0, 1.0);
		gl_FragColor = vec4(1.0 - next.x, next.y, 0.0, 1.0);
	} else {
		vec4 base = IMG_NORM_PIXEL(inputImage, uv);
		float v = IMG_NORM_PIXEL(stateD, uv).g;
		float k = smoothstep(0.08, 0.3, v);
		vec3 col = mix(low.rgb, high.rgb, smoothstep(0.2, 0.4, v));
		gl_FragColor = vec4(mix(base.rgb, col, k * amount), base.a);
	}
}
