pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import Yasb
import Yasb.Bar
import Yasb.Common
import Yasb.Themes
import "mediav2.js" as MediaV2Logic

Item {
    id: mediaV2

    component ScrollingLabel: QtObject {
        property bool enabled: true
        property real speed: 40
        property int delay: 3000
    }

    component Settings: QtObject {
        required property Theme theme

        property bool hideEmpty: false
        property bool compact: false
        property string layout: "standard"
        property string artworkShape: "rounded"
        property string controlsShape: "rounded"
        property real scale: 1
        property int artworkSize: 28
        property int borderRadius: 8
        property string fontFamily: "Adwaita Mono"
        property int controlSize: 30
        readonly property ScrollingLabel scrollingLabel: ScrollingLabel {
            enabled: true
            speed: 40
            delay: 3000
        }
        property string onLeft: "toggle_media_menu"
        property string onMiddle: "play_pause"
        property string onRight: "automatic_selection"
        property var keybindings: []
        property color background: "#1e1e2e"
        property color titleColor: "#cdd6f4"
        property color timeColor: "#a6adc8"
        property color artworkColor: "#45475a"
        property color accentColor: "#cba6f7"
        property color hoverColor: Qt.rgba(205 / 255, 214 / 255, 244 / 255, 0.12)
        property color controlColor: "#313244"
        property color controlIconColor: "#9399b2"
        property color controlHoverColor: "#45475a"
        property color controlHoverIconColor: "#cdd6f4"
        property color controlPressedColor: "#282939"
        property color controlDisabledColor: "#262637"
        property color controlDisabledIconColor: "#585b70"
        property color playIconColor: "#cdd6f4"
        property color playHoverIconColor: "#a6e3a1"
        property bool popupBlur: true
        property bool popupRoundCorners: true
        property string popupRoundCornersType: "normal"
        property string popupBorderColor: "System"
        property string popupAlignment: "right"
        property string popupDirection: "down"
        property int popupOffsetTop: 6
        property int popupOffsetLeft: 0
        property bool popupScrollTitle: true
        property bool popupScrollArtist: false
        property real popupScrollSpeed: 40
        property int popupScrollDelay: 3000
        property int popupProgressSmoothingMs: 250
        property bool popupProgressShowHandle: true
        property int popupControlSize: 43
        property string popupArtworkPosition: "left"
        property var popupDetailOrder: ["title", "artist", "output", "timeline", "controls"]
        property string popupTimestamps: "below"
        property string popupTimeDisplay: "total"
        property color popupBackground: "#1e1e2e"
        property color popupTitleColor: "#cdd6f4"
        property color popupSecondaryColor: "#a6adc8"
        property color popupChipColor: "#313244"
        property color popupTrackColor: "#313244"
        property color popupFillColor: "#89b4fa"
        property color popupHandleColor: "#cdd6f4"
        property color popupDisabledColor: "#585b70"
    }

    required property BarBase bar
    readonly property Theme theme: bar.theme
    readonly property Settings settings: Settings {
        theme: mediaV2.theme
    }

    function s(value: real): int {
        return MediaV2Logic.pyRound(value * settings.scale)
    }

    readonly property bool shown: !settings.hideEmpty || player.available
    property bool settled: false
    property real reveal: shown ? 1 : 0
    Behavior on reveal {
        enabled: mediaV2.settled
        NumberAnimation {
            duration: 600
            easing.type: Easing.OutQuint
        }
    }

    property bool compactTarget: settings.compact
    property real compactAmount: compactTarget ? 1 : 0
    Behavior on compactAmount {
        enabled: mediaV2.settled
        NumberAnimation {
            duration: 600
            easing.type: Easing.OutQuint
        }
    }

    readonly property bool minimal: settings.layout === "minimal"
    readonly property int sidePadding: s(8 - 2 * compactAmount)
    readonly property int rowSpacing: s(8 - 2 * compactAmount)
    readonly property int infoSpacing: minimal ? 0 : s(10 - 2 * compactAmount)
    readonly property int artSize: s(Math.max(8, settings.artworkSize - 2 * compactAmount))
    readonly property int columnWidth: minimal ? 0 : s(120 - 4 * compactAmount)
    readonly property real controlFactor: settings.controlSize / 30
    readonly property int buttonSize: MediaV2Logic.pyRound((30 - 2 * compactAmount) * controlFactor * settings.scale)
    readonly property int controlSpacing: MediaV2Logic.pyRound((4 - compactAmount) * settings.scale)
    readonly property int infoWidth: artSize + infoSpacing + columnWidth
    readonly property int surfaceWidth: sidePadding * 2 + infoWidth + rowSpacing + buttonSize * 3 + controlSpacing * 2
    readonly property font barFont: Qt.font({ family: settings.fontFamily, pixelSize: s(13) })

    implicitWidth: Math.round(surfaceWidth * reveal)
    implicitHeight: Math.max(artSize, buttonSize)
    visible: reveal > 0
    clip: reveal < 1
    opacity: reveal

    Component.onCompleted: settled = true
    Component.onDestruction: popup.hide()

    function runAction(action: string) {
        if (action === "toggle_media_menu")
            togglePopup()
        else if (action === "play_pause")
            player.playPause()
        else if (action === "previous")
            player.previous()
        else if (action === "next")
            player.next()
        else if (action === "automatic_selection")
            player.automaticSelection()
        else if (action === "toggle_compact")
            compactTarget = !compactTarget
        else if (action.startsWith("exec ")) {
            const line = action.slice(5).trim()
            if (shortcuts.run(line.split(/\s+/)[0]))
                return
            command.command = line
            command.run()
        }
    }

    function placePopup() {
        const origin = mapToGlobal(0, 0)
        const left = s(settings.popupOffsetLeft)
        const top = s(settings.popupOffsetTop)
        let y = settings.popupDirection === "up" ? origin.y - popup.height - top : origin.y + height + top
        let x = origin.x + left
        if (settings.popupAlignment === "right")
            x += width - popup.width
        else if (settings.popupAlignment === "center")
            x += Math.floor((width - popup.width) / 2)
        const screen = mediaV2.Screen
        x = Math.max(screen.virtualX, Math.min(x, screen.virtualX + screen.width - popup.width))
        y = Math.max(screen.virtualY, Math.min(y, screen.virtualY + screen.desktopAvailableHeight - popup.height))
        popup.x = Math.round(x)
        popup.y = Math.round(y)
    }

    function togglePopup() {
        if (popup.visible)
            popup.close()
        else {
            placePopup()
            popup.open()
        }
    }

    NowPlaying {
        id: player
        positionInterval: popup.visible ? 250 : 1000
    }

    AudioOutput {
        id: audio
    }

    SystemShortcuts {
        id: shortcuts
    }

    Process {
        id: command
        interval: 0
    }

    Instantiator {
        model: mediaV2.settings.keybindings
        delegate: Hotkey {
            required property var modelData
            keys: modelData.keys ?? ""
            screen: modelData.screen ?? "active"
            onActivated: mediaV2.runAction(modelData.action ?? "")
        }
    }

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.MiddleButton | Qt.RightButton
        onClicked: mouse => mediaV2.runAction(mouse.button === Qt.MiddleButton ? mediaV2.settings.onMiddle : mediaV2.settings.onRight)
        onWheel: wheel => {
            const delta = wheel.angleDelta.y
            if (delta !== 0)
                player.switchSession(delta > 0 ? 1 : -1)
        }
    }

    Rectangle {
        id: surface
        objectName: "mediaV2Bar"
        width: mediaV2.surfaceWidth
        height: parent.height
        radius: mediaV2.s(mediaV2.settings.borderRadius)
        color: mediaV2.settings.background

        Rectangle {
            id: info
            objectName: "mediaV2Info"
            x: mediaV2.sidePadding
            width: mediaV2.infoWidth
            height: parent.height
            radius: mediaV2.s(mediaV2.settings.borderRadius)
            color: infoArea.containsMouse ? mediaV2.settings.hoverColor : "transparent"
            Accessible.role: Accessible.Button
            Accessible.name: "Open media player"
            Accessible.description: popup.visible ? "Expanded media player" : "Collapsed media player"

            Rectangle {
                id: art
                objectName: "mediaV2Art"
                y: Math.round((parent.height - height) / 2)
                width: mediaV2.artSize
                height: mediaV2.artSize
                radius: mediaV2.settings.artworkShape === "circle" ? width / 2 : mediaV2.settings.artworkShape === "square" ? 0 : mediaV2.s(10 - mediaV2.compactAmount)
                color: mediaV2.settings.artworkColor
                clip: true

                Image {
                    id: cover
                    anchors.fill: parent
                    source: player.thumbnail
                    sourceSize: Qt.size(mediaV2.s(448), mediaV2.s(448))
                    fillMode: Image.PreserveAspectCrop
                    visible: false
                }

                Rectangle {
                    anchors.fill: parent
                    radius: art.radius
                    color: "transparent"
                    visible: cover.status === Image.Ready
                    layer.enabled: visible
                    clip: true

                    Image {
                        anchors.fill: parent
                        source: cover.source
                        sourceSize: cover.sourceSize
                        fillMode: Image.PreserveAspectCrop
                    }
                }

                Text {
                    anchors.centerIn: parent
                    visible: cover.status !== Image.Ready
                    text: "\u266b"
                    color: mediaV2.settings.accentColor
                    font.pixelSize: Math.max(12, Math.round(art.width * 0.5))
                }
            }

            Column {
                objectName: "mediaV2Text"
                x: art.width + mediaV2.infoSpacing
                y: Math.round((parent.height - height) / 2)
                width: mediaV2.columnWidth
                visible: !mediaV2.minimal

                MediaText {
                    objectName: "mediaV2Title"
                    width: parent.width
                    height: implicitHeight
                    text: MediaV2Logic.mediaTitle(player.available, player.title, player.playing, player.metadataReady)
                    font: Qt.font({ family: mediaV2.settings.fontFamily, pixelSize: mediaV2.s(13), weight: 900 })
                    color: mediaV2.settings.titleColor
                    scrollable: mediaV2.settings.scrollingLabel.enabled
                    speed: mediaV2.settings.scrollingLabel.speed
                    delay: mediaV2.settings.scrollingLabel.delay
                }

                Text {
                    objectName: "mediaV2Time"
                    width: parent.width
                    visible: player.available
                    elide: Text.ElideRight
                    text: MediaV2Logic.formatTime(player.position, player.duration > 0) + " / " + MediaV2Logic.formatTime(player.duration, player.duration > 0)
                    font: Qt.font({ family: mediaV2.settings.fontFamily, pixelSize: mediaV2.s(11) })
                    color: mediaV2.settings.timeColor
                }
            }

            MouseArea {
                id: infoArea
                anchors.fill: parent
                hoverEnabled: true
                cursorShape: Qt.PointingHandCursor
                onClicked: mediaV2.runAction(mediaV2.settings.onLeft)
            }

            ToolTip.visible: infoArea.containsMouse
            ToolTip.delay: 500
            ToolTip.text: [player.available ? player.title : "Nothing playing", player.artist, player.albumTitle, player.appName].filter(value => value).join("\n")
        }

        Row {
            objectName: "mediaV2Controls"
            x: info.x + info.width + mediaV2.rowSpacing
            y: Math.round((parent.height - height) / 2)
            spacing: mediaV2.controlSpacing

            Repeater {
                model: ["previous", "play", "next"]

                TransportButton {
                    required property string modelData
                    objectName: "mediaV2" + modelData
                    width: mediaV2.buttonSize
                    height: mediaV2.buttonSize
                    action: modelData
                    playing: player.playing
                    shape: mediaV2.settings.controlsShape
                    shapeRadius: mediaV2.s(10 - mediaV2.compactAmount)
                    iconSize: MediaV2Logic.pyRound((modelData === "play" ? 18 : 16) * mediaV2.controlFactor * mediaV2.settings.scale)
                    enabled: modelData === "play" ? player.canPlayPause : modelData === "previous" ? player.canPrevious : player.canNext
                    baseColor: mediaV2.settings.controlColor
                    iconColor: modelData === "play" ? mediaV2.settings.playIconColor : mediaV2.settings.controlIconColor
                    hoverColor: mediaV2.settings.controlHoverColor
                    hoverIconColor: modelData === "play" ? mediaV2.settings.playHoverIconColor : mediaV2.settings.controlHoverIconColor
                    pressedColor: mediaV2.settings.controlPressedColor
                    disabledColor: mediaV2.settings.controlDisabledColor
                    disabledIconColor: mediaV2.settings.controlDisabledIconColor
                    onActivated: modelData === "play" ? player.playPause() : modelData === "previous" ? player.previous() : player.next()
                }
            }
        }
    }

    MediaV2Popup {
        id: popup
        objectName: "mediaV2PopupRoot"
        widget: mediaV2
        player: player
        audio: audio
    }
}
