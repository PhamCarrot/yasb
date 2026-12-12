import QtQuick
import Yasb
import "mediav2.js" as MediaV2Logic

Item {
    id: timeline

    objectName: "mediaV2Timeline"
    required property NowPlaying player
    required property QtObject settings
    required property bool live
    required property string fontFamily
    required property real previewPosition
    property color secondaryColor: settings.popupSecondaryColor
    property color accentColor: settings.popupFillColor

    signal interactionStarted
    signal previewRequested(real position)
    signal seekRequested(real fraction)
    signal focused(Item item)

    readonly property real uiScale: settings.scale
    readonly property bool inline: settings.popupTimestamps === "inline"
    readonly property bool hidden: settings.popupTimestamps === "hidden"
    readonly property bool above: settings.popupTimestamps === "above"
    readonly property alias slider: progress
    readonly property bool known: player.available && player.timelineKnown
    readonly property real shown: previewPosition >= 0 ? previewPosition : player.position
    readonly property bool positionKnown: previewPosition >= 0 || known
    readonly property bool durationKnown: player.available && player.duration > 0
    readonly property string elapsedText: MediaV2Logic.formatTime(shown, positionKnown)
    readonly property string durationText: settings.popupTimeDisplay === "remaining" && durationKnown && positionKnown ? "\u2212" + MediaV2Logic.formatTime(Math.max(0, player.duration - shown), true) : MediaV2Logic.formatTime(player.duration, durationKnown)
    readonly property int elapsedWidth: inline ? MediaV2Logic.s(55, uiScale) : Math.max(MediaV2Logic.s(50, uiScale), Math.ceil((width - MediaV2Logic.s(4, uiScale)) / 2))
    readonly property int durationWidth: inline ? MediaV2Logic.s(55, uiScale) : Math.max(MediaV2Logic.s(50, uiScale), Math.floor((width - MediaV2Logic.s(4, uiScale)) / 2))

    Text {
        id: elapsed
        objectName: "mediaV2Elapsed"
        visible: !timeline.hidden
        x: 0
        y: timeline.inline ? Math.floor((MediaV2Logic.s(50, timeline.uiScale) - height) / 2) : timeline.above ? 0 : MediaV2Logic.s(50, timeline.uiScale) + MediaV2Logic.s(4, timeline.uiScale)
        width: timeline.elapsedWidth
        height: MediaV2Logic.s(15, timeline.uiScale)
        verticalAlignment: Text.AlignVCenter
        text: timeline.elapsedText
        color: timeline.secondaryColor
        font: Qt.font({ family: timeline.fontFamily, pixelSize: MediaV2Logic.s(12, timeline.uiScale) })
    }

    Text {
        id: total
        objectName: "mediaV2Duration"
        visible: !timeline.hidden
        x: timeline.width - width
        y: elapsed.y
        width: timeline.durationWidth
        height: MediaV2Logic.s(15, timeline.uiScale)
        horizontalAlignment: Text.AlignRight
        verticalAlignment: Text.AlignVCenter
        text: timeline.durationText
        color: timeline.secondaryColor
        font: Qt.font({ family: timeline.fontFamily, pixelSize: MediaV2Logic.s(12, timeline.uiScale) })
    }

    SeekSlider {
        id: progress
        objectName: "mediaV2Progress"
        x: timeline.inline ? elapsed.width + MediaV2Logic.s(4, timeline.uiScale) : 0
        y: timeline.above ? MediaV2Logic.s(15, timeline.uiScale) + MediaV2Logic.s(4, timeline.uiScale) : 0
        width: timeline.inline ? timeline.width - elapsed.width - total.width - MediaV2Logic.s(8, timeline.uiScale) : timeline.width
        height: MediaV2Logic.s(50, timeline.uiScale)
        uiScale: timeline.uiScale
        smoothingMs: timeline.settings.popupProgressSmoothingMs
        showHandle: timeline.settings.popupProgressShowHandle
        playing: timeline.player.playing
        live: timeline.live
        enabled: timeline.player.canSeek
        trackColor: timeline.settings.popupTrackColor
        fillColor: timeline.accentColor
        handleColor: timeline.settings.popupHandleColor
        disabledColor: timeline.settings.popupDisabledColor
        Accessible.description: qsTr("%1 of %2").arg(timeline.elapsedText).arg(MediaV2Logic.formatTime(timeline.player.duration, timeline.durationKnown))
        onInteractionStarted: timeline.interactionStarted()
        onPreviewChanged: fraction => {
            if (timeline.player.canSeek && timeline.player.duration > 0)
                timeline.previewRequested(fraction * timeline.player.duration)
        }
        onSeekRequested: fraction => timeline.seekRequested(fraction)
        onActiveFocusChanged: if (activeFocus) timeline.focused(this)

        Connections {
            target: timeline.player

            function onPositionChanged() {
                progress.sync()
            }
        }

        function sync() {
            if (progress.interacting)
                return
            const player = timeline.player
            const reset = player.trackIdentity !== progress.identity
            progress.identity = player.trackIdentity
            const fraction = player.available && player.timelineKnown && player.duration > 0 ? Math.min(1, Math.max(0, player.position / player.duration)) : 0
            const velocity = player.playing && player.duration > 0 ? player.playbackRate / player.duration : 0
            progress.setProgress(fraction, reset, velocity)
        }

        property string identity: ""
        Component.onCompleted: sync()
    }
}
