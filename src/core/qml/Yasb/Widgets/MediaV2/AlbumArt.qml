pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Effects

Item {
    id: art

    property string source: ""
    property string identity: ""
    property string shape: "rounded"
    property real radius: 10
    property color fallbackColor: "transparent"
    property color accentColor: "transparent"
    property bool live: true
    property int extent: 448
    property string previous: ""
    property string current: ""
    property string shownIdentity: ""
    property real mix: 1

    function sync() {
        if (identity !== shownIdentity) {
            shownIdentity = identity
            fade.stop()
            previous = ""
            current = source
            mix = 1
            return
        }
        if (source === current)
            return
        if (mix >= 0.5)
            previous = current
        current = source
        if (live) {
            mix = 0
            fade.restart()
        } else {
            fade.stop()
            mix = 1
        }
    }

    onSourceChanged: Qt.callLater(sync)
    onIdentityChanged: Qt.callLater(sync)
    onMixChanged: if (mix >= 1) previous = ""
    Component.onCompleted: {
        shownIdentity = identity
        current = source
    }

    NumberAnimation {
        id: fade
        target: art
        property: "mix"
        from: 0
        to: 1
        duration: 600
        easing.type: Easing.InOutQuad
    }

    component Cover: Item {
        id: cover
        required property string url
        anchors.fill: parent

        Rectangle {
            anchors.fill: parent
            radius: mask.radius
            color: art.fallbackColor
        }

        Image {
            id: image
            anchors.fill: parent
            source: cover.url
            sourceSize: Qt.size(art.extent, art.extent)
            fillMode: Image.PreserveAspectCrop
            smooth: true
            mipmap: true
            visible: false
        }

        Item {
            anchors.fill: parent
            visible: image.status === Image.Ready
            layer.enabled: true
            layer.effect: MultiEffect {
                maskEnabled: true
                maskSource: mask
                maskThresholdMin: 0.5
                maskSpreadAtMin: 1
            }

            Image {
                anchors.fill: parent
                source: image.source
                sourceSize: image.sourceSize
                fillMode: Image.PreserveAspectCrop
                smooth: true
                mipmap: true
            }

            Rectangle {
                anchors.fill: parent
                color: Qt.rgba(49 / 255, 50 / 255, 68 / 255, 0.15)
            }
        }

        Text {
            anchors.centerIn: parent
            visible: image.status !== Image.Ready
            text: "\u266b"
            color: art.accentColor
            font.pixelSize: Math.max(12, Math.round(art.width * 0.5))
        }
    }

    Rectangle {
        id: mask
        anchors.fill: parent
        radius: art.shape === "circle" ? width / 2 : art.shape === "square" ? 0 : art.radius
        visible: false
        layer.enabled: true
    }

    Cover {
        objectName: "mediaV2ArtPrevious"
        url: art.previous
        visible: art.mix < 1
    }

    Cover {
        objectName: "mediaV2ArtCurrent"
        url: art.current
        opacity: art.mix
    }
}
