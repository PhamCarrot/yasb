pragma ComponentBehavior: Bound

import QtQuick

Rectangle {
    id: tabs

    property var model: []
    property int currentIndex: 0
    property bool animated: false
    property bool enhanced: false
    property bool live: true
    property real uiScale: 1
    property string fontFamily: ""
    property int fontSize: 12
    property int tabPadding: 5
    property real cornerRadius: 8
    property color textColor: "transparent"
    property color selectedColor: "transparent"
    property color selectedTextColor: "transparent"
    property color disabledTextColor: "transparent"
    property color selectedDisabledColor: "transparent"
    property color selectedDisabledTextColor: "transparent"
    property color focusColor: "transparent"
    property real position: currentIndex
    property real origin: currentIndex
    signal activated(int index)

    readonly property int count: model.length
    readonly property int margin: Math.max(1, Math.round(uiScale))
    readonly property real tabWidth: count > 0 ? (width - 2 * margin) / count : width

    function tabLeft(index: int): real {
        return margin + index * tabWidth
    }

    function select(index: int) {
        if (!enabled || index < 0 || index >= count || index === currentIndex)
            return
        activated(index)
    }

    color: "transparent"
    radius: cornerRadius
    activeFocusOnTab: true
    Accessible.role: Accessible.PageTabList

    onCurrentIndexChanged: {
        motion.stop()
        if (animated && live) {
            origin = position
            motion.to = currentIndex
            motion.start()
        } else {
            origin = currentIndex
            position = currentIndex
        }
    }

    Keys.onLeftPressed: select(currentIndex - 1)
    Keys.onRightPressed: select(currentIndex + 1)

    NumberAnimation {
        id: motion
        target: tabs
        property: "position"
        duration: 250
        easing.type: Easing.OutCubic
    }

    Rectangle {
        id: highlight
        readonly property real done: tabs.origin === tabs.currentIndex ? 1 : Math.max(0, Math.min(1, (tabs.position - tabs.origin) / (tabs.currentIndex - tabs.origin)))
        readonly property bool rightward: tabs.currentIndex > tabs.origin
        readonly property real lead: 1 - Math.pow(1 - done, 2)
        readonly property real trail: done * done
        readonly property real plainLeft: tabs.tabLeft(0) + Math.max(0, Math.min(tabs.count - 1, tabs.position)) * tabs.tabWidth
        readonly property real startLeft: tabs.tabLeft(Math.round(tabs.origin))
        readonly property real stopLeft: tabs.tabLeft(tabs.currentIndex)
        readonly property real leftEdge: tabs.enhanced && tabs.origin !== tabs.currentIndex ? startLeft + (stopLeft - startLeft) * (rightward ? trail : lead) : plainLeft
        readonly property real rightEdge: tabs.enhanced && tabs.origin !== tabs.currentIndex ? startLeft + tabs.tabWidth + (stopLeft - startLeft) * (rightward ? lead : trail) : plainLeft + tabs.tabWidth
        x: leftEdge
        y: tabs.margin
        width: Math.max(1, rightEdge - leftEdge)
        height: tabs.height - 2 * tabs.margin
        visible: tabs.count > 0
        color: tabs.enabled ? tabs.selectedColor : tabs.selectedDisabledColor
        topLeftRadius: tabs.position < 0.5 ? tabs.cornerRadius : 0
        bottomLeftRadius: topLeftRadius
        topRightRadius: tabs.position > tabs.count - 1.5 ? tabs.cornerRadius : 0
        bottomRightRadius: topRightRadius
        border.width: tabs.activeFocus ? tabs.margin : 0
        border.color: tabs.focusColor
    }

    Repeater {
        model: tabs.model

        Item {
            id: tab
            required property string modelData
            required property int index
            x: tabs.tabLeft(index)
            width: tabs.tabWidth
            height: tabs.height
            Accessible.role: Accessible.PageTab
            Accessible.name: modelData
            Accessible.selected: tabs.currentIndex === index

            Text {
                anchors.fill: parent
                leftPadding: tabs.tabPadding
                rightPadding: tabs.tabPadding
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                elide: Text.ElideRight
                text: tab.modelData
                color: tabs.enabled ? tabs.textColor : tabs.disabledTextColor
                font.family: tabs.fontFamily
                font.pixelSize: tabs.fontSize
            }

            Item {
                x: Math.max(0, highlight.x - tab.x)
                width: Math.max(0, Math.min(tab.width, highlight.x + highlight.width - tab.x) - x)
                height: tab.height
                clip: true

                Text {
                    x: -parent.x
                    width: tab.width
                    height: tab.height
                    leftPadding: tabs.tabPadding
                    rightPadding: tabs.tabPadding
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    text: tab.modelData
                    color: tabs.enabled ? tabs.selectedTextColor : tabs.selectedDisabledTextColor
                    font.family: tabs.fontFamily
                    font.pixelSize: tabs.fontSize
                }
            }

            MouseArea {
                anchors.fill: parent
                enabled: tabs.enabled
                onClicked: {
                    tabs.forceActiveFocus(Qt.MouseFocusReason)
                    tabs.select(tab.index)
                }
            }
        }
    }
}
