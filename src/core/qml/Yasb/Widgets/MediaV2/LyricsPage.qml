import QtQuick
import QtQuick.Controls
import QtQuick.Effects
import Yasb
import "mediav2.js" as MediaV2Logic

Item {
    id: page

    required property QtObject options
    required property QtObject colors
    required property NowPlaying player
    property real uiScale: 1
    property string fontFamily: ""
    property string iconFontFamily: ""
    property bool live: true
    property bool shown: true
    property bool active: false
    readonly property alias retryVisible: lyrics.retryVisible
    readonly property alias retryEnabled: lyrics.retryEnabled
    readonly property alias retryText: lyrics.retryText
    readonly property alias model: lyrics
    readonly property int verticalMargin: MediaV2Logic.s(options.marginVertical, uiScale)
    readonly property int edgeFadePx: Math.max(0, MediaV2Logic.s(options.edgeFade, uiScale))

    signal seekRequested(real seconds, var identity)

    function cancelInteraction() {
        lyricsView.cancelInteraction()
    }

    MediaLyrics {
        id: lyrics
        player: page.player
        active: page.active
        shown: page.shown
        autoLookup: page.options.autoLookup
        providerOrder: page.options.providerOrder
        preferWordTimed: page.options.preferWordTimed
        betterLyricsEnabled: page.options.betterLyricsEnabled
        musixmatchEnabled: page.options.musixmatchEnabled
        musixmatchApiKey: page.options.musixmatchApiKey
        requestSpacingMs: page.options.requestSpacingMs
        requestTimeoutMs: page.options.requestTimeoutMs
        Component.onDestruction: shutdown()
    }

    Item {
        id: lyricsFade
        objectName: "mediaV2LyricsEdgeFade"
        y: page.verticalMargin
        width: page.width
        height: Math.max(0, page.height - 2 * page.verticalMargin)
        visible: lyrics.hasText
        layer.enabled: page.edgeFadePx > 0 && visible
        layer.effect: MultiEffect {
            maskEnabled: true
            maskSource: edgeFadeMask
            maskThresholdMin: 0.5
            maskSpreadAtMin: 1
        }

        LyricsView {
            id: lyricsView
            objectName: "mediaV2LyricsView"
            anchors.fill: parent
            lyrics: lyrics
            player: page.player
            options: page.options
            colors: page.colors
            uiScale: page.uiScale
            fontFamily: page.fontFamily
            live: page.live
            shown: page.shown
            active: page.active
            ToolTip.visible: tipHover.hovered && lyrics.toolTip !== ""
            ToolTip.delay: 700
            ToolTip.text: lyrics.toolTip
            onSeekRequested: (seconds, identity) => page.seekRequested(seconds, identity)

            HoverHandler {
                id: tipHover
            }
        }
    }

    Rectangle {
        id: edgeFadeMask
        anchors.fill: lyricsFade
        visible: false
        layer.enabled: lyricsFade.layer.enabled
        readonly property real fadeStop: Math.min(0.45, page.edgeFadePx / Math.max(1, height))
        gradient: Gradient {
            GradientStop { position: 0; color: "transparent" }
            GradientStop { position: edgeFadeMask.fadeStop; color: "white" }
            GradientStop { position: 1 - edgeFadeMask.fadeStop; color: "white" }
            GradientStop { position: 1; color: "transparent" }
        }
    }

    Item {
        objectName: "mediaV2LyricsPlaceholder"
        visible: !lyrics.hasText
        x: MediaV2Logic.s(page.options.marginPlaceholder, page.uiScale)
        y: page.verticalMargin
        width: page.width - 2 * x
        height: Math.max(0, page.height - 2 * page.verticalMargin)

        Column {
            width: parent.width
            y: Math.max(0, Math.round((parent.height - height) / 2))
            spacing: MediaV2Logic.s(page.options.lineSpacing, page.uiScale)

            Label {
                id: note
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                text: "\uec4f"
                color: page.colors.lyricsStatus
                opacity: 0.75
                font.family: page.iconFontFamily
                font.pixelSize: MediaV2Logic.s(26, page.uiScale)
            }

            Text {
                objectName: "mediaV2LyricsMessage"
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                textFormat: Text.PlainText
                text: lyrics.message
                color: page.colors.lyricsStatus
                font.family: page.fontFamily
                font.pixelSize: MediaV2Logic.s(12, page.uiScale)
            }
        }
    }

    HoverHandler {
        id: pageHover
    }

    Rectangle {
        id: offsetBar
        objectName: "mediaV2LyricsOffset"
        readonly property int buttonSize: MediaV2Logic.s(22, page.uiScale)
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.margins: MediaV2Logic.s(4, page.uiScale)
        width: offsetRow.implicitWidth
        height: buttonSize
        radius: height / 2
        color: page.colors.retryBackground
        opacity: lyrics.hasText && lyrics.rows.timed && (pageHover.hovered || lyrics.offsetMs !== 0) ? 1 : 0
        visible: opacity > 0

        Behavior on opacity {
            NumberAnimation { duration: 150 }
        }

        Row {
            id: offsetRow

            Repeater {
                model: [
                    { objectName: "mediaV2LyricsOffsetEarlier", text: "\ue738", step: -100, icon: true },
                    { objectName: "mediaV2LyricsOffsetValue", text: "", step: 0, icon: false },
                    { objectName: "mediaV2LyricsOffsetLater", text: "\ue710", step: 100, icon: true }
                ]

                delegate: Rectangle {
                    id: offsetButton
                    required property var modelData
                    objectName: modelData.objectName
                    width: modelData.icon ? offsetBar.buttonSize : Math.max(offsetBar.buttonSize, valueText.implicitWidth + MediaV2Logic.s(8, page.uiScale))
                    height: offsetBar.buttonSize
                    radius: height / 2
                    color: offsetHover.hovered ? page.colors.retryHover : "transparent"
                    ToolTip.visible: offsetHover.hovered
                    ToolTip.delay: 700
                    ToolTip.text: modelData.step < 0 ? qsTr("Show lyrics earlier") : modelData.step > 0 ? qsTr("Show lyrics later") : qsTr("Reset lyrics timing")

                    Text {
                        id: valueText
                        anchors.centerIn: parent
                        text: offsetButton.modelData.icon ? offsetButton.modelData.text : (lyrics.offsetMs > 0 ? "+" : lyrics.offsetMs < 0 ? "\u2212" : "") + (Math.abs(lyrics.offsetMs) / 1000).toFixed(1) + " s"
                        color: page.colors.retryText
                        font.family: offsetButton.modelData.icon ? page.iconFontFamily : page.fontFamily
                        font.pixelSize: MediaV2Logic.s(offsetButton.modelData.icon ? 10 : 11, page.uiScale)
                    }

                    HoverHandler {
                        id: offsetHover
                        cursorShape: Qt.PointingHandCursor
                    }

                    TapHandler {
                        onTapped: offsetButton.modelData.step === 0 ? lyrics.resetOffset() : lyrics.nudgeOffset(offsetButton.modelData.step)
                    }
                }
            }
        }
    }
}
