#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;

layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 accentColor;
    vec4 geom;
    vec4 motionVec;
    vec4 caps;
    vec4 b0;
    vec4 b1;
    vec4 b2;
    vec4 b3;
    vec4 b4;
    vec4 b5;
    vec4 b6;
    vec4 b7;
    vec4 b8;
    vec4 b9;
    vec4 b10;
    vec4 b11;
    vec4 b12;
    vec4 b13;
    vec4 b14;
};

const float PI = 3.14159265359;

float getBar(int idx) {
    int slot = idx / 4;
    int comp = idx - slot * 4;
    vec4 v = vec4(0.0);
    if (slot == 0) v = b0;
    else if (slot == 1) v = b1;
    else if (slot == 2) v = b2;
    else if (slot == 3) v = b3;
    else if (slot == 4) v = b4;
    else if (slot == 5) v = b5;
    else if (slot == 6) v = b6;
    else if (slot == 7) v = b7;
    else if (slot == 8) v = b8;
    else if (slot == 9) v = b9;
    else if (slot == 10) v = b10;
    else if (slot == 11) v = b11;
    else if (slot == 12) v = b12;
    else if (slot == 13) v = b13;
    else v = b14;
    if (comp == 0) return v.x;
    if (comp == 1) return v.y;
    if (comp == 2) return v.z;
    return v.w;
}

vec4 blendOver(vec4 base, vec3 rgb, float alpha) {
    float a = clamp(alpha, 0.0, 1.0);
    vec4 src = vec4(rgb * a, a);
    return src + base * (1.0 - src.a);
}

void main() {
    vec2 size = geom.xy;
    float available = geom.z;
    float discRatio = geom.w;
    if (available <= 0.0 || size.x <= 0.0 || size.y <= 0.0) {
        fragColor = vec4(0.0);
        return;
    }

    vec2 rawPos = qt_TexCoord0 * size - vec2(size.x * 0.5, size.y * 0.5 + motionVec.x);
    float tilt = -motionVec.y;
    float cs = cos(tilt);
    float sn = sin(tilt);
    vec2 p = vec2(rawPos.x * cs - rawPos.y * sn, rawPos.x * sn + rawPos.y * cs);
    float dist = length(p);

    float logical = max(0.01, min(size.x, size.y) / 224.0);
    float radius = available * 0.86 * discRatio;
    float margin = available * 0.14;
    float strength = max(0.0, motionVec.z);
    float kick = motionVec.w;

    vec4 accum = vec4(0.0);

    if (caps.z > 0.5 && strength > 0.0) {
        float outerScales[3] = float[3](1.42, 1.22, 1.08);
        float baseAlphas[3] = float[3](0.055, 0.09, 0.14);
        float kickAlphas[3] = float[3](0.05, 0.085, 0.12);
        for (int i = 0; i < 3; i++) {
            float outer = min(radius + margin * outerScales[i], available - 0.75 * logical - abs(motionVec.x));
            if (outer > 0.0 && dist <= outer) {
                float ringA = min(1.0, strength * (baseAlphas[i] + kick * kickAlphas[i])) * accentColor.a;
                float edge = clamp((radius - 5.0) / outer, 0.0, 0.98);
                float u = dist / outer;
                float low = max(0.0, edge - 0.08);
                float high = min(1.0, edge + 0.09);
                float wRing = 0.0;
                if (u >= low && u <= edge && edge > low) {
                    wRing = (u - low) / (edge - low);
                } else if (u > edge && u <= high && high > edge) {
                    wRing = 1.0 - (u - edge) / (high - edge);
                }
                accum = blendOver(accum, accentColor.rgb, ringA * wRing);
            }
        }
    }

    if (caps.w > 0.5) {
        float minimum = 2.0 * logical;
        float pen = min(caps.x, max(minimum, 2.0 * PI * radius / 60.0 * 0.65));
        float stepAng = PI / 30.0;
        float theta = mod(atan(p.x, -p.y), 2.0 * PI);
        int centerIdx = int(mod(floor(theta / stepAng + 0.5), 60.0));
        for (int dk = -1; dk <= 1; dk++) {
            int k = (centerIdx + dk + 60) % 60;
            float level = getBar(k);
            float barLen = min(caps.y, max(minimum, level * margin * 1.4));
            float ang = float(k) * stepAng;
            vec2 dir = vec2(sin(ang), -cos(ang));
            vec2 tanv = vec2(cos(ang), sin(ang));
            float along = dot(p, dir);
            float across = dot(p, tanv);
            float clAlong = clamp(along, radius, radius + barLen);
            float dBar = length(vec2(along - clAlong, across)) - pen * 0.5;
            float cov = smoothstep(0.7, -0.7, dBar);
            if (cov > 0.0) {
                float factor = floor(100.0 + ((float(k) / 60.0) * 0.4 + level * 0.6) * 45.0 + 0.5) / 100.0;
                vec3 lit = min(vec3(1.0), accentColor.rgb * factor);
                float aBar = clamp(0.4 + level * 0.6, 0.0, 1.0) * cov;
                accum = blendOver(accum, lit, aBar);
            }
        }
    }

    fragColor = accum * qt_Opacity;
}
