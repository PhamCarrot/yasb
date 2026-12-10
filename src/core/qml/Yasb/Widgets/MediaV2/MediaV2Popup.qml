pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import Yasb
import Yasb.Common
import "mediav2.js" as MediaV2Logic

BackdropPopup {
    id: popup

    required property Item widget
    required property NowPlaying player
    required property AudioOutput audio
    readonly property QtObject settings: widget.settings
    property real reveal: 0
    property real dragFraction: -1
    property int dragRevision: -1

    function s(value: real): int {
        return MediaV2Logic.pyRound(value * settings.scale)
    }

    readonly property bool topArtwork: settings.popupArtworkPosition === "top"
    readonly property int topHeight: s(topArtwork ? 464 : 224)
    readonly property var labels: MediaV2Logic.sessionLabels(player.sessions)
    readonly property int remainingSign: settings.popupTimeDisplay === "remaining" ? 1 : 0

    title: "Media player"
    theme: widget.theme
    anchor: widget
    width: s(625)
    height: s(18) * 2 + topHeight + s(42)
    enter: NumberAnimation { target: popup; property: "reveal"; to: 1; duration: 760; easing.type: Easing.OutQuart }
    exit: NumberAnimation { target: popup; property: "reveal"; to: 0; duration: 500; easing.type: Easing.InQuart }
    onVisibleChanged: if (!visible) reveal = 0

    Rectangle {
        id: surface
        objectName: "mediaV2Popup"
        anchors.fill: parent
        radius: Math.max(0, popup.s(popup.settings.borderRadius) - popup.s(2))
        color: popup.settings.popupBackground
        opacity: popup.reveal
        scale: 0.92 + 0.08 * popup.reveal
        focus: true
        Keys.onEscapePressed: popup.close()
        Accessible.name: "Media player"

        Item {
            id: main
            objectName: "mediaV2Main"
            x: popup.s(18)
            y: popup.s(18)
            width: parent.width - popup.s(36)
            height: popup.topHeight

            Item {
                id: disc
                objectName: "mediaV2Disc"
                visible: popup.settings.popupArtworkPosition !== "hidden"
                width: popup.s(224)
                height: popup.s(224)
                x: popup.settings.popupArtworkPosition === "right" ? main.width - width : popup.topArtwork ? Math.round((main.width - width) / 2) : 0
                y: popup.topArtwork ? 0 : Math.round((main.height - height) / 2)

                Rectangle {
                    anchors.centerIn: parent
                    width: parent.width * 0.86 * (popup.player.playing ? 1 : 0.9)
                    height: width
                    radius: width / 2
                    color: popup.settings.artworkColor
                    clip: true
                    border.width: 1
                    border.color: popup.player.playing ? popup.settings.accentColor : "#585b70"
                    Behavior on width { NumberAnimation { duration: 600 } }

                    Image {
                        anchors.fill: parent
                        source: popup.player.thumbnail
                        sourceSize: Qt.size(popup.s(448), popup.s(448))
                        fillMode: Image.PreserveAspectCrop
                        visible: status === Image.Ready
                    }

                    Text {
                        anchors.centerIn: parent
                        visible: !popup.player.thumbnail
                        text: "\u266b"
                        color: popup.settings.accentColor
                        font.pixelSize: Math.max(12, Math.round(parent.width * 0.26))
                    }
                }
            }

            Column {
                id: details
                objectName: "mediaV2Details"
                spacing: popup.s(6)
                x: popup.settings.popupArtworkPosition === "left" ? disc.width + popup.s(16) : 0
                y: popup.topArtwork ? disc.height + popup.s(16) : Math.round((main.height - height) / 2)
                width: popup.settings.popupArtworkPosition === "left" || popup.settings.popupArtworkPosition === "right" ? main.width - disc.width - popup.s(16) : main.width

                Repeater {
                    model: popup.settings.popupDetailOrder

                    Loader {
                        id: section
                        required property string modelData
                        objectName: "mediaV2Section_" + modelData
                        width: details.width
                        sourceComponent: modelData === "title" ? titleSection : modelData === "artist" ? artistSection : modelData === "output" ? outputSection : modelData === "timeline" ? timelineSection : controlsSection
                    }
                }
            }
        }
    }

    Component {
        id: titleSection
        MediaText {
            objectName: "mediaV2PopupTitle"
            height: popup.s(25)
            text: MediaV2Logic.mediaTitle(popup.player.available, popup.player.title, popup.player.playing, popup.player.metadataReady)
            font: Qt.font({ family: popup.settings.fontFamily, pixelSize: popup.s(19), weight: Font.Bold })
            color: popup.settings.popupTitleColor
            scrollable: popup.settings.popupScrollTitle
            speed: popup.settings.popupScrollSpeed
            delay: popup.settings.popupScrollDelay
        }
    }

    Component {
        id: artistSection
        MediaText {
            objectName: "mediaV2PopupArtist"
            height: popup.s(18)
            text: popup.player.available ? "By " + (popup.player.artist || "Unknown artist") : ""
            font: Qt.font({ family: popup.settings.fontFamily, pixelSize: Math.round(13.5 * popup.settings.scale) })
            color: popup.settings.popupSecondaryColor
            scrollable: popup.settings.popupScrollArtist
            speed: popup.settings.popupScrollSpeed
            delay: popup.settings.popupScrollDelay
        }
    }

    Component {
        id: outputSection
        Row {
            objectName: "mediaV2Output"
            spacing: popup.s(9)

            Rectangle {
                width: (parent.width - popup.s(9)) - (selector.visible ? selector.width : via.width)
                height: popup.s(22)
                radius: popup.s(popup.settings.borderRadius)
                color: popup.settings.popupChipColor

                Text {
                    objectName: "mediaV2Device"
                    anchors.fill: parent
                    anchors.leftMargin: popup.s(10)
                    anchors.rightMargin: popup.s(10)
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    text: popup.audio.deviceName || "No output device"
                    color: popup.settings.popupSecondaryColor
                    font: Qt.font({ family: popup.settings.fontFamily, pixelSize: Math.round(11.5 * popup.settings.scale) })
                }
            }

            Rectangle {
                id: via
                visible: popup.player.sessionCount <= 1
                width: (parent.width - popup.s(9)) / 2
                height: popup.s(22)
                radius: popup.s(popup.settings.borderRadius)
                color: popup.settings.popupChipColor

                Text {
                    objectName: "mediaV2Via"
                    anchors.fill: parent
                    anchors.leftMargin: popup.s(10)
                    anchors.rightMargin: popup.s(10)
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    text: "Via " + (popup.player.available ? popup.player.appName : "Offline")
                    color: popup.settings.popupSecondaryColor
                    font: Qt.font({ family: popup.settings.fontFamily, pixelSize: Math.round(11.5 * popup.settings.scale) })
                }
            }

            ComboBox {
                id: selector
                objectName: "mediaV2Selector"
                visible: popup.player.sessionCount > 1
                width: popup.s(140)
                height: popup.s(22)
                model: ["Automatic"].concat(popup.labels)
                currentIndex: popup.player.pinned ? 1 + popup.player.sessions.findIndex(session => session.sessionId === popup.player.manualSessionId) : 0
                displayText: popup.player.appName
                Accessible.name: "Media player selection"
                onActivated: index => index === 0 ? popup.player.automaticSelection() : popup.player.selectSession(popup.player.sessions[index - 1].sessionId)
            }
        }
    }

    Component {
        id: timelineSection
        Item {
            id: timeline
            objectName: "mediaV2Timeline"
            readonly property bool inline: popup.settings.popupTimestamps === "inline"
            readonly property bool hidden: popup.settings.popupTimestamps === "hidden"
            readonly property bool above: popup.settings.popupTimestamps === "above"
            readonly property real shownPosition: popup.dragFraction >= 0 ? popup.dragFraction * popup.player.duration : popup.player.position
            height: inline ? popup.s(50) : popup.s(50) + (hidden ? 0 : popup.s(15) + popup.s(4))

            Text {
                id: elapsed
                objectName: "mediaV2Elapsed"
                visible: !timeline.hidden
                x: 0
                y: timeline.inline ? Math.round((popup.s(50) - height) / 2) : timeline.above ? 0 : popup.s(54)
                width: timeline.inline ? popup.s(55) : Math.max(popup.s(50), timeline.width / 2)
                text: MediaV2Logic.formatTime(timeline.shownPosition, popup.player.available)
                color: popup.settings.popupSecondaryColor
                font: Qt.font({ family: popup.settings.fontFamily, pixelSize: popup.s(12) })
            }

            Text {
                id: total
                objectName: "mediaV2Duration"
                visible: !timeline.hidden
                x: timeline.width - width
                y: elapsed.y
                width: timeline.inline ? popup.s(55) : Math.max(popup.s(50), timeline.width / 2)
                horizontalAlignment: Text.AlignRight
                text: popup.remainingSign && popup.player.duration > 0 ? "\u2212" + MediaV2Logic.formatTime(Math.max(0, popup.player.duration - timeline.shownPosition), true) : MediaV2Logic.formatTime(popup.player.duration, popup.player.duration > 0)
                color: popup.settings.popupSecondaryColor
                font: Qt.font({ family: popup.settings.fontFamily, pixelSize: popup.s(12) })
            }

            Item {
                id: bar
                objectName: "mediaV2Progress"
                x: timeline.inline ? elapsed.width + popup.s(4) : 0
                y: timeline.above ? popup.s(19) : 0
                width: timeline.inline ? timeline.width - elapsed.width - total.width - popup.s(8) : timeline.width
                height: popup.s(50)
                enabled: popup.player.canSeek
                Accessible.role: Accessible.Slider
                Accessible.name: "Playback position"
                Accessible.description: elapsed.text + " of " + total.text

                readonly property int handle: Math.max(10, popup.s(17))
                readonly property real fraction: popup.dragFraction >= 0 ? popup.dragFraction : popup.player.duration > 0 ? Math.min(1, popup.player.position / popup.player.duration) : 0
                property real visualFraction: fraction
                Behavior on visualFraction {
                    enabled: popup.dragFraction < 0 && popup.settings.popupProgressSmoothingMs > 0
                    NumberAnimation { duration: popup.settings.popupProgressSmoothingMs }
                }

                Rectangle {
                    x: bar.handle / 2
                    y: Math.round(38.1 * popup.settings.scale - height / 2)
                    width: bar.width - bar.handle
                    height: Math.max(4, Math.round(9 * popup.settings.scale))
                    radius: height / 2
                    color: popup.settings.popupTrackColor
                    opacity: popup.player.playing ? 0.28 : 0.15

                }

                Rectangle {
                    x: bar.handle / 2
                    y: Math.round(38.1 * popup.settings.scale - height / 2)
                    width: (bar.width - bar.handle) * bar.visualFraction
                    height: Math.max(4, Math.round(9 * popup.settings.scale))
                    radius: height / 2
                    color: bar.enabled ? popup.settings.popupFillColor : popup.settings.popupDisabledColor
                }

                Rectangle {
                    objectName: "mediaV2Handle"
                    visible: popup.settings.popupProgressShowHandle
                    width: bar.handle
                    height: bar.handle
                    radius: width / 2
                    x: (bar.width - bar.handle) * bar.visualFraction
                    y: Math.round(38.1 * popup.settings.scale - height / 2)
                    color: bar.enabled ? popup.settings.popupHandleColor : popup.settings.popupDisabledColor
                    scale: seekArea.pressed ? 1.25 : seekArea.containsMouse ? 1.15 : 1
                }

                MouseArea {
                    id: seekArea
                    anchors.fill: parent
                    hoverEnabled: true
                    enabled: bar.enabled
                    function fractionAt(x: real): real {
                        return Math.max(0, Math.min(1, (x - bar.handle / 2) / Math.max(1, bar.width - bar.handle)))
                    }
                    onPressed: mouse => {
                        popup.dragRevision = popup.player.seekRevision
                        popup.dragFraction = fractionAt(mouse.x)
                    }
                    onPositionChanged: mouse => {
                        if (pressed)
                            popup.dragFraction = fractionAt(mouse.x)
                    }
                    onReleased: mouse => {
                        const fraction = fractionAt(mouse.x)
                        if (popup.dragRevision >= 0 && popup.dragRevision === popup.player.seekRevision && popup.player.canSeek)
                            popup.player.seek(fraction * popup.player.duration)
                        popup.dragFraction = -1
                        popup.dragRevision = -1
                    }
                    onCanceled: {
                        popup.dragFraction = -1
                        popup.dragRevision = -1
                    }
                }
            }
        }
    }

    Component {
        id: controlsSection
        Item {
            height: row.height
            Row {
                id: row
                objectName: "mediaV2PopupControls"
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: Math.round(18 * popup.settings.scale)
                readonly property real factor: popup.settings.popupControlSize / 43

                Repeater {
                    model: ["previous", "play", "next"]

                    TransportButton {
                        required property string modelData
                        objectName: "mediaV2Popup" + modelData
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.round((modelData === "play" ? 43 : 32) * row.factor * popup.settings.scale)
                        height: width
                        action: modelData
                        playing: popup.player.playing
                        shape: popup.settings.controlsShape
                        shapeRadius: popup.s(popup.settings.borderRadius)
                        iconSize: Math.round((modelData === "play" ? 32 : 21) * row.factor * popup.settings.scale)
                        enabled: modelData === "play" ? popup.player.canPlayPause : modelData === "previous" ? popup.player.canPrevious : popup.player.canNext
                        baseColor: popup.settings.controlColor
                        iconColor: modelData === "play" ? popup.settings.playIconColor : popup.settings.controlIconColor
                        hoverColor: popup.settings.controlHoverColor
                        hoverIconColor: modelData === "play" ? popup.settings.accentColor : popup.settings.controlHoverIconColor
                        pressedColor: popup.settings.controlPressedColor
                        disabledColor: popup.settings.controlDisabledColor
                        disabledIconColor: popup.settings.controlDisabledIconColor
                        onActivated: modelData === "play" ? popup.player.playPause() : modelData === "previous" ? popup.player.previous() : popup.player.next()
                    }
                }
            }
        }
    }
}
