"""Breadcrumb path bar (Phase 14.2).

A single, editable breadcrumb control that replaces the old separate path row.
It renders the current path as clickable segment buttons (clicking a segment
navigates to that level) and offers an editable text mode activated by
clicking the empty area or pressing :kbd:`Ctrl+L`; :kbd:`Enter` navigates.

The control stays in one row (~32 px) together with the navigation buttons
and the search field, so the top chrome is a single slim bar instead of a
toolbar plus a separate path row.
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QToolButton,
    QWidget,
)

from lfmapp.ui.icons import app_icon


class BreadcrumbPathBar(QWidget):
    """Clickable breadcrumb segments with an editable text mode."""

    # Emitted when the user requests navigation to *path* (a segment click or
    # submitting the edit field).
    path_activated = pyqtSignal(Path)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("breadcrumbPathBar")
        self._current_path = Path.home()
        self._segments: list[tuple[str, Path]] = []  # (label, absolute path)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self._button_area = QWidget()
        self._button_layout = QHBoxLayout(self._button_area)
        self._button_layout.setContentsMargins(0, 0, 0, 0)
        self._button_layout.setSpacing(2)
        # stretch=0 so segments pack to the LEFT; no huge gaps.
        layout.addWidget(self._button_area, 0)

        # Edit mode: a line edit that replaces the buttons while active.
        self._edit = QLineEdit(self)
        self._edit.setPlaceholderText(self.tr("Type a folder path..."))
        self._edit.setClearButtonEnabled(True)
        self._edit.returnPressed.connect(self._commit_edit)
        self._edit.editingFinished.connect(self._commit_edit)
        self._edit.hide()
        layout.addWidget(self._edit, 1)

        self._home_button = None
        self._set_accessible_names()
        self.set_path(Path.home())

    def _set_accessible_names(self) -> None:
        self.setAccessibleName(self.tr("Current folder path"))
        self._edit.setAccessibleName(self.tr("Current folder path"))

    # ── public API ──────────────────────────────────────────────

    def set_path(self, path: Path) -> None:
        """Display *path* as breadcrumb segments."""
        path = Path(path).expanduser()
        if not path.exists():
            return
        self._current_path = path
        self._segments = self._build_segments(path)
        self._rebuild_buttons()
        self._edit.setText(str(path))

    def current_path(self) -> Path:
        return self._current_path

    def enter_edit_mode(self) -> None:
        """Switch to the editable text mode (Ctrl+L or click on empty area)."""
        self._button_area.hide()
        self._edit.setText(str(self._current_path))
        self._edit.show()
        self._edit.setFocus()
        self._edit.selectAll()

    def leave_edit_mode(self) -> None:
        self._edit.hide()
        self._button_area.show()
        self._button_area.setFocus()

    # ── internal ────────────────────────────────────────────────

    def _build_segments(self, path: Path) -> list[tuple[str, Path]]:
        segments: list[tuple[str, Path]] = []
        # Root segment.
        root = Path("/")
        segments.append((root.name or "/", root))
        parts = [p for p in path.relative_to("/").parts] if path != root else []
        acc = root
        for part in parts:
            acc = acc / part
            segments.append((part, acc))
        return segments

    def _rebuild_buttons(self) -> None:
        # Clear existing buttons.
        while self._button_layout.count():
            item = self._button_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        sep = self.tr("›")
        n = len(self._segments)
        for i, (label, p) in enumerate(self._segments):
            is_last = i == n - 1
            # Ellipsize long middle segment labels so the path bar stays compact.
            display = label
            if not is_last and len(label) > 12:
                display = label[:6] + "\u2026" + label[-4:]
            btn = QPushButton(display, self._button_area)
            btn.setFlat(True)
            btn.setToolTip(str(p))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if is_last:
                btn.setEnabled(False)  # current location is not navigable
                font = btn.font()
                font.setBold(True)
                btn.setFont(font)
            btn.clicked.connect(lambda _=False, p=p: self.path_activated.emit(p))
            self._button_layout.addWidget(btn)
            if i < n - 1:
                dot = QPushButton(sep, self._button_area)
                dot.setFlat(True)
                dot.setEnabled(False)
                self._button_layout.addWidget(dot)

    def _commit_edit(self) -> None:
        text = self._edit.text().strip()
        if not text:
            self.leave_edit_mode()
            return
        target = Path(text).expanduser()
        if target.exists() and target.is_dir():
            self.path_activated.emit(target)
        self.leave_edit_mode()

    def focusInEvent(self, event):  # noqa: N802
        # Clicking the empty area of the breadcrumb activates edit mode.
        super().focusInEvent(event)
        if not self._edit.isVisible():
            self.enter_edit_mode()
