import QtQuick
import QtQuick.Controls
import "mediav2.js" as MediaV2Logic

Rectangle {
    id: button

    property string text: ""
    property string glyph: ""
    property color textColor: "transparent"
    property color baseColor: "transparent"
    property color hoverColor: "transparent"
    property color pressedColor: "transparent"
    property color disabledTextColor: "transparent"
    property color disabledColor: "transparent"
    property real uiScale: 1
    property string fontFamily: ""
    property string iconFontFamily: ""

    signal clicked

    color: !enabled ? disabledColor : area.pressed ? pressedColor : area.containsMouse ? hoverColor : baseColor
    activeFocusOnTab: enabled
    Accessible.role: Accessible.Button
    Keys.onSpacePressed: if (enabled) clicked()

    Row {
        anchors.centerIn: parent
        spacing: button.glyph ? MediaV2Logic.s(4, button.uiScale) : 0

        Label {
            visible: button.glyph !== ""
            anchors.verticalCenter: parent.verticalCenter
            text: button.glyph === "reset" ? "\ue72c" : button.glyph
            color: button.enabled ? button.textColor : button.disabledTextColor
            font.family: button.iconFontFamily
            font.pixelSize: MediaV2Logic.s(13, button.uiScale)
        }

        Text {
            anchors.verticalCenter: parent.verticalCenter
            text: button.text
            color: button.enabled ? button.textColor : button.disabledTextColor
            font.family: button.fontFamily
            font.pixelSize: MediaV2Logic.s(11.5, button.uiScale)
        }
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        enabled: button.enabled
        onClicked: button.clicked()
    }
}
