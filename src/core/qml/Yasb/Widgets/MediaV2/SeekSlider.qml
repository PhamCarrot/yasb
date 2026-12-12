import QtQuick
import "mediav2.js" as MediaV2Logic

Item {
    id: slider

    property real uiScale: 1
    property int smoothingMs: 250
    property bool showHandle: true
    property bool playing: false
    property bool live: visible
    property color trackColor: "transparent"
    property color fillColor: "transparent"
    property color handleColor: "transparent"
    property color disabledColor: "transparent"

    signal interactionStarted
    signal previewChanged(real fraction)
    signal seekRequested(real fraction)

    readonly property int maximum: 10000
    readonly property int handleSize: Math.max(10, Math.round(17 * uiScale))
    readonly property int trackHeight: Math.max(4, Math.round(9 * uiScale))
    readonly property real trackBaseline: 38.1 * uiScale
    property bool dragging: false
    property bool hovered: false
    property int sliderPosition: 0
    property int value: 0
    property real pending: -1
    property real deadline: 0
    property real lastProgress: 0
    property real visualProgress: 0
    property real wavePhase: 0
    property real waveAmplitude: playing ? 1 : 0
    property real waveOpacity: playing || hovered || dragging ? 1 : 0.55
    property real handleScale: dragging ? 1.25 : hovered ? 1.15 : 1
    property real handleTint: hovered || dragging ? 1 : 0
    readonly property bool interacting: dragging

    Behavior on waveAmplitude {
        enabled: slider.live
        NumberAnimation { duration: 600; easing.type: Easing.OutQuad }
    }
    Behavior on waveOpacity {
        enabled: slider.live
        NumberAnimation { duration: 400; easing.type: Easing.OutQuad }
    }
    Behavior on handleScale {
        enabled: slider.live && slider.showHandle
        NumberAnimation { duration: 150; easing.type: Easing.OutBack }
    }
    Behavior on handleTint {
        enabled: slider.live && slider.showHandle
        NumberAnimation { duration: 150 }
    }

    function setProgress(progress: real, reset: bool, velocity: real) {
        const target = MediaV2Logic.clamp(progress || 0, 0, 1)
        lastProgress = target
        if (dragging)
            return
        if (pending >= 0) {
            if (Date.now() < deadline && Math.abs(target - pending) > 0.015)
                return
            pending = -1
            seekTimeout.stop()
        }
        if (live && !reset && smoothingMs > 0) {
            progressMotion.stop()
            progressMotion.from = visualProgress
            progressMotion.to = MediaV2Logic.clamp(target + velocity * smoothingMs / 1000, 0, 1)
            progressMotion.duration = smoothingMs
            progressMotion.start()
        } else {
            progressMotion.stop()
            visualProgress = target
        }
    }

    function cancelInteraction() {
        progressMotion.stop()
        seekTimeout.stop()
        dragging = false
        pending = -1
    }

    function begin() {
        cancelInteraction()
        interactionStarted()
    }

    function commit(fraction: real) {
        pending = fraction
        deadline = Date.now() + 1000
        seekTimeout.restart()
        seekRequested(fraction)
    }

    function rejectSeek() {
        seekTimeout.stop()
        pending = -1
        setProgress(lastProgress, false, 0)
    }

    function pointAt(x: real) {
        const fraction = MediaV2Logic.clamp((x - handleSize / 2) / Math.max(1, width - handleSize), 0, 1)
        sliderPosition = Math.round(fraction * maximum)
        visualProgress = sliderPosition / maximum
        previewChanged(sliderPosition / maximum)
    }

    function step(amount: int, absolute: bool): bool {
        if (!enabled)
            return false
        begin()
        value = Math.max(0, Math.min(maximum, absolute ? amount : value + amount))
        visualProgress = value / maximum
        previewChanged(value / maximum)
        commit(value / maximum)
        return true
    }

    implicitHeight: Math.round(50 * uiScale)
    activeFocusOnTab: enabled
    Accessible.role: Accessible.Slider
    Accessible.name: qsTr("Playback position")

    onVisualProgressChanged: {
        value = Math.round(MediaV2Logic.clamp(visualProgress, 0, 1) * maximum)
    }
    onEnabledChanged: {
        if (!enabled)
            cancelInteraction()
    }
    onLiveChanged: {
        if (live)
            return
        hovered = false
        cancelInteraction()
        visualProgress = lastProgress
    }

    Keys.onPressed: event => {
        const add = event.key === Qt.Key_Right || event.key === Qt.Key_Up
        const sub = event.key === Qt.Key_Left || event.key === Qt.Key_Down
        let handled = false
        if (add || sub)
            handled = step(add ? 100 : -100, false)
        else if (event.key === Qt.Key_PageUp || event.key === Qt.Key_PageDown)
            handled = step(event.key === Qt.Key_PageUp ? 1000 : -1000, false)
        else if (event.key === Qt.Key_Home || event.key === Qt.Key_End)
            handled = step(event.key === Qt.Key_End ? maximum : 0, true)
        event.accepted = handled
    }

    NumberAnimation {
        id: progressMotion
        target: slider
        property: "visualProgress"
        easing.type: Easing.Linear
    }

    NumberAnimation {
        id: waveClock
        target: slider
        property: "wavePhase"
        from: 0
        to: 20 * Math.PI
        duration: 30000
        loops: Animation.Infinite
        running: true
        paused: !(slider.live && (slider.playing || slider.waveAmplitude > 0.001))
    }

    Timer {
        id: seekTimeout
        interval: 1000
        onTriggered: slider.rejectSeek()
    }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton
        onContainsMouseChanged: slider.hovered = containsMouse
        onPressed: mouse => {
            if (!slider.enabled) {
                mouse.accepted = false
                return
            }
            slider.forceActiveFocus(Qt.MouseFocusReason)
            slider.begin()
            slider.dragging = true
            slider.pointAt(mouse.x)
        }
        onPositionChanged: mouse => {
            if (slider.dragging)
                slider.pointAt(mouse.x)
        }
        onReleased: mouse => {
            if (!slider.dragging)
                return
            slider.pointAt(mouse.x)
            const fraction = slider.sliderPosition / slider.maximum
            slider.value = slider.sliderPosition
            slider.cancelInteraction()
            slider.commit(fraction)
        }
        onCanceled: slider.cancelInteraction()
        onWheel: wheel => {
            if (!slider.enabled) {
                wheel.accepted = false
                return
            }
            const delta = Math.abs(wheel.angleDelta.x) > Math.abs(wheel.angleDelta.y) ? -wheel.angleDelta.x : wheel.angleDelta.y
            slider.step(Math.trunc(delta / 120 * 3 * 100), false)
        }
    }

    ShaderEffect {
        objectName: "mediaV2SeekShader"
        anchors.fill: parent
        readonly property color trackColor: slider.trackColor
        readonly property color fillColor: slider.enabled ? slider.fillColor : slider.disabledColor
        readonly property color handleColor: slider.enabled ? slider.handleColor : slider.disabledColor
        readonly property vector4d geom: Qt.vector4d(width, height, slider.uiScale, slider.showHandle ? 1 : 0)
        readonly property real leftPad: slider.handleSize / 2
        readonly property real usableSpan: Math.max(1, width - slider.handleSize)
        readonly property real topPos: Math.max(0, slider.trackBaseline - slider.trackHeight / 2)
        readonly property vector4d trackGeom: Qt.vector4d(leftPad, topPos, usableSpan, slider.trackHeight)
        readonly property real progress: MediaV2Logic.clamp(slider.dragging ? slider.sliderPosition / slider.maximum : slider.visualProgress, 0, 1)
        readonly property vector4d waveParams: Qt.vector4d(progress, slider.waveAmplitude, slider.wavePhase, slider.waveOpacity)
        readonly property vector4d handleGeom: Qt.vector4d(slider.handleSize, slider.trackBaseline, slider.handleScale, slider.handleTint)
        fragmentShader: Qt.resolvedUrl("shaders/seek_wave.frag.qsb")
    }
}
