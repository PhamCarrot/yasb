from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any

from core.services.media_v2.equalizer.audio_device import AudioOutputState
from core.services.media_v2.native.api import NativeParameters
from core.services.media_v2.native.route import NativeAudioState, NativeRouteOptions, canonical

if TYPE_CHECKING:
    from core.services.media_v2.equalizer.audio_device import DefaultAudioOutputService
    from core.services.media_v2.equalizer.config import EqualizerApoConfigManager


@dataclass
class ApoTarget:
    intent: ApoWriteRequest | None = None
    applied: ApoAppliedState | None = None
    completed: int = 0
    failed: bool = False
    status: str = ""
    detail: str = ""
    draft_owner: object | None = None


FREQUENCIES = (31, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
MANAGED_FILENAME = "yasb-media-v2-eq.txt"
BACKUP_FILENAME = "config.txt.yasb-backup"
BEGIN_MARKER = "# BEGIN YASB MEDIA V2 EQ"
END_MARKER = "# END YASB MEDIA V2 EQ"
INCLUDE_LINE = f"Include: {MANAGED_FILENAME}"


@dataclass(frozen=True)
class EqualizerApoInstallation:
    install_path: Path
    config_path: Path


@dataclass(frozen=True)
class ConfigText:
    text: str
    encoding: str
    newline: str


@dataclass(frozen=True)
class ApoApplyResult:
    status: str
    detail: str = ""
    applied: bool = False
    external_filters: bool = False
    state: ApoAppliedState | None = None
    native_parameters: NativeParameters | None = None


@dataclass(frozen=True)
class ApoWriteOptions:
    auto_preamp: bool
    preamp_db: float
    manage_include: bool
    processor: str = "graphic_eq"
    native: NativeRouteOptions | None = None

    @classmethod
    def snapshot(cls, options: Any, *, native_profile: str | None = None) -> ApoWriteOptions:
        processor = str(getattr(options, "processor", "graphic_eq"))
        native = getattr(options, "native", None)
        if processor == "native" and native is None:
            from core.config import get_config_dir

            native = NativeRouteOptions(
                canonical(native_profile if native_profile is not None else get_config_dir()),
                str(getattr(options, "native_library", "")),
                str(getattr(options, "native_sha256", "")).lower(),
            )
        return cls(bool(options.auto_preamp), float(options.preamp_db), bool(options.manage_include), processor, native)


@dataclass(frozen=True)
class ApoAppliedState:
    target: str
    revision: int
    gains: tuple[float, ...]
    output: AudioOutputState
    options: ApoWriteOptions
    audio: NativeAudioState = NativeAudioState()


@dataclass(frozen=True)
class ApoWriteRequest:
    generation: int
    intent_revision: int
    gains: tuple[float, ...]
    output: AudioOutputState
    options: ApoWriteOptions
    manager: EqualizerApoConfigManager
    target: str
    output_service: DefaultAudioOutputService
    audio: NativeAudioState = NativeAudioState()
    restore: bool = False


class ExistingConfigKind(StrEnum):
    EMPTY = "empty"
    NEUTRAL = "neutral"
    STOCK = "stock"
    CUSTOM = "custom"
    PEACE = "peace"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ExistingConfigAnalysis:
    kind: ExistingConfigKind
    external_filters: bool
    peace_detected: bool = False
    stock_lines: tuple[int, ...] = ()
    reason: str = ""
