from collections.abc import Iterator
from typing import Any, cast

import pytest
from PyQt6 import sip
from PyQt6.QtCore import QMetaObject, QPoint, QPointF, Qt, QUrl
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtQml import QQmlComponent, QQmlEngine, QQmlError
from PyQt6.QtQuick import QQuickItem, QQuickWindow
from PyQt6.QtTest import QTest

from core.qml_types import register_qml_types
from core.services.media_v2.lyrics import LyricsQuery, LyricsService, LyricsState, MediaLyrics
from core.services.media_v2.lyrics import panel as lyrics_panel_module
from core.services.media_v2.lyrics.model import LyricLine, LyricsDocument, LyricWord, parse_lyrics
from core.widget_files import BUILTIN_WIDGETS_DIR
from settings import QML_IMPORT_PATH
from tests.services.media_v2.test_lyrics_rows import Owner
from tests.support.qt import wait

qt_test: Any = QTest


@pytest.fixture
def window(qapp: QGuiApplication) -> Iterator[QQuickWindow]:
    win = QQuickWindow()
    win.resize(600, 260)
    win.show()
    yield win
    win.hide()
    sip.delete(win)


def _load_lyrics_view(
    window: QQuickWindow, monkeypatch: pytest.MonkeyPatch, doc: LyricsDocument | None, **opt_overrides: Any
) -> tuple[QQuickItem, QQuickItem, MediaLyrics, Any, Owner, QQmlEngine]:
    owner = Owner()
    monkeypatch.setattr(lyrics_panel_module.LyricsService, "shared", staticmethod(lambda: owner))
    monkeypatch.setattr(LyricsService, "_shared", owner)
    register_qml_types()
    engine = QQmlEngine()
    engine.addImportPath(QML_IMPORT_PATH)
    warnings: list[str] = []

    def on_warn(errors: list[QQmlError]) -> None:
        warnings.extend(err.toString() for err in errors)

    engine.warnings.connect(on_warn)
    qml_url = QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / "MediaV2" / "Harness.qml"))
    opts_qml = """
    import QtQuick
    import Yasb

    Item {
        id: root
        width: 590
        height: 235
        property alias view: lv
        property alias lyrics: ml
        property alias optionsObj: opts
        property alias fakePlayer: playerObj

        QtObject {
            id: playerObj
            property bool available: true
            property string sessionId: "session"
            property int seekRevision: 1
            property string title: "Song"
            property string artist: "Artist"
            property string albumTitle: ""
            property real duration: 200.0
            property bool timelineKnown: true
            property real position: 1.0
            property bool playing: false
            property real playbackRate: 1.0
            property bool canSeek: true
            signal playerChanged()
        }

        QtObject {
            id: opts
            property string alignment: "left"
            property real centerPosition: 0.44
            property int linesBefore: -1
            property int linesAfter: -1
            property real inactiveOpacity: -1
            property string fontFamily: ""
            property int fontSize: 18
            property int fontWeight: 700
            property int marginHorizontal: 4
            property int marginVertical: 0
            property int marginPlaceholder: 8
            property int lineHeight: 30
            property int lineSpacing: 6
            property int animationDurationMs: 320
            property int browseReturnMs: 4000
            property int dragThreshold: 4
            property var beforeBold: null
            property bool beforeItalic: false
            property bool beforeUnderline: false
            property bool beforeStrikethrough: false
            property var beforeOpacity: null
            property var beforeScale: null
            property var currentBold: null
            property bool currentItalic: false
            property bool currentUnderline: false
            property bool currentStrikethrough: false
            property var currentOpacity: null
            property var currentScale: null
            property var afterBold: null
            property bool afterItalic: false
            property bool afterUnderline: false
            property bool afterStrikethrough: false
            property var afterOpacity: null
            property var afterScale: null
            property int backgroundRadius: 6
            property int backgroundPadding: 4
            property bool glowEnabled: false
            property int glowRadius: 8
            property real glowStrength: 0.6
            property string glowTarget: "line"
            property string wordHighlight: "step"
            property real sweepSoftness: 0.5
            property real unsungOpacity: 0.4
            property bool lineSweep: false
            property int lineSweepMaxMs: 6000
        }

        QtObject {
            id: cols
            property color lyricsText: "#cdd6f4"
            property color lyricsActive: "#cba6f7"
            property color lyricsBefore: "transparent"
            property color lyricsCurrent: "transparent"
            property color lyricsAfter: "transparent"
            property color lyricsBeforeBackground: "transparent"
            property color lyricsCurrentBackground: "transparent"
            property color lyricsAfterBackground: "transparent"
            property color lyricsGlow: "transparent"
            property color lyricsScrollHandle: "#a6adc8"
            property color lyricsScrollHandleHover: "#cba6f7"
            property color lyricsScrollHandlePressed: "#b4befe"
        }

        MediaLyrics {
            id: ml
            player: playerObj
            active: true
            shown: true
        }

        LyricsView {
            id: lv
            anchors.fill: parent
            lyrics: ml
            player: playerObj
            options: opts
            colors: cols
            live: true
            shown: true
            active: true
        }
    }
    """
    comp = QQmlComponent(engine)
    comp.setData(opts_qml.encode(), qml_url)
    root = comp.create()
    assert isinstance(root, QQuickItem), [e.toString() for e in comp.errors()]
    root.setParentItem(window.contentItem())
    opts_obj = root.property("optionsObj")
    for k, v in opt_overrides.items():
        opts_obj.setProperty(k, v)
    ml = root.findChild(MediaLyrics)
    assert ml is not None
    player = root.property("fakePlayer")
    player.playerChanged.emit()
    view = cast(QQuickItem, root.property("view"))
    if doc is not None:
        query = LyricsQuery("Song", "Artist", "", 200000).normalized()
        owner.states[query] = LyricsState("ready", doc)
        owner.changed.emit(query)
    wait(30)
    assert not warnings
    return root, view, ml, player, owner, engine


def test_js_playhead_and_sweep_via_qml_harness(qapp: QGuiApplication) -> None:
    engine = QQmlEngine()
    js_url = QUrl.fromLocalFile(str(BUILTIN_WIDGETS_DIR / "MediaV2" / "mediav2.js"))
    comp = QQmlComponent(engine)
    comp.setData(
        f"""
        import QtQuick
        import "{js_url.toString()}" as Logic
        QtObject {{
            property var state: Logic.createPlayhead()
            property bool passed: false
            property int lineIdx: -1
            property real prog: 0
            property int sweepEnd: 0
            function runCheck() {{
                let now = 100.0
                Logic.samplePlayhead(state, 1000, "s:1", true, 1.0, now)
                now += 0.5
                const p1 = Logic.playheadPosition(state, now)
                Logic.samplePlayhead(state, 1450, "s:1", true, 1.0, now)
                const readings = []
                for (let i = 0; i < 10; i++) {{
                    readings.push(Logic.playheadPosition(state, now))
                    now += 0.05
                }}
                const monotonic = readings.every((v, i) => i === 0 || v >= readings[i - 1])
                const absorbed = Math.abs(readings[0] - 1500) < 0.01 && monotonic
                Logic.samplePlayhead(state, 9000, "s:1", true, 1.0, now)
                const jumped = Math.abs(Logic.playheadPosition(state, now) - 9000) < 0.01
                Logic.samplePlayhead(state, 2000, "s:1", false, 1.0, now)
                const paused = Math.abs(Logic.playheadPosition(state, now) - 2000) < 0.01
                Logic.samplePlayhead(state, null, "", false, 1.0, now)
                const cleared = Logic.playheadPosition(state, now) === null
                lineIdx = Logic.lyricLineAt([1000, 3000, 6000], 3500)
                prog = Logic.wordProgress(1000, 2000, 1500)
                sweepEnd = Logic.lineSweepEnd(1000, -1, 30000, 2000)
                passed = p1 === 1500 && absorbed && jumped && paused && cleared
            }}
        }}
        """.encode(),
        js_url,
    )
    obj = comp.create()
    assert obj is not None, [e.toString() for e in comp.errors()]
    QMetaObject.invokeMethod(obj, "runCheck")
    assert obj.property("passed") is True
    assert obj.property("lineIdx") == 1
    assert obj.property("prog") == pytest.approx(0.5)
    assert obj.property("sweepEnd") == 3000
    sip.delete(obj)


def test_lyrics_view_follow_browse_right_click_and_seek_capture(
    window: QQuickWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    doc = parse_lyrics("\n".join(f"[00:{i:02}]Line {i}" for i in range(50)))
    root, view, ml, player, _owner, engine = _load_lyrics_view(window, monkeypatch, doc)
    try:
        player.setProperty("position", 25.0)
        player.positionChanged.emit()
        wait(450)
        assert view.property("currentLine") == 25
        assert view.property("browsing") is False

        list_view = view.findChild(QQuickItem)
        assert list_view is not None
        item25 = None
        for child in list_view.childItems():
            for sub in child.childItems():
                if sub.property("index") == 25:
                    item25 = sub
                    break
        assert item25 is not None
        center_y = item25.mapToItem(view, QPointF(0, item25.height() / 2)).y()
        assert abs(center_y - view.height() * 0.44) <= 12

        QMetaObject.invokeMethod(view, "browse")
        assert view.property("browsing") is True
        player.setProperty("position", 30.0)
        player.positionChanged.emit()
        assert view.property("browsing") is True

        qt_test.mouseClick(window, Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier, QPoint(20, 30))
        wait(50)
        assert view.property("browsing") is False

        seeks: list[tuple[float, Any]] = []

        def record_seek(sec: float, ident: Any) -> None:
            seeks.append((sec, ident.toVariant() if hasattr(ident, "toVariant") else ident))

        cast(Any, view).seekRequested.connect(record_seek)

        player.setProperty("position", 1.0)
        player.setProperty("seekRevision", 2)
        player.playerChanged.emit()
        wait(450)

        target_pt = QPoint(40, int(view.height() * 0.44))
        qt_test.mousePress(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, target_pt)
        player.setProperty("seekRevision", 3)
        player.playerChanged.emit()
        qt_test.mouseRelease(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, target_pt)
        wait(20)
        assert not seeks

        qt_test.mousePress(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, target_pt)
        qt_test.mouseRelease(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, target_pt)
        wait(20)
        assert len(seeks) == 1
        assert seeks[0][1] == ["session", 3]

        seeks.clear()
        qt_test.mousePress(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, target_pt)
        qt_test.mouseMove(window, target_pt + QPoint(0, 25))
        qt_test.mouseRelease(
            window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, target_pt + QPoint(0, 25)
        )
        wait(20)
        assert not seeks and view.property("browsing") is True
    finally:
        ml.shutdown()
        sip.delete(root)
        sip.delete(engine)


def test_lyrics_view_sweep_parts_and_line_sweep(window: QQuickWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    words = (LyricWord(1000, 2000, "alpha "), LyricWord(2000, 3000, "beta "), LyricWord(4000, 4400, "😀"))
    doc = LyricsDocument((LyricLine(1000, 5000, "alpha beta 😀", words), LyricLine(6000, None, "next")))
    root, view, ml, player, _owner, engine = _load_lyrics_view(window, monkeypatch, doc, wordHighlight="sweep")
    try:
        player.setProperty("position", 1.5)
        player.positionChanged.emit()
        wait(50)
        assert view.property("currentLine") == 0
        list_view = view.findChild(QQuickItem)
        assert list_view is not None
        row0 = None
        for child in list_view.childItems():
            for sub in child.childItems():
                if sub.property("index") == 0:
                    row0 = sub
                    break
        assert row0 is not None
        assert row0.property("isSweeping") is True
        parts = row0.property("cachedSweepParts").toVariant()
        assert len(parts) == 3
        assert len(parts[0]["rects"]) == 1
    finally:
        ml.shutdown()
        sip.delete(root)
        sip.delete(engine)


def test_lyrics_view_line_sweep_capped_and_appearance(window: QQuickWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    doc = parse_lyrics("[00:01.00]plain line\n[00:30.00]later\n[00:40.00]third")
    root, view, ml, player, _owner, engine = _load_lyrics_view(
        window, monkeypatch, doc, lineSweep=True, lineSweepMaxMs=2000, linesBefore=1, linesAfter=1
    )
    try:
        player.setProperty("position", 2.0)
        player.positionChanged.emit()
        wait(400)
        assert view.property("currentLine") == 0
        list_view = view.findChild(QQuickItem)
        assert list_view is not None
        rows: dict[int, QQuickItem] = {}
        for child in list_view.childItems():
            for sub in child.childItems():
                idx = sub.property("index")
                if isinstance(idx, int):
                    rows[idx] = sub
        assert rows[0].property("isSweeping") is True
        parts = rows[0].property("cachedSweepParts").toVariant()
        assert len(parts) == 1
        assert parts[0]["endMs"] == 3000
        assert rows[0].property("scale") == pytest.approx(1.0)
        assert rows[1].property("visible") is True
        assert rows[2].property("visible") is False
    finally:
        ml.shutdown()
        sip.delete(root)
        sip.delete(engine)


def test_lyrics_view_applies_the_track_timing_offset(window: QQuickWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    doc = parse_lyrics("\n".join(f"[00:{i:02}]Line {i}" for i in range(50)))
    root, view, ml, player, _owner, engine = _load_lyrics_view(window, monkeypatch, doc)
    try:
        player.setProperty("position", 25.0)
        player.positionChanged.emit()
        wait(100)
        assert view.property("currentLine") == 25
        ml.nudgeOffset(2000)
        wait(50)
        assert ml.property("offsetMs") == 2000 and view.property("currentLine") == 23
        ml.nudgeOffset(-4000)
        wait(50)
        assert view.property("currentLine") == 27
    finally:
        ml.resetOffset()
        ml.shutdown()
        sip.delete(root)
        sip.delete(engine)
