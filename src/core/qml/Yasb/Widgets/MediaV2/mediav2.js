.pragma library

const MAX_TIMELINE_DURATION = 7 * 24 * 60 * 60;

function pyRound(value) {
    const floor = Math.floor(value);
    const rest = value - floor;
    if (rest > 0.5)
        return floor + 1;
    if (rest < 0.5)
        return floor;
    return floor % 2 === 0 ? floor : floor + 1;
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
        return "Nothing playing";
    if (title)
        return title;
    if (playing)
        return "Media playing";
    return metadataReady ? "Unknown title" : "Loading media\u2026";
}

function sessionLabels(sessions) {
    const bases = sessions.map(session => session.appName || session.appId || "Media");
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
