#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 trackColor;
    vec4 fillColor;
    vec4 handleColor;
    vec4 geom;
    vec4 trackGeom;
    vec4 waveParams;
    vec4 handleGeom;
};

const float PI = 3.14159265359;

float capsuleMask(vec2 pos, vec2 origin, float w, float h) {
    if (w <= 0.0 || h <= 0.0) {
        return 0.0;
    }
    float r = min(w, h) * 0.5;
    vec2 center = origin + vec2(w, h) * 0.5;
    vec2 p = pos - center;
    vec2 b = vec2(w, h) * 0.5 - vec2(r);
    vec2 q = abs(p) - b;
    float d = length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
    return smoothstep(0.65, -0.65, d);
}

float waveMask(vec2 pos, float start, float end, float base, float amplitude, float wavelength, float phase, float lead, float trail) {
    float span = end - start;
    if (span <= 0.0 || amplitude <= 0.0) {
        return 0.0;
    }
    float offset = pos.x - start;
    float horiz = smoothstep(-0.65, 0.65, offset) * smoothstep(-0.65, 0.65, span - offset);
    if (horiz <= 0.0) {
        return 0.0;
    }
    float clampedOff = clamp(offset, 0.0, span);
    float taper = min(1.0, min(clampedOff / lead, (span - clampedOff) / trail));
    float envelope = taper * taper * (3.0 - 2.0 * taper);
    float angular = 2.0 * PI / max(1.0, wavelength);
    float crest = 0.5 * (1.0 + sin(angular * clampedOff - phase));
    float yTop = base - amplitude * envelope * crest;
    float vert = smoothstep(yTop - 0.65, yTop + 0.65, pos.y) * smoothstep(base + 0.65, base - 0.65, pos.y);
    return horiz * vert;
}

vec4 blendOver(vec4 base, vec3 rgb, float alpha) {
    float a = clamp(alpha, 0.0, 1.0);
    vec4 src = vec4(rgb * a, a);
    return src + base * (1.0 - src.a);
}

void main() {
    vec2 size = geom.xy;
    float uiScale = geom.z;
    vec2 pos = qt_TexCoord0 * size;

    float left = trackGeom.x;
    float top = trackGeom.y;
    float usable = trackGeom.z;
    float trackH = trackGeom.w;

    float progress = waveParams.x;
    float waveAmp = waveParams.y;
    float wavePhase = waveParams.z;
    float waveOpacity = waveParams.w;

    float fillWidth = usable * progress;
    vec4 accum = vec4(0.0);

    float mTrack = capsuleMask(pos, vec2(left, top), usable, trackH);
    if (mTrack > 0.0) {
        accum = blendOver(accum, trackColor.rgb, mTrack * trackColor.a * waveOpacity * 0.28);
    }

    float mFill = capsuleMask(pos, vec2(left, top), max(0.0, fillWidth), trackH);
    if (mFill > 0.0) {
        accum = blendOver(accum, fillColor.rgb, mFill * fillColor.a * waveOpacity);
    }

    if (waveAmp > 0.001 && fillWidth > 0.0) {
        float base = top + uiScale;
        float swell = 0.84 + 0.16 * cos(wavePhase * 1.1 + PI);
        float waveEnd = min(left + usable, left + fillWidth);
        float span = max(0.0, waveEnd - left);
        float lead = max(1.0, min(64.0 * uiScale, span * 0.34));

        float m1 = waveMask(pos, left, waveEnd, base, 14.0 * uiScale * 0.65 * waveAmp, usable / 3.0 * 1.75, wavePhase, lead, min(130.0 * uiScale, max(1.0, span - lead)));
        if (m1 > 0.0) {
            accum = blendOver(accum, fillColor.rgb, m1 * fillColor.a * waveOpacity * 0.5);
        }

        float m2 = waveMask(pos, left, waveEnd, base, 14.0 * uiScale * 0.71 * swell * waveAmp, usable / 3.0 * 1.05, 2.2 * wavePhase + 1.8, lead, min(105.0 * uiScale, max(1.0, span - lead)));
        if (m2 > 0.0) {
            accum = blendOver(accum, fillColor.rgb, m2 * fillColor.a * waveOpacity * 0.9);
        }
    }

    if (geom.w > 0.5) {
        float handleSize = handleGeom.x;
        float cx = left + fillWidth;
        float cy = handleGeom.y;
        float hScale = max(0.01, handleGeom.z);
        float hTint = handleGeom.w;
        float r = (handleSize * 0.5) * hScale;

        float pads[3] = float[3](3.0, 2.0, 1.0);
        float shAlphas[3] = float[3](9.0 / 255.0, 18.0 / 255.0, 35.0 / 255.0);
        for (int i = 0; i < 3; i++) {
            float sr = r + pads[i] * uiScale * hScale;
            float sd = length(pos - vec2(cx, cy + uiScale * hScale)) - sr;
            float sm = smoothstep(0.65, -0.65, sd);
            if (sm > 0.0) {
                accum = blendOver(accum, vec3(0.0), sm * shAlphas[i]);
            }
        }

        float hd = length(pos - vec2(cx, cy)) - r;
        float hm = smoothstep(0.65, -0.65, hd);
        if (hm > 0.0) {
            accum = blendOver(accum, handleColor.rgb, hm * handleColor.a);
            if (hTint > 0.0) {
                float ta = floor(38.0 * hTint + 0.5) / 255.0;
                accum = blendOver(accum, vec3(1.0), hm * ta);
            }
        }
    }

    fragColor = accum * qt_Opacity;
}
