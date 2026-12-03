### 1. Overview

This fork adds two related media features:

- **Media V2** — a Windows GSMTC media widget with artwork, playback controls, source selection, a detailed popup, visual effects, and an optional equalizer.
- **Media Visualizer Label** — new configuration for displaying the selected media title and artist in front of the existing audio visualizer.

Media V2's popup design and motion are inspired by the media widget in [Serpantinum Shell](https://github.com/ilyamiro/serpantinum).

[Build and run this fork on Windows](#4-build-and-run-this-fork).

### 2. Main features

**Media V2**

- Bar artwork, title, timeline, and transport controls.
- A centered output-device name and a centered `Via …` badge for one player. With multiple players, the badge becomes a selector with automatic and manual modes.
- Configurable popup layout, artwork position, progress display, background, disc visualizer, and equalizer.
- Independent bar and popup scrolling, artwork size, and proportional control sizes.
- Lyrics tab with bounded online lookup through an ordered provider chain, line/word timing when supplied, browsing and captured click/keyboard seek.
- Equalizer preset effects including lightning, low-to-high ripple, and center-out pulse.
- YASB-compatible callbacks, keybindings, semantic QSS selectors, and accessibility.

**Audio Visualizer media label**

- `{title}`, `{artist}`, and conditional `{s}` separator formatting.
- Static truncation or smooth scrolling.
- Configurable speed, delay, direction or bounce style, repeat gap, and edge fade.
- Independent visualizer opacity so the label remains legible.
- Built directly into `yasb.audio_visualizer.AudioVisualizerWidget`, using the shared media backend instead of a parallel widget or session manager.

### 3. Guides

- [Media V2 guide](docs/MEDIA_V2_GUIDE.md)
- [Install and use the Media V2 native audio processor](docs/MEDIA_V2_NATIVE_AUDIO.md)
- [Media Visualizer Label guide](docs/MEDIA_VISUALIZER_LABEL_GUIDE.md)

### 4. Build and run this fork

GitHub Actions packages this fork for Windows x64. Install Git and x64 Python 3.14 or later to build locally. The PowerShell example uses Python 3.14.

```powershell
git clone https://github.com/PhamCarrot/yasb.git
Set-Location yasb
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[packaging]"
Set-Location src
..\.venv\Scripts\python.exe build.py build
.\dist\yasb.exe
```

The build outputs `src\dist\yasb.exe` and its supporting files. Use the [Media V2 guide](docs/MEDIA_V2_GUIDE.md#example-configuration) to add the widget to your bar and the [Media Visualizer Label guide](docs/MEDIA_VISUALIZER_LABEL_GUIDE.md) to add track details to Audio Visualizer.

The MSI downloads and package manager commands below install upstream YASB from `amnweb/yasb`. Use the build steps above for this fork's media features.

---

<p align="center">
    <picture>
      <source media="(prefers-color-scheme: light)" srcset="./docs/assets/readme/hero-light.png" />
      <img src="./docs/assets/readme/hero-dark.png" />
  </picture>
</p>
<h1 align="center">
  <span>YASB Reborn</span>
</h1>
<p align="center">
  <span align="center">YASB (Yet Another Status Bar) is a highly configurable status bar for Windows, written in Python, with support for many widgets, easy theming, and deep customization.</span>
</p>

<h3 align="center">
  <a href="https://github.com/amnweb/yasb/wiki/Installation">Upstream installation</a>
  <span> · </span>
  <a href="https://github.com/amnweb/yasb/wiki">Documentation</a>
  <span> · </span>
  <a href="https://github.com/amnweb/yasb-themes">Themes</a>
  <span> · </span>
  <a href="https://github.com/amnweb/yasb/discussions">Discussions</a>
  <span> · </span>
  <a href="https://discord.gg/qkeunvBFgX">Discord</a>
</h3>
<br/><br/>

## 📋 Upstream YASB installation

For detailed installation instructions and system requirements, visit the [installation docs](https://github.com/amnweb/yasb/wiki/Installation). 
But to get started quickly, choose one of the installation methods below:
<br/><br/>
<details open>
<summary><strong>Download .msi from GitHub</strong></summary>
<br/>
Go to the <a href="https://github.com/amnweb/yasb/releases/latest">YASB GitHub releases</a>, click Assets to reveal the downloads, and choose the installer that matches your architecture. For most devices, that's the x64 installer.
</details>

<details>
<summary><strong>WinGet</strong></summary>
<br/>
Download YASB from <a href="https://github.com/microsoft/winget-cli#installing-the-client">WinGet</a>. Updating YASB via winget will respect the current YASB installation scope. To install YASB, run the following command from the command line / PowerShell:

*User scope installer [default]*
```powershell
winget install AmN.yasb
```

*Machine-wide scope installer*
```powershell
winget install --scope machine AmN.yasb
```
</details>

<details>
<summary><strong>Scoop</strong></summary>
<br/>
Download YASB from <a href="https://scoop.sh/">Scoop</a>. Updating YASB via Scoop will respect the current YASB installation scope. To install YASB using Scoop, run the following command from the command line / PowerShell:

*Install YASB using Scoop*
```powershell
scoop bucket add extras
scoop install extras/yasb
```
</details>
 
<details>
<summary><strong>Chocolatey</strong></summary>
<br/>
Download YASB from <a href="https://chocolatey.org/">Chocolatey</a>. Updating YASB via Chocolatey will respect the current YASB installation scope. To install YASB using Chocolatey, run the following command from the command line / PowerShell:

*Install YASB using Chocolatey*
```powershell
choco install yasb
```
</details>
 
## 💻 Upstream YASB demo
![Dark Theme](https://raw.githubusercontent.com/amnweb/yasb/main/docs/assets/readme/demo-dark.jpg)
![Light Theme](https://raw.githubusercontent.com/amnweb/yasb/main/docs/assets/readme/demo-light.jpg)


## 🛠️ List of currently available widgets in YASB.

| Widget | Description |
| --- | --- |
| [Active Windows Title](https://github.com/amnweb/yasb/wiki/(Widget)-Active-Windows-Title) | Displays the title of the currently active window. |
| [Applications](https://github.com/amnweb/yasb/wiki/(Widget)-Applications) | Shows a list of predefined applications. |
| [Audio Visualizer](https://github.com/amnweb/yasb/wiki/(Widget)-Audio-Visualizer) | Native audio visualizer for the default output device (WASAPI loopback)
| [Battery](https://github.com/amnweb/yasb/wiki/(Widget)-Battery) | Displays the current battery status. |
| [Bluetooth](https://github.com/amnweb/yasb/wiki/(Widget)-Bluetooth) | Shows the current Bluetooth status and connected devices. |
| [Brightness](https://github.com/amnweb/yasb/wiki/(Widget)-Brightness) | Displays and change the current brightness level. |
| [Cava](https://github.com/amnweb/yasb/wiki/(Widget)-Cava) | Displays audio visualizer using Cava. |
| [Claude Usage](https://github.com/amnweb/yasb/wiki/(Widget)-Claude-Usage) | Shows your Claude subscription usage. |
| [Codex Usage](https://github.com/amnweb/yasb/wiki/(Widget)-Codex-Usage) | Shows your Codex rate-limit usage. |
| [Copilot](https://github.com/amnweb/yasb/wiki/(Widget)-Copilot) | GitHub Copilot usage with a detailed menu showing statistics |
| [CPU](https://github.com/amnweb/yasb/wiki/(Widget)-CPU) | Shows the current CPU usage and information. |
| [Clock](https://github.com/amnweb/yasb/wiki/(Widget)-Clock) | Displays the current time and date, with customizable formats. |
| [Control Center](https://github.com/amnweb/yasb/wiki/(Widget)-Control-Center) | A customizable quick-settings control center with quick actions, sliders, and media controls. |
| [Custom](https://github.com/amnweb/yasb/wiki/(Widget)-Custom) | Create a custom widget. |
| [Do Not Disturb](https://github.com/amnweb/yasb/wiki/(Widget)-Dnd) | Monitor and toggle Windows Focus Assist (Do Not Disturb). |
| [Github](https://github.com/amnweb/yasb/wiki/(Widget)-Github) | Shows notifications from GitHub. |
| [GlazeWM Binding Mode](https://github.com/amnweb/yasb/wiki/(Widget)-GlazeWM-Binding-Mode) | GlazeWM binding mode widget. |
| [GlazeWM Tiling Direction](https://github.com/amnweb/yasb/wiki/(Widget)-GlazeWM-Tiling-Direction) | GlazeWM tiling direction widget. |
| [GlazeWM Workspaces](https://github.com/amnweb/yasb/wiki/(Widget)-GlazeWM-Workspaces) | GlazeWM workspaces widget. |
| [Glucose Monitor](https://github.com/amnweb/yasb/wiki/(Widget)-Glucose-Monitor) | Nightscout CGM Widget. |
| [Grouper](https://github.com/amnweb/yasb/wiki/(Widget)-Grouper) | Groups multiple widgets together in a container. |
| [GPU](https://github.com/amnweb/yasb/wiki/(Widget)-GPU) | Displays GPU utilization, temperature, and memory usage. |
| [Home](https://github.com/amnweb/yasb/wiki/(Widget)-Home) | A customizable home widget menu. |
| [Disk](https://github.com/amnweb/yasb/wiki/(Widget)-Disk) | Displays disk usage information. |
| [Language](https://github.com/amnweb/yasb/wiki/(Widget)-Language) | Shows the current input language and allows switching between languages. |
| [Launchpad](https://github.com/amnweb/yasb/wiki/(Widget)-Launchpad) | A customizable launchpad for quick access to applications. |
| [Libre Hardware Monitor](https://github.com/amnweb/yasb/wiki/(Widget)-Libre-HW-Monitor) | Connects to Libre Hardware Monitor to get sensor data. |
| [Media](https://github.com/amnweb/yasb/wiki/(Widget)-Media) | Displays media controls and information. |
| [Media Lite](https://github.com/amnweb/yasb/wiki/(Widget)-Media-Lite) | A vertical and minimal album-style media widget. |
| [Memory](https://github.com/amnweb/yasb/wiki/(Widget)-Memory) | Shows current memory usage and information. |
| [Microphone](https://github.com/amnweb/yasb/wiki/(Widget)-Microphone) | Displays the current microphone status. |
| [Notifications](https://github.com/amnweb/yasb/wiki/(Widget)-Notifications) | Shows the number of notifications from Windows. |
| [Notes](https://github.com/amnweb/yasb/wiki/(Widget)-Notes) | A simple notes widget that allows you to add, delete, and view notes. |
| [OBS](https://github.com/amnweb/yasb/wiki/(Widget)-Obs) | Integrates with OBS Studio to show various streaming information. |
| [Open Meteo](https://github.com/amnweb/yasb/wiki/(Widget)-Open-Meteo) | Displays weather information using the Open Meteo API. |
| [Power Plan](https://github.com/amnweb/yasb/wiki/(Widget)-Power-Plan) | Displays the current power plan and allows switching between plans. |
| [Server Monitor](https://github.com/amnweb/yasb/wiki/(Widget)-Server-Monitor) | Monitors server status. |
| [Systray](https://github.com/amnweb/yasb/wiki/(Widget)-Systray) | Displays system tray icons. |
| [Traffic](https://github.com/amnweb/yasb/wiki/(Widget)-Traffic) | Displays network traffic information. |
| [Todo](https://github.com/amnweb/yasb/wiki/(Widget)-Todo) | Organizes your tasks and to-do lists. |
| [Taskbar](https://github.com/amnweb/yasb/wiki/(Widget)-Taskbar) | A customizable taskbar for launching applications. |
| [Pomodoro](https://github.com/amnweb/yasb/wiki/(Widget)-Pomodoro) | A Pomodoro timer widget. |
| [Power Menu](https://github.com/amnweb/yasb/wiki/(Widget)-Power-Menu) | A menu for power options. |
| [Quick Launch](https://github.com/amnweb/yasb/wiki/(Widget)-Quick-Launch) | A powerful and customizable quick launcher widget, supporting many different plugins. |
| [Recycle Bin](https://github.com/amnweb/yasb/wiki/(Widget)-Recycle-Bin) | Shows the status of the recycle bin. |
| [Update Checker](https://github.com/amnweb/yasb/wiki/(Widget)-Update-Check) | Checks for available updates using Windows Update, Winget and Scoop. |
| [Visual Studio Code](https://github.com/amnweb/yasb/wiki/(Widget)-VSCode) | Shows recently opened folders in Visual Studio Code. |
| [Volume](https://github.com/amnweb/yasb/wiki/(Widget)-Volume) | Shows and controls the system volume. |
| [Wallpapers](https://github.com/amnweb/yasb/wiki/(Widget)-Wallpapers) | Wallpapers manager widget. |
| [Weather](https://github.com/amnweb/yasb/wiki/(Widget)-Weather) | Displays current weather information. |
| [WiFi](https://github.com/amnweb/yasb/wiki/(Widget)-WiFi) | Shows the current WiFi status and available networks. |
| [WHKD](https://github.com/amnweb/yasb/wiki/(Widget)-Whkd) | Shows the current hotkey binding mode of WHKD. |  
| [Windows-Desktops](https://github.com/amnweb/yasb/wiki/(Widget)-Windows-Desktops) | Windows virtual desktops widget. |
| [Window Controls](https://github.com/amnweb/yasb/wiki/(Widget)-Window-Controls) | Window Controls widget provides buttons for minimizing, maximizing/restoring, and closing the focused window. |
| [Window Switcher](https://github.com/amnweb/yasb/wiki/(Widget)-Window-Switcher) | A fast, lightweight app switcher. |
| [Komorebi Control](https://github.com/amnweb/yasb/wiki/(Widget)-Komorebi-Control) | Komorebi control widget. |
| [Komorebi Layout](https://github.com/amnweb/yasb/wiki/(Widget)-Komorebi-Layout) | Shows the current layout of Komorebi. |
| [Komorebi Stack](https://github.com/amnweb/yasb/wiki/(Widget)-Komorebi-Stack) | Shows windows in the current Komorebi stack. |
| [Komorebi Workspaces](https://github.com/amnweb/yasb/wiki/(Widget)-Komorebi-Workspaces) | Komorebi workspaces widget. |


## 🤝 Contributors
Thanks to our amazing contributors!

[![YASB Contributors](https://contrib.rocks/image?repo=amnweb/yasb)](https://github.com/amnweb/yasb/graphs/contributors)

## 🔑 Code Signing Policy
Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by [SignPath Foundation](https://signpath.org/)
