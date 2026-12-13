from __future__ import annotations

import base64
import codecs
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, ClassVar

try:
    import winreg
except ImportError:
    winreg = None

from core.services.media_v2.equalizer.audio_device import AudioOutputState
from core.services.media_v2.equalizer.state import (
    BACKUP_FILENAME,
    BEGIN_MARKER,
    END_MARKER,
    FREQUENCIES,
    INCLUDE_LINE,
    MANAGED_FILENAME,
    ApoAppliedState,
    ApoApplyResult,
    ApoWriteOptions,
    ConfigText,
    EqualizerApoInstallation,
    ExistingConfigAnalysis,
    ExistingConfigKind,
)
from core.services.media_v2.native.route import NativeApoRoute, NativeAudioState, NativeCommit, native_parameters

logger = logging.getLogger("EqualizerAPO")
_REGISTRY_PATH = r"SOFTWARE\EqualizerAPO"
_GUID_RE = re.compile(r"^\{[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\}$", re.I)
_MANAGED_BLOCK_RE = re.compile(rf"(?ms)^\s*{re.escape(BEGIN_MARKER)}\s*$.*?^\s*{re.escape(END_MARKER)}\s*$")
_STOCK_GRAPHIC_FREQS = (25, 40, 63, 100, 160, 250, 400, 630, 1000, 1600, 2500, 4000, 6300, 10000, 16000)
_PREAMP_RE = re.compile(r"^\s*Preamp\s*:\s*([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*dB\s*$", re.IGNORECASE)
_GRAPHIC_EQ_RE = re.compile(r"^\s*GraphicEQ\s*:\s*(.*?)\s*$", re.IGNORECASE)
_INCLUDE_LINE_RE = re.compile(r"^\s*Include\s*:\s*(.*?)\s*$", re.IGNORECASE)
_KNOWN_PROCESSING_RE = re.compile(
    r"^\s*(?:Preamp|GraphicEQ|Filter(?:\s+\d+)?|Convolution|Copy|Delay|LoudnessCorrection|Include|Channel|Device|Eval)\s*:",
    re.IGNORECASE,
)


def discover_equalizer_apo_details(registry: Any = winreg) -> tuple[EqualizerApoInstallation | None, str]:
    """Return installation plus a stable discovery status for UI diagnostics."""
    if registry is None:
        return None, "not_installed"
    access = registry.KEY_READ
    if hasattr(registry, "KEY_WOW64_64KEY"):
        access |= registry.KEY_WOW64_64KEY
    try:
        key_context = registry.OpenKey(registry.HKEY_LOCAL_MACHINE, _REGISTRY_PATH, 0, access)
    except FileNotFoundError, OSError:
        return None, "not_installed"
    with key_context as key:
        try:
            install_path = str(registry.QueryValueEx(key, "InstallPath")[0] or "").strip()
        except FileNotFoundError, OSError:
            install_path = ""
        try:
            config_path = str(registry.QueryValueEx(key, "ConfigPath")[0] or "").strip()
        except FileNotFoundError, OSError:
            config_path = ""
    if not install_path:
        return None, "missing_install_path"
    if not config_path:
        return None, "missing_config_path"
    return EqualizerApoInstallation(
        Path(os.path.expandvars(install_path)),
        Path(os.path.expandvars(config_path)),
    ), "ready"


def discover_equalizer_apo(registry: Any = winreg) -> EqualizerApoInstallation | None:
    """Discover Equalizer APO from HKLM without assuming Program Files."""
    return discover_equalizer_apo_details(registry)[0]


def validate_gains(gains: Sequence[float]) -> tuple[float, ...]:
    values = tuple(float(value) for value in gains)
    if len(values) != len(FREQUENCIES):
        raise ValueError("Equalizer APO requires exactly 10 gains")
    if any(not -12.0 <= value <= 12.0 for value in values):
        raise ValueError("Equalizer APO gains must be between -12 and +12 dB")
    return values


def automatic_preamp(gains: Sequence[float]) -> float:
    values = validate_gains(gains)
    return -max(0.0, max(values))


def _format_db(value: float) -> str:
    rounded = round(float(value), 2)
    if abs(rounded - round(rounded)) < 1e-9:
        return str(int(round(rounded)))
    return f"{rounded:.2f}".rstrip("0").rstrip(".")


def build_device_selector(endpoint_guid: str) -> str:
    guid = (endpoint_guid or "").strip()
    if not _GUID_RE.fullmatch(guid):
        raise ValueError("A valid playback endpoint GUID is required")
    return f"Device: {guid}"


def build_graphic_eq(gains: Sequence[float]) -> str:
    values = validate_gains(gains)
    pairs = "; ".join(f"{frequency} {_format_db(gain)}" for frequency, gain in zip(FREQUENCIES, values))
    return f"GraphicEQ: {pairs}"


def render_managed_config(
    gains: Sequence[float],
    endpoint_guid: str,
    *,
    auto_preamp: bool = True,
    preamp_db: float = 0.0,
    enabled: bool = True,
) -> str:
    values = validate_gains(gains)
    if not enabled:
        values = (0.0,) * len(FREQUENCIES)
    preamp = automatic_preamp(values) if auto_preamp else float(preamp_db)
    if not -24 <= preamp <= 12:
        raise ValueError("Equalizer APO preamp must be between -24 and +12 dB")
    lines = [
        "# Media Widget V2 managed Equalizer APO configuration.",
        "# Changes may be overwritten while YASB is running.",
        "",
        build_device_selector(endpoint_guid),
        "Channel: all",
        "",
        f"Preamp: {_format_db(preamp)} dB",
        build_graphic_eq(values),
        "",
        "# Restore the default selector for any user config parsed after this include.",
        "Device: all",
        "",
    ]
    return "\n".join(lines)


def render_native_config(route: NativeApoRoute, commit: NativeCommit, endpoint_guid: str) -> str:
    chunk = base64.b64encode(commit.bootstrap.pack()).decode("ascii")
    return "\n".join(
        [
            "# Media Widget V2 managed Equalizer APO configuration.",
            "# Native route bootstrap; current settings live in the selected YASB profile.",
            "",
            build_device_selector(endpoint_guid),
            "Channel: L R",
            "",
            f'VSTPlugin: Library "{route.api.path}" ChunkData "{chunk}"',
            "",
            "# Restore the default selector for any user config parsed after this include.",
            "Device: all",
            "Channel: all",
            "",
        ]
    )


def _include_basename(value: str) -> str:
    target = value.strip().strip('"').replace("\\", "/")
    return target.rsplit("/", 1)[-1].casefold()


def _parse_graphic_eq(line: str) -> tuple[tuple[float, float], ...] | None:
    match = _GRAPHIC_EQ_RE.fullmatch(line)
    if not match:
        return None
    pairs: list[tuple[float, float]] = []
    try:
        for item in match.group(1).split(";"):
            fields = item.split()
            if len(fields) != 2:
                return None
            pairs.append((float(fields[0]), float(fields[1])))
    except ValueError:
        return None
    return tuple(pairs)


def _saved_graphic_gains(payload: bytes) -> tuple[float, ...]:
    """Restore only a complete file produced by our renderer, never a partial or native route."""
    text = payload.decode("utf-8-sig").replace("\r\n", "\n")
    lines = text.splitlines()
    pairs = _parse_graphic_eq(lines[7]) if len(lines) >= 8 else None
    preamp = _PREAMP_RE.fullmatch(lines[6]) if pairs else None
    if pairs and preamp:
        gains = validate_gains([gain for _, gain in pairs])
        expected = render_managed_config(
            gains, lines[3].removeprefix("Device: "), auto_preamp=False, preamp_db=float(preamp.group(1))
        )
        if expected == text:
            return gains
    raise ValueError("Unrecognized saved Graphic EQ file. Check the processor and restore a valid backup.")


def _active_config_lines(config_text: str) -> list[tuple[int, str]]:
    """Return active non-comment lines outside the managed YASB block."""
    active: list[tuple[int, str]] = []
    in_managed_block = False
    for index, raw in enumerate((config_text or "").splitlines()):
        stripped = raw.strip()
        if stripped == BEGIN_MARKER:
            in_managed_block = True
            continue
        if in_managed_block:
            if stripped == END_MARKER:
                in_managed_block = False
            continue
        if not stripped or stripped.startswith("#"):
            continue
        active.append((index, stripped))
    return active


def _is_neutral_command(line: str) -> bool:
    preamp = _PREAMP_RE.fullmatch(line)
    if preamp:
        return abs(float(preamp.group(1))) < 1e-9
    graphic = _parse_graphic_eq(line)
    return graphic is not None and bool(graphic) and all(abs(gain) < 1e-9 for _frequency, gain in graphic)


def _is_stock_graphic_eq(line: str) -> bool:
    graphic = _parse_graphic_eq(line)
    if graphic is None or len(graphic) != len(_STOCK_GRAPHIC_FREQS):
        return False
    return tuple(frequency for frequency, _ in graphic) == _STOCK_GRAPHIC_FREQS and all(
        abs(gain) < 1e-9 for _frequency, gain in graphic
    )


def analyze_existing_config(config_text: str) -> ExistingConfigAnalysis:
    """Conservatively classify the parent Equalizer APO configuration.

    STOCK is intentionally narrow: the entire active config must be the known
    Equalizer APO sample chain observed in 1.4.x (preamp -6 dB, example.txt,
    then the stock 15-band all-zero GraphicEQ). Any additional active command
    prevents automatic neutralization.
    """
    active = _active_config_lines(config_text)
    if not active:
        return ExistingConfigAnalysis(ExistingConfigKind.EMPTY, False, reason="No active Equalizer APO commands.")

    include_names: list[str] = []
    for _index, line in active:
        match = _INCLUDE_LINE_RE.fullmatch(line)
        if match:
            include_names.append(_include_basename(match.group(1)))
    peace = any(name.startswith("peace") for name in include_names)
    if peace:
        return ExistingConfigAnalysis(
            ExistingConfigKind.PEACE,
            True,
            peace_detected=True,
            reason="A Peace-managed Include is active.",
        )

    if len(active) == 3:
        preamp = _PREAMP_RE.fullmatch(active[0][1])
        include = _INCLUDE_LINE_RE.fullmatch(active[1][1])
        if (
            preamp
            and abs(float(preamp.group(1)) + 6.0) < 1e-9
            and include
            and include.group(1).strip('"').casefold() == "example.txt"
            and _is_stock_graphic_eq(active[2][1])
        ):
            return ExistingConfigAnalysis(
                ExistingConfigKind.STOCK,
                True,
                stock_lines=tuple(index for index, _line in active),
                reason="Known Equalizer APO stock/sample processing chain.",
            )

    if all(_is_neutral_command(line) for _index, line in active):
        return ExistingConfigAnalysis(
            ExistingConfigKind.NEUTRAL,
            False,
            reason="Only neutral preamp/GraphicEQ commands are active.",
        )

    if all(_KNOWN_PROCESSING_RE.match(line) for _index, line in active):
        return ExistingConfigAnalysis(
            ExistingConfigKind.CUSTOM,
            True,
            reason="Existing Equalizer APO processing commands or Includes are active.",
        )

    return ExistingConfigAnalysis(
        ExistingConfigKind.UNKNOWN,
        True,
        reason="The existing Equalizer APO configuration contains unrecognized active commands.",
    )


def detect_external_filters(config_text: str) -> bool:
    """Backward-compatible boolean view of the richer config analysis."""
    return analyze_existing_config(config_text).external_filters


def neutralize_stock_config(config_text: str, analysis: ExistingConfigAnalysis) -> str:
    """Comment only the three lines proven by analysis to be the stock chain."""
    if analysis.kind != ExistingConfigKind.STOCK or len(analysis.stock_lines) != 3:
        raise ValueError("Only a confidently recognized stock Equalizer APO config can be neutralized")
    stock_lines = set(analysis.stock_lines)
    rewritten: list[str] = []
    for index, raw in enumerate(config_text.splitlines(keepends=True)):
        if index not in stock_lines:
            rewritten.append(raw)
            continue
        content = raw.rstrip("\r\n")
        ending = raw[len(content) :]
        indent = content[: len(content) - len(content.lstrip())]
        command = content[len(indent) :]
        rewritten.append(f"{indent}# YASB neutralized stock: {command}{ending}")
    return "".join(rewritten)


def insert_managed_include(config_text: str, newline: str = "\n", *, directory: Path | None = None) -> tuple[str, bool]:
    """Install one managed block, upgrading one bare YASB Include when safe."""
    starts = config_text.count(BEGIN_MARKER)
    ends = config_text.count(END_MARKER)
    lines = config_text.splitlines(keepends=True)
    managed_lines: list[int] = []
    for index, raw in enumerate(lines):
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        include = _INCLUDE_LINE_RE.fullmatch(stripped)
        if include and _include_basename(include.group(1)) == MANAGED_FILENAME.casefold():
            path = include.group(1).strip()
            if path.startswith('"') and path.endswith('"'):
                path = path[1:-1]
            if Path(path) != Path(MANAGED_FILENAME) and (
                directory is None or Path(path) != directory / MANAGED_FILENAME
            ):
                raise ValueError("YASB Include points outside the managed location")
            managed_lines.append(index)
    if starts or ends:
        if starts != 1 or ends != 1 or not _MANAGED_BLOCK_RE.search(config_text):
            raise ValueError("Equalizer APO config contains an incomplete or duplicate YASB marker block")
        stripped_lines = [line.strip() for line in lines]
        active = [
            i
            for i in range(stripped_lines.index(BEGIN_MARKER) + 1, stripped_lines.index(END_MARKER))
            if stripped_lines[i] and not stripped_lines[i].startswith("#")
        ]
        if len(managed_lines) != 1 or active != managed_lines:
            raise ValueError(f"Expected exactly one active {INCLUDE_LINE} inside the YASB block")
        return config_text, False
    if len(managed_lines) > 1:
        raise ValueError("Equalizer APO config contains multiple bare YASB Include lines")

    if len(managed_lines) == 1:
        index = managed_lines[0]
        raw = lines[index]
        content = raw.rstrip("\r\n")
        line_ending = raw[len(content) :] or newline
        indent = content[: len(content) - len(content.lstrip())]
        lines[index] = (
            line_ending.join(
                (
                    indent + BEGIN_MARKER,
                    indent + INCLUDE_LINE,
                    indent + END_MARKER,
                )
            )
            + line_ending
        )
        return "".join(lines), True

    block = newline.join((BEGIN_MARKER, INCLUDE_LINE, END_MARKER))
    prefix = config_text
    if prefix and not prefix.endswith(("\n", "\r")):
        prefix += newline
    if prefix:
        prefix += newline
    return prefix + block + newline, True


def read_config_text(path: Path) -> ConfigText:
    payload = path.read_bytes()
    if payload.startswith(codecs.BOM_UTF16_LE) or payload.startswith(codecs.BOM_UTF16_BE):
        encoding = "utf-16"
    elif payload.startswith(codecs.BOM_UTF8):
        encoding = "utf-8-sig"
    else:
        encoding = "utf-8"
    try:
        text = payload.decode(encoding)
    except UnicodeDecodeError:
        encoding = "cp1252"
        text = payload.decode(encoding)
    newline = "\r\n" if "\r\n" in text else "\n"
    return ConfigText(text, encoding, newline)


def atomic_write_text(path: Path, text: str, encoding: str = "utf-8") -> None:
    _atomic_write_bytes(path, text.encode(encoding))


def _atomic_write_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
    temporary_path = Path(temporary)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_path, path)
    except Exception:
        try:
            temporary_path.unlink(missing_ok=True)
        except Exception:
            pass
        raise


@dataclass(frozen=True)
class _ParentUpdate:
    path: Path
    original: ConfigText
    updated: str

    def commit(self) -> None:
        if read_config_text(self.path) != self.original:
            raise OSError("Parent configuration changed during setup")
        backup = self.path.with_name(BACKUP_FILENAME)
        if not backup.exists():
            shutil.copy2(self.path, backup)
        atomic_write_text(self.path, self.updated, self.original.encoding)


class EqualizerApoConfigManager:
    """Registry discovery and the small slice of Equalizer APO config YASB owns."""

    # Include/backup/managed writes and mutable attempt diagnostics form one
    # transaction, including calls made outside the Qt writer.
    _write_lock: ClassVar[threading.RLock] = threading.RLock()
    _revision: ClassVar[int] = 0
    _states: ClassVar[dict[str, ApoAppliedState]] = {}
    _listeners: ClassVar[list[Callable[[ApoAppliedState], None]]] = []

    @classmethod
    def subscribe(cls, callback: Callable[[ApoAppliedState], None]) -> None:
        cls._listeners.append(callback)

    @classmethod
    def unsubscribe(cls, callback: Callable[[ApoAppliedState], None]) -> None:
        cls._listeners.remove(callback)

    @classmethod
    def applied_for(cls, key: str) -> ApoAppliedState | None:
        # Immutable snapshots can be read without waiting on file I/O.
        return cls._states.get(key)

    def __init__(self, registry: Any = winreg) -> None:
        self._registry = registry
        self._installation_checked = False
        self._installation: EqualizerApoInstallation | None = None
        self._discovery_status = "unknown"
        self._external_filters = False
        self._analysis = ExistingConfigAnalysis(ExistingConfigKind.UNKNOWN, False)
        self._stock_neutralized = False

    def target_key(self) -> str:
        installation, _status = discover_equalizer_apo_details(self._registry)
        if installation is not None:
            try:
                return os.path.normcase(str((installation.config_path / MANAGED_FILENAME).resolve()))
            except OSError, RuntimeError, ValueError:
                pass
        return f"unresolved:{id(self._registry)}"

    @property
    def installation(self) -> EqualizerApoInstallation | None:
        if not self._installation_checked:
            self._installation_checked = True
            self._installation, self._discovery_status = discover_equalizer_apo_details(self._registry)
        return self._installation

    @property
    def external_filters(self) -> bool:
        return self._external_filters

    def _prepare_parent(self, manage_include: bool) -> ApoApplyResult | _ParentUpdate | None:
        self._external_filters = False
        self._analysis = ExistingConfigAnalysis(ExistingConfigKind.UNKNOWN, False)
        self._stock_neutralized = False
        installation = self.installation
        if installation is None:
            if self._discovery_status == "missing_install_path":
                return ApoApplyResult(
                    "Equalizer APO — setup required",
                    "Equalizer APO registry key exists but InstallPath is missing.",
                )
            if self._discovery_status == "missing_config_path":
                return ApoApplyResult(
                    "Equalizer APO — setup required",
                    "Equalizer APO registry key exists but ConfigPath is missing.",
                )
            return ApoApplyResult("Visual only — Equalizer APO not installed")

        config_path = installation.config_path
        if not config_path.is_dir():
            return ApoApplyResult("Equalizer APO — setup required", f"ConfigPath does not exist: {config_path}")
        parent = config_path / "config.txt"
        if not parent.is_file():
            return ApoApplyResult("Equalizer APO — setup required", f"Missing {parent}")
        try:
            config = read_config_text(parent)
        except PermissionError as error:
            return ApoApplyResult("Equalizer APO — write access denied", str(error))
        except OSError as error:
            return ApoApplyResult("Equalizer APO — setup required", str(error))

        analysis = analyze_existing_config(config.text)
        self._analysis = analysis
        self._external_filters = analysis.external_filters
        try:
            updated, include_changed = insert_managed_include(config.text, config.newline, directory=config_path)
            if not manage_include and include_changed:
                return ApoApplyResult(
                    "Equalizer APO — setup required",
                    f"Add these lines to {parent}:\n{BEGIN_MARKER}\n{INCLUDE_LINE}\n{END_MARKER}",
                    external_filters=self._external_filters,
                )
            if manage_include and analysis.kind == ExistingConfigKind.STOCK:
                updated = neutralize_stock_config(config.text, analysis)
                updated, _ = insert_managed_include(updated, config.newline, directory=config_path)
                self._stock_neutralized = True
            if updated == config.text:
                return None
            return _ParentUpdate(parent, config, updated)
        except PermissionError as error:
            return ApoApplyResult(
                "Equalizer APO — write access denied",
                f"Could not update {parent}. Add manually: {INCLUDE_LINE}. {error}",
                external_filters=self._external_filters,
            )
        except (OSError, ValueError) as error:
            return ApoApplyResult(
                "Equalizer APO — setup required",
                f"Could not update {parent}: {error}",
                external_filters=self._external_filters,
            )

    def apply(
        self,
        gains: Sequence[float],
        output: AudioOutputState,
        apo_options: Any,
        *,
        enabled: bool = True,
        native: NativeApoRoute | None = None,
        audio: NativeAudioState = NativeAudioState(),
        generation: int = 0,
        restore: bool = False,
    ) -> ApoApplyResult:
        with self._write_lock:
            options = ApoWriteOptions.snapshot(apo_options)
            # Recheck discovery for every attempt. Bind restore and write to
            # the same installation even if the registry changes mid-job.
            self._installation_checked = False
            installation = self.installation
            if restore and options.processor == "graphic_eq" and installation is not None:
                try:
                    gains = _saved_graphic_gains((installation.config_path / MANAGED_FILENAME).read_bytes())
                except FileNotFoundError:
                    pass  # First use after unavailable registry discovery.
                except (OSError, ValueError) as error:
                    return ApoApplyResult("Equalizer APO — setup required", str(error))
            result = self._apply(
                gains,
                output,
                options,
                enabled=enabled,
                native=native,
                audio=audio,
                generation=generation,
                restore=restore,
            )
            if result.applied:
                assert self._installation is not None
                key = os.path.normcase(str((self._installation.config_path / MANAGED_FILENAME).resolve()))
                EqualizerApoConfigManager._revision += 1
                state = ApoAppliedState(
                    key,
                    self._revision,
                    result.native_parameters.gains
                    if result.native_parameters is not None
                    else validate_gains(gains)
                    if enabled
                    else (0.0,) * len(FREQUENCIES),
                    output,
                    options,
                    NativeAudioState.from_parameters(result.native_parameters)
                    if result.native_parameters is not None
                    else audio,
                )
                self._states[key] = state
                result = replace(result, state=state)
            listeners = tuple(self._listeners)
        if result.state is not None:
            for listener in listeners:
                listener(result.state)
        return result

    def _apply(
        self,
        gains: Sequence[float],
        output: AudioOutputState,
        apo_options: ApoWriteOptions,
        *,
        enabled: bool = True,
        native: NativeApoRoute | None = None,
        audio: NativeAudioState = NativeAudioState(),
        generation: int = 0,
        restore: bool = False,
    ) -> ApoApplyResult:
        commit: NativeCommit | None = None
        if apo_options.processor == "native":
            try:
                # Validate everything before parent preparation can change files.
                build_device_selector(output.endpoint_guid)
                installation = self.installation
                if (
                    native is None
                    or installation is None
                    or native.target != os.path.normcase(str((installation.config_path / MANAGED_FILENAME).resolve()))
                    or native.options != apo_options.native
                ):
                    raise ValueError("Native DSP needs a validated route owned by the shared writer")
                values = validate_gains(gains) if enabled else (0.0,) * len(FREQUENCIES)
                parameters = native_parameters(values, audio, apo_options.auto_preamp, apo_options.preamp_db)
                commit = native.prepare(
                    parameters, output.endpoint_guid, generation, restore=restore, auto_preamp=apo_options.auto_preamp
                )
            except (OSError, ValueError, RuntimeError) as error:
                return ApoApplyResult("Native DSP unavailable", str(error))
        elif apo_options.processor != "graphic_eq":
            return ApoApplyResult("Unknown audio processor", apo_options.processor)
        installation = self.installation
        setup = self._prepare_parent(bool(apo_options.manage_include))
        if isinstance(setup, ApoApplyResult):
            return setup
        if installation is None:
            return ApoApplyResult("Visual only — Equalizer APO not installed")
        if not output.endpoint_guid:
            return ApoApplyResult(
                "Equalizer APO — output unavailable",
                "Windows did not provide a default multimedia render endpoint.",
                external_filters=self._external_filters,
            )
        try:
            if commit is not None:
                assert native is not None
                payload = render_native_config(native, commit, output.endpoint_guid)
            else:
                payload = render_managed_config(
                    gains,
                    output.endpoint_guid,
                    auto_preamp=bool(apo_options.auto_preamp),
                    preamp_db=float(apo_options.preamp_db),
                    enabled=enabled,
                )
            target = installation.config_path / MANAGED_FILENAME
            try:
                current = target.read_bytes()
            except FileNotFoundError:
                current = None
            if commit is not None:
                assert native is not None
                backup = target.with_suffix(target.suffix + ".yasb-native-backup")
                if current and not backup.exists():
                    shutil.copy2(target, backup)
                native.persist(commit)
            changed = payload.encode("utf-8") != current
            if changed:
                atomic_write_text(target, payload, "utf-8")
            if setup is not None:
                # Enable the include only once its target exists. Undo our leaf
                # replacement if another editor or a denied write blocks setup.
                try:
                    setup.commit()
                except OSError, ValueError:
                    if changed and target.read_bytes() == payload.encode("utf-8"):
                        if current is None:
                            target.unlink()
                        else:
                            _atomic_write_bytes(target, current)
                    raise
                self._analysis = analyze_existing_config(setup.updated)
                self._external_filters = self._analysis.external_filters
        except PermissionError as error:
            return ApoApplyResult(
                "Equalizer APO — write access denied",
                str(error),
                external_filters=self._external_filters,
            )
        except (OSError, ValueError) as error:
            return ApoApplyResult(
                "Equalizer APO — setup required",
                str(error),
                external_filters=self._external_filters,
            )

        if commit is not None:
            assert native is not None
            native.publish(commit)
            return ApoApplyResult(
                "Saved; native processing unconfirmed",
                "Settings and route persisted. Resident processing is reported separately.",
                True,
                self._external_filters,
                native_parameters=commit.parameters,
            )
        if self._stock_neutralized:
            return ApoApplyResult(
                "Equalizer APO — stock config neutralized",
                "The recognized Equalizer APO stock/sample processing was commented after backup; Media Widget V2 EQ is applied.",
                True,
                False,
            )
        if self._analysis.kind == ExistingConfigKind.PEACE:
            return ApoApplyResult(
                "Equalizer APO — Peace detected",
                "Media Widget V2 EQ is applied without modifying Peace; both filter chains may stack.",
                True,
                True,
            )
        if self._external_filters:
            detail = (
                "The recognized stock/sample filters remain enabled and may stack with Media Widget V2 EQ."
                if self._analysis.kind == ExistingConfigKind.STOCK
                else "Media Widget V2 EQ is active, but existing Equalizer APO filters are also enabled and may stack with it."
            )
            return ApoApplyResult(
                "Equalizer APO — existing filters detected",
                detail,
                True,
                True,
            )
        return ApoApplyResult("", "", True, False)

    def open_configurator(self) -> bool:
        installation = self.installation
        if installation is None:
            return False
        candidates = (installation.install_path / "Configurator.exe", installation.install_path / "Editor.exe")
        executable = next((path for path in candidates if path.is_file()), None)
        if executable is None:
            return False
        subprocess.Popen([str(executable)], shell=False)
        return True
