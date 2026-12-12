import QtQuick

Item {
    id: reveal

    property int delay: 0
    property int duration: 760
    property real offsetX: 0
    property real offsetY: 0
    property real startScale: 1
    property bool back: false
    property bool fades: true
    property int easingType: -1
    property real speedScale: 1
    property real progress: 1
    property bool exiting: false
    readonly property bool running: sequence.running

    function replay() {
        exiting = false
        run(0, 1, Math.round(delay * speedScale), Math.round(duration * speedScale), easingType >= 0 ? easingType : back ? Easing.OutBack : Easing.OutQuart, back ? 0.8 : 1.70158)
    }

    function resume() {
        exiting = false
        run(progress, 1, 0, Math.round(duration * speedScale * Math.abs(1 - progress)), easingType >= 0 ? easingType : back ? Easing.OutBack : Easing.OutQuart, back ? 0.8 : 1.70158)
    }

    function conceal(wait: int, length: int, easing: int) {
        exiting = true
        run(progress, 0, wait, length, easing, 1.70158)
    }

    function finish() {
        sequence.stop()
        progress = 1
    }

    function run(start: real, end: real, wait: int, length: int, easing: int, overshoot: real) {
        sequence.stop()
        if (wait <= 0 && length <= 0) {
            progress = end
            return
        }
        pause.duration = wait
        motion.from = start
        motion.to = end
        motion.duration = Math.max(1, length)
        motion.easing.type = easing
        motion.easing.overshoot = overshoot
        progress = start
        sequence.start()
    }

    opacity: fades ? Math.max(0, Math.min(1, progress)) : 1
    transform: [
        Scale {
            origin.x: reveal.width / 2
            origin.y: reveal.height / 2
            xScale: reveal.startScale + (1 - reveal.startScale) * reveal.progress
            yScale: xScale
        },
        Translate {
            x: reveal.offsetX * (1 - reveal.progress)
            y: reveal.offsetY * (1 - reveal.progress)
        }
    ]
    onVisibleChanged: if (!visible && running) finish()

    SequentialAnimation {
        id: sequence

        PauseAnimation {
            id: pause
        }

        NumberAnimation {
            id: motion
            target: reveal
            property: "progress"
        }

        onFinished: {
            if (reveal.exiting)
                reveal.progress = 0
            else
                reveal.finish()
        }
    }
}
