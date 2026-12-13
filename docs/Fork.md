# Fork guide

This repository is a fork of [YASB](https://github.com/amnweb/yasb). Its `v3-beta` branch adds the
[Media V2](./Media-V2) widget, the audio visualizer label, an importer from YASB 2, and an updater that reads this
fork's releases.

## Branches

| Branch | What it is |
| --- | --- |
| `main` | Mirrors upstream YASB 3. |
| `v3-beta` | YASB 3 with this fork's features. |
| `v2` | The YASB 2 version of this fork, kept as it was. It gets no new work. |

## What differs from YASB

| Area | Files |
| --- | --- |
| Media V2 widget | `src/core/qml/Yasb/Widgets/MediaV2/`, `src/core/services/media_v2/` |
| Media service: one entry per media session, player pinning, revision-checked seeking | `src/core/services/media/` |
| Audio visualizer label | `src/core/qml/Yasb/Widgets/AudioVisualizer/` |
| Native audio processor (C++, loaded by Equalizer APO) | `src/core/services/media_v2/native/`, `src/build_media_dsp.py` |
| Shaders for Media V2's effects | `src/core/qml/Yasb/Widgets/MediaV2/shaders/`, `src/build_shaders.py` |
| Updater reads `PhamCarrot/yasb` releases | `src/settings.py` (`GITHUB_REPOSITORY`), `src/core/app/update/` |
| x64-only builds | `.github/workflows/` |

## Run from source

```powershell
python -m pip install -e ".[dev]"
python src/main.py
```

YASB uses your config folder, `%USERPROFILE%\.config\yasb`, or the folder in `YASB_CONFIG_HOME`.

## Build

Media V2 needs its compiled shaders, and the native processor needs MSVC (Visual Studio Build Tools with the Windows
SDK):

```powershell
python -m src.build_shaders
python -m src.build_media_dsp
python -m pip install -e ".[packaging]"
cd src
python build.py build
python build.py bdist_msi
```

`build` makes the app in `src\dist`, and `bdist_msi` the MSI installer. Releases of this fork are not code signed.

## Equalizer APO and the native processor

Media V2's equalizer works on its own as a visual equalizer. To change the sound:

1. Install [Equalizer APO](https://sourceforge.net/projects/equalizerapo/) for your output device.
2. In the widget's `settings` block, set `equalizer { backend: "equalizer_apo" }`.
3. Back up Equalizer APO's `config.txt`. By default `apoManageInclude` is false, so add this block once
   to that file before opening the popup.

```text
# BEGIN YASB MEDIA V2 EQ
Include: yasb-media-v2-eq.txt
# END YASB MEDIA V2 EQ
```

Alternatively, `apoManageInclude: true` lets YASB back up the parent file, add the block and comment
out the recognized stock sample chain. A broken or duplicate block requires manual repair. To undo
automatic setup, review the original `config.txt.yasb-backup` and restore the relevant lines. Preserve
any edits made after the backup.

The native processor (balance, mono, swap, dynamics, adaptive EQ) is set up as in
`src/core/services/media_v2/native/README.md`.

Media V2 keeps the native processor's state in `<config folder>\media-dsp`, because the processor reads it from
there. Any other data Media V2 saves goes in YASB's data folder.

## Importing from YASB 2

```powershell
cd src
python -m core.services.media_v2.importer "$env:USERPROFILE\.config\yasb" --output "$env:USERPROFILE\.config\yasb\widgets"
```

It writes `MediaV2\MediaV2.qml` and `AudioVisualizer\AudioVisualizer.qml` from a YASB 2 `config.yaml` and
`styles.css`, keeps a `.bak` of any file it replaces, and lists where the widgets were in your YASB 2 bars. YASB 3
can't read a YASB 2 `config.yaml`: run YASB's setup, or write a YASB 3 one, and add the widgets to it.

## Keeping up with YASB

```powershell
git remote add upstream https://github.com/amnweb/yasb.git
git fetch upstream
git switch v3-beta
git merge upstream/main
```

Then run the checks below. Conflicts usually come from the updater (`src/core/app/update/service.py`) and
`src/settings.py`. Keep `GITHUB_REPOSITORY` pointing at this fork.

## Checks

```powershell
$env:QT_QPA_PLATFORM="offscreen"; $env:QT_QUICK_BACKEND="software"; $env:QT_QUICK_CONTROLS_STYLE="Basic"
python -m pytest -q
ruff check src tests
ruff format --check src tests
pyright
cd src
python -m core.qml_typegen
python -m core.qml_typegen --check
cd ..
python -m src.build_shaders --check
```

For strict type checking of the optional media-session test, the development environment also needs
`winrt-windows-media-core==4!10.0.28000.2957` and `winrt-windows-media-playback==4!10.0.28000.2957`.

`YASB_GPU_SMOKE=1` adds a Direct3D 11 test of the shaders, and `YASB_LIVE_MEDIA=1` a test with two real media sessions.
