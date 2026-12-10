"""Central widget & status bar construction extracted from MainWindow (Fase 1.1).

Pure mixin: methods keep ``self`` = MainWindow, so moving them here changes
no behaviour; MainWindow inherits this mixin to keep one class per concern.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QSplitter,
    QStatusBar,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from lfmapp.ui.density import tokens_for
from lfmapp.ui.icons import app_icon


class CentralWidgetStatusBarMixin:
    # ─── Central Widget ────────────────────────────────────────

    def build_central_widget(self):
        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.splitter.addWidget(self.sidebar)
        self.splitter.addWidget(self.workspace)
        self.splitter.addWidget(self.preview)
        # Sidebar (0) and preview (2) must not be collapsible to 0 by dragging
        # the handle — that traps the user in an in-between size and forces a
        # restart to recover. Collapse/expand is only via F9 / View toggle.
        self.splitter.setCollapsible(0, False)
        self.splitter.setCollapsible(1, False)
        self.splitter.setCollapsible(2, False)
        self.splitter.setStretchFactor(0, 0)
        self.splitter.setStretchFactor(1, 1)
        self.splitter.setStretchFactor(2, 0)
        self.splitter.setSizes([170, 760, 220])

        # Clamp sidebar width so it can never disappear or get stuck:
        # ~48 px icon rail (minimum), default ~170 px, max ~320 px (ROADMAP 14.3).
        self.sidebar.setMinimumWidth(48)
        self.sidebar.setMaximumWidth(320)

        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.setContentsMargins(2, 2, 2, 2)
        central_layout.setSpacing(4)
        central_layout.addWidget(self.tabbar)
        central_layout.addWidget(self.splitter, 1)
        self.build_notification_area(central_layout)
        self.build_operation_center_panel(central_layout)
        self.setCentralWidget(central)

    # ─── Status Bar ────────────────────────────────────────────

    def build_statusbar(self):
        self.setStatusBar(QStatusBar(self))

        self.status_items = QLabel()
        self.status_selection = QLabel()
        self.status_space = QLabel()

        # Compact single-line status bar (<= 22 px): no padding, no pill.
        # Folder view persistence stays reachable from View > Remember folder
        # view and Preferences; its tooltip/help text lives there.
        for label in (self.status_items, self.status_selection, self.status_space):
            label.setContentsMargins(0, 0, 0, 0)
        statusbar = self.statusBar()
        statusbar.setStyleSheet("QStatusBar { border: none; padding: 0px; }")
        statusbar.setContentsMargins(2, 0, 2, 0)
        from lfmapp.ui.density import tokens_for
        statusbar.setFixedHeight(tokens_for("compact").status_bar_height)
        self.jobs_status_button = self.build_jobs_status_button()
        statusbar.addPermanentWidget(self.jobs_status_button)
        statusbar.addPermanentWidget(self.status_items, 1)
        statusbar.addPermanentWidget(self.status_selection, 1)
        statusbar.addPermanentWidget(self.status_space, 1)

    def update_statusbar(self):
        """Update status bar with current folder info.

        Single compact line: ``N items | M selected (size) | free space``.
        """
        current = self.workspace.current_path()
        if not current:
            return

        # Item count + selection + free space, combined in one label.
        try:
            count = sum(1 for _ in current.iterdir())
        except (PermissionError, FileNotFoundError, OSError):
            count = None

        parts = []
        if count is not None:
            parts.append(self.tr("{count} items").format(count=count))

        selected = self.workspace.selected_paths()
        if selected:
            from lfmapp.controllers import SelectionController

            summary = SelectionController.summarize(selected)
            total_size = summary.total_file_size()
            size_str = self._human_size(total_size) if total_size else ""
            parts.append(self.tr("{count} selected{size}").format(count=summary.count, size=(" (" + size_str + ")" if size_str else "")))

        try:
            usage = shutil.disk_usage(str(current))
            free_str = self._human_size(usage.free)
            parts.append(self.tr("{free} free").format(free=free_str))
        except OSError:
            pass

        text = " | ".join(parts)
        self.status_items.setText(" " + text if text else "")

        # Hide the other two labels now that their info is merged above.
        self.status_selection.setText("")
        self.status_space.setText("")

    @staticmethod
    def _human_size(size: int) -> str:
        """Convert bytes to human-readable format."""
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if size < 1024:
                if unit == "B":
                    return f"{size} {unit}"
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} PB"
