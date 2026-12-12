pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Effects
import Yasb

Item {
    id: surface

    required property QtObject options
    property color baseColor: "transparent"
    property color firstOrbColor: "transparent"
    property color secondOrbColor: "transparent"
    property bool dark: true
    property real radius: 0
    property string artwork: ""
    property string identity: ""
    property bool hasMedia: false
    property bool playing: false
    property bool live: true
    property bool extractPalette: false
    property string previous: ""
    property string current: ""
    property string shownIdentity: ""
    property real mix: 1
    property real phase: 0
    property real orbitStart: 0
    readonly property alias artworkPalette: background.palette
    readonly property alias adaptiveTitleColor: background.adaptiveTitleColor
    readonly property alias adaptiveSecondaryColor: background.adaptiveSecondaryColor
    readonly property alias adaptiveAccentColor: background.adaptiveAccentColor
    readonly property color resolvedColor: colorMode && options.color !== "" ? options.color : baseColor
    readonly property string resolvedColorHex: resolvedColor.a > 0 ? resolvedColor.toString() : palette.window.toString()
    readonly property bool colorMode: options.mode === "color"
    readonly property int blurTexWidth: 192
    readonly property int blurTexHeight: Math.max(1, Math.round(192 * height / Math.max(1, width)))
    readonly property real blurAmount: Math.min(1, Math.max(0, options.blurRadius) / 18)
    readonly property bool blurLive: mix < 1 || prevImg.status === Image.Loading || currImg.status === Image.Loading
    readonly property real ambientScale: dark ? 1 : 0.7
    readonly property real ambientTarget: colorMode || !options.ambientMotion || !hasMedia ? 0 : (playing ? 0.025 : Math.max(0, Math.min(0.08, options.ambientPausedOpacity))) * ambientScale
    property real ambientOpacity: ambientTarget

    function refreshBlur() {
        if (blurAmount > 0)
            Qt.callLater(() => { if (cachedArt) cachedArt.scheduleUpdate() })
    }

    onBlurLiveChanged: if (!blurLive) refreshBlur()
    onBlurAmountChanged: refreshBlur()
    onCurrentChanged: refreshBlur()
    onWidthChanged: refreshBlur()
    onHeightChanged: refreshBlur()

    Behavior on ambientOpacity {
        enabled: surface.live
        NumberAnimation { duration: 800; easing.type: Easing.InOutQuad }
    }

    function install() {
        previous = current
        current = background.source
        fade.stop()
        mix = 0
        fade.start()
    }

    onIdentityChanged: {
        if (identity === shownIdentity)
            return
        shownIdentity = identity
        if (options.mode === "album_art") {
            fade.stop()
            previous = ""
            current = ""
            mix = 1
            Qt.callLater(() => {
                if (surface && background.ready && background.source !== "" && surface.current === "")
                    surface.install()
            })
        }
    }
    onMixChanged: if (mix >= 1) previous = ""

    MediaBackground {
        id: background
        mode: surface.options.mode
        image: surface.options.image
        artwork: surface.artwork
        active: surface.live
        extractPalette: surface.extractPalette
        backgroundColor: surface.resolvedColorHex
        onChanged: if (ready && source !== surface.current) surface.install()
        Component.onDestruction: shutdown()
    }

    NumberAnimation {
        id: fade
        target: surface
        property: "mix"
        from: 0
        to: 1
        duration: 800
        easing.type: Easing.InOutQuad
    }

    Timer {
        interval: Math.round(1000 / 12)
        repeat: true
        running: surface.live && !surface.colorMode && surface.options.ambientMotion && surface.hasMedia && surface.playing
        onRunningChanged: if (running) {
            surface.orbitStart = Date.now()
            surface.phase = 0
        }
        onTriggered: surface.phase = (Date.now() - surface.orbitStart) / 1000 * 2 * Math.PI / 90
    }

    Rectangle {
        anchors.fill: parent
        radius: surface.radius
        color: surface.baseColor
    }

    Rectangle {
        anchors.fill: parent
        radius: surface.radius
        visible: surface.colorMode && surface.options.color !== ""
        color: surface.options.color !== "" ? surface.options.color : "transparent"
    }

    Item {
        id: artRaw
        width: surface.blurTexWidth
        height: surface.blurTexHeight
        visible: false
        layer.enabled: surface.blurAmount > 0 && (surface.current !== "" || surface.previous !== "")
        layer.textureSize: Qt.size(surface.blurTexWidth, surface.blurTexHeight)

        Image {
            id: prevImg
            anchors.fill: parent
            source: surface.previous
            visible: surface.previous !== "" && surface.mix < 1
            opacity: (1 - surface.mix) * surface.options.imageOpacity
            sourceSize: Qt.size(surface.blurTexWidth, surface.blurTexHeight)
            fillMode: Image.PreserveAspectCrop
            smooth: true
            asynchronous: true
            onStatusChanged: if (status === Image.Ready) surface.refreshBlur()
        }

        Image {
            id: currImg
            anchors.fill: parent
            source: surface.current
            visible: surface.current !== ""
            opacity: surface.mix * surface.options.imageOpacity
            sourceSize: Qt.size(surface.blurTexWidth, surface.blurTexHeight)
            fillMode: Image.PreserveAspectCrop
            smooth: true
            asynchronous: true
            onStatusChanged: if (status === Image.Ready) surface.refreshBlur()
        }
    }

    Item {
        id: blurHost
        width: surface.blurTexWidth
        height: surface.blurTexHeight
        visible: surface.blurAmount > 0 && (surface.current !== "" || surface.previous !== "")

        MultiEffect {
            anchors.fill: parent
            source: artRaw
            blurEnabled: true
            blurMax: 48
            blur: surface.blurAmount
            autoPaddingEnabled: false
        }
    }

    Item {
        id: layer
        objectName: "mediaV2SurfaceArt"
        anchors.fill: parent
        visible: !surface.colorMode
        layer.enabled: visible
        layer.effect: MultiEffect {
            maskEnabled: true
            maskSource: mask
            maskThresholdMin: 0.5
            maskSpreadAtMin: 1
        }

        Image {
            anchors.fill: parent
            source: surface.blurAmount <= 0 ? surface.previous : ""
            visible: surface.blurAmount <= 0 && surface.previous !== "" && surface.mix < 1
            opacity: (1 - surface.mix) * surface.options.imageOpacity
            fillMode: Image.PreserveAspectCrop
            smooth: true
            asynchronous: true
        }

        Image {
            anchors.fill: parent
            source: surface.blurAmount <= 0 ? surface.current : ""
            visible: surface.blurAmount <= 0 && surface.current !== ""
            opacity: surface.mix * surface.options.imageOpacity
            fillMode: Image.PreserveAspectCrop
            smooth: true
            asynchronous: true
        }

        ShaderEffectSource {
            id: cachedArt
            anchors.fill: parent
            visible: surface.blurAmount > 0 && (surface.current !== "" || surface.previous !== "")
            sourceItem: blurHost
            hideSource: true
            live: surface.blurLive
            textureSize: Qt.size(surface.blurTexWidth, surface.blurTexHeight)
            smooth: true
        }

        Rectangle {
            anchors.fill: parent
            visible: surface.current !== "" || surface.previous !== ""
            gradient: Gradient {
                GradientStop { position: 0; color: surface.options.overlayTop }
                GradientStop { position: 0.5; color: surface.options.overlayMiddle }
                GradientStop { position: 1; color: surface.options.overlayBottom }
            }
        }

        Repeater {
            model: [[0.8, surface.firstOrbColor], [0.9, surface.secondOrbColor]]

            Rectangle {
                required property var modelData
                required property int index
                readonly property real scaleFactor: surface.width / 619
                readonly property real dx: index === 0 ? Math.cos(surface.phase * 2) * 150 : Math.sin(surface.phase * 1.5) * -150
                readonly property real dy: index === 0 ? Math.sin(surface.phase * 2) * 100 : Math.cos(surface.phase * 1.5) * -100
                visible: surface.ambientOpacity > 0
                width: surface.width * modelData[0]
                height: width
                radius: width / 2
                x: (surface.width - width) / 2 + dx * scaleFactor
                y: (surface.height - height) / 2 + dy * scaleFactor
                color: modelData[1]
                opacity: surface.ambientOpacity
            }
        }
    }

    Rectangle {
        id: mask
        anchors.fill: parent
        radius: surface.radius
        visible: false
        layer.enabled: true
    }
}
