<p align="center">
    <picture>
      <source media="(prefers-color-scheme: light)" srcset="./docs/assets/readme/hero-light.png" />
      <img src="./docs/assets/readme/hero-dark.png" />
  </picture>
</p>
<h1 align="center">
  <span>YASB Reborn · Media V2 fork</span>
</h1>
<p align="center">
  <span align="center">A fork of <a href="https://github.com/amnweb/yasb">YASB 3</a>, the Qt Quick status bar for Windows, with a richer media widget: an album disc popup, a ten band equalizer with Equalizer APO and a native audio processor, audio settings and synced lyrics.</span>
</p>

<h3 align="center">
  <a href="./docs/Media-V2.md">Media V2</a>
  <span> · </span>
  <a href="./docs/Fork.md">Fork guide</a>
  <span> · </span>
  <a href="https://docs.yasb.dev/preview">YASB documentation</a>
  <span> · </span>
  <a href="https://github.com/amnweb/yasb-addons">Addons</a>
</h3>
<br/>

> [!NOTE]
> YASB 3 is still in development upstream. The `v3-beta` branch contains this fork's media features. The
> YASB 2 version of this fork lives on the [`v2`](https://github.com/PhamCarrot/yasb/tree/v2) branch.

## What this fork adds

- **Media V2 widget** (`MediaV2`):
  - **Bar:** standard, minimal, ambient or mini style, scrolling title, artwork and controls, current lyric line on the bar, and player pinning with the mouse wheel.
  - **Popup:**
    - album disc that spins and reacts to the music
    - blurred album art background
    - animated border in the artwork's colours
    - wavy seek bar that never seeks the wrong track
    - player and output selector
  - **Equalizer:** ten bands with their gain shown while held and a double-click reset, presets with the lightning effect, a response curve, and Apply/Review/Restore for Equalizer APO. An optional native processor adds balance, mono, swap, dynamics, adaptive EQ, level meters and a stereo test.
  - **Lyrics:** synced lyrics from LRCLIB, NetEase and BetterLyrics, word-by-word sweep and glow, follow and browse, click a line to seek, a timing offset per track, cleaned-up YouTube titles, and a disk cache.
  - Opens on the popup section you used last.
  - Follows your YASB theme, works on bars at every screen edge, and draws everything on the GPU.
- **Audio visualizer label:** the playing title and artist over the visualizer, with a scrolling label, a gradient fill and click actions.
- **Updates from this fork:** the updater reads this repository's releases. x64 only.
- **Importer from YASB 2:** turns a YASB 2 `config.yaml` and `styles.css` Media V2 and visualizer setup into YASB 3 settings files.

## Install

No release is published yet. Run it from source (Windows 11 x64, Python 3.15 or newer):

```powershell
git clone --branch v3-beta https://github.com/PhamCarrot/yasb.git
cd yasb
python -m pip install -e ".[dev]"
python src/main.py
```

The first start opens YASB's setup. Then add `MediaV2` (and `AudioVisualizer`) to a bar in `config.yaml`, and run
`python src/cli.py addons install MediaV2` from the checkout to get its settings file. [Media V2](./docs/Media-V2.md) lists every setting.

Coming from this fork's YASB 2? See [Importing from YASB 2](./docs/Media-V2.md#importing-from-yasb-2).

Building the installer, the native audio processor and the shaders is in the [fork guide](./docs/Fork.md).

## Everything else

The bar, themes, layouts, the other widgets, the CLI and addons work as in YASB 3: see the
[YASB documentation](https://docs.yasb.dev/preview) and the `docs` folder.

## Credits

- [YASB](https://github.com/amnweb/yasb) by AmN and its contributors, which this fork is built on.
- Media V2's popup design is inspired by the media panel of [Serpantinum](https://github.com/ilyamiro/serpantinum).

[![YASB Contributors](https://contrib.rocks/image?repo=amnweb/yasb)](https://github.com/amnweb/yasb/graphs/contributors)

## License

Same license as YASB: see [LICENSE](./LICENSE).
