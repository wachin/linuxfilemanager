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
and the search field.  When the path is too long to fit, intermediate
segments are collapsed from the **left** with a leading ``…`` (like Dolphin
and Windows Explorer), keeping the home icon and the final segment visible
so the search field never disappears.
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
        self._rebuild_guard = False  # prevent resizeEvent loops

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(4)
        layout.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)

        self._button_area = QWidget()
        self._button_area.setSizePolicy(
            QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred
        )
        # Maximum width is set dynamically in resizeEvent so the search field
        # always keeps its fixed width (220 px) and never disappears.
        self._button_area.setMaximumWidth(500)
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

    def resizeEvent(self, event):  # noqa: N802
        """Recalculate breadcrumb layout when the window is resized so the
        search field always keeps its fixed width and never disappears."""
        super().resizeEvent(event)
        if self._rebuild_guard or self._style != "breadcrumbs":
            return
        # Estimate how much horizontal room is available for the breadcrumb.
        # Leave room for navigation buttons (~200 px) + search field (220 px)
        # + separators (~40 px) + margins.
        parent = self.parent()
        available = parent.width() if parent is not None else self.width()
        max_breadcrumb = max(300, available - 460)
        if self._button_area.maximumWidth() != max_breadcrumb:
            self._button_area.setMaximumWidth(max_breadcrumb)
            self._rebuild_buttons()

    # ── internal ──────────────────────────────────────────────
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

    def _shorten_label(self, label: str, is_last: bool) -> str:
        """Return a shortened display label for *label*.

        The last segment is never shortened (user needs to see the full name).
        Intermediate segments longer than 12 chars are shortened to
        ``first6…last4``.
        """
        if is_last:
            return label
        if len(label) > 12:
            return label[:6] + "\u2026" + label[-4:]
        return label

    def _calculate_display_segments(self) -> list[tuple[str, Path | None, bool]]:
        """Decide which segments to show based on the available width.

        Returns a list of ``(label, path_or_None, is_collapsed)`` tuples.
        ``is_collapsed=True`` marks a ``…`` placeholder for collapsed
        intermediate folders.

        Strategy (Dolphin / Windows Explorer style — collapse from the LEFT,
        fill from the RIGHT):

        1. If 3 or fewer segments, show all.
        2. Try to show all segments with long intermediate names shortened.
        3. If still too wide, start from the LAST segment and add as many
           preceding segments as fit (moving left).  Put a leading ``…`` for
           the collapsed part.  The last segment is always shown in full.
        4. If even the last segment alone does not fit, show only it.
        """
        if len(self._segments) <= 3:
            return [(label, p, False) for label, p in self._segments]

        fm = self.fontMetrics()
        sep = self.tr("\u203a")
        sep_width = fm.horizontalAdvance(sep) + 4  # +4 for layout spacing

        max_width = self._button_area.maximumWidth()
        if not max_width or max_width <= 0:
            max_width = 500

        # Pre-compute widths for all segments (shortened for intermediate,
        # full for last).
        seg_infos: list[tuple[str, str, Path, int]] = []  # (display, label, path, width)
        for idx, (label, p) in enumerate(self._segments):
            is_last = idx == len(self._segments) - 1
            display = label if is_last else self._shorten_label(label, False)
            width = fm.horizontalAdvance(display)
            seg_infos.append((display, label, p, width))

        # Attempt 1: show all segments with long intermediate names shortened.
        total_width = sum(w for _, _, _, w in seg_infos)
        total_width += sep_width * (len(seg_infos) - 1)  # separators between
        if total_width <= max_width:
            return [(label, p, False) for _, label, p, _ in seg_infos]

        # Attempt 2: fill from the RIGHT.  Always keep the last segment.
        last_idx = len(seg_infos) - 1
        last_display, last_label, last_p, last_w = seg_infos[last_idx]

        # Build backwards: last, then second-to-last, etc.
        chosen: list[tuple[str, str, Path]] = [(last_display, last_label, last_p)]
        chosen_width = last_w

        for idx in range(last_idx - 1, -1, -1):
            display, label, p, w = seg_infos[idx]
            # Adding this segment means: this_segment + separator + existing
            needed = chosen_width + sep_width + w
            if needed <= max_width:
                chosen.insert(0, (display, label, p))
                chosen_width = needed
            else:
                break

        # If we chose more than just the last, add leading … for collapsed part.
        if len(chosen) > 1:
            collapsed_w = fm.horizontalAdvance("\u2026")
            if chosen_width + sep_width + collapsed_w <= max_width:
                chosen.insert(0, ("\u2026", None, True))
            # chosen tuples are (display, label, path); return (label, path, collapsed)
            return [(lbl, pth, lbl == "\u2026") for lbl, _, pth in chosen]

        # Only the last segment fits.
        return [("\u2026", None, True), (last_label, last_p, False)]

    def _rebuild_buttons(self) -> None:
        # Clear existing buttons.
        while self._button_layout.count():
            item = self._button_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        sep = self.tr("\u203a")
        display_segments = self._calculate_display_segments()
        n = len(display_segments)
        for i, (label, p, is_collapsed) in enumerate(display_segments):
            if is_collapsed:
                dot = QLabel("\u2026", self._button_area)
                dot.setAlignment(Qt.AlignmentFlag.AlignVCenter)
                dot.setToolTip(self.tr("Intermediate folders collapsed"))
                dot.setSizePolicy(
                    QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred
                )
                self._button_layout.addWidget(dot)
                if i < n - 1:
                    sep_dot = QLabel(sep, self._button_area)
                    sep_dot.setAlignment(Qt.AlignmentFlag.AlignVCenter)
                    sep_dot.setSizePolicy(
                        QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred
                    )
                    self._button_layout.addWidget(sep_dot)
                continue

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
                # Regular segment: text label (QToolButton, not QPushButton,
                # so it does not stretch horizontally).
                display = self._shorten_label(label, is_last)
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
