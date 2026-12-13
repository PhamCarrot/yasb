pragma ComponentBehavior: Bound

import QtQuick
import QtQuick.Controls
import Yasb
import Yasb.Bar
import Yasb.Common
import Yasb.Themes
import "mediav2.js" as MediaV2Logic

Item {
    id: mediaV2

    component ScrollingLabel: QtObject {
        property bool enabled: true
        property real speed: 40
        property int delay: 3000
    }

    component EqualizerOptions: QtObject {
        property string preset: "Flat"
        property var customBands: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
        property string presetEffect: "lightning"
        property int motionDurationMs: 400
        property string backend: "visual"
        property bool apoEnabled: false
        property string apoTargetDevice: "default"
        property string apoProcessor: "graphic_eq"
        property string apoNativeLibrary: ""
        property string apoNativeSha256: ""
        property bool apoAutoPreamp: true
        property real apoPreampDb: 0
        property int apoWriteDebounceMs: 100
        property bool apoManageInclude: false
        property bool showCurve: false
    }

    component AudioOptions: QtObject {
        property string motion: "reference"
        property bool meters: false
    }

    component LyricsOptions: QtObject {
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
        property bool autoLookup: true
        property var providerOrder: ["lrclib", "netease", "better_lyrics"]
        property bool preferWordTimed: true
        property bool betterLyricsEnabled: true
        property bool musixmatchEnabled: false
        property string musixmatchApiKey: ""
        property int requestSpacingMs: 250
        property int requestTimeoutMs: 10000
        property int edgeFade: 0
    }

    component DiscOptions: QtObject {
        property bool spin: true
        property bool visualizer: true
        property bool rhythm: true
        property bool glow: true
        property real rhythmStrength: 1
        property real glowStrength: 1
    }

    component BackgroundOptions: QtObject {
        property string mode: "album_art"
        property string color: ""
        property string image: ""
        property int blurRadius: 18
        property bool ambientMotion: true
        property real ambientPausedOpacity: 0.01
        property real imageOpacity: 0.9
        property color overlayTop
        property color overlayMiddle
        property color overlayBottom
    }

    component BorderOptions: QtObject {
        property real chargeDuration: 1.2
        property real rotationDuration: 5
        property bool animated: true
        property bool artworkColors: true
        property color firstColor
        property color secondColor
        property color thirdColor
    }

    component SectionColors: QtObject {
        property color tabsBackground: "transparent"
        property color tabText: "transparent"
        property color tabSelected: "transparent"
        property color tabSelectedText: "transparent"
        property color tabFocus: "transparent"
        property color tabDisabledText: "transparent"
        property color tabSelectedDisabled: "transparent"
        property color tabSelectedDisabledText: "transparent"
        property color currentText: "transparent"
        property color applyText: "transparent"
        property color applyBackground: "transparent"
        property color applyHover: "transparent"
        property color applyPressed: "transparent"
        property color applyDisabledText: "transparent"
        property color resetText: "transparent"
        property color resetBackground: "transparent"
        property color resetHover: "transparent"
        property color resetDisabledText: "transparent"
        property color eqGroove: "transparent"
        property color eqFill: "transparent"
        property color eqHandle: "transparent"
        property color eqHandleHover: "transparent"
        property color eqHandlePressed: "transparent"
        property color eqLabel: "transparent"
        property color eqAccent: "transparent"
        property color eqCurve: "transparent"
        property color presetText: "transparent"
        property color presetBackground: "transparent"
        property color presetHover: "transparent"
        property color presetHoverText: "transparent"
        property color presetPressed: "transparent"
        property color presetChecked: "transparent"
        property color presetCheckedText: "transparent"
        property color adaptiveText: "transparent"
        property color switchText: "transparent"
        property color switchOn: "transparent"
        property color switchOff: "transparent"
        property color audioText: "transparent"
        property color audioStatus: "transparent"
        property color audioCard: "transparent"
        property color audioCardHover: "transparent"
        property color audioCardPressed: "transparent"
        property color audioPercentage: "transparent"
        property color audioValue: "transparent"
        property color balanceGroove: "transparent"
        property color balanceHandle: "transparent"
        property color balanceHandleDisabled: "transparent"
        property color balanceFill: "transparent"
        property color lyricsText: "transparent"
        property color lyricsActive: "transparent"
        property color lyricsBefore: "transparent"
        property color lyricsCurrent: "transparent"
        property color lyricsAfter: "transparent"
        property color lyricsBeforeBackground: "transparent"
        property color lyricsCurrentBackground: "transparent"
        property color lyricsAfterBackground: "transparent"
        property color lyricsGlow: "transparent"
        property color lyricsStatus: "transparent"
        property color lyricsScrollHandle: "transparent"
        property color lyricsScrollHandleHover: "transparent"
        property color lyricsScrollHandlePressed: "transparent"
        property color retryText: "transparent"
        property color retryBackground: "transparent"
        property color retryHover: "transparent"
        property color retryDisabledText: "transparent"
    }

    component EqualizerSettings: QtObject {
        property string preset
        property var customBands
        property string presetEffect
        property int motionDurationMs
        property string backend
        property string apoTargetDevice
        property string apoProcessor
        property string apoNativeLibrary
        property string apoNativeSha256
        property bool apoAutoPreamp
        property real apoPreampDb
        property bool apoManageInclude
        property bool showCurve
    }

    component DiscSettings: QtObject {
        property bool spin
        property bool visualizer
        property bool rhythm
        property bool glow
        property real rhythmStrength
        property real glowStrength
    }

    component BackgroundSettings: QtObject {
        property string mode
        property string color
        property string image
        property int blur
        property bool motion
    }

    component BorderSettings: QtObject {
        property bool animated
        property bool artworkColors
        property var colors
        property real rotationDuration
    }

    component LyricsSettings: QtObject {
        property string alignment
        property string fontFamily
        property int fontSize
        property int lineHeight
        property bool glow
        property string glowTarget
        property string wordHighlight
        property bool lineSweep
        property real sweepSoftness
        property real unsungOpacity
        property int edgeFade
        property bool autoLookup
        property bool preferWordTimed
        property var providers
        property string musixmatchApiKey
        property color color
        property color activeColor
    }

    component Settings: QtObject {
        required property Theme theme

        // The bar: barStyle is "standard", "minimal", "ambient" or "mini", infoMode "duration" or "artist"
        property bool hideEmpty: false
        property bool compact: false
        property string barStyle: "standard"
        property string infoMode: "duration"
        property int maxLabelWidth: 120
        property bool showThumbnail: true
        property int thumbnailSize: 28
        property bool showControls: true
        property int controlSize: 30
        // The album art's and the buttons' shape: "rounded", "circle" or "square"
        property string shape: "rounded"
        property int radius: 8
        property real scale: 1
        property string fontFamily: ""
        // The current lyric line on the bar: "off", "replace" or "fallback"
        property string lyricsOnBar: "off"
        property bool scrollLabel: true
        property real scrollSpeed: 40
        property int scrollDelay: 3000
        // Mouse actions and hotkeys
        property string onLeft: "toggle_media_menu"
        property string onMiddle: "play_pause"
        property string onRight: "automatic_selection"
        property var keybindings: []
        // Colours: the theme's, unless set here
        property color backgroundColor: theme.colors.background
        property color textColor: theme.colors.text
        property color secondaryTextColor: theme.colors.textSecondary
        property color accentColor: theme.colors.accent
        property color controlColor: theme.colors.control
        // The popup: popupCorners is "round", "small" or "square"; popupBorderColor is a colour, "System" or "None"
        property bool popupBlur: true
        property string popupCorners: "round"
        property string popupBorderColor: theme.popup.border
        property string popupAlignment: "right"
        property string popupDirection: "down"
        property int popupOffsetX: 0
        property int popupOffsetY: 6
        property int popupOpenDuration: theme.popup.openDuration
        property int popupCloseDuration: theme.popup.closeDuration
        property color popupColor: theme.popup.background
        property color popupTextColor: theme.colors.text
        property color popupSecondaryTextColor: theme.colors.textSecondary
        property color popupDividerColor: theme.colors.divider
        // Popup colours taken from the album art, contrast-checked
        property bool adaptiveColors: false
        // What scrolls in the popup: "title", "both" or "none"
        property string popupScroll: "title"
        // artworkPosition is "left", "right", "top" or "hidden"
        property string artworkPosition: "left"
        property var detailOrder: ["title", "artist", "output", "timeline", "controls"]
        property string timestamps: "below"
        property string timeDisplay: "total"
        property int seekSmoothingMs: 250
        property bool showEqualizer: true
        property string equalizerPosition: "bottom"
        property bool showDivider: true
        property bool audioMeters: false
        readonly property EqualizerSettings equalizer: EqualizerSettings {
            preset: "Flat"
            customBands: [0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
            // "lightning" or "none"; a preset glides the bands to it over motionDurationMs
            presetEffect: "lightning"
            motionDurationMs: 400
            // "visual" only draws the bands; "equalizer_apo" writes them to Equalizer APO
            backend: "visual"
            apoTargetDevice: "default"
            // "graphic_eq", or "native" for the native processor at apoNativeLibrary
            apoProcessor: "graphic_eq"
            apoNativeLibrary: ""
            apoNativeSha256: ""
            apoAutoPreamp: true
            apoPreampDb: 0
            apoManageInclude: false
            showCurve: false
        }
        readonly property DiscSettings disc: DiscSettings {
            spin: true
            visualizer: true
            rhythm: true
            glow: true
            rhythmStrength: 1
            glowStrength: 1
        }
        readonly property BackgroundSettings background: BackgroundSettings {
            // "album_art", "color" or "image"
            mode: "album_art"
            color: ""
            image: ""
            blur: 18
            motion: true
        }
        readonly property BorderSettings border: BorderSettings {
            animated: true
            // The album art's colours, or up to three colours here, then the accent
            artworkColors: true
            colors: []
            rotationDuration: 5
        }
        readonly property LyricsSettings lyrics: LyricsSettings {
            // "left", "center" or "right"
            alignment: "left"
            fontFamily: ""
            fontSize: 18
            lineHeight: 30
            // glowTarget is "line" or "sung"; wordHighlight is "step" or "sweep"
            glow: false
            glowTarget: "line"
            wordHighlight: "step"
            lineSweep: false
            sweepSoftness: 0.5
            unsungOpacity: 0.4
            edgeFade: 0
            autoLookup: true
            preferWordTimed: true
            // In order: "lrclib", "netease", "better_lyrics" and "musixmatch", which needs musixmatchApiKey
            providers: ["lrclib", "netease", "better_lyrics"]
            musixmatchApiKey: ""
            // The lines' colour and the sung part's; popupTextColor and accentColor while unset
            color: "transparent"
            activeColor: "transparent"
        }
    }

    component Style: QtObject {
        required property Theme theme
        required property Settings settings


        property bool hideEmpty: settings.hideEmpty
        property bool compact: settings.compact
        property string layout: settings.barStyle
        property string barStyle: settings.barStyle
        property string infoMode: settings.infoMode
        property int textWidth: settings.maxLabelWidth
        property bool showArtwork: settings.showThumbnail
        property bool showControls: settings.showControls
        property string lyricsOnBar: settings.lyricsOnBar
        property string artworkShape: settings.shape
        property string controlsShape: settings.shape
        property real scale: settings.scale
        property int artworkSize: settings.thumbnailSize
        property int borderRadius: settings.radius
        property string fontFamily: settings.fontFamily
        property int controlSize: settings.controlSize
        readonly property ScrollingLabel scrollingLabel: ScrollingLabel {
            enabled: settings.scrollLabel
            speed: settings.scrollSpeed
            delay: settings.scrollDelay
        }
        property string onLeft: settings.onLeft
        property string onMiddle: settings.onMiddle
        property string onRight: settings.onRight
        property var keybindings: settings.keybindings
        property color barBackground: settings.backgroundColor
        property color titleColor: settings.textColor
        property color timeColor: settings.secondaryTextColor
        property color artworkColor: theme.colors.control
        property color accentColor: settings.accentColor
        property color hoverColor: theme.colors.hover
        property color controlColor: settings.controlColor
        property color controlIconColor: theme.colors.textSecondary
        property color controlHoverColor: theme.colors.controlHover
        property color controlHoverIconColor: theme.colors.text
        property color controlPressedColor: theme.colors.controlPressed
        property color controlDisabledColor: theme.colors.backgroundSecondary
        property color controlDisabledIconColor: theme.colors.textDisabled
        property color playIconColor: theme.colors.text
        property color playHoverIconColor: theme.colors.success
        property bool popupBlur: settings.popupBlur
        property bool popupRoundCorners: settings.popupCorners !== "square"
        property string popupRoundCornersType: settings.popupCorners === "small" ? "small" : "normal"
        property string popupBorderColor: settings.popupBorderColor
        property string popupAlignment: settings.popupAlignment
        property string popupDirection: settings.popupDirection
        property int popupOffsetTop: settings.popupOffsetY
        property int popupOffsetLeft: settings.popupOffsetX
        property int popupOpenDuration: settings.popupOpenDuration
        property int popupCloseDuration: settings.popupCloseDuration
        property bool popupScrollTitle: settings.popupScroll !== "none"
        property bool popupScrollArtist: settings.popupScroll === "both"
        property real popupScrollSpeed: settings.scrollSpeed
        property int popupScrollDelay: settings.scrollDelay
        property int popupProgressSmoothingMs: settings.seekSmoothingMs
        property bool popupProgressShowHandle: true
        property int popupControlSize: 43
        property string popupArtworkPosition: settings.artworkPosition
        property var popupDetailOrder: settings.detailOrder
        property string popupTimestamps: settings.timestamps
        property string popupTimeDisplay: settings.timeDisplay
        property color popupBackground: settings.popupColor
        property bool adaptiveColors: settings.adaptiveColors
        property color popupTitleColor: settings.popupTextColor
        property color popupSecondaryColor: settings.popupSecondaryTextColor
        property color popupChipColor: theme.colors.control
        property color popupTrackColor: theme.colors.border
        property color popupFillColor: settings.accentColor
        property color popupHandleColor: settings.popupTextColor
        property color popupDisabledColor: theme.colors.textDisabled
        property bool popupShowEqualizer: settings.showEqualizer
        property string popupEqualizerPosition: settings.equalizerPosition
        property bool popupShowSeparator: settings.showDivider
        property color popupSeparatorColor: settings.popupDividerColor
        property color popupArtworkColor: "transparent"
        property color popupChipTextColor: settings.popupSecondaryTextColor
        property color popupChipHoverColor: theme.colors.controlHover
        property color popupChipHoverTextColor: settings.popupTextColor
        property color popupMenuColor: theme.menu.background
        property color popupMenuBorderColor: theme.menu.border
        property color popupMenuTextColor: settings.popupTextColor
        property color popupMenuSelectedColor: settings.accentColor
        property color popupMenuSelectedTextColor: theme.colors.textOnAccent
        property color popupPlayHoverIconColor: settings.accentColor
        readonly property EqualizerOptions equalizer: EqualizerOptions {
            preset: settings.equalizer.preset
            customBands: settings.equalizer.customBands
            presetEffect: settings.equalizer.presetEffect
            motionDurationMs: settings.equalizer.motionDurationMs
            backend: settings.equalizer.backend
            apoEnabled: settings.equalizer.backend === "equalizer_apo"
            apoTargetDevice: settings.equalizer.apoTargetDevice
            apoProcessor: settings.equalizer.apoProcessor
            apoNativeLibrary: settings.equalizer.apoNativeLibrary
            apoNativeSha256: settings.equalizer.apoNativeSha256
            apoAutoPreamp: settings.equalizer.apoAutoPreamp
            apoPreampDb: settings.equalizer.apoPreampDb
            apoWriteDebounceMs: 100
            apoManageInclude: settings.equalizer.apoManageInclude
            showCurve: settings.equalizer.showCurve
        }
        readonly property AudioOptions audio: AudioOptions {
            motion: "reference"
            meters: settings.audioMeters
        }
        readonly property SectionColors sectionColors: SectionColors {
            tabsBackground: theme.colors.control
            tabText: settings.popupSecondaryTextColor
            tabSelected: settings.accentColor
            tabSelectedText: theme.colors.textOnAccent
            tabFocus: settings.popupTextColor
            tabDisabledText: theme.colors.textDisabled
            tabSelectedDisabled: theme.colors.border
            tabSelectedDisabledText: settings.popupSecondaryTextColor
            currentText: settings.popupTextColor
            applyText: theme.colors.textOnAccent
            applyBackground: settings.accentColor
            applyHover: Qt.lighter(settings.accentColor, 1.15)
            applyPressed: Qt.darker(settings.accentColor, 1.1)
            applyDisabledText: theme.colors.textDisabled
            resetText: settings.popupTextColor
            resetBackground: theme.colors.control
            resetHover: theme.colors.controlHover
            resetDisabledText: theme.colors.textDisabled
            eqGroove: theme.colors.border
            eqFill: settings.accentColor
            eqHandle: settings.popupTextColor
            eqHandleHover: Qt.lighter(settings.accentColor, 1.15)
            eqHandlePressed: Qt.lighter(settings.accentColor, 1.25)
            eqLabel: theme.colors.textTertiary
            eqAccent: settings.accentColor
            eqCurve: settings.accentColor
            presetText: settings.popupSecondaryTextColor
            presetBackground: theme.colors.control
            presetHover: theme.colors.controlHover
            presetHoverText: settings.popupTextColor
            presetPressed: theme.colors.controlPressed
            presetChecked: settings.accentColor
            presetCheckedText: theme.colors.textOnAccent
            adaptiveText: settings.popupTextColor
            switchText: settings.popupTextColor
            switchOn: settings.accentColor
            switchOff: theme.colors.border
            audioText: settings.popupTextColor
            audioStatus: settings.popupSecondaryTextColor
            audioCard: theme.colors.card
            audioCardHover: theme.colors.controlHover
            audioCardPressed: theme.colors.controlPressed
            audioPercentage: settings.popupSecondaryTextColor
            audioValue: settings.accentColor
            balanceGroove: theme.colors.border
            balanceHandle: settings.accentColor
            balanceHandleDisabled: theme.colors.textDisabled
            balanceFill: settings.accentColor
            lyricsText: settings.lyrics.color.a > 0 ? settings.lyrics.color : settings.popupTextColor
            lyricsActive: settings.lyrics.activeColor.a > 0 ? settings.lyrics.activeColor : settings.accentColor
            lyricsBefore: "transparent"
            lyricsCurrent: "transparent"
            lyricsAfter: "transparent"
            lyricsBeforeBackground: "transparent"
            lyricsCurrentBackground: "transparent"
            lyricsAfterBackground: "transparent"
            lyricsGlow: "transparent"
            lyricsStatus: settings.popupSecondaryTextColor
            lyricsScrollHandle: theme.colors.textTertiary
            lyricsScrollHandleHover: settings.accentColor
            lyricsScrollHandlePressed: Qt.darker(settings.accentColor, 1.1)
            retryText: settings.popupTextColor
            retryBackground: theme.colors.control
            retryHover: theme.colors.controlHover
            retryDisabledText: theme.colors.textDisabled
        }
        readonly property DiscOptions disc: DiscOptions {
            spin: settings.disc.spin
            visualizer: settings.disc.visualizer
            rhythm: settings.disc.rhythm
            glow: settings.disc.glow
            rhythmStrength: settings.disc.rhythmStrength
            glowStrength: settings.disc.glowStrength
        }
        readonly property BackgroundOptions background: BackgroundOptions {
            mode: settings.background.mode
            color: settings.background.color
            image: settings.background.image
            blurRadius: settings.background.blur
            ambientMotion: settings.background.motion
            ambientPausedOpacity: 0.01
            imageOpacity: 0.9
            overlayTop: Qt.alpha(theme.colors.background, 140 / 255)
            overlayMiddle: Qt.alpha(theme.colors.background, 184 / 255)
            overlayBottom: Qt.alpha(theme.colors.background, 230 / 255)
        }
        readonly property BorderOptions border: BorderOptions {
            chargeDuration: 1.2
            rotationDuration: settings.border.rotationDuration
            animated: settings.border.animated
            artworkColors: settings.border.artworkColors
            firstColor: settings.border.colors.length > 0 ? settings.border.colors[0] : settings.accentColor
            secondColor: settings.border.colors.length > 1 ? settings.border.colors[1] : Qt.lighter(settings.accentColor, 1.2)
            thirdColor: settings.border.colors.length > 2 ? settings.border.colors[2] : theme.colors.success
        }
        readonly property LyricsOptions lyrics: LyricsOptions {
            alignment: settings.lyrics.alignment
            centerPosition: 0.44
            linesBefore: -1
            linesAfter: -1
            inactiveOpacity: -1
            fontFamily: settings.lyrics.fontFamily
            fontSize: settings.lyrics.fontSize
            fontWeight: 700
            marginHorizontal: 4
            marginVertical: 0
            marginPlaceholder: 8
            lineHeight: settings.lyrics.lineHeight
            lineSpacing: 6
            animationDurationMs: 320
            browseReturnMs: 4000
            dragThreshold: 4
            beforeBold: null
            beforeItalic: false
            beforeUnderline: false
            beforeStrikethrough: false
            beforeOpacity: null
            beforeScale: null
            currentBold: null
            currentItalic: false
            currentUnderline: false
            currentStrikethrough: false
            currentOpacity: null
            currentScale: null
            afterBold: null
            afterItalic: false
            afterUnderline: false
            afterStrikethrough: false
            afterOpacity: null
            afterScale: null
            backgroundRadius: 6
            backgroundPadding: 4
            glowEnabled: settings.lyrics.glow
            glowRadius: 8
            glowStrength: 0.6
            glowTarget: settings.lyrics.glowTarget
            wordHighlight: settings.lyrics.wordHighlight
            sweepSoftness: settings.lyrics.sweepSoftness
            unsungOpacity: settings.lyrics.unsungOpacity
            lineSweep: settings.lyrics.lineSweep
            lineSweepMaxMs: 6000
            autoLookup: settings.lyrics.autoLookup
            providerOrder: settings.lyrics.providers
            preferWordTimed: settings.lyrics.preferWordTimed
            betterLyricsEnabled: settings.lyrics.providers.indexOf("better_lyrics") >= 0
            musixmatchEnabled: settings.lyrics.providers.indexOf("musixmatch") >= 0
            musixmatchApiKey: settings.lyrics.musixmatchApiKey
            requestSpacingMs: 250
            requestTimeoutMs: 10000
            edgeFade: settings.lyrics.edgeFade
        }
    }

    required property BarBase bar
    readonly property Theme theme: bar.theme
    readonly property string edge: bar.edge
    readonly property bool vertical: bar.vertical
    readonly property Settings settings: Settings {
        theme: mediaV2.theme
    }
    readonly property Style style: Style {
        theme: mediaV2.theme
        settings: mediaV2.settings
    }

    readonly property bool shown: !style.hideEmpty || player.available
    property string inputMode: ""
    onShownChanged: if (!shown) popup.close(false)
    property bool settled: false
    property real reveal: shown ? 1 : 0
    Behavior on reveal {
        enabled: mediaV2.settled
        NumberAnimation {
            duration: 600
            easing.type: Easing.OutQuint
        }
    }

    property bool compactTarget: style.compact
    property real compactAmount: compactTarget ? 1 : 0
    Behavior on compactAmount {
        enabled: mediaV2.settled
        NumberAnimation {
            duration: 600
            easing.type: Easing.OutQuint
        }
    }

    readonly property string effectiveBarStyle: style.barStyle !== "" ? style.barStyle : style.layout
    readonly property bool minimal: effectiveBarStyle === "minimal"
    readonly property bool miniStyle: effectiveBarStyle === "mini"
    readonly property bool ambientStyle: effectiveBarStyle === "ambient"
    readonly property bool barArtworkVisible: style.showArtwork
    readonly property bool barTextVisible: !minimal && !vertical
    readonly property bool barTitleVisible: barTextVisible && !miniStyle
    readonly property bool barControlsVisible: style.showControls && !miniStyle
    readonly property bool barMenuFallback: !barArtworkVisible && !barTextVisible
    readonly property int fallbackTriggerSize: barMenuFallback ? Math.max(MediaV2Logic.s(24, style.scale), buttonSize) : 0
    readonly property int sidePadding: MediaV2Logic.s(8 - 2 * compactAmount, style.scale)
    readonly property int rowSpacing: MediaV2Logic.s(8 - 2 * compactAmount, style.scale)
    readonly property int infoSpacing: barArtworkVisible && barTextVisible ? MediaV2Logic.s((miniStyle ? 6 : 10) - 2 * compactAmount, style.scale) : 0
    readonly property int artSize: MediaV2Logic.s(Math.max(8, style.artworkSize - 2 * compactAmount), style.scale)
    readonly property int effectiveArtSize: barArtworkVisible ? artSize : 0
    readonly property int baseTextWidth: miniStyle ? Math.min(Math.max(24, style.textWidth), 84) : Math.max(0, style.textWidth)
    readonly property int columnWidth: !barTextVisible ? 0 : MediaV2Logic.s(Math.max(0, baseTextWidth - 4 * compactAmount), style.scale)
    readonly property real controlFactor: style.controlSize / 30
    readonly property int buttonSize: Math.round((30 - 2 * compactAmount) * controlFactor * style.scale)
    readonly property int controlSpacing: Math.round((4 - compactAmount) * style.scale)
    readonly property int infoWidth: barMenuFallback ? fallbackTriggerSize : (vertical ? effectiveArtSize : effectiveArtSize + infoSpacing + columnWidth)
    readonly property int infoHeight: barMenuFallback ? fallbackTriggerSize : (vertical ? effectiveArtSize : Math.max(effectiveArtSize, barControlsVisible ? buttonSize : MediaV2Logic.s(20, style.scale)))
    readonly property int controlsWidth: barControlsVisible ? buttonSize * 3 + controlSpacing * 2 : 0
    readonly property int controlsHeight: barControlsVisible ? buttonSize * 3 + controlSpacing * 2 : 0
    readonly property int controlsGap: barControlsVisible && (vertical ? infoHeight > 0 : infoWidth > 0) ? rowSpacing : 0
    readonly property int surfaceWidth: vertical ? Math.max(mediaV2.width, Math.max(infoWidth, barControlsVisible ? buttonSize : 0)) : sidePadding * 2 + infoWidth + controlsGap + controlsWidth
    readonly property int surfaceHeight: vertical ? sidePadding * 2 + infoHeight + controlsGap + controlsHeight : Math.max(effectiveArtSize, Math.max(infoHeight, barControlsVisible ? buttonSize : 0))
    readonly property string barFontFamily: style.fontFamily !== "" ? style.fontFamily : theme.bar.font.family
    readonly property string fontFamily: style.fontFamily !== "" ? style.fontFamily : theme.popup.font.family
    readonly property font barFont: Qt.font({ family: fontFamily, pixelSize: MediaV2Logic.s(13, style.scale) })

    implicitWidth: vertical ? Math.max(infoWidth, barControlsVisible ? buttonSize : 0) : Math.round(surfaceWidth * reveal)
    implicitHeight: vertical ? Math.round(surfaceHeight * reveal) : Math.max(effectiveArtSize, Math.max(infoHeight, barControlsVisible ? buttonSize : 0))
    visible: reveal > 0
    clip: reveal < 1
    opacity: reveal

    Component.onCompleted: settled = true
    Component.onDestruction: popup.hide()

    function runAction(action: string) {
        if (action === "toggle_media_menu")
            togglePopup(inputMode || "keyboard")
        else if (action === "play_pause")
            player.playPause()
        else if (action === "previous")
            player.previous()
        else if (action === "next")
            player.next()
        else if (action === "automatic_selection")
            player.automaticSelection()
        else if (action === "toggle_compact")
            compactTarget = !compactTarget
        else if (action.startsWith("exec ")) {
            const line = action.slice(5).trim()
            if (shortcuts.run(line.split(/\s+/)[0]))
                return
            command.command = line
            command.run()
        }
    }

    function togglePopup(mode: string) {
        inputMode = ""
        if (!player.available && player.error !== "")
            player.refresh()
        if (popup.visible && !popup.closing)
            popup.close(mode === "keyboard")
        else {
            popup.openAt(mode === "keyboard")
            barSurface.infoItem.Accessible.description = qsTr("Expanded media player")
        }
    }

    NowPlaying {
        id: player
        positionInterval: popup.visible || barLyrics.active ? 250 : 1000
        onPlayerChanged: mediaV2.syncBarLyricLine()
        onPositionChanged: mediaV2.syncBarLyricLine()
        onActionFinished: (sessionId, action, accepted) => {
            if (sessionId !== player.sessionId || accepted)
                return
            barSurface.infoItem.Accessible.description = qsTr("Player did not accept %1").arg(action)
            if (action === "seek")
                popup.rejectSeek()
        }
    }

    property var barPlayhead: MediaV2Logic.createPlayhead()
    property string barLyricsText: ""

    function syncBarLyricLine() {
        if (!barLyrics.active || !barLyrics.ready || !player.available || !player.timelineKnown || !barLyrics.rows.timed) {
            barLyricTimer.stop()
            barLyricsText = ""
            return
        }
        const now = Date.now() / 1000
        const pos = Math.round((player.position || 0) * 1000)
        const id = player.canSeek && player.seekRevision >= 0 ? `${player.sessionId}:${player.seekRevision}` : player.sessionId
        MediaV2Logic.samplePlayhead(barPlayhead, pos, id, player.playing, player.playbackRate || 1.0, now)
        updateBarLyricLine(now)
    }

    function updateBarLyricLine(nowSec: real) {
        if (!barLyrics.active || !barLyrics.ready || !barLyrics.rows.timed) {
            barLyricTimer.stop()
            barLyricsText = ""
            return
        }
        const sampledMs = MediaV2Logic.playheadPosition(barPlayhead, nowSec)
        const posMs = sampledMs === null ? null : sampledMs - barLyrics.offsetMs
        if (posMs === null) {
            barLyricTimer.stop()
            barLyricsText = ""
            return
        }
        const nowMs = Math.round(posMs)
        const starts = barLyrics.rows.starts
        const ends = barLyrics.rows.ends
        const idx = MediaV2Logic.lyricLineAt(starts, nowMs)
        let text = ""
        if (idx >= 0 && idx < barLyrics.rows.count) {
            const endMs = ends[idx]
            if (endMs < 0 || nowMs < endMs)
                text = barLyrics.rows.lineText(idx).trim()
        }
        barLyricsText = text
        if (!player.playing || (player.playbackRate || 1.0) <= 0) {
            barLyricTimer.stop()
            return
        }
        const nextMs = MediaV2Logic.nextLyricBoundaryMs(starts, ends, idx, posMs)
        if (nextMs < 0 || nextMs <= posMs) {
            barLyricTimer.stop()
            return
        }
        barLyricTimer.interval = Math.max(16, Math.ceil((nextMs - posMs) / (player.playbackRate || 1.0)))
        barLyricTimer.restart()
    }

    Timer {
        id: barLyricTimer
        repeat: false
        onTriggered: mediaV2.updateBarLyricLine(Date.now() / 1000)
    }

    MediaLyricsLine {
        id: barLyrics
        objectName: "mediaV2BarLyrics"
        player: player
        autoLookup: mediaV2.style.lyrics.autoLookup
        providerOrder: mediaV2.style.lyrics.providerOrder
        preferWordTimed: mediaV2.style.lyrics.preferWordTimed
        betterLyricsEnabled: mediaV2.style.lyrics.betterLyricsEnabled
        musixmatchEnabled: mediaV2.style.lyrics.musixmatchEnabled
        musixmatchApiKey: mediaV2.style.lyrics.musixmatchApiKey
        requestSpacingMs: mediaV2.style.lyrics.requestSpacingMs
        requestTimeoutMs: mediaV2.style.lyrics.requestTimeoutMs
        active: mediaV2.visible && mediaV2.shown && mediaV2.barTitleVisible && mediaV2.style.lyricsOnBar !== "off" && player.available && (mediaV2.style.lyricsOnBar === "replace" || !popup.visible)
        onChanged: mediaV2.syncBarLyricLine()
        onOffsetChanged: mediaV2.syncBarLyricLine()
        Component.onDestruction: shutdown()
    }

    Connections {
        target: barLyrics.rows
        function onChanged() {
            mediaV2.syncBarLyricLine()
        }
    }

    AudioOutput {
        id: audio
    }

    SystemShortcuts {
        id: shortcuts
    }

    Process {
        id: command
        interval: 0
    }

    Instantiator {
        model: mediaV2.style.keybindings
        delegate: Hotkey {
            required property var modelData
            keys: modelData.keys ?? ""
            screen: modelData.screen ?? "active"
            onActivated: mediaV2.runAction(modelData.action ?? "")
        }
    }

    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.MiddleButton | Qt.RightButton
        onClicked: mouse => mediaV2.runAction(mouse.button === Qt.MiddleButton ? mediaV2.style.onMiddle : mediaV2.style.onRight)
        onWheel: wheel => {
            const delta = wheel.angleDelta.y
            if (delta !== 0)
                player.switchSession(delta > 0 ? 1 : -1)
        }
    }

    MediaV2Bar {
        id: barSurface
        widget: mediaV2
        player: player
        settings: mediaV2.style
        theme: mediaV2.theme
        minimal: mediaV2.minimal
        miniStyle: mediaV2.miniStyle
        ambientStyle: mediaV2.ambientStyle
        showArtwork: mediaV2.barArtworkVisible
        showControls: mediaV2.barControlsVisible
        menuFallback: mediaV2.barMenuFallback
        liveBar: mediaV2.visible && mediaV2.shown
        vertical: mediaV2.vertical
        compactAmount: mediaV2.compactAmount
        sidePadding: mediaV2.sidePadding
        rowSpacing: mediaV2.rowSpacing
        controlsGap: mediaV2.controlsGap
        infoSpacing: mediaV2.infoSpacing
        artSize: mediaV2.artSize
        columnWidth: mediaV2.columnWidth
        controlFactor: mediaV2.controlFactor
        buttonSize: mediaV2.buttonSize
        controlSpacing: mediaV2.controlSpacing
        infoWidth: mediaV2.infoWidth
        infoHeight: mediaV2.infoHeight
        surfaceWidth: mediaV2.surfaceWidth
        surfaceHeight: mediaV2.surfaceHeight
        barFontFamily: mediaV2.barFontFamily
        barLyricsLine: mediaV2.barLyricsText
        onInfoClicked: action => {
            mediaV2.inputMode = "mouse"
            mediaV2.runAction(action)
            mediaV2.inputMode = ""
        }
    }

    MediaV2Popup {
        id: popup
        objectName: "mediaV2PopupRoot"
        widget: mediaV2
        player: player
        audio: audio
        onDismissed: barSurface.infoItem.Accessible.description = qsTr("Collapsed media player")
    }
}
