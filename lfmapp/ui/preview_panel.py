"""Preview panel for linux-file-manager.

Right-side panel that shows file previews:
- Images: scaled thumbnail
- Videos: thumbnail frame when ffmpeg is available
- Documents: first pages or text excerpt when supported
- Text files: content preview
- Other files: metadata display

Uses PreviewWorker for background loading to avoid UI freezing.

Optional (Phase 14.4): default hidden unless the user enabled it before.
Resizable (min ~160 px, no max), with a close button in the header that
never loses the selection.
"""

from pathlib import Path

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QIcon, QPixmap, QImage
from PyQt6.QtCore import QSize
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from lfmapp.services.preview_worker import PreviewWorker


class PreviewPanel(QWidget):
    """Right-side preview panel.

    Optional (Phase 14.4): default hidden unless the user enabled it before.
    Resizable (min ~160 px, no max), with a close button in the header that
    never loses the selection.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(160)
        self.setMaximumWidth(16777215)  # no max

        # Header: title + close button
        self._header = QWidget(self)
        header_layout = QHBoxLayout(self._header)
        header_layout.setContentsMargins(6, 2, 6, 2)
        header_layout.setSpacing(6)
        self.title = QLabel(self.tr("Preview"))
        self.title.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.title.setStyleSheet("font-weight: bold;")
        header_layout.addWidget(self.title, 1)
        self.close_button = QPushButton("\u2715", self)
        self.close_button.setFixedSize(20, 20)
        self.close_button.setToolTip(self.tr("Close preview panel"))
        self.close_button.setAccessibleName(self.tr("Close preview panel"))
        header_layout.addWidget(self.close_button)

        self.image_label = QLabel()
        self.image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.image_label.setVisible(False)
        self.image_label.setScaledContents(True)

        self.folder_gallery = QListWidget()
        self.folder_gallery.setViewMode(QListWidget.ViewMode.IconMode)
        self.folder_gallery.setFlow(QListWidget.Flow.LeftToRight)
        self.folder_gallery.setWrapping(True)
        self.folder_gallery.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.folder_gallery.setMovement(QListWidget.Movement.Static)
        self.folder_gallery.setSpacing(6)
        self.folder_gallery.setIconSize(QSize(64, 64))
        self.folder_gallery.setMaximumHeight(120)
        self.folder_gallery.setUniformItemSizes(True)
        self.folder_gallery.setVisible(False)

        self.text_edit = QTextEdit()
        self.text_edit.setReadOnly(True)
        self.text_edit.setPlaceholderText(self.tr("Select a file to preview."))

        self.details_title = QLabel(self.tr("Details"))
        self.details_title.setStyleSheet("font-weight: bold; margin-top: 4px;")
        self.details_title.setVisible(False)

        self.metadata_edit = QTextEdit()
        self.metadata_edit.setReadOnly(True)
        self.metadata_edit.setVisible(False)

        self.search_results = QListWidget()
        self.search_results.setVisible(False)
        self.search_results.itemActivated.connect(self._open_search_result)
        self.search_results.itemDoubleClicked.connect(self._open_search_result)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)
        layout.addWidget(self._header)
        layout.addWidget(self.image_label)
        layout.addWidget(self.folder_gallery)
        layout.addWidget(self.text_edit, 1)
        layout.addWidget(self.details_title)
        layout.addWidget(self.metadata_edit, 1)
        layout.addWidget(self.search_results, 1)

        self._preview_worker = None
        self._current_path = None
        self._show_thumbnails_mode = "local_only"
        self._max_preview_size_mb = 1
        self._gallery_active = False

        self.close_button.clicked.connect(self._on_close_clicked)

    def _on_close_clicked(self):
        """Close the panel without losing the selection."""
        self.hide()

    def apply_preferences(self, config):
        self._show_thumbnails_mode = str(
            config.data.get("preview_show_thumbnails", "local_only")
        )
        self._max_preview_size_mb = int(
            config.data.get("preview_max_file_size_mb", 1)
        )

    def show_path(self, path: Path):
        """Start loading a file preview in the background."""
        self.clear()
        if not path or not path.exists():
            return

        self._current_path = path
        self.text_edit.setVisible(not path.is_dir())
        self.folder_gallery.setVisible(False)
        self.search_results.setVisible(False)
        self.metadata_edit.setVisible(path.is_dir())
        self.details_title.setVisible(path.is_dir())
        self.title.setText(self.tr("Preview"))
        self.text_edit.setPlainText(self.tr("Loading preview...") if not path.is_dir() else "")
        self.metadata_edit.setPlainText(self.tr("Loading details...") if path.is_dir() else "")
        if path.is_file() and self._show_thumbnails_mode == "never":
            self.text_edit.setVisible(True)
            self.text_edit.setPlainText(path.name)
            self.metadata_edit.setVisible(True)
            self.details_title.setVisible(True)
            self.metadata_edit.setPlainText(PreviewWorker.metadata_for_path(path))
            return
        if path.is_file():
            try:
                if path.stat().st_size > self._max_preview_size_mb * 1024 * 1024:
                    self.text_edit.setVisible(True)
                    self.text_edit.setPlainText(path.name)
                    self.metadata_edit.setVisible(True)
                    self.details_title.setVisible(True)
                    self.metadata_edit.setPlainText(PreviewWorker.metadata_for_path(path))
                    return
            except OSError:
                pass

        # Stop any running preview worker
        if self._preview_worker is not None and self._preview_worker.isRunning():
            self._preview_worker.stop()
            self._preview_worker.wait(500)

        self._preview_worker = PreviewWorker(
            path,
            max_preview_size_bytes=self._max_preview_size_mb * 1024 * 1024,
            folder_thumbnails_enabled=self._show_thumbnails_mode != "never",
        )
        self._preview_worker.image_ready.connect(self._on_image_ready)
        self._preview_worker.folder_images_ready.connect(self._on_folder_images_ready)
        self._preview_worker.text_ready.connect(self._on_text_ready)
        self._preview_worker.metadata_ready.connect(self._on_metadata_ready)
        self._preview_worker.start()

    def _on_image_ready(self, image: QImage):
        """Handle image loaded by the preview worker."""
        if self._gallery_active:
            return
        pixmap = QPixmap.fromImage(image)
        if pixmap.isNull():
            return
        self.image_label.setPixmap(pixmap)
        self.image_label.setVisible(True)
        self.folder_gallery.setVisible(False)
        self.text_edit.setVisible(False)

    def _on_folder_images_ready(self, images: list[tuple[str, QImage, bool]]):
        """Handle folder preview thumbnails loaded by the preview worker."""
        self.folder_gallery.clear()
        self._gallery_active = False
        if not images:
            self.folder_gallery.setVisible(False)
            return

        for name, image, is_selected in images:
            pixmap = QPixmap.fromImage(image)
            if pixmap.isNull():
                continue
            item = QListWidgetItem(name)
            item.setIcon(QIcon(pixmap))
            item.setToolTip(name)
            self.folder_gallery.addItem(item)
            if is_selected:
                item.setSelected(True)

        self._gallery_active = self.folder_gallery.count() > 1
        self.folder_gallery.setVisible(self._gallery_active)
        if self._gallery_active:
            self.image_label.clear()
            self.image_label.setVisible(False)

    def _on_text_ready(self, content: str):
        """Handle text loaded by the preview worker."""
        # Only update if this is still the current file
        self.text_edit.setVisible(True)
        self.text_edit.setPlainText(content)

    def _on_metadata_ready(self, metadata: str):
        """Handle metadata loaded by the preview worker."""
        self.details_title.setVisible(True)
        self.metadata_edit.setVisible(True)
        self.metadata_edit.setPlainText(metadata)
        if self.text_edit.toPlainText() == self.tr("Loading preview...") and not self.image_label.isVisible():
            self.text_edit.setVisible(False)

    def show_search_results(self, paths):
        """Display search results in the preview pane."""
        self.clear()
        self.title.setText(self.tr("Search Results"))
        self.image_label.setVisible(False)
        self.folder_gallery.setVisible(False)
        self.text_edit.setVisible(False)
        self.details_title.setVisible(False)
        self.metadata_edit.setVisible(False)
        self.search_results.setVisible(True)
        self.search_results.clear()

        if not paths:
            placeholder = QListWidgetItem(self.tr("No results found."))
            placeholder.setFlags(placeholder.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            self.search_results.addItem(placeholder)
            self.search_results.setEnabled(False)
            return

        self.search_results.setEnabled(True)
        for path in paths:
            item = QListWidgetItem(str(path))
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.search_results.addItem(item)

    def add_search_result(self, path: Path):
        """Add a single result to the current search results list."""
        if not self.search_results.isVisible():
            self.show_search_results([path])
            return

        if not self.search_results.isEnabled():
            self.search_results.clear()
            self.search_results.setEnabled(True)

        item = QListWidgetItem(str(path))
        item.setData(Qt.ItemDataRole.UserRole, str(path))
        self.search_results.addItem(item)

    def _open_search_result(self, item: QListWidgetItem):
        path_str = item.data(Qt.ItemDataRole.UserRole)
        if not path_str:
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(path_str))

    def clear(self):
        """Clear all preview content."""
        if self._preview_worker is not None and self._preview_worker.isRunning():
            self._preview_worker.stop()
            self._preview_worker.wait(500)
            self._preview_worker = None
        self._current_path = None
        self._gallery_active = False
        self.image_label.clear()
        self.image_label.setVisible(False)
        self.folder_gallery.clear()
        self.folder_gallery.setVisible(False)
        self.text_edit.clear()
        self.text_edit.setVisible(True)
        self.metadata_edit.clear()
        self.metadata_edit.setVisible(False)
        self.details_title.setVisible(False)
