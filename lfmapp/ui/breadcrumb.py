"""Breadcrumb path bar (Phase 14.2).

A single, editable breadcrumb control that replaces the old separate path row.
It renders the current path as clickable segment buttons (clicking a segment
navigates to that level) and offers an editable text mode activated by
clicking the empty area, pressing :kbd:`Ctrl+L`, or pressing :kbd:`F6`; 
:kbd:`Enter` navigates.

Two styles are supported via :attr:`config.address_bar_style`:

* **breadcrumbs** (default): clickable segments with an optional pencil button
  to enter edit mode.
* **text_field**: a permanent editable line edit showing the full path at all
  times;  :kbd:`Enter` navigates, :kbd:`Esc` restores the current path.

The control stays in one row (~32 px) together with the navigation buttons
and the search field, so the top chrome is a single slim bar instead of a
toolbar plus a separate path row.
"""

from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QFont
from PyQt6.QtWidgets import (
    QCompleter,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSizePolicy,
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
        self._style = "breadcrumbs"  # "breadcrumbs" or "text_field"

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self._button_area = QWidget()
        self._button_area.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred
        )
        self._button_layout = QHBoxLayout(self._button_area)
        self._button_layout.setContentsMargins(0, 0, 0, 0)
        self._button_layout.setSpacing(2)
        # stretch=0 so segments pack to the LEFT; no huge gaps.
        layout.addWidget(self._button_area, 0)

        # Pencil button: enters edit mode in breadcrumbs style.
        # It lives directly in the main layout (NOT in _button_layout) so that
        # _rebuild_buttons() never destroys it.
        self._pencil_button = QToolButton(self)
        self._pencil_button.setIcon(app_icon("document-edit", "edit"))
        self._pencil_button.setToolTip(self.tr("Edit path (Ctrl+L / F6)"))
        self._pencil_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._pencil_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self._pencil_button.clicked.connect(self.enter_edit_mode)
        self._pencil_button.hide()
        layout.addWidget(self._pencil_button, 0)

        # Edit mode: a line edit that replaces the buttons while active.
        self._edit = QLineEdit(self)
        self._edit.setPlaceholderText(self.tr("Search…"))
        self._edit.setClearButtonEnabled(True)
        self._edit.returnPressed.connect(self._commit_edit)
        self._edit.editingFinished.connect(self._commit_edit)
        self._edit.hide()
        layout.addWidget(self._edit, 1)

        # Completer for the edit field (filesystem directories).
        self._completer = QCompleter(self)
        self._completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self._edit.setCompleter(self._completer)

        self._set_accessible_names()
        self.set_path(Path.home())

    def _set_accessible_names(self) -> None:
        self.setAccessibleName(self.tr("Current folder path"))
        self._edit.setAccessibleName(self.tr("Current folder path"))

    # ── public API ──────────────────────────────────────────────

    def set_style(self, style: str) -> None:
        """Switch between "breadcrumbs" and "text_field" modes."""
        self._style = style
        if style == "text_field":
            self._button_area.hide()
            self._pencil_button.hide()
            self._edit.setText(str(self._current_path))
            self._edit.show()
        else:
            self._edit.hide()
            self._button_area.show()
            self._pencil_button.show()
        self.updateGeometry()

    def set_path(self, path: Path) -> None:
        """Display *path* as breadcrumb segments (or as text in text-field
        mode)."""
        path = Path(path).expanduser()
        if not path.exists():
            return
        self._current_path = path
        self._segments = self._build_segments(path)
        if self._style == "text_field":
            self._edit.setText(str(path))
        else:
            self._rebuild_buttons()
            self._edit.setText(str(path))
            self._pencil_button.show()

    def current_path(self) -> Path:
        return self._current_path

    def enter_edit_mode(self) -> None:
        """Switch to the editable text mode (Ctrl+L / F6 / pencil button)."""
        self._button_area.hide()
        self._pencil_button.hide()
        self._edit.setText(str(self._current_path))
        self._edit.show()
        self._edit.setFocus()
        self._edit.selectAll()

    def leave_edit_mode(self) -> None:
        self._edit.hide()
        if self._style == "breadcrumbs":
            self._button_area.show()
            self._pencil_button.show()
        self._button_area.setFocus()

    # ── internal ────────────────────────────────────────────────
    def _resolve_path(self, text: str) -> Path | None:
        """Resolve a user-typed path to an absolute Path, or None if invalid.

        Handles ``~``, environment variables, relative paths and ``file://``
        URLs.  Returns None if the path does not exist or is not a directory.
        """
        text = text.strip()
        if not text:
            return None
        # file:// URL support
        if text.startswith("file://"):
            text = text[7:]
        # Expand environment variables and ~
        text = os.path.expandvars(text)
        text = os.path.expanduser(text)
        target = Path(text)
        if not target.is_absolute():
            target = Path.cwd() / target
        try:
            target = target.resolve()
        except (OSError, ValueError):
            return None
        if not target.exists() or not target.is_dir():
            return None
        return target

    def _build_segments(self, path: Path) -> list[tuple[str, Path]]:
        """Build breadcrumb segments from path.

        For paths under the user's home directory, the home directory itself
        is represented as a special "home" segment (icon-only, navigable).
        Paths outside home start from the filesystem root ``/``.
        """
        segments: list[tuple[str, Path]] = []
        home = Path.home()

        # Determine if path is under home
        try:
            path.resolve().relative_to(home)
            is_under_home = True
        except ValueError:
            is_under_home = False

        if is_under_home:
            # Home-based path: first segment is the home icon
            segments.append(("home", home))
            acc = home
            for part in path.relative_to(home).parts:
                acc = acc / part
                segments.append((part, acc))
        else:
            # Absolute path: start from root
            root = Path("/")
            segments.append(("root", root))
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

        sep = self.tr("\u203a")
        n = len(self._segments)
        for i, (label, p) in enumerate(self._segments):
            is_last = i == n - 1

            # Home segment: use a home icon instead of text
            if label == "home":
                btn = QToolButton(self._button_area)
                btn.setIcon(app_icon("go-home", "user-home"))
                btn.setToolTip(str(p))
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                btn.setAutoRaise(True)
                btn.setSizePolicy(
                    QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred
                )
                if is_last:
                    btn.setEnabled(False)
                btn.clicked.connect(lambda _=False, p=p: self.path_activated.emit(p))
                self._button_layout.addWidget(btn)
            else:
                # Regular segment: text label (QToolButton like the working example)
                display = label
                if not is_last and len(label) > 12:
                    display = label[:6] + "\u2026" + label[-4:]
                btn = QToolButton(self._button_area)
                btn.setText(display)
                btn.setToolTip(str(p))
                btn.setCursor(Qt.CursorShape.PointingHandCursor)
                btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
                btn.setAutoRaise(True)
                btn.setSizePolicy(
                    QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred
                )
                if is_last:
                    # Current location: bold, normal text color (NOT disabled).
                    font = btn.font()
                    font.setBold(True)
                    btn.setFont(font)
                else:
                    btn.clicked.connect(lambda _=False, p=p: self.path_activated.emit(p))
                self._button_layout.addWidget(btn)

            if i < n - 1:
                dot = QLabel(sep, self._button_area)
                dot.setAlignment(Qt.AlignmentFlag.AlignVCenter)
                dot.setSizePolicy(
                    QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred
                )
                self._button_layout.addWidget(dot)

        # Push any extra space to the right so segments stay left-aligned.
        self._button_layout.addStretch()

    def _commit_edit(self) -> None:
        text = self._edit.text().strip()
        if not text:
            self.leave_edit_mode()
            return
        target = self._resolve_path(text)
        if target is not None:
            self.path_activated.emit(target)
        else:
            # Invalid path: keep the old path and show a non-modal message.
            from PyQt6.QtWidgets import QToolTip

            QToolTip.showText(
                self._edit.mapToGlobal(self._edit.rect().bottomRight()),
                self.tr("Invalid path: ") + text,
                self._edit,
            )
        self.leave_edit_mode()

    def focusInEvent(self, event):  # noqa: N802
        # Clicking the empty area of the breadcrumb activates edit mode.
        super().focusInEvent(event)
        if self._style == "breadcrumbs" and not self._edit.isVisible():
            self.enter_edit_mode()