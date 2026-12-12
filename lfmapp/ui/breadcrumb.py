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
and the search field.  Folder names are **never** shortened in the middle.
When the path is too long to fit, whole segments are dropped from the left
and Dolphin's drop-down button (``KUrlNavigatorDropDownButton``, a small
triangle) marks the summarized part; it opens a menu with the levels that no
longer fit.  Folder names are never shortened in the middle.  The home icon
stays flush with the left edge, the segments pack to its right (Dolphin's
``KUrlNavigator`` layout — no gap in the middle of the path) and the
leftover width sits next to the pencil, so the search field never
disappears.
"""

from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtCore import QEvent, QPointF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QFont, QPalette, QPainter, QPolygonF
from PyQt6.QtWidgets import (
    QCompleter,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMenu,
    QSizePolicy,
    QToolButton,
    QWidget,
)

from lfmapp.ui.icons import app_icon


class DropDownButton(QToolButton):
    """Collapse indicator of the address bar (Dolphin / KIO style).

    Port of ``KUrlNavigatorDropDownButton`` (KIO ``kurlnavigatortogglebutton``
    sibling: ``kurlnavigatordropdownbutton.cpp``): a compact button that paints
    a downward triangle and opens a menu with the path levels that were dropped
    from the left.  It replaces the plain ``…`` label: the hidden part of the
    path is *interactive* here, exactly as in Dolphin.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAutoRaise(True)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        # Same accessible label as Dolphin's drop-down button.
        self.setAccessibleName(self.tr("Go to Location on Path"))
        self.setToolTip(self.tr("Intermediate folders collapsed"))
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred)

    def sizeHint(self) -> QSize:  # noqa: N802
        base = super().sizeHint()
        # KIO draws the triangle in a box as wide as half its height.
        return QSize(max(base.height() // 2, 12), base.height())

    def paintEvent(self, event) -> None:  # noqa: N802
        """Draw the glyph, highlighted while hovered or pressed."""
        self._paint_glyph(self.isDown() or self.underMouse())

    def _paint_glyph(self, highlighted: bool) -> None:
        """Draw a centered downward triangle (KIO's drop-down glyph).

        Split out of :meth:`paintEvent` so tests can exercise both states
        (the hover branch would otherwise need a real pointer).
        """
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect()
        if highlighted:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(self.palette().color(QPalette.ColorRole.Highlight))
            painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 3, 3)
            fg = self.palette().color(QPalette.ColorRole.HighlightedText)
        else:
            fg = self.palette().color(QPalette.ColorRole.WindowText)
        if not self.isEnabled():
            fg = self.palette().color(
                QPalette.ColorGroup.Disabled, QPalette.ColorRole.WindowText
            )
        half = rect.height() * 0.2
        cy = rect.center().y()
        triangle = QPolygonF(
            [
                QPointF(0, cy - half),
                QPointF(rect.width(), cy - half),
                QPointF(rect.width() / 2.0, cy + half),
            ]
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fg)
        painter.drawPolygon(triangle)
        painter.end()

    def enterEvent(self, event) -> None:  # noqa: N802
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event) -> None:  # noqa: N802
        super().leaveEvent(event)
        self.update()


class BreadcrumbPathBar(QWidget):
    """Clickable breadcrumb segments with an editable text mode."""

    # Emitted when the user requests navigation to *path* (a segment click or
    # submitting the edit field).
    path_activated = pyqtSignal(Path)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("breadcrumbPathBar")
        # Clicking the empty area of the bar enters edit mode (focusInEvent).
        self.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self._current_path = Path.home()
        self._segments: list[tuple[str, Path]] = []  # (label, absolute path)
        # Levels dropped from the left by _calculate_display_segments(); they
        # are offered by the drop-down button (Dolphin shows them the same way).
        self._hidden: list[tuple[str, Path]] = []
        self._style = "breadcrumbs"  # "breadcrumbs" or "text_field"
        self._rebuild_guard = False  # prevent resizeEvent loops

        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(4)
        # Only vertical centring: the horizontal stretch comes from the
        # segment area below (it fills up to its dynamic maximumWidth), so the
        # pencil is pinned to the right edge, flush against the search field.
        layout.setAlignment(Qt.AlignmentFlag.AlignVCenter)

        # Segment area: fills every pixel the bar owns except the pencil.
        # Buttons pack to the LEFT with no internal stretch — the layout of
        # KUrlNavigator (kurlnavigator.cpp): the path fills the bar from the
        # left edge as far as the next hidden level allows, and the leftover
        # width sits next to the pencil (which is the Expanding widget there).
        self._button_area = QWidget()
        self._button_area.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred
        )
        # Maximum width is set dynamically in resizeEvent so the search field
        # always keeps its fixed width (220 px) and never disappears.
        self._button_area.setMaximumWidth(500)
        self._button_layout = QHBoxLayout(self._button_area)
        self._button_layout.setContentsMargins(0, 0, 0, 0)
        self._button_layout.setSpacing(2)
        # The bar's free space lives inside this area, so clicks on it must
        # reach the bar (click-to-edit) — see eventFilter().
        self._button_area.installEventFilter(self)
        layout.addWidget(self._button_area, 1)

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
            self._update_available_width()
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
            # Refresh the budget first: the widget may have been resized while
            # another path was displayed.
            self._update_available_width()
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
            self._update_available_width()
        self._button_area.setFocus()

    def resizeEvent(self, event):  # noqa: N802
        """Recalculate the breadcrumb layout when the window is resized."""
        super().resizeEvent(event)
        self._update_available_width()

    def _update_available_width(self) -> None:
        """Let the segments use every pixel up to the pencil button.

        The pencil stays flush against the search field (which lives outside
        this widget), so the address bar gets ``own width − pencil − margins``
        and the search field never disappears.
        """
        if self._rebuild_guard or self._style != "breadcrumbs":
            return
        self._rebuild_guard = True
        try:
            margins = self.layout().contentsMargins()
            spacing = self.layout().spacing()
            pencil = (
                self._pencil_button.sizeHint().width()
                if self._pencil_button.isVisible()
                else 0
            )
            # This widget already excludes the navigation buttons and the
            # search field (they live outside it), so every pixel it owns can
            # be used for segments except the pencil + inner margins.
            available = self.width()
            if available <= 0:
                parent = self.parent()
                available = parent.width() if parent is not None else 500
            max_breadcrumb = max(
                200,
                available
                - margins.left()
                - margins.right()
                - pencil
                - spacing * 2,
            )
            if self._button_area.maximumWidth() != max_breadcrumb:
                self._button_area.setMaximumWidth(max_breadcrumb)
                self._rebuild_buttons()
        finally:
            self._rebuild_guard = False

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
            # Absolute path: start from root.  The anchor is labelled "/" (as
            # in Dolphin), not the word "root".
            root = Path("/")
            segments.append(("/", root))
            parts = [p for p in path.relative_to("/").parts] if path != root else []
            acc = root
            for part in parts:
                acc = acc / part
                segments.append((part, acc))
        return segments

    def _calculate_display_segments(self) -> list[tuple[str, Path | None, bool]]:
        """Decide which segments to show based on the available width.

        Returns a list of ``(label, path_or_None, is_collapsed)`` tuples.
        ``is_collapsed=True`` marks the drop-down button that stands for the
        levels dropped from the left (Dolphin's
        ``KUrlNavigatorDropDownButton``) — never a plain ``…`` label.

        Folder names are never shortened: the only marker is that drop-down
        button.

        Strategy (KIO ``KUrlNavigatorPrivate::updateButtonVisibility`` — drop
        whole segments from the LEFT, fill from the RIGHT):

        1. If every segment fits with its full name, show them all.
        2. Otherwise anchor the first segment (home/root icon) so it never
           disappears, then add as many trailing segments as fit, walking
           right to left.  The drop-down sits between the anchor and the tail
           when anything was dropped.
        3. If the anchor does not fit next to the tail, show the drop-down
           plus the right-most segments only.
        4. Last resort: the final segment alone.

        The dropped levels are stored in :attr:`_hidden` for the menu of the
        drop-down button.
        """
        self._hidden = []
        if not self._segments:
            return []
        if len(self._segments) == 1:
            label, p = self._segments[0]
            return [(label, p, False)]

        fm = self.fontMetrics()
        sep_width = fm.horizontalAdvance(self.tr("›")) + 6
        # QToolButton (TextOnly, autoRaise) adds ~18-19 px of horizontal
        # padding under every installed style; use 20 to be safe.
        btn_pad = 20
        # The drop-down button is a small triangle, narrower than the old
        # "…" label, so slightly more of the path fits.
        dd_width = DropDownButton().sizeHint().width() + 4

        max_width = self._button_area.maximumWidth()
        if not max_width or max_width <= 0:
            max_width = 500

        labels = [label for label, _ in self._segments]
        widths = [fm.horizontalAdvance(lbl) + btn_pad for lbl in labels]
        last_idx = len(self._segments) - 1

        # 1. Everything fits with full names — nothing to summarize.
        total = sum(widths) + sep_width * (len(widths) - 1)
        if total <= max_width:
            return [(label, p, False) for label, p in self._segments]

        def tail_from_right(budget: float) -> list[int]:
            """Right-most contiguous segment indices that fit in *budget*."""
            picked: list[int] = []
            used = 0.0
            for idx in range(last_idx, -1, -1):
                need = used + (sep_width if picked else 0) + widths[idx]
                if need > budget:
                    break
                picked.insert(0, idx)
                used = need
            return picked

        hidden_idx: list[int] = []

        def remember_hidden(indices) -> None:
            """Record the levels dropped from the left (never the last one)."""
            for idx in indices:
                if idx != last_idx and idx not in hidden_idx:
                    hidden_idx.append(idx)
                    self._hidden.append(self._segments[idx])

        # 2. Anchor the first segment (home / root) and fill from the right.
        first_idx = 0
        anchored = widths[first_idx] + sep_width + dd_width + sep_width
        tail = [i for i in tail_from_right(max_width - anchored) if i > first_idx]
        if tail:
            result: list[tuple[str, Path | None, bool]] = [
                (self._segments[first_idx][0], self._segments[first_idx][1], False)
            ]
            if tail[0] != first_idx + 1:
                result.append(("_collapse_", None, True))
            remember_hidden(range(first_idx + 1, tail[0]))
            result.extend(
                (self._segments[i][0], self._segments[i][1], False) for i in tail
            )
            return result

        # 3. The anchor does not fit next to the tail: drop-down only.
        tail = tail_from_right(max_width - dd_width - sep_width)
        if tail:
            remember_hidden(range(tail[0]))
            result = [("_collapse_", None, True)]
            result.extend(
                (self._segments[i][0], self._segments[i][1], False) for i in tail
            )
            return result

        # 4. Nothing else fits: show the final segment alone.
        label, p = self._segments[-1]
        return [(label, p, False)]

    def _build_hidden_menu(self):
        """Menu listing the path levels dropped from the left.

        Dolphin's drop-down button offers exactly the same list: every level
        that no longer fits on the bar stays one click away.
        """
        menu = QMenu(self)
        for label, path in self._hidden:
            action = menu.addAction(label)
            action.triggered.connect(
                lambda _=False, p=path: self.path_activated.emit(p)
            )
        return menu

    def _rebuild_buttons(self) -> None:
        # Clear existing buttons.  Hide them immediately too: deleteLater()
        # defers destruction to the next event-loop turn, and a widget that is
        # still visible would overlap the freshly created segments until then.
        while self._button_layout.count():
            item = self._button_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.deleteLater()

        sep = self.tr("›")
        display_segments = self._calculate_display_segments()
        n = len(display_segments)

        def add_separator() -> None:
            label = QLabel(sep, self._button_area)
            label.setAlignment(Qt.AlignmentFlag.AlignVCenter)
            label.setSizePolicy(
                QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Preferred
            )
            # Separators are decoration: let the click fall through to the
            # free space behind them (click-to-edit).
            label.setAttribute(
                Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
            )
            self._button_layout.addWidget(label)

        for i, (label, p, is_collapsed) in enumerate(display_segments):
            if is_collapsed:
                drop = DropDownButton(self._button_area)
                drop.setMenu(self._build_hidden_menu())
                self._button_layout.addWidget(drop)
                if i < n - 1:
                    add_separator()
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
                # so it does not stretch horizontally).  Full name, never
                # shortened in the middle.
                btn = QToolButton(self._button_area)
                btn.setText(label)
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
                    btn.clicked.connect(
                        lambda _=False, p=p: self.path_activated.emit(p)
                    )
                self._button_layout.addWidget(btn)

            if i < n - 1:
                add_separator()

        # KUrlNavigator itself has no stretch in its button row: the Expanding
        # pencil (KUrlNavigator::m_toggleEditableMode) is what absorbs the
        # leftover width, so the path buttons stay packed to the left.  Our
        # layout has the same shape -- the button area is the cell that ends at
        # the pencil -- but Qt needs one *expansive* item in the chain: with a
        # chain of only Fixed items, qGeomCalc()'s "last resort" distributes
        # the leftover EQUALLY around every item, which spreads the segments
        # apart (the bug this spacer fixes).  Placing the stretch at the END
        # reproduces the Dolphin look exactly: the path starts right after the
        # home/root anchor (no gap in the middle of the path) and the leftover
        # sits immediately before the pencil.
        self._button_layout.addStretch(1)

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

    def eventFilter(self, obj, event):  # noqa: N802
        """Clicking the free space of the segment area enters edit mode.

        The leftover width of the bar lives inside ``_button_area`` (after
        the last visible segment, next to the pencil), so a plain click there
        must do what Dolphin's grey-area click does: open the editable path.
        """
        if (
            obj is self._button_area
            and event.type() == QEvent.Type.MouseButtonPress
            and self._style == "breadcrumbs"
            and not self._edit.isVisible()
        ):
            self.enter_edit_mode()
            return True
        return super().eventFilter(obj, event)

    def focusInEvent(self, event):  # noqa: N802
        # Clicking the empty area of the breadcrumb activates edit mode.
        super().focusInEvent(event)
        if self._style == "breadcrumbs" and not self._edit.isVisible():
            self.enter_edit_mode()
