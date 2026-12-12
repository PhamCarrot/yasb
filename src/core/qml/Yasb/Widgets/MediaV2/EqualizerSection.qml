pragma ComponentBehavior: Bound

import QtQuick
import Yasb
import "mediav2.js" as MediaV2Logic

Item {
    id: section

    required property QtObject settings
    required property Item effectParent
    required property NowPlaying player
    property real effectRadius: 0
    property real uiScale: 1
    property real openScale: 1
    property string fontFamily: ""
    property string iconFontFamily: ""
    property bool live: true
    property int activeIndex: popupState.tab
    property bool acceptInput: true
    property bool started: false
    property string actionShown: ""
    property bool settling: false
    readonly property alias eq: equalizer
    signal seekRequested(real seconds, var identity)
    readonly property alias equalizerPage: equalizerPage
    readonly property alias audioPage: audioPage
    readonly property alias lyricsPage: lyricsPage
    readonly property alias header: headerReveal
    readonly property QtObject options: settings.equalizer
    readonly property QtObject colors: settings.sectionColors
    readonly property int radius: MediaV2Logic.s(settings.borderRadius, uiScale)

    function start() {
        if (started)
            return
        started = true
        equalizer.start()
    }

    function reveals() {
        const items = [headerReveal, equalizerPage.presetsReveal]
        for (let index = 0; index < 10; index++)
            items.push(equalizerPage.column(index))
        if (activeIndex === 1)
            items.push(audioPage.balanceCard, audioPage.flagsCard, audioPage.dynamicsCard)
        return items
    }

    function exitPlan(item: Item): var {
        if (item === headerReveal)
            return [30, 130, Easing.InCubic]
        if (item === equalizerPage.presetsReveal)
            return [0, 130, Easing.InBack]
        return [0, 150, Easing.InExpo]
    }

    function cancelGestures(index: int) {
        if (index === 0)
            equalizerPage.cancelInteractions()
        else if (index === 1)
            audioPage.cancelInteractions()
        else
            lyricsPage.cancelInteraction()
    }

    function select(index: int) {
        if (!acceptInput || index === activeIndex || index < 0 || index > 2)
            return
        cancelGestures(activeIndex)
        equalizer.setPageActive(index === 0)
        equalizer.setAudioActive(index === 1)
        if (index !== 0)
            equalizerPage.settle()
        activeIndex = index
    }

    function suspend() {
        acceptInput = false
        for (let index = 0; index < 3; index++)
            cancelGestures(index)
        equalizer.setPageActive(false)
        equalizer.setAudioActive(false)
        equalizerPage.settle()
    }

    function resume() {
        acceptInput = true
        equalizer.setPageActive(activeIndex === 0)
        equalizer.setAudioActive(activeIndex === 1)
    }

    function finish() {
        settling = true
        actionSlot.width = Qt.binding(() => actionSlot.target)
        presetSlot.width = Qt.binding(() => section.activeIndex === 0 ? presetSlot.contentWidth : 0)
        for (const page of [equalizerPageHolder, audioPageHolder, lyricsPageHolder]) {
            page.offset = Qt.binding(() => page.selected ? 0 : page.index < section.activeIndex ? -1 : 1)
            page.fade = Qt.binding(() => page.selected ? 1 : 0)
        }
        settling = false
    }

    function actionWidth(): int {
        if (activeIndex === 0 && equalizer.applyVisible)
            return Math.max(MediaV2Logic.s(68, uiScale), Math.ceil(actionMetrics.advanceWidth(equalizer.applyText)) + MediaV2Logic.s(26, uiScale))
        if (activeIndex === 1)
            return Math.max(MediaV2Logic.s(84, uiScale), Math.ceil(actionMetrics.advanceWidth(qsTr("Reset"))) + MediaV2Logic.s(46, uiScale))
        return 0
    }

    function showAction() {
        if (activeIndex === 0 && equalizer.applyVisible)
            actionShown = "apply"
        else if (activeIndex === 1)
            actionShown = "reset"
    }

    onActiveIndexChanged: {
        popupState.tab = activeIndex
        showAction()
    }
    Component.onCompleted: showAction()

    MediaPopupState {
        id: popupState
    }

    MediaEqualizer {
        id: equalizer
        backend: section.options.backend
        initialPreset: section.options.preset
        customBands: section.options.customBands
        apoEnabled: section.options.apoEnabled
        processor: section.options.apoProcessor
        nativeLibrary: section.options.apoNativeLibrary
        nativeSha256: section.options.apoNativeSha256
        autoPreamp: section.options.apoAutoPreamp
        preampDb: section.options.apoPreampDb
        manageInclude: section.options.apoManageInclude
        onPresent: (values, motion) => equalizerPage.present(values, motion)
        onEffect: if (section.options.presetEffect !== "none") equalizerPage.trigger()
        onCancelInteractions: equalizerPage.cancelInteractions()
        onApplyVisibleChanged: if (applyVisible && section.activeIndex === 0) section.actionShown = "apply"
        Component.onDestruction: shutdown()
    }

    onLiveChanged: equalizer.setVisible(live)

    FontMetrics {
        id: actionMetrics
        font.family: section.fontFamily
        font.pixelSize: MediaV2Logic.s(11.5, section.uiScale)
    }

    FontMetrics {
        id: captionMetrics
        font.family: section.fontFamily
        font.pixelSize: MediaV2Logic.s(13, section.uiScale)
        font.bold: true
    }

    Shortcut {
        sequence: "Ctrl+Tab"
        enabled: section.live && section.acceptInput
        onActivated: section.select((section.activeIndex + 1) % 3)
    }

    Shortcut {
        sequence: "Ctrl+Shift+Tab"
        enabled: section.live && section.acceptInput
        onActivated: section.select((section.activeIndex + 2) % 3)
    }

    RevealItem {
        id: headerReveal
        objectName: "mediaV2EqualizerHeader"
        width: section.width
        height: MediaV2Logic.s(26, section.uiScale)
        delay: 370
        duration: 710
        offsetY: MediaV2Logic.s(12, section.uiScale)
        speedScale: section.openScale

        SegmentTabs {
            id: tabs
            objectName: "mediaV2SectionTabs"
            width: MediaV2Logic.s(224, section.uiScale)
            height: MediaV2Logic.s(26, section.uiScale)
            model: [qsTr("Equalizer"), qsTr("Audio"), qsTr("Lyrics")]
            currentIndex: section.activeIndex
            enabled: section.acceptInput
            live: section.live
            uiScale: section.uiScale
            fontFamily: section.fontFamily
            fontSize: MediaV2Logic.s(11.5, section.uiScale)
            tabPadding: MediaV2Logic.s(5, section.uiScale)
            cornerRadius: section.radius
            color: section.colors.tabsBackground
            textColor: section.colors.tabText
            selectedColor: section.colors.tabSelected
            selectedTextColor: section.colors.tabSelectedText
            disabledTextColor: section.colors.tabText
            selectedDisabledColor: section.colors.tabSelected
            selectedDisabledTextColor: section.colors.tabSelectedText
            focusColor: section.colors.tabFocus
            Accessible.name: qsTr("Media sections")
            onActivated: index => section.select(index)
        }

        Row {
            id: actions
            x: section.width - width
            height: MediaV2Logic.s(26, section.uiScale)
            spacing: MediaV2Logic.s(6, section.uiScale)

            AudioSwitch {
                objectName: "mediaV2Adaptive"
                visible: section.activeIndex === 0
                width: MediaV2Logic.s(108, section.uiScale)
                height: MediaV2Logic.s(26, section.uiScale)
                compact: true
                text: qsTr("Dynamic")
                checked: section.eq.adaptive
                enabled: section.eq.audioAvailable
                enhanced: section.settings.audio.motion === "enhanced"
                live: section.live
                uiScale: section.uiScale
                fontFamily: section.fontFamily
                fontSize: MediaV2Logic.s(11.5, section.uiScale)
                textColor: section.colors.switchText
                onColor: section.colors.switchOn
                offColor: section.colors.switchOff
                Accessible.name: qsTr("Dynamic equalizer")
                Accessible.description: section.eq.dynamicHelp
                onToggled: checked => section.eq.updateAudio("adaptive", checked)
            }

            HeaderButton {
                id: stereoTestButton
                objectName: "mediaV2StereoTestButton"
                visible: section.activeIndex === 1
                width: Math.max(MediaV2Logic.s(64, section.uiScale), Math.ceil(actionMetrics.advanceWidth(text)) + MediaV2Logic.s(26, section.uiScale))
                height: MediaV2Logic.s(26, section.uiScale)
                radius: section.radius
                uiScale: section.uiScale
                fontFamily: section.fontFamily
                text: section.eq.stereoTesting ? qsTr("Stop") : qsTr("Test")
                enabled: section.acceptInput
                textColor: section.eq.stereoTesting ? section.colors.applyText : section.colors.resetText
                baseColor: section.eq.stereoTesting ? section.colors.applyBackground : section.colors.resetBackground
                hoverColor: section.eq.stereoTesting ? section.colors.applyHover : section.colors.resetHover
                pressedColor: section.eq.stereoTesting ? section.colors.applyPressed : section.colors.resetHover
                disabledTextColor: section.colors.resetDisabledText
                disabledColor: section.colors.resetBackground
                Accessible.name: section.eq.stereoTesting ? qsTr("Stop stereo test") : qsTr("Start stereo test")
                Accessible.description: section.eq.stereoTestStatus
                onClicked: section.eq.toggleStereoTest()
            }

            Item {
                id: actionSlot
                objectName: "mediaV2ActionSlot"
                readonly property int target: section.actionWidth()
                property int contentWidth: Math.max(1, target)
                width: target
                height: MediaV2Logic.s(26, section.uiScale)
                clip: true
                onTargetChanged: if (target > 0) contentWidth = target

                Behavior on width {
                    enabled: section.live && !section.settling
                    NumberAnimation { duration: 400; easing.type: Easing.OutCubic }
                }

                HeaderButton {
                    objectName: "mediaV2Apply"
                    visible: section.actionShown === "apply" && actionSlot.width > 0
                    x: Math.max(0, actionSlot.contentWidth - actionSlot.width)
                    width: actionSlot.contentWidth
                    height: actionSlot.height
                    radius: section.radius
                    uiScale: section.uiScale
                    fontFamily: section.fontFamily
                    text: section.eq.applyText
                    enabled: section.eq.applyEnabled && section.activeIndex === 0
                    textColor: section.colors.applyText
                    baseColor: section.colors.applyBackground
                    hoverColor: section.colors.applyHover
                    pressedColor: section.colors.applyPressed
                    disabledTextColor: section.colors.applyDisabledText
                    disabledColor: "transparent"
                    Accessible.name: section.eq.applyName
                    Accessible.description: section.eq.statusDetail
                    onClicked: section.eq.applyAction()
                }

                HeaderButton {
                    objectName: "mediaV2AudioReset"
                    visible: section.actionShown === "reset" && actionSlot.width > 0
                    x: Math.max(0, actionSlot.contentWidth - actionSlot.width)
                    width: actionSlot.contentWidth
                    height: actionSlot.height
                    radius: section.radius
                    uiScale: section.uiScale
                    fontFamily: section.fontFamily
                    iconFontFamily: section.iconFontFamily
                    text: qsTr("Reset")
                    glyph: "reset"
                    enabled: section.eq.audioAvailable && section.activeIndex === 1
                    textColor: section.colors.resetText
                    baseColor: section.colors.resetBackground
                    hoverColor: section.colors.resetHover
                    pressedColor: section.colors.resetHover
                    disabledTextColor: section.colors.resetDisabledText
                    disabledColor: section.colors.resetBackground
                    Accessible.name: qsTr("Reset audio settings")
                    onClicked: section.eq.resetAudio()
                }
            }

            Item {
                id: presetSlot
                objectName: "mediaV2PresetSlot"
                readonly property int contentWidth: Math.max(1, Math.ceil(captionMetrics.advanceWidth(section.eq.caption)) + MediaV2Logic.s(12, section.uiScale))
                width: section.activeIndex === 0 ? contentWidth : 0
                height: MediaV2Logic.s(26, section.uiScale)
                clip: true
                opacity: Math.max(0, Math.min(1, width / contentWidth))

                Behavior on width {
                    enabled: section.live && !section.settling
                    NumberAnimation { duration: 400; easing.type: Easing.OutCubic }
                }

                Text {
                    objectName: "mediaV2PresetCaption"
                    x: Math.max(0, presetSlot.contentWidth - presetSlot.width)
                    width: presetSlot.contentWidth
                    height: presetSlot.height
                    leftPadding: MediaV2Logic.s(12, section.uiScale)
                    verticalAlignment: Text.AlignVCenter
                    text: section.eq.caption
                    color: section.colors.currentText
                    font.family: section.fontFamily
                    font.pixelSize: MediaV2Logic.s(13, section.uiScale)
                    font.bold: true
                    Accessible.description: section.eq.statusDetail
                }
            }

            HeaderButton {
                id: retrySlot
                objectName: "mediaV2LyricsRetry"
                visible: section.activeIndex === 2 && section.lyricsPage.retryVisible
                width: Math.max(MediaV2Logic.s(54, section.uiScale), Math.ceil(actionMetrics.advanceWidth(text)) + MediaV2Logic.s(26, section.uiScale))
                height: MediaV2Logic.s(26, section.uiScale)
                radius: section.radius
                uiScale: section.uiScale
                fontFamily: section.fontFamily
                text: section.lyricsPage.retryText === "Search" ? qsTr("Search") : qsTr("Retry")
                enabled: section.lyricsPage.retryEnabled
                textColor: section.colors.retryText
                baseColor: section.colors.retryBackground
                hoverColor: section.colors.retryHover
                pressedColor: section.colors.retryHover
                disabledTextColor: section.colors.retryDisabledText
                disabledColor: section.colors.retryBackground
                Accessible.name: section.lyricsPage.retryText === "Search" ? qsTr("Search lyrics") : qsTr("Retry lyric lookup")
                onClicked: section.lyricsPage.model.retry()
            }
        }
    }

    Item {
        id: viewport
        objectName: "mediaV2SectionViewport"
        y: MediaV2Logic.s(26, section.uiScale) + MediaV2Logic.s(16, section.uiScale)
        width: section.width
        height: section.height - y
        clip: true

        SectionPage {
            id: equalizerPageHolder
            index: 0

            EqualizerPage {
                id: equalizerPage
                objectName: "mediaV2EqualizerPage"
                anchors.fill: parent
                eq: equalizer
                options: section.options
                colors: section.colors
                radius: section.radius
                uiScale: section.uiScale
                openScale: section.openScale
                fontFamily: section.fontFamily
                live: section.live
                active: section.activeIndex === 0 && section.acceptInput
                enabled: active
            }
        }

        SectionPage {
            id: audioPageHolder
            index: 1

            AudioPage {
                id: audioPage
                objectName: "mediaV2AudioPage"
                anchors.fill: parent
                eq: equalizer
                options: section.settings.audio
                colors: section.colors
                radius: section.radius
                uiScale: section.uiScale
                openScale: section.openScale
                fontFamily: section.fontFamily
                live: section.live
                active: section.activeIndex === 1 && section.acceptInput
                playing: section.player.playing
                enabled: active
            }
        }

        SectionPage {
            id: lyricsPageHolder
            index: 2

            LyricsPage {
                id: lyricsPage
                objectName: "mediaV2LyricsPage"
                anchors.fill: parent
                options: section.settings.lyrics
                colors: section.colors
                player: section.player
                uiScale: section.uiScale
                fontFamily: section.fontFamily
                iconFontFamily: section.iconFontFamily
                live: section.live
                shown: section.live && lyricsPageHolder.visible
                active: section.activeIndex === 2 && section.acceptInput
                enabled: active
                onSeekRequested: (seconds, identity) => section.seekRequested(seconds, identity)
            }
        }
    }

    component SectionPage: Item {
        id: holder
        required property int index
        readonly property bool selected: section.activeIndex === index
        property real offset: selected ? 0 : index < section.activeIndex ? -1 : 1
        property real fade: selected ? 1 : 0
        x: Math.round(offset * (viewport.width + MediaV2Logic.s(24, section.uiScale)))
        width: viewport.width
        height: viewport.height
        opacity: fade
        visible: fade > 0 || selected

        Behavior on offset {
            enabled: section.live && !section.settling
            NumberAnimation { duration: 400; easing.type: Easing.OutQuart }
        }
        Behavior on fade {
            enabled: section.live && !section.settling
            NumberAnimation { duration: 250; easing.type: Easing.OutCubic }
        }
    }

    EqualizerEffects {
        parent: section.effectParent
        anchors.fill: parent
        equalizerPage: equalizerPage
        accentColor: section.colors.eqAccent
        uiScale: section.uiScale
        effectRadius: section.effectRadius
        live: section.live
        pageVisible: section.activeIndex === 0
    }
}
