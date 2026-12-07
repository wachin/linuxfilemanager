"""Toolbar construction extracted from MainWindow (Fase 1.1).

Pure mixin: methods keep ``self`` = MainWindow, so moving them here changes
no behaviour; MainWindow inherits this mixin to keep one class per concern.
"""

from __future__ import annotations

from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QToolBar

from lfmapp.ui.icons import app_icon


class ToolbarMixin:
    # ─── Toolbar ───────────────────────────────────────────────

    def build_toolbar(self):
        toolbar = QToolBar(self.tr("Navigation"))
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        self.back_action = QAction(app_icon("go-previous", "arrow-left"), self.tr("Back"), self)
        self.back_action.triggered.connect(self.go_back)
        self.back_action.setEnabled(False)
        toolbar.addAction(self.back_action)
        self._register_command_action(self.back_action, category=self.tr("Toolbar"))

        self.forward_action = QAction(app_icon("go-next", "arrow-right"), self.tr("Forward"), self)
        self.forward_action.triggered.connect(self.go_forward)
        self.forward_action.setEnabled(False)
        toolbar.addAction(self.forward_action)
        self._register_command_action(self.forward_action, category=self.tr("Toolbar"))

        self.up_action = QAction(app_icon("go-up", "arrow-up"), self.tr("Up"), self)
        self.up_action.triggered.connect(self.go_up)
        toolbar.addAction(self.up_action)
        self._register_command_action(self.up_action, category=self.tr("Toolbar"))

        self.home_action = QAction(app_icon("go-home", "user-home"), self.tr("Home"), self)
        self.home_action.triggered.connect(self.go_home)
        toolbar.addAction(self.home_action)
        self._register_command_action(self.home_action, category=self.tr("Toolbar"))

        toolbar.addSeparator()

        self.properties_action = QAction(app_icon("document-properties", "settings"), self.tr("Properties"), self)
        self.properties_action.triggered.connect(self.show_context_properties)
        toolbar.addAction(self.properties_action)
        self._register_command_action(self.properties_action, category=self.tr("Toolbar"))

        self.quick_access_action = QAction(app_icon("emblem-favorite", "bookmark-new"), self.tr("Pin to Quick Access"), self)
        self.quick_access_action.triggered.connect(self.toggle_quick_access_pin)
        toolbar.addAction(self.quick_access_action)
        self._register_command_action(self.quick_access_action, category=self.tr("Toolbar"))

        toolbar.addSeparator()

        # View toggle actions
        self.preview_action = QAction(app_icon("view-preview", "dialog-information"), self.tr("Preview panel"), self)
        self.preview_action.setCheckable(True)
        self.preview_action.setChecked(self.config.preview_visible)
        self.preview_action.triggered.connect(self.toggle_preview)
        toolbar.addAction(self.preview_action)
        self._register_command_action(self.preview_action, category=self.tr("Toolbar"))

        self.sidebar_action = QAction(app_icon("view-sidebar"), self.tr("Sidebar"), self)
        self.sidebar_action.setCheckable(True)
        self.sidebar_action.setChecked(self.config.sidebar_visible)
        self.sidebar_action.triggered.connect(self.toggle_sidebar)
        toolbar.addAction(self.sidebar_action)
        self._register_command_action(self.sidebar_action, category=self.tr("Toolbar"))

        self.toolbar_buttons = {
            "back": self.back_action,
            "forward": self.forward_action,
            "up": self.up_action,
            "home": self.home_action,
        }
