pragma ComponentBehavior: Bound

import QtQuick
import "easing.js" as Ease

Item {
    id: border

    required property QtObject options
    property real uiScale: 1
    property real radius: 8
    property bool live: true
    property var artworkPalette: [options.firstColor, options.secondColor, options.thirdColor]
    property var fromColors: [options.firstColor, options.secondColor, options.thirdColor]
    property var toColors: [options.firstColor, options.secondColor, options.thirdColor]
    property real paletteProgress: 1
    property real started: 0
    property real elapsed: 0
    readonly property real strokeWidth: 3 * uiScale
    readonly property real rotationAngle: (elapsed % Math.max(0.001, options.rotationDuration)) / Math.max(0.001, options.rotationDuration) * 360
    readonly property real charge: Ease.outCubic(Math.min(1, elapsed / Math.max(0.001, options.chargeDuration)))
    readonly property real blend: paletteProgress < 0.5 ? 2 * paletteProgress * paletteProgress : 1 - Math.pow(-2 * paletteProgress + 2, 2) / 2
    readonly property var colors: [0, 1, 2].map(index => Qt.rgba(
        fromColors[index].r + (toColors[index].r - fromColors[index].r) * blend,
        fromColors[index].g + (toColors[index].g - fromColors[index].g) * blend,
        fromColors[index].b + (toColors[index].b - fromColors[index].b) * blend,
        fromColors[index].a + (toColors[index].a - fromColors[index].a) * blend))
    readonly property bool running: live && options.animated

    onArtworkPaletteChanged: {
        if (!options.artworkColors || !artworkPalette || artworkPalette.length < 3)
            return
        fromColors = colors
        toColors = artworkPalette.slice(0, 3).map(value => Qt.color(value))
        paletteMotion.restart()
    }
    onRunningChanged: if (running) {
        started = Date.now()
        elapsed = 0
    }

    NumberAnimation {
        id: paletteMotion
        target: border
        property: "paletteProgress"
        from: 0
        to: 1
        duration: 800
    }

    FrameAnimation {
        running: border.running
        onTriggered: border.elapsed = (Date.now() - border.started) / 1000
    }

    ShaderEffect {
        objectName: "mediaV2BorderRing"
        anchors.fill: parent
        visible: border.running
        readonly property color c0: border.colors[0]
        readonly property color c1: border.colors[1]
        readonly property color c2: border.colors[2]
        readonly property vector4d geom: Qt.vector4d(width, height, border.radius, border.strokeWidth)
        readonly property real rotationRad: -border.rotationAngle * Math.PI / 180
        readonly property real charge: border.charge
        fragmentShader: Qt.resolvedUrl("shaders/border_ring.frag.qsb")
    }
}
