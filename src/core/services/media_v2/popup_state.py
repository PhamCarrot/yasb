import json
import logging
from pathlib import Path
from typing import Any, cast

from PyQt6.QtCore import QObject, pyqtProperty, pyqtSignal

from core.utils.system import app_data_path


def state_file() -> Path:
    return app_data_path() / "services" / "media_v2" / "popup.json"


class MediaPopupState(QObject):
    tabChanged = pyqtSignal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._tab = 0
        try:
            tab = cast(dict[str, Any], json.loads(state_file().read_text(encoding="utf-8"))).get("tab")
            self._tab = tab if type(tab) is int and 0 <= tab <= 2 else 0
        except FileNotFoundError:
            pass
        except (OSError, ValueError, AttributeError) as error:
            logging.warning("Ignoring the unreadable Media V2 popup state: %s", error)

    def _get_tab(self) -> int:
        return self._tab

    def _set_tab(self, value: int) -> None:
        if value == self._tab or not 0 <= value <= 2:
            return
        self._tab = value
        file = state_file()
        temp = file.with_name(f"{file.name}.tmp")
        try:
            file.parent.mkdir(parents=True, exist_ok=True)
            temp.write_text(json.dumps({"tab": value}), encoding="utf-8")
            temp.replace(file)
        except OSError as error:
            logging.warning("Could not save the Media V2 popup state: %s", error)
            temp.unlink(missing_ok=True)
        self.tabChanged.emit()

    tab = pyqtProperty(int, _get_tab, _set_tab, notify=tabChanged)
