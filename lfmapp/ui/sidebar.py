"""Sidebar for linux-file-manager.

Left panel with:
- Quick Access with pinned items
- Known XDG folders: Desktop, Documents, Downloads, Pictures, Music, Videos
- Computer: local drives
- Trash with item count
- Bookmarks
"""

from pathlib import Path
import os

from PyQt6.QtCore import QTimer, Qt, pyqtSignal, QRect, QSize
from PyQt6.QtGui import QIcon, QPainter, QPalette
from PyQt6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
    QPushButton, QStyle, QStyleOptionTab, QTabBar, QTabWidget, QVBoxLayout, QWidget
)

from lfmapp.core.paths import HOME_DIR
from lfmapp.core.xdg import get_xdg_user_dirs
from lfmapp.services.network_service import discover_network_locations
from lfmapp.ui.icons import app_icon


class _SidebarTabBar(QTabBar):
    """Compact icon-first tab bar with tooltips."""

    def tabSizeHint(self, index):
        return QSize(30, 30)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        for index in range(self.count()):
            option = QStyleOptionTab()
            self.initStyleOption(option, index)
            rect = self.tabRect(index)
            is_active = index == self.currentIndex()

            fill = option.palette.color(QPalette.ColorRole.Base if is_active else QPalette.ColorRole.Window)
            border = option.palette.color(QPalette.ColorRole.Mid)
            text_color = option.palette.color(QPalette.ColorRole.WindowText)
            active_accent = option.palette.color(QPalette.ColorRole.Highlight)

            painter.save()
            painter.setPen(border)
            painter.setBrush(fill)
            painter.drawRoundedRect(rect.adjusted(1, 2, -1, -1), 6, 6)

            if is_active:
                painter.fillRect(rect.adjusted(6, rect.height() - 4, -6, -1), active_accent)

            icon = self.tabIcon(index)
            icon_size = 18
            icon_y = 7 if is_active else (rect.height() - icon_size) // 2
            icon_rect = rect.adjusted(0, icon_y, 0, 0)
            icon.paint(
                painter,
                QRect(rect.center().x() - icon_size // 2, icon_rect.top(), icon_size, icon_size),
            )
            painter.restore()


class Sidebar(QWidget):
    """Sidebar with quick access, known folders, computer, trash, and bookmarks."""

    itemActivated = pyqtSignal(QListWidgetItem)

    def __init__(self, bookmarks=None, parent=None, lazy_network=True, config=None):
        super().__init__(parent)
        self.setObjectName("sidebar")
        # Resizable sidebar (Phase 14.3): min icon rail ~48 px, default ~170 px,
        # max ~320 px. Collapsible by dragging or with the View toggle / F9.
        self.setMinimumWidth(48)
        self.setMaximumWidth(320)
        self._bookmarks = list(bookmarks or [])
        self._frequent_folders = []
        self._lazy_network = lazy_network
        self._config = config
        # Single-click activation for Quick Access items (enabled by default).
        # Can be toggled in Tools > Preferences > Behavior.
        self._single_click = bool(
            config.data.get("open_items_with_single_click", True)
            if config is not None
            else True
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.tab_widget = QTabWidget(self)
        self.tab_widget.setDocumentMode(True)
        self.tab_widget.setTabBar(_SidebarTabBar(self.tab_widget))
        self.tab_widget.setTabPosition(QTabWidget.TabPosition.North)
        self.tab_widget.setMovable(False)
        self.tab_widget.tabBar().setExpanding(False)
        self.tab_widget.tabBar().setDrawBase(False)

        self.quick_list = self._create_section_list()
        self.computer_list = self._create_section_list()
        self.network_list = self._create_section_list()
        self.bookmark_list = self._create_section_list()
        self.recent_list = self._create_section_list()

        self.quick_title = self._create_section_title(self.tr("Quick Access"))
        self.computer_title = self._create_section_title(self.tr("This Computer"))
        self.network_title = self._create_section_title(self.tr("Network"))
        self.bookmark_title = self._create_section_title(self.tr("Bookmarks"))
        self.recent_title = self._create_section_title(self.tr("Recent"))

        self._add_tab(self.quick_list, self.quick_title, self.tr("Quick Access"), app_icon("user-bookmarks", "emblem-favorite", "bookmark-new"))
        self._add_tab(self.computer_list, self.computer_title, self.tr("This Computer"), app_icon("computer", "drive-harddisk", "computer-symbolic"))
        self._add_tab(self.network_list, self.network_title, self.tr("Network"), app_icon("network-workgroup", "network-server", "folder-remote"))
        self._add_tab(self.bookmark_list, self.bookmark_title, self.tr("Bookmarks"), app_icon("bookmarks", "folder-bookmarks", "bookmark-new"))
        self._add_tab(self.recent_list, self.recent_title, self.tr("Recent"), app_icon("document-open-recent", "folder-recent", "view-history"))

        self.tab_widget.currentChanged.connect(self._on_tab_changed)
        layout.addWidget(self.tab_widget)
        self._apply_sidebar_style()
        self._on_tab_changed(self.tab_widget.currentIndex())

        # ── Operations toolbar (Phase 14 Part 1) ──────────────────
        self._build_operations_toolbar(layout)

        self.populate()

    def _create_section_list(self) -> QListWidget:
        section_list = QListWidget()
        section_list.setAlternatingRowColors(True)
        section_list.setFrameShape(QFrame.Shape.NoFrame)
        section_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        section_list.setUniformItemSizes(True)
        section_list.setIconSize(QSize(16, 16))
        # Single-click vs double-click activation, per Preferences > Behavior.
        if self._single_click:
            section_list.itemClicked.connect(self._on_item_activated)
        else:
            section_list.itemDoubleClicked.connect(self._on_item_activated)
        # itemActivated (Enter / Space on keyboard) always triggers activation.
        section_list.itemActivated.connect(self._on_item_activated)
        return section_list

    def _create_section_title(self, title: str) -> QLabel:
        label = QLabel(title, self)
        label.setObjectName("sidebarSectionTitle")
        label.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
        # The label is kept only to stake an accessible name on the list; it is
        # NOT added to any layout and MUST stay hidden, otherwise its text
        # paints over the sidebar tab icons (B1).
        label.hide()
        return label

    def _create_tab_page(self, title_label: QLabel, section_list: QListWidget) -> QWidget:
        page = QWidget(self)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        # The section title label is intentionally NOT added to the layout:
        # the tab bar already carries the section name (e.g. "Quick Access"),
        # so a second title row would waste vertical space.  The label is
        # kept only to stake an accessible name on the list.
        layout.addWidget(section_list)
        return page

    def _add_tab(self, section_list: QListWidget, title_label: QLabel, title: str, icon: QIcon):
        page = self._create_tab_page(title_label, section_list)
        # Icon-only tabs: no visible text (text overlaps the icon in Breeze/
        # Adwaita).  Keep the title as tooltip and accessible name.
        index = self.tab_widget.addTab(page, icon, "")
        self.tab_widget.tabBar().setTabToolTip(index, title)
        self.tab_widget.tabBar().setTabText(index, "")
        # Accessibility: the tab bar paints icons only; the list name is the
        # accessible name read by assistive tech.  Also name the list, the
        # section heading and the tab bar container.
        self.tab_widget.tabBar().setAccessibleName(self.tr("Sidebar sections"))
        section_list.setAccessibleName(title)
        title_label.setAccessibleName(title)
        page.setAccessibleName(title)

    def _on_tab_changed(self, index: int):
        self.tab_widget.tabBar().update()
        self.tab_widget.tabBar().updateGeometry()

    # ── Operations toolbar (Phase 14 Part 1) ──────────────────

    def _build_operations_toolbar(self, layout):
        """Build the file operations toolbar for the sidebar.

        Contains: Cut, Copy, Paste, Rename, Delete — icon-only buttons that
        are enabled/disabled based on the current selection and clipboard
        state. Placed between the sidebar tab strip and the section lists.
        """
        toolbar = QHBoxLayout()
        toolbar.setContentsMargins(4, 4, 4, 4)
        toolbar.setSpacing(4)

        self._ops_cut_btn = QPushButton(app_icon("edit-cut", "edit-cut"), "", self)
        self._ops_cut_btn.setToolTip(self.tr("Cut (Ctrl+X)"))
        self._ops_cut_btn.setEnabled(False)
        self._ops_cut_btn.setFixedSize(24, 24)
        self._ops_cut_btn.setIconSize(QSize(16, 16))
        self._ops_cut_btn.setFlat(True)
        toolbar.addWidget(self._ops_cut_btn)

        self._ops_copy_btn = QPushButton(app_icon("edit-copy", "edit-copy"), "", self)
        self._ops_copy_btn.setToolTip(self.tr("Copy (Ctrl+C)"))
        self._ops_copy_btn.setEnabled(False)
        self._ops_copy_btn.setFixedSize(24, 24)
        self._ops_copy_btn.setIconSize(QSize(16, 16))
        self._ops_copy_btn.setFlat(True)
        toolbar.addWidget(self._ops_copy_btn)

        self._ops_paste_btn = QPushButton(app_icon("edit-paste", "edit-paste"), "", self)
        self._ops_paste_btn.setToolTip(self.tr("Paste (Ctrl+V)"))
        self._ops_paste_btn.setEnabled(False)
        self._ops_paste_btn.setFixedSize(24, 24)
        self._ops_paste_btn.setIconSize(QSize(16, 16))
        self._ops_paste_btn.setFlat(True)
        toolbar.addWidget(self._ops_paste_btn)

        self._ops_rename_btn = QPushButton(app_icon("edit-rename", "edit-rename"), "", self)
        self._ops_rename_btn.setToolTip(self.tr("Rename (F2)"))
        self._ops_rename_btn.setEnabled(False)
        self._ops_rename_btn.setFixedSize(24, 24)
        self._ops_rename_btn.setIconSize(QSize(16, 16))
        self._ops_rename_btn.setFlat(True)
        toolbar.addWidget(self._ops_rename_btn)

        self._ops_delete_btn = QPushButton(app_icon("edit-delete", "edit-delete"), "", self)
        self._ops_delete_btn.setToolTip(self.tr("Delete"))
        self._ops_delete_btn.setEnabled(False)
        self._ops_delete_btn.setFixedSize(24, 24)
        self._ops_delete_btn.setIconSize(QSize(16, 16))
        self._ops_delete_btn.setFlat(True)
        toolbar.addWidget(self._ops_delete_btn)

        toolbar.addStretch()

        toolbar_widget = QWidget(self)
        toolbar_widget.setLayout(toolbar)
        layout.addWidget(toolbar_widget)

        # Separator below operations toolbar
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setFrameShadow(QFrame.Shadow.Plain)
        sep.setFixedHeight(1)
        sep.setStyleSheet("QFrame { color: palette(mid); margin: 4px 0; }")
        layout.addWidget(sep)

    def update_operations_toolbar(self):
        """Update the enabled state of the sidebar operation buttons based on
        the current selection and clipboard state."""
        selected = self._current_selected_paths()
        has_selection = len(selected) > 0

        # Cut: enabled when something is selected
        self._ops_cut_btn.setEnabled(has_selection)

        # Copy: enabled when something is selected
        self._ops_copy_btn.setEnabled(has_selection)

        # Paste: enabled when clipboard has file data and destination is writable
        self._ops_paste_btn.setEnabled(self._can_paste())

        # Rename: enabled when exactly one item is selected
        self._ops_rename_btn.setEnabled(len(selected) == 1)

        # Delete: enabled when something is selected
        self._ops_delete_btn.setEnabled(has_selection)

    def _current_selected_paths(self) -> list:
        """Return the currently selected paths from the workspace."""
        # Walk up the parent chain to find the MainWindow (which has .workspace).
        obj = self
        while obj is not None:
            workspace = getattr(obj, "workspace", None)
            if workspace is not None:
                return list(workspace.selected_paths())
            obj = obj.parent()
        return []

    def _can_paste(self) -> bool:
        """Return True if paste is possible (clipboard has file data, destination writable)."""
        from PyQt6.QtWidgets import QApplication
        clipboard = QApplication.clipboard()
        if clipboard is None:
            return False
        mime = clipboard.mimeData()
        if mime is None:
            return False
        if not mime.hasUrls():
            return False
        urls = mime.urls()
        if not urls:
            return False
        # Check if the destination is writable
        dest = self._current_destination()
        if not dest:
            return False
        try:
            return dest.exists() and dest.is_dir() and os.access(dest, os.W_OK)
        except OSError:
            return False

    def _current_destination(self) -> Path | None:
        """Return the current destination folder for paste operations."""
        obj = self
        while obj is not None:
            workspace = getattr(obj, "workspace", None)
            if workspace is not None:
                return workspace.current_path()
            obj = obj.parent()
        return None

    def _apply_sidebar_style(self):
        self.tab_widget.setStyleSheet(
            """
            QTabWidget::pane {
                border: 1px solid palette(mid);
                border-top: none;
                background: palette(base);
            }
            QTabWidget::tab-bar {
                alignment: left;
            }
            QLabel#sidebarSectionTitle {
                padding: 6px 8px 2px 8px;
                color: palette(window-text);
                font-weight: 600;
            }
            QListWidget {
                border: none;
                background: palette(base);
                padding: 0;
            }
            QListWidget::item {
                padding: 0px 4px;
                min-height: 22px;
                max-height: 24px;
            }
            QListWidget::item:selected {
                background: palette(highlight);
                color: palette(highlighted-text);
                border-radius: 4px;
            }
            """
        )

    def _on_item_activated(self, item):
        if item is not None:
            self.itemActivated.emit(item)

    def set_single_click(self, enabled: bool):
        """Reconnect section lists to single-click or double-click activation.

        Called when the user toggles "Single click to open items" in
        Tools > Preferences > Behavior.  itemActivated (Enter / Space) is
        always kept for keyboard accessibility.
        """
        if self._single_click == enabled:
            return
        self._single_click = enabled
        for section_list in (
            self.quick_list,
            self.computer_list,
            self.network_list,
            self.bookmark_list,
            self.recent_list,
        ):
            try:
                section_list.itemClicked.disconnect(self._on_item_activated)
            except TypeError:
                pass
            try:
                section_list.itemDoubleClicked.disconnect(self._on_item_activated)
            except TypeError:
                pass
            if enabled:
                section_list.itemClicked.connect(self._on_item_activated)
            else:
                section_list.itemDoubleClicked.connect(self._on_item_activated)

    def populate(self):
        """Populate all sidebar sections."""
        self._populate_quick_access()
        self._populate_recent_locations()
        self._populate_computer()
        if self._lazy_network:
            self._populate_network_placeholder()
            QTimer.singleShot(0, self.refresh_network_locations)
        else:
            self._populate_network_locations()
        self._populate_bookmarks()

    def _populate_quick_access(self):
        """Populate Quick Access from the FreeDesktop XDG user directories spec."""
        self.quick_list.clear()
        style = self.quick_list.style()

        items = [
            (self.tr("Home"), str(HOME_DIR), QStyle.StandardPixmap.SP_DirHomeIcon),
        ]

        # Follow the FreeDesktop XDG User Directories specification so localized
        # or user-customized folders are shown correctly on any Linux desktop.
        xdg_dirs = get_xdg_user_dirs()
        for key, label in (
            ("desktop", self.tr("Desktop")),
            ("downloads", self.tr("Downloads")),
            ("documents", self.tr("Documents")),
            ("music", self.tr("Music")),
            ("pictures", self.tr("Pictures")),
            ("videos", self.tr("Videos")),
        ):
            path = xdg_dirs.get(key)
            if path is not None:
                items.append((label, str(path), QStyle.StandardPixmap.SP_DirIcon))

        seen_paths = set()
        for label, path, icon in items:
            item = QListWidgetItem(style.standardIcon(icon), label)
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(path)
            self.quick_list.addItem(item)
            seen_paths.add(path)

        pinned_items = []
        for bookmark in self._bookmarks:
            if not self._bookmark_is_pinned(bookmark):
                continue
            path = self._bookmark_path(bookmark)
            if not path or path in seen_paths:
                continue
            folder = Path(path)
            if not folder.exists() or not folder.is_dir():
                continue
            pinned_items.append((self._bookmark_label(bookmark), path))
            seen_paths.add(path)

        if pinned_items:
            header = QListWidgetItem(self.tr("Pinned"))
            header.setFlags(header.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            self.quick_list.addItem(header)
            for label, path in pinned_items:
                item = QListWidgetItem(
                    style.standardIcon(QStyle.StandardPixmap.SP_DirIcon),
                    label,
                )
                item.setData(Qt.ItemDataRole.UserRole, path)
                item.setToolTip(path)
                self.quick_list.addItem(item)

        frequent_items = []
        for path in self._frequent_folders:
            folder = Path(path)
            if str(folder) in seen_paths or not folder.exists() or not folder.is_dir():
                continue
            frequent_items.append(folder)
            seen_paths.add(str(folder))

        if frequent_items:
            header = QListWidgetItem(self.tr("Frequent"))
            header.setFlags(header.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            self.quick_list.addItem(header)
            for folder in frequent_items:
                item = QListWidgetItem(
                    style.standardIcon(QStyle.StandardPixmap.SP_DirIcon),
                    folder.name or str(folder),
                )
                item.setData(Qt.ItemDataRole.UserRole, str(folder))
                item.setToolTip(str(folder))
                self.quick_list.addItem(item)

    def _populate_computer(self):
        """Populate Computer section with home, root filesystem, drives, and trash."""
        self.computer_list.clear()
        style = self.computer_list.style()

        home_item = QListWidgetItem(
            style.standardIcon(QStyle.StandardPixmap.SP_DirHomeIcon),
            self.tr("Home")
        )
        home_item.setData(Qt.ItemDataRole.UserRole, str(HOME_DIR))
        home_item.setToolTip(str(HOME_DIR))
        self.computer_list.addItem(home_item)

        # Root filesystem
        root_item = QListWidgetItem(
            style.standardIcon(QStyle.StandardPixmap.SP_DriveHDIcon),
            self.tr("File System")
        )
        root_item.setData(Qt.ItemDataRole.UserRole, "/")
        root_item.setToolTip("/")
        self.computer_list.addItem(root_item)

        # Detect mounted drives under /media and /mnt
        for mount_base in [Path("/media"), Path("/mnt")]:
            if mount_base.exists():
                try:
                    for user_dir in mount_base.iterdir():
                        if user_dir.is_dir():
                            for drive in user_dir.iterdir():
                                if drive.is_dir() and drive.name not in (".", ".."):
                                    drive_item = QListWidgetItem(
                                        style.standardIcon(QStyle.StandardPixmap.SP_DriveHDIcon),
                                        drive.name
                                    )
                                    drive_item.setData(Qt.ItemDataRole.UserRole, str(drive))
                                    drive_item.setToolTip(str(drive))
                                    self.computer_list.addItem(drive_item)
                except PermissionError:
                    pass

        # Trash
        trash_item = QListWidgetItem(
            style.standardIcon(QStyle.StandardPixmap.SP_TrashIcon),
            self.tr("Trash")
        )
        trash_path = str(HOME_DIR / ".local" / "share" / "Trash" / "files")
        trash_item.setData(Qt.ItemDataRole.UserRole, trash_path)
        trash_item.setToolTip(self.tr("Trash"))
        self.computer_list.addItem(trash_item)

    def _populate_network_locations(self):
        """Populate network section with mounted GVFS shares."""
        self.network_list.clear()
        style = self.network_list.style()
        network_icon = getattr(QStyle.StandardPixmap, "SP_DriveNetIcon", QStyle.StandardPixmap.SP_DriveHDIcon)
        mounts = discover_network_locations()

        if not mounts:
            empty = QListWidgetItem(
                style.standardIcon(QStyle.StandardPixmap.SP_DirIcon),
                self.tr("No network shares mounted"),
            )
            empty.setFlags(empty.flags() & ~Qt.ItemFlag.ItemIsSelectable)
            self.network_list.addItem(empty)
            return

        for path in mounts:
            label = Path(path).name or str(path)
            item = QListWidgetItem(style.standardIcon(network_icon), label)
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(str(path))
            self.network_list.addItem(item)

    def _populate_network_placeholder(self):
        """Show a temporary network row until deferred discovery runs."""
        self.network_list.clear()
        item = QListWidgetItem(
            self.network_list.style().standardIcon(QStyle.StandardPixmap.SP_DirIcon),
            self.tr("Loading network locations..."),
        )
        item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsSelectable)
        self.network_list.addItem(item)

    def refresh_network_locations(self):
        """Refresh network locations after the sidebar is visible."""
        self._populate_network_locations()

    def _populate_bookmarks(self):
        """Populate bookmarks section."""
        self.bookmark_list.clear()
        style = self.bookmark_list.style()

        for bookmark in self._bookmarks:
            path = self._bookmark_path(bookmark)
            if not path:
                continue
            name = self._bookmark_label(bookmark)
            item = QListWidgetItem(
                style.standardIcon(QStyle.StandardPixmap.SP_DirIcon),
                name
            )
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(path)
            self.bookmark_list.addItem(item)

    def _populate_recent_locations(self):
        """Populate recent locations section."""
        self.recent_list.clear()
        style = self.recent_list.style()
        for path in getattr(self, "_recent_locations", []):
            item = QListWidgetItem(style.standardIcon(QStyle.StandardPixmap.SP_DirIcon), Path(path).name or path)
            item.setData(Qt.ItemDataRole.UserRole, path)
            item.setToolTip(path)
            self.recent_list.addItem(item)

    def set_bookmarks(self, bookmarks):
        """Update bookmarks list."""
        self._bookmarks = list(bookmarks or [])
        self._populate_quick_access()
        self._populate_bookmarks()

    @staticmethod
    def _bookmark_path(bookmark):
        if isinstance(bookmark, dict):
            return bookmark.get("path")
        return str(bookmark) if bookmark else None

    @staticmethod
    def _bookmark_label(bookmark):
        if isinstance(bookmark, dict):
            path = bookmark.get("path", "")
            return bookmark.get("label") or Path(path).name or path
        path = str(bookmark)
        return Path(path).name or path

    @staticmethod
    def _bookmark_is_pinned(bookmark):
        return isinstance(bookmark, dict) and bool(bookmark.get("pinned", False))

    def set_recent_locations(self, recent_locations):
        """Update recent locations section."""
        self._recent_locations = list(recent_locations or [])
        self._populate_recent_locations()

    def set_frequent_folders(self, frequent_folders):
        """Update frequent folders shown in Quick Access."""
        self._frequent_folders = list(frequent_folders or [])
        self._populate_quick_access()

    def update_trash_count(self, count: int):
        """Update trash display with item count."""
        trash_path = str(HOME_DIR / ".local" / "share" / "Trash" / "files")
        for i in range(self.computer_list.count()):
            item = self.computer_list.item(i)
            if item.data(Qt.ItemDataRole.UserRole) == trash_path:
                item.setText(
                    self.tr("Trash ({count})").format(count=count)
                    if count > 0
                    else self.tr("Trash")
                )
                break
