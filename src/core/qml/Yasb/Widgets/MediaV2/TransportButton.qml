import QtQuick
import QtQuick.Shapes

Rectangle {
    id: button

    property string action: "play"
    property bool playing: false
    property string shape: "rounded"
    property real shapeRadius: 10
    property real iconSize: 16
    property color iconColor: "#9399b2"
    property color hoverColor: "#45475a"
    property color hoverIconColor: "#cdd6f4"
    property color pressedColor: "#282939"
    property color disabledColor: "#262637"
    property color disabledIconColor: "#585b70"
    property color baseColor: "#313244"
    signal activated

    readonly property bool hovered: area.containsMouse
    property real visualScale: area.pressed ? 1.08 : hovered && enabled ? 1.04 : 1

    radius: shape === "circle" ? Math.min(width, height) / 2 : shape === "square" ? 0 : shapeRadius
    color: !enabled ? disabledColor : area.pressed ? pressedColor : hovered ? hoverColor : baseColor
    Accessible.role: Accessible.Button
    Accessible.name: action === "play" ? (playing ? "Pause" : "Play") : action === "previous" ? "Previous" : "Next"

    Behavior on visualScale {
        NumberAnimation {
            duration: 250
            easing.type: Easing.OutQuint
        }
    }

    Item {
        id: glyph
        anchors.centerIn: parent
        width: 24
        height: 24
        scale: button.iconSize / 24 * button.visualScale
        opacity: button.enabled ? 1 : 0.5

        readonly property color ink: !button.enabled ? button.disabledIconColor : button.hovered ? button.hoverIconColor : button.iconColor

        Shape {
            anchors.fill: parent
            visible: button.action === "play"
            preferredRendererType: Shape.CurveRenderer

            ShapePath {
                strokeWidth: -1
                fillColor: button.playing ? "transparent" : glyph.ink
                PathSvg {
                    path: "M5.5 2 L22 12 L5.5 22 Z"
                }
            }

            ShapePath {
                strokeWidth: -1
                fillColor: button.playing ? glyph.ink : "transparent"
                PathSvg {
                    path: "M4.8 2.8 h5.2 v18.4 h-5.2 Z M14 2.8 h5.2 v18.4 h-5.2 Z"
                }
            }
        }

        Shape {
            anchors.fill: parent
            visible: button.action !== "play"
            preferredRendererType: Shape.CurveRenderer
            transform: Scale {
                origin.x: 12
                xScale: button.action === "previous" ? -1 : 1
            }

            ShapePath {
                strokeWidth: -1
                fillColor: glyph.ink
                PathSvg {
                    path: "M2.8 3.5 L15.4 12 L2.8 20.5 Z M17 3.5 h3 v17 h-3 Z"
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
        onClicked: button.activated()
    }
}
