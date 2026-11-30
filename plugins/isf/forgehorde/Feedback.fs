/*{
	"CREDIT": "ForgeHorde",
	"DESCRIPTION": "Video feedback: every frame is laid over the last one, slightly zoomed, turned and shifted, so moving things leave trails that spiral away and fade.",
	"ISFVSN": "2",
	"CATEGORIES": ["Feedback", "Stylize"],
	"INPUTS": [
		{ "NAME": "inputImage", "TYPE": "image" },
		{ "NAME": "keep", "LABEL": "Trail length", "TYPE": "float", "MIN": 0.0, "MAX": 0.99, "DEFAULT": 0.88 },
		{ "NAME": "zoom", "LABEL": "Zoom per frame", "TYPE": "float", "MIN": -0.05, "MAX": 0.05, "DEFAULT": 0.012 },
		{ "NAME": "turn", "LABEL": "Turn per frame (degrees)", "TYPE": "float", "MIN": -5.0, "MAX": 5.0, "DEFAULT": 0.6 },
		{ "NAME": "drift", "LABEL": "Drift", "TYPE": "point2D", "MIN": [-0.02, -0.02], "MAX": [0.02, 0.02], "DEFAULT": [0.0, 0.0] },
		{ "NAME": "centre", "LABEL": "Centre", "TYPE": "point2D", "MIN": [0.0, 0.0], "MAX": [1.0, 1.0], "DEFAULT": [0.5, 0.5] },
		{ "NAME": "hueShift", "LABEL": "Colour shift per frame", "TYPE": "float", "MIN": 0.0, "MAX": 0.1, "DEFAULT": 0.015 },
		{ "NAME": "only", "LABEL": "Trails from bright parts only", "TYPE": "float", "MIN": 0.0, "MAX": 1.0, "DEFAULT": 0.0 }
	],
	"PASSES": [
		{ "TARGET": "trail", "PERSISTENT": true },
		{ }
	]
}*/

vec3 hueTurn(vec3 c, float a) {   // turn the colour about the grey axis (Rodrigues)
	const vec3 k = vec3(0.57735);
	float ca = cos(a);
	return c * ca + cross(k, c) * sin(a) + k * dot(k, c) * (1.0 - ca);
}

void main() {
	vec2 uv = isf_FragNormCoord;
	vec4 now = IMG_NORM_PIXEL(inputImage, uv);
	if (PASSINDEX == 0) {
		// where this pixel was a frame ago: back through the zoom and turn about the centre
		float aspect = RENDERSIZE.x / RENDERSIZE.y;
		vec2 p = (uv - centre) * vec2(aspect, 1.0);
		float a = radians(-turn);
		p = mat2(cos(a), sin(a), -sin(a), cos(a)) * p / (1.0 + zoom);
		vec2 from = p / vec2(aspect, 1.0) + centre - drift;
		vec4 old = (FRAMEINDEX == 0 || any(lessThan(from, vec2(0.0))) || any(greaterThan(from, vec2(1.0))))
			? vec4(0.0) : IMG_NORM_PIXEL(trail, from);
		old.rgb = hueTurn(old.rgb, hueShift * 6.2832) * keep;
		float lift = mix(1.0, smoothstep(0.55, 0.8, max(now.r, max(now.g, now.b))), only);
		gl_FragColor = vec4(max(old.rgb, now.rgb * lift), 1.0);
	} else {
		vec3 t = IMG_NORM_PIXEL(trail, uv).rgb;
		gl_FragColor = vec4(max(now.rgb, t), now.a);
	}
}
