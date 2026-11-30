/*{
	"CREDIT": "ForgeHorde",
	"DESCRIPTION": "Movement for a still: motion blur or speed lines along the direction of travel, a zoom blur toward a point, manga focus lines round a clear middle, or manga speed lines: bold tapered strokes along the direction of travel, thicker away from the area (a figure crossing the frame; Line colour black, Fade background for the white-out behind them). Put the area round the moving figure and its trail (for focus lines and zoom blur, the area is the part kept clear), or tick Whole picture for a camera move. Under a figure's layer it moves only what is behind the figure (the camera following it); Lines only behind keeps speed lines off the figure's front.",
	"ISFVSN": "2",
	"CATEGORIES": ["Motion", "Stylize"],
	"INPUTS": [
		{ "NAME": "inputImage", "TYPE": "image" },
		{ "NAME": "mode", "LABEL": "Kind", "TYPE": "long", "VALUES": [0, 1, 2, 3, 4], "LABELS": ["Motion blur", "Speed lines", "Zoom blur", "Focus lines", "Manga speed lines"], "DEFAULT": 0 },
		{ "NAME": "angle", "LABEL": "Direction of travel (degrees, 0 = right, 90 = up)", "TYPE": "float", "MIN": -180.0, "MAX": 180.0, "DEFAULT": 0.0 },
		{ "NAME": "amount", "LABEL": "Strength", "TYPE": "float", "MIN": 0.0, "MAX": 1.0, "DEFAULT": 0.5 },
		{ "NAME": "centre", "LABEL": "Area centre", "TYPE": "point2D", "DEFAULT": [0.5, 0.5], "MIN": [0.0, 0.0], "MAX": [1.0, 1.0] },
		{ "NAME": "areaW", "LABEL": "Area width", "TYPE": "float", "MIN": 0.02, "MAX": 1.5, "DEFAULT": 0.4 },
		{ "NAME": "areaH", "LABEL": "Area height", "TYPE": "float", "MIN": 0.02, "MAX": 1.5, "DEFAULT": 0.6 },
		{ "NAME": "feather", "LABEL": "Soft edge", "TYPE": "float", "MIN": 0.0, "MAX": 1.0, "DEFAULT": 0.35 },
		{ "NAME": "whole", "LABEL": "Whole picture (camera move)", "TYPE": "bool", "DEFAULT": false },
		{ "NAME": "trail", "LABEL": "Lines only behind (speed lines: none over the figure's front or face)", "TYPE": "bool", "DEFAULT": false },
		{ "NAME": "density", "LABEL": "Lines", "TYPE": "float", "MIN": 10.0, "MAX": 300.0, "DEFAULT": 90.0 },
		{ "NAME": "thickness", "LABEL": "Line thickness", "TYPE": "float", "MIN": 0.05, "MAX": 1.0, "DEFAULT": 0.35 },
		{ "NAME": "ink", "LABEL": "Line colour", "TYPE": "color", "DEFAULT": [1.0, 1.0, 1.0, 0.85] },
		{ "NAME": "wash", "LABEL": "Fade background (focus and manga lines: paler away from the area)", "TYPE": "float", "MIN": 0.0, "MAX": 1.0, "DEFAULT": 0.0 }
	]
}*/

const float PI = 3.14159265;

float hash(float n) {
	return fract(sin(n * 127.1) * 43758.5453);
}

// 0 outside the area, 1 inside, with a soft edge; the area is an ellipse in picture units.
// d is how far out the point is: 1.0 on the ellipse's edge.
float areaDistance(vec2 uv, vec2 c) {
	return length((uv - c) / (vec2(areaW, areaH) * 0.5));
}

float inside(float d) {
	return 1.0 - smoothstep(max(1.0 - feather, 0.0), 1.0 + 0.0001, d);
}

// Average of samples along a line behind each point: the picture smeared the way it travelled.
vec4 smear(vec2 uv, vec2 step) {
	vec4 sum = vec4(0.0);
	float total = 0.0;
	for (int i = 0; i < 24; i++) {
		float t = float(i) / 23.0;
		float w = 1.0 - t * 0.7;                              // nearer samples count more: a trail, not a ghost
		vec2 at = clamp(uv + step * t, 0.0, 1.0);            // ahead of each point: the trail falls behind; the ISF reader wants a plain name here
		sum += IMG_NORM_PIXEL(inputImage, at) * w;
		total += w;
	}
	return sum / total;
}

void main() {
	vec2 uv = isf_FragNormCoord;
	vec4 base = IMG_NORM_PIXEL(inputImage, uv);
	float aspect = RENDERSIZE.x / RENDERSIZE.y;
	vec2 c = vec2(centre.x, 1.0 - centre.y);                  // the controls count down from the top
	float d = areaDistance(uv, c);
	float a = radians(angle);
	vec2 dir = vec2(cos(a) / aspect, sin(a));                 // the same angle on screen whatever the shape
	float len = 0.07 * amount;                             // strength 1: a trail 7 % of the width
	vec4 outc = base;

	if (mode == 0 || mode == 1) {
		float m = whole ? 1.0 : inside(d);
		vec4 blurred = smear(uv, dir * len * (mode == 1 ? 0.2 : 1.0));   // speed lines keep the figure readable: a light trail only
		outc = mix(base, blurred, m);
		if (mode == 1) {
			// streaks parallel to the travel: across = which line, along = where on it
			vec2 p = vec2(uv.x * aspect, uv.y);
			vec2 fwd = vec2(cos(a), sin(a));
			float along = dot(p, fwd);
			float across = dot(p, vec2(-fwd.y, fwd.x)) * density;
			float id = floor(across);
			float r = hash(id);
			float dash = fract(along * (1.5 + r * 2.0) + r * 13.0);
			float on = step(0.45 + 0.4 * (1.0 - amount), r)      // fewer lines when the strength is low
			         * smoothstep(0.0, 0.08, dash) * (1.0 - smoothstep(0.35, 0.75, dash));
			float line = on * (1.0 - smoothstep(thickness * 0.5, thickness * 0.5 + 0.08, abs(fract(across) - 0.5)));
			if (trail) {
				// only behind the area's centre, against the travel; lines thin out toward the front
				float back = dot((uv - c) * vec2(aspect, 1.0), -fwd) / max(areaW * aspect, 0.01);
				line *= smoothstep(-0.05, 0.25, back);
			}
			outc.rgb = mix(outc.rgb, ink.rgb, clamp(line * ink.a * m, 0.0, 1.0));
		}
	} else if (mode == 2) {
		// zoom: samples pulled toward the centre, stronger further out; the area stays sharp
		float m = whole ? 1.0 : 1.0 - inside(d);
		vec4 sum = vec4(0.0);
		for (int i = 0; i < 24; i++) {
			float t = float(i) / 23.0;
			vec2 at = mix(uv, c, t * len * 1.5);
			sum += IMG_NORM_PIXEL(inputImage, at);
		}
		outc = mix(base, sum / 24.0, m);
	} else if (mode == 4) {
		// manga speed lines: long strokes parallel to the travel, each tapered to a point at both ends,
		// of mixed lengths and weights, none inside the area and heavier the further out they are
		vec2 p = vec2(uv.x * aspect, uv.y);
		vec2 fwd = vec2(cos(a), sin(a));
		float along = dot(p, fwd);
		float across = dot(p, vec2(-fwd.y, fwd.x)) * density;
		float id = floor(across);
		float r = hash(id + 31.0);
		float r2 = hash(id * 1.7 + 5.0);
		float strokeLen = mix(0.25, 1.1, r2);                        // in picture heights
		float period = strokeLen * (1.0 + mix(0.25, 1.0, hash(id + 11.0)));
		float t = fract((along + r * 7.0) / period) * period / strokeLen;   // 0-1 along the stroke, past 1 in the gap
		float profile = t < 1.0 ? pow(sin(PI * t), 0.6) : 0.0;
		float out1 = whole ? 1.0 : 1.0 - inside(d);
		float grow = whole ? 1.0 : clamp((d - 0.8) / 1.2, 0.25, 1.0);
		float keep = step(0.1 + 0.6 * (1.0 - amount), r);
		float halfW = thickness * 0.5 * profile * mix(0.45, 1.0, r2) * grow;
		float line = keep * out1 * (1.0 - smoothstep(halfW, halfW + 0.1, abs(fract(across) - 0.5)));
		if (trail) {
			float back = dot((uv - c) * vec2(aspect, 1.0), -fwd) / max(areaW * aspect, 0.01);
			line *= smoothstep(-0.05, 0.25, back);
		}
		outc.rgb = mix(base.rgb, vec3(1.0), wash * out1);
		outc.rgb = mix(outc.rgb, ink.rgb, clamp(line * ink.a, 0.0, 1.0));
	} else {
		// focus lines: thin rays from the edge toward the clear middle, each its own length
		vec2 p = (uv - c) * vec2(aspect, 1.0);
		float theta = atan(p.y, p.x) / (2.0 * PI) + 0.5;
		float rays = density * 2.0;
		float id = floor(theta * rays);
		float r = hash(id + 7.0);
		float start = 1.0 + r * 0.6 * (1.0 - amount * 0.6);   // where the ray begins, past the clear area
		float reach = smoothstep(start, start + 0.25, d);
		float width = thickness * 0.5 * clamp((d - start) / 1.5, 0.05, 1.0);   // thin at the tip, wider at the edge
		float line = step(0.35, r) * reach * (1.0 - smoothstep(width, width + 0.06, abs(fract(theta * rays) - 0.5)));
		outc.rgb = mix(base.rgb, vec3(1.0), wash * smoothstep(1.0, 1.6, d));
		outc.rgb = mix(outc.rgb, ink.rgb, clamp(line * ink.a, 0.0, 1.0));
	}
	gl_FragColor = vec4(outc.rgb, base.a);
}
