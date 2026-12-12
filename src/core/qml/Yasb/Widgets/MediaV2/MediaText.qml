import QtQuick
import QtQuick.Effects

Item {
    id: mediaText

    property string text: ""
    property font font
    required property color color
    property bool scrollable: false
    property bool elide: !scrollable
    property real speed: 40
    property int delay: 3000
    property int horizontalAlignment: Text.AlignLeft
    property bool live: true
    property string scrollStyle: "left"
    property real separator: lineHeight * 2.5

    property real scrollX: 0
    property real textMix: 1
    property string previousText: ""
    property real previousX: 0
    property string lastText: ""

    readonly property real textWidth: advanceMetrics.advanceWidth
    readonly property real lineHeight: fontMetrics.height
    readonly property real distance: textWidth + separator
    readonly property real bounceSpan: Math.max(0, textWidth - width)
    readonly property bool overflowing: textWidth > width
    readonly property bool scrolling: scrollable && live && visible && overflowing && width > 0
    readonly property bool bounceMode: scrollStyle === "bounce" || scrollStyle === "bounce-ease"

    function resetScroll() {
        loopAnim.stop()
        bounceAnim.stop()
        scrollX = 0
        if (!scrolling)
            return
        if (bounceMode)
            bounceAnim.restart()
        else
            loopAnim.restart()
    }

    implicitHeight: fontMetrics.height
    implicitWidth: textWidth

    onTextChanged: {
        previousText = lastText
        previousX = scrollX
        lastText = text
        if (scrollable && live && visible) {
            textMix = 0
            mix.restart()
        } else {
            textMix = 1
        }
        resetScroll()
    }
    onScrollingChanged: resetScroll()
    onWidthChanged: resetScroll()
    onScrollStyleChanged: resetScroll()
    onFontChanged: resetScroll()

    TextMetrics {
        id: advanceMetrics
        font: mediaText.font
        text: mediaText.text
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
        id: loopAnim
        loops: Animation.Infinite

        PauseAnimation {
            duration: Math.max(0, mediaText.delay)
        }

        NumberAnimation {
            target: mediaText
            property: "scrollX"
            from: 0
            to: mediaText.scrollStyle === "right" ? mediaText.distance : -mediaText.distance
            duration: Math.max(1, Math.round(mediaText.distance / Math.max(0.001, mediaText.speed) * 1000))
            easing.type: Easing.Linear
        }
    }

    SequentialAnimation {
        id: bounceAnim
        loops: Animation.Infinite

        PauseAnimation {
            duration: Math.max(0, mediaText.delay)
        }

        NumberAnimation {
            target: mediaText
            property: "scrollX"
            from: 0
            to: -mediaText.bounceSpan
            duration: Math.max(1, Math.round(mediaText.bounceSpan / Math.max(0.001, mediaText.speed) * 1000))
            easing.type: mediaText.scrollStyle === "bounce-ease" ? Easing.InOutSine : Easing.Linear
        }

        PauseAnimation {
            duration: Math.max(0, mediaText.delay)
        }

        NumberAnimation {
            target: mediaText
            property: "scrollX"
            from: -mediaText.bounceSpan
            to: 0
            duration: Math.max(1, Math.round(mediaText.bounceSpan / Math.max(0.001, mediaText.speed) * 1000))
            easing.type: mediaText.scrollStyle === "bounce-ease" ? Easing.InOutSine : Easing.Linear
        }
    }

    Item {
        id: viewport
        anchors.fill: parent
        clip: true
        layer.enabled: mediaText.scrolling
        layer.effect: MultiEffect {
            maskEnabled: true
            maskSource: fadeMask
            maskThresholdMin: 0.5
            maskSpreadAtMin: 1.0
        }

        Text {
            visible: mediaText.textMix < 1 && mediaText.previousText !== ""
            x: mediaText.previousX
            y: -4 * mediaText.textMix
            width: mediaText.scrolling ? mediaText.textWidth : parent.width
            height: parent.height
            verticalAlignment: Text.AlignVCenter
            horizontalAlignment: mediaText.scrolling ? Text.AlignLeft : mediaText.horizontalAlignment
            elide: !mediaText.scrollable && mediaText.elide ? Text.ElideRight : Text.ElideNone
            text: mediaText.previousText
            textFormat: Text.PlainText
            font: mediaText.font
            color: mediaText.color
            opacity: 1 - mediaText.textMix
        }

        Item {
            width: parent.width
            height: parent.height
            y: 4 * (1 - mediaText.textMix)
            opacity: mediaText.textMix

            Text {
                visible: !mediaText.scrolling
                anchors.fill: parent
                verticalAlignment: Text.AlignVCenter
                horizontalAlignment: mediaText.horizontalAlignment
                elide: !mediaText.scrollable && mediaText.elide ? Text.ElideRight : Text.ElideNone
                text: mediaText.text
                textFormat: Text.PlainText
                font: mediaText.font
                color: mediaText.color
            }

            Item {
                visible: mediaText.scrolling
                x: mediaText.scrollX
                width: mediaText.textWidth
                height: parent.height

                Text {
                    x: 0
                    height: parent.height
                    verticalAlignment: Text.AlignVCenter
                    text: mediaText.text
                    textFormat: Text.PlainText
                    font: mediaText.font
                    color: mediaText.color
                }

                Text {
                    visible: !mediaText.bounceMode
                    x: mediaText.scrollStyle === "right" ? -mediaText.distance : mediaText.distance
                    height: parent.height
                    verticalAlignment: Text.AlignVCenter
                    text: mediaText.text
                    textFormat: Text.PlainText
                    font: mediaText.font
                    color: mediaText.color
                }
            }
        }
    }

    Rectangle {
        id: fadeMask
        anchors.fill: viewport
        visible: false
        layer.enabled: mediaText.scrolling
        readonly property real edge: mediaText.width > 0 ? Math.min(12, mediaText.width / 4) / mediaText.width : 0
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: "transparent" }
            GradientStop { position: fadeMask.edge; color: "white" }
            GradientStop { position: 1 - fadeMask.edge; color: "white" }
            GradientStop { position: 1; color: "transparent" }
        }
    }
}
