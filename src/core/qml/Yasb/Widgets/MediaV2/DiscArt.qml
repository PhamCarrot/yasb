pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Effects
import Yasb
import "mediav2.js" as MediaV2Logic

Item {
    id: disc

    property string source: ""
    property string identity: ""
    property bool playing: false
    property bool live: true
    property color fallbackColor: "transparent"
    property color accentColor: "transparent"
    property color idleRingColor: "transparent"
    property color spindleOuterColor: "transparent"
    property color spindleMiddleColor: "transparent"
    property color spindleInnerColor: "transparent"
    property int extent: 448
    property QtObject options: null
    property var levels: new Array(60).fill(0)
    property real bass: 0
    property real kick: 0
    property real rhythmScale: 1
    property real rhythmOffsetY: 0
    property real rhythmTilt: 0
    property bool decaying: false
    property real decayStarted: 0
    property var decaySnapshot: null
    property real lastTick: 0
    property bool wasPlaying: false
    property string previous: ""
    property string current: ""
    property string shownIdentity: ""
    property real mix: 1
    property real discScale: playing ? 1 : 0.9
    readonly property bool captureEffect: options !== null && (options.visualizer || options.rhythm || options.glow)
    readonly property var limits: MediaV2Logic.discEffectLimits(Math.min(width, height), discScale)
    readonly property var frame: ({
        levels: levels,
        kick: kick,
        rhythmScale: rhythmScale,
        rhythmOffsetY: rhythmOffsetY,
        rhythmTilt: rhythmTilt,
        available: limits.available,
        maxBarHeight: limits.maxBarHeight,
        maxPenWidth: limits.maxPenWidth
    })
    readonly property real diameter: Math.min(width, height) * 0.86 * discScale * rhythmScale
    readonly property bool hasPrevious: previous !== "" && previousCover.ready
    readonly property bool hasCurrent: current !== "" && currentCover.ready

    function barVec(currentFrame: var, slot: int): vector4d {
        const vals = currentFrame?.levels
        if (!vals)
            return Qt.vector4d(0, 0, 0, 0)
        const base = slot * 4
        return Qt.vector4d(vals[base] ?? 0, vals[base + 1] ?? 0, vals[base + 2] ?? 0, vals[base + 3] ?? 0)
    }

    function resetReactiveState() {
        decaying = false
        decaySnapshot = null
        levels = new Array(60).fill(0)
        bass = 0
        kick = 0
        rhythmScale = 1
        rhythmOffsetY = 0
        rhythmTilt = 0
    }

    function applyAudioLevels(source: var) {
        if (!live || !playing || !captureEffect)
            return
        const now = Date.now() / 1000
        const dt = lastTick > 0 ? Math.min(0.25, Math.max(0, now - lastTick)) : 1 / 60
        lastTick = now
        const reactive = MediaV2Logic.reactiveLevels(source, 60)
        levels = reactive.levels
        bass = reactive.bass
        kick = reactive.kick
        const strength = options && options.rhythm ? Math.max(0, Number(options.rhythmStrength) || 0) : 0
        const targets = MediaV2Logic.rhythmTargets(bass, kick, strength, Math.min(width, height))
        const scaleTarget = Math.min(targets.scale, limits.maxRhythmScale)
        const bounceTarget = Math.max(-limits.maxBounce, Math.min(limits.maxBounce, targets.bounce))
        rhythmScale += (scaleTarget - rhythmScale) * (1 - Math.exp(-dt * 18))
        rhythmOffsetY += (bounceTarget - rhythmOffsetY) * (1 - Math.exp(-dt * 22))
        rhythmTilt += (targets.tilt - rhythmTilt) * (1 - Math.exp(-dt * 14))
        if (bass <= 0.0005 && kick <= 0.0005 && Math.abs(rhythmScale - 1) < 0.002 && Math.abs(rhythmOffsetY) < 0.02 && Math.abs(rhythmTilt) < 0.02) {
            rhythmScale = 1
            rhythmOffsetY = 0
            rhythmTilt = 0
        }
    }

    function syncMotion() {
        const visible = live && options !== null
        const active = visible && playing
        const prevPlaying = wasPlaying
        wasPlaying = active
        if (active && captureEffect) {
            decaying = false
            decaySnapshot = null
            lastTick = Date.now() / 1000
        } else if (visible && prevPlaying && captureEffect) {
            decayStarted = Date.now() / 1000
            lastTick = decayStarted
            decaySnapshot = {
                levels: levels.slice(),
                bass: bass,
                kick: kick,
                scale: rhythmScale,
                offset: rhythmOffsetY,
                tilt: rhythmTilt
            }
            decaying = true
        } else if (!visible) {
            resetReactiveState()
        }
    }

    function stepMotion() {
        if (playing || !decaySnapshot) {
            decaying = false
            return
        }
        const now = Date.now() / 1000
        lastTick = now
        const progress = Math.min(1, Math.max(0, (now - decayStarted) / 1.5))
        const remaining = Math.pow(1 - progress, 2)
        const nextLevels = []
        for (let i = 0; i < decaySnapshot.levels.length; i++)
            nextLevels.push(decaySnapshot.levels[i] * remaining)
        levels = nextLevels
        bass = decaySnapshot.bass * remaining
        kick = decaySnapshot.kick * remaining
        rhythmScale = 1 + (decaySnapshot.scale - 1) * remaining
        rhythmOffsetY = decaySnapshot.offset * remaining
        rhythmTilt = decaySnapshot.tilt * remaining
        if (progress >= 1)
            resetReactiveState()
    }

    Behavior on discScale {
        enabled: disc.live
        NumberAnimation { duration: 600; easing.type: Easing.OutCubic }
    }

    function sync() {
        if (identity !== shownIdentity) {
            shownIdentity = identity
            fade.stop()
            previous = ""
            current = source
            mix = 1
            return
        }
        if (source === current)
            return
        if (mix >= 0.5)
            previous = current
        current = source
        if (live) {
            mix = 0
            fade.restart()
        } else {
            fade.stop()
            mix = 1
        }
    }

    onPlayingChanged: syncMotion()
    onLiveChanged: syncMotion()
    onOptionsChanged: syncMotion()
    onSourceChanged: Qt.callLater(() => { if (disc) disc.sync() })
    onIdentityChanged: Qt.callLater(() => { if (disc) disc.sync() })
    onMixChanged: if (mix >= 1) previous = ""
    Component.onCompleted: {
        shownIdentity = identity
        current = source
        syncMotion()
    }

    Loader {
        id: audioLoader
        active: disc.live && disc.playing && disc.captureEffect
        sourceComponent: Item {
            readonly property alias levels: audio.levels

            AudioLevels {
                id: audio
                bands: 24
                stereo: false
                monoChannel: "average"
                freqMin: 50
                freqMax: 12000
                sensitivity: 50
                smoothness: 55
                autoGain: true
                framerate: 60
                running: true
            }
        }
    }

    Connections {
        target: audioLoader.item
        ignoreUnknownSignals: true

        function onLevelsChanged() {
            if (audioLoader.item)
                disc.applyAudioLevels(audioLoader.item.levels)
        }
    }

    FrameAnimation {
        running: disc.live && disc.options !== null && disc.decaying
        onTriggered: disc.stepMotion()
    }

    Item {
        id: effects
        objectName: "mediaV2DiscEffects"
        anchors.fill: parent
        visible: disc.options !== null && disc.live

        ShaderEffect {
            anchors.fill: parent
            readonly property color accentColor: disc.accentColor
            readonly property vector4d geom: Qt.vector4d(width, height, disc.frame?.available ?? 0, disc.discScale * disc.rhythmScale)
            readonly property vector4d motionVec: Qt.vector4d(disc.rhythmOffsetY, disc.rhythmTilt * Math.PI / 180, disc.options ? disc.options.glowStrength : 0, disc.frame?.kick ?? 0)
            readonly property vector4d caps: Qt.vector4d(disc.frame?.maxPenWidth ?? 0, disc.frame?.maxBarHeight ?? 0, disc.options && disc.options.glow && disc.playing ? 1 : 0, disc.options && disc.options.visualizer ? 1 : 0)
            readonly property vector4d b0: disc.barVec(disc.frame, 0)
            readonly property vector4d b1: disc.barVec(disc.frame, 1)
            readonly property vector4d b2: disc.barVec(disc.frame, 2)
            readonly property vector4d b3: disc.barVec(disc.frame, 3)
            readonly property vector4d b4: disc.barVec(disc.frame, 4)
            readonly property vector4d b5: disc.barVec(disc.frame, 5)
            readonly property vector4d b6: disc.barVec(disc.frame, 6)
            readonly property vector4d b7: disc.barVec(disc.frame, 7)
            readonly property vector4d b8: disc.barVec(disc.frame, 8)
            readonly property vector4d b9: disc.barVec(disc.frame, 9)
            readonly property vector4d b10: disc.barVec(disc.frame, 10)
            readonly property vector4d b11: disc.barVec(disc.frame, 11)
            readonly property vector4d b12: disc.barVec(disc.frame, 12)
            readonly property vector4d b13: disc.barVec(disc.frame, 13)
            readonly property vector4d b14: disc.barVec(disc.frame, 14)
            fragmentShader: Qt.resolvedUrl("shaders/disc_effects.frag.qsb")
        }
    }

    NumberAnimation {
        id: fade
        target: disc
        property: "mix"
        from: 0
        to: 1
        duration: 650
        easing.type: Easing.InOutQuad
    }

    component Cover: Item {
        id: cover
        required property string url
        readonly property bool ready: image.status === Image.Ready
        anchors.fill: parent

        Rectangle {
            anchors.fill: parent
            radius: width / 2
            color: disc.fallbackColor
        }

        Item {
            id: maskedCover
            anchors.fill: parent
            visible: cover.ready
            layer.enabled: true
            layer.effect: MultiEffect {
                maskEnabled: true
                maskSource: mask
                maskThresholdMin: 0.5
                maskSpreadAtMin: 1
            }

            RotationAnimator {
                id: spinAnim
                target: maskedCover
                from: 0
                to: 360
                duration: 25000
                loops: Animation.Infinite
                running: cover.visible && cover.ready && disc.live && disc.options !== null && disc.options.spin
                onRunningChanged: if (running) paused = !disc.playing
            }

            Connections {
                target: disc
                function onPlayingChanged() {
                    if (spinAnim.running)
                        spinAnim.paused = !disc.playing
                }
            }

            Image {
                id: image
                anchors.fill: parent
                source: cover.url
                sourceSize: Qt.size(disc.extent, disc.extent)
                fillMode: Image.PreserveAspectCrop
                smooth: true
                mipmap: true
            }

            Rectangle {
                anchors.fill: parent
                color: Qt.rgba(49 / 255, 50 / 255, 68 / 255, 0.08)
            }
        }

        Text {
            anchors.centerIn: parent
            visible: !cover.ready
            text: "\u266b"
            color: disc.accentColor
            font.pixelSize: Math.max(12, Math.round(parent.width * 0.26))
        }
    }

    Item {
        id: face
        objectName: "mediaV2DiscFace"
        width: disc.diameter
        height: disc.diameter
        x: (disc.width - width) / 2
        y: (disc.height - height) / 2 + disc.rhythmOffsetY
        rotation: disc.rhythmTilt

        Rectangle {
            id: mask
            anchors.fill: parent
            radius: width / 2
            visible: false
            layer.enabled: true
        }

        Cover {
            id: previousCover
            url: disc.previous
            visible: disc.mix < 1
        }

        Cover {
            id: currentCover
            url: disc.current
            opacity: disc.mix
        }

        Rectangle {
            anchors.fill: parent
            radius: width / 2
            color: "transparent"
            border.width: 1
            border.color: disc.playing ? disc.accentColor : disc.idleRingColor
        }

        Repeater {
            model: [0.92, 0.84, 0.76, 0.68, 0.60, 0.52, 0.44]

            Rectangle {
                required property real modelData
                required property int index
                anchors.centerIn: parent
                width: face.width * modelData
                height: width
                radius: width / 2
                color: "transparent"
                border.width: 1
                border.color: index % 2 === 0 ? Qt.rgba(1, 1, 1, 10 / 255) : Qt.rgba(0, 0, 0, 16 / 255)
            }
        }

        Item {
            anchors.fill: parent
            opacity: (disc.hasPrevious ? 1 : 0) * (1 - disc.mix) + (disc.hasCurrent ? 1 : 0) * disc.mix

            Repeater {
                model: [[0.28, disc.spindleOuterColor], [0.28 * 0.68, disc.spindleMiddleColor], [0.28 * 0.68 * 0.38, disc.spindleInnerColor]]

                Rectangle {
                    required property var modelData
                    anchors.centerIn: parent
                    width: face.width * modelData[0]
                    height: width
                    radius: width / 2
                    color: modelData[1]
                }
            }
        }
    }
}
