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
        breadcrumb path bar, the search field, and (right side) icon-only
        selection actions visible only when something is selected.
        The Properties / Quick Access / Preview / Sidebar toggles live in the
        menus (View menu) and context menu, not in this bar (Phase 14.2/14.3).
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
        self.search_edit.addAction(
            app_icon("edit-find", "system-search"),
            QLineEdit.ActionPosition.LeadingPosition,
        )
        self.search_edit.setPlaceholderText(self.tr("Search…"))
        self.search_edit.setMinimumWidth(160)
        toolbar.addWidget(self.search_edit)

        toolbar.addSeparator()

        # Selection actions (right side): icon-only, visible only when there
        # is a selection.  Kept in the toolbar rather than a separate row so
        # they cost no vertical space when hidden (Phase 14.2).
        self._build_selection_actions(toolbar)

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

    # ─── Selection actions on the top row ──────────────────────

    def _build_selection_actions(self, toolbar):
        """Add icon-only selection action buttons to the right side of the
        top row.  Visible only when something is selected."""
        self.sel_copy_action = QAction(app_icon("edit-copy", "edit-copy"), self.tr("Copy"), self)
        self.sel_copy_action.triggered.connect(self.copy_selected)
        self.sel_copy_action.setToolTip(self.tr("Copy (Ctrl+C)"))
        self.sel_copy_action.setVisible(False)
        toolbar.addAction(self.sel_copy_action)
        self._register_command_action(self.sel_copy_action, category=self.tr("Toolbar"))

        self.sel_cut_action = QAction(app_icon("edit-cut", "edit-cut"), self.tr("Cut"), self)
        self.sel_cut_action.triggered.connect(self.cut_selected)
        self.sel_cut_action.setToolTip(self.tr("Cut (Ctrl+X)"))
        self.sel_cut_action.setVisible(False)
        toolbar.addAction(self.sel_cut_action)
        self._register_command_action(self.sel_cut_action, category=self.tr("Toolbar"))

        self.sel_trash_action = QAction(app_icon("user-trash", "user-trash"), self.tr("Trash"), self)
        self.sel_trash_action.triggered.connect(self.trash_selected)
        self.sel_trash_action.setToolTip(self.tr("Move to Trash (Delete)"))
        self.sel_trash_action.setVisible(False)
        toolbar.addAction(self.sel_trash_action)
        self._register_command_action(self.sel_trash_action, category=self.tr("Toolbar"))

        self.sel_delete_action = QAction(app_icon("edit-delete", "edit-delete"), self.tr("Delete"), self)
        self.sel_delete_action.triggered.connect(self.delete_selected)
        self.sel_delete_action.setToolTip(self.tr("Delete permanently (Shift+Delete)"))
        self.sel_delete_action.setVisible(False)
        toolbar.addAction(self.sel_delete_action)
        self._register_command_action(self.sel_delete_action, category=self.tr("Toolbar"))

        self.sel_clear_action = QAction(app_icon("dialog-cancel", "dialog-cancel"), self.tr("Clear"), self)
        self.sel_clear_action.triggered.connect(self.deselect_all)
        self.sel_clear_action.setToolTip(self.tr("Clear selection"))
        self.sel_clear_action.setVisible(False)
        toolbar.addAction(self.sel_clear_action)
        self._register_command_action(self.sel_clear_action, category=self.tr("Toolbar"))

    def update_selection_actions(self):
        """Show/hide selection action buttons based on current selection."""
        selected = self.workspace.selected_paths()
        visible = len(selected) > 0
        for action in (
            self.sel_copy_action,
            self.sel_cut_action,
            self.sel_trash_action,
            self.sel_delete_action,
            self.sel_clear_action,
        ):
            action.setVisible(visible)
