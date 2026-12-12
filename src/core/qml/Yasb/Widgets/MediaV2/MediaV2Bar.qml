pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import Yasb
import Yasb.Themes
import "mediav2.js" as MediaV2Logic

Rectangle {
    id: surface

    objectName: "mediaV2Bar"
    required property Item widget
    required property NowPlaying player
    required property QtObject settings
    required property Theme theme
    required property bool minimal
    required property bool miniStyle
    required property bool ambientStyle
    required property bool showArtwork
    required property bool showControls
    property bool menuFallback: false
    required property bool liveBar
    required property bool vertical
    required property real compactAmount
    required property int sidePadding
    required property int rowSpacing
    required property int controlsGap
    required property int infoSpacing
    required property int artSize
    required property int columnWidth
    required property real controlFactor
    required property int buttonSize
    required property int controlSpacing
    required property int infoWidth
    required property int infoHeight
    required property int surfaceWidth
    required property int surfaceHeight
    required property string barFontFamily
    property string barLyricsLine: ""

    signal infoClicked(string action)

    readonly property alias infoItem: info
    readonly property real uiScale: settings.scale

    width: surfaceWidth
    height: vertical ? surfaceHeight : (parent ? parent.height : surfaceHeight)
    radius: MediaV2Logic.s(settings.borderRadius, uiScale)
    color: settings.barBackground

    Loader {
        id: ambientBackdrop
        objectName: "mediaV2BarAmbient"
        anchors.fill: parent
        z: 0
        active: surface.ambientStyle
        visible: active
        sourceComponent: MediaSurface {
            objectName: "mediaV2BarAmbientSurface"
            options: surface.settings.background
            baseColor: surface.settings.barBackground
            firstOrbColor: surface.settings.border.firstColor
            secondOrbColor: surface.settings.border.secondColor
            dark: surface.theme.dark
            radius: surface.radius
            artwork: surface.player.thumbnail.replace("image://media-art/", "")
            identity: surface.player.trackIdentity
            hasMedia: surface.player.available
            playing: surface.player.playing
            live: surface.liveBar && surface.ambientStyle && surface.player.available
        }
    }

    MouseArea {
        id: surfaceArea
        anchors.fill: parent
        z: 0
        acceptedButtons: Qt.LeftButton
        cursorShape: Qt.PointingHandCursor
        onClicked: surface.infoClicked(surface.settings.onLeft)
    }

    Rectangle {
        id: info
        objectName: "mediaV2Info"
        z: 1
        visible: surface.infoWidth > 0 && surface.infoHeight > 0
        x: surface.vertical ? Math.round((parent.width - width) / 2) : surface.sidePadding
        y: surface.vertical ? surface.sidePadding : 0
        width: surface.infoWidth
        height: surface.vertical ? surface.infoHeight : parent.height
        radius: MediaV2Logic.s(surface.settings.borderRadius, surface.uiScale)
        color: infoArea.containsMouse ? surface.settings.hoverColor : "transparent"
        Accessible.role: Accessible.Button
        Accessible.name: qsTr("Open media player")
        Accessible.description: qsTr("Collapsed media player")

        Label {
            objectName: "mediaV2MenuGlyph"
            anchors.centerIn: parent
            visible: surface.menuFallback
            text: "\u266b"
            color: surface.settings.titleColor
            font.family: surface.barFontFamily
            font.pixelSize: MediaV2Logic.s(13, surface.uiScale)
            font.weight: surface.settings.fontFamily !== "" ? Font.Black : surface.theme.bar.font.weight
        }

        AlbumArt {
            id: art
            objectName: "mediaV2Art"
            visible: surface.showArtwork
            y: Math.round((parent.height - height) / 2)
            width: surface.showArtwork ? surface.artSize : 0
            height: surface.showArtwork ? surface.artSize : 0
            shape: surface.settings.artworkShape
            radius: MediaV2Logic.s(10 - surface.compactAmount, surface.uiScale)
            fallbackColor: surface.settings.artworkColor
            accentColor: surface.settings.accentColor
            source: surface.player.thumbnail
            identity: surface.player.trackIdentity
            extent: MediaV2Logic.s(448, surface.uiScale)
        }

        Column {
            objectName: "mediaV2Text"
            x: surface.showArtwork ? art.width + surface.infoSpacing : 0
            y: Math.round((parent.height - height) / 2)
            width: surface.columnWidth
            visible: !surface.minimal && !surface.vertical

            Item {
                id: titleSlot
                objectName: "mediaV2Title"
                visible: !surface.miniStyle
                readonly property string text: surface.barLyricsLine !== "" ? surface.barLyricsLine : MediaV2Logic.mediaTitle(surface.player.available, surface.player.title, surface.player.playing, surface.player.metadataReady)
                readonly property bool scrollActive: surface.settings.scrollingLabel.enabled && titleScrolling.overflowing
                width: parent.width
                height: visible ? titleScrolling.implicitHeight : 0

                Label {
                    anchors.fill: parent
                    verticalAlignment: Text.AlignVCenter
                    visible: !titleSlot.scrollActive
                    text: titleSlot.text
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    color: surface.settings.titleColor
                    font.family: surface.barFontFamily
                    font.pixelSize: MediaV2Logic.s(13, surface.uiScale)
                    font.weight: surface.settings.fontFamily !== "" ? Font.Black : surface.theme.bar.font.weight
                    font.variableAxes: surface.settings.fontFamily !== "" ? ({}) : surface.theme.bar.font.variableAxes
                }

                MediaText {
                    id: titleScrolling
                    anchors.fill: parent
                    visible: titleSlot.scrollActive
                    text: titleSlot.text
                    font: Qt.font({ family: surface.barFontFamily, pixelSize: MediaV2Logic.s(13, surface.uiScale), weight: surface.settings.fontFamily !== "" ? 900 : surface.theme.bar.font.weight })
                    color: surface.settings.titleColor
                    scrollable: surface.settings.scrollingLabel.enabled
                    speed: surface.settings.scrollingLabel.speed
                    delay: surface.settings.scrollingLabel.delay
                }
            }

            Label {
                objectName: "mediaV2Time"
                width: parent.width
                visible: surface.player.available || surface.miniStyle
                elide: Text.ElideRight
                text: !surface.player.available ? qsTr("Nothing playing") : surface.settings.infoMode === "artist" ? (surface.player.artist || qsTr("Unknown artist")) : MediaV2Logic.formatTime(surface.player.position, surface.player.timelineKnown) + " / " + MediaV2Logic.formatTime(surface.player.duration, surface.player.duration > 0)
                font.family: surface.barFontFamily
                font.pixelSize: MediaV2Logic.s(11, surface.uiScale)
                font.weight: surface.settings.fontFamily !== "" ? Font.Normal : surface.theme.bar.font.weight
                font.variableAxes: surface.settings.fontFamily !== "" ? ({}) : surface.theme.bar.font.variableAxes
                color: surface.settings.timeColor
            }
        }

        MouseArea {
            id: infoArea
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: surface.infoClicked(surface.settings.onLeft)
        }

        ToolTip.visible: infoArea.containsMouse
        ToolTip.delay: 500
        ToolTip.text: [surface.player.available ? surface.player.title : qsTr("Nothing playing"), surface.player.artist, surface.player.albumTitle, surface.player.appName, surface.player.error].filter(value => value).join("\n")
    }

    Grid {
        objectName: "mediaV2Controls"
        z: 1
        visible: surface.showControls
        columns: surface.vertical ? 1 : 3
        x: surface.vertical ? Math.round((parent.width - width) / 2) : info.x + info.width + surface.controlsGap
        y: surface.vertical ? info.y + info.height + surface.controlsGap : Math.round((parent.height - height) / 2)
        rowSpacing: surface.controlSpacing
        columnSpacing: surface.controlSpacing

        Repeater {
            model: ["previous", "play", "next"]

            TransportButton {
                required property string modelData
                objectName: "mediaV2" + modelData
                width: surface.buttonSize
                height: surface.buttonSize
                action: modelData
                playing: surface.player.playing
                shape: surface.settings.controlsShape
                shapeRadius: MediaV2Logic.s(10 - surface.compactAmount, surface.uiScale)
                iconSize: Math.round((modelData === "play" ? 18 : 16) * surface.controlFactor * surface.uiScale)
                enabled: modelData === "play" ? surface.player.canPlayPause : modelData === "previous" ? surface.player.canPrevious : surface.player.canNext
                baseColor: surface.settings.controlColor
                iconColor: modelData === "play" ? surface.settings.playIconColor : surface.settings.controlIconColor
                hoverColor: surface.settings.controlHoverColor
                hoverIconColor: modelData === "play" ? surface.settings.playHoverIconColor : surface.settings.controlHoverIconColor
                pressedColor: surface.settings.controlPressedColor
                disabledColor: surface.settings.controlDisabledColor
                disabledIconColor: surface.settings.controlDisabledIconColor
                onActivated: modelData === "play" ? surface.player.playPause() : modelData === "previous" ? surface.player.previous() : surface.player.next()
            }
        }
    }
}
