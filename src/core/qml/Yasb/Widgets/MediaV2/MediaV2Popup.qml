pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import Yasb
import Yasb.Common
import "mediav2.js" as MediaV2Logic

PopupWindow {
    id: popup

    required property Item widget
    required property NowPlaying player
    required property AudioOutput audio
    readonly property QtObject settings: widget.style

    signal dismissed(bool restoreFocus)

    readonly property bool topArtwork: settings.popupArtworkPosition === "top"
    readonly property bool sideArtwork: settings.popupArtworkPosition === "left" || settings.popupArtworkPosition === "right"
    readonly property bool showEqualizer: settings.popupShowEqualizer
    readonly property int topHeight: MediaV2Logic.s(topArtwork ? 464 : 224, settings.scale)
    readonly property int inset: Math.max(1, MediaV2Logic.s(3, settings.scale))
    readonly property int contentRadius: Math.max(0, MediaV2Logic.s(settings.borderRadius, settings.scale) - inset)
    readonly property int separatorBlock: showEqualizer && settings.popupShowSeparator ? MediaV2Logic.s(2, settings.scale) + 2 * MediaV2Logic.s(16, settings.scale) : 0
    readonly property int naturalWidth: MediaV2Logic.s(625, settings.scale)
    readonly property int naturalHeight: MediaV2Logic.s((topArtwork ? 464 : 224) + 42 + (showEqualizer ? 303 : 0), settings.scale) - (showEqualizer && !settings.popupShowSeparator ? MediaV2Logic.s(34, settings.scale) : 0)
    readonly property int equalizerHeight: showEqualizer ? naturalHeight - 2 * inset - 2 * MediaV2Logic.s(18, settings.scale) - topHeight - separatorBlock : 0
    readonly property var labels: MediaV2Logic.sessionLabels(player.sessions)
    readonly property bool multiple: player.sessionCount > 1
    readonly property Item selector: detailsSection.selector
    readonly property Item section: equalizerArea.item
    readonly property bool menuActive: selector?.menuActive ?? false
    readonly property bool useAdaptive: settings.adaptiveColors && player.available
    readonly property color effectiveTitleColor: useAdaptive ? background.adaptiveTitleColor : settings.popupTitleColor
    readonly property color effectiveSecondaryColor: useAdaptive ? background.adaptiveSecondaryColor : settings.popupSecondaryColor
    readonly property color effectiveAccentColor: useAdaptive ? background.adaptiveAccentColor : settings.popupFillColor

    property bool closing: false
    property bool opening: false
    property bool restoreFocusOnDismiss: false
    property rect area: Qt.rect(0, 0, 0, 0)
    property point openPosition: Qt.point(0, 0)
    property point closedPosition: Qt.point(0, 0)
    property point exitStart: Qt.point(0, 0)
    property real exitOpacity: 1
    property real exitProgress: 0
    property var seekIdentity: null
    property real previewPosition: -1
    property string shownIdentity: ""
    readonly property real openScale: Math.max(0, settings.popupOpenDuration) / 180
    readonly property real closeScale: Math.max(0, settings.popupCloseDuration) / 140

    title: qsTr("Media player")
    width: naturalWidth
    height: naturalHeight
    opacity: 0

    function exitCurve(progress: real): real {
        return Math.pow(Math.max(0, Math.min(1, (progress - 0.14) / 0.34)), 4)
    }

    function fit() {
        const center = widget.mapToGlobal(widget.width / 2, widget.height / 2)
        area = shell.workArea(center.x, center.y)
        if (area.width <= 0 || area.height <= 0) {
            width = naturalWidth
            height = naturalHeight
            return
        }
        let fittedWidth = Math.min(naturalWidth, area.width)
        let fittedHeight = Math.min(naturalHeight, area.height)
        if (naturalHeight > fittedHeight && naturalWidth <= area.width)
            fittedWidth = Math.min(area.width, naturalWidth + verticalBar.implicitWidth)
        if (naturalWidth > fittedWidth && naturalHeight <= area.height)
            fittedHeight = Math.min(area.height, naturalHeight + horizontalBar.implicitHeight)
        width = fittedWidth
        height = fittedHeight
    }

    function bounded(x: real, y: real): point {
        if (area.width <= 0 || area.height <= 0)
            return Qt.point(Math.round(x), Math.round(y))
        return Qt.point(Math.round(Math.max(area.x, Math.min(x, area.x + area.width - width))), Math.round(Math.max(area.y, Math.min(y, area.y + area.height - height))))
    }

    function placement(): point {
        const origin = widget.mapToGlobal(0, 0)
        return shell.place(Math.round(origin.x), Math.round(origin.y), Math.round(widget.width), Math.round(widget.height), width, height, widget.edge, settings.popupAlignment, settings.popupDirection, MediaV2Logic.s(settings.popupOffsetTop, settings.scale), MediaV2Logic.s(settings.popupOffsetLeft, settings.scale))
    }

    function reveals() {
        const items = [surfaceReveal, artReveal, ...detailsSection.reveals()]
        if (separatorReveal.visible)
            items.push(separatorReveal)
        if (section)
            items.push(...section.reveals())
        return items
    }

    function exitPlan(item: Item): var {
        let plan
        if (item === surfaceReveal)
            plan = [70, 170, Easing.InQuart]
        else if (item === artReveal)
            plan = [350, 150, Easing.InBack]
        else if (item === separatorReveal)
            plan = [160, 130, Easing.InCubic]
        else if (section && item.section === undefined)
            plan = section.exitPlan(item)
        else {
            const name = item.section ?? ""
            if (name === "title" || name === "artist" || name === "output")
                plan = [200, 150, Easing.InCubic]
            else if (name === "timeline" || name === "controls")
                plan = [50, 150, Easing.InBack]
            else
                plan = [0, 150, Easing.InExpo]
        }
        return [Math.round(plan[0] * closeScale), Math.round(plan[1] * closeScale), plan[2]]
    }

    function focusTargets() {
        return [controlItem("play"), controlItem("previous"), controlItem("next"), sliderItem()].filter(item => item)
    }

    function controlItem(name: string): Item {
        return detailsSection.controlItem(name)
    }

    function sliderItem(): Item {
        return detailsSection.sliderItem()
    }

    function sectionNamed(name: string): Item {
        return detailsSection.sectionNamed(name)
    }

    function ensureVisible(item: Item) {
        if (!item)
            return
        const point = item.mapToItem(viewport.contentItem, 0, 0)
        if (point.y < viewport.contentY)
            viewport.contentY = point.y
        else if (point.y + item.height > viewport.contentY + viewport.height)
            viewport.contentY = Math.min(viewport.contentHeight - viewport.height, point.y + item.height - viewport.height)
        if (point.x < viewport.contentX)
            viewport.contentX = point.x
        else if (point.x + item.width > viewport.contentX + viewport.width)
            viewport.contentX = Math.min(viewport.contentWidth - viewport.width, point.x + item.width - viewport.width)
    }

    function openAt(focusFirst: bool) {
        restoreFocusOnDismiss = false
        if (section) {
            section.start()
            section.resume()
        }
        const previous = Qt.point(x, y)
        fit()
        openPosition = placement()
        if (widget.edge === "left")
            closedPosition = bounded(openPosition.x - MediaV2Logic.s(12, settings.scale), openPosition.y)
        else if (widget.edge === "right")
            closedPosition = bounded(openPosition.x + MediaV2Logic.s(12, settings.scale), openPosition.y)
        else if (widget.edge === "bottom" || settings.popupDirection === "up")
            closedPosition = bounded(openPosition.x, openPosition.y + MediaV2Logic.s(12, settings.scale))
        else
            closedPosition = bounded(openPosition.x, openPosition.y - MediaV2Logic.s(12, settings.scale))
        if (settings.popupOpenDuration <= 0) {
            exitMotion.stop()
            openMotion.stop()
            closing = false
            opening = false
            x = openPosition.x
            y = openPosition.y
            opacity = 1
            if (!visible) {
                viewport.contentX = 0
                viewport.contentY = 0
                show()
                shell.apply()
                requestActivate()
            }
            for (const item of reveals())
                item?.finish()
        } else if (visible) {
            exitMotion.stop()
            closing = false
            const position = bounded(previous.x, previous.y)
            x = position.x
            y = position.y
            for (const item of reveals())
                if (item && item.visible)
                    item.resume()
            openMotion.restart()
        } else {
            opening = true
            x = closedPosition.x
            y = closedPosition.y
            opacity = 0
            viewport.contentX = 0
            viewport.contentY = 0
            show()
            shell.apply()
            requestActivate()
            for (const item of reveals())
                if (item && item.visible)
                    item.replay()
            openMotion.restart()
            Qt.callLater(() => {
                if (popup)
                    popup.opening = false
            })
        }
        if (focusFirst) {
            const target = focusTargets().find(item => item.visible && item.enabled)
            if (target) {
                target.forceActiveFocus(Qt.PopupFocusReason)
                ensureVisible(target)
            }
        }
    }

    function close(restoreFocus: bool) {
        restoreFocusOnDismiss = restoreFocusOnDismiss || restoreFocus
        selector?.popup.close()
        if (closing || !visible)
            return
        if (section) {
            section.suspend()
            section.finish()
        }
        sliderItem()?.cancelInteraction()
        seekIdentity = null
        previewPosition = -1
        if (settings.popupCloseDuration <= 0) {
            openMotion.stop()
            exitMotion.stop()
            hide()
            return
        }
        for (const item of reveals()) {
            if (item && item.visible) {
                const plan = exitPlan(item)
                item.conceal(plan[0], plan[1], plan[2])
            }
        }
        openMotion.stop()
        closing = true
        exitStart = Qt.point(x, y)
        exitOpacity = opacity
        exitProgress = 0
        exitMotion.restart()
    }

    function lyricsSeek(seconds: real, identity: var) {
        if (player.canSeek && identity && identity[0] === player.sessionId && identity[1] === player.seekRevision)
            player.seek(seconds)
        else
            rejectSeek()
    }

    function rejectSeek() {
        sliderItem()?.rejectSeek()
    }

    function beginSeek() {
        seekIdentity = player.canSeek && player.seekRevision >= 0 ? [player.sessionId, player.seekRevision] : null
    }

    function finishSeek(fraction: real) {
        previewPosition = -1
        const identity = seekIdentity
        seekIdentity = null
        if (player.canSeek && player.duration > 0 && identity && identity[0] === player.sessionId && identity[1] === player.seekRevision)
            player.seek(fraction * player.duration)
        else
            rejectSeek()
    }

    onExitProgressChanged: {
        if (!closing)
            return
        const amount = exitCurve(exitProgress)
        opacity = exitOpacity * (1 - amount)
        x = Math.round(exitStart.x + (closedPosition.x - exitStart.x) * amount)
        y = Math.round(exitStart.y + (closedPosition.y - exitStart.y) * amount)
    }

    onVisibleChanged: {
        if (visible)
            return
        closing = false
        exitMotion.stop()
        openMotion.stop()
        if (section) {
            section.suspend()
            section.finish()
        }
        for (const item of reveals())
            item?.finish()
        sliderItem()?.cancelInteraction()
        seekIdentity = null
        previewPosition = -1
        const restore = restoreFocusOnDismiss
        restoreFocusOnDismiss = false
        dismissed(restore)
    }

    onActiveChanged: {
        if (!active && !opening && !menuActive) {
            Qt.callLater(() => {
                if (popup && popup.visible && !popup.active && !popup.opening && !popup.menuActive && popup.widget && !popup.widget.Window?.active)
                    popup.close(false)
            })
        }
    }

    Connections {
        target: popup.player

        function onPlayerChanged() {
            const identity = popup.player.trackIdentity
            if (identity !== popup.shownIdentity || !popup.player.canSeek) {
                popup.shownIdentity = identity
                popup.sliderItem()?.cancelInteraction()
                popup.seekIdentity = null
                popup.previewPosition = -1
            }
        }
    }

    Connections {
        target: popup.widget.Window.window
        ignoreUnknownSignals: true

        function onPressed(position: point) {
            const anchor = popup.widget
            if (popup.visible && !anchor.contains(anchor.mapFromItem(null, position)))
                popup.close(false)
        }
    }

    MediaPopupShell {
        id: shell
        window: popup
        blur: popup.settings.popupBlur
        roundCorners: popup.settings.popupRoundCorners
        roundCornersType: popup.settings.popupRoundCornersType
        borderColor: popup.settings.popupBorderColor
        Component.onDestruction: shutdown()
    }

    ParallelAnimation {
        id: openMotion

        NumberAnimation { target: popup; property: "opacity"; to: 1; duration: Math.max(1, Math.round(760 * popup.openScale)); easing.type: Easing.OutQuart }
        NumberAnimation { target: popup; property: "x"; to: popup.openPosition.x; duration: Math.max(1, Math.round(760 * popup.openScale)); easing.type: Easing.OutQuart }
        NumberAnimation { target: popup; property: "y"; to: popup.openPosition.y; duration: Math.max(1, Math.round(760 * popup.openScale)); easing.type: Easing.OutQuart }
    }

    NumberAnimation {
        id: exitMotion
        target: popup
        property: "exitProgress"
        from: 0
        to: 1
        duration: Math.max(1, Math.round(500 * popup.closeScale))
        onFinished: {
            if (popup.closing)
                popup.hide()
        }
    }

    Shortcut {
        sequence: "Escape"
        enabled: popup.visible && !popup.menuActive
        onActivated: popup.close(true)
    }

    Item {
        anchors.fill: parent
        clip: true

        Flickable {
            id: viewport
            objectName: "mediaV2Viewport"
            anchors.fill: parent
            contentWidth: popup.naturalWidth
            contentHeight: popup.naturalHeight
            interactive: false
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {
                id: verticalBar
                policy: viewport.contentHeight > viewport.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
            }
            ScrollBar.horizontal: ScrollBar {
                id: horizontalBar
                policy: viewport.contentWidth > viewport.width ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
            }

            WheelHandler {
                acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                onWheel: event => {
                    const step = event.angleDelta.y !== 0 ? event.angleDelta.y : event.angleDelta.x
                    if (viewport.contentHeight > viewport.height)
                        viewport.contentY = Math.max(0, Math.min(viewport.contentHeight - viewport.height, viewport.contentY - step))
                    else if (viewport.contentWidth > viewport.width)
                        viewport.contentX = Math.max(0, Math.min(viewport.contentWidth - viewport.width, viewport.contentX - step))
                }
            }

            Item {
                id: border
                objectName: "mediaV2Border"
                width: popup.naturalWidth
                height: popup.naturalHeight

                MediaBorder {
                    anchors.fill: parent
                    options: popup.settings.border
                    uiScale: popup.settings.scale
                    radius: MediaV2Logic.s(popup.settings.borderRadius, popup.settings.scale)
                    live: popup.visible
                    artworkPalette: background.artworkPalette
                }

                RevealItem {
                    id: surfaceReveal
                    x: popup.inset
                    y: popup.inset
                    width: border.width - 2 * popup.inset
                    height: border.height - 2 * popup.inset
                    startScale: 0.92
                    fades: false
                    speedScale: popup.openScale

                    Item {
                        id: surface
                        objectName: "mediaV2Popup"
                        anchors.fill: parent
                        readonly property real radius: popup.contentRadius
                        Accessible.name: qsTr("Media player")

                        MediaSurface {
                            id: background
                            objectName: "mediaV2Surface"
                            anchors.fill: parent
                            options: popup.settings.background
                            baseColor: popup.settings.popupBackground
                            firstOrbColor: popup.settings.border.firstColor
                            secondOrbColor: popup.settings.border.secondColor
                            dark: popup.widget.theme.dark
                            radius: popup.contentRadius
                            artwork: popup.player.thumbnail.replace("image://media-art/", "")
                            identity: popup.player.trackIdentity
                            hasMedia: popup.player.available
                            playing: popup.player.playing
                            live: popup.visible
                            extractPalette: popup.settings.adaptiveColors
                        }

                        Item {
                            id: main
                            objectName: "mediaV2Main"
                            x: MediaV2Logic.s(18, popup.settings.scale)
                            y: MediaV2Logic.s(18, popup.settings.scale) + (popup.settings.popupEqualizerPosition === "top" ? popup.equalizerHeight + popup.separatorBlock : 0)
                            width: parent.width - 2 * MediaV2Logic.s(18, popup.settings.scale)
                            height: popup.topHeight

                            RevealItem {
                                id: artReveal
                                objectName: "mediaV2Disc"
                                visible: popup.settings.popupArtworkPosition !== "hidden"
                                width: MediaV2Logic.s(224, popup.settings.scale)
                                height: MediaV2Logic.s(224, popup.settings.scale)
                                x: popup.settings.popupArtworkPosition === "right" ? main.width - width : popup.topArtwork ? Math.floor((main.width - width) / 2) : 0
                                y: popup.topArtwork ? 0 : Math.floor((main.height - height) / 2)
                                delay: 70
                                duration: 810
                                offsetX: -MediaV2Logic.s(35, popup.settings.scale)
                                offsetY: MediaV2Logic.s(9, popup.settings.scale)
                                back: true
                                speedScale: popup.openScale
                                Accessible.name: qsTr("Album artwork")
                                Accessible.description: [popup.player.title, popup.player.albumTitle].filter(value => value).join(" \u2014 ")

                                DiscArt {
                                    anchors.fill: parent
                                    source: popup.player.thumbnail
                                    identity: popup.player.trackIdentity
                                    playing: popup.player.playing
                                    live: popup.visible
                                    extent: MediaV2Logic.s(448, popup.settings.scale)
                                    fallbackColor: popup.settings.popupArtworkColor
                                    accentColor: popup.useAdaptive ? popup.effectiveAccentColor : popup.settings.accentColor
                                    idleRingColor: popup.widget.theme.colors.border
                                    spindleOuterColor: Qt.darker(popup.widget.theme.colors.backgroundSecondary, 1.3)
                                    spindleMiddleColor: popup.widget.theme.colors.border
                                    spindleInnerColor: Qt.darker(popup.widget.theme.colors.backgroundSecondary, 1.6)
                                    options: popup.settings.disc
                                }
                            }

                            MediaV2Details {
                                id: detailsSection
                                x: popup.settings.popupArtworkPosition === "left" ? artReveal.width + MediaV2Logic.s(16, popup.settings.scale) : 0
                                y: popup.topArtwork ? artReveal.height + MediaV2Logic.s(16, popup.settings.scale) : 0
                                width: popup.sideArtwork ? main.width - artReveal.width - MediaV2Logic.s(16, popup.settings.scale) : main.width
                                height: popup.topArtwork ? main.height - artReveal.height - MediaV2Logic.s(16, popup.settings.scale) : main.height
                                player: popup.player
                                audio: popup.audio
                                settings: popup.settings
                                live: popup.visible
                                fontFamily: popup.widget.fontFamily
                                openScale: popup.openScale
                                labels: popup.labels
                                multiple: popup.multiple
                                previewPosition: popup.previewPosition
                                titleColor: popup.effectiveTitleColor
                                secondaryColor: popup.effectiveSecondaryColor
                                accentColor: popup.effectiveAccentColor
                                onFocused: item => popup.ensureVisible(item)
                                onBeginSeek: popup.beginSeek()
                                onPreviewRequested: position => popup.previewPosition = position
                                onSeekRequested: fraction => popup.finishSeek(fraction)
                            }
                        }

                        RevealItem {
                            id: separatorReveal
                            visible: popup.showEqualizer && popup.settings.popupShowSeparator
                            x: MediaV2Logic.s(18, popup.settings.scale)
                            y: popup.settings.popupEqualizerPosition === "top" ? MediaV2Logic.s(18, popup.settings.scale) + popup.equalizerHeight : main.y + main.height
                            width: parent.width - 2 * MediaV2Logic.s(18, popup.settings.scale)
                            height: popup.separatorBlock
                            delay: 310
                            duration: 660
                            offsetY: MediaV2Logic.s(12, popup.settings.scale)
                            speedScale: popup.openScale

                            Rectangle {
                                objectName: "mediaV2Separator"
                                y: MediaV2Logic.s(16, popup.settings.scale)
                                width: parent.width
                                height: MediaV2Logic.s(2, popup.settings.scale)
                                radius: MediaV2Logic.s(1, popup.settings.scale)
                                color: popup.settings.popupSeparatorColor
                            }
                        }

                        Loader {
                            id: equalizerArea
                            objectName: "mediaV2EqualizerArea"
                            active: popup.showEqualizer
                            visible: active
                            x: MediaV2Logic.s(18, popup.settings.scale)
                            y: popup.settings.popupEqualizerPosition === "top" ? MediaV2Logic.s(18, popup.settings.scale) : main.y + main.height + popup.separatorBlock
                            width: parent.width - 2 * MediaV2Logic.s(18, popup.settings.scale)
                            height: popup.equalizerHeight

                            sourceComponent: EqualizerSection {
                                settings: popup.settings
                                player: popup.player
                                onSeekRequested: (seconds, identity) => popup.lyricsSeek(seconds, identity)
                                effectParent: surface
                                effectRadius: surface.radius
                                uiScale: popup.settings.scale
                                openScale: popup.openScale
                                fontFamily: popup.widget.fontFamily
                                iconFontFamily: popup.widget.theme.popup.iconFont.family
                                live: popup.visible
                            }
                        }
                    }
                }
            }
        }
    }
}
