.pragma library

function outCubic(t) {
    return 1 - Math.pow(1 - t, 3);
}

function outQuart(t) {
    return 1 - Math.pow(1 - t, 4);
}

const EFFECT_DURATIONS = { "lightning": 1600 };
