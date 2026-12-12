#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 accentColor;
    vec4 geom;
    vec4 areaRect;
    vec4 bandGeom;
    vec4 animParams;
    vec4 tops0;
    vec4 tops1;
    vec4 tops2;
    vec4 gains0;
    vec4 gains1;
    vec4 gains2;
};

const float PI = 3.14159265359;

float getVal(vec4 a, vec4 b, vec4 c, int idx) {
    if (idx < 4) {
        if (idx == 0) return a.x;
        if (idx == 1) return a.y;
        if (idx == 2) return a.z;
        return a.w;
    }
    if (idx < 8) {
        int k = idx - 4;
        if (k == 0) return b.x;
        if (k == 1) return b.y;
        if (k == 2) return b.z;
        return b.w;
    }
    return idx == 8 ? c.x : c.y;
}

float outQuad(float t) { return 1.0 - (1.0 - t) * (1.0 - t); }
float outQuart(float t) { return 1.0 - pow(1.0 - t, 4.0); }
float outSine(float t) { return sin(t * PI * 0.5); }
float outExpo(float t) { return t >= 1.0 ? 1.0 : 1.001 * (1.0 - pow(2.0, -10.0 * t)); }
float envelope(float t, float rise, float fall) { return max(0.0, min(1.0, min(t / rise, (1.0 - t) / fall))); }

float roundedBoxSdf(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + vec2(r);
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

float segDist(vec2 p, vec2 a, vec2 b) {
    vec2 ab = b - a;
    float den = max(1e-6, dot(ab, ab));
    float h = clamp(dot(p - a, ab) / den, 0.0, 1.0);
    return length(p - a - ab * h);
}

vec4 blendOver(vec4 base, vec3 rgb, float alpha) {
    float a = clamp(alpha, 0.0, 1.0);
    vec4 src = vec4(rgb * a, a);
    return src + base * (1.0 - src.a);
}

vec4 blendAdd(vec4 base, vec3 rgb, float alpha) {
    float a = clamp(alpha, 0.0, 1.0);
    return vec4(base.rgb + rgb * a, min(1.0, base.a + a));
}

void main() {
    vec2 size = geom.xy;
    float effectRadius = geom.z;
    float uiScale = geom.w;
    vec2 pos = qt_TexCoord0 * size;

    float dOuter = roundedBoxSdf(pos - size * 0.5, size * 0.5, min(effectRadius, min(size.x, size.y) * 0.5));
    float outerMask = smoothstep(0.7, -0.7, dOuter);
    float areaMask = smoothstep(-0.7, 0.7, pos.x - areaRect.x)
        * smoothstep(-0.7, 0.7, areaRect.x + areaRect.z - pos.x)
        * smoothstep(-0.7, 0.7, pos.y - areaRect.y)
        * smoothstep(-0.7, 0.7, areaRect.y + areaRect.w - pos.y);
    if (outerMask * areaMask <= 0.0) {
        fragColor = vec4(0.0);
        return;
    }

    float t = animParams.x;
    int mode = int(animParams.y + 0.5);
    float grooveWidth = animParams.z;
    float sliderH = animParams.w;

    float rowX = bandGeom.x;
    float rowY = bandGeom.y;
    float colW = bandGeom.z;
    float sliderW = bandGeom.w;
    vec3 accent = accentColor.rgb;
    float aa = accentColor.a;

    vec4 accum = vec4(0.0);

    if (pos.y >= rowY && pos.y <= rowY + sliderH && pos.x >= rowX && pos.x <= rowX + colW * 10.0) {
        int bIdx = clamp(int(floor((pos.x - rowX) / max(1.0, colW))), 0, 9);
        float bandX = rowX + float(bIdx) * colW;
        float bandMidX = bandX + colW * 0.5;
        float topY = getVal(tops0, tops1, tops2, bIdx);
        float bottomY = rowY + sliderH;
        float h = bottomY - topY;
        float gx = bandMidX - grooveWidth * 0.5;

        float groRadius = max(0.0, min(grooveWidth, h) * 0.5);
        float dBand = roundedBoxSdf(pos - vec2(bandMidX, topY + h * 0.5), vec2(grooveWidth, h) * 0.5, groRadius);
        float bandFillMask = smoothstep(0.65, -0.65, dBand) * step(abs(pos.x - bandMidX), sliderW * 0.5);

        if (mode == 6) {
            float ms = t * 1600.0;
            float prog = 10.0 * outSine(min(1.0, ms / 650.0));
            float fade = outQuad(clamp((ms - 800.0) / 800.0, 0.0, 1.0));
            float dist = prog - float(bIdx);
            if (dist > 0.4) {
                float thr = clamp((float(bIdx) + 0.4) / 10.0, 0.0, 1.0);
                float firedAt = asin(thr) * 2.0 / PI * 650.0;
                float elapsed = max(0.0, ms - firedAt);
                float track = outQuart(min(1.0, elapsed / 1000.0));
                float flash = 1.0 - outSine(min(1.0, elapsed / 1500.0));
                float vis = 1.0 - fade;
                if (vis > 0.0) {
                    if (h > 0.0 && flash > 0.0 && bandFillMask > 0.0) {
                        float u = clamp((pos.y - topY) / h, 0.0, 1.0);
                        vec4 cTop = vec4(min(vec3(1.0), accent * 1.3), flash * vis * 0.8);
                        vec4 cMid = vec4(accent, flash * vis * 0.55);
                        vec4 cBot = vec4(accent, 0.0);
                        vec4 g = u < 0.5 ? mix(cTop, cMid, u * 2.0) : mix(cMid, cBot, (u - 0.5) * 2.0);
                        accum = blendOver(accum, g.rgb, g.a * bandFillMask * aa);
                    }
                    if (h > 0.0 && track > 0.0 && track < 1.0 && bandFillMask > 0.0) {
                        float stripe = 70.0 * max(0.5, sliderW / 32.0);
                        float sy = topY + track * (h + stripe) - stripe;
                        if (pos.y >= sy && pos.y <= sy + stripe) {
                            float pulse = max(0.0, sin(track * PI)) * vis;
                            float u = (pos.y - sy) / stripe;
                            float gradA = u < 0.2 ? (u / 0.2) * pulse * 0.9 : u < 0.5 ? mix(pulse * 0.9, min(1.0, pulse), (u - 0.2) / 0.3) : u < 0.8 ? mix(min(1.0, pulse), pulse * 0.9, (u - 0.5) / 0.3) : (1.0 - (u - 0.8) / 0.2) * pulse * 0.9;
                            vec3 gradC = u < 0.2 || u > 0.8 ? accent : u < 0.5 ? mix(accent, vec3(1.0), (u - 0.2) / 0.3) : mix(vec3(1.0), accent, (u - 0.5) / 0.3);
                            accum = blendOver(accum, gradC, gradA * bandFillMask * aa);
                        }
                    }
                }
            }
        }
    }

    if (mode == 6) {
        float phase = t * 1600.0;
        float progress = 10.0 * outSine(min(1.0, phase / 650.0));
        float fade = outQuad(clamp((phase - 800.0) / 800.0, 0.0, 1.0));
        float vis = 1.0 - fade;
        if (progress > 0.0 && vis > 0.0) {
            for (int i = 0; i < 10; i++) {
                float cx = rowX + float(i) * colW + floor(colW * 0.5);
                if (abs(pos.x - cx) > 95.0 * uiScale) {
                    continue;
                }
                float thr = clamp((float(i) + 0.4) / 10.0, 0.0, 1.0);
                float distProg = progress - float(i);
                if (distProg <= 0.4) {
                    continue;
                }
                float firedAt = asin(thr) * 2.0 / PI * 650.0;
                float elapsed = max(0.0, phase - firedAt);
                float ring = 1.0 - outExpo(min(1.0, elapsed / 1500.0));
                if (ring <= 0.0) {
                    continue;
                }
                float rw = (29.0 + ring * 34.0) * uiScale;
                float rh = sliderH + (17.0 + ring * 51.0) * uiScale;
                float cy = rowY + sliderH * 0.5;
                float extras[3] = float[3](10.0, 5.0, 0.0);
                float strokes[3] = float[3](10.0, 6.0, 2.1);
                float strengths[3] = float[3](0.07, 0.13, 0.55);
                for (int rIdx = 0; rIdx < 3; rIdx++) {
                    float w = rw + 2.0 * extras[rIdx] * uiScale;
                    float h = rh + 2.0 * extras[rIdx] * uiScale;
                    float dRing = abs(roundedBoxSdf(pos - vec2(cx, cy), vec2(w, h) * 0.5, min(w, h) * 0.5));
                    float hw = strokes[rIdx] * uiScale * 0.5;
                    float m = smoothstep(hw + 0.7, hw - 0.7, dRing);
                    if (m > 0.0) {
                        vec3 rc = min(vec3(1.0), accent * (rIdx == 2 ? 1.18 : 1.05));
                        accum = blendAdd(accum, rc, ring * vis * strengths[rIdx] * m * aa);
                    }
                }
            }
            float seconds = phase / 1000.0;
            float dLayer0 = 1e6;
            float dLayer1 = 1e6;
            float dLayer2 = 1e6;
            float dLayer3 = 1e6;
            for (int i = 0; i < 9; i++) {
                if (float(i) > progress) {
                    break;
                }
                float x0 = rowX + float(i) * colW + floor(colW * 0.5);
                float x1 = rowX + float(i + 1) * colW + floor(colW * 0.5);
                if (pos.x < x0 - 35.0 * uiScale || pos.x > x1 + 35.0 * uiScale) {
                    continue;
                }
                float y0 = rowY + 8.0 * uiScale + (1.0 - (getVal(gains0, gains1, gains2, i) + 12.0) / 24.0) * (sliderH - 16.0 * uiScale);
                float y1 = rowY + 8.0 * uiScale + (1.0 - (getVal(gains0, gains1, gains2, i + 1) + 12.0) / 24.0) * (sliderH - 16.0 * uiScale);
                float frac = min(1.0, progress - float(i));
                for (int layer = 0; layer < 4; layer++) {
                    int steps = layer == 3 ? 6 : 8;
                    vec2 prev = vec2(x0, y0);
                    float minD = 1e6;
                    for (int j = 1; j <= steps; j++) {
                        float stepV = min(float(j) / float(steps), frac);
                        float env = sin(stepV * PI);
                        float nx = layer == 3 ? 1.0 : float(4 - layer) * 4.0;
                        float ny = layer == 3 ? 1.0 : float(4 - layer) * 5.0;
                        float sx = layer < 2 ? sin(seconds * 3.0 + float(i + j + layer)) * 9.0 * uiScale * env : 0.0;
                        float sy = layer < 2 ? cos(seconds * 2.5 + float(i - j - layer)) * 13.5 * uiScale * env : 0.0;
                        vec2 nxt = vec2(
                            x0 + (x1 - x0) * stepV + sx + sin(seconds * float(10 + layer) + float(i + j)) * cos(seconds * 8.0 - float(i) + float(j)) * nx * env * vis,
                            y0 + (y1 - y0) * stepV + sy + cos(seconds * float(9 - layer) + float(i - j)) * sin(seconds * 7.0 + float(i - j)) * ny * env * vis
                        );
                        minD = min(minD, segDist(pos, prev, nxt));
                        prev = nxt;
                        if (stepV >= frac) {
                            break;
                        }
                    }
                    if (layer == 0) dLayer0 = min(dLayer0, minD);
                    else if (layer == 1) dLayer1 = min(dLayer1, minD);
                    else if (layer == 2) dLayer2 = min(dLayer2, minD);
                    else dLayer3 = min(dLayer3, minD);
                }
            }
            if (dLayer0 < 16.0 * uiScale) {
                accum = blendAdd(accum, accent, 0.055 * vis * smoothstep(15.0 * uiScale + 0.7, 15.0 * uiScale - 0.7, dLayer0) * aa);
                accum = blendAdd(accum, accent, 0.09 * vis * smoothstep(10.0 * uiScale + 0.7, 10.0 * uiScale - 0.7, dLayer0) * aa);
            }
            if (dLayer1 < 6.5 * uiScale) {
                accum = blendAdd(accum, min(vec3(1.0), accent * 1.18), 0.22 * vis * smoothstep(5.5 * uiScale + 0.7, 5.5 * uiScale - 0.7, dLayer1) * aa);
            }
            if (dLayer2 < 3.5 * uiScale) {
                accum = blendAdd(accum, min(vec3(1.0), accent * 1.45), 0.5 * vis * smoothstep(2.6 * uiScale + 0.7, 2.6 * uiScale - 0.7, dLayer2) * aa);
            }
            if (dLayer3 < 2.0 * uiScale) {
                accum = blendAdd(accum, vec3(1.0), 0.92 * vis * smoothstep(1.05 * uiScale + 0.7, 1.05 * uiScale - 0.7, dLayer3) * aa);
            }
        }
    }

    fragColor = accum * (outerMask * areaMask * qt_Opacity);
}
