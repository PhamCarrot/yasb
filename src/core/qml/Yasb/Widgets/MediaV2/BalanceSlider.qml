import QtQuick
import "mediav2.js" as MediaV2Logic

Item {
    id: slider

    property real value: 0
    property real uiScale: 1
    property bool live: true
    property bool pressed: false
    property real grabOffset: 0
    property bool dragging: false
    property int repeatStep: 0
    property real clickX: 0
    property color grooveColor: "transparent"
    property color handleColor: "transparent"
    property color handleDisabledColor: "transparent"
    property color fillColor: "transparent"
    property real zoom: dragging ? 1.25 : area.containsMouse && enabled ? 1.12 : 1
    signal moved(real value)

    readonly property real handleLeft: (Math.max(-100, Math.min(100, value)) + 100) / 200 * travel
    readonly property real thumb: handleLeft + handleSize / 2
    readonly property int grooveHeight: MediaV2Logic.s(14, uiScale)
    readonly property int handleSize: MediaV2Logic.s(22, uiScale)
    readonly property real travel: Math.max(1, width - handleSize)

    function valueAt(x: real): int {
        return Math.round(Math.max(0, Math.min(travel, x)) / travel * 200) - 100
    }

    function emitValue(next: int) {
        const bounded = Math.max(-100, Math.min(100, next))
        if (bounded !== Math.round(value))
            moved(bounded)
    }

    function stepToward() {
        if (repeatStep === 0 || (repeatStep > 0 ? handleLeft + handleSize >= clickX : handleLeft <= clickX))
            return false
        emitValue(Math.round(value) + repeatStep)
        return true
    }

    function cancelInteraction() {
        pressed = false
        dragging = false
        repeatStep = 0
        repeat.stop()
    }

    Timer {
        id: repeat
        interval: 500
        repeat: true
        onTriggered: {
            interval = 50
            if (!slider.stepToward())
                stop()
        }
    }

    activeFocusOnTab: enabled
    Accessible.role: Accessible.Slider

    Behavior on zoom {
        enabled: slider.live
        NumberAnimation { duration: 150; easing.type: Easing.OutCubic }
    }

    Keys.onPressed: event => {
        if (!enabled)
            return
        const steps = { [Qt.Key_Right]: 1, [Qt.Key_Up]: 1, [Qt.Key_Left]: -1, [Qt.Key_Down]: -1, [Qt.Key_PageUp]: 10, [Qt.Key_PageDown]: -10 }
        if (event.key in steps)
            emitValue(Math.round(value) + steps[event.key])
        else if (event.key === Qt.Key_Home)
            emitValue(-100)
        else if (event.key === Qt.Key_End)
            emitValue(100)
        else
            return
        event.accepted = true
    }

    Rectangle {
        id: groove
        y: Math.round((slider.height - height) / 2)
        width: slider.width
        height: slider.grooveHeight
        radius: MediaV2Logic.s(7, slider.uiScale)
        color: slider.grooveColor
        clip: true

        Rectangle {
            visible: Math.round(slider.value) !== 0
            x: Math.min(groove.width / 2, slider.thumb)
            width: Math.abs(slider.thumb - groove.width / 2)
            height: groove.height
            color: Qt.rgba(slider.fillColor.r, slider.fillColor.g, slider.fillColor.b, 0.65)
        }
    }

    Rectangle {
        x: slider.handleLeft
        y: Math.round((slider.height - height) / 2)
        width: slider.handleSize
        height: slider.handleSize
        radius: MediaV2Logic.s(11, slider.uiScale)
        scale: slider.zoom
        color: slider.enabled ? slider.handleColor : slider.handleDisabledColor
    }

    Rectangle {
        anchors.fill: parent
        anchors.margins: 1
        radius: 5
        color: "transparent"
        border.width: 1
        border.color: slider.fillColor
        visible: slider.activeFocus && (slider.focusReason === Qt.TabFocusReason || slider.focusReason === Qt.BacktabFocusReason)
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        enabled: slider.enabled
        onPressed: mouse => {
            slider.forceActiveFocus(Qt.MouseFocusReason)
            slider.pressed = true
            if (mouse.x >= slider.handleLeft && mouse.x <= slider.handleLeft + slider.handleSize) {
                slider.dragging = true
                slider.grabOffset = mouse.x - slider.handleLeft
                return
            }
            slider.clickX = mouse.x
            slider.repeatStep = mouse.x > slider.handleLeft ? 10 : -10
            slider.stepToward()
            repeat.interval = 500
            repeat.start()
        }
        onPositionChanged: mouse => {
            if (slider.dragging)
                slider.emitValue(slider.valueAt(mouse.x - slider.grabOffset))
        }
        onReleased: slider.cancelInteraction()
        onCanceled: slider.cancelInteraction()
        onWheel: wheel => {
            const delta = Math.abs(wheel.angleDelta.x) > Math.abs(wheel.angleDelta.y) ? -wheel.angleDelta.x : wheel.angleDelta.y
            const steps = Math.trunc(delta / 120 * 3)
            if (steps !== 0)
                slider.emitValue(Math.round(slider.value) + steps)
        }
    }
}
