import QtQuick
import "mediav2.js" as MediaV2Logic

Item {
    id: effects

    objectName: "mediaV2EqualizerEffects"
    required property Item equalizerPage
    required property color accentColor
    property real uiScale: 1
    property real effectRadius: 0
    property bool live: true
    property bool pageVisible: true
    readonly property real phase: equalizerPage.phase
    readonly property var shaderData: live && pageVisible && phase < 1600 ? captureShaderData(phase, width, height) : null

    visible: live && pageVisible && phase < 1600

    function modeId(mode: string): int {
        return mode === "lightning" ? 6 : 0
    }

    function captureShaderData(currentPhase: real, itemWidth: real, itemHeight: real): var {
        const list = bands()
        if (list.length < 10)
            return null
        const pageOrigin = equalizerPage.mapToItem(effects, 0, 0)
        const room = MediaV2Logic.s(52, effects.uiScale)
        const left = Math.max(0, pageOrigin.x - room)
        const top = Math.max(0, pageOrigin.y - room)
        const areaW = Math.min(itemWidth, pageOrigin.x + equalizerPage.width + room) - left
        const areaH = Math.min(itemHeight, pageOrigin.y + equalizerPage.height + room) - top
        const colW = list[1].x - list[0].x
        const col0X = list[0].x + list[0].width * 0.5 - colW * 0.5
        return {
            areaRect: Qt.vector4d(left, top, Math.max(0, areaW), Math.max(0, areaH)),
            bandGeom: Qt.vector4d(col0X, list[0].y, colW, list[0].width),
            animParams: Qt.vector4d(currentPhase / 1600, modeId(equalizerPage.effectMode), list[0].grooveWidth, list[0].height),
            tops0: Qt.vector4d(list[0].top, list[1].top, list[2].top, list[3].top),
            tops1: Qt.vector4d(list[4].top, list[5].top, list[6].top, list[7].top),
            tops2: Qt.vector4d(list[8].top, list[9].top, 0, 0),
            gains0: Qt.vector4d(list[0].gain, list[1].gain, list[2].gain, list[3].gain),
            gains1: Qt.vector4d(list[4].gain, list[5].gain, list[6].gain, list[7].gain),
            gains2: Qt.vector4d(list[8].gain, list[9].gain, 0, 0)
        }
    }

    function bands() {
        const result = []
        for (let index = 0; index < 10; index++) {
            const item = equalizerPage.slider(index)
            if (!item)
                continue
            const origin = item.mapToItem(effects, 0, 0)
            const grooveX = origin.x + Math.round((item.width - item.grooveWidth) / 2)
            result.push({
                index: index,
                x: origin.x,
                y: origin.y,
                width: item.width,
                height: item.height,
                grooveX: grooveX,
                grooveWidth: item.grooveWidth,
                top: origin.y + item.handleCenter,
                bottom: origin.y + item.height,
                gain: item.gain
            })
        }
        return result
    }

    Loader {
        anchors.fill: parent
        active: effects.shaderData !== null
        visible: active

        sourceComponent: ShaderEffect {
            readonly property color accentColor: effects.accentColor
            readonly property vector4d geom: Qt.vector4d(width, height, effects.effectRadius, effects.uiScale)
            readonly property vector4d areaRect: effects.shaderData ? effects.shaderData.areaRect : Qt.vector4d(0, 0, 0, 0)
            readonly property vector4d bandGeom: effects.shaderData ? effects.shaderData.bandGeom : Qt.vector4d(0, 0, 0, 0)
            readonly property vector4d animParams: effects.shaderData ? effects.shaderData.animParams : Qt.vector4d(0, 0, 0, 0)
            readonly property vector4d tops0: effects.shaderData ? effects.shaderData.tops0 : Qt.vector4d(0, 0, 0, 0)
            readonly property vector4d tops1: effects.shaderData ? effects.shaderData.tops1 : Qt.vector4d(0, 0, 0, 0)
            readonly property vector4d tops2: effects.shaderData ? effects.shaderData.tops2 : Qt.vector4d(0, 0, 0, 0)
            readonly property vector4d gains0: effects.shaderData ? effects.shaderData.gains0 : Qt.vector4d(0, 0, 0, 0)
            readonly property vector4d gains1: effects.shaderData ? effects.shaderData.gains1 : Qt.vector4d(0, 0, 0, 0)
            readonly property vector4d gains2: effects.shaderData ? effects.shaderData.gains2 : Qt.vector4d(0, 0, 0, 0)
            fragmentShader: Qt.resolvedUrl("shaders/eq_effects.frag.qsb")
        }
    }
}
