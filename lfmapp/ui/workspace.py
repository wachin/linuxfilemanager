"""Workspace for linux-file-manager.

Main file view area using QTreeView with QFileSystemModel.
Supports:
- List/detail view
- Icon view
- Path navigation
- Open folders and files
- Keyboard navigation
- Right-click context menu
- Multiple selection
"""

from pathlib import Path
from enum import Enum

from PyQt6.QtCore import QDir, Qt, QSize, QEvent, QObject, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QTreeView,
    QHeaderView,
    QListView,
    QListWidget,
    QListWidgetItem,
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QWidget,
    QVBoxLayout,
    QStackedWidget,
    QStyledItemDelegate,
)

from lfmapp.models import FileSystemModel
from lfmapp.services.folder_size_service import FolderSizeWorker
from lfmapp.ui.density import DensityName, tokens_for


class ViewMode(Enum):
    """View mode enumeration."""
    ICON = "icon"
    LIST = "list"
    DETAILS = "details"
    COMPACT = "compact"
    FLAT = "flat"

    @classmethod
    def from_string(cls, value: str, default: "ViewMode" = None) -> "ViewMode":
        """Convert a string to a ViewMode, falling back to default."""
        if default is None:
            default = cls.DETAILS
        try:
            return cls(str(value).lower())
        except ValueError:
            return default


class IconGridSize(Enum):
    """Icon grid density presets."""
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"

    @classmethod
    def from_string(cls, value: str, default: "IconGridSize" = None) -> "IconGridSize":
        """Convert a string to an IconGridSize, falling back to default."""
        if default is None:
            default = cls.MEDIUM
        try:
            return cls(str(value).lower())
        except ValueError:
            return default


class _RowHeightDelegate(QStyledItemDelegate):
    """Item delegate that enforces a fixed row height from density tokens.

    Used so the compact density (22–24 px rows) is actually rendered instead
    of the style's default (~32 px). Installed on the row-based file views
    (Details, List, Flat); the icon view uses ``enforce_row_height=False`` so
    its sizeHint returns the icon-grid item size instead of a fixed row
    height.  The appearance-rule delegate (HighlightDelegate) subclasses it
    so highlighting and row height share a single delegate.
    """

    def __init__(self, row_height: int, parent=None, enforce_row_height: bool = True):
        super().__init__(parent)
        self._row_height = max(1, int(row_height))
        self._enforce_row_height = enforce_row_height

    def set_row_height(self, row_height: int) -> None:
        self._row_height = max(1, int(row_height))
        viewport = self.parent()
        if viewport is not None:
            viewport.update()

    def set_enforce_row_height(self, enforce: bool) -> None:
        self._enforce_row_height = bool(enforce)
        viewport = self.parent()
        if viewport is not None:
            viewport.update()

    def sizeHint(self, option, index):
        hint = super().sizeHint(option, index)
        if self._enforce_row_height:
            hint.setHeight(self._row_height)
        return hint


class _SpaceKeyFilter(QObject):
    """Consume Space presses on a file view only in checkbox mode.

    Emits the owning workspace's ``spacePressed`` so MainWindow can flip the
    checkbox of the current item(s). Outside checkbox mode it lets Space
    through untouched (activation / editing behave normally).
    """

    def __init__(self, workspace):
        super().__init__(workspace)
        self._workspace = workspace

    def eventFilter(self, obj, event):
        if (
            event.type() == QEvent.Type.KeyPress
            and event.key() == Qt.Key.Key_Space
            and not event.modifiers()
            and self._workspace.model.show_selection_checkboxes
        ):
            # Ignore while an editor widget has focus (rename in progress).
            focused = QApplication.focusWidget()
            if isinstance(focused, QLineEdit):
                return False
            self._workspace.spacePressed.emit()
            return True
        return super().eventFilter(obj, event)


class Workspace(QWidget):
    MIN_NAME_COLUMN_WIDTH = 180
    SIZE_COLUMN_WIDTH = 90
    TYPE_COLUMN_WIDTH = 120
    DATE_COLUMN_WIDTH = 160

    doubleClicked = pyqtSignal(object)
    customContextMenuRequested = pyqtSignal(object)
    filesDropped = pyqtSignal(list, str)  # paths, action: 'copy'|'move'
    selectionChanged = pyqtSignal(object, object)
    flatEntryActivated = pyqtSignal(object)   # Path activated in flat view
    flatScanFinished = pyqtSignal(int)        # flat scan total count
    spacePressed = pyqtSignal()               # Space in a file view (check toggle)

    def __init__(self, parent=None, initial_path: Path | str | None = None, config=None):
        super().__init__(parent)
        self.config = config
        self._view_mode = ViewMode.DETAILS
        self._current_path = Path(initial_path).expanduser() if initial_path else Path.home()
        self._sort_key = "name"
        self._sort_order = Qt.SortOrder.AscendingOrder
        self._group_key = "none"
        self._icon_grid_size = IconGridSize.MEDIUM

        # Create stacked widget for different views
        self.stacked_widget = QStackedWidget(self)

        # Create details view (QTreeView)
        self.details_view = QTreeView(self)
        self.details_view.setAlternatingRowColors(True)
        self.details_view.setUniformRowHeights(True)
        self.details_view.setSortingEnabled(True)
        _inline_expansion = bool(self.config.data.get("inline_tree_expansion", False)) if self.config else False
        self.details_view.setRootIsDecorated(_inline_expansion)
        self.details_view.setItemsExpandable(_inline_expansion)
        self.details_view.setIconSize(QSize(22, 22))
        self.details_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.details_view.setSelectionMode(QTreeView.SelectionMode.ExtendedSelection)
        self.details_view.setEditTriggers(QTreeView.EditTrigger.EditKeyPressed)
        self.details_view.setDragEnabled(True)
        self.details_view.setAcceptDrops(True)
        self.details_view.setDropIndicatorShown(True)
        self.details_view.setDragDropMode(QTreeView.DragDropMode.DragDrop)

        # Create list view (QListView)
        self.list_view = QListView(self)
        self.list_view.setAlternatingRowColors(True)
        self.list_view.setUniformItemSizes(True)
        self.list_view.setIconSize(QSize(48, 48))
        self.list_view.setMovement(QListView.Movement.Static)
        self.list_view.setResizeMode(QListView.ResizeMode.Adjust)
        self.list_view.setViewMode(QListView.ViewMode.ListMode)
        self.list_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list_view.setSelectionMode(QListView.SelectionMode.ExtendedSelection)
        self.list_view.setEditTriggers(QListView.EditTrigger.EditKeyPressed)
        self.list_view.setDragEnabled(True)
        self.list_view.setAcceptDrops(True)
        self.list_view.setDropIndicatorShown(True)
        self.list_view.setDragDropMode(QListView.DragDropMode.DragDrop)

        # Create icon view (QListView with IconMode)
        self.icon_view = QListView(self)
        self.icon_view.setAlternatingRowColors(True)
        self.icon_view.setUniformItemSizes(False)
        self.icon_view.setMovement(QListView.Movement.Static)
        self.icon_view.setResizeMode(QListView.ResizeMode.Adjust)
        self.icon_view.setViewMode(QListView.ViewMode.IconMode)
        self._apply_icon_grid_size()
        self.icon_view.setWordWrap(True)
        self.icon_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.icon_view.setSelectionMode(QListView.SelectionMode.ExtendedSelection)
        self.icon_view.setEditTriggers(QListView.EditTrigger.EditKeyPressed)
        self.icon_view.setDragEnabled(True)
        self.icon_view.setAcceptDrops(True)
        self.icon_view.setDropIndicatorShown(True)
        self.icon_view.setDragDropMode(QListView.DragDropMode.DragDrop)

        # Flat view (QTreeView over FlatViewModel) — backlog P2
        from lfmapp.models.flat_view_model import FlatViewModel
        from lfmapp.services.flat_view_service import FlatViewMode

        self.flat_model = FlatViewModel(self)
        self.flat_view_mode = FlatViewMode.MIXED
        self._flat_worker = None
        self.flat_view = QTreeView(self)
        self.flat_view.setAlternatingRowColors(True)
        self.flat_view.setUniformRowHeights(True)
        self.flat_view.setRootIsDecorated(False)
        self.flat_view.setItemsExpandable(False)
        self.flat_view.setIconSize(QSize(22, 22))
        self.flat_view.setSortingEnabled(True)
        self.flat_view.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.flat_view.setSelectionMode(QTreeView.SelectionMode.ExtendedSelection)
        self.flat_view.setEditTriggers(QTreeView.EditTrigger.NoEditTriggers)
        self.flat_view.setDragEnabled(True)
        self.flat_view.setAcceptDrops(True)
        self.flat_view.setDropIndicatorShown(True)
        self.flat_view.setDragDropMode(QTreeView.DragDropMode.DragDrop)
        self.flat_view.setModel(self.flat_model)
        for column, width in ((0, 320), (1, 220), (2, 90), (3, 120), (4, 160)):
            self.flat_view.setColumnWidth(column, width)
        header = self.flat_view.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionsMovable(True)
        header.setSortIndicator(0, Qt.SortOrder.AscendingOrder)

        # Add views to stacked widget
        self.stacked_widget.addWidget(self.details_view)
        self.stacked_widget.addWidget(self.list_view)
        self.stacked_widget.addWidget(self.icon_view)
        self.stacked_widget.addWidget(self.flat_view)

        # Create and set up the custom model
        self.model = FileSystemModel(self, root_path=self._current_path, config=config)
        # While restoring saved columns programmatically, ignore the header's
        # resize/move signals so a folder restore never overwrites the store.
        self._applying_columns = False
        # Background folder-size worker (Phase 9.2), created on demand.
        self._folder_size_worker = None
        self.model.directoryLoaded.connect(self._on_directory_loaded_refresh_sizes)

        # Set model for all views
        self.details_view.setModel(self.model)
        self.list_view.setModel(self.model)
        self.icon_view.setModel(self.model)

        # Appearance-rule delegate (installed by MainWindow once the
        # HighlightEvaluator exists). Effects are painted only here; the
        # model is never modified.
        self._highlight_delegate = None

        # Configure details view columns
        self.details_view.setColumnWidth(0, 420)
        self.details_view.setColumnWidth(1, self.SIZE_COLUMN_WIDTH)
        self.details_view.setColumnWidth(2, self.TYPE_COLUMN_WIDTH)
        self.details_view.setColumnWidth(3, self.DATE_COLUMN_WIDTH)
        self.details_view.header().setStretchLastSection(False)
        self.details_view.header().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.details_view.header().setMinimumSectionSize(24)
        self.details_view.header().setSectionsMovable(True)
        self.details_view.header().setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.details_view.header().customContextMenuRequested.connect(
            self._show_list_columns_dialog
        )
        # Persist list/details column changes per-folder
        header = self.details_view.header()
        try:
            header.sectionResized.connect(self._on_column_resized)
        except Exception:
            pass
        try:
            header.sectionMoved.connect(self._on_column_moved)
        except Exception:
            pass
        self.sort_by(self._sort_key, self._sort_order)

        # Set initial path
        self.set_root_path(self._current_path)

        # Connect signals from all views
        self.details_view.doubleClicked.connect(self._forward_double_clicked)
        self.list_view.doubleClicked.connect(self._forward_double_clicked)
        self.icon_view.doubleClicked.connect(self._forward_double_clicked)
        self.flat_view.doubleClicked.connect(self._forward_flat_double_clicked)

        self.details_view.selectionModel().selectionChanged.connect(self._forward_selection_changed)
        self.list_view.selectionModel().selectionChanged.connect(self._forward_selection_changed)
        self.icon_view.selectionModel().selectionChanged.connect(self._forward_selection_changed)
        self.flat_view.selectionModel().selectionChanged.connect(self._forward_selection_changed)

        # Space toggles the checkbox of the current item (only meaningful in
        # checkbox mode; the filter stays otherwise inert so it never steals
        # Space used for inline editing or activation).
        self._space_filter = _SpaceKeyFilter(self)
        for _v in (self.details_view, self.list_view, self.icon_view):
            _v.installEventFilter(self._space_filter)

        self.details_view.customContextMenuRequested.connect(self._forward_context_menu_requested)
        self.list_view.customContextMenuRequested.connect(self._forward_context_menu_requested)
        self.icon_view.customContextMenuRequested.connect(self._forward_context_menu_requested)
        self.flat_view.customContextMenuRequested.connect(self._forward_context_menu_requested)

        # Set up layout
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stacked_widget)

        # Show details view by default
        self.set_view_mode(ViewMode.DETAILS)

        # Install event filter on views to handle drag & drop semantics
        for v in (self.details_view, self.list_view, self.icon_view, self.flat_view):
            v.setAcceptDrops(True)
            v.installEventFilter(self)
        self.apply_preferences()

    def _ensure_name_column_width(self):
        """Keep the name column readable in Details view."""
        width = self.details_view.columnWidth(0)
        if width < self.MIN_NAME_COLUMN_WIDTH:
            self.details_view.setColumnWidth(0, self.MIN_NAME_COLUMN_WIDTH)

    def apply_preferences(self):
        if self.config is None:
            return
        self.model.apply_display_preferences()
        self.set_icon_grid_size(self.config.icon_grid_size)
        self._apply_view_icon_sizes()
        self.apply_density()
        default_view = ViewMode.from_string(
            self.config.data.get("default_view_mode", "details"),
            ViewMode.DETAILS,
        )
        self.set_view_mode(default_view)
        order = (
            Qt.SortOrder.DescendingOrder
            if self.config.data.get("default_sort_descending", False)
            else Qt.SortOrder.AscendingOrder
        )
        self.sort_by(
            str(self.config.data.get("default_sort_key", "name")),
            order,
        )
        self.apply_list_columns_preferences()

    def apply_list_columns_preferences(self):
        if self.config is None:
            return
        self._applying_columns = True
        try:
            self._apply_list_columns_preferences_locked()
        finally:
            self._applying_columns = False

    def _apply_list_columns_preferences_locked(self):
        # Prefer per-folder settings when available
        folder_key = str(self.current_path())
        folder_map = self.config.data.get("list_columns_by_folder", {})
        folder_state = folder_map.get(folder_key)

        if folder_state:
            visible = set(folder_state.get("visible", ["name", "size", "type", "modified"]))
            order = list(folder_state.get("order", ["name", "size", "type", "modified"]))
            widths = dict(folder_state.get("widths", {}))
        else:
            visible = set(self.config.data.get("list_columns_visible", ["name", "size", "type", "modified"]))
            order = list(self.config.data.get("list_columns_order", ["name", "size", "type", "modified"]))
            widths = {}
        column_map = {
            key: index for index, key in enumerate(self.model.COLUMN_KEYS)
        }
        visible.add("name")
        for key, column in column_map.items():
            self.details_view.setColumnHidden(column, key not in visible)
        header = self.details_view.header()
        visual_order = [column_map[key] for key in order if key in column_map]
        for visual_index, column in enumerate(visual_order):
            current = header.visualIndex(column)
            if current != visual_index:
                header.moveSection(current, visual_index)
        # Apply saved widths if present, otherwise fallback to defaults when needed
        for key, default_width in (
            ("name", 420),
            ("size", self.SIZE_COLUMN_WIDTH),
            ("type", self.TYPE_COLUMN_WIDTH),
            ("modified", self.DATE_COLUMN_WIDTH),
        ):
            column = column_map[key]
            target_width = widths.get(key, None)
            if target_width is not None:
                self.details_view.setColumnWidth(column, int(target_width))
            else:
                if self.details_view.columnWidth(column) <= self.details_view.header().minimumSectionSize():
                    self.details_view.setColumnWidth(column, default_width)
        self._ensure_name_column_width()

    def _get_list_columns_state(self) -> dict:
        """Return a dict with visible keys, order and widths for current Details view."""
        column_map = {key: index for index, key in enumerate(self.model.COLUMN_KEYS)}
        header = self.details_view.header()
        # Determine visual order by iterating visual indices
        visual_order = []
        for v in range(header.count()):
            logical = header.logicalIndex(v)
            for key, idx in column_map.items():
                if idx == logical:
                    visual_order.append(key)
                    break

        visible = []
        widths = {}
        for key, idx in column_map.items():
            if not self.details_view.isColumnHidden(idx):
                visible.append(key)
            widths[key] = self.details_view.columnWidth(idx)

        return {"visible": visible, "order": visual_order, "widths": widths}

    def _save_list_columns_preferences(self):
        """Save current list/Details columns state into config per current folder."""
        if self.config is None:
            return
        state = self._get_list_columns_state()
        folder_key = str(self.current_path())
        folder_map = dict(self.config.data.get("list_columns_by_folder", {}))
        folder_map[folder_key] = state
        self.config.data["list_columns_by_folder"] = folder_map
        try:
            self.config.save()
        except Exception:
            pass

    def _on_column_resized(self, logicalIndex, oldSize, newSize):
        # Save new widths after a resize event (never during a programmatic restore)
        if not self._applying_columns:
            self._save_list_columns_preferences()

    def _on_column_moved(self, logicalIndex, oldVisualIndex, newVisualIndex):
        # Save new order after a move event (never during a programmatic restore)
        if not self._applying_columns:
            self._save_list_columns_preferences()

    def _show_list_columns_dialog(self, _pos):
        if self.config is None:
            return

        dialog = QDialog(self)
        dialog.setWindowTitle(self.tr("List Columns"))
        dialog.resize(320, 420)
        layout = QVBoxLayout(dialog)
        layout.addWidget(
            QLabel(
                self.tr("Choose the columns to show in the Details view."),
                dialog,
            )
        )

        list_widget = QListWidget(dialog)
        visible = set(
            self.config.data.get(
                "list_columns_visible",
                ["name", "size", "type", "modified"],
            )
        )
        order = list(
            self.config.data.get(
                "list_columns_order",
                ["name", "size", "type", "modified"],
            )
        )
        ordered_keys = [key for key in order if key in self.model.COLUMN_KEYS]
        ordered_keys.extend(
            key for key in self.model.COLUMN_KEYS if key not in ordered_keys
        )
        for key in ordered_keys:
            item = QListWidgetItem(self.model.COLUMN_LABELS[key], list_widget)
            item.setData(Qt.ItemDataRole.UserRole, key)
            item.setFlags(
                item.flags()
                | Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsSelectable
            )
            checked = key == "name" or key in visible
            item.setCheckState(
                Qt.CheckState.Checked if checked else Qt.CheckState.Unchecked
            )
            list_widget.addItem(item)
        layout.addWidget(list_widget, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok
            | QDialogButtonBox.StandardButton.Cancel,
            parent=dialog,
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        selected = []
        for index in range(list_widget.count()):
            item = list_widget.item(index)
            key = str(item.data(Qt.ItemDataRole.UserRole))
            if key == "name" or item.checkState() == Qt.CheckState.Checked:
                selected.append(key)
        # Save global defaults
        self.config.data["list_columns_visible"] = selected
        self.config.data["list_columns_order"] = ordered_keys
        # Also save for the current folder specifically
        try:
            folder_key = str(self.current_path())
            folder_map = dict(self.config.data.get("list_columns_by_folder", {}))
            folder_map[folder_key] = {"visible": selected, "order": ordered_keys, "widths": {}}
            self.config.data["list_columns_by_folder"] = folder_map
        except Exception:
            pass
        self.config.save()
        self.apply_list_columns_preferences()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._ensure_name_column_width()

    def eventFilter(self, obj, event):
        from PyQt6.QtCore import QEvent

        # Only handle drag enter and drop events from our views
        if event.type() == QEvent.Type.DragEnter:
            mime = event.mimeData()
            if mime.hasUrls():
                event.acceptProposedAction()
                return True
            return False

        if event.type() == QEvent.Type.Drop:
            mime = event.mimeData()
            if not mime.hasUrls():
                return False

            # Collect local file paths
            paths = []
            for url in mime.urls():
                if url.isLocalFile():
                    paths.append(Path(url.toLocalFile()))

            if not paths:
                return True

            # Decide action: Ctrl -> copy, Shift -> move, otherwise infer
            mods = event.keyboardModifiers()
            action = self.drop_action_for_paths(paths, self.current_path(), mods)

            # Emit to MainWindow to perform the operation
            self.filesDropped.emit(paths, action)
            event.acceptProposedAction()
            return True

        return super().eventFilter(obj, event)

    @staticmethod
    def drop_action_for_paths(paths: list[Path], destination: Path, modifiers: Qt.KeyboardModifier) -> str:
        """Return copy/move action for a drop based on modifiers and devices."""
        if modifiers & Qt.KeyboardModifier.ControlModifier:
            return "copy"
        if modifiers & Qt.KeyboardModifier.ShiftModifier:
            return "move"
        try:
            src_dev = paths[0].stat().st_dev
            dest_dev = Path(destination).stat().st_dev
            return "move" if src_dev == dest_dev else "copy"
        except Exception:
            return "copy"

    def _forward_double_clicked(self, index):
        """Forward double-clicked signal from any view."""
        self.doubleClicked.emit(index)

    def _forward_selection_changed(self, selected, deselected):
        """Forward selection changed signal from any view."""
        self.selectionChanged.emit(selected, deselected)

    def _forward_context_menu_requested(self, pos):
        """Forward context menu request from any view."""
        self.customContextMenuRequested.emit(pos)

    def _get_current_view(self):
        """Get the currently visible view widget."""
        if self._view_mode == ViewMode.DETAILS:
            return self.details_view
        elif self._view_mode == ViewMode.LIST:
            return self.list_view
        elif self._view_mode == ViewMode.FLAT:
            return self.flat_view
        else:
            return self.icon_view

    def set_view_mode(self, mode: ViewMode):
        """Set the current view mode."""
        self._view_mode = mode
        if mode == ViewMode.DETAILS:
            self.stacked_widget.setCurrentWidget(self.details_view)
            self._ensure_name_column_width()
        elif mode == ViewMode.LIST:
            self.stacked_widget.setCurrentWidget(self.list_view)
        elif mode == ViewMode.FLAT:
            # Flat view: one folder and its whole tree as a single list (P2).
            self.stacked_widget.setCurrentWidget(self.flat_view)
            self._start_flat_scan()
        elif mode == ViewMode.ICON:
            # Standard icon view with the configured grid density.
            self.icon_view.setViewMode(QListView.ViewMode.IconMode)
            self._apply_icon_grid_size()
            self.stacked_widget.setCurrentWidget(self.icon_view)
        else:
            # Compact icon view (smaller icons, denser grid)
            self.icon_view.setViewMode(QListView.ViewMode.IconMode)
            compact_zoom = 100
            if self.config is not None:
                compact_zoom = max(
                    50,
                    int(self.config.data.get("compact_view_zoom_percent", 100)),
                )
            compact_size = max(24, min(64, round(32 * (compact_zoom / 100))))
            self.icon_view.setIconSize(QSize(compact_size, compact_size))
            self.icon_view.setGridSize(QSize(compact_size + 32, compact_size + 32))
            self.stacked_widget.setCurrentWidget(self.icon_view)

    def view_mode(self) -> ViewMode:
        """Get the current view mode."""
        return self._view_mode

    def set_icon_grid_size(self, size: IconGridSize | str):
        """Set the icon view grid density."""
        if not isinstance(size, IconGridSize):
            size = IconGridSize.from_string(str(size), self._icon_grid_size)
        self._icon_grid_size = size
        if self._view_mode == ViewMode.ICON:
            self._apply_icon_grid_size()

    def icon_grid_size(self) -> IconGridSize:
        """Return the active icon grid density."""
        return self._icon_grid_size

    def _apply_icon_grid_size(self):
        """Apply the configured icon grid dimensions to the icon view."""
        sizes = {
            IconGridSize.SMALL: (QSize(48, 48), QSize(82, 82), 6),
            IconGridSize.MEDIUM: (QSize(64, 64), QSize(96, 96), 8),
            IconGridSize.LARGE: (QSize(96, 96), QSize(132, 132), 10),
        }
        icon_size, grid_size, spacing = sizes[self._icon_grid_size]
        self.icon_view.setIconSize(icon_size)
        self.icon_view.setGridSize(grid_size)
        self.icon_view.setSpacing(spacing)

    def _apply_view_icon_sizes(self):
        """Apply thumbnail/icon sizes for each workspace view mode."""
        if self.config is None:
            return

        list_zoom = max(25, int(self.config.data.get("list_view_zoom_percent", 50)))
        compact_zoom = max(50, int(self.config.data.get("compact_view_zoom_percent", 100)))

        list_size = max(24, min(96, round(48 * (list_zoom / 100))))
        compact_size = max(24, min(64, round(32 * (compact_zoom / 100))))

        self.details_view.setIconSize(QSize(22, 22))
        self.list_view.setIconSize(QSize(list_size, list_size))
        if self._view_mode == ViewMode.COMPACT:
            self.icon_view.setIconSize(QSize(compact_size, compact_size))

    def apply_density(self, tokens: "DensityTokens | None" = None) -> None:
        """Apply density tokens to the file views.

        Sets the icon size per view and installs a row-height delegate so the
        compact density (22–24 px rows) is actually rendered.  Called by
        MainWindow with the tokens resolved from the window/screen size; falls
        back to compact tokens when none are supplied.
        """
        from lfmapp.ui.density import tokens_for as _tokens_for

        if tokens is None:
            tokens = tokens_for("compact")
        self._density_tokens = tokens

        self.details_view.setIconSize(
            QSize(tokens.details_icon_size, tokens.details_icon_size)
        )
        self.list_view.setIconSize(QSize(tokens.list_icon_size, tokens.list_icon_size))
        self.flat_view.setIconSize(
            QSize(tokens.details_icon_size, tokens.details_icon_size)
        )
        if self._view_mode == ViewMode.ICON:
            self._apply_icon_grid_size()
        elif self._view_mode == ViewMode.COMPACT:
            self.icon_view.setIconSize(
                QSize(tokens.details_icon_size, tokens.details_icon_size)
            )

        # Apply the row height to the view's delegate without clobbering an
        # already-installed HighlightDelegate (which subclasses
        # _RowHeightDelegate).  Row-based views (Details, List, Flat) enforce
        # the density row height; the icon view does not (its sizeHint must
        # return the icon-grid item size instead).
        row_views = (self.details_view, self.list_view, self.flat_view)
        for view in row_views:
            existing = view.itemDelegate()
            if isinstance(existing, _RowHeightDelegate):
                existing.set_row_height(tokens.row_height)
                existing.set_enforce_row_height(True)
            else:
                view.setItemDelegate(_RowHeightDelegate(tokens.row_height, self, enforce_row_height=True))
            if isinstance(view, QTreeView):
                view.setUniformRowHeights(True)
            else:
                view.setUniformItemSizes(True)

        # Icon view: delegate present (so HighlightDelegate can replace it
        # later) but row-height enforcement disabled — sizeHint must return
        # the icon-grid item size, not the density row height.
        existing = self.icon_view.itemDelegate()
        if isinstance(existing, _RowHeightDelegate):
            existing.set_enforce_row_height(False)
        else:
            self.icon_view.setItemDelegate(_RowHeightDelegate(tokens.row_height, self, enforce_row_height=False))
        self.icon_view.setUniformItemSizes(True)

    # ─── Flat view (backlog P2) ─────────────────────────────────

    def set_flat_view_mode(self, mode):
        """Set the flat view degree (mixed / files_only / grouped)."""
        from lfmapp.services.flat_view_service import FlatViewMode

        if not isinstance(mode, FlatViewMode):
            mode = FlatViewMode.from_string(str(mode), self.flat_view_mode)
        if mode == self.flat_view_mode and self.flat_model.entries():
            return
        self.flat_view_mode = mode
        if self._view_mode == ViewMode.FLAT:
            self._start_flat_scan()

    def flat_view_mode_value(self) -> str:
        return self.flat_view_mode.value

    def _start_flat_scan(self):
        """(Re)scan the tree of the current folder, populating the flat model.

        Runs in a background worker (FlatViewWorker) with progressive
        batches. A worker still running for a previous folder/mode is asked
        to stop, but its reference is **not** dropped: the thread must stay
        owned (parented here) until it finishes, or Qt aborts with "thread
        destroyed while running". The stale-results guard is the
        sender()-based check in the batch handler.
        """
        from lfmapp.services.flat_view_service import FlatViewWorker

        if self._flat_worker is not None:
            self._flat_worker.stop()
            self._flat_worker = None
        self.flat_model.set_entries([])
        root = self._current_path
        if root is None:
            return
        include_hidden = True
        if self.config is not None:
            include_hidden = bool(self.config.data.get("show_hidden_files", True))
        worker = FlatViewWorker(root, self.flat_view_mode, include_hidden, parent=self)
        self._flat_worker = worker
        worker.batch.connect(self._on_flat_batch)
        worker.finished.connect(self._on_flat_finished)
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _on_flat_batch(self, entries):
        # Stale guard: only the worker that is still current may populate.
        if self.sender() is not self._flat_worker:
            return
        self.flat_model.append_entries(entries)

    def _on_flat_finished(self, count):
        if self.sender() is not self._flat_worker:
            return
        self._flat_worker = None
        self.flatScanFinished.emit(count)

    def shutdown_flat_scan(self):
        """Stop the flat scan worker and wait for it (safe window close)."""
        self._stop_folder_size_worker()
        worker = self._flat_worker
        if worker is None:
            return
        self._flat_worker = None
        worker.batch.disconnect()
        worker.finished.disconnect()
        worker.stop()
        if worker.isRunning():
            worker.wait(3000)

    def _forward_flat_double_clicked(self, index):
        """Flat rows navigate folders through the real model index."""
        entry = self.flat_model.entry_at(index.row()) if index.isValid() else None
        if entry is None:
            return
        # Re-emit as the standard doubleClicked(index) shape is model-bound;
        # flat rows must resolve through the file system model instead.
        self.flatEntryActivated.emit(entry.path)

    def set_root_path(self, path: Path):
        """Set the root path for all views."""
        self._current_path = path
        self._stop_folder_size_worker()
        index = self.model.index(str(path))
        self.details_view.setRootIndex(index)
        self.list_view.setRootIndex(index)
        self.icon_view.setRootIndex(index)
        self._ensure_name_column_width()
        # Restore this folder's saved columns after the root switch (P2).
        self.apply_list_columns_preferences()
        # Re-scan the tree for the flat view when it is the active mode.
        if self._view_mode == ViewMode.FLAT:
            self._start_flat_scan()
        # Size the listed folders in the background when the feature is on.
        self.refresh_folder_sizes()

    def refresh_folder_sizes(self):
        """(Re)start the background folder-size worker for the current listing.

        Only runs in Details view with the feature enabled; the folders that
        appear are those children of the root row. If the directory has not
        finished loading yet, ``directoryLoaded`` re-triggers this.
        """
        if not self.model.show_folder_sizes or self._view_mode != ViewMode.DETAILS:
            self._stop_folder_size_worker()
            return
        paths = self._listed_folder_paths()
        if not paths:
            return
        self._stop_folder_size_worker()
        worker = FolderSizeWorker(paths, parent=self)
        worker.size_ready.connect(self.model.set_folder_size)
        worker.finished.connect(lambda *_, w=worker: self._on_folder_size_done(w))
        self._folder_size_worker = worker
        worker.start()

    def _on_folder_size_done(self, worker) -> None:
        if self._folder_size_worker is worker:
            self._folder_size_worker = None

    def _listed_folder_paths(self) -> list[Path]:
        view = self.details_view
        root = view.rootIndex()
        paths: list[Path] = []
        for row in range(self.model.rowCount(root)):
            index = self.model.index(row, 0, root)
            if not index.isValid():
                continue
            candidate = Path(self.model.filePath(index))
            try:
                if candidate.is_dir():
                    paths.append(candidate)
            except OSError:
                continue
        return paths

    def _stop_folder_size_worker(self) -> None:
        worker = getattr(self, "_folder_size_worker", None)
        if worker is None:
            return
        self._folder_size_worker = None
        if worker.isRunning():
            worker.stop()
            worker.wait(3000)

    def _on_directory_loaded_refresh_sizes(self, index) -> None:
        # Only care about the current listing's own root finishing loading.
        try:
            loaded = Path(self.model.filePath(index)) if index.isValid() else None
            current = self._current_path
        except Exception:
            return
        if current is not None and loaded is not None and loaded == current:
            QTimer.singleShot(0, self.refresh_folder_sizes)


    def current_path(self) -> Path:
        """Get the current root path."""
        return self._current_path

    def selected_path(self) -> Path | None:
        """Return the path of the currently selected item."""
        if self._view_mode == ViewMode.FLAT:
            index = self.flat_view.currentIndex()
            entry = self.flat_model.entry_at(index.row()) if index.isValid() else None
            return entry.path if entry else None
        view = self._get_current_view()
        index = view.currentIndex()
        if index.isValid():
            return Path(self.model.filePath(index))
        return None

    def selected_paths(self) -> list[Path]:
        """Return list of all selected file/folder paths."""
        if self._view_mode == ViewMode.FLAT:
            paths = []
            for index in self.flat_view.selectedIndexes():
                if index.column() != 0:
                    continue
                entry = self.flat_model.entry_at(index.row())
                if entry and entry.path not in paths:
                    paths.append(entry.path)
            for path in self.model.checked_paths():
                if path not in paths:
                    paths.append(path)
            return paths
        view = self._get_current_view()
        paths = []
        for index in view.selectedIndexes():
            # Only count column 0 to avoid duplicates in details view
            if self._view_mode == ViewMode.DETAILS and index.column() != 0:
                continue
            path = Path(self.model.filePath(index))
            if path not in paths:
                paths.append(path)
        for path in self.model.checked_paths():
            if path not in paths:
                paths.append(path)
        return paths

    def selectionModel(self):
        """Return the selection model of the current view."""
        return self._get_current_view().selectionModel()

    def currentIndex(self):
        """Return the current index of the current view."""
        return self._get_current_view().currentIndex()

    def setCurrentIndex(self, index):
        """Make an index the active selection in the current view."""
        if not index.isValid():
            return
        target = index.siblingAtColumn(0)
        view = self._get_current_view()
        selection_model = view.selectionModel()
        if selection_model is not None:
            selection_model.setCurrentIndex(
                target,
                selection_model.SelectionFlag.ClearAndSelect
                | selection_model.SelectionFlag.Rows
                | selection_model.SelectionFlag.Current,
            )
        view.setCurrentIndex(target)

    def setAlternatingRowColors(self, enable: bool):
        """Set alternating row colors for all views."""
        self.details_view.setAlternatingRowColors(enable)
        self.list_view.setAlternatingRowColors(enable)
        self.icon_view.setAlternatingRowColors(enable)
        self.flat_view.setAlternatingRowColors(enable)

    def setSortingEnabled(self, enable: bool):
        """Set sorting enabled for all views."""
        self.details_view.setSortingEnabled(enable)
        # List and icon views use the same sorting as the model

    def sort_by(self, key: str, order: Qt.SortOrder | None = None):
        """Sort all workspace views by a known file model column."""
        columns = {
            "name": 0,
            "size": 1,
            "type": 2,
            "modified": 3,
        }
        if key not in columns:
            key = "name"
        if order is None:
            order = self._sort_order

        self._sort_key = key
        self._sort_order = order
        column = columns[key]
        self.model.sort(column, order)
        self.details_view.sortByColumn(column, order)
        self.details_view.header().setSortIndicator(column, order)
        # Keep the flat view consistent with the active sort criterion.
        flat_columns = {
            "name": 0,
            "size": 2,
            "type": 3,
            "modified": 4,
        }
        if key in flat_columns and self.flat_model.entries():
            self.flat_model.sort(flat_columns[key], order)
            self.flat_view.header().setSortIndicator(flat_columns[key], order)

    def group_by(self, key: str, order: Qt.SortOrder | None = None):
        """Group the workspace by a known file-model column."""
        groups = {
            "none": "name",
            "name": "name",
            "type": "type",
            "size": "size",
            "modified": "modified",
        }
        if key not in groups:
            key = "none"
        self._group_key = key
        self.sort_by(groups[key], order)

    def group_key(self) -> str:
        """Return the active group key."""
        return self._group_key

    def sort_key(self) -> str:
        """Return the active sort key."""
        return self._sort_key

    def sort_order(self) -> Qt.SortOrder:
        """Return the active sort order."""
        return self._sort_order

    def setRootIsDecorated(self, decorated: bool):
        """Set root decoration for details view."""
        self.details_view.setRootIsDecorated(decorated)

    def setItemsExpandable(self, expandable: bool):
        """Set items expandable for details view."""
        self.details_view.setItemsExpandable(expandable)

    def install_highlight_delegate(self, evaluator) -> None:
        """Attach the appearance-rule delegate to the file views.

        Idempotent: re-attaching just swaps the delegate. Only the
        file-listing views use the shared ``FileSystemModel`` (and thus
        ``filePath``); the flat view has its own model and is left alone.
        """
        from lfmapp.ui.highlight_delegate import HighlightDelegate

        row_height = getattr(self, "_density_tokens", None)
        rh = row_height.row_height if row_height is not None else 24
        # Row-based views enforce row height; icon view does not.
        delegate = HighlightDelegate(
            self.model, evaluator, parent=self, row_height=rh, enforce_row_height=True
        )
        self._highlight_delegate = delegate
        for view in (self.details_view, self.list_view):
            view.setItemDelegate(delegate)
        # Icon view gets its own HighlightDelegate instance with row-height
        # enforcement disabled, so sizeHint returns the icon-grid item size.
        icon_delegate = HighlightDelegate(
            self.model, evaluator, parent=self, row_height=rh, enforce_row_height=False
        )
        self.icon_view.setItemDelegate(icon_delegate)

    def refresh_highlighting(self) -> None:
        """Force a repaint so a rule change shows up immediately."""
        self.model.layoutChanged.emit()

    def setContextMenuPolicy(self, policy: Qt.ContextMenuPolicy):
        """Set context menu policy for all views."""
        self.details_view.setContextMenuPolicy(policy)
        self.list_view.setContextMenuPolicy(policy)
        self.icon_view.setContextMenuPolicy(policy)
        self.flat_view.setContextMenuPolicy(policy)

    def setSelectionMode(self, mode: QTreeView.SelectionMode):
        """Set selection mode for all views."""
        self.details_view.setSelectionMode(mode)
        self.list_view.setSelectionMode(mode)
        self.icon_view.setSelectionMode(mode)
        self.flat_view.setSelectionMode(mode)

    def setEditTriggers(self, triggers: QTreeView.EditTrigger):
        """Set edit triggers for all views."""
        self.details_view.setEditTriggers(triggers)
        self.list_view.setEditTriggers(triggers)
        self.icon_view.setEditTriggers(triggers)
        self.flat_view.setEditTriggers(triggers)

    def selectAll(self):
        """Select all items in the current view."""
        self._get_current_view().selectAll()

    def clearSelection(self):
        """Clear selection in the current view."""
        self._get_current_view().clearSelection()

    def selectedIndexes(self):
        """Return selected indexes from the current view."""
        return self._get_current_view().selectedIndexes()

    def edit(self, index) -> None:
        """Start inline editing in the currently visible view."""
        self._get_current_view().edit(index)

    def setRootIndex(self, index):
        """Set root index for all views."""
        self.details_view.setRootIndex(index)
        self.list_view.setRootIndex(index)
        self.icon_view.setRootIndex(index)

    def indexAt(self, pos):
        """Get index at position in the current view."""
        return self._get_current_view().indexAt(pos)

    def viewport(self):
        """Get viewport of the current view."""
        return self._get_current_view().viewport()

    def setDragEnabled(self, enable: bool):
        """Set drag enabled for all views."""
        self.details_view.setDragEnabled(enable)
        self.list_view.setDragEnabled(enable)
        self.icon_view.setDragEnabled(enable)
        self.flat_view.setDragEnabled(enable)

    def setAcceptDrops(self, accept: bool):
        """Set accept drops for all views."""
        self.details_view.setAcceptDrops(accept)
        self.list_view.setAcceptDrops(accept)
        self.icon_view.setAcceptDrops(accept)
        self.flat_view.setAcceptDrops(accept)

    def setDropIndicatorShown(self, show: bool):
        """Set drop indicator shown for all views."""
        self.details_view.setDropIndicatorShown(show)
        self.list_view.setDropIndicatorShown(show)
        self.icon_view.setDropIndicatorShown(show)
        self.flat_view.setDropIndicatorShown(show)

    def setDragDropMode(self, mode: QTreeView.DragDropMode):
        """Set drag drop mode for all views."""
        self.details_view.setDragDropMode(mode)
        self.list_view.setDragDropMode(mode)
        self.icon_view.setDragDropMode(mode)
        self.flat_view.setDragDropMode(mode)
