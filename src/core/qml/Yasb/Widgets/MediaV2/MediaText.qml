import QtQuick

Canvas {
    id: mediaText

    property string text: ""
    property font font
    property color color: "white"
    property bool scrollable: false
    property bool elide: !scrollable
    property real speed: 40
    property int delay: 3000
    property int horizontalAlignment: Text.AlignLeft

    property real offset: 0
    property real textMix: 1
    property string previousText: ""
    property real previousOffset: 0

    readonly property real textWidth: metrics.advanceWidth
    readonly property real lineHeight: fontMetrics.height
    readonly property real distance: textWidth + lineHeight * 2.5
    readonly property bool overflowing: textWidth > width
    readonly property bool scrolling: scrollable && visible && overflowing && width > 0
    readonly property string shownText: !scrollable && elide ? metrics.elidedText : text

    function resetScroll() {
        marquee.stop()
        offset = 0
        if (scrolling)
            marquee.restart()
        requestPaint()
    }

    function fontString(): string {
        return `${font.italic ? "italic " : ""}${font.weight} ${font.pixelSize > 0 ? font.pixelSize + "px" : font.pointSize + "pt"} "${font.family}"`
    }

    implicitHeight: fontMetrics.height
    implicitWidth: textWidth

    onTextChanged: {
        previousText = metrics.lastText
        previousOffset = offset
        metrics.lastText = text
        if (scrollable && visible) {
            textMix = 0
            mix.restart()
        } else
            textMix = 1
        resetScroll()
    }
    onScrollingChanged: resetScroll()
    onWidthChanged: resetScroll()
    onOffsetChanged: requestPaint()
    onTextMixChanged: requestPaint()
    onColorChanged: requestPaint()
    onFontChanged: resetScroll()

    TextMetrics {
        id: metrics
        property string lastText: ""
        font: mediaText.font
        text: mediaText.text
        elide: Text.ElideRight
        elideWidth: Math.max(0, mediaText.width)
    }

    FontMetrics {
        id: fontMetrics
        font: mediaText.font
    }

    NumberAnimation {
        id: mix
        target: mediaText
        property: "textMix"
        from: 0
        to: 1
        duration: 300
        easing.type: Easing.OutCubic
    }

    SequentialAnimation {
        id: marquee
        loops: Animation.Infinite

        PauseAnimation {
            duration: Math.max(0, mediaText.delay)
        }

        NumberAnimation {
            target: mediaText
            property: "offset"
            from: 0
            to: mediaText.distance
            duration: Math.max(1, Math.round(mediaText.distance / Math.max(0.001, mediaText.speed) * 1000))
            easing.type: Easing.Linear
        }
    }

    onPaint: {
        const context = getContext("2d")
        context.reset()
        if (width <= 0 || height <= 0)
            return
        context.font = fontString()
        context.textBaseline = "middle"
        context.fillStyle = color
        const y = height / 2
        const draw = (value, shift, alpha, scroll) => {
            if (!value || alpha <= 0)
                return
            context.globalAlpha = alpha
            const width = context.measureText(value).width
            let x = -scroll
            if (!scrollable && horizontalAlignment === Text.AlignHCenter)
                x = (mediaText.width - width) / 2
            else if (!scrollable && horizontalAlignment === Text.AlignRight)
                x = mediaText.width - width
            context.fillText(value, x, y + shift)
            if (scrollable && width > mediaText.width)
                context.fillText(value, x + width + lineHeight * 2.5, y + shift)
        }
        draw(previousText, -4 * textMix, 1 - textMix, previousOffset)
        draw(shownText, 4 * (1 - textMix), textMix, offset)
        context.globalAlpha = 1
        if (scrollable && overflowing) {
            const edge = Math.min(12, width / 4) / width
            const mask = context.createLinearGradient(0, 0, width, 0)
            mask.addColorStop(0, Qt.rgba(0, 0, 0, 0))
            mask.addColorStop(edge, Qt.rgba(0, 0, 0, 1))
            mask.addColorStop(1 - edge, Qt.rgba(0, 0, 0, 1))
            mask.addColorStop(1, Qt.rgba(0, 0, 0, 0))
            context.globalCompositeOperation = "destination-in"
            context.fillStyle = mask
            context.fillRect(0, 0, width, height)
            context.globalCompositeOperation = "source-over"
        }
    }
}
