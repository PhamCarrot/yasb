import QtQuick
import "visualizer.js" as Visualizer

Canvas {
    id: marquee

    property string text: ""
    property font font
    property color color: "white"
    property color background: "transparent"
    property bool scrolling: false
    property int speed: 30
    property int delay: 1500
    property string style: "left"
    property string separator: "   "
    property int fadeWidth: 12
    property real textWidth: 0

    readonly property bool bounce: style === "bounce" || style === "bounce-ease"
    readonly property bool scrollingNeeded: scrolling && textWidth > width + 0.5
    readonly property string displayText: scrollingNeeded && !bounce ? text + separator : text
    readonly property int baseInterval: Math.max(4, Math.min(1000, Math.round(1000 / Math.max(1, speed || 1))))
    readonly property real displayWidth: Math.max(1, Math.round(displayMetrics.advanceWidth || 0))
    property int offset: 0
    property int bounceDirection: -1
    property bool holding: false

    function ease(value: real, maximum: real): real {
        const x = maximum ? Math.abs(2 * (value / maximum) - 1) : 0;
        return (1 + Math.tanh(-20 * (x - 0.8))) * (1 - 0.5) / 2 + 0.5;
    }

    function beginHold() {
        if (delay <= 0)
            return;
        holding = true;
        hold.restart();
    }

    function restart() {
        hold.stop();
        holding = false;
        bounceDirection = -1;
        offset = 0;
        tick.interval = baseInterval;
        if (scrollingNeeded && visible)
            beginHold();
        requestPaint();
    }

    function advance() {
        if (!scrollingNeeded) {
            offset = 0;
            requestPaint();
            return;
        }
        if (style === "left")
            offset = (offset + 1) % Math.round(displayWidth);
        else if (style === "right") {
            offset -= 1;
            if (offset <= -Math.round(displayWidth))
                offset = 0;
        } else {
            const maximum = Math.round(displayWidth - width);
            if (style === "bounce-ease")
                tick.interval = Math.floor(baseInterval / ease(offset, maximum));
            offset += bounceDirection;
            if (offset >= maximum) {
                offset = maximum;
                bounceDirection = -1;
            } else if (offset <= 0) {
                offset = 0;
                bounceDirection = 1;
            }
        }
        if (!holding && offset === 0)
            beginHold();
        requestPaint();
    }

    onTextChanged: restart()
    onScrollingNeededChanged: restart()
    onVisibleChanged: restart()
    onWidthChanged: requestPaint()
    onColorChanged: requestPaint()
    onBackgroundChanged: requestPaint()
    onFontChanged: requestPaint()

    TextMetrics {
        id: displayMetrics
        font: marquee.font
        text: marquee.displayText
    }

    Timer {
        id: tick
        interval: marquee.baseInterval
        repeat: true
        running: marquee.visible && marquee.scrollingNeeded && !marquee.holding
        onTriggered: marquee.advance()
    }

    Timer {
        id: hold
        interval: Math.max(1, marquee.delay)
        onTriggered: marquee.holding = false
    }

    onPaint: {
        const context = getContext("2d");
        context.reset();
        context.fillStyle = background;
        context.fillRect(0, 0, width, height);
        if (!visible || width <= 0 || height <= 0 || text === "")
            return;
        context.font = `${font.italic ? "italic " : ""}${font.weight} ${font.pixelSize > 0 ? font.pixelSize + "px" : font.pointSize + "pt"} ${Visualizer.canvasFontFamily(font.family)}`;
        context.fillStyle = color;
        context.textBaseline = "middle";
        const y = height / 2;
        if (!scrollingNeeded)
            context.fillText(text, 0, y);
        else if (bounce)
            context.fillText(displayText, -offset, y);
        else
            for (const x of [-offset - displayWidth, -offset, -offset + displayWidth])
                context.fillText(displayText, x, y);
        if (scrollingNeeded && fadeWidth > 0) {
            const ratio = Math.min(0.45, fadeWidth / Math.max(1, width));
            const mask = context.createLinearGradient(0, 0, width, 0);
            mask.addColorStop(0, Qt.rgba(0, 0, 0, 0));
            mask.addColorStop(ratio, Qt.rgba(0, 0, 0, 1));
            mask.addColorStop(1 - ratio, Qt.rgba(0, 0, 0, 1));
            mask.addColorStop(1, Qt.rgba(0, 0, 0, 0));
            context.globalCompositeOperation = "destination-in";
            context.fillStyle = mask;
            context.fillRect(0, 0, width, height);
            context.globalCompositeOperation = "source-over";
        }
    }
}
