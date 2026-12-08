"""Chrome budget tests (Phase 14.2 / B4).

Offscreen Qt: assert that the removed chrome is gone, the tab bar is hidden
for one tab, the Persist label no longer exists, the sidebar is resizable
(not fixed width), and the preview panel defaults to hidden.
"""

from __future__ import annotations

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
