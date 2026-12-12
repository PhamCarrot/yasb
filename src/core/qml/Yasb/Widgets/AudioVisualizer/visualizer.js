.pragma library

const TOKEN = /(\{[^{}]*\}|[^{]+)/g;
const CODE_POINT = /[\uD800-\uDBFF][\uDC00-\uDFFF]|[\s\S]/g;
const ELLIPSIS = "...";
let cachedFamilies = null;

function fontFamilySet() {
    if (cachedFamilies === null)
        cachedFamilies = new Set(Qt.fontFamilies());
    return cachedFamilies;
}

function canvasFontFamily(family) {
    const families = fontFamilySet();
    if (family && families.has(family))
        return `"${family}"`;
    if (families.has("Segoe UI"))
        return '"Segoe UI"';
    const first = families.values().next().value;
    return first ? `"${first}"` : "sans-serif";
}

function own(values, name) {
    return Object.prototype.hasOwnProperty.call(values, name);
}

function clean(template, values) {
    const tokens = [];
    for (const text of template.match(TOKEN) || []) {
        if (text === "{s}")
            tokens.push({ type: "separator", text: text });
        else if (text.startsWith("{") && text.endsWith("}")) {
            const name = text.slice(1, -1);
            tokens.push({ type: "placeholder", text: text, value: own(values, name) ? values[name] : "" });
        } else
            tokens.push({ type: "literal", text: text });
    }
    const kept = tokens.filter(token => token.type !== "placeholder" || token.value);
    const placeholders = kept.map((token, index) => token.type === "placeholder" ? index : -1).filter(index => index >= 0);
    return kept.filter((token, index) => token.type !== "separator" || (placeholders.some(position => position < index) && placeholders.some(position => position > index))).map(token => token.text).join("");
}

function substitute(text, values) {
    let result = "";
    for (let index = 0; index < text.length; index++) {
        const character = text[index];
        if (character === "{") {
            if (text[index + 1] === "{") {
                result += "{";
                index++;
                continue;
            }
            const end = text.indexOf("}", index);
            const name = end < 0 ? "" : text.slice(index + 1, end);
            if (end < 0 || !own(values, name))
                throw new Error("invalid label format");
            result += values[name];
            index = end;
        } else if (character === "}") {
            if (text[index + 1] !== "}")
                throw new Error("invalid label format");
            result += "}";
            index++;
        } else
            result += character;
    }
    return result;
}

function validate(template) {
    let index = 0;
    while (index < template.length) {
        const character = template[index];
        if (character === "}") {
            if (template[index + 1] !== "}")
                throw new Error("invalid label format");
            index += 2;
        } else if (character === "{") {
            if (template[index + 1] === "{") {
                index += 2;
                continue;
            }
            let depth = 1;
            let end = index + 1;
            while (end < template.length && depth > 0) {
                if (template[end] === "{")
                    depth++;
                else if (template[end] === "}")
                    depth--;
                end++;
            }
            if (depth > 0 || /[{}]/.test(template.slice(index + 1, end - 1).split(/[:!]/)[0]))
                throw new Error("invalid label format");
            index = end;
        } else
            index++;
    }
}

function formatLabel(rawTitle, rawArtist, template, separator, maxLength, scrolling) {
    const title = (rawTitle || "").trim();
    const artist = (rawArtist || "").trim();
    if (!title && !artist)
        return "";
    const values = { title: title, artist: artist, s: separator };
    let text;
    try {
        validate(template);
        text = substitute(clean(template, values), values).trim();
    } catch (error) {
        text = title;
    }
    const characters = text.match(CODE_POINT) || [];
    if (scrolling || maxLength <= 0 || characters.length <= maxLength)
        return text;
    if (maxLength <= ELLIPSIS.length)
        return characters.slice(0, maxLength).join("");
    return characters.slice(0, maxLength - ELLIPSIS.length).join("").replace(/\s+$/, "") + ELLIPSIS;
}

function splitTopLevel(text) {
    const parts = [];
    let depth = 0;
    let start = 0;
    for (let index = 0; index < text.length; index++) {
        if (text[index] === "(")
            depth++;
        else if (text[index] === ")")
            depth--;
        else if (text[index] === "," && depth === 0) {
            parts.push(text.slice(start, index).trim());
            start = index + 1;
        }
    }
    parts.push(text.slice(start).trim());
    return parts.filter(part => part.length > 0);
}

function hex(value) {
    const clamped = Math.max(0, Math.min(255, Math.round(value)));
    return (clamped < 16 ? "0" : "") + clamped.toString(16);
}

function qtColor(css) {
    const value = css.trim();
    const rgb = value.match(/^rgba?\(\s*([^)]*)\)$/i);
    if (rgb) {
        const channels = rgb[1].split(/[\s,\/]+/).filter(part => part.length > 0);
        const component = (part, scale) => part.endsWith("%") ? parseFloat(part) / 100 * scale : parseFloat(part);
        const alpha = channels.length > 3 ? component(channels[3], 1) : 1;
        return "#" + hex(alpha * 255) + hex(component(channels[0], 255)) + hex(component(channels[1], 255)) + hex(component(channels[2], 255));
    }
    if (/^#[0-9a-f]{8}$/i.test(value))
        return "#" + value.slice(7, 9) + value.slice(1, 7);
    if (/^#[0-9a-f]{4}$/i.test(value))
        return "#" + value[4] + value[4] + value[1] + value[1] + value[2] + value[2] + value[3] + value[3];
    return value;
}

const SIDES = { top: 0, right: 90, bottom: 180, left: 270 };

function direction(text) {
    const words = text.trim().toLowerCase().split(/\s+/);
    if (words[0] === "to") {
        const sides = words.slice(1).map(word => SIDES[word]);
        if (sides.length === 0 || sides.some(side => side === undefined))
            return null;
        if (sides.length === 1)
            return sides[0];
        const vertical = sides.find(side => side === 0 || side === 180);
        const horizontal = sides.find(side => side === 90 || side === 270);
        if (vertical === undefined || horizontal === undefined)
            return null;
        return vertical === 0 ? (horizontal === 90 ? 45 : 315) : (horizontal === 90 ? 135 : 225);
    }
    const angle = text.trim().toLowerCase().match(/^(-?[\d.]+)(deg|turn|rad|grad)$/);
    if (!angle)
        return null;
    const amount = parseFloat(angle[1]);
    const degrees = angle[2] === "turn" ? amount * 360 : angle[2] === "rad" ? amount * 180 / Math.PI : angle[2] === "grad" ? amount * 0.9 : amount;
    return ((degrees % 360) + 360) % 360;
}

function spread(stops) {
    if (stops.length === 0)
        return [];
    if (stops[0].position === null)
        stops[0].position = 0;
    if (stops[stops.length - 1].position === null)
        stops[stops.length - 1].position = 1;
    for (let index = 1; index < stops.length; index++) {
        if (stops[index].position !== null) {
            stops[index].position = Math.max(stops[index].position, stops[index - 1].position);
            continue;
        }
        let next = index;
        while (stops[next].position === null)
            next++;
        const from = stops[index - 1].position;
        const to = Math.max(from, stops[next].position);
        for (let gap = index; gap < next; gap++)
            stops[gap].position = from + (to - from) * (gap - index + 1) / (next - index + 1);
    }
    return stops.map(stop => ({ position: Math.max(0, Math.min(1, stop.position)), color: stop.color }));
}

function parseFill(fill) {
    const text = (fill || "").trim();
    if (!text)
        return null;
    const css = text.match(/^linear-gradient\((.*)\)$/i);
    if (css) {
        const parts = splitTopLevel(css[1]);
        let angle = parts.length > 0 ? direction(parts[0]) : null;
        if (angle === null)
            angle = 180;
        else
            parts.shift();
        const stops = parts.map(part => {
            const match = part.match(/^(.*?)(?:\s+(-?[\d.]+)%)?$/);
            return { color: qtColor(match[1]), position: match[2] === undefined ? null : parseFloat(match[2]) / 100 };
        });
        if (stops.length === 1)
            stops.push({ color: stops[0].color, position: null });
        return stops.length > 0 ? { angle: angle, stops: spread(stops) } : null;
    }
    const qt = text.match(/^qlineargradient\((.*)\)$/i);
    if (qt) {
        const fields = {};
        const stops = [];
        for (const part of splitTopLevel(qt[1])) {
            const pair = part.match(/^(\w+)\s*:\s*(.*)$/);
            if (!pair)
                continue;
            if (pair[1].toLowerCase() === "stop") {
                const stop = pair[2].match(/^(-?[\d.]+)\s+(.*)$/);
                if (stop)
                    stops.push({ position: parseFloat(stop[1]), color: qtColor(stop[2]) });
            } else
                fields[pair[1].toLowerCase()] = parseFloat(pair[2]);
        }
        const dx = (fields.x2 ?? 0) - (fields.x1 ?? 0);
        const dy = (fields.y2 ?? 0) - (fields.y1 ?? 0);
        const angle = ((Math.atan2(dx, -dy) * 180 / Math.PI) % 360 + 360) % 360;
        return stops.length > 0 ? { angle: angle, stops: spread(stops) } : null;
    }
    const color = qtColor(text);
    return { angle: 0, stops: [{ position: 0, color: color }, { position: 1, color: color }] };
}
