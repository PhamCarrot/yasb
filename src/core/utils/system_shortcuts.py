from PyQt6.QtCore import QObject, pyqtSlot

from core.utils.win32.system_function import function_map


class SystemShortcuts(QObject):
    @pyqtSlot(str, result="bool")
    def run(self, name: str) -> bool:
        action = function_map.get(name)
        if action is None:
            return False
        action()
        return True
