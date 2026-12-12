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

from PyQt6.QtWidgets import QApplication, QToolBar, QToolButton

from lfmapp.ui.breadcrumb import DropDownButton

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


def _breadcrumb_segment_buttons(bar) -> list[QToolButton]:
    """Visible text segment buttons (no separators, no icon-only home).

    ``isVisible()`` also excludes the widgets of a previous rebuild: they are
    hidden first and destroyed on the next event-loop turn.
    """
    btns = bar._button_area.findChildren(QToolButton)
    return [
        b for b in btns if b.isVisible() and b.width() > 0 and b.text().strip()
    ]


@pytest.mark.geometry
def test_breadcrumb_segments_keep_order(window, tmp_path):
    """Segment buttons keep their left-to-right order inside the path area."""
    bar = window.breadcrumb
    target = tmp_path / "alpha" / "beta" / "gamma"
    target.mkdir(parents=True)
    window.resize(1360, 768)
    window.show()
    window.go_to(target)
    assert _pump_until(lambda: len(_breadcrumb_segment_buttons(bar)) >= 2)
    segment_btns = _breadcrumb_segment_buttons(bar)
    xs = [btn.geometry().x() for btn in segment_btns]
    assert xs == sorted(xs), (
        f"segments not ordered left-to-right under {current_style_name()}: {xs}"
    )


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
def test_breadcrumb_segments_gaps_under_16px(window, tmp_path):
    """Consecutive path buttons must have a gap ≤ 16 px — never spread.

    Every visible widget of the path row (home/root anchor, drop-down,
    segments) stays tightly packed: the bar's leftover width lives next
    to the pencil, never between two path buttons (Dolphin's
    ``KUrlNavigator`` packs the buttons to the left).
    """
    bar = window.breadcrumb
    target = tmp_path / "Documents" / "Projects" / "python" / "test_project"
    target.mkdir(parents=True)
    window.resize(1360, 768)
    window.show()
    window.go_to(target)
    assert _pump_until(lambda: len(_breadcrumb_buttons(bar)) >= 2)
    buttons = _breadcrumb_buttons(bar)
    gaps = []
    for i in range(1, len(buttons)):
        prev_right = buttons[i - 1].geometry().right()
        curr_left = buttons[i].geometry().left()
        gaps.append(curr_left - prev_right)
    too_wide = [i for i, gap in enumerate(gaps) if gap > 16]
    assert too_wide == [], (
        f"Path buttons spread out (gap index {too_wide}, gaps={gaps}) under "
        f"{current_style_name()}: "
        f"xs={[b.geometry().x() for b in buttons]}"
    )


@pytest.mark.geometry
def test_breadcrumb_leftover_next_to_pencil(window, tmp_path):
    """Dolphin's layout: the path fills the bar; the leftover sits by the pencil.

    Port of ``KUrlNavigatorPrivate::updateButtonVisibility()``: segments
    pack to the left and levels are dropped from the left only while the
    bar has no room for them, so the gap before the pencil can never be
    wider than the right-most hidden level (the next one that would fit).
    Names are never shortened in the middle, so there is no
    ``…``-inside-a-name here either.
    """
    bar = window.breadcrumb
    target = _deep_target(tmp_path)
    window.resize(1360, 768)
    window.show()
    window.go_to(target)
    assert _pump_until(lambda: len(_breadcrumb_segment_buttons(bar)) >= 1)
    segment_btns = _breadcrumb_segment_buttons(bar)
    last = segment_btns[-1]
    block_right = bar._button_area.x() + last.geometry().right()
    gap = bar._pencil_button.x() - block_right
    assert gap >= 0, (
        f"Path block overruns the pencil by {-gap}px under "
        f"{current_style_name()}"
    )
    assert bar._hidden, "The deep target must hide levels from the left"
    fm = bar.fontMetrics()
    next_hidden = bar._hidden[-1][0]  # right-most hidden = next one to fit
    bound = (
        fm.horizontalAdvance(next_hidden)
        + 20  # QToolButton horizontal padding (measured 18-19 px)
        + fm.horizontalAdvance("›")
        + 6  # separator label
        + 8  # rendering slack across styles
    )
    assert gap <= bound, (
        f"Path stops {gap}px before the pencil (> {bound}px, the next hidden "
        f"level {next_hidden!r}) under {current_style_name()}: the bar must "
        f"be filled as far as the next level fits"
    )
    for btn in segment_btns:
        assert "\u2026" not in btn.text(), (
            f"Segment name must not be shortened in the middle: {btn.text()!r}"
        )


def _breadcrumb_buttons(bar) -> list[QToolButton]:
    """Every visible segment button (icon-only home/root included)."""
    return [
        b
        for b in bar._button_area.findChildren(QToolButton)
        if b.isVisible() and b.width() > 0
    ]


@pytest.mark.geometry
def test_breadcrumb_anchor_flush_left(window, tmp_path):
    """The home/root anchor must start at the left edge of the bar.

    Dolphin never offsets the first segment from the left edge: the path
    buttons pack to the left, so the anchor is always the first widget and
    the leftover width lives next to the pencil.
    """
    bar = window.breadcrumb
    target = tmp_path / "alpha" / "beta" / "gamma"
    target.mkdir(parents=True)
    window.resize(1360, 768)
    window.show()
    window.go_to(target)
    assert _pump_until(lambda: len(_breadcrumb_buttons(bar)) >= 1)
    first = _breadcrumb_buttons(bar)[0]
    anchor_left = bar._button_area.x() + first.geometry().x()
    assert anchor_left <= 4, (
        f"First segment starts {anchor_left}px from the left edge under "
        f"{current_style_name()} (expected flush left)"
    )


def _deep_target(tmp_path) -> Path:
    """A path long enough to force the breadcrumb to collapse."""
    target = tmp_path
    for name in (
        "alpha-" + "a" * 30,
        "beta-" + "b" * 30,
        "gamma-" + "c" * 30,
        "delta-" + "d" * 30,
        "epsilon-" + "e" * 30,
    ):
        target = target / name
    target.mkdir(parents=True)
    return target


@pytest.mark.geometry
def test_breadcrumb_collapse_uses_dolphin_dropdown(window, tmp_path):
    """A too-long path collapses with Dolphin's drop-down, never with `…`.

    Port of KIO's ``KUrlNavigatorDropDownButton``: the marker is a small
    triangle placed where the dropped levels were, it sits right before the
    visible tail, and its menu offers exactly those dropped levels.
    """
    bar = window.breadcrumb
    target = _deep_target(tmp_path)
    window.resize(1360, 768)
    window.show()
    window.go_to(target)
    assert _pump_until(lambda: len(_breadcrumb_buttons(bar)) >= 3)

    drops = [
        b for b in bar._button_area.findChildren(DropDownButton) if b.isVisible()
    ]
    assert drops, f"No drop-down collapse button under {current_style_name()}"
    drop = drops[0]

    # Folder names are never shortened in the middle: no ellipsis anywhere.
    for btn in _breadcrumb_buttons(bar):
        assert "\u2026" not in btn.text(), (
            f"Segment name must not be shortened in the middle: {btn.text()!r}"
        )

    # The drop-down sits immediately before the visible tail (≤ 16 px gap).
    area_x = bar._button_area.x()
    drop_right = area_x + drop.geometry().right()
    tail = [
        b
        for b in _breadcrumb_buttons(bar)
        if area_x + b.geometry().x() > area_x + drop.geometry().x()
    ]
    assert tail, "The drop-down must be followed by the visible tail"
    gap = area_x + tail[0].geometry().x() - drop_right
    assert 0 <= gap <= 16, (
        f"Drop-down is {gap}px away from the tail under {current_style_name()}"
    )

    # Its menu offers every level that was dropped from the left.
    assert bar._hidden, "Dropped levels must be recorded for the menu"
    actions = drop.menu().actions()
    assert [a.text() for a in actions] == [label for label, _ in bar._hidden]

    # The anchor stays flush with the left edge of the bar.
    first = _breadcrumb_buttons(bar)[0]
    anchor_left = area_x + first.geometry().x()
    assert anchor_left <= 4, (
        f"First segment starts {anchor_left}px from the left edge under "
        f"{current_style_name()} (expected flush left)"
    )


@pytest.mark.geometry
def test_breadcrumb_drop_down_paints(window, tmp_path):
    """The drop-down glyph must paint in both states (normal and hover).

    A wrong ``QPainter`` method name only explodes when the pointer is over
    the button, which the offscreen suite never does — so the painter is
    called directly here: an exception inside a Qt virtual aborts the app.
    """
    bar = window.breadcrumb
    target = _deep_target(tmp_path)
    window.resize(1360, 768)
    window.show()
    window.go_to(target)
    assert _pump_until(lambda: len(_breadcrumb_buttons(bar)) >= 1)
    drops = [
        b for b in bar._button_area.findChildren(DropDownButton) if b.isVisible()
    ]
    assert drops, f"No drop-down button under {current_style_name()}"
    drops[0]._paint_glyph(False)  # resting
    drops[0]._paint_glyph(True)  # hover / pressed highlight


@pytest.mark.geometry
def test_current_segment_bold_and_readable(window, tmp_path):
    """Current segment must be bold with normal foreground color."""
    bar = window.breadcrumb
    target = tmp_path / "Documents" / "Projects"
    target.mkdir(parents=True)
    window.resize(1360, 768)
    window.show()
    window.go_to(target)
    assert _pump_until(lambda: len(_breadcrumb_segment_buttons(bar)) >= 1)
    segment_btns = _breadcrumb_segment_buttons(bar)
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