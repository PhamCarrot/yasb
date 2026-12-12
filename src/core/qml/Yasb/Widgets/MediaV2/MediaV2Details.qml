pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import Yasb
import "mediav2.js" as MediaV2Logic

Item {
    id: details

    objectName: "mediaV2Details"
    required property NowPlaying player
    required property AudioOutput audio
    required property QtObject settings
    required property bool live
    required property string fontFamily
    required property real openScale
    required property var labels
    required property bool multiple
    required property real previewPosition
    property color titleColor: settings.popupTitleColor
    property color secondaryColor: settings.popupSecondaryColor
    property color accentColor: settings.popupFillColor
    property Item selector: null

    signal focused(Item item)
    signal beginSeek
    signal previewRequested(real position)
    signal seekRequested(real fraction)

    readonly property real uiScale: settings.scale
    readonly property var layout: MediaV2Logic.detailLayout(settings.popupDetailOrder, sectionHeights(), MediaV2Logic.s(6, uiScale), height)

    function sectionHeights(): var {
        const inline = settings.popupTimestamps === "inline"
        const hidden = settings.popupTimestamps === "hidden"
        const factor = settings.popupControlSize / 43
        return {
            title: MediaV2Logic.s(25, uiScale),
            artist: MediaV2Logic.s(18, uiScale),
            output: MediaV2Logic.s(22, uiScale),
            timeline: inline || hidden ? MediaV2Logic.s(50, uiScale) : MediaV2Logic.s(50, uiScale) + MediaV2Logic.s(4, uiScale) + MediaV2Logic.s(15, uiScale),
            controls: Math.round(43 * factor * uiScale)
        }
    }

    function reveals(): var {
        const items = []
        for (let index = 0; index < sectionRepeater.count; index++)
            items.push(sectionRepeater.itemAt(index))
        return items
    }

    function sectionNamed(name: string): Item {
        for (let index = 0; index < sectionRepeater.count; index++) {
            const item = sectionRepeater.itemAt(index)
            if (item && item.section === name)
                return item
        }
        return null
    }

    function sliderItem(): Item {
        const section = sectionNamed("timeline")
        return section ? section.contentItem?.slider ?? null : null
    }

    function controlItem(name: string): Item {
        const section = sectionNamed("controls")
        return section ? section.contentItem?.button(name) ?? null : null
    }

    Repeater {
        id: sectionRepeater
        model: details.settings.popupDetailOrder

        RevealItem {
            id: section
            required property string modelData
            required property int index
            readonly property string section: modelData
            readonly property Item contentItem: loader.item
            objectName: "mediaV2Section_" + modelData
            width: details.width
            height: details.layout.heights[index] ?? 0
            y: details.layout.positions[index] ?? 0
            delay: modelData === "timeline" || modelData === "controls" ? 230 : 150
            offsetX: modelData === "controls" ? 0 : modelData === "timeline" ? MediaV2Logic.s(18, details.uiScale) : MediaV2Logic.s(25, details.uiScale)
            offsetY: modelData === "controls" ? MediaV2Logic.s(18, details.uiScale) : modelData === "timeline" ? MediaV2Logic.s(9, details.uiScale) : 0
            back: modelData === "timeline" || modelData === "controls"
            speedScale: details.openScale

            Loader {
                id: loader
                anchors.fill: parent
                sourceComponent: section.modelData === "title" ? titleSection : section.modelData === "artist" ? artistSection : section.modelData === "output" ? outputSection : section.modelData === "timeline" ? timelineSection : controlsSection
            }
        }
    }

    component Chip: Rectangle {
        property alias text: label.text
        property color textColor: details.secondaryColor
        height: MediaV2Logic.s(22, details.uiScale)
        radius: MediaV2Logic.s(details.settings.borderRadius, details.uiScale)
        color: details.settings.popupChipColor

        Text {
            id: label
            anchors.fill: parent
            anchors.leftMargin: MediaV2Logic.s(10, details.uiScale)
            anchors.rightMargin: MediaV2Logic.s(10, details.uiScale)
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
            color: parent.textColor
            font: Qt.font({ family: details.fontFamily, pixelSize: MediaV2Logic.s(11.5, details.uiScale) })
        }
    }

    Component {
        id: titleSection
        MediaText {
            objectName: "mediaV2PopupTitle"
            text: MediaV2Logic.mediaTitle(details.player.available, details.player.title, details.player.playing, details.player.metadataReady)
            font: Qt.font({ family: details.fontFamily, pixelSize: MediaV2Logic.s(19, details.uiScale), weight: Font.Bold })
            color: details.titleColor
            scrollable: details.settings.popupScrollTitle
            speed: details.settings.popupScrollSpeed
            delay: details.settings.popupScrollDelay
            live: details.live
            ToolTip.visible: titleHover.containsMouse
            ToolTip.delay: 500
            ToolTip.text: [details.player.title, details.player.albumTitle].filter(value => value).join("\n") || text

            MouseArea {
                id: titleHover
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.NoButton
            }
        }
    }

    Component {
        id: artistSection
        MediaText {
            objectName: "mediaV2PopupArtist"
            text: details.player.available ? qsTr("By %1").arg(details.player.artist || qsTr("Unknown artist")) : ""
            font: Qt.font({ family: details.fontFamily, pixelSize: MediaV2Logic.s(13.5, details.uiScale) })
            color: details.secondaryColor
            scrollable: details.settings.popupScrollArtist
            speed: details.settings.popupScrollSpeed
            delay: details.settings.popupScrollDelay
            live: details.live
        }
    }

    Component {
        id: outputSection
        Item {
            objectName: "mediaV2Output"
            readonly property int gap: MediaV2Logic.s(9, details.uiScale)

            Chip {
                objectName: "mediaV2Device"
                width: details.multiple ? parent.width - parent.gap - MediaV2Logic.s(140, details.uiScale) : Math.floor((parent.width - parent.gap) / 2)
                text: details.audio.deviceName || qsTr("No output device")
                Accessible.name: text
            }

            Chip {
                objectName: "mediaV2Via"
                visible: !details.multiple
                x: parent.width - width
                width: parent.width - parent.gap - Math.floor((parent.width - parent.gap) / 2)
                text: qsTr("Via %1").arg(details.player.available ? details.player.appName : qsTr("Offline"))
                textColor: details.settings.popupChipTextColor
                Accessible.name: qsTr("Media player selection")
                Accessible.description: qsTr("%1; active player: %2").arg(details.player.pinned ? qsTr("Pinned") : qsTr("Automatic selection")).arg(details.player.available ? details.player.appName : qsTr("Offline"))
            }

            Loader {
                active: details.multiple
                x: parent.width - MediaV2Logic.s(140, details.uiScale)
                width: MediaV2Logic.s(140, details.uiScale)
                height: MediaV2Logic.s(22, details.uiScale)

                sourceComponent: PlayerSelector {
                    objectName: "mediaV2Selector"
                    uiScale: details.uiScale
                    cornerRadius: MediaV2Logic.s(details.settings.borderRadius, details.uiScale)
                    fontFamily: details.fontFamily
                    label: details.player.available ? details.player.appName : qsTr("Offline")
                    model: [qsTr("Automatic")].concat(details.labels)
                    currentIndex: details.player.pinned ? 1 + details.player.sessions.findIndex(session => session.sessionId === details.player.manualSessionId) : 0
                    baseColor: details.settings.popupChipColor
                    hoverColor: details.settings.popupChipHoverColor
                    textColor: details.settings.popupChipTextColor
                    hoverTextColor: details.settings.popupChipHoverTextColor
                    menuColor: details.settings.popupMenuColor
                    menuBorderColor: details.settings.popupMenuBorderColor
                    menuTextColor: details.settings.popupMenuTextColor
                    menuSelectedColor: details.settings.popupMenuSelectedColor
                    menuSelectedTextColor: details.settings.popupMenuSelectedTextColor
                    Accessible.name: qsTr("Media player selection")
                    Accessible.description: qsTr("%1; active player: %2").arg(details.player.pinned ? qsTr("Pinned") : qsTr("Automatic selection")).arg(label)
                    Component.onCompleted: details.selector = this
                    Component.onDestruction: if (details.selector === this) details.selector = null
                    onActivated: index => {
                        details.sliderItem()?.cancelInteraction()
                        if (index === 0)
                            details.player.automaticSelection()
                        else
                            details.player.selectSession(details.player.sessions[index - 1].sessionId)
                    }
                }
            }
        }
    }

    Component {
        id: timelineSection
        MediaV2Timeline {
            player: details.player
            settings: details.settings
            live: details.live
            fontFamily: details.fontFamily
            previewPosition: details.previewPosition
            secondaryColor: details.secondaryColor
            accentColor: details.accentColor
            onInteractionStarted: details.beginSeek()
            onPreviewRequested: position => details.previewRequested(position)
            onSeekRequested: fraction => details.seekRequested(fraction)
            onFocused: item => details.focused(item)
        }
    }

    Component {
        id: controlsSection
        MediaV2Transport {
            player: details.player
            settings: details.settings
            live: details.live
            onFocused: item => details.focused(item)
        }
    }
}
