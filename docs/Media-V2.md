# Media V2

Media V2 is this fork's media widget: a compact bar control with a popup that has the album disc, the timeline,
the player selector, a ten band equalizer, audio settings for the native processor and synced lyrics. The audio
visualizer widget of the fork also shows the playing title and artist; see [Audio visualizer label](#audio-visualizer-label).

Add `MediaV2` to a slot of a bar in `config.yaml`. To change its options, install its settings file with
`yasbc addons install MediaV2` (from the source checkout use `python src/cli.py addons install MediaV2`), or import your YASB 2 options (see [Importing from YASB 2](#importing-from-yasb-2)),
then edit `widgets\MediaV2\MediaV2.qml` in your config folder.

## Settings

Media V2 has about 90 settings. Colours follow your theme unless you set them; every control in the popup takes its
colours from the few below.

### Bar

| Setting | Default | Values |
| --- | --- | --- |
| `hideEmpty` | `false` | hides the widget while nothing plays |
| `compact` | `false` | starts the bar with reduced spacing and smaller controls |
| `barStyle` | `"standard"` | `standard`, `minimal`, `ambient`, `mini` |
| `infoMode` | `"duration"` | `duration`, `artist`: the second line under the title |
| `maxLabelWidth` | `120` | the title's widest size, in pixels |
| `showThumbnail`, `thumbnailSize` | `true`, `28` | the album art |
| `showControls`, `controlSize` | `true`, `30` | previous, play and next |
| `shape` | `"rounded"` | `rounded`, `circle`, `square`, for the album art and the buttons |
| `radius` | `8` | the widget's corners |
| `scale` | `1` | |
| `fontFamily` | `""` | the bar's font when empty |
| `lyricsOnBar` | `"off"` | `off`, `replace` (the lyric line replaces the title), `fallback` (only while the popup is closed) |
| `scrollLabel`, `scrollSpeed`, `scrollDelay` | `true`, `40`, `3000` | the scrolling title, on the bar and in the popup |
| `onLeft`, `onMiddle`, `onRight` | `toggle_media_menu`, `play_pause`, `automatic_selection` | |
| `keybindings` | `[]` | `[{ keys, action, screen }]` |
| `backgroundColor` | `theme.colors.background` | |
| `textColor`, `secondaryTextColor` | `theme.colors.text`, `theme.colors.textSecondary` | |
| `accentColor` | `theme.colors.accent` | the seek bar, selected tabs, the equalizer, the Apply button and the border |
| `controlColor` | `theme.colors.control` | the buttons |

Actions: `toggle_media_menu`, `play_pause`, `previous`, `next`, `automatic_selection`, `toggle_compact`,
`do_nothing`, and `exec <command>`. `exec` also takes `quick_settings`, `notification_center`, `search`, `widget`,
`start_menu` and `launcher`. Scrolling over the widget switches and pins the player; `automatic_selection` returns to
the player Windows shows as current.

On vertical bars (`edge: left` or `right`), Media V2 stacks the album art and transport buttons vertically without the
text column and opens its popup beside the bar.

### Popup

| Setting | Default | Values |
| --- | --- | --- |
| `popupBlur` | `true` | the Windows backdrop blur |
| `popupCorners` | `"round"` | `round`, `small`, `square` |
| `popupBorderColor` | `theme.popup.border` | a colour, `System` (the Windows accent) or `None` |
| `popupAlignment`, `popupDirection` | `"right"`, `"down"` | |
| `popupOffsetX`, `popupOffsetY` | `0`, `6` | |
| `popupOpenDuration`, `popupCloseDuration` | the theme's | |
| `popupColor` | `theme.popup.background` | |
| `popupTextColor`, `popupSecondaryTextColor` | `theme.colors.text`, `theme.colors.textSecondary` | |
| `popupDividerColor` | `theme.colors.divider` | |
| `adaptiveColors` | `false` | popup colours from the album art, contrast-checked |
| `popupScroll` | `"title"` | `title`, `both`, `none` |
| `artworkPosition` | `"left"` | `left`, `right`, `top`, `hidden` |
| `detailOrder` | `["title", "artist", "output", "timeline", "controls"]` | |
| `timestamps`, `timeDisplay` | `"below"`, `"total"` | `above`, `below`, `inline`, `hidden`; `total`, `remaining` |
| `seekSmoothingMs` | `250` | how long the seek bar takes to catch up with the player |
| `showEqualizer`, `equalizerPosition`, `showDivider` | `true`, `"bottom"`, `true` | the lower sections |
| `audioMeters` | `false` | the level meters on the Audio page |

The popup stays inside the screen's work area and scrolls when it doesn't fit. Opened from a keybinding, it puts the
keyboard on the first control; Escape closes it. Ctrl+Tab and Ctrl+Shift+Tab switch the lower sections.

### Groups

| Group | Settings |
| --- | --- |
| `equalizer` | `preset`, `customBands`, `presetEffect` (`lightning`, `none`), `motionDurationMs` (`400`), `backend` (`visual`, `equalizer_apo`), `apoTargetDevice`, `apoProcessor` (`graphic_eq`, `native`), `apoNativeLibrary`, `apoNativeSha256`, `apoAutoPreamp`, `apoPreampDb`, `apoManageInclude`, `showCurve` |
| `disc` | `spin`, `visualizer`, `rhythm`, `glow`, `rhythmStrength`, `glowStrength` |
| `background` | `mode` (`album_art`, `color`, `image`), `color`, `image`, `blur` (`18`), `motion` |
| `border` | `animated`, `artworkColors`, `colors` (up to three; the accent when empty), `rotationDuration` |
| `lyrics` | `alignment`, `fontFamily`, `fontSize`, `lineHeight`, `glow`, `glowTarget` (`line`, `sung`), `wordHighlight` (`step`, `sweep`), `lineSweep`, `sweepSoftness`, `unsungOpacity`, `edgeFade`, `autoLookup`, `preferWordTimed`, `providers` (in order: `lrclib`, `netease`, `better_lyrics`, `musixmatch`), `musixmatchApiKey`, `color`, `activeColor` |

The default `backend: "visual"` leaves audio unchanged. To use Equalizer APO, follow the
[setup guide](./Fork.md#equalizer-apo-and-the-native-processor). On first open, Graphic EQ restores
the saved ten-band curve. With no saved file it uses the configured preset. An unrecognized file
stays untouched. Check the processor and file before choosing Retry. With `apoAutoPreamp: false`,
`apoPreampDb` must be between −24 and +12 dB.

## Popup sections

- **Equalizer.** Choosing a preset glides every band to it together over `motionDurationMs`, with the lightning
  effect. While you hold a band, its label shows the gain in dB. Double-click a band to set it to 0 dB.
- **Lyrics.** Titles from YouTube and other video sites are cleaned before the search: `Artist - Song (Official Music
  Video)` from a channel artist is searched as artist and song, without video tags, `- Topic`, `VEVO` or features.
  When every provider misses, the original title gets one more round. Hover the page for the timing control: `−` and
  `+` move the lyrics 0.1 s earlier or later for the playing track, and a click on the value resets it. The lyrics on
  the bar follow the same offset.
- **Last tab.** The popup opens on the section you used last.

### Data files

Media V2 keeps its data in `%LOCALAPPDATA%\YASB\services\media_v2`, like YASB's other built-in services:

| File | Holds |
| --- | --- |
| `lyrics\*.json` | Lyrics found for a track (30 days) and misses (1 day), up to 20 MB in all. Retry asks the providers again |
| `lyric_offsets.json` | The timing offset of each track you shifted (the latest 500) |
| `popup.json` | The last popup section |

Deleting the folder resets them. The equalizer's own state stays in the `media-dsp` folder of your config folder.

## Rendering and native architecture

- **D3D11 GPU requirement:** Custom shader effects (`border_ring`, `disc_effects`, `eq_effects`, `seek_wave`) render directly via compiled Qt 6 `.frag.qsb` shaders (`python -m src.build_shaders`) under YASB's D3D11 backend with no Canvas fallbacks, `QQuickPaintedItem`, or Pillow dependencies. Lyrics render in a QML `ListView` with `MultiEffect` word sweep and glow, marquee labels use `Text` + `NumberAnimation` + `MultiEffect`, the EQ curve uses `QtQuick.Shapes` (`PathCurve`), and audio levels/meters run through YASB's `AudioLevels` component.
- **Background blur mapping:** `background.blurRadius` maps linearly to `MultiEffect.blur = clamp(blurRadius / 18, 0, 1)` (`blurMax: 48`) on an aspect-matched `192` px intermediate layer cached in a `ShaderEffectSource`, avoiding per-frame blur work in steady state.
- **Removed frame-rate settings:** `lyrics.sweepFps`, `border.framerate`, and `disc.framerate` were removed; animations track display vsync via `FrameAnimation` / render-thread animators, and the disc visualizer samples `AudioLevels` at `60` Hz. The YASB 2 importer drops those three keys with a note in the migration report.
- **Native DSP DLL (Rule 11 exception):** The optional `native` APO processor (`YASBMediaProcessor.dll` in `src/core/services/media_v2/native/`, built with `python -m src.build_media_dsp`) uses C++ outside YASB's standard pure Python/QML stack to integrate directly with Equalizer APO's audio pipeline. See `src/core/services/media_v2/native/README.md` for build details.

## Audio visualizer label

The audio visualizer widget can show the playing title and artist over the bars: `showLabel`, `label` (`{title}`,
`{artist}` and `{s}` for the separator; an invalid template shows the title), `separator`, `maxLabelLength`,
`visualizerOpacity`, `scrollingLabel { enabled, speed, delay, style, separator, edgeFade, fadeWidth }`, `labelColor`,
`labelBackground`, `labelFont`, `fill` (a colour or a CSS `linear-gradient(...)`), and `onLeft`, `onMiddle`,
`onRight` and `keybindings`. The visualizer supports `play_pause`, `previous`, `next`, `automatic_selection`,
`exec <command>` and `do_nothing`. Playback actions work with the label hidden. The popup and compact
mode actions belong to Media V2.

## Importing from YASB 2

Run from YASB's `src` folder, with your YASB 2 config folder:

```powershell
python -m core.services.media_v2.importer "$env:USERPROFILE\.config\yasb" --output "$env:USERPROFILE\.config\yasb\widgets"
```

It reads `config.yaml` and `styles.css`, writes `MediaV2\MediaV2.qml` and `AudioVisualizer\AudioVisualizer.qml` with
every effective YASB 2 value it can carry over (old option names are migrated like YASB 2 did; per-control
colours, lyric line styles, margins and timings now follow the theme and YASB 3's defaults; preset motion styles, easings,
stagger, speed and effects other than `lightning` and `none` become the lightning glide, with a note), keeps a `.bak` of a file it replaces,
and lists where each widget was in your YASB 2 bars. With `use_default_styles: false` the colours and the font come
from your stylesheet. Local CSS imports resolve from the config folder. The report lists skipped files.
The importer checks the generated QML before replacing any files. Without `--output` it only prints the report. `class_name` has no YASB 3 equivalent.

Your saved equalizer and native audio settings stay where they are: the `media-dsp` folder in your config folder and
Equalizer APO's `config.txt` are read as they are.
