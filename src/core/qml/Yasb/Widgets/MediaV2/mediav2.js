.pragma library

const MAX_TIMELINE_DURATION = 7 * 24 * 60 * 60;

function s(value, scale) {
    return Math.round(value * scale);
}

function clamp(value, low, high) {
    return Math.max(low, Math.min(high, value));
}

function formatTime(seconds, known) {
    if (!known || seconds === null || seconds === undefined || !isFinite(seconds) || seconds > MAX_TIMELINE_DURATION)
        return "--:--";
    const total = Math.max(0, Math.floor(seconds));
    const minutes = Math.floor(total / 60);
    const rest = total % 60;
    return (minutes < 10 ? "0" : "") + minutes + ":" + (rest < 10 ? "0" : "") + rest;
}

function mediaTitle(available, title, playing, metadataReady) {
    if (!available)
        return qsTranslate("MediaV2", "Nothing playing");
    if (title)
        return title;
    if (playing)
        return qsTranslate("MediaV2", "Media playing");
    return metadataReady ? qsTranslate("MediaV2", "Unknown title") : qsTranslate("MediaV2", "Loading media\u2026");
}

function sessionLabels(sessions) {
    const bases = sessions.map(session => session.appName || session.appId || qsTranslate("MediaV2", "Media"));
    const totals = {};
    for (const base of bases)
        totals[base] = (totals[base] || 0) + 1;
    const ordinals = {};
    const labels = sessions.map((session, index) => {
        const base = bases[index];
        ordinals[base] = (ordinals[base] || 0) + 1;
        if (totals[base] === 1)
            return base;
        let hint = (session.title || session.subtitle || session.album || "").trim();
        if (hint) {
            const characters = hint.match(/[\uD800-\uDBFF][\uDC00-\uDFFF]|[\s\S]/g) || [];
            if (characters.length > 42)
                hint = characters.slice(0, 39).join("").replace(/\s+$/, "") + "\u2026";
            return base + " \u2014 " + hint;
        }
        return base + " " + ordinals[base];
    });
    const reserved = new Set(labels);
    const suffixes = {};
    return labels.map(label => {
        suffixes[label] = (suffixes[label] || 0) + 1;
        if (suffixes[label] <= 1)
            return label;
        while (reserved.has(label + " (" + suffixes[label] + ")"))
            suffixes[label]++;
        return label + " (" + suffixes[label] + ")";
    });
}

function detailLayout(order, heights, spacing, available) {
    const sizes = order.map(name => heights[name] || 0);
    const positions = [];
    let total = 0;
    order.forEach((name, index) => {
        if (index > 0)
            total += spacing;
        if (name === "timeline" || name === "controls")
            total += spacing;
        positions.push(total);
        total += sizes[index];
    });
    const top = Math.ceil((available - total) / 2);
    return { positions: positions.map(value => value + top), heights: sizes, total: total };
}

function createPlayhead() {
    return {
        identity: "",
        playing: false,
        rate: 1.0,
        anchor: null,
        anchorTime: 0,
        offset: 0,
        span: 1.0,
        last: null
    };
}

function playheadPosition(state, nowSec) {
    if (!state || state.anchor === null || state.anchor === undefined)
        return null;
    const now = nowSec !== undefined ? nowSec : Date.now() / 1000;
    const elapsed = Math.max(0, now - state.anchorTime);
    let value = state.anchor + (state.playing ? elapsed * 1000 * state.rate : 0);
    if (state.offset !== 0)
        value += state.offset * Math.max(0, 1 - elapsed / state.span);
    if (state.playing && state.last !== null && value < state.last)
        value = state.last;
    state.last = value;
    return value;
}

function samplePlayhead(state, positionMs, identityKey, playing, rate, nowSec) {
    const now = nowSec !== undefined ? nowSec : Date.now() / 1000;
    const r = Math.max(0, Number(rate) || 0);
    const predicted = playheadPosition(state, now);
    const snap = positionMs === null || positionMs === undefined
        || predicted === null
        || identityKey !== state.identity
        || !playing
        || !state.playing
        || r !== state.rate
        || Math.abs(positionMs - predicted) > 150;
    state.identity = identityKey;
    state.playing = !!playing;
    state.rate = r;
    if (positionMs === null || positionMs === undefined) {
        state.anchor = null;
        state.last = null;
        return;
    }
    state.anchor = Number(positionMs);
    state.anchorTime = now;
    if (snap || predicted === null) {
        state.offset = 0;
        state.last = null;
    } else {
        state.offset = predicted - state.anchor;
        state.span = Math.max(0.5, 2 * Math.abs(state.offset) / (1000 * Math.max(r, 0.05)));
    }
}

function lyricLineAt(starts, posMs) {
    if (!starts || starts.length === 0 || posMs === null || posMs === undefined)
        return -1;
    let low = 0;
    let high = starts.length;
    while (low < high) {
        const mid = (low + high) >> 1;
        if (starts[mid] <= posMs)
            low = mid + 1;
        else
            high = mid;
    }
    return low - 1;
}

function nextLyricBoundaryMs(starts, ends, idx, posMs) {
    if (!starts || starts.length === 0)
        return -1;
    if (idx < 0)
        return starts[0];
    if (idx < starts.length) {
        const endMs = ends && idx < ends.length ? ends[idx] : -1;
        const nextStart = idx + 1 < starts.length ? starts[idx + 1] : -1;
        if (endMs >= 0 && posMs < endMs && (nextStart < 0 || endMs <= nextStart))
            return endMs;
        return nextStart;
    }
    return -1;
}

function wordProgress(startMs, endMs, posMs) {
    if (posMs < startMs)
        return 0;
    if (endMs < 0 || endMs <= startMs)
        return 1;
    return Math.min(1, (posMs - startMs) / (endMs - startMs));
}

function lineSweepEnd(startMs, endMs, nextStartMs, maxMs) {
    const limit = startMs + maxMs;
    const naturalEnd = endMs >= 0 ? endMs : nextStartMs;
    return naturalEnd >= 0 ? Math.min(naturalEnd, limit) : limit;
}

function lyricRowAppearance(index, currentLine, browsing, options, hasTimed) {
    if (!hasTimed)
        return { visible: true, scale: 1.0, opacity: 1.0, state: "after" };
    const state = currentLine < 0 || index > currentLine ? "after" : index === currentLine ? "current" : "before";
    if (!browsing && currentLine >= 0) {
        const dist = index - currentLine;
        if ((options.linesBefore >= 0 && dist < 0 && -dist > options.linesBefore)
            || (options.linesAfter >= 0 && dist > 0 && dist > options.linesAfter)) {
            return { visible: false, scale: 0.8, opacity: 0.0, state: state };
        }
    }
    let scale = 0.8;
    let opacity = 0.5;
    if (currentLine >= 0) {
        const d = Math.abs(index - currentLine);
        if (d === 0) {
            scale = 1.0;
            opacity = 1.0;
        } else if (d === 1) {
            scale = 0.88;
            opacity = 0.6;
        } else {
            scale = 0.8;
            opacity = Math.max(0.2, 0.38 - 0.08 * (d - 2));
        }
    }
    const overrideScale = options[state + "Scale"];
    const overrideOpacity = options[state + "Opacity"];
    if (overrideScale !== null && overrideScale !== undefined)
        scale = Number(overrideScale);
    if (overrideOpacity !== null && overrideOpacity !== undefined)
        opacity = Number(overrideOpacity);
    else if (index !== currentLine && options.inactiveOpacity >= 0)
        opacity = Number(options.inactiveOpacity);
    return { visible: true, scale: scale, opacity: opacity, state: state };
}

function escapeHtml(text) {
    return String(text || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/\n/g, "<br>");
}

function reactiveLevels(source, count) {
    const n = count || 60;
    if (!source || source.length === 0) {
        const empty = [];
        for (let i = 0; i < n; i++)
            empty.push(0);
        return { levels: empty, bass: 0, kick: 0 };
    }
    const sample = i => i < source.length ? Number(source[i]) : 0;
    const sub = sample(0) * 0.50 + sample(1) * 0.35 + sample(2) * 0.15;
    const punch = sample(1) * 0.30 + sample(2) * 0.45 + sample(3) * 0.25;
    const raw = Math.max(sub, punch);
    const kick = raw > 0.10 ? Math.min(1.0, Math.pow((raw - 0.10) / 0.90, 1.8) * 1.4) : 0.0;
    const bass = Math.max(0.0, Math.min(1.0, sub * 0.6 + punch * 0.4));
    const levels = [];
    for (let i = 0; i < n; i++) {
        const pos = Math.pow(i / Math.max(1, n - 1), 1.15) * (source.length - 1);
        const low = Math.floor(pos);
        const hi = Math.min(low + 1, source.length - 1);
        const val = source[low] + (source[hi] - source[low]) * (pos - low);
        levels.push(Math.pow(Math.max(0.0, Math.min(1.0, val)), 1.08));
    }
    return { levels: levels, bass: bass, kick: kick };
}

function rhythmTargets(bass, kick, strength, size) {
    const st = Math.max(0.0, strength === undefined ? 1.0 : Number(strength));
    const b = Math.max(0.0, Math.min(1.0, Number(bass) || 0));
    const k = Math.max(0.0, Math.min(1.0, Number(kick) || 0));
    const sz = Math.max(0.0, size === undefined ? 224.0 : Number(size));
    const scale = 1.0 + st * (b * 0.025 + k * 0.045);
    const bounce = -st * k * sz * 0.012;
    let tilt = 0.0;
    if (b > 0.12 || k > 0.08)
        tilt = Math.max(-1.2, Math.min(1.2, st * ((b - 0.28) * 0.75 + k * 0.42)));
    return { scale: scale, bounce: bounce, tilt: tilt };
}

function discEffectLimits(size, discScale) {
    const sz = Number(size) || 0;
    const available = Math.max(0.0, (sz - 1) / 2);
    const logicalScale = Math.max(0.01, sz / 224.0);
    const barHeight = 10.0 * logicalScale;
    let bounce = 2.0 * logicalScale;
    const baseRadius = available * 0.86 * Math.max(1.0, Number(discScale) || 1.0);
    const penWidth = Math.max(2.0 * logicalScale, 2 * Math.PI * baseRadius * 1.05 / 60 * 0.65);
    bounce = Math.min(bounce, Math.max(0.0, available - 0.75 * logicalScale - barHeight - penWidth / 2));
    const safeRadius = Math.max(0.0, available - 0.75 * logicalScale - barHeight - penWidth / 2 - bounce);
    const maxRhythmScale = baseRadius ? Math.max(1.0, safeRadius / baseRadius) : 1.0;
    return {
        available: available,
        maxBarHeight: barHeight,
        maxBounce: bounce,
        maxPenWidth: penWidth,
        maxRhythmScale: maxRhythmScale
    };
}

function meterLevels(stereoLevels, mono, swap, balance, previous) {
    let left = 0.0;
    let right = 0.0;
    if (stereoLevels && stereoLevels.length >= 2) {
        const half = Math.floor(stereoLevels.length / 2);
        let sumL = 0.0;
        for (let i = 0; i < half; i++)
            sumL += Number(stereoLevels[i]) || 0;
        let sumR = 0.0;
        for (let i = half; i < stereoLevels.length; i++)
            sumR += Number(stereoLevels[i]) || 0;
        left = half > 0 ? Math.min(1.0, Math.sqrt(sumL / half) * 1.6) : 0.0;
        right = (stereoLevels.length - half) > 0 ? Math.min(1.0, Math.sqrt(sumR / (stereoLevels.length - half)) * 1.6) : 0.0;
    }
    if (mono) {
        left = right = (left + right) / 2;
    } else {
        if (swap) {
            const tmp = left;
            left = right;
            right = tmp;
        }
        const bal = Number(balance) || 0;
        left *= 1.0 - Math.max(0.0, bal);
        right *= 1.0 + Math.min(0.0, bal);
    }
    const prev = previous || [0, 0];
    return [
        left >= prev[0] ? left : prev[0] * 0.86 + left * 0.14,
        right >= prev[1] ? right : prev[1] * 0.86 + right * 0.14
    ];
}
