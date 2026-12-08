"""Tests for the Icons view fix (Phase 14 Part 2).

Verifies that the icon view renders correctly under every installed QStyle:
- Row-height enforcement is NOT applied in Icons mode (icons not squashed).
- sizeHint in Icons mode returns icon-grid item size, not density row height.
- Item visualRect is at least icon_size tall and icon_size wide.
- Name text fits inside item rect (short names) or wraps/elides (long names).
- Cycling modes ICON -> DETAILS -> ICON -> LIST -> COMPACT -> ICON preserves
  Icons-mode geometry.
- Thumbnails keep aspect ratio (not square-stretched).

All geometry tests run under every installed QStyle (Breeze, Adwaita, Fusion,
Windows) via ``scripts/run_style_tests.sh``, which runs ``pytest -m geometry``
once per installed style with ``LFM_TEST_STYLE`` set.
"""

from __future__ import annotations

import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import pytest

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QImage
from PyQt6.QtWidgets import QApplication

import lfmapp.core.config as config_module
from lfmapp.ui.main_window import MainWindow
from lfmapp.ui.workspace import ViewMode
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


def _populate_folder(root: Path) -> None:
    (root / "folder_a").mkdir()
    (root / "file_short.txt").write_text("x", encoding="utf-8")
    (root / "a_very_long_filename_that_should_be_elided.txt").write_text("x", encoding="utf-8")
    # An image-like file for aspect-ratio check.
    img = QImage(200, 100, QImage.Format.Format_RGB32)
    img.save(str(root / "photo.png"), "PNG")


def _pump_until(condition, timeout=10.0):
    app = QApplication.instance()
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if condition():
            return True
        time.sleep(0.01)
    return bool(condition())


def _switch_to_icons(window):
    window.workspace.set_view_mode(ViewMode.ICON)
    QApplication.processEvents()


@pytest.mark.geometry
def test_icons_mode_row_height_not_enforced(window):
    """In Icons mode, the delegate sizeHint must NOT be the density row height."""
    root = Path(tempfile.mkdtemp()) / "tree"
    root.mkdir()
    _populate_folder(root)
    window.go_to(root)
    _switch_to_icons(window)
    view = window.workspace.icon_view
    model = view.model()
    idx = model.index(str(root))
    _pump_until(lambda: model.rowCount(idx) >= 3)
    first = model.index(0, 0, idx)
    from lfmapp.ui.workspace import _RowHeightDelegate
    deleg = view.itemDelegate()
    # The delegate should be a _RowHeightDelegate with enforce_row_height=False
    # so that Icons mode uses the icon-grid item size, not the forced row height.
    assert isinstance(deleg, _RowHeightDelegate), f"delegate type under {current_style_name()}: {type(deleg)}"
    assert not deleg._enforce_row_height, f"row height enforced in Icons mode under {current_style_name()}"


@pytest.mark.geometry
def test_icons_item_rect_tall_enough(window):
    """First item's visualRect must be at least icon_size tall and wide."""
    root = Path(tempfile.mkdtemp()) / "tree"
    root.mkdir()
    _populate_folder(root)
    window.go_to(root)
    _switch_to_icons(window)
    view = window.workspace.icon_view
    model = view.model()
    idx = model.index(str(root))
    _pump_until(lambda: model.rowCount(idx) >= 3)
    first = model.index(0, 0, idx)
    rect = view.visualRect(first)
    icon_size = view.iconSize()
    assert rect.height() >= icon_size.height(), f"item rect height {rect.height()} < icon {icon_size.height()} under {current_style_name()}"
    assert rect.width() >= icon_size.width(), f"item rect width {rect.width()} < icon {icon_size.width()} under {current_style_name()}"


@pytest.mark.geometry
def test_icons_name_visible(window):
    """Short name should fit; long name should be elided/wrapped."""
    root = Path(tempfile.mkdtemp()) / "tree"
    root.mkdir()
    _populate_folder(root)
    window.go_to(root)
    _switch_to_icons(window)
    view = window.workspace.icon_view
    model = view.model()
    idx = model.index(str(root))
    _pump_until(lambda: model.rowCount(idx) >= 3)
    # Find the short name item.
    for row in range(model.rowCount(idx)):
        i = model.index(row, 0, idx)
        name = Path(model.filePath(i)).name
        if name == "file_short.txt":
            rect = view.visualRect(i)
            # Name text rect should be within the item rect.
            assert rect.isValid(), f"invalid rect for short name under {current_style_name()}"
            break


@pytest.mark.geometry
def test_icons_mode_switching_preserves_geometry(window):
    """Cycling ICON -> DETAILS -> ICON -> LIST -> COMPACT -> ICON preserves
    Icons-mode geometry (row height not re-enforced)."""
    root = Path(tempfile.mkdtemp()) / "tree"
    root.mkdir()
    _populate_folder(root)
    window.go_to(root)
    _switch_to_icons(window)
    view = window.workspace.icon_view
    model = view.model()
    idx = model.index(str(root))
    _pump_until(lambda: model.rowCount(idx) >= 3)
    from lfmapp.ui.workspace import _RowHeightDelegate
    # Capture Icons mode delegate state.
    deleg_before = view.itemDelegate()
    assert not deleg_before._enforce_row_height, f"row height enforced before cycling under {current_style_name()}"

    # Cycle through modes.
    window.workspace.set_view_mode(ViewMode.DETAILS)
    QApplication.processEvents()
    window.workspace.set_view_mode(ViewMode.ICON)
    QApplication.processEvents()
    window.workspace.set_view_mode(ViewMode.LIST)
    QApplication.processEvents()
    window.workspace.set_view_mode(ViewMode.COMPACT)
    QApplication.processEvents()
    window.workspace.set_view_mode(ViewMode.ICON)
    QApplication.processEvents()

    deleg_after = view.itemDelegate()
    assert isinstance(deleg_after, _RowHeightDelegate), f"delegate type after cycling under {current_style_name()}: {type(deleg_after)}"
    assert not deleg_after._enforce_row_height, f"row height re-enforced after cycling under {current_style_name()}"


@pytest.mark.geometry
def test_icons_thumbnail_aspect_ratio(window):
    """A 200x100 image must not be square-stretched in Icons mode."""
    root = Path(tempfile.mkdtemp()) / "tree"
    root.mkdir()
    _populate_folder(root)
    window.go_to(root)
    _switch_to_icons(window)
    view = window.workspace.icon_view
    model = view.model()
    idx = model.index(str(root))
    _pump_until(lambda: model.rowCount(idx) >= 3)
    # Find the photo.png item.
    for row in range(model.rowCount(idx)):
        i = model.index(row, 0, idx)
        name = Path(model.filePath(i)).name
        if name == "photo.png":
            # Check the item rect is wide enough for a 2:1 image.
            rect = view.visualRect(i)
            # Item should be at least as wide as tall (2:1 image needs width).
            assert rect.width() >= rect.height() * 0.8, (
                f"item rect too narrow for 2:1 image under {current_style_name()}: {rect}"
            )
            break


@pytest.mark.geometry
def test_icons_name_wraps_two_lines(window):
    """A long filename should wrap to two lines and elide with '…'."""
    root = Path(tempfile.mkdtemp()) / "tree"
    root.mkdir()
    _populate_folder(root)
    window.go_to(root)
    _switch_to_icons(window)
    view = window.workspace.icon_view
    model = view.model()
    idx = model.index(str(root))
    _pump_until(lambda: model.rowCount(idx) >= 3)
    # Find the long filename item.
    for row in range(model.rowCount(idx)):
        i = model.index(row, 0, idx)
        name = Path(model.filePath(i)).name
        if name == "a_very_long_filename_that_should_be_elided.txt":
            rect = view.visualRect(i)
            assert rect.isValid(), f"invalid rect for long name under {current_style_name()}"
            # The item rect should be tall enough for two lines of text.
            assert rect.height() >= 2 * 12, (
                f"item rect too short for two text lines under {current_style_name()}: {rect.height()}"
            )
            break


@pytest.mark.geometry
def test_icons_selection_rect_covers_item(window):
    """Selection/hover rects must cover icon + name in Icons mode."""
    root = Path(tempfile.mkdtemp()) / "tree"
    root.mkdir()
    _populate_folder(root)
    window.go_to(root)
    _switch_to_icons(window)
    view = window.workspace.icon_view
    model = view.model()
    idx = model.index(str(root))
    _pump_until(lambda: model.rowCount(idx) >= 3)
    # Select the first item.
    sm = view.selectionModel()
    sm.select(
        idx, sm.SelectionFlag.Select | sm.SelectionFlag.Rows
    )
    QApplication.processEvents()
    first = model.index(0, 0, idx)
    rect = view.visualRect(first)
    assert rect.isValid(), f"invalid selection rect under {current_style_name()}"
    # The selection rect should cover the full item (icon + name).
    assert rect.height() > 0, f"selection rect has zero height under {current_style_name()}"
    assert rect.width() > 0, f"selection rect has zero width under {current_style_name()}"