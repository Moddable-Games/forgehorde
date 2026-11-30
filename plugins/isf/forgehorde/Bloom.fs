/*{
	"CREDIT": "ForgeHorde",
	"DESCRIPTION": "Neon bloom: the brightest parts of the picture glow out into the dark around them, as signs do on a wet night.",
	"ISFVSN": "2",
	"CATEGORIES": ["Glow", "Stylize"],
	"INPUTS": [
		{ "NAME": "inputImage", "TYPE": "image" },
		{ "NAME": "threshold", "LABEL": "Glows from brightness", "TYPE": "float", "MIN": 0.0, "MAX": 1.0, "DEFAULT": 0.45 },
		{ "NAME": "strength", "LABEL": "Strength", "TYPE": "float", "MIN": 0.0, "MAX": 4.0, "DEFAULT": 2.0 },
		{ "NAME": "radius", "LABEL": "Reach", "TYPE": "float", "MIN": 0.5, "MAX": 6.0, "DEFAULT": 3.0 },
		{ "NAME": "saturation", "LABEL": "Glow colour", "TYPE": "float", "MIN": 0.0, "MAX": 2.0, "DEFAULT": 1.2 },
		{ "NAME": "tint", "LABEL": "Tint", "TYPE": "color", "DEFAULT": [1.0, 1.0, 1.0, 1.0] }
	],
	"PASSES": [
		{ "TARGET": "bright", "WIDTH": "floor($WIDTH/4.0)", "HEIGHT": "floor($HEIGHT/4.0)" },
		{ "TARGET": "blurX", "WIDTH": "floor($WIDTH/4.0)", "HEIGHT": "floor($HEIGHT/4.0)" },
		{ "TARGET": "blurY", "WIDTH": "floor($WIDTH/4.0)", "HEIGHT": "floor($HEIGHT/4.0)" },
		{ }
	]
}*/


void main() {
	vec2 uv = isf_FragNormCoord;
	if (PASSINDEX == 0) {
		// the bright part: anything past the threshold, its colour lifted
		vec3 c = IMG_NORM_PIXEL(inputImage, uv).rgb;
		float l = max(c.r, max(c.g, c.b));
		float k = smoothstep(threshold, threshold + 0.15, l);
		float g = dot(c, vec3(0.299, 0.587, 0.114));
		c = mix(vec3(g), c, saturation);
		gl_FragColor = vec4(c * k, 1.0);
	} else if (PASSINDEX == 1 || PASSINDEX == 2) {
		vec2 dir = (PASSINDEX == 1 ? vec2(1.0, 0.0) : vec2(0.0, 1.0)) * radius / RENDERSIZE;
		vec3 sum = vec3(0.0);
		float total = 0.0;
		for (int i = -6; i <= 6; i++) {
			float w = exp(-float(i * i) / 18.0);
			vec2 at = uv + dir * float(i);
			sum += (PASSINDEX == 1 ? IMG_NORM_PIXEL(bright, at).rgb : IMG_NORM_PIXEL(blurX, at).rgb) * w;
			total += w;
		}
		gl_FragColor = vec4(sum / total, 1.0);
	} else {
		vec4 base = IMG_NORM_PIXEL(inputImage, uv);
		vec3 glow = IMG_NORM_PIXEL(blurY, uv).rgb * tint.rgb * strength;
		gl_FragColor = vec4(1.0 - (1.0 - base.rgb) * (1.0 - clamp(glow, 0.0, 1.0)), base.a);   // screen: light only adds
	}
}
