"""Lightweight QObject validity check - no heavy dependencies."""

from collections.abc import Callable
from typing import Any, TypeGuard

import PyQt6.sip as sip
from PyQt6.QtCore import QObject, pyqtProperty


def is_valid_qobject[T](obj: T | None) -> TypeGuard[T]:
    """Check if the object is a valid QObject with specific type."""
    return obj is not None and isinstance(obj, QObject) and not sip.isdeleted(obj)


def option_property(
    key: str,
    kind: type | str,
    *,
    store: str = "values",
    transform: Callable[[Any], Any] | None = None,
    on_change: str | None = "optionChanged",
) -> Any:
    def get(self: Any) -> Any:
        return getattr(self, store)[key]

    def set(self: Any, value: Any) -> None:
        resolved = transform(value) if transform is not None else value
        options = getattr(self, store)
        if on_change is None:
            options[key] = resolved
            return
        if options[key] != resolved:
            options[key] = resolved
            getattr(self, on_change)(key)

    return pyqtProperty(kind, get, set)
