pragma ComponentBehavior: Bound

import QtQuick
import Yasb
import "mediav2.js" as MediaV2Logic

Item {
    id: controls

    required property NowPlaying player
    required property QtObject settings
    required property bool live

    signal focused(Item item)

    readonly property real uiScale: settings.scale
    readonly property real factor: settings.popupControlSize / 43

    function button(name: string): Item {
        return name === "play" ? play : name === "previous" ? previous : next
    }

    Row {
        objectName: "mediaV2PopupControls"
        x: Math.floor((parent.width - width) / 2)
        y: Math.floor((parent.height - height) / 2)
        spacing: MediaV2Logic.s(18, controls.uiScale)

        PopupTransport {
            id: previous
            action: "previous"
            enabled: controls.player.canPrevious
            onActivated: controls.player.previous()
        }

        PopupTransport {
            id: play
            action: "play"
            enabled: controls.player.canPlayPause
            onActivated: controls.player.playPause()
        }

        PopupTransport {
            id: next
            action: "next"
            enabled: controls.player.canNext
            onActivated: controls.player.next()
        }
    }

    component PopupTransport: TransportButton {
        objectName: "mediaV2Popup" + action
        y: parent ? Math.floor((parent.height - height) / 2) : 0
        width: Math.round((action === "play" ? 43 : 32) * controls.factor * controls.uiScale)
        height: width
        playing: controls.player.playing
        live: controls.live
        shape: controls.settings.controlsShape
        shapeRadius: MediaV2Logic.s(controls.settings.borderRadius, controls.uiScale)
        iconSize: Math.round((action === "play" ? 32 : 21) * controls.factor * controls.uiScale)
        baseColor: controls.settings.controlColor
        iconColor: action === "play" ? controls.settings.playIconColor : controls.settings.controlIconColor
        hoverColor: controls.settings.controlHoverColor
        hoverIconColor: action === "play" ? controls.settings.popupPlayHoverIconColor : controls.settings.controlHoverIconColor
        pressedColor: controls.settings.controlPressedColor
        disabledColor: controls.settings.controlDisabledColor
        disabledIconColor: controls.settings.controlDisabledIconColor
        onActiveFocusChanged: if (activeFocus) controls.focused(this)
    }
}
