#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 c0;
    vec4 c1;
    vec4 c2;
    vec4 geom;
    float rotationRad;
    float charge;
};

const float PI = 3.14159265359;

float roundedBoxSdf(vec2 p, vec2 b, float r) {
    vec2 q = abs(p) - b + vec2(r);
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

float chargeArcPos(vec2 p, vec2 halfInner, float r, float hx, float hy, float arcLen, float perimeter) {
    float l1 = hy;
    float l2 = l1 + arcLen;
    float l3 = l2 + hx;
    float l4 = l3 + arcLen;
    float l5 = l4 + hy;
    float l6 = l5 + arcLen;
    float l7 = l6 + hx;
    if (p.x <= -halfInner.x && abs(p.y) <= halfInner.y) {
        return clamp(halfInner.y - p.y, 0.0, l1);
    }
    if (p.x < -halfInner.x && p.y < -halfInner.y) {
        vec2 d = vec2(-halfInner.y - p.y, -halfInner.x - p.x);
        float a = atan(d.x, max(1e-5, d.y));
        return l1 + clamp(a / (0.5 * PI), 0.0, 1.0) * arcLen;
    }
    if (abs(p.x) <= halfInner.x && p.y < 0.0) {
        return l2 + clamp(p.x + halfInner.x, 0.0, hx);
    }
    if (p.x > halfInner.x && p.y < -halfInner.y) {
        vec2 d = vec2(p.x - halfInner.x, -halfInner.y - p.y);
        float a = atan(d.x, max(1e-5, d.y));
        return l3 + clamp(a / (0.5 * PI), 0.0, 1.0) * arcLen;
    }
    if (p.x >= halfInner.x && abs(p.y) <= halfInner.y) {
        return l4 + clamp(p.y + halfInner.y, 0.0, hy);
    }
    if (p.x > halfInner.x && p.y > halfInner.y) {
        vec2 d = vec2(p.y - halfInner.y, p.x - halfInner.x);
        float a = atan(d.x, max(1e-5, d.y));
        return l5 + clamp(a / (0.5 * PI), 0.0, 1.0) * arcLen;
    }
    if (abs(p.x) <= halfInner.x && p.y >= 0.0) {
        return l6 + clamp(halfInner.x - p.x, 0.0, hx);
    }
    vec2 d = vec2(-halfInner.x - p.x, p.y - halfInner.y);
    float a = atan(d.x, max(1e-5, d.y));
    return min(perimeter, l7 + clamp(a / (0.5 * PI), 0.0, 1.0) * arcLen);
}

vec4 conicalSample(vec2 p) {
    float raw = atan(-p.y, p.x) - rotationRad;
    float t = fract(raw / (2.0 * PI));
    if (t < 0.33) {
        return mix(c0, c1, t / 0.33);
    }
    if (t < 0.66) {
        return mix(c1, c2, (t - 0.33) / 0.33);
    }
    return mix(c2, c0, (t - 0.66) / 0.34);
}

void main() {
    vec2 size = geom.xy;
    float radius = geom.z;
    float w = geom.w;
    vec2 halfSize = size * 0.5;
    vec2 p = qt_TexCoord0 * size - halfSize;

    float outerR = clamp(radius, 0.0, min(halfSize.x, halfSize.y));
    float innerR = clamp(radius - w, 0.0, max(0.0, min(halfSize.x, halfSize.y) - w));
    float dOuter = roundedBoxSdf(p, halfSize, outerR);
    float dInner = roundedBoxSdf(p, max(vec2(0.0), halfSize - vec2(w)), innerR);
    float ringAlpha = smoothstep(0.75, -0.75, dOuter) * smoothstep(-0.75, 0.75, dInner);

    float sweepAlpha = 1.0;
    if (charge < 0.9999) {
        if (charge <= 0.0) {
            sweepAlpha = 0.0;
        } else {
            float midR = clamp(radius - w * 0.5, 0.0, max(0.0, min(halfSize.x, halfSize.y) - w * 0.5));
            vec2 halfInner = max(vec2(0.0), halfSize - vec2(w * 0.5 + midR));
            float hx = 2.0 * halfInner.x;
            float hy = 2.0 * halfInner.y;
            float arcLen = 0.5 * PI * midR;
            float perimeter = max(1.0, 2.0 * (hx + hy) + 4.0 * arcLen);
            float posAlong = chargeArcPos(p, halfInner, midR, hx, hy, arcLen, perimeter);
            float head = charge * perimeter;
            sweepAlpha = smoothstep(-0.75, 0.75, head - posAlong);
        }
    }

    vec4 col = conicalSample(p);
    float a = col.a * ringAlpha * sweepAlpha * qt_Opacity;
    fragColor = vec4(col.rgb * a, a);
}
