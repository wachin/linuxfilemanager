"""Shared teardown helpers for GUI tests that build a MainWindow.

Closing a MainWindow while file workers are still in flight makes
``MainWindow.closeEvent`` show a modal ``QMessageBox`` confirmation
("Operations in progress"), which blocks the test suite in offscreen mode.
These helpers drain the workers/queue first and then close the window with all
``QMessageBox`` static methods replaced by non-blocking defaults, so a test can
never hang on a forgotten dialog.  ``closeEvent`` behavior itself is not
changed.
"""

from __future__ import annotations

import time
from typing import Optional
from unittest.mock import patch

from PyQt6.QtWidgets import QApplication, QMessageBox


def _operations_idle(window) -> bool:
    """Return True when no file workers are running or queued."""
    active = getattr(window, "_active_workers", None)
    queue = getattr(window, "_operation_queue", None)
    pending = getattr(queue, "pending_count", 0) if queue is not None else 0
    return not active and not pending


def _pump_until(condition, timeout=15.0):
    """Pump the Qt event loop until ``condition()`` is true or timeout expires."""
    app = QApplication.instance()
    if app is None:
        return bool(condition())
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.02)
    return bool(condition())


_MESSAGE_BOX_PATCHES = (
    (QMessageBox, "question", QMessageBox.StandardButton.Yes),
    (QMessageBox, "warning", QMessageBox.StandardButton.Ok),
    (QMessageBox, "information", QMessageBox.StandardButton.Ok),
    (QMessageBox, "critical", QMessageBox.StandardButton.Ok),
)


def close_main_window(window: Optional[object], timeout: float = 15.0) -> None:
    """Close a MainWindow test instance without hanging.

    Drains in-flight workers/queue first so closeEvent's "Operations in
    progress" confirmation never appears, then answers any remaining modal
    ``QMessageBox`` with a non-blocking default so the test cannot hang.
    ``closeEvent`` behavior itself is not changed.
    """
    if window is None:
        return
    _pump_until(lambda: _operations_idle(window), timeout=timeout)
    patches = [
        patch.object(cls, name, return_value=default)
        for cls, name, default in _MESSAGE_BOX_PATCHES
    ]
    for p in patches:
        p.start()
    try:
        window.close()
    finally:
        for p in patches:
            p.stop()
