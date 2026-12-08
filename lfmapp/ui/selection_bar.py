"""Batch action bar shown while a selection or checkbox set is active (P2).

A slim horizontal strip that reports "N files · M folders · SIZE" and offers
the operations that act on that set: Copy, Cut, Trash, Delete, Rename,
Invert, Select By… and a Clear.  It appears only while the effective
selection is non-empty and hides itself otherwise, so it never takes space
when there is nothing to batch.

Phase 14.4 density:
- Single row, height <= 28 px (compact density row height + small margins).
- Buttons are icon-only by default (their label lives in the tooltip); icon +
  text is shown only when the bar is wide enough (>= 1280 px).
- No layout jump when it appears: it is hidden with zero height when there is
  no selection, and shown overlay-style above the list without resizing it.
"""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal, QSize, Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy

from lfmapp.ui.density import tokens_for
from lfmapp.ui.icons import app_icon

# Buttons switch from icon-only to icon+text once the bar is this wide.
TEXT_THRESHOLD = 1280


class SelectionBar(QFrame):
    """Non-modal batch action bar."""

    copy_requested = pyqtSignal()
    cut_requested = pyqtSignal()
    trash_requested = pyqtSignal()
    delete_requested = pyqtSignal()
    rename_requested = pyqtSignal()
    invert_requested = pyqtSignal()
    select_by_requested = pyqtSignal()
    clear_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("selectionBar")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        # Compact height: row height (24 px) + small margins => <= 28 px.
        self.setFixedHeight(tokens_for("compact").row_height + 4)
        self._show_text = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 2, 6, 2)
        layout.setSpacing(4)

        self.summary_label = QLabel("")
        self.summary_label.setAccessibleName(self.tr("Selection summary"))
        layout.addWidget(self.summary_label)
        layout.addStretch(1)

        self._buttons = []
        self._add_button("Select By…", self.select_by_requested, "edit-select-all", self.tr("Select by criteria…"))
        self._add_button("Invert", self.invert_requested, "object-flip-horizontal", self.tr("Invert selection"))
        self._add_button("Copy", self.copy_requested, "edit-copy", self.tr("Copy"))
        self._add_button("Cut", self.cut_requested, "edit-cut", self.tr("Cut"))
        self._add_button("Rename", self.rename_requested, "edit-rename", self.tr("Rename"))
        self._add_button("Trash", self.trash_requested, "user-trash", self.tr("Move to Trash"))
        self._add_button("Delete", self.delete_requested, "edit-delete", self.tr("Delete permanently"))
        self._add_button("Clear", self.clear_requested, "dialog-cancel", self.tr("Clear selection"))

        self.hide()

    # ── internals ───────────────────────────────────────────────

    def _add_button(self, text, signal, icon_name, tooltip) -> QPushButton:
        btn = QPushButton(self)
        btn.setFlat(True)
        btn.setToolTip(tooltip)
        btn.setIcon(app_icon(icon_name))
        btn.setIconSize(QSize(16, 16))
        btn.setText("")
        btn.clicked.connect(lambda _=False, s=signal: s.emit())
        self._buttons.append((btn, text))
        self.layout().addWidget(btn)
        return btn

    def _apply_text_mode(self, show_text: bool) -> None:
        if show_text == self._show_text:
            return
        self._show_text = show_text
        for btn, text in self._buttons:
            btn.setText(text if show_text else "")

    def resizeEvent(self, event):  # noqa: N802
        super().resizeEvent(event)
        self._apply_text_mode(self.width() >= TEXT_THRESHOLD)

    def showEvent(self, event):  # noqa: N802
        super().showEvent(event)
        self._apply_text_mode(self.width() >= TEXT_THRESHOLD)

    # ── public API ──────────────────────────────────────────────

    def update_for(self, file_count: int, folder_count: int, size_text: str) -> None:
        """Refresh the summary text and visibility from a selection summary."""
        total = file_count + folder_count
        if total == 0:
            self.hide()
            return
        parts = []
        if file_count:
            parts.append(self.tr("{n} file(s)").format(n=file_count))
        if folder_count:
            parts.append(self.tr("{n} folder(s)").format(n=folder_count))
        text = "  ·  ".join(parts)
        if size_text:
            text = f"{text}  ·  {size_text}"
        self.summary_label.setText(text)
        self.summary_label.setAccessibleName(text)
        self.setAccessibleName(self.tr("Batch actions: {text}").format(text=text))
        # Re-evaluate text mode now that the bar is visible.
        self._apply_text_mode(self.width() >= TEXT_THRESHOLD)
        self.show()
