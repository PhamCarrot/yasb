pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Shapes
import Yasb
import "easing.js" as Ease
import "mediav2.js" as MediaV2Logic

Item {
    id: page

    required property MediaEqualizer eq
    required property QtObject options
    required property QtObject colors
    property real uiScale: 1
    property real openScale: 1
    property int radius: 8
    property string fontFamily: ""
    property bool live: true
    property bool active: true
    property real adaptiveMix: eq.adaptive ? 1 : 0
    property var gains: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
    property var starts: []
    property var targets: [null, null, null, null, null, null, null, null, null, null]
    property real travelTime: 0
    property int travelTotal: 1
    property real phase: 1600
    property string effectMode: options.presetEffect
    readonly property var names: ["31", "63", "125", "250", "500", "1k", "2k", "4k", "8k", "16k"]
    readonly property var presetEntries: [
        { id: "Flat", label: qsTr("Flat") },
        { id: "Bass", label: qsTr("Bass") },
        { id: "Treble", label: qsTr("Treble") },
        { id: "Vocal", label: qsTr("Vocal") },
        { id: "Pop", label: qsTr("Pop") },
        { id: "Rock", label: qsTr("Rock") },
        { id: "Jazz", label: qsTr("Jazz") },
        { id: "Classic", label: qsTr("Classic") }
    ]
    readonly property real travelDuration: Math.max(1, options.motionDurationMs)
    readonly property int presetsHeight: 2 * MediaV2Logic.s(28, uiScale) + MediaV2Logic.s(7, uiScale)
    readonly property int bandsHeight: Math.max(MediaV2Logic.s(100, uiScale), Math.min(MediaV2Logic.s(155, uiScale), height - MediaV2Logic.s(9, uiScale) - presetsHeight))
    readonly property alias bandRow: bandRow
    readonly property alias presetsReveal: presets

    function column(index: int): Item {
        return columns.itemAt(index)
    }

    Behavior on adaptiveMix {
        enabled: page.live
        NumberAnimation { duration: 250; easing.type: Easing.OutCubic }
    }

    function slider(index: int): Item {
        const column = columns.itemAt(index)
        return column ? column.slider : null
    }

    function held(index: int): bool {
        const item = slider(index)
        return live && active && item !== null && item.sliderDown
    }

    function setGain(index: int, value: real) {
        const next = gains.slice()
        next[index] = value
        gains = next
    }

    function present(values: var, motion: bool) {
        if (motion && live && active) {
            move(values)
            return
        }
        const next = gains.slice()
        const nextTargets = targets.slice()
        for (let index = 0; index < 10; index++) {
            if (held(index))
                continue
            nextTargets[index] = null
            next[index] = Number(values[index])
        }
        targets = nextTargets
        gains = next
    }

    function move(values: var) {
        const bands = []
        for (let index = 0; index < 10; index++)
            if (!held(index))
                bands.push(index)
        if (travel.running && bands.every(index => targets[index] === Number(values[index])))
            return
        travel.stop()
        targets = values.map((value, index) => bands.includes(index) ? Number(value) : null)
        starts = gains.slice()
        travelTotal = Math.max(1, Math.round(travelDuration))
        travelTime = 0
        travel.duration = travelTotal
        travel.start()
    }

    function release(index: int) {
        const next = targets.slice()
        next[index] = null
        targets = next
    }

    function settle() {
        travel.stop()
        const next = gains.slice()
        for (let index = 0; index < 10; index++)
            if (targets[index] !== null)
                next[index] = targets[index]
        gains = next
    }

    function trigger() {
        effectMotion.stop()
        const mode = options.presetEffect
        effectMode = mode
        phase = 0
        const duration = Ease.EFFECT_DURATIONS[mode] ?? 0
        if (duration <= 0) {
            phase = 1600
            return
        }
        effectMotion.duration = duration
        effectMotion.start()
    }

    function cancelInteractions() {
        for (let index = 0; index < 10; index++)
            slider(index)?.cancelInteraction()
    }

    onTravelTimeChanged: {
        const next = gains.slice()
        for (let index = 0; index < 10; index++) {
            const target = targets[index]
            if (target === null || target === undefined)
                continue
            const progress = travelTime / travelDuration
            const start = starts[index]
            next[index] = progress >= 1 ? target : start + (target - start) * Ease.outQuart(progress)
        }
        gains = next
    }
    onLiveChanged: if (!live) {
        effectMotion.stop()
        phase = 1600
        settle()
    }

    NumberAnimation {
        id: travel
        target: page
        property: "travelTime"
        from: 0
        to: page.travelTotal
    }

    NumberAnimation {
        id: effectMotion
        target: page
        property: "phase"
        from: 0
        to: 1600
    }

    Item {
        id: body
        anchors.fill: parent
        opacity: 1 - 0.7 * page.adaptiveMix

        Shape {
            id: eqCurve
            objectName: "mediaV2EqCurve"
            x: bandRow.x
            y: bandRow.y
            width: bandRow.width
            height: bandRow.height
            visible: page.options.showCurve && width > 0 && height > 0
            preferredRendererType: Shape.CurveRenderer
            readonly property real zeroY: {
                const s0 = page.slider(0)
                return s0 ? s0.y + s0.handleLength / 2 + s0.travel / 2 : height / 2
            }

            function bandX(index: int): real {
                return (index + 0.5) * (width / 10)
            }

            function bandY(index: int): real {
                const s = page.slider(index)
                return s ? s.y + s.handleCenter : (1 - (page.gains[index] + 12) / 24) * height
            }

            ShapePath {
                strokeWidth: -1
                fillColor: Qt.rgba(page.colors.eqCurve.r, page.colors.eqCurve.g, page.colors.eqCurve.b, 0.14)
                PathMove { x: eqCurve.bandX(0); y: eqCurve.bandY(0) }
                PathCurve { x: eqCurve.bandX(1); y: eqCurve.bandY(1) }
                PathCurve { x: eqCurve.bandX(2); y: eqCurve.bandY(2) }
                PathCurve { x: eqCurve.bandX(3); y: eqCurve.bandY(3) }
                PathCurve { x: eqCurve.bandX(4); y: eqCurve.bandY(4) }
                PathCurve { x: eqCurve.bandX(5); y: eqCurve.bandY(5) }
                PathCurve { x: eqCurve.bandX(6); y: eqCurve.bandY(6) }
                PathCurve { x: eqCurve.bandX(7); y: eqCurve.bandY(7) }
                PathCurve { x: eqCurve.bandX(8); y: eqCurve.bandY(8) }
                PathCurve { x: eqCurve.bandX(9); y: eqCurve.bandY(9) }
                PathLine { x: eqCurve.bandX(9); y: eqCurve.zeroY }
                PathLine { x: eqCurve.bandX(0); y: eqCurve.zeroY }
                PathLine { x: eqCurve.bandX(0); y: eqCurve.bandY(0) }
            }

            ShapePath {
                fillColor: "transparent"
                strokeColor: page.colors.eqCurve
                strokeWidth: MediaV2Logic.s(2, page.uiScale)
                capStyle: ShapePath.RoundCap
                joinStyle: ShapePath.RoundJoin
                PathMove { x: eqCurve.bandX(0); y: eqCurve.bandY(0) }
                PathCurve { x: eqCurve.bandX(1); y: eqCurve.bandY(1) }
                PathCurve { x: eqCurve.bandX(2); y: eqCurve.bandY(2) }
                PathCurve { x: eqCurve.bandX(3); y: eqCurve.bandY(3) }
                PathCurve { x: eqCurve.bandX(4); y: eqCurve.bandY(4) }
                PathCurve { x: eqCurve.bandX(5); y: eqCurve.bandY(5) }
                PathCurve { x: eqCurve.bandX(6); y: eqCurve.bandY(6) }
                PathCurve { x: eqCurve.bandX(7); y: eqCurve.bandY(7) }
                PathCurve { x: eqCurve.bandX(8); y: eqCurve.bandY(8) }
                PathCurve { x: eqCurve.bandX(9); y: eqCurve.bandY(9) }
            }
        }

        Row {
            id: bandRow
            width: parent.width
            height: page.bandsHeight

            Repeater {
                id: columns
                model: 10

                RevealItem {
                    id: column
                    required property int index
                    readonly property alias slider: gain
                    objectName: "mediaV2EqColumn_" + page.names[index]
                    width: bandRow.width / 10
                    height: bandRow.height
                    delay: 430
                    duration: 860
                    offsetY: MediaV2Logic.s(25 + 7 * index, page.uiScale)
                    easingType: Easing.OutExpo
                    speedScale: page.openScale

                    GainSlider {
                        id: gain
                        objectName: "mediaV2EqBand_" + page.names[column.index]
                        index: column.index
                        x: Math.floor((column.width - width) / 2)
                        width: MediaV2Logic.s(32, page.uiScale)
                        height: column.height - MediaV2Logic.s(4, page.uiScale) - label.height
                        uiScale: page.uiScale
                        gain: page.gains[column.index]
                        enabled: page.eq.editable
                        grooveColor: page.colors.eqGroove
                        fillColor: page.colors.eqFill
                        handleColor: page.colors.eqHandle
                        handleHoverColor: page.colors.eqHandleHover
                        handlePressedColor: page.colors.eqHandlePressed
                        Accessible.name: qsTr("%1 Hz equalizer gain").arg(page.names[column.index])
                        onHeldChanged: page.eq.setHeld(index, held)
                        onPressed: index => page.release(index)
                        onMoved: (index, value) => {
                            if (!page.active)
                                return
                            page.release(index)
                            page.setGain(index, value)
                            page.eq.editBand(index, value, sliderDown)
                        }
                        onReleased: (index, value) => {
                            if (!page.active)
                                return
                            page.setGain(index, page.eq.releaseBand(index, value))
                        }
                    }

                    Text {
                        id: label
                        y: column.height - height
                        width: column.width
                        horizontalAlignment: Text.AlignHCenter
                        text: gain.held ? (gain.gain > 0 ? "+" : gain.gain < 0 ? "\u2212" : "") + Math.abs(gain.gain).toFixed(1) : page.names[column.index]
                        color: page.colors.eqLabel
                        font.family: page.fontFamily
                        font.pixelSize: MediaV2Logic.s(9.5, page.uiScale)
                    }
                }
            }
        }

        RevealItem {
            id: presets
            objectName: "mediaV2Presets"
            y: bandRow.height + MediaV2Logic.s(9, page.uiScale)
            width: parent.width
            height: page.presetsHeight
            delay: 550
            duration: 810
            offsetY: MediaV2Logic.s(18, page.uiScale)
            back: true
            speedScale: page.openScale

            Grid {
                columns: 4
                rowSpacing: MediaV2Logic.s(7, page.uiScale)
                columnSpacing: MediaV2Logic.s(8, page.uiScale)

                Repeater {
                    model: page.presetEntries

                    PresetButton {
                        required property var modelData
                        objectName: "mediaV2Preset_" + modelData.id
                        width: (presets.width - 3 * MediaV2Logic.s(8, page.uiScale)) / 4
                        height: MediaV2Logic.s(28, page.uiScale)
                        text: modelData.label
                        checked: page.eq.caption === modelData.id
                        enabled: page.eq.editable
                        onClicked: page.eq.selectPreset(modelData.id)
                    }
                }
            }
        }
    }

    Text {
        objectName: "mediaV2AdaptiveOverlay"
        anchors.fill: parent
        visible: page.active && page.live && page.adaptiveMix > 0.01
        opacity: page.adaptiveMix
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        text: qsTr("Adapting to your sound")
        color: page.colors.adaptiveText
        font.family: page.fontFamily
        font.pixelSize: MediaV2Logic.s(18, page.uiScale)
        font.bold: true

        MouseArea {
            anchors.fill: parent
            hoverEnabled: true
            onWheel: wheel => wheel.accepted = true
        }
    }

    component PresetButton: Rectangle {
        id: button
        property string text
        property bool checked: false
        signal clicked
        radius: page.radius
        color: checked ? page.colors.presetChecked : area.pressed ? page.colors.presetPressed : area.containsMouse ? page.colors.presetHover : page.colors.presetBackground
        activeFocusOnTab: enabled
        Accessible.role: Accessible.Button
        Accessible.name: text
        Accessible.checkable: true
        Accessible.checked: checked
        Keys.onSpacePressed: if (enabled) clicked()

        Text {
            anchors.centerIn: parent
            text: button.text
            color: button.checked ? page.colors.presetCheckedText : area.pressed || area.containsMouse ? page.colors.presetHoverText : page.colors.presetText
            font.family: page.fontFamily
            font.pixelSize: MediaV2Logic.s(11.5, page.uiScale)
        }

        MouseArea {
            id: area
            anchors.fill: parent
            hoverEnabled: true
            enabled: button.enabled
            onClicked: button.clicked()
        }
    }
}
