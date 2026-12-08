"""Chrome budget tests (Phase 14.2 / B4).

Offscreen Qt: assert that the removed chrome is gone, the tab bar is hidden
for one tab, the Persist label no longer exists, the sidebar is resizable
(not fixed width), and the preview panel defaults to hidden.

Also measures the *real rendered geometry* (same QStyle as the reference
screenshots) to verify the chrome budget and visible-row targets:
- 1360x768 maximized: non-list chrome <= 140 px, details view >= 24 rows.
- ~980x650: details view >= 16 rows.

All geometry tests run under every installed QStyle (Breeze, Adwaita, Fusion,
Windows) via the ``style`` fixture from conftest.py.
"""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

import pytest

from PyQt6.QtWidgets import QApplication, QToolBar

import lfmapp.core.config as config_module
from lfmapp.ui.main_window import MainWindow
from tests.helpers import close_main_window


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, tmp_path, style):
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


def _top_row_height(window) -> int:
    """Height of the single top row: toolbar (nav + breadcrumb + search)."""
    for tb in window.findChildren(QToolBar):
        return tb.height()
    return 0


def _status_bar_height(window) -> int:
    return window.statusBar().height()


# ── Geometry regression tests (every installed style) ────────────────────


def test_sidebar_tab_text_empty(window, style):
    """Sidebar tabs must be icon-only: no visible text overlapping icons."""
    for i in range(window.sidebar.tab_widget.count()):
        text = window.sidebar.tab_widget.tabText(i)
        assert text == "", f"sidebar tab {i} text={text!r} under {style}"


def test_sidebar_tab_tooltip_set(window, style):
    """Sidebar tabs must have tooltips (their names are in tooltips)."""
    for i in range(window.sidebar.tab_widget.count()):
        tip = window.sidebar.tab_widget.tabToolTip(i)
        assert tip, f"sidebar tab {i} missing tooltip under {style}"


def test_breadcrumb_segments_pack_left(window, style):
    """Breadcrumb segment buttons must pack to the left, not spread out."""
    bar = window.breadcrumb
    # Force a multi-segment path so we can check ordering.
    window.go_to(Path.home())
    QApplication.processEvents()
    # Find the x positions of segment buttons.
    xs = []
    for child in bar._button_area.findChildren(QApplication.instance().topLevelWidgets()[0].__class__):
        pass
    # Simpler: check layout margins/alignment and that there is no stretch
    # spacer between segments by looking at button x positions increasing.
    btns = bar._button_area.findChildren(__import__("PyQt6.QtWidgets", fromlist=["QPushButton"]).QPushButton)
    if len(btns) >= 2:
        xs = [btn.geometry().x() for btn in btns]
        assert xs == sorted(xs), f"segments not packed left under {style}: {xs}"


def test_tab_bar_not_expanding(window, style):
    """Tab bar must not stretch tabs across the window."""
    assert window.tabbar.expanding() is False, f"tab bar expanding under {style}"


def test_status_bar_height_under_22(window, style):
    """Status bar real height must be <= 22 px under every style."""
    h = _status_bar_height(window)
    assert h <= 22, f"status bar {h} px > 22 px under {style}"


def test_sidebar_row_height_24(window, style):
    """Sidebar rows must be compact (<= 24px) under every style."""
    if window.sidebar.quick_list.count() > 0:
        first = window.sidebar.quick_list.item(0)
        if first is not None:
            rect = window.sidebar.quick_list.visualItemRect(first)
            assert rect.height() <= 24, f"sidebar row {rect.height()} px > 24px under {style}"


def test_top_row_under_32(window, style):
    """Top row (toolbar) must be <= 32 px under every style."""
    h = _top_row_height(window)
    assert h <= 32, f"top row {h} px > 32 px under {style}"


def test_no_separate_selection_row(window, style):
    """There must be no separate selection_bar widget."""
    assert not hasattr(window, "selection_bar") or window.selection_bar is None


def test_status_bar_shows_selection(window, style):
    """When something is selected, the status bar shows the selection summary."""
    # Select something: go to a folder with entries.
    root = Path(tempfile.mkdtemp()) / "tree"
    root.mkdir()
    (root / "a.txt").write_text("x")
    window.go_to(root)
    QApplication.processEvents()
    view = window.workspace.details_view
    model = view.model()
    idx = model.index(str(root))
    _pump_until(lambda: model.rowCount(idx) >= 1)
    first = model.index(0, 0, idx)
    view.selectionModel().select(
        first,
        view.selectionModel().SelectionFlag.ClearAndSelect,
    )
    QApplication.processEvents()
    text = window.status_items.text()
    assert "selected" in text.lower() or "item" in text.lower(), (
        f"status bar missing selection info under {style}: {text!r}"
    )
    import shutil
    shutil.rmtree(root.parent, ignore_errors=True)


# ── Chrome budget / visible rows (every installed style) ─────────────────


def test_chrome_and_rows_1360x768(window, style):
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
    chrome_h = _top_row_height(window)
    if window.tabbar.isVisible():
        chrome_h += window.tabbar.height()
    chrome_h += _status_bar_height(window)
    import shutil
    shutil.rmtree(root.parent, ignore_errors=True)
    assert window.tabbar.isVisible() is False
    assert chrome_h <= 140, f"chrome {chrome_h} px > 140 px under {style}"
    assert visible_rows >= 24, f"only {visible_rows} rows visible at 1360x768 under {style}"


def test_visible_rows_980x650(window, style):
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
    assert visible_rows >= 16, f"only {visible_rows} rows visible at 980x650 under {style}"


def test_context_toolbar_is_gone(window, style):
    assert not hasattr(window, "context_toolbar")
    assert not hasattr(window, "context_actions")
    assert not hasattr(window, "context_title_label")


def test_persist_label_is_gone(window, style):
    assert not hasattr(window, "status_view_persistence")


def test_tab_bar_hidden_for_one_tab(window, style):
    assert window.tabbar.isVisible() is False


def test_preview_defaults_hidden(window, style):
    assert window.preview.isVisible() is False
    assert window.preview_action.isChecked() is False


def test_sidebar_is_resizable_not_fixed(window, style):
    assert window.sidebar.maximumWidth() > window.sidebar.minimumWidth()
    assert window.sidebar.maximumWidth() == 320
    assert window.sidebar.minimumWidth() == 48
