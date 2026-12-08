"""Chrome budget tests (Phase 14.2 / B4).

Offscreen Qt: assert that the removed chrome is gone, the tab bar is hidden
for one tab, the Persist label no longer exists, the sidebar is resizable
(not fixed width), and the preview panel defaults to hidden.

Also measures the *real rendered geometry* (same QStyle as the reference
screenshots) to verify the chrome budget and visible-row targets:
- 1360x768 maximized: non-list chrome <= 140 px, details view >= 24 rows.
- ~980x650: details view >= 16 rows.
"""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

import pytest

from PyQt6.QtWidgets import QApplication

import lfmapp.core.config as config_module
from lfmapp.ui.main_window import MainWindow
from tests.helpers import close_main_window


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path):
    old_dir = config_module.CONFIG_DIR
    old_file = config_module.CONFIG_FILE
    config_module.CONFIG_DIR = tmp_path / "config"
    config_module.CONFIG_FILE = tmp_path / "config.json"
    win = None
    try:
        win = MainWindow()
        yield win
    finally:
        if win is not None:
            close_main_window(win)
        config_module.CONFIG_DIR = old_dir
        config_module.CONFIG_FILE = old_file


def _populate_folder(root: Path, count: int = 200) -> None:
    for i in range(count):
        (root / f"file{i:03d}.txt").write_text("x", encoding="utf-8")


def _pump_until(condition, timeout=10.0):
    app = QApplication.instance()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return bool(condition())


def test_chrome_and_rows_1360x768(window, app):
    window.resize(1360, 768)
    window.showMaximized()
    QApplication.processEvents()
    root = Path(tempfile.mkdtemp()) / "tree"
    root.mkdir()
    for i in range(300):
        (root / f"file{i:03d}.txt").write_text("x", encoding="utf-8")
    window.go_to(root)
    view = window.workspace.details_view
    model = view.model()
    idx = model.index(str(root))
    _pump_until(lambda: model.rowCount(idx) >= 10)
    row_height = view.visualRect(model.index(0, 0, idx)).height() or 24
    visible_rows = view.height() // row_height
    chrome_h = 0
    from PyQt6.QtWidgets import QToolBar
    for tb in window.findChildren(QToolBar):
        chrome_h += tb.height()
    if window.tabbar.isVisible():
        chrome_h += window.tabbar.height()
    chrome_h += window.statusBar().height()
    import shutil
    shutil.rmtree(root.parent, ignore_errors=True)
    # One tab -> tab bar hidden.  Chrome (toolbar + status bar) well under 140 px.
    assert window.tabbar.isVisible() is False
    assert chrome_h <= 140, f"chrome {chrome_h} px > 140 px"
    assert visible_rows >= 24, f"only {visible_rows} rows visible at 1360x768"


def test_visible_rows_980x650(window, app):
    window.resize(980, 650)
    window.show()
    QApplication.processEvents()
    root = Path(tempfile.mkdtemp()) / "tree"
    root.mkdir()
    for i in range(300):
        (root / f"file{i:03d}.txt").write_text("x", encoding="utf-8")
    window.go_to(root)
    view = window.workspace.details_view
    model = view.model()
    idx = model.index(str(root))
    _pump_until(lambda: model.rowCount(idx) >= 10)
    row_height = view.visualRect(model.index(0, 0, idx)).height() or 24
    visible_rows = view.height() // row_height
    import shutil
    shutil.rmtree(root.parent, ignore_errors=True)
    assert visible_rows >= 16, f"only {visible_rows} rows visible at 980x650"


def test_context_toolbar_is_gone(window):
    assert not hasattr(window, "context_toolbar")
    assert not hasattr(window, "context_actions")
    assert not hasattr(window, "context_title_label")


def test_persist_label_is_gone(window):
    assert not hasattr(window, "status_view_persistence")


def test_tab_bar_hidden_for_one_tab(window):
    assert window.tabbar.isVisible() is False


def test_preview_defaults_hidden(window):
    assert window.preview.isVisible() is False
    assert window.preview_action.isChecked() is False


def test_sidebar_is_resizable_not_fixed(window):
    # No setFixedWidth: min/max set, width policy allows resize.
    assert window.sidebar.maximumWidth() > window.sidebar.minimumWidth()
    assert window.sidebar.maximumWidth() == 320
    assert window.sidebar.minimumWidth() == 48
