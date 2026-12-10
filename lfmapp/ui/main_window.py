"""Main window for linux-file-manager.

Implements the full main window with:
- Navigation toolbar (Back, Forward, Up, Home)
- Editable path bar
- Search bar
- Sidebar with Quick Access, Computer, Bookmarks
- Workspace with file listing
- Preview panel (toggleable)
- Status bar with item count, selection size, disk space
- Full keyboard shortcuts
- Context menus with archive extraction and tagging
"""

import os
from pathlib import Path

from PyQt6.QtWidgets import QApplication, QLineEdit, QMainWindow, QTabBar, QTreeView

from lfmapp.core.config import Config
from lfmapp.actions import ActionRegistry
from lfmapp.actions.catalog import build_core_registry, with_callbacks
from lfmapp.controllers import AppState, NavigationController, SearchController, ShortcutMap, ViewController
from lfmapp.services import (
    BookmarkService,
    SearchFilters,
    BackgroundOperationQueue,
    OperationHistory,
    TerminalService,
)
from lfmapp.services import ArchiveToolService, CopyToolService
from lfmapp.services.textindex_service import TextIndexService
from lfmapp.ui.breadcrumb import BreadcrumbPathBar
from lfmapp.ui.icons import application_icon
from lfmapp.ui.preview_panel import PreviewPanel
from lfmapp.ui.context_menu_mixin import ContextMenuMixin
from lfmapp.ui.transfer_actions_mixin import TransferActionsMixin
from lfmapp.ui.history_actions_mixin import HistoryActionsMixin
from lfmapp.ui.search_actions_mixin import SearchActionsMixin
from lfmapp.ui.menu_bar_mixin import MenuBarMixin
from lfmapp.ui.toolbar_mixin import ToolbarMixin
from lfmapp.ui.operation_center_mixin import OperationCenterMixin
from lfmapp.ui.file_actions_mixin import FileActionsMixin
from lfmapp.ui.palette_actions import PaletteActionsMixin
from lfmapp.ui.settings_controller import SettingsController
from lfmapp.ui.sidebar import Sidebar
from lfmapp.ui.workspace import Workspace, ViewMode
from lfmapp.ui.central_status_mixin import CentralWidgetStatusBarMixin
from lfmapp.ui.tabs_navigation_mixin import TabsNavigationMixin
from lfmapp.ui.view_controls_mixin import ViewControlsMixin
from lfmapp.ui.archive_tag_vault_mixin import ArchiveTagVaultMixin
from lfmapp.ui.notifications_mixin import NotificationsMixin
from lfmapp.ui.density import density_for_window, tokens_for
from lfmapp.ui.responsive import ResponsiveController


class MainWindow(PaletteActionsMixin, NotificationsMixin, ContextMenuMixin, FileActionsMixin, TransferActionsMixin, OperationCenterMixin, HistoryActionsMixin, SearchActionsMixin, MenuBarMixin, ToolbarMixin, CentralWidgetStatusBarMixin, TabsNavigationMixin, ViewControlsMixin, ArchiveTagVaultMixin, QMainWindow):
    def __init__(self, config: Config | None = None):
        super().__init__()
        self.setWindowTitle("linux-file-manager")
        self.config = config or Config()
        self.setWindowIcon(application_icon(self.config))
        self.terminal_service = TerminalService(self.config)
        self.archive_service = ArchiveToolService(self.config)
        self.copy_tool_service = CopyToolService(self.config)
        self.settings_controller = SettingsController(self)
        self._apply_window_size_from_config()
        self.bookmark_service = BookmarkService(
            bookmarks_file=self.config.file_path.parent / "bookmarks.json"
        )
        self._tag_service = None
        self._vault_service = None
        self._tag_db_file = self.config.file_path.parent / "tags.db"
        self.navigation = NavigationController()
        self.view_controller = ViewController(self.config)
        self.app_state = AppState()
        self._tabs = []
        self._active_tab_index = -1
        self._clipboard_paths: list[Path] = []
        self._clipboard_structure: list[tuple] = []  # (path, relative_parent)
        self._clipboard_mode = None  # "copy" or "cut"
        self._current_search_results = []
        self._active_search_filters = SearchFilters()
        self._search_controller = None  # built lazily in _build_search_controller
        self._text_index_service = None
        self._indexer_service = None
        self.operation_history = OperationHistory()
        self._operation_queue = BackgroundOperationQueue(max_concurrent=1, parent=self)
        self._operation_queue.operation_started.connect(self._on_queued_worker_started)
        self._history_replaying = False

        startup_path = self._startup_path()

        # --- UI Components ---
        self.sidebar = Sidebar(self.bookmark_service.bookmarks, config=self.config)
        self.sidebar.set_recent_locations(self.config.recent_locations)
        self.sidebar.set_frequent_folders(self.config.frequent_folders())
        self.sidebar.itemActivated.connect(self.on_sidebar_item_activated)

        # Wire up sidebar operation toolbar buttons
        self.sidebar._ops_cut_btn.clicked.connect(self.cut_selected)
        self.sidebar._ops_copy_btn.clicked.connect(self.copy_selected)
        self.sidebar._ops_paste_btn.clicked.connect(self.paste_from_clipboard)
        self.sidebar._ops_rename_btn.clicked.connect(self.rename_selected)
        self.sidebar._ops_delete_btn.clicked.connect(self.delete_selected)

        self.workspace = Workspace(initial_path=startup_path, config=self.config)
        self.workspace.set_icon_grid_size(self.config.icon_grid_size)
        self.workspace.model.show_selection_checkboxes = self.config.selection_checkboxes
        self.workspace.model.show_extensions = self.config.show_file_extensions
        self.apply_hidden_files_visibility(self.config.show_hidden_files)
        self.workspace.model.dataChanged.connect(self.on_model_data_changed)
        self.workspace.model.fileRenamed.connect(self.on_file_renamed)
        self.workspace.doubleClicked.connect(self.on_workspace_double_clicked)
        self.workspace.flatEntryActivated.connect(self.on_flat_entry_activated)
        self.workspace.flatScanFinished.connect(self.on_flat_scan_finished)
        self.workspace.selectionChanged.connect(self.on_selection_changed)
        self.workspace.customContextMenuRequested.connect(self.open_context_menu)
        self.workspace.filesDropped.connect(self.on_files_dropped)
        self.workspace.spacePressed.connect(self.toggle_checked_for_current)
        self._setup_highlighting()
        self._drop_workers = []
        self._trash_worker_operations = {}
        self._operation_batches = {}
        self._sort_column_actions = {}
        self._sort_order_actions = {}
        self._group_actions = {}
        self._icon_grid_actions = {}
        self._action_groups = []
        self._command_actions = []
        self._command_action_by_action = {}
        self._command_action_keys = set()
        # Fase 1.2: central action registry with stable ids.
        self.action_registry = ActionRegistry()
        self._registry_action_actions: dict[str, object] = {}
        # Fase 4.2: single source of truth for commands and their shortcuts.
        self.shortcut_map = ShortcutMap()
        self.recent_files_menu = None
        # Track active background workers for aggregated progress
        self._active_workers = []
        self._worker_progress = {}
        # Non-modal Operation Center state (Phase 2.2)
        self._job_states = {}
        self._job_rows = {}
        self._retry_factories = {}
        self._current_file = None
        self._worker_labels = {}
        self.workspace.setDragEnabled(True)
        self.workspace.setAcceptDrops(True)
        self.workspace.setDropIndicatorShown(True)
        self.workspace.setDragDropMode(QTreeView.DragDropMode.DragDrop)

        self.preview = PreviewPanel()

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText(self.tr("Search current folder..."))
        self.search_edit.setAccessibleName(self.tr("Search inside this folder"))
        self.search_edit.returnPressed.connect(self.on_search_requested)

        self.breadcrumb = BreadcrumbPathBar()
        self.breadcrumb.path_activated.connect(self.go_to)
        # Apply the saved address-bar style (breadcrumbs / text_field).
        self.breadcrumb.set_style(self.config.address_bar_style)

        self.tabbar = QTabBar()
        self.tabbar.setDocumentMode(True)
        self.tabbar.setExpanding(False)  # tabs sized to text, not stretched
        self.tabbar.setMaximumHeight(26)
        self.tabbar.setMovable(False)
        self.tabbar.setTabsClosable(True)
        self.tabbar.currentChanged.connect(self.on_tab_changed)
        self.tabbar.tabCloseRequested.connect(self.close_tab)

        self.build_toolbar()
        self.build_menu_bar()
        self.build_central_widget()
        self.sidebar.setVisible(self.config.sidebar_visible)
        self.preview.setVisible(self.config.preview_visible)
        self.build_statusbar()
        self.update_view_persistence_indicator()
        self.setup_shortcuts()
        self.apply_toolbar_preferences()
        self.apply_workspace_preferences()
        self.apply_title_preferences()

        # Responsive controller (Phase 14 B3): driven by window size, with
        # hysteresis so it does not flicker.
        screen = QApplication.primaryScreen()
        size = screen.size() if screen is not None else self.size()
        self.responsive = ResponsiveController(
            self.size().width(), self.size().height(),
            size.width(), size.height(),
        )
        self._responsive_applied = False

        # Compact density (Phase 14.1): resolve from window/screen size and
        # apply to the file views so compact rows/icons are actually rendered.
        density_name = density_for_window(
            self.size().width(),
            self.size().height(),
            size.width(),
            size.height(),
        )
        self.workspace.apply_density(tokens_for(density_name))

        self.new_tab(startup_path)
        self._init_core_action_registry()
        self.refresh_registry_enablement()
        self._search_controller = self._build_search_controller()

    # ─── Responsive & window chrome (Phase 14) ───────────────

    def resizeEvent(self, event):
        """React to window resizes via the responsive controller."""
        super().resizeEvent(event)
        r = self.responsive
        state = r.update(self.size().width(), self.size().height())
        if state is None:
            return
        self._apply_responsive_state(state)

    def showEvent(self, event):
        """React to window being shown; emit layout diagnostics if requested."""
        super().showEvent(event)
        if os.environ.get("LFM_DEBUG_LAYOUT") == "1":
            QApplication.processEvents()
            self._dump_layout_diagnostics()

    def _dump_layout_diagnostics(self):
        """Print real rendered geometry for each chrome element.

        Intended for the user to paste back when reporting theme/size
        discrepancies.  Also reachable via Help > Copy layout diagnostics.
        """
        lines = []
        lines.append(f"style={QApplication.style().objectName()}")
        lines.append(f"view_mode={self.workspace.view_mode().value}")
        lines.append(f"window_size={self.size().width()}x{self.size().height()}")
        mb = self.menuBar()
        lines.append(f"menu_bar_height={mb.height()}")
        from PyQt6.QtWidgets import QToolBar
        for tb in self.findChildren(QToolBar):
            lines.append(f"toolbar_height({tb.windowTitle()!r})={tb.height()}")
        lines.append(f"tab_bar_visible={self.tabbar.isVisible()}")
        if self.tabbar.isVisible():
            lines.append(f"tab_bar_height={self.tabbar.height()}")
        sb = self.sel_copy_action if hasattr(self, "sel_copy_action") else None
        lines.append(f"selection_actions_visible={sb is not None and sb.isVisible()}")
        statusbar = self.statusBar()
        lines.append(f"status_bar_height={statusbar.height()}")
        sv = self.workspace.sidebar if hasattr(self.workspace, "sidebar") else None
        # first sidebar row height
        if hasattr(self, "sidebar") and self.sidebar.quick_list.count() > 0:
            first = self.sidebar.quick_list.item(0)
            if first is not None:
                rect = self.sidebar.quick_list.visualItemRect(first)
                lines.append(f"sidebar_row_height={rect.height()}")
        view = self.workspace.details_view
        model = view.model()
        idx = model.index(str(self.workspace.current_path()))
        if idx.isValid() and model.rowCount(idx) > 0:
            first_idx = model.index(0, 0, idx)
            rect = view.visualRect(first_idx)
            lines.append(f"list_row_height={rect.height()}")
        # totals
        chrome = mb.height()
        for tb in self.findChildren(QToolBar):
            chrome += tb.height()
        if self.tabbar.isVisible():
            chrome += self.tabbar.height()
        chrome += statusbar.height()
        lines.append(f"total_chrome={chrome}")
        print("\n=== LFM layout diagnostics ===")
        for line in lines:
            print(line)
        print("==============================\n")

    def copy_layout_diagnostics(self):
        """Copy layout diagnostics to the clipboard (Help menu action)."""
        from PyQt6.QtWidgets import QApplication as _QApp
        _QApp.processEvents()
        # Build the same text as _dump_layout_diagnostics and set clipboard.
        lines = []
        lines.append(f"style={QApplication.style().objectName()}")
        lines.append(f"view_mode={self.workspace.view_mode().value}")
        lines.append(f"window_size={self.size().width()}x{self.size().height()}")
        mb = self.menuBar()
        lines.append(f"menu_bar_height={mb.height()}")
        from PyQt6.QtWidgets import QToolBar
        for tb in self.findChildren(QToolBar):
            lines.append(f"toolbar_height({tb.windowTitle()!r})={tb.height()}")
        lines.append(f"tab_bar_visible={self.tabbar.isVisible()}")
        if self.tabbar.isVisible():
            lines.append(f"tab_bar_height={self.tabbar.height()}")
        sb = self.sel_copy_action if hasattr(self, "sel_copy_action") else None
        lines.append(f"selection_actions_visible={sb is not None and sb.isVisible()}")
        statusbar = self.statusBar()
        lines.append(f"status_bar_height={statusbar.height()}")
        if hasattr(self, "sidebar") and self.sidebar.quick_list.count() > 0:
            first = self.sidebar.quick_list.item(0)
            if first is not None:
                rect = self.sidebar.quick_list.visualItemRect(first)
                lines.append(f"sidebar_row_height={rect.height()}")
        view = self.workspace.details_view
        model = view.model()
        idx = model.index(str(self.workspace.current_path()))
        if idx.isValid() and model.rowCount(idx) > 0:
            first_idx = model.index(0, 0, idx)
            rect = view.visualRect(first_idx)
            lines.append(f"list_row_height={rect.height()}")
        chrome = mb.height()
        for tb in self.findChildren(QToolBar):
            chrome += tb.height()
        if self.tabbar.isVisible():
            chrome += self.tabbar.height()
        chrome += statusbar.height()
        lines.append(f"total_chrome={chrome}")
        text = "\n".join(lines)
        cb = QApplication.clipboard()
        cb.setText(text)
        self.statusBar().showMessage("Layout diagnostics copied to clipboard", 3000)

    def _apply_responsive_state(self, state):
        """Apply a responsive state to the visible chrome."""
        # Sidebar
        if state.sidebar_icon_only:
            self.sidebar.setMinimumWidth(48)
            self.sidebar.setMaximumWidth(64)
        else:
            self.sidebar.setMinimumWidth(48)
            self.sidebar.setMaximumWidth(320)
        # Preview auto-hide on narrow windows (without overwriting user pref)
        if state.preview_auto_hidden and not self.config.preview_visible:
            self.preview.hide()
        # Search field must always remain visible (fixed width, never hidden
        # by responsive collapsing).
        self.search_edit.setVisible(True)
        # Force compact density on small heights
        # (density tokens are consumed by the widgets; placeholder here)
        self._responsive_applied = True

    def _toggle_menu_bar(self):
        """Hide/show the menu bar (Ctrl+M)."""
        menu_bar = self.menuBar()
        menu_bar.setVisible(not menu_bar.isVisible())

    def _build_search_controller(self) -> SearchController:
        """Create the search lifecycle controller wired to real services."""
        return SearchController(
            text_index_enabled_provider=lambda: bool(self.config.text_index_enabled),
            index_search=lambda query, root: [
                Path(p) for p in self.text_index_service.search(query, root)
            ],
        )

    def _init_core_action_registry(self):
        """Populate the central ActionRegistry with the core vocabulary.

        Fase 1.2: menus, toolbars and the palette already register the same
        commands through _register_command_action(); this registry adds the
        stable-id view of the core commands (callbacks bound to the window)
        that surfaces can query for consistent enablement later.
        """
        self.action_registry = with_callbacks(
            build_core_registry(),
            {
                "nav.back": self.go_back,
                "nav.forward": self.go_forward,
                "nav.up": self.go_up,
                "nav.home": self.go_home,
                "nav.refresh": self.refresh_view,
                "clip.copy": self.copy_selected,
                "clip.cut": self.cut_selected,
                "clip.paste": self.paste_from_clipboard,
                "clip.copy_path": self.copy_path,
                "sel.all": self.select_all,
                "sel.none": self.deselect_all,
                "sel.invert": self.invert_selection,
                "file.new_folder": self.new_folder,
                "file.new_file": self.new_file,
                "file.rename": self.rename_selected,
                "file.trash": self.trash_selected,
                "file.delete": self.delete_selected,
                "hist.undo": self.undo_last_operation,
                "hist.redo": self.redo_last_operation,
                "win.preferences": self.show_preferences_dialog,
                "win.palette": self.show_command_palette,
                "win.new_tab": self.new_tab,
                "win.close_tab": self.close_current_tab,
                "win.close_window": self.close,
                "win.toggle_preview": self.toggle_preview,
                "win.toggle_sidebar": self.toggle_sidebar,
                "view.mode.icons": lambda: self.set_view_mode(ViewMode.ICON),
                "view.mode.list": lambda: self.set_view_mode(ViewMode.LIST),
                "view.mode.details": lambda: self.set_view_mode(ViewMode.DETAILS),
                "view.mode.compact": lambda: self.set_view_mode(ViewMode.COMPACT),
                "view.hidden": lambda checked=None: self.toggle_hidden_files(checked),
                "view.extensions": lambda checked=None: self.toggle_file_extensions(checked),
                "view.checkboxes": lambda checked=None: self.toggle_selection_checkboxes(checked),
                "view.remember": lambda checked=None: self.toggle_folder_view_persistence(checked),
            },
        )
        self._registry_action_actions = {
            "clip.copy": getattr(self, "copy_action", None),
            "clip.cut": getattr(self, "cut_action", None),
            "clip.paste": getattr(self, "paste_action", None),
            "clip.copy_path": None,
            "hist.undo": getattr(self, "undo_action", None),
            "hist.redo": getattr(self, "redo_action", None),
            "nav.back": getattr(self, "back_action", None),
            "nav.forward": getattr(self, "forward_action", None),
            "view.hidden": getattr(self, "hidden_files_action", None),
            "view.extensions": getattr(self, "file_extensions_action", None),
            "view.checkboxes": getattr(self, "selection_checkboxes_action", None),
            "view.remember": getattr(self, "remember_view_action", None),
        }

    def refresh_registry_enablement(self) -> None:
        """Apply the central ActionRegistry enablement to real QActions.

        Builds a context from live state (selection, clipboard, undo/redo) and
        lets the declarative predicates in the catalog decide enabled state.
        Surfaces whose enablement is intentionally managed elsewhere (e.g. the
        contextual toolbar) keep their own logic; this method covers the
        always-visible actions (Edit > Copy/Cut/Paste, Undo/Redo).
        """
        from lfmapp.actions.qt import apply_enablement

        selected = self.workspace.selected_paths() if hasattr(self, "workspace") else []
        context = {
            "selection_count": len(selected),
            "clipboard_mode": getattr(self, "_clipboard_mode", None),
            "can_undo": self.operation_history.can_undo() if hasattr(self, "operation_history") else False,
            "can_redo": self.operation_history.can_redo() if hasattr(self, "operation_history") else False,
        }
        actions = {
            action_id: action
            for action_id, action in self._registry_action_actions.items()
            if action is not None
        }
        apply_enablement(self.action_registry, actions, context)

    @property
    def text_index_service(self):
        if self._text_index_service is None:
            self._text_index_service = TextIndexService()
        return self._text_index_service

    @property
    def history(self) -> list[Path]:
        """Back/forward history of the active tab (delegates to controller)."""
        return list(self.navigation.history)

    @property
    def indexer_service(self):
        if self._indexer_service is None:
            from lfmapp.services import IndexerService

            self._indexer_service = IndexerService(self)
            self._indexer_service.connect_changed(self._on_indexer_changed)
        return self._indexer_service

    def _on_indexer_changed(self, path):
        try:
            p = Path(path)
            # For single-file changes prefer incremental indexing
            if p.exists() and p.is_file():
                thread = self.indexer_service.index_path(p)
                thread.finished.connect(lambda pstr: self.statusBar().showMessage(self.tr("Indexed: {p}").format(p=pstr), 3000))
                # ignore thread.error for now
            else:
                # Directory changed: do a shallow re-index
                thread = self.indexer_service.start_index(p, recursive=False)
                thread.progress.connect(lambda v: self.statusBar().showMessage(self.tr("Indexing... {p}%").format(p=v), 2000))
                thread.finished.connect(lambda count: self.statusBar().showMessage(self.tr("Indexed {count} items").format(count=count), 4000))
        except Exception:
            pass

    @property
    def tag_service(self):
        if self._tag_service is None:
            from lfmapp.services.tag_service import TagService

            self._tag_service = TagService(db_file=self._tag_db_file)
        return self._tag_service

    # ─── Appearance highlighting rules (P2) ─────────────────────

    def _setup_highlighting(self):
        """Build the rule evaluator, its tag provider and install the delegate."""
        from lfmapp.services.highlight_service import (
            HighlightEvaluator,
            rules_from_config,
        )

        rules = rules_from_config(self.config.get_highlight_rules())
        self._highlight_tag_cache: dict[str, list[str]] = {}
        self.highlight_evaluator = HighlightEvaluator(
            rules,
            enabled=self.config.highlighting_enabled,
            tags_for_path=self._highlight_tags_for_path,
        )
        self.workspace.install_highlight_delegate(self.highlight_evaluator)

    def _highlight_tags_for_path(self, path) -> list[str]:
        """Tag names for *path* (memoised per folder refresh)."""
        key = str(path)
        cached = self._highlight_tag_cache.get(key)
        if cached is not None:
            return cached
        try:
            tags = [t["name"] for t in self.tag_service.get_tags_for_file(path)]
        except Exception:
            tags = []
        self._highlight_tag_cache[key] = tags
        return tags

    def reload_highlighting(self):
        """Reload rules + enabled flag from config and repaint the views."""
        from lfmapp.services.highlight_service import rules_from_config

        if getattr(self, "highlight_evaluator", None) is None:
            return
        self.highlight_evaluator.set_rules(
            rules_from_config(self.config.get_highlight_rules())
        )
        self.highlight_evaluator.set_enabled(self.config.highlighting_enabled)
        self._highlight_tag_cache = {}
        self.workspace.refresh_highlighting()

    def toggle_highlighting(self, checked: bool):
        """Turn the whole highlighting layer on/off (View menu)."""
        self.config.set_highlighting_enabled(bool(checked))
        if getattr(self, "highlight_evaluator", None) is not None:
            self.highlight_evaluator.set_enabled(bool(checked))
            self.workspace.refresh_highlighting()
        state = self.tr("on") if checked else self.tr("off")
        self.statusBar().showMessage(
            self.tr("Appearance highlighting {state}").format(state=state), 3000
        )

    @property
    def vault_service(self):
        if self._vault_service is None:
            from lfmapp.services.vault_service import VaultService

            self._vault_service = VaultService()
        return self._vault_service

    def closeEvent(self, event):
        # Coordinate exit with the operation queue (ROADMAP 2.2): never
        # abandon half-done operations without an explicit user choice.
        # Stop background flat scans first: their QThread is parented to the
        # workspace and would abort at destruction if still running.
        self.workspace.shutdown_flat_scan()
        running = bool(self._active_workers) or self._operation_queue.pending_count > 0
        if running:
            from PyQt6.QtWidgets import QMessageBox

            answer = QMessageBox.question(
                self,
                self.tr("Operations in progress"),
                self.tr(
                    "File operations are still running.\n"
                    "Cancel them and close Linux File Manager?"
                ),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if answer != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            self._operation_queue.stop_active()
            self._operation_queue.cancel_pending()
        self._save_window_size_to_config()
        if self._tag_service is not None:
            self._tag_service.close()
        if self._text_index_service is not None:
            self._text_index_service.close()
        super().closeEvent(event)

    def _apply_window_size_from_config(self):
        self.settings_controller.apply_window_size_from_config()

    def _save_window_size_to_config(self):
        self.settings_controller.save_window_size_to_config()

    def _apply_ui_font_from_config(self):
        self.settings_controller.apply_ui_font_from_config()

    def increase_font_size(self):
        self.settings_controller.increase_font_size()

    def decrease_font_size(self):
        self.settings_controller.decrease_font_size()

    def reset_font_size(self):
        self.settings_controller.reset_font_size()

    def set_font_size_dialog(self):
        self.settings_controller.set_font_size_dialog()

    def choose_font_dialog(self):
        self.settings_controller.choose_font_dialog()

    def show_preferences_dialog(self):
        self.settings_controller.show_preferences_dialog()

    def apply_preferences(self, preferences: dict):
        self.settings_controller.apply_preferences(preferences)
        # Apply address-bar style to the breadcrumb path bar.
        style = preferences.get("address_bar_style")
        if style and hasattr(self, "breadcrumb"):
            self.breadcrumb.set_style(style)

    def _startup_path(self) -> Path:
        """Return the first folder to show without forcing a second model load."""
        mode = self.config.startup_location_mode
        if mode == "home":
            return Path.home()
        if mode == "custom":
            custom_path = self.config.startup_location_custom_path
            if custom_path:
                custom_location = Path(custom_path).expanduser()
                if custom_location.exists() and custom_location.is_dir():
                    return custom_location
        last_path = self.config.last_visited
        if last_path:
            last_location = Path(last_path).expanduser()
            if last_location.exists() and last_location.is_dir():
                return last_location
        return Path.home()

