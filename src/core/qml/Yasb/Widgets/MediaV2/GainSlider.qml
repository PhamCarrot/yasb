import QtQuick
import "mediav2.js" as MediaV2Logic

Item {
    id: slider

    property int index: 0
    property real gain: 0
    property real uiScale: 1
    property color grooveColor: "transparent"
    property color fillColor: "transparent"
    property color handleColor: "transparent"
    property color handleHoverColor: "transparent"
    property color handlePressedColor: "transparent"
    property bool pointerHeld: false
    property bool sliderDown: false
    property real grabOffset: 0
    property int repeatStep: 0
    property real clickY: 0
    readonly property bool held: pointerHeld || sliderDown

    signal pressed(int index)
    signal moved(int index, real gain)
    signal released(int index, real gain)

    readonly property int grooveWidth: MediaV2Logic.s(12, uiScale)
    readonly property int handleLength: MediaV2Logic.s(16, uiScale)
    readonly property int handleWidth: grooveWidth + 2 * MediaV2Logic.s(2, uiScale)
    readonly property real travel: Math.max(1, height - handleLength)
    readonly property real handleTop: (1 - (gain + 12) / 24) * travel
    readonly property real handleCenter: handleTop + handleLength / 2

    function gainAt(y: real): real {
        const raw = Math.round((1 - Math.max(0, Math.min(travel, y)) / travel) * 2400) - 1200
        return Math.max(-1200, Math.min(1200, raw)) / 100
    }

    function setGain(value: real) {
        const bounded = Math.max(-12, Math.min(12, value))
        if (bounded !== gain)
            moved(index, bounded)
    }

    function stepToward() {
        if (repeatStep === 0)
            return false
        if (repeatStep > 0 ? handleTop <= clickY : handleTop + handleLength >= clickY)
            return false
        setGain(Math.round(gain * 100 + repeatStep * 100) / 100)
        return true
    }

    function cancelInteraction() {
        pointerHeld = false
        sliderDown = false
        repeatStep = 0
        repeat.stop()
    }

    activeFocusOnTab: enabled
    Accessible.role: Accessible.Slider

    Keys.onPressed: event => {
        if (!enabled)
            return
        const steps = { [Qt.Key_Up]: 1, [Qt.Key_Right]: 1, [Qt.Key_PageUp]: 1, [Qt.Key_Down]: -1, [Qt.Key_Left]: -1, [Qt.Key_PageDown]: -1 }
        if (event.key in steps)
            setGain(Math.round(gain * 100 + steps[event.key] * 100) / 100)
        else if (event.key === Qt.Key_Home)
            setGain(-12)
        else if (event.key === Qt.Key_End)
            setGain(12)
        else
            return
        event.accepted = true
    }

    Rectangle {
        id: groove
        x: Math.round((slider.width - width) / 2)
        width: slider.grooveWidth
        height: slider.height
        radius: MediaV2Logic.s(6, slider.uiScale)
        color: slider.grooveColor
    }

    Rectangle {
        x: groove.x
        y: slider.handleCenter
        width: groove.width
        height: Math.max(0, slider.height - slider.handleCenter)
        radius: MediaV2Logic.s(6, slider.uiScale)
        color: slider.fillColor
    }

    Rectangle {
        id: handle
        x: Math.round((slider.width - width) / 2)
        y: slider.handleTop
        width: slider.handleWidth
        height: slider.handleLength
        radius: MediaV2Logic.s(8, slider.uiScale)
        color: slider.sliderDown ? slider.handlePressedColor : area.containsMouse && area.mouseY >= handle.y && area.mouseY <= handle.y + handle.height ? slider.handleHoverColor : slider.handleColor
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

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton
        enabled: slider.enabled
        onPressed: mouse => {
            slider.forceActiveFocus(Qt.MouseFocusReason)
            slider.pointerHeld = true
            slider.pressed(slider.index)
            if (mouse.y >= handle.y && mouse.y <= handle.y + handle.height) {
                slider.sliderDown = true
                slider.grabOffset = mouse.y - handle.y
                return
            }
            slider.clickY = mouse.y
            slider.repeatStep = mouse.y < handle.y ? 1 : -1
            slider.stepToward()
            repeat.interval = 500
            repeat.start()
        }
        onPositionChanged: mouse => {
            if (slider.sliderDown)
                slider.setGain(slider.gainAt(mouse.y - slider.grabOffset))
        }
        onReleased: {
            const wasHeld = slider.pointerHeld
            slider.cancelInteraction()
            if (wasHeld)
                slider.released(slider.index, slider.gain)
        }
        onCanceled: slider.cancelInteraction()
        onDoubleClicked: {
            slider.cancelInteraction()
            slider.setGain(0)
            slider.released(slider.index, 0)
        }
        onWheel: wheel => {
            const delta = Math.abs(wheel.angleDelta.x) > Math.abs(wheel.angleDelta.y) ? -wheel.angleDelta.x : wheel.angleDelta.y
            const steps = Math.trunc(delta / 120 * 3 * 100)
            if (steps !== 0)
                slider.setGain(Math.round(slider.gain * 100 + steps) / 100)
        }
    }
}
