/*{
	"CREDIT": "ForgeHorde",
	"DESCRIPTION": "Print halftone: the picture as dots of ink on paper. One ink, two inks (duotone) or four (CMYK, each screen at its own angle).",
	"ISFVSN": "2",
	"CATEGORIES": ["Stylize", "Print"],
	"INPUTS": [
		{ "NAME": "inputImage", "TYPE": "image" },
		{ "NAME": "mode", "LABEL": "Inks", "TYPE": "long", "VALUES": [0, 1, 2], "LABELS": ["One ink", "Duotone", "CMYK"], "DEFAULT": 2 },
		{ "NAME": "cell", "LABEL": "Dot spacing (px)", "TYPE": "float", "MIN": 2.0, "MAX": 40.0, "DEFAULT": 7.0 },
		{ "NAME": "angle", "LABEL": "Screen angle", "TYPE": "float", "MIN": 0.0, "MAX": 90.0, "DEFAULT": 45.0 },
		{ "NAME": "shape", "LABEL": "Dot shape", "TYPE": "long", "VALUES": [0, 1, 2], "LABELS": ["Round", "Lines", "Square"], "DEFAULT": 0 },
		{ "NAME": "softness", "LABEL": "Edge softness", "TYPE": "float", "MIN": 0.0, "MAX": 1.0, "DEFAULT": 0.25 },
		{ "NAME": "amount", "LABEL": "Amount", "TYPE": "float", "MIN": 0.0, "MAX": 1.0, "DEFAULT": 1.0 },
		{ "NAME": "paper", "LABEL": "Paper", "TYPE": "color", "DEFAULT": [0.96, 0.94, 0.89, 1.0] },
		{ "NAME": "ink", "LABEL": "Ink", "TYPE": "color", "DEFAULT": [0.08, 0.07, 0.12, 1.0] },
		{ "NAME": "ink2", "LABEL": "Second ink (duotone)", "TYPE": "color", "DEFAULT": [0.93, 0.16, 0.55, 1.0] }
	]
}*/

// One screen of dots turned by `deg`: the cell this pixel is in, the picture read at the
// cell's centre (so every pixel of a dot agrees), and how far the pixel is from the centre.
vec4 cellColour(float deg, out vec2 local) {
	float a = radians(deg);
	vec2 cs = vec2(cos(a), sin(a));
	vec2 p = gl_FragCoord.xy / cell;
	vec2 q = vec2(cs.x * p.x + cs.y * p.y, -cs.y * p.x + cs.x * p.y);      // into the screen's turn
	vec2 centre = floor(q) + 0.5;
	local = q - centre;                                                     // -0.5 .. 0.5
	vec2 back = vec2(cs.x * centre.x - cs.y * centre.y, cs.y * centre.x + cs.x * centre.y) * cell;
	vec2 at = clamp(back / RENDERSIZE, 0.0, 1.0);   // a plain name: the renderer's IMG_ macros split their arguments at commas
	return IMG_NORM_PIXEL(inputImage, at);
}

// How much of the pixel an ink of `tone` (0 none, 1 solid) covers, by dot shape.
float dotAt(vec2 local, float tone) {
	tone = clamp(tone, 0.0, 1.0);
	float d, r;
	if (shape == 1) { d = abs(local.y); r = tone * 0.5; }                   // lines: width follows the tone
	else if (shape == 2) { d = max(abs(local.x), abs(local.y)); r = sqrt(tone) * 0.5; }
	else { d = length(local); r = sqrt(tone) * 0.7071; }                    // a solid dot reaches the corners
	float e = 0.02 + softness * 0.2;
	return 1.0 - smoothstep(r - e, r + e, d);
}

float luma(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }

void main() {
	vec4 base = IMG_THIS_PIXEL(inputImage);
	vec2 l;
	vec3 col;
	if (mode == 2) {
		// CMYK: grey goes to the black screen (under colour removal), each ink at its own angle
		vec4 c = cellColour(angle + 15.0, l);
		float k = dotAt(l, 1.0 - max(c.r, max(c.g, c.b)));
		c = cellColour(angle - 30.0, l);
		float cy = dotAt(l, (max(c.r, max(c.g, c.b)) - c.r) / max(1e-3, max(c.r, max(c.g, c.b))));
		c = cellColour(angle + 30.0, l);
		float ma = dotAt(l, (max(c.r, max(c.g, c.b)) - c.g) / max(1e-3, max(c.r, max(c.g, c.b))));
		c = cellColour(angle, l);
		float ye = dotAt(l, (max(c.r, max(c.g, c.b)) - c.b) / max(1e-3, max(c.r, max(c.g, c.b))));
		col = paper.rgb * vec3(1.0 - cy, 1.0 - ma, 1.0 - ye);
		col = mix(col, ink.rgb, k);
	} else if (mode == 1) {
		// duotone: the coloured ink carries the mid tones, the dark ink the shadows
		vec4 c = cellColour(angle + 45.0, l);
		float mid = dotAt(l, (1.0 - luma(c.rgb)) * 0.85);
		c = cellColour(angle, l);
		float dark = dotAt(l, smoothstep(0.35, 1.0, 1.0 - luma(c.rgb)));
		col = mix(mix(paper.rgb, ink2.rgb, mid), ink.rgb, dark);
	} else {
		vec4 c = cellColour(angle, l);
		col = mix(paper.rgb, ink.rgb, dotAt(l, 1.0 - luma(c.rgb)));
	}
	gl_FragColor = vec4(mix(base.rgb, col, amount), base.a);
}
