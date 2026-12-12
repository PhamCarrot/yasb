pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Effects
import Yasb
import "mediav2.js" as MediaV2Logic

Item {
    id: view

    required property MediaLyrics lyrics
    required property QtObject player
    required property QtObject options
    required property QtObject colors
    property real uiScale: 1
    property string fontFamily: ""
    property bool live: true
    property bool shown: true
    property bool active: false

    property bool browsing: false
    property int currentLine: -1
    property int keyboardIndex: -1
    property real playheadMs: -1
    property bool instantFollow: false
    property var playhead: MediaV2Logic.createPlayhead()
    property var capturedPress: null

    readonly property bool acceptInput: active && shown
    readonly property bool sweepEnabled: options.wordHighlight === "sweep" || options.lineSweep
    readonly property int defaultLineHeight: Math.max(1, Math.round(options.lineHeight * uiScale))
    readonly property string resolvedFamily: options.fontFamily || fontFamily
    readonly property int basePixelSize: Math.max(1, Math.round(options.fontSize * uiScale))
    readonly property int hMargin: Math.round(options.marginHorizontal * uiScale)
    readonly property int lineSpacingPx: Math.round(options.lineSpacing * uiScale)
    readonly property bool hasBackgrounds: colors.lyricsBeforeBackground.a > 0 || colors.lyricsCurrentBackground.a > 0 || colors.lyricsAfterBackground.a > 0
    readonly property int bgPad: hasBackgrounds ? Math.round(options.backgroundPadding * uiScale) : 0
    readonly property color beforeInk: colors.lyricsBefore.a > 0 ? colors.lyricsBefore : colors.lyricsText
    readonly property color currentInk: colors.lyricsCurrent.a > 0 ? colors.lyricsCurrent : colors.lyricsActive
    readonly property color afterInk: colors.lyricsAfter.a > 0 ? colors.lyricsAfter : colors.lyricsText
    readonly property color resolvedGlowColor: colors.lyricsGlow.a > 0 ? colors.lyricsGlow : currentInk
    readonly property int textAlignment: options.alignment === "center" ? TextEdit.AlignHCenter : options.alignment === "right" ? TextEdit.AlignRight : TextEdit.AlignLeft

    signal seekRequested(real seconds, var identity)

    function identityKey(): string {
        if (!player.available || !player.canSeek || player.seekRevision < 0)
            return ""
        return `${player.sessionId}:${player.seekRevision}`
    }

    function sampleFromPlayer() {
        const known = player.available && player.timelineKnown
        const pos = known ? Math.round((player.position || 0) * 1000) : null
        const id = identityKey()
        const playing = player.available && player.playing
        const rate = player.available ? (player.playbackRate || 1.0) : 1.0
        const now = Date.now() / 1000
        MediaV2Logic.samplePlayhead(playhead, pos, id, playing, rate, now)
        updatePosition(now)
    }

    function updatePosition(nowSec: real) {
        const sampled = MediaV2Logic.playheadPosition(playhead, nowSec)
        const pos = sampled === null ? null : sampled - lyrics.offsetMs
        if (pos === null || !lyrics.rows.timed) {
            playheadMs = -1
            if (currentLine !== -1)
                setCurrentLine(-1)
            return
        }
        playheadMs = pos
        const idx = MediaV2Logic.lyricLineAt(lyrics.rows.starts, Math.round(pos))
        if (idx !== currentLine)
            setCurrentLine(idx)
    }

    function setCurrentLine(idx: int) {
        currentLine = idx
        list.currentIndex = idx
        if (!browsing && acceptInput)
            follow(false)
    }

    function browse() {
        if (!acceptInput)
            return
        browsing = true
        followAnim.stop()
        returnTimer.restart()
    }

    function follow(instant: bool) {
        browsing = false
        returnTimer.stop()
        if (!lyrics.rows.timed || lyrics.rows.count <= 0)
            return
        const targetIndex = Math.max(0, Math.min(lyrics.rows.count - 1, currentLine >= 0 ? currentLine : 0))
        list.currentIndex = targetIndex
        let item = list.itemAtIndex(targetIndex)
        const centerTarget = list.height * options.centerPosition
        if (!item) {
            instantFollow = true
            list.positionViewAtIndex(targetIndex, ListView.Center)
            instantFollow = false
            item = list.itemAtIndex(targetIndex)
        }
        const maxScroll = Math.max(0, list.contentHeight - list.height)
        if (item) {
            const targetY = Math.max(0, Math.min(maxScroll, item.y + item.height / 2 - centerTarget))
            if (instant || !live || options.animationDurationMs <= 0) {
                followAnim.stop()
                list.contentY = targetY
            } else {
                followAnim.stop()
                followAnim.from = list.contentY
                followAnim.to = targetY
                followAnim.duration = options.animationDurationMs
                followAnim.start()
            }
        }
    }

    function cancelInteraction() {
        capturedPress = null
        returnTimer.stop()
        followAnim.stop()
    }

    function moveKeyboard(key: int) {
        const count = lyrics.rows.count
        if (count <= 0)
            return
        let idx = keyboardIndex
        if (key === Qt.Key_Up)
            idx = idx >= 0 ? Math.max(0, idx - 1) : 0
        else if (key === Qt.Key_Down)
            idx = Math.min(count - 1, idx + 1)
        else if (key === Qt.Key_Home)
            idx = 0
        else if (key === Qt.Key_End)
            idx = count - 1
        else {
            const step = Math.max(1, Math.floor(list.height / Math.max(1, defaultLineHeight + lineSpacingPx)))
            idx = Math.max(0, Math.min(count - 1, (idx >= 0 ? idx : 0) + (key === Qt.Key_PageDown ? step : -step)))
        }
        keyboardIndex = idx
        list.positionViewAtIndex(idx, ListView.Contain)
    }

    function commitSeek(capture: var) {
        if (!capture || capture.plain || !acceptInput || !visible || !enabled || !player.canSeek)
            return
        if (capture.documentId !== lyrics.documentId || capture.sessionId !== player.sessionId || capture.seekRevision !== player.seekRevision)
            return
        seekRequested(Math.max(0, capture.startMs + lyrics.offsetMs) / 1000, [capture.sessionId, capture.seekRevision])
    }

    activeFocusOnTab: true
    Accessible.role: Accessible.List
    Accessible.name: qsTr("Lyrics; Enter seeks, right click returns to the playing line")
    Accessible.description: lyrics.description

    onAcceptInputChanged: {
        if (!acceptInput)
            cancelInteraction()
        else
            sampleFromPlayer()
    }
    onVisibleChanged: {
        if (!visible)
            cancelInteraction()
    }
    onFocusChanged: {
        if (!activeFocus && acceptInput) {
            if (browsing)
                returnTimer.restart()
            else
                follow(false)
        }
    }

    Keys.onPressed: event => {
        if (!acceptInput)
            return
        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
            if (!event.isAutoRepeat && keyboardIndex >= 0 && keyboardIndex < lyrics.rows.count && lyrics.rows.timed) {
                capturedPress = {
                    sessionId: player.sessionId,
                    seekRevision: player.seekRevision,
                    documentId: lyrics.documentId,
                    startMs: lyrics.rows.starts[keyboardIndex],
                    plain: false
                }
            }
            event.accepted = true
            return
        }
        if (event.key === Qt.Key_Up || event.key === Qt.Key_Down || event.key === Qt.Key_PageUp || event.key === Qt.Key_PageDown || event.key === Qt.Key_Home || event.key === Qt.Key_End) {
            browse()
            moveKeyboard(event.key)
            event.accepted = true
        }
    }

    Keys.onReleased: event => {
        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
            if (!event.isAutoRepeat) {
                const cap = capturedPress
                capturedPress = null
                commitSeek(cap)
            }
            event.accepted = true
        }
    }

    Connections {
        target: view.player

        function onPlayerChanged() {
            view.capturedPress = null
            view.sampleFromPlayer()
        }

        function onPositionChanged() {
            view.sampleFromPlayer()
        }
    }

    Connections {
        target: view.lyrics

        function onOffsetChanged() {
            view.updatePosition(Date.now() / 1000)
        }

        function onDocumentIdChanged() {
            view.cancelInteraction()
            view.browsing = false
            view.keyboardIndex = -1
            view.currentLine = -1
            list.currentIndex = -1
            list.contentY = 0
            view.sampleFromPlayer()
            if (view.acceptInput && view.lyrics.rows.timed)
                Qt.callLater(() => { if (view) view.follow(true) })
        }

        function onDocumentReplaced() {
            if (view.browsing)
                return
            view.sampleFromPlayer()
            Qt.callLater(() => { if (view) view.follow(true) })
        }
    }

    FrameAnimation {
        running: view.visible && view.live && view.acceptInput && view.player.playing && view.lyrics.rows.timed
        onTriggered: view.updatePosition(Date.now() / 1000)
    }

    Timer {
        id: returnTimer
        interval: Math.max(0, view.options.browseReturnMs)
        onTriggered: view.follow(false)
    }

    NumberAnimation {
        id: followAnim
        target: list
        property: "contentY"
        easing.type: Easing.OutCubic
    }

    ListView {
        id: list
        anchors.fill: parent
        model: view.lyrics.rows
        clip: true
        cacheBuffer: 400
        boundsBehavior: Flickable.StopAtBounds
        interactive: view.acceptInput
        highlightRangeMode: ListView.ApplyRange
        highlightFollowsCurrentItem: !view.browsing && !followAnim.running
        preferredHighlightBegin: Math.max(0, Math.round(height * view.options.centerPosition - view.defaultLineHeight / 2))
        preferredHighlightEnd: Math.min(height, preferredHighlightBegin + view.defaultLineHeight)
        highlightMoveVelocity: -1
        highlightMoveDuration: view.live && !view.instantFollow ? view.options.animationDurationMs : 0
        rightMargin: handleTrack.visible ? handleTrack.width + Math.round(1 * view.uiScale) : 0

        onDraggingChanged: {
            if (dragging)
                view.browse()
            else if (view.browsing)
                returnTimer.restart()
        }

        Item {
            id: handleTrack
            z: 20
            anchors.top: parent.top
            anchors.bottom: parent.bottom
            anchors.right: parent.right
            anchors.rightMargin: Math.round(1 * view.uiScale)
            width: Math.round(6 * view.uiScale)
            readonly property real maxScroll: Math.max(0, list.contentHeight - list.height)
            readonly property real handleLen: list.contentHeight > 0 ? Math.max(Math.round(18 * view.uiScale), height * height / list.contentHeight) : 0
            readonly property real travel: Math.max(1, height - handleLen)
            readonly property real handleY: maxScroll > 0 ? travel * Math.max(0, Math.min(1, list.contentY / maxScroll)) : 0
            property real dragStartOffset: -1
            visible: maxScroll > 0

            Rectangle {
                x: 0
                y: handleTrack.handleY
                width: handleTrack.width
                height: handleTrack.handleLen
                radius: Math.round(3 * view.uiScale)
                color: handleArea.pressed && handleTrack.dragStartOffset >= 0 ? view.colors.lyricsScrollHandlePressed : handleArea.containsMouse ? view.colors.lyricsScrollHandleHover : view.colors.lyricsScrollHandle
            }

            MouseArea {
                id: handleArea
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.LeftButton
                onPressed: mouse => {
                    if (!view.acceptInput)
                        return
                    view.browse()
                    if (mouse.y >= handleTrack.handleY && mouse.y <= handleTrack.handleY + handleTrack.handleLen) {
                        handleTrack.dragStartOffset = mouse.y - handleTrack.handleY
                    } else {
                        const step = mouse.y > handleTrack.handleY + handleTrack.handleLen ? list.height : -list.height
                        list.contentY = Math.max(0, Math.min(handleTrack.maxScroll, list.contentY + step))
                        handleTrack.dragStartOffset = handleTrack.handleLen / 2
                    }
                }
                onPositionChanged: mouse => {
                    if (pressed && handleTrack.dragStartOffset >= 0) {
                        view.browse()
                        const top = Math.max(0, Math.min(handleTrack.travel, mouse.y - handleTrack.dragStartOffset))
                        list.contentY = Math.round(top / handleTrack.travel * handleTrack.maxScroll)
                    }
                }
                onReleased: handleTrack.dragStartOffset = -1
                onCanceled: handleTrack.dragStartOffset = -1
            }
        }

        header: Item {
            width: 1
            height: Math.max(0, Math.round(list.height * view.options.centerPosition - 15 * view.uiScale))
        }

        footer: Item {
            width: 1
            height: Math.max(0, Math.round(list.height * (1 - view.options.centerPosition) - 15 * view.uiScale))
        }

        WheelHandler {
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            onWheel: event => {
                if (!view.acceptInput)
                    return
                view.browse()
                const step = event.pixelDelta.y !== 0 ? event.pixelDelta.y : Math.round(event.angleDelta.y / 120 * 54 * view.uiScale)
                const maxScroll = Math.max(0, list.contentHeight - list.height)
                list.contentY = Math.max(0, Math.min(maxScroll, list.contentY - step))
            }
        }

        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.RightButton
            onClicked: {
                view.cancelInteraction()
                view.follow(false)
            }
        }

        delegate: Item {
            id: rowItem

            required property int index
            required property string text
            required property int startMs
            required property int endMs
            required property var words
            required property bool plain

            readonly property var appearance: MediaV2Logic.lyricRowAppearance(index, view.currentLine, view.browsing, view.options, view.lyrics.rows.timed)
            readonly property string rowState: appearance.state
            readonly property bool isCurrent: !plain && view.lyrics.rows.timed && index === view.currentLine
            readonly property bool lineFinished: isCurrent && endMs >= 0 && view.playheadMs >= 0 && view.playheadMs >= endMs
            readonly property bool isSweeping: isCurrent && view.sweepEnabled && !lineFinished && view.playheadMs >= 0 && (words.length > 0 || view.options.lineSweep)
            readonly property bool isStepWords: isCurrent && !view.sweepEnabled && words.length > 0 && view.playheadMs >= 0
            readonly property bool isBold: {
                const b = view.options[rowState + "Bold"]
                return b !== null && b !== undefined ? !!b : view.options.fontWeight >= 700
            }
            readonly property bool isItalic: !!view.options[rowState + "Italic"]
            readonly property bool isUnderline: !!view.options[rowState + "Underline"]
            readonly property bool isStrike: !!view.options[rowState + "Strikethrough"]
            readonly property color stateInk: rowState === "before" ? view.beforeInk : rowState === "after" ? view.afterInk : (lineFinished ? view.beforeInk : view.currentInk)
            readonly property color rowBgColor: rowState === "before" ? view.colors.lyricsBeforeBackground : rowState === "after" ? view.colors.lyricsAfterBackground : (lineFinished ? view.colors.lyricsBeforeBackground : view.colors.lyricsCurrentBackground)
            readonly property bool glowActive: !plain && isCurrent && !lineFinished && view.options.glowEnabled && view.options.glowRadius > 0 && view.options.glowStrength > 0
            readonly property real glowBlurNorm: Math.min(1, Math.max(0, view.options.glowRadius / 16))
            readonly property real glowAlphaNorm: Math.min(1, Math.max(0, view.options.glowStrength))
            readonly property real softPx: view.options.sweepSoftness * view.basePixelSize
            readonly property real scaleOriginX: view.options.alignment === "center" ? width / 2 : view.options.alignment === "right" ? width - view.hMargin - view.bgPad : view.hMargin + view.bgPad

            property var cachedSweepParts: []
            property string stepMarkup: ""
            property string lastStepKey: ""
            property var rowCapture: null

            function rebuildSweepParts() {
                if (!isCurrent || !view.sweepEnabled || plain || baseText.width <= 0 || text.length === 0) {
                    cachedSweepParts = []
                    return
                }
                const parts = []
                if (words.length > 0) {
                    for (let i = 0; i < words.length; i++) {
                        const w = words[i]
                        const rects = visualRectsForRange(w.start, w.start + w.length)
                        parts.push({
                            startMs: w.startMs,
                            endMs: w.endMs,
                            rtl: !!w.rtl,
                            rects: rects
                        })
                    }
                } else if (view.options.lineSweep) {
                    const nextStart = index + 1 < view.lyrics.rows.starts.length ? view.lyrics.rows.starts[index + 1] : -1
                    const end = MediaV2Logic.lineSweepEnd(startMs, endMs, nextStart, view.options.lineSweepMaxMs)
                    parts.push({
                        startMs: startMs,
                        endMs: end,
                        rtl: /[\u0590-\u08FF]/.test(text),
                        rects: visualRectsForRange(0, text.length)
                    })
                }
                cachedSweepParts = parts
            }

            function visualRectsForRange(rangeStart: int, rangeEnd: int): var {
                const out = []
                if (rangeEnd <= rangeStart)
                    return out
                let pos = rangeStart
                let guard = 0
                while (pos < rangeEnd && guard < 32) {
                    guard++
                    const r0 = baseText.positionToRectangle(pos)
                    const rEnd = baseText.positionToRectangle(rangeEnd)
                    if (Math.abs(r0.y - rEnd.y) < 1) {
                        const left = Math.min(r0.x, rEnd.x)
                        const w = Math.abs(rEnd.x - r0.x)
                        if (w > 0)
                            out.push({ x: left, y: r0.y, w: w, h: r0.height })
                        break
                    }
                    let lo = pos
                    let hi = rangeEnd
                    while (lo < hi) {
                        const mid = (lo + hi + 1) >> 1
                        const rm = baseText.positionToRectangle(mid)
                        if (Math.abs(rm.y - r0.y) < 1)
                            lo = mid
                        else
                            hi = mid - 1
                    }
                    const rLast = baseText.positionToRectangle(lo)
                    const advance = lo < rangeEnd && !/\s/.test(text.charAt(lo)) ? Math.max(4, view.basePixelSize * 0.55) : 0
                    const left = Math.min(r0.x, rLast.x)
                    const w = Math.abs(rLast.x - r0.x) + advance
                    if (w > 0)
                        out.push({ x: left, y: r0.y, w: w, h: r0.height })
                    pos = lo + 1
                }
                return out
            }

            function updateStepMarkup() {
                if (!isStepWords) {
                    if (stepMarkup !== "") {
                        stepMarkup = ""
                        lastStepKey = ""
                    }
                    return
                }
                const pos = Math.round(view.playheadMs)
                const states = []
                for (let i = 0; i < words.length; i++) {
                    const w = words[i]
                    const active = pos >= w.startMs && (w.endMs >= 0 ? pos < w.endMs : true)
                    states.push(active ? "2" : pos >= w.startMs ? "1" : "0")
                }
                const key = states.join(",")
                if (key === lastStepKey)
                    return
                lastStepKey = key
                const beforeStr = view.beforeInk.toString()
                const activeStr = view.currentInk.toString()
                const afterCol = Qt.rgba(view.afterInk.r, view.afterInk.g, view.afterInk.b, view.afterInk.a * view.options.unsungOpacity).toString()
                let html = ""
                for (let i = 0; i < words.length; i++) {
                    const w = words[i]
                    const chunk = MediaV2Logic.escapeHtml(text.slice(w.start, w.start + w.length))
                    const col = states[i] === "2" ? activeStr : states[i] === "1" ? beforeStr : afterCol
                    html += `<font color="${col}">${chunk}</font>`
                }
                stepMarkup = html
            }

            width: list.width - list.rightMargin
            height: appearance.visible ? Math.max(view.defaultLineHeight, Math.ceil(baseText.contentHeight + 2 * view.bgPad)) + view.lineSpacingPx : 0
            visible: appearance.visible
            opacity: appearance.opacity
            scale: appearance.scale
            transformOrigin: view.options.alignment === "center" ? Item.Center : view.options.alignment === "right" ? Item.Right : Item.Left

            Behavior on opacity {
                enabled: view.live
                NumberAnimation { duration: view.options.animationDurationMs; easing.type: Easing.OutCubic }
            }
            Behavior on scale {
                enabled: view.live
                NumberAnimation { duration: view.options.animationDurationMs; easing.type: Easing.OutCubic }
            }

            onIsSweepingChanged: rebuildSweepParts()
            onWidthChanged: if (isSweeping) Qt.callLater(() => { if (rowItem) rowItem.rebuildSweepParts() })
            onTextChanged: if (isSweeping) Qt.callLater(() => { if (rowItem) rowItem.rebuildSweepParts() })

            Connections {
                target: view
                enabled: rowItem.isStepWords
                function onPlayheadMsChanged() {
                    rowItem.updateStepMarkup()
                }
            }
            onIsStepWordsChanged: updateStepMarkup()

            Item {
                id: rowBox
                x: view.hMargin
                y: Math.max(0, (rowItem.height - view.lineSpacingPx - height) / 2)
                width: Math.max(1, rowItem.width - 2 * view.hMargin)
                height: Math.ceil(baseText.contentHeight + 2 * view.bgPad)

                Rectangle {
                    visible: rowItem.rowBgColor.a > 0 && baseText.paintedWidth > 0
                    x: view.options.alignment === "center" ? Math.max(0, (rowBox.width - baseText.paintedWidth) / 2 - view.bgPad) : view.options.alignment === "right" ? Math.max(0, rowBox.width - baseText.paintedWidth - 2 * view.bgPad) : 0
                    y: 0
                    width: Math.min(rowBox.width, baseText.paintedWidth + 2 * view.bgPad)
                    height: rowBox.height
                    radius: Math.round(view.options.backgroundRadius * view.uiScale)
                    color: rowItem.rowBgColor
                }

                TextEdit {
                    id: baseText
                    x: view.bgPad
                    y: view.bgPad
                    width: Math.max(1, rowBox.width - 2 * view.bgPad)
                    text: rowItem.text
                    textFormat: TextEdit.PlainText
                    readOnly: true
                    selectByMouse: false
                    activeFocusOnPress: false
                    wrapMode: TextEdit.Wrap
                    horizontalAlignment: view.textAlignment
                    font.family: view.resolvedFamily
                    font.pixelSize: view.basePixelSize
                    font.weight: view.options.fontWeight
                    font.bold: rowItem.isBold
                    font.italic: rowItem.isItalic
                    font.underline: rowItem.isUnderline
                    font.strikeout: rowItem.isStrike
                    color: rowItem.isSweeping ? Qt.rgba(view.currentInk.r, view.currentInk.g, view.currentInk.b, view.currentInk.a * view.options.unsungOpacity) : rowItem.stateInk
                    opacity: rowItem.isStepWords ? 0 : 1
                    layer.enabled: rowItem.glowActive && !(rowItem.isSweeping && view.options.glowTarget === "sung")
                    layer.effect: MultiEffect {
                        shadowEnabled: true
                        shadowColor: view.resolvedGlowColor
                        shadowBlur: rowItem.glowBlurNorm
                        shadowOpacity: rowItem.glowAlphaNorm
                        shadowHorizontalOffset: 0
                        shadowVerticalOffset: 0
                    }

                    Behavior on color {
                        enabled: view.live
                        ColorAnimation { duration: view.options.animationDurationMs; easing.type: Easing.OutCubic }
                    }
                }

                Text {
                    visible: rowItem.isStepWords
                    anchors.fill: baseText
                    text: rowItem.stepMarkup
                    textFormat: Text.StyledText
                    wrapMode: Text.Wrap
                    horizontalAlignment: view.textAlignment
                    font: baseText.font
                    layer.enabled: rowItem.glowActive
                    layer.effect: MultiEffect {
                        shadowEnabled: true
                        shadowColor: view.resolvedGlowColor
                        shadowBlur: rowItem.glowBlurNorm
                        shadowOpacity: rowItem.glowAlphaNorm
                        shadowHorizontalOffset: 0
                        shadowVerticalOffset: 0
                    }
                }

                Item {
                    id: sungContainer
                    anchors.fill: baseText
                    visible: rowItem.isSweeping
                    layer.enabled: visible && rowItem.glowActive && view.options.glowTarget === "sung"
                    layer.effect: MultiEffect {
                        shadowEnabled: true
                        shadowColor: view.resolvedGlowColor
                        shadowBlur: rowItem.glowBlurNorm
                        shadowOpacity: rowItem.glowAlphaNorm
                        shadowHorizontalOffset: 0
                        shadowVerticalOffset: 0
                    }

                    Item {
                        id: sungSource
                        anchors.fill: parent
                        visible: false
                        layer.enabled: sungContainer.visible

                        TextEdit {
                            anchors.fill: parent
                            text: rowItem.text
                            textFormat: TextEdit.PlainText
                            readOnly: true
                            selectByMouse: false
                            activeFocusOnPress: false
                            wrapMode: TextEdit.Wrap
                            horizontalAlignment: view.textAlignment
                            font: baseText.font
                            color: view.currentInk
                        }
                    }

                    MultiEffect {
                        id: sungMasked
                        anchors.fill: parent
                        source: sungSource
                        maskEnabled: true
                        maskSource: sweepMask
                        maskThresholdMin: 0.5
                        maskSpreadAtMin: 1.0
                    }
                }

                Item {
                    id: sweepMask
                    x: baseText.x
                    y: baseText.y
                    width: baseText.width
                    height: baseText.height
                    visible: false
                    layer.enabled: sungContainer.visible

                    Rectangle {
                        anchors.fill: parent
                        color: "transparent"
                    }

                    Repeater {
                        model: rowItem.isSweeping ? rowItem.cachedSweepParts : []

                        Item {
                            id: partItem
                            required property var modelData
                            readonly property real progress: MediaV2Logic.wordProgress(modelData.startMs, modelData.endMs, view.playheadMs)
                            readonly property bool rtl: !!modelData.rtl
                            readonly property real totalWidth: {
                                let sum = 0
                                for (let i = 0; i < modelData.rects.length; i++)
                                    sum += modelData.rects[i].w
                                return sum
                            }

                            Repeater {
                                model: partItem.modelData.rects

                                Item {
                                    required property var modelData
                                    required property int index
                                    readonly property real priorWidth: {
                                        let sum = 0
                                        const rects = partItem.modelData.rects
                                        for (let i = 0; i < index; i++)
                                            sum += rects[i].w
                                        return sum
                                    }
                                    readonly property real frac: partItem.rtl ? (partItem.progress >= 0.5 ? 1 : 0) : Math.max(0, Math.min(1, (partItem.progress * partItem.totalWidth - priorWidth) / Math.max(1e-5, modelData.w)))
                                    readonly property real edge: modelData.w * frac
                                    readonly property real soft: rowItem.softPx

                                    x: modelData.x
                                    y: modelData.y
                                    width: modelData.w
                                    height: modelData.h
                                    clip: true
                                    visible: frac > 0 && modelData.w > 0

                                    Rectangle {
                                        x: 0
                                        y: 0
                                        width: parent.frac >= 1 || parent.soft <= 0 ? parent.width : Math.max(0, parent.edge - parent.soft / 2)
                                        height: parent.height
                                        color: "white"
                                    }

                                    Rectangle {
                                        visible: parent.frac > 0 && parent.frac < 1 && parent.soft > 0
                                        x: Math.max(0, parent.edge - parent.soft / 2)
                                        y: 0
                                        width: parent.soft
                                        height: parent.height
                                        gradient: Gradient {
                                            orientation: Gradient.Horizontal
                                            GradientStop { position: 0; color: "white" }
                                            GradientStop { position: 1; color: "transparent" }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }

            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.LeftButton
                onPressed: mouse => {
                    view.keyboardIndex = rowItem.index
                    view.forceActiveFocus(Qt.MouseFocusReason)
                    if (view.acceptInput && !rowItem.plain && view.player.canSeek && view.player.seekRevision >= 0) {
                        rowItem.rowCapture = {
                            sessionId: view.player.sessionId,
                            seekRevision: view.player.seekRevision,
                            documentId: view.lyrics.documentId,
                            startMs: rowItem.startMs,
                            plain: rowItem.plain,
                            px: mouse.x,
                            py: mouse.y,
                            dragged: false
                        }
                    } else {
                        rowItem.rowCapture = null
                    }
                }
                onPositionChanged: mouse => {
                    if (rowItem.rowCapture && Math.hypot(mouse.x - rowItem.rowCapture.px, mouse.y - rowItem.rowCapture.py) > view.options.dragThreshold * view.uiScale) {
                        rowItem.rowCapture.dragged = true
                        view.browse()
                    }
                }
                onCanceled: rowItem.rowCapture = null
                onReleased: mouse => {
                    const cap = rowItem.rowCapture
                    rowItem.rowCapture = null
                    if (cap && !cap.dragged && !list.dragging && Math.hypot(mouse.x - cap.px, mouse.y - cap.py) <= view.options.dragThreshold * view.uiScale)
                        view.commitSeek(cap)
                }
            }
        }
    }
}
