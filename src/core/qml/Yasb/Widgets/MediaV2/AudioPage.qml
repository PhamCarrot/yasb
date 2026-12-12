pragma ComponentBehavior: Bound

import QtQuick
import Yasb
import "mediav2.js" as MediaV2Logic

Item {
    id: page

    required property MediaEqualizer eq
    required property QtObject options
    property int radius: 8
    required property QtObject colors
    property real uiScale: 1
    property real openScale: 1
    property string fontFamily: ""
    property bool live: true
    property bool active: false
    property bool playing: false
    property var levels: [0, 0]
    readonly property bool enhanced: options.motion === "enhanced"
    readonly property bool stereoAvailable: eq.audioAvailable && !eq.mono
    property bool holding: false
    readonly property alias balanceCard: balanceReveal
    readonly property alias flagsCard: flagsReveal
    readonly property alias dynamicsCard: dynamicsReveal
    property real dragValue: 0
    readonly property real target: holding ? dragValue : eq.balance * 100
    property real presented: target

    function percentages(balance: real): var {
        return [qsTr("L  %1%").arg(Math.round((1 - Math.max(0, balance)) * 100)), qsTr("%1%  R").arg(Math.round((1 + Math.min(0, balance)) * 100))]
    }

    function replay() {
        balanceReveal.replay()
        flagsReveal.replay()
        dynamicsReveal.replay()
    }

    function cancelInteractions() {
        balance.cancelInteraction()
    }

    Behavior on presented {
        enabled: page.enhanced && page.live && !page.holding
        NumberAnimation { duration: 220; easing.type: Easing.OutCubic }
    }

    onVisibleChanged: if (visible && live) {
        eq.syncAudio()
        replay()
    }

    Loader {
        id: meterLoader
        active: page.options.meters && page.active && page.playing && page.visible && page.live
        sourceComponent: Item {
            readonly property alias levels: audio.levels

            AudioLevels {
                id: audio
                bands: 16
                stereo: true
                freqMin: 50
                freqMax: 12000
                sensitivity: 50
                smoothness: 40
                autoGain: false
                framerate: 30
                running: true
            }
        }
        onActiveChanged: if (!active) page.levels = [0, 0]
    }

    Connections {
        target: meterLoader.item
        ignoreUnknownSignals: true

        function onLevelsChanged() {
            if (meterLoader.item)
                page.levels = MediaV2Logic.meterLevels(meterLoader.item.levels, page.eq.mono, page.eq.swap, page.eq.balance, page.levels)
        }
    }

    Timer {
        interval: 200
        repeat: true
        running: page.visible && page.live && page.active
        onTriggered: page.eq.syncAudio()
    }

    component Card: Rectangle {
        id: card
        property bool pressed: false
        radius: page.radius
        color: page.enhanced && card.pressed ? page.colors.audioCardPressed : page.enhanced && cardHover.hovered ? page.colors.audioCardHover : page.colors.audioCard

        HoverHandler {
            id: cardHover
        }

        TapHandler {
            enabled: page.enhanced
            gesturePolicy: TapHandler.WithinBounds
            onPressedChanged: card.pressed = pressed
        }
    }

    component Fading: Text {
        id: fading
        property string shown
        color: page.colors.audioText
        font.family: page.fontFamily
        onShownChanged: {
            text = shown
            if (page.enhanced && page.live && page.visible) {
                fade.stop()
                fade.start()
            }
        }
        Component.onCompleted: text = shown

        NumberAnimation {
            id: fade
            target: fading
            property: "opacity"
            from: 0.2
            to: 1
            duration: 200
        }
    }

    RevealItem {
        id: balanceReveal
        y: MediaV2Logic.s(9, page.uiScale)
        width: page.width
        height: MediaV2Logic.s(82, page.uiScale)
        duration: 560
        offsetY: MediaV2Logic.s(14, page.uiScale)
        speedScale: page.openScale

        Card {
            objectName: "mediaV2AudioBalanceCard"
            anchors.fill: parent
            Accessible.description: page.options.meters ? qsTr("Level meters show the playing source with balance, mono and swap applied here.") : ""

            Item {
                id: scale
                x: MediaV2Logic.s(14, page.uiScale)
                y: MediaV2Logic.s(5, page.uiScale)
                width: parent.width - 2 * MediaV2Logic.s(14, page.uiScale)
                height: MediaV2Logic.s(45, page.uiScale)
                opacity: page.stereoAvailable ? 1 : 0.45

                Behavior on opacity {
                    enabled: page.live
                    NumberAnimation { duration: 150 }
                }

                Repeater {
                    model: [25, 18, 25, 18, 33, 18, 25, 18, 25]

                    Rectangle {
                        required property int modelData
                        required property int index
                        readonly property real level: index < 4 ? page.levels[0] : page.levels[1]
                        readonly property real lit: index === 4 ? 0 : Math.max(0, Math.min(1, level * 4 - (Math.abs(index - 4) - 1)))
                        readonly property color base: page.colors.audioText
                        readonly property color accent: page.colors.balanceFill
                        width: (index === 4 ? 3 : 2) * page.uiScale
                        height: modelData * page.uiScale
                        radius: width / 2
                        x: 11 * page.uiScale + index * Math.max(0, scale.width - 22 * page.uiScale) / 8 - width / 2
                        y: (scale.height - height) / 2
                        color: lit > 0 ? Qt.rgba(base.r + (accent.r - base.r) * lit, base.g + (accent.g - base.g) * lit, base.b + (accent.b - base.b) * lit, 0.32 + 0.58 * lit) : Qt.rgba(base.r, base.g, base.b, index === 4 ? 0.7 : 0.32)
                    }
                }

                BalanceSlider {
                    id: balance
                    objectName: "mediaV2AudioBalance"
                    anchors.fill: parent
                    uiScale: page.uiScale
                    value: page.presented
                    enabled: page.stereoAvailable
                    live: page.live
                    grooveColor: page.colors.balanceGroove
                    handleColor: page.colors.balanceHandle
                    handleDisabledColor: page.colors.balanceHandleDisabled
                    fillColor: page.colors.balanceFill
                    Accessible.name: qsTr("Stereo balance")
                    Accessible.description: qsTr("Left minus one hundred, center zero, right one hundred. Inactive in mono.")
                    onPressedChanged: {
                        page.dragValue = value
                        page.holding = pressed
                    }
                    onMoved: value => {
                        page.dragValue = value
                        page.holding = true
                        page.eq.updateAudio("balance", value / 100)
                        page.holding = pressed
                    }
                }
            }

            Row {
                x: MediaV2Logic.s(14, page.uiScale)
                y: scale.y + scale.height
                width: parent.width - 2 * MediaV2Logic.s(14, page.uiScale)
                height: parent.height - y - MediaV2Logic.s(9, page.uiScale)
                readonly property var shown: page.percentages(page.presented / 100)

                Text {
                    objectName: "mediaV2AudioLeft"
                    width: parent.width / 4
                    height: parent.height
                    verticalAlignment: Text.AlignVCenter
                    text: parent.shown[0]
                    color: page.colors.audioPercentage
                    font.family: page.fontFamily
                    font.pixelSize: MediaV2Logic.s(11.5, page.uiScale)
                    font.bold: true
                }

                Fading {
                    objectName: "mediaV2AudioBalanceText"
                    width: parent.width / 2
                    height: parent.height
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    shown: page.eq.balanceText
                    color: page.colors.audioValue
                    font.pixelSize: MediaV2Logic.s(11.5, page.uiScale)
                    font.bold: true
                }

                Text {
                    objectName: "mediaV2AudioRight"
                    width: parent.width / 4
                    height: parent.height
                    horizontalAlignment: Text.AlignRight
                    verticalAlignment: Text.AlignVCenter
                    text: parent.shown[1]
                    color: page.colors.audioPercentage
                    font.family: page.fontFamily
                    font.pixelSize: MediaV2Logic.s(11.5, page.uiScale)
                    font.bold: true
                }
            }
        }
    }

    RevealItem {
        id: flagsReveal
        y: balanceReveal.y + balanceReveal.height + MediaV2Logic.s(8, page.uiScale)
        width: page.width
        height: MediaV2Logic.s(54, page.uiScale)
        delay: 70
        duration: 560
        offsetY: MediaV2Logic.s(14, page.uiScale)
        speedScale: page.openScale

        Row {
            anchors.fill: parent
            spacing: MediaV2Logic.s(8, page.uiScale)

            Repeater {
                model: [[qsTr("Mono audio"), "mono"], [qsTr("Swap L/R"), "swap"]]

                Card {
                    id: flag
                    required property var modelData
                    objectName: "mediaV2AudioFlag_" + modelData[1]
                    width: (flagsReveal.width - MediaV2Logic.s(8, page.uiScale)) / 2
                    height: flagsReveal.height

                    AudioSwitch {
                        objectName: "mediaV2Audio_" + flag.modelData[1]
                        x: MediaV2Logic.s(14, page.uiScale)
                        y: MediaV2Logic.s(7, page.uiScale)
                        width: parent.width - 2 * MediaV2Logic.s(14, page.uiScale)
                        height: parent.height - 2 * MediaV2Logic.s(7, page.uiScale)
                        text: flag.modelData[0]
                        checked: flag.modelData[1] === "mono" ? page.eq.mono : page.eq.swap
                        enabled: flag.modelData[1] === "mono" ? page.eq.audioAvailable : page.stereoAvailable
                        enhanced: page.enhanced
                        live: page.live
                        uiScale: page.uiScale
                        fontFamily: page.fontFamily
                        fontSize: MediaV2Logic.s(12, page.uiScale)
                        textColor: page.colors.audioText
                        onColor: page.colors.switchOn
                        offColor: page.colors.switchOff
                        Accessible.description: flag.modelData[1] === "swap" ? qsTr("Exchanges left and right stereo channels. Inactive in mono.") : ""
                        onToggled: checked => page.eq.updateAudio(flag.modelData[1], checked)
                    }
                }
            }
        }
    }

    RevealItem {
        id: dynamicsReveal
        y: flagsReveal.y + flagsReveal.height + MediaV2Logic.s(8, page.uiScale)
        width: page.width
        height: MediaV2Logic.s(46, page.uiScale)
        delay: 150
        duration: 560
        offsetY: MediaV2Logic.s(14, page.uiScale)
        speedScale: page.openScale

        Card {
            objectName: "mediaV2AudioDynamicsCard"
            anchors.fill: parent

            Text {
                x: MediaV2Logic.s(14, page.uiScale)
                width: parent.width - x - dynamics.width - MediaV2Logic.s(14, page.uiScale)
                height: parent.height
                verticalAlignment: Text.AlignVCenter
                text: qsTr("Dynamic range")
                color: page.colors.audioText
                font.family: page.fontFamily
                font.pixelSize: MediaV2Logic.s(12, page.uiScale)
            }

            SegmentTabs {
                id: dynamics
                objectName: "mediaV2AudioDynamics"
                x: parent.width - width - MediaV2Logic.s(14, page.uiScale)
                y: Math.round((parent.height - height) / 2)
                width: MediaV2Logic.s(210, page.uiScale)
                height: MediaV2Logic.s(28, page.uiScale)
                model: [qsTr("Off"), qsTr("Balanced"), qsTr("Night")]
                currentIndex: page.eq.dynamics
                enabled: page.eq.audioAvailable
                animated: true
                enhanced: page.enhanced
                live: page.live
                uiScale: page.uiScale
                fontFamily: page.fontFamily
                fontSize: MediaV2Logic.s(11.5, page.uiScale)
                tabPadding: MediaV2Logic.s(6, page.uiScale)
                cornerRadius: page.radius
                color: page.colors.tabsBackground
                textColor: page.colors.tabText
                selectedColor: page.colors.tabSelected
                selectedTextColor: page.colors.tabSelectedText
                disabledTextColor: page.colors.tabDisabledText
                selectedDisabledColor: page.colors.tabSelectedDisabled
                selectedDisabledTextColor: page.colors.tabSelectedDisabledText
                focusColor: page.colors.tabFocus
                Accessible.name: qsTr("Dynamics mode")
                onActivated: index => page.eq.updateAudio("dynamics", index)
            }
        }
    }

    Fading {
        objectName: "mediaV2AudioStatus"
        y: dynamicsReveal.y + dynamicsReveal.height + MediaV2Logic.s(8, page.uiScale)
        width: page.width
        wrapMode: Text.WordWrap
        textFormat: Text.PlainText
        shown: page.eq.stereoTestStatus || page.eq.audioText
        color: page.colors.audioStatus
        font.pixelSize: MediaV2Logic.s(11, page.uiScale)
        Accessible.name: shown
        Accessible.description: page.eq.stereoTestStatus || page.eq.audioDetail
    }
}
