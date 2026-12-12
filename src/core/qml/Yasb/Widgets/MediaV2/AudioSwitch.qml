import QtQuick
import "mediav2.js" as MediaV2Logic

Item {
    id: control

    property string text
    property bool checked: false
    property bool compact: false
    property bool enhanced: false
    property bool live: true
    property real uiScale: 1
    property string fontFamily: ""
    property int fontSize: 12
    property color textColor: "transparent"
    property color onColor: "transparent"
    property color offColor: "transparent"
    property real mix: checked ? 1 : 0
    signal toggled(bool checked)

    readonly property int knob: Math.round((compact ? 16 : 24) * uiScale)
    readonly property int trackWidth: Math.round(knob * 1.84)
    readonly property real trackTop: compact ? (height - knob) / 2 : height - knob
    readonly property color ink: Qt.rgba(textColor.r, textColor.g, textColor.b, enabled ? textColor.a : 0.45)
    readonly property real diameter: knob * 0.72

    function toggle() {
        if (enabled)
            toggled(!checked)
    }

    implicitHeight: knob
    activeFocusOnTab: enabled
    Accessible.role: Accessible.CheckBox
    Accessible.name: text
    Accessible.checkable: true
    Accessible.checked: checked
    Accessible.onToggleAction: toggle()
    Keys.onSpacePressed: toggle()

    Behavior on mix {
        enabled: control.live
        NumberAnimation { duration: 250; easing.type: Easing.OutCubic }
    }

    Text {
        width: control.compact ? control.width - control.trackWidth - Math.round(8 * control.uiScale) : control.width
        height: control.height
        verticalAlignment: control.compact ? Text.AlignVCenter : Text.AlignTop
        text: control.text
        color: control.ink
        elide: Text.ElideRight
        font.family: control.fontFamily
        font.pixelSize: control.fontSize
    }

    Rectangle {
        id: track
        x: control.width - control.trackWidth
        y: control.trackTop
        width: control.trackWidth
        height: control.knob
        radius: control.knob / 2
        readonly property color mixed: Qt.rgba(control.offColor.r + (control.onColor.r - control.offColor.r) * control.mix, control.offColor.g + (control.onColor.g - control.offColor.g) * control.mix, control.offColor.b + (control.onColor.b - control.offColor.b) * control.mix, control.enabled ? 1 : 0.45)
        color: mixed

        Rectangle {
            readonly property real stretch: control.enhanced && control.mix > 0 && control.mix < 1 ? control.diameter * 1.6 * control.mix * (1 - control.mix) : 0
            x: control.knob * 0.14 + (control.trackWidth - control.knob) * control.mix - stretch * control.mix
            y: control.knob * 0.14
            width: control.diameter + stretch
            height: control.diameter
            radius: control.diameter / 2
            color: control.ink
        }
    }

    Rectangle {
        anchors.fill: parent
        anchors.margins: 0.5
        radius: 4
        color: "transparent"
        border.width: 1
        border.color: control.ink
        visible: control.activeFocus && (control.focusReason === Qt.TabFocusReason || control.focusReason === Qt.BacktabFocusReason)
    }

    MouseArea {
        anchors.fill: parent
        enabled: control.enabled
        onClicked: control.toggle()
    }
}
