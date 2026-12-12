import QtQuick
import QtQuick.Controls
import QtQuick.Shapes

Rectangle {
    id: button

    property string action: "play"
    property bool playing: false
    property string shape: "rounded"
    property real shapeRadius: 10
    property real iconSize: 16
    property color iconColor: "transparent"
    property color hoverColor: "transparent"
    property color hoverIconColor: "transparent"
    property color pressedColor: "transparent"
    property color disabledColor: "transparent"
    property color disabledIconColor: "transparent"
    property color baseColor: "transparent"
    property bool live: true
    signal activated

    readonly property bool hovered: area.containsMouse
    readonly property bool down: area.pressed || spaceDown
    property bool spaceDown: false
    property real visualScale: 1
    property real availability: enabled ? 1 : 0.5
    property real morph: playing ? 1 : 0
    property real flash: 0
    readonly property string label: action === "play" ? (playing ? qsTr("Pause") : qsTr("Play")) : action === "previous" ? qsTr("Previous") : qsTr("Next")

    function animateScale(target: real, duration: int) {
        scaleMotion.stop()
        scaleMotion.to = target
        scaleMotion.duration = duration
        scaleMotion.start()
    }

    function pressed() {
        animateScale(1.08, 250)
    }

    function released() {
        animateScale(hovered ? 1.04 : 1, 420)
    }

    function click() {
        if (!enabled)
            return
        flashMotion.stop()
        flash = 0.4
        flashMotion.start()
        scaleMotion.stop()
        visualScale = 1.1
        released()
        activated()
    }

    radius: shape === "circle" ? Math.min(width, height) / 2 : shape === "square" ? 0 : shapeRadius
    color: !enabled ? disabledColor : down ? pressedColor : hovered ? hoverColor : baseColor
    activeFocusOnTab: enabled
    Accessible.role: Accessible.Button
    Accessible.name: label
    Accessible.onPressAction: click()
    ToolTip.visible: hovered && live
    ToolTip.delay: 500
    ToolTip.text: label

    Behavior on availability {
        enabled: button.live
        NumberAnimation { duration: 180; easing.type: Easing.OutCubic }
    }
    Behavior on morph {
        enabled: button.live
        NumberAnimation { duration: 180; easing.type: Easing.OutCubic }
    }

    onEnabledChanged: {
        if (!enabled) {
            spaceDown = false
            released()
        }
    }
    onLiveChanged: {
        if (!live) {
            scaleMotion.stop()
            flashMotion.stop()
            visualScale = 1
            flash = 0
        }
    }

    Keys.onPressed: event => {
        if (event.key === Qt.Key_Space && !event.isAutoRepeat && enabled) {
            spaceDown = true
            pressed()
            event.accepted = true
        }
    }
    Keys.onReleased: event => {
        if (event.key === Qt.Key_Space && !event.isAutoRepeat && spaceDown) {
            spaceDown = false
            click()
            event.accepted = true
        }
    }

    NumberAnimation {
        id: scaleMotion
        target: button
        property: "visualScale"
        easing.type: Easing.OutQuint
    }

    NumberAnimation {
        id: flashMotion
        target: button
        property: "flash"
        to: 0
        duration: 400
        easing.type: Easing.OutExpo
    }

    Rectangle {
        anchors.fill: parent
        radius: button.radius
        color: Qt.rgba(1, 1, 1, Math.round(button.flash * 255) / 255)
        visible: button.flash > 0
    }

    Item {
        id: glyph
        anchors.centerIn: parent
        width: 24
        height: 24
        scale: button.iconSize / 24 * button.visualScale

        readonly property color ink: !button.enabled ? button.disabledIconColor : button.hovered ? button.hoverIconColor : button.iconColor

        Shape {
            anchors.fill: parent
            visible: button.action === "play"
            preferredRendererType: Shape.CurveRenderer
            opacity: button.availability * (1 - button.morph)

            ShapePath {
                strokeWidth: -1
                fillColor: glyph.ink
                PathSvg {
                    path: "M5.5 2 L22 12 L5.5 22 Z"
                }
            }
        }

        Shape {
            anchors.fill: parent
            visible: button.action === "play"
            preferredRendererType: Shape.CurveRenderer
            opacity: button.availability * button.morph

            ShapePath {
                strokeWidth: -1
                fillColor: glyph.ink
                PathRectangle {
                    x: 4.8
                    y: 2.8
                    width: 5.2
                    height: 18.4
                    radius: 1.1
                }
                PathRectangle {
                    x: 14
                    y: 2.8
                    width: 5.2
                    height: 18.4
                    radius: 1.1
                }
            }
        }

        Shape {
            anchors.fill: parent
            visible: button.action !== "play"
            preferredRendererType: Shape.CurveRenderer
            opacity: button.availability
            transform: Scale {
                origin.x: 12
                xScale: button.action === "previous" ? -1 : 1
            }

            ShapePath {
                strokeWidth: -1
                fillColor: glyph.ink
                PathSvg {
                    path: "M2.8 3.5 L15.4 12 L2.8 20.5 Z"
                }
                PathRectangle {
                    x: 17
                    y: 3.5
                    width: 3
                    height: 17
                    radius: 0.8
                }
            }
        }
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        enabled: button.enabled
        cursorShape: button.enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
        onContainsMouseChanged: {
            if (containsMouse && button.enabled)
                button.animateScale(1.04, 250)
            else if (!containsMouse)
                button.animateScale(1, 250)
        }
        onPressed: button.pressed()
        onReleased: button.released()
        onClicked: button.click()
    }
}
