pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import QtQuick.Shapes
import "mediav2.js" as MediaV2Logic

ComboBox {
    id: selector

    property string label: ""
    property real uiScale: 1
    property real cornerRadius: 8
    property color baseColor: "transparent"
    property color hoverColor: "transparent"
    property color textColor: "transparent"
    property color hoverTextColor: "transparent"
    property color chevronColor: "transparent"
    property color menuColor: "transparent"
    property color menuBorderColor: "transparent"
    property color menuTextColor: "transparent"
    property color menuSelectedColor: "transparent"
    property color menuSelectedTextColor: "transparent"
    property string fontFamily: ""
    readonly property bool menuActive: popup.visible
    readonly property real menuWidth: {
        let widest = 0
        const entries = model ?? []
        for (let index = 0; index < entries.length; index++)
            widest = Math.max(widest, metrics.advanceWidth(entries[index]))
        return Math.ceil(widest) + 2 * MediaV2Logic.s(8, uiScale) + MediaV2Logic.s(12, uiScale) + MediaV2Logic.s(6, uiScale) + 2 * MediaV2Logic.s(4, uiScale)
    }

    activeFocusOnTab: true
    hoverEnabled: true
    font.family: fontFamily
    font.pixelSize: MediaV2Logic.s(11.5, uiScale)
    leftPadding: MediaV2Logic.s(10, uiScale)
    rightPadding: MediaV2Logic.s(18, uiScale)
    topPadding: 0
    bottomPadding: 0
    displayText: label

    FontMetrics {
        id: metrics
        font: selector.font
    }

    background: Rectangle {
        radius: selector.cornerRadius
        color: selector.hovered ? selector.hoverColor : selector.baseColor
    }

    contentItem: Text {
        text: selector.displayText
        font: selector.font
        color: selector.hovered ? selector.hoverTextColor : selector.textColor
        horizontalAlignment: Text.AlignRight
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        rightPadding: 2
    }

    indicator: Item {
        x: selector.width - MediaV2Logic.s(18, selector.uiScale)
        width: MediaV2Logic.s(18, selector.uiScale)
        height: selector.height

        Shape {
            id: chevron
            readonly property real unit: selector.font.pixelSize / 12
            x: Math.round((parent.width - width) / 2)
            y: Math.round((parent.height - height) / 2)
            width: selector.font.pixelSize
            height: width
            preferredRendererType: Shape.CurveRenderer

            ShapePath {
                strokeColor: selector.chevronColor
                strokeWidth: 1.6 * chevron.unit
                fillColor: "transparent"
                capStyle: ShapePath.RoundCap
                joinStyle: ShapePath.RoundJoin
                startX: 2 * chevron.unit
                startY: 4 * chevron.unit
                PathLine { x: 6 * chevron.unit; y: 8 * chevron.unit }
                PathLine { x: 10 * chevron.unit; y: 4 * chevron.unit }
            }
        }
    }

    delegate: ItemDelegate {
        id: entry
        required property int index
        required property var modelData
        width: ListView.view ? ListView.view.width : implicitWidth
        height: Math.max(MediaV2Logic.s(26, selector.uiScale), implicitContentHeight)
        leftPadding: MediaV2Logic.s(8, selector.uiScale)
        rightPadding: MediaV2Logic.s(8, selector.uiScale)
        highlighted: selector.highlightedIndex === index
        font: selector.font
        Accessible.name: modelData
        Accessible.checkable: true
        Accessible.checked: selector.currentIndex === index

        background: Rectangle {
            radius: Math.max(2, selector.cornerRadius - MediaV2Logic.s(2, selector.uiScale))
            color: entry.highlighted ? selector.menuSelectedColor : "transparent"
        }

        contentItem: Row {
            spacing: MediaV2Logic.s(6, selector.uiScale)

            Text {
                width: MediaV2Logic.s(12, selector.uiScale)
                anchors.verticalCenter: parent.verticalCenter
                text: selector.currentIndex === entry.index ? "\u2713" : ""
                font: selector.font
                color: entry.highlighted ? selector.menuSelectedTextColor : selector.menuTextColor
            }

            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: entry.modelData
                font: selector.font
                color: entry.highlighted ? selector.menuSelectedTextColor : selector.menuTextColor
            }
        }
    }

    popup: Popup {
        popupType: Popup.Window
        y: selector.height
        width: Math.max(selector.width, selector.menuWidth)
        implicitHeight: Math.min(list.contentHeight, MediaV2Logic.s(26, selector.uiScale) * 7) + 2 * padding
        padding: MediaV2Logic.s(4, selector.uiScale)

        background: Rectangle {
            color: selector.menuColor
            border.width: 1
            border.color: selector.menuBorderColor
            radius: selector.cornerRadius
        }

        contentItem: ListView {
            id: list
            clip: true
            implicitHeight: contentHeight
            model: selector.popup.visible ? selector.delegateModel : null
            currentIndex: selector.highlightedIndex
            boundsBehavior: Flickable.StopAtBounds
        }
    }
}
