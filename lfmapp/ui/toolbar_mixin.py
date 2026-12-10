"""Toolbar construction extracted from MainWindow (Fase 1.1).

Pure mixin: methods keep ``self`` = MainWindow, so moving them here changes
no behaviour; MainWindow inherits this mixin to keep one class per concern.
"""

from __future__ import annotations

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QLineEdit, QToolBar, QToolButton

from lfmapp.ui.breadcrumb import BreadcrumbPathBar
from lfmapp.ui.icons import app_icon


class ToolbarMixin:
    # ─── Toolbar ───────────────────────────────────────────────

    def build_toolbar(self):
        """Single slim top row (~32 px): navigation buttons, the editable
        breadcrumb path bar, and the search field. Selection-related actions
        (Cut, Copy, Paste, Rename, Delete) now live on the sidebar operation
        toolbar instead (Phase 14.2).
        """
        toolbar = QToolBar(self.tr("Navigation"))
        toolbar.setMovable(False)
        toolbar.setIconSize(QSize(18, 18))
        toolbar.setContentsMargins(2, 0, 2, 0)
        toolbar.setStyleSheet("QToolBar { spacing: 4px; padding: 0px; }")
        toolbar.setFixedHeight(32)
        self.addToolBar(toolbar)

        self.back_action = QAction(app_icon("go-previous", "arrow-left"), self.tr("Back"), self)
        self.back_action.triggered.connect(self.go_back)
        self.back_action.setEnabled(False)
        self.back_action.setToolTip(self.tr("Back (Alt+Left)"))
        toolbar.addAction(self.back_action)
        self._register_command_action(self.back_action, category=self.tr("Toolbar"))

        self.forward_action = QAction(app_icon("go-next", "arrow-right"), self.tr("Forward"), self)
        self.forward_action.triggered.connect(self.go_forward)
        self.forward_action.setEnabled(False)
        self.forward_action.setToolTip(self.tr("Forward (Alt+Right)"))
        toolbar.addAction(self.forward_action)
        self._register_command_action(self.forward_action, category=self.tr("Toolbar"))

        self.up_action = QAction(app_icon("go-up", "arrow-up"), self.tr("Up"), self)
        self.up_action.triggered.connect(self.go_up)
        self.up_action.setToolTip(self.tr("Up (Alt+Up)"))
        toolbar.addAction(self.up_action)
        self._register_command_action(self.up_action, category=self.tr("Toolbar"))

        self.home_action = QAction(app_icon("go-home", "user-home"), self.tr("Home"), self)
        self.home_action.triggered.connect(self.go_home)
        self.home_action.setToolTip(self.tr("Home (Alt+Home)"))
        toolbar.addAction(self.home_action)
        self._register_command_action(self.home_action, category=self.tr("Toolbar"))

        toolbar.addSeparator()

        # Breadcrumb path bar: click a segment to navigate, Ctrl+L / click on
        # the empty area to edit as text, Enter navigates.
        toolbar.addWidget(self.breadcrumb)

        toolbar.addSeparator()

        # Search field with an inline icon; Enter searches.
        # Always visible with a fixed width slightly wider than the preview
        # panel's minimum width (160 px compact / 180 normal / 200 comfortable).
        self.search_edit.addAction(
            app_icon("edit-find", "system-search"),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        self.search_edit.setPlaceholderText(self.tr("Search…"))
        self.search_edit.setFixedWidth(220)
        toolbar.addWidget(self.search_edit)

        toolbar.addSeparator()

        self.toolbar_buttons = {
            "back": self.back_action,
            "forward": self.forward_action,
            "up": self.up_action,
            "home": self.home_action,
        }

        # These actions are kept (registered + available to menus/context
        # menu) but are no longer placed on this toolbar (Phase 14.3).
        self.properties_action = QAction(app_icon("document-properties", "settings"), self.tr("Properties"), self)
        self.properties_action.triggered.connect(self.show_context_properties)
        self._register_command_action(self.properties_action, category=self.tr("Toolbar"))

        self.quick_access_action = QAction(app_icon("emblem-favorite", "bookmark-new"), self.tr("Pin to Quick Access"), self)
        self.quick_access_action.triggered.connect(self.toggle_quick_access_pin)
        self._register_command_action(self.quick_access_action, category=self.tr("Toolbar"))

        self.preview_action = QAction(app_icon("view-preview", "dialog-information"), self.tr("Preview panel"), self)
        self.preview_action.setCheckable(True)
        self.preview_action.setChecked(self.config.preview_visible)
        self.preview_action.triggered.connect(self.toggle_preview)
        self._register_command_action(self.preview_action, category=self.tr("Toolbar"))

        self.sidebar_action = QAction(app_icon("view-sidebar"), self.tr("Sidebar"), self)
        self.sidebar_action.setCheckable(True)
        self.sidebar_action.setChecked(self.config.sidebar_visible)
        self.sidebar_action.triggered.connect(self.toggle_sidebar)
        self._register_command_action(self.sidebar_action, category=self.tr("Toolbar"))

