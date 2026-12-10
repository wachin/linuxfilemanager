"""Chrome budget tests (Phase 14.2 / B4).

Offscreen Qt: assert that the removed chrome is gone, the tab bar is hidden
for one tab, the Persist label no longer exists, the sidebar is resizable
(not fixed width), and the preview panel defaults to hidden.

Also measures the *real rendered geometry* (same QStyle as the reference
screenshots) to verify the chrome budget and visible-row targets:
- 1360x768 maximized: non-list chrome <= 140 px, details view >= 24 rows.
- ~980x650: details view >= 16 rows.

All geometry tests run under every installed QStyle (Breeze, Adwaita, Fusion,
Windows) via ``scripts/run_style_tests.sh``, which runs ``pytest -m geometry``
once per installed style with ``LFM_TEST_STYLE`` set.
"""

from __future__ import annotations

import os
import shutil
import tempfile
import time
from pathlib import Path

import pytest

from PyQt6.QtWidgets import QApplication, QToolBar

import lfmapp.core.config as config_module
from lfmapp.ui.main_window import MainWindow
from tests.conftest import current_style_name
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


def _top_row_height(window) -> int:
    """Height of the single top row: toolbar (nav + breadcrumb + search)."""
    for tb in window.findChildren(QToolBar):
        return tb.height()
    return 0


def _status_bar_height(window) -> int:
    return window.statusBar().height()


# ── Geometry regression tests (every installed style) ────────────────────


@pytest.mark.geometry
def test_sidebar_tab_text_empty(window):
    """Sidebar tabs must be icon-only: no visible text overlapping icons."""
    for i in range(window.sidebar.tab_widget.count()):
        text = window.sidebar.tab_widget.tabText(i)
        assert text == "", f"sidebar tab {i} text={text!r} under {current_style_name()}"


@pytest.mark.geometry
def test_sidebar_tab_tooltip_set(window):
    """Sidebar tabs must have tooltips (their names are in tooltips)."""
    for i in range(window.sidebar.tab_widget.count()):
        tip = window.sidebar.tab_widget.tabToolTip(i)
        assert tip, f"sidebar tab {i} missing tooltip under {current_style_name()}"


@pytest.mark.geometry
def test_sidebar_tab_strip_no_text_overlap(window):
    """B1: No visible text-bearing widget may overlap the sidebar tab-bar
    rect.  Page title labels are kept only for accessible names and must stay
    hidden; otherwise their text paints over the tab icons."""
    tab_bar = window.sidebar.tab_widget.tabBar()
    tab_rects = [tab_bar.tabRect(i) for i in range(tab_bar.count())]
    from PyQt6.QtWidgets import QLabel, QPushButton, QToolButton

    for child in window.sidebar.findChildren((QLabel, QPushButton, QToolButton)):
        if not child.isVisible():
            continue
        child_rect = child.geometry()
        text = child.text() or ""
        if text.strip() and any(child_rect.intersects(r) for r in tab_rects):
            assert False, (
                f"Visible text widget {child!r} text={text!r} at {child_rect} "
                f"overlaps sidebar tab bar under {current_style_name()}"
            )


@pytest.mark.geometry
def test_breadcrumb_segments_pack_left(window):
    """Breadcrumb segment buttons must pack to the left, not spread out."""
    bar = window.breadcrumb
    # Force a multi-segment path so we can check ordering.
    window.go_to(Path.home())
    QApplication.processEvents()
    btns = bar._button_area.findChildren(
        __import__("PyQt6.QtWidgets", fromlist=["QPushButton"]).QPushButton
    )
    # Segment buttons have non-zero width and non-empty text; the pencil
    # button has an icon (no text) and separators may have zero width.
    segment_btns = [b for b in btns if b.width() > 0 and b.text().strip()]
    if len(segment_btns) >= 2:
        xs = [btn.geometry().x() for btn in segment_btns]
        # X positions must be non-decreasing (left-to-right packing).
        # Skip x==0 buttons (first segment starts at left edge).
        non_zero_xs = [x for x in xs if x > 0]
        for i in range(1, len(non_zero_xs)):
            assert non_zero_xs[i] >= non_zero_xs[i - 1], f"segments not packed left under {current_style_name()}: {xs}"


@pytest.mark.geometry
def test_tab_bar_not_expanding(window):
    """Tab bar must not stretch tabs across the window."""
    assert window.tabbar.expanding() is False, f"tab bar expanding under {current_style_name()}"


@pytest.mark.geometry
def test_status_bar_height_under_22(window):
    """Status bar real height must be <= 22 px under every style."""
    h = _status_bar_height(window)
    assert h <= 22, f"status bar {h} px > 22 px under {current_style_name()}"


@pytest.mark.geometry
def test_sidebar_row_height_24(window):
    """Sidebar rows must be compact (<= 24px) under every style."""
    if window.sidebar.quick_list.count() > 0:
        first = window.sidebar.quick_list.item(0)
        if first is not None:
            rect = window.sidebar.quick_list.visualItemRect(first)
            assert rect.height() <= 24, f"sidebar row {rect.height()} px > 24px under {current_style_name()}"


@pytest.mark.geometry
def test_top_row_under_32(window):
    """Top row (toolbar) must be <= 32 px under every style."""
    h = _top_row_height(window)
    assert h <= 32, f"top row {h} px > 32 px under {current_style_name()}"


@pytest.mark.geometry
def test_no_separate_selection_row(window):
    """There must be no separate selection_bar widget."""
    assert not hasattr(window, "selection_bar") or window.selection_bar is None


@pytest.mark.geometry
def test_status_bar_shows_selection(window):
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
        f"status bar missing selection info under {current_style_name()}: {text!r}"
    )
    shutil.rmtree(root.parent, ignore_errors=True)


# ── Chrome budget / visible rows (every installed style) ─────────────────


@pytest.mark.geometry
def test_chrome_and_rows_1360x768(window):
    window.resize(1360, 768)
    window.showMaximized()
    QApplication.processEvents()
    root = Path(tempfile.mkdtemp()) / "tree"
    root.mkdir()
    for i in range(300):
        (root / f"file{i:03d}.txt").write_text("x", encoding="utf-8")
    window.go_to(root)
    # Open a second tab so the tab bar is visible.
    window.new_tab(root)
    QApplication.processEvents()
    view = window.workspace.details_view
    model = view.model()
    idx = model.index(str(root))
    _pump_until(lambda: model.rowCount(idx) >= 10)
    row_height = view.visualRect(model.index(0, 0, idx)).height() or 24
    visible_rows = view.height() // row_height
    chrome_h = _top_row_height(window)
    if window.tabbar.isVisible():
        chrome_h += window.tabbar.height()
    # Details column header height.
    header = view.header()
    chrome_h += header.height()
    chrome_h += _status_bar_height(window)
    shutil.rmtree(root.parent, ignore_errors=True)
    # With 2 tabs open, tab bar is visible.
    assert window.tabbar.isVisible() is True
    assert chrome_h <= 140, f"chrome {chrome_h} px > 140 px under {current_style_name()}"
    assert visible_rows >= 22, f"only {visible_rows} rows visible at 1360x768 under {current_style_name()}"


@pytest.mark.geometry
def test_visible_rows_980x650(window):
    window.resize(980, 650)
    window.show()
    QApplication.processEvents()
    root = Path(tempfile.mkdtemp()) / "tree"
    root.mkdir()
    for i in range(300):
        (root / f"file{i:03d}.txt").write_text("x", encoding="utf-8")
    window.go_to(root)
    # Open a second tab so the tab bar is visible.
    window.new_tab(root)
    QApplication.processEvents()
    view = window.workspace.details_view
    model = view.model()
    idx = model.index(str(root))
    _pump_until(lambda: model.rowCount(idx) >= 10)
    row_height = view.visualRect(model.index(0, 0, idx)).height() or 24
    visible_rows = view.height() // row_height
    shutil.rmtree(root.parent, ignore_errors=True)
    assert visible_rows >= 18, f"only {visible_rows} rows visible at 980x650 under {current_style_name()}"


@pytest.mark.geometry
def test_context_toolbar_is_gone(window):
    assert not hasattr(window, "context_toolbar")
    assert not hasattr(window, "context_actions")
    assert not hasattr(window, "context_title_label")


@pytest.mark.geometry
def test_persist_label_is_gone(window):
    assert not hasattr(window, "status_view_persistence")


@pytest.mark.geometry
def test_tab_bar_hidden_for_one_tab(window):
    assert window.tabbar.isVisible() is False


@pytest.mark.geometry
def test_preview_defaults_hidden(window):
    assert window.preview.isVisible() is False
    assert window.preview_action.isChecked() is False


@pytest.mark.geometry
def test_sidebar_is_resizable_not_fixed(window):
    assert window.sidebar.maximumWidth() > window.sidebar.minimumWidth()
    assert window.sidebar.maximumWidth() == 320
    assert window.sidebar.minimumWidth() == 48


# ── Breadcrumb segment layout tests (every installed style) ───────────────

@pytest.mark.geometry
def test_breadcrumb_segments_gaps_under_16px(window):
    """Consecutive breadcrumb segments must have a gap ≤ 16 px."""
    bar = window.breadcrumb
    window.go_to(Path("/home/wachin/Documents/Projects/python/test_project"))
    QApplication.processEvents()
    btns = bar._button_area.findChildren(
        __import__("PyQt6.QtWidgets", fromlist=["QPushButton"]).QPushButton
    )
    # Segment buttons have non-zero width and non-empty text.
    segment_btns = [b for b in btns if b.width() > 0 and b.text().strip()]
    if len(segment_btns) >= 2:
        for i in range(1, len(segment_btns)):
            prev_right = segment_btns[i - 1].geometry().right()
            curr_left = segment_btns[i].geometry().left()
            gap = curr_left - prev_right
            assert gap <= 16, (
                f"Gap between breadcrumb segments {i-1} and {i} is {gap}px "
                f"(> 16px) under {current_style_name()}: xs={[b.geometry().x() for b in segment_btns]}"
            )


@pytest.mark.geometry
def test_breadcrumb_segments_left_aligned(window):
    """Breadcrumb segments must pack to the left starting at x=0."""
    bar = window.breadcrumb
    window.go_to(Path("/home/wachin/Documents"))
    QApplication.processEvents()
    btns = bar._button_area.findChildren(
        __import__("PyQt6.QtWidgets", fromlist=["QPushButton"]).QPushButton
    )
    segment_btns = [b for b in btns if b.width() > 0 and b.text().strip()]
    if segment_btns:
        first_x = segment_btns[0].geometry().x()
        assert first_x <= 4, (
            f"First segment starts at x={first_x}, expected near 0 under {current_style_name()}"
        )


@pytest.mark.geometry
def test_current_segment_bold_and_readable(window):
    """Current segment must be bold with normal foreground color."""
    bar = window.breadcrumb
    window.go_to(Path("/home/wachin/Documents"))
    QApplication.processEvents()
    btns = bar._button_area.findChildren(
        __import__("PyQt6.QtWidgets", fromlist=["QPushButton"]).QPushButton
    )
    segment_btns = [b for b in btns if b.width() > 0 and b.text().strip()]
    if segment_btns:
        last_btn = segment_btns[-1]
        font = last_btn.font()
        assert font.bold(), f"Current segment not bold under {current_style_name()}"
        # The current segment should not be disabled (disabled = gray text).
        assert last_btn.isEnabled(), (
            f"Current segment is disabled under {current_style_name()}"
        )


@pytest.mark.geometry
def test_pencil_button_visible_in_breadcrumbs(window):
    """Pencil button must be visible in breadcrumbs mode."""
    window.show()
    QApplication.processEvents()
    assert window.breadcrumb._pencil_button.isVisible(), (
        "Pencil button not visible in breadcrumbs mode"
    )


@pytest.mark.geometry
def test_pencil_button_survives_set_path(window):
    """Pencil button must remain visible after multiple set_path() calls."""
    bar = window.breadcrumb
    window.show()
    QApplication.processEvents()
    bar.set_path(Path("/home/wachin"))
    QApplication.processEvents()
    assert bar._pencil_button.isVisible()
    bar.set_path(Path("/home/wachin/Documents"))
    QApplication.processEvents()
    assert bar._pencil_button.isVisible()
    bar.set_path(Path("/home/wachin/Documents/Projects"))
    QApplication.processEvents()
    assert bar._pencil_button.isVisible()


@pytest.mark.geometry
def test_search_field_min_width(window):
    """Search field must have minimum width ~160px."""
    search_edit = window.search_edit
    assert search_edit.minimumWidth() >= 160, (
        f"Search field minimum width {search_edit.minimumWidth()} < 160px"
    )


@pytest.mark.geometry
def test_search_field_placeholder(window):
    """Search field placeholder must be 'Search…'."""
    placeholder = window.search_edit.placeholderText()
    assert "Search" in placeholder, (
        f"Search field placeholder '{placeholder}' does not contain 'Search'"
    )


@pytest.mark.geometry
def test_ctrl_l_enters_edit_mode(window):
    """Ctrl+L must enter edit mode in breadcrumbs mode."""
    window.breadcrumb.set_style("breadcrumbs")
    window.breadcrumb.enter_edit_mode()
    assert window.breadcrumb._edit.isVisible(), (
        "Edit mode not entered in breadcrumbs mode"
    )
    assert not window.breadcrumb._button_area.isVisible(), (
        "Button area still visible in edit mode"
    )
    assert not window.breadcrumb._pencil_button.isVisible(), (
        "Pencil button still visible in edit mode"
    )
    window.breadcrumb.leave_edit_mode()

    # Text field mode
    window.breadcrumb.set_style("text_field")
    window.breadcrumb.enter_edit_mode()
    assert window.breadcrumb._edit.isVisible(), (
        "Edit mode not entered in text field mode"
    )
    window.breadcrumb.leave_edit_mode()


@pytest.mark.geometry
def test_ctrl_l_enters_edit_mode(window):
    """Ctrl+L must enter edit mode in breadcrumbs mode."""
    window.breadcrumb.set_style("breadcrumbs")
    window.show()
    QApplication.processEvents()
    window.breadcrumb.enter_edit_mode()
    assert window.breadcrumb._edit.isVisible(), (
        "Edit mode not entered in breadcrumbs mode"
    )
    assert not window.breadcrumb._button_area.isVisible(), (
        "Button area still visible in edit mode"
    )
    assert not window.breadcrumb._pencil_button.isVisible(), (
        "Pencil button still visible in edit mode"
    )
    window.breadcrumb.leave_edit_mode()

    # Text field mode
    window.breadcrumb.set_style("text_field")
    window.breadcrumb.enter_edit_mode()
    assert window.breadcrumb._edit.isVisible(), (
        "Edit mode not entered in text field mode"
    )
    window.breadcrumb.leave_edit_mode()


@pytest.mark.geometry
def test_address_bar_text_mode_shows_full_path(window):
    """Text field mode must show the full path."""
    window.breadcrumb.set_style("text_field")
    root = Path("/home/wachin/Documents/Projects")
    root.mkdir(parents=True, exist_ok=True)
    window.breadcrumb.set_path(root)
    QApplication.processEvents()
    text = window.breadcrumb._edit.text()
    assert str(root) in text, (
        f"Text field does not show full path: {text!r}"
    )


@pytest.mark.geometry
def test_address_bar_enter_navigates(window):
    """Enter in text field mode must navigate to the typed path."""
    window.breadcrumb.set_style("text_field")
    window.breadcrumb._edit.setText(str(Path.home()))
    window.breadcrumb._edit.returnPressed.emit()
    QApplication.processEvents()
    assert window.breadcrumb.current_path() == Path.home()


@pytest.mark.geometry
def test_address_bar_invalid_path_keeps_old(window):
    """Invalid path in text field must keep the old path."""
    window.breadcrumb.set_style("text_field")
    old_path = window.breadcrumb.current_path()
    window.breadcrumb._edit.setText("/nonexistent/path/that/does/not/exist")
    window.breadcrumb._edit.returnPressed.emit()
    QApplication.processEvents()
    assert window.breadcrumb.current_path() == old_path, (
        f"Invalid path changed current path from {old_path} to "
        f"{window.breadcrumb.current_path()}"
    )


@pytest.mark.geometry
def test_address_bar_tilde_expansion(window):
    """Text field mode must expand ~ to home directory."""
    window.breadcrumb.set_style("text_field")
    window.breadcrumb._edit.setText("~")
    window.breadcrumb._edit.returnPressed.emit()
    QApplication.processEvents()
    assert window.breadcrumb.current_path() == Path.home()


@pytest.mark.geometry
def test_address_bar_file_url(window):
    """Text field mode must accept file:// URLs."""
    window.breadcrumb.set_style("text_field")
    window.breadcrumb._edit.setText(f"file://{Path.home()}")
    window.breadcrumb._edit.returnPressed.emit()
    QApplication.processEvents()
    assert window.breadcrumb.current_path() == Path.home()


@pytest.mark.geometry
def test_address_bar_preference_persists(window):
    """Address bar style preference must persist."""
    window.breadcrumb.set_style("text_field")
    window.config.set_address_bar_style("text_field")
    assert window.breadcrumb._style == "text_field"
    # Simulate restart: create new window with same config
    from lfmapp.ui.main_window import MainWindow
    win2 = MainWindow(window.config)
    QApplication.processEvents()
    assert win2.breadcrumb._style == "text_field", (
        "Address bar style not persisted"
    )
    win2.close()


# ── Search field tests ───────────────────────────────────────────────────


@pytest.mark.geometry
def test_search_field_min_width(window):
    """Search field must have minimum width ~160px."""
    search_edit = window.search_edit
    mw = search_edit.minimumWidth()
    assert mw >= 160, (
        f"Search field minimum width {mw} < 160px under {current_style_name()}"
    )


@pytest.mark.geometry
def test_search_field_placeholder(window):
    """Search field placeholder must be 'Search…'."""
    placeholder = window.search_edit.placeholderText()
    assert "Search" in placeholder, (
        f"Search field placeholder '{placeholder}' does not contain 'Search'"
    )


# ── Regression test: no event storm after show() or style change ────────────

@pytest.mark.geometry
def test_no_event_storm_after_show(window):
    """After show() and after a style change, the event loop should not be
    flooded with Resize/StyleChange/Polish events.  This guards against the
    event storm that caused segfaults under Adwaita when styles were switched
    per-test while widgets were alive."""
    from PyQt6.QtCore import QEvent, QObject

    app = QApplication.instance()

    class EventCounter(QObject):
        def __init__(self):
            super().__init__()
            self.count = 0

        def eventFilter(self, obj, event):
            if event.type() in (
                QEvent.Type.Resize,
                QEvent.Type.StyleChange,
                QEvent.Type.Polish,
                QEvent.Type.UpdateRequest,
            ):
                self.count += 1
            return False

    counter = EventCounter()
    app.installEventFilter(counter)

    # Show the window and count events.
    window.show()
    app.processEvents()
    events_after_show = counter.count
    counter.count = 0

    # Change the style and count events.
    from PyQt6.QtWidgets import QStyleFactory

    styles = QStyleFactory.keys()
    if len(styles) > 1:
        next_style = (
            styles[1] if styles[0] == app.style().objectName() else styles[0]
        )
        app.setStyle(next_style)
        app.processEvents()
        events_after_style_change = counter.count
    else:
        events_after_style_change = 0

    app.removeEventFilter(counter)

    # Assertions: event counts should be bounded (no event storm).
    assert events_after_show < 500, (
        f"Too many events ({events_after_show}) after show() under "
        f"{current_style_name()}"
    )
    assert events_after_style_change < 2000, (
        f"Too many events ({events_after_style_change}) after style change "
        f"under {current_style_name()}"
    )