import json
from pathlib import Path

from lfmapp.core.paths import CONFIG_DIR, CONFIG_FILE


def _default_bookmarks():
    return []


def _default_config_data():
    return {
        "bookmarks": _default_bookmarks(),
        "text_index_enabled": False,
        "default_view_mode": "details",
        "inherit_view_from_parent": True,
        "default_sort_key": "name",
        "default_sort_descending": False,
        "sort_folders_first": True,
        "sort_favorites_first": True,
        "icon_view_zoom_percent": 100,
        "compact_view_zoom_percent": 100,
        "compact_view_equal_width": False,
        "list_view_zoom_percent": 50,
        "tree_view_show_only_folders": True,
        "open_items_with_single_click": False,
        "rename_with_second_click": False,
        "open_folders_in_new_window": False,
        "always_start_dual_pane": False,
        "ignore_per_folder_view_preferences": False,
        "disable_operation_queueing": False,
        "double_click_blank_area_go_up": False,
        "executable_text_handling": "ask",
        "confirm_trash_move": False,
        "confirm_delete_or_empty_trash": True,
        "show_delete_bypassing_trash": True,
        "delete_key_bypasses_trash": False,
        "media_auto_mount": True,
        "media_auto_open": True,
        "media_prompt_autorun": True,
        "media_close_on_unmount": False,
        "media_detect_and_suggest": True,
        "bulk_rename_command": "",
        "bulk_rename_presets": [],
        "bulk_rename_last_batch": [],
        "archive_tool": "ark",
        "copy_tool": "native",
        "icon_caption_fields": ["none", "size", "date_modified"],
        "date_display_format": "yyyy-MM-dd HH:mm",
        "date_use_monospace": True,
        "title_show_full_path": False,
        "file_size_prefix_style": "decimal",
        "show_advanced_permissions": False,
        "move_copy_menu_show_bookmarks": True,
        "move_copy_menu_show_devices": True,
        "list_columns_order": ["name", "size", "type", "modified"],
        "list_columns_visible": ["name", "size", "type", "modified"],
        "preview_show_thumbnails": "local_only",
        "preview_inherit_thumbnail_visibility": False,
        "preview_max_file_size_mb": 1,
        "preview_folder_item_counts": "local_only",
        "preview_tooltips_icon_compact": False,
        "preview_tooltips_list": False,
        "preview_tooltips_desktop": False,
        "preview_tooltip_fields": [],
        "toolbar_visible_buttons": [
            "back",
            "forward",
            "up",
            "home",
            "location_toggle",
            "new_folder",
            "icon_view",
            "compact_view",
            "next",
            "refresh",
            "computer",
            "open_terminal",
            "search",
            "list_view",
            "show_thumbnails",
        ],
        "modern_context_menu_enabled": True,
        "context_menu_selection_entries": [
            "open",
            "open_in_new_tab",
            "open_in_new_window",
            "scripts",
            "cut",
            "copy",
            "paste",
            "pin",
            "favorite",
            "rename",
            "open_in_terminal",
            "open_as_root",
            "move_to_trash",
            "properties",
        ],
        "context_menu_background_entries": [
            "create_new_folder",
            "scripts",
            "open_in_terminal",
            "open_as_root",
            "show_hidden_files",
            "paste",
            "properties",
        ],
        "context_menu_icon_view_entries": [
            "arrange_items",
            "organize_by_name",
        ],
        "context_menu_desktop_entries": [
            "customize",
        ],
        "remember_folder_view": True,
        "selection_checkboxes": False,
        "inline_tree_expansion": False,
        "show_hidden_files": True,
        "show_file_extensions": True,
        "icon_grid_size": "medium",
        "extensions_enabled": False,
        "enabled_extensions": [],
        "sidebar_visible": True,
        "preview_visible": False,
        "window_remember_size": True,
        "window_width": 980,
        "window_height": 620,
        "ui_font_family": "",
        "ui_font_size": 10,
        "ui_font_weight": 400,
        "ui_font_italic": False,
        "ui_density": "auto",
        "icon_search_complete": False,
        "cached_icon_paths": {},
        "icon_search_misses": [],
        "last_visited": None,
        "startup_location_mode": "last_visited",
        "startup_location_custom_path": "",
        "recent_locations": [],
        "recent_files": [],
        "folder_visit_counts": {},
        "folder_views": {},
        "folder_formats": {},
        "highlight_rules": [],
        "highlighting_enabled": True,
        "show_folder_sizes": False,
        "folder_format_inherit_from_parent": True,
    }


class Config:
    def __init__(self):
        # Bind the config location at construction. Tests (and the app) may
        # redirect the module-level CONFIG_DIR/CONFIG_FILE between creating an
        # instance and it later persisting (e.g. a window closed during
        # teardown after the global was restored). Capturing the path here
        # guarantees an instance only ever reads/writes the file it was built
        # against, so a temp-scoped Config can never clobber the user's real
        # config once the global points home again.
        self._config_dir = CONFIG_DIR
        self._config_file = CONFIG_FILE
        self._config_dir.mkdir(parents=True, exist_ok=True)
        self.data = self._load()

    @property
    def file_path(self) -> Path:
        return self._config_file

    def _load(self):
        if self._config_file.exists():
            try:
                data = json.loads(self._config_file.read_text(encoding="utf-8"))
                # Ensure we always return a dict. Older or corrupted files
                # might contain `null` or a list of bookmarks.
                if isinstance(data, dict):
                    defaults = _default_config_data()
                    defaults.update(data)
                    return defaults
                if isinstance(data, list):
                    # Migrate old-format bookmarks list to new dict shape
                    defaults = _default_config_data()
                    defaults["bookmarks"] = data
                    return defaults
            except Exception:
                pass
        return _default_config_data()

    def save(self):
        # Be resilient if the config directory vanished mid-session (e.g. the
        # app-data folder was deleted, or a test tore it down before a late
        # close flushes state): recreate it rather than raising.
        self._config_file.parent.mkdir(parents=True, exist_ok=True)
        self._config_file.write_text(
            json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def set_options(self, options: dict):
        if not isinstance(options, dict):
            return
        self.data.update(options)
        self.save()

    @property
    def bookmarks(self):
        return self.data.setdefault("bookmarks", [])

    def add_bookmark(self, path: str):
        if path not in self.bookmarks:
            self.bookmarks.append(path)
            self.save()

    def remove_bookmark(self, path: str):
        if path in self.bookmarks:
            self.bookmarks.remove(path)
            self.save()

    @property
    def text_index_enabled(self) -> bool:
        return bool(self.data.setdefault("text_index_enabled", False))

    def set_text_index_enabled(self, enabled: bool):
        self.data["text_index_enabled"] = bool(enabled)
        self.save()

    @property
    def sidebar_visible(self) -> bool:
        return bool(self.data.setdefault("sidebar_visible", True))

    def set_sidebar_visible(self, visible: bool):
        self.data["sidebar_visible"] = bool(visible)
        self.save()

    @property
    def preview_visible(self) -> bool:
        return bool(self.data.setdefault("preview_visible", True))

    def set_preview_visible(self, visible: bool):
        self.data["preview_visible"] = bool(visible)
        self.save()

    @property
    def icon_search_complete(self) -> bool:
        return bool(self.data.setdefault("icon_search_complete", False))

    def set_icon_search_complete(self, ready: bool):
        self.data["icon_search_complete"] = bool(ready)
        self.save()

    @property
    def cached_icon_paths(self) -> dict[str, str]:
        cached_paths = self.data.setdefault("cached_icon_paths", {})
        if not isinstance(cached_paths, dict):
            cached_paths = {}
            self.data["cached_icon_paths"] = cached_paths
        return {str(key): str(value) for key, value in cached_paths.items()}

    def set_cached_icon_path(self, icon_name: str, icon_path: str):
        if not icon_name:
            return
        cache = self.data.setdefault("cached_icon_paths", {})
        if not isinstance(cache, dict):
            cache = {}
            self.data["cached_icon_paths"] = cache
        cache[str(icon_name)] = str(icon_path)
        self.save()

    def set_cached_icon_paths(self, paths: dict[str, str]):
        if not isinstance(paths, dict):
            return
        cache = {str(key): str(value) for key, value in paths.items()}
        self.data["cached_icon_paths"] = cache
        self.save()

    def clear_cached_icon_paths(self):
        self.data["cached_icon_paths"] = {}
        self.save()

    @property
    def icon_search_misses(self) -> list[str]:
        misses = self.data.setdefault("icon_search_misses", [])
        if not isinstance(misses, list):
            misses = []
            self.data["icon_search_misses"] = misses
        return [str(name) for name in misses]

    def add_icon_search_miss(self, icon_name: str):
        if not icon_name:
            return
        misses = self.data.setdefault("icon_search_misses", [])
        if not isinstance(misses, list):
            misses = []
            self.data["icon_search_misses"] = misses
        if icon_name not in misses:
            misses.append(str(icon_name))
            self.save()

    def clear_icon_search_misses(self):
        self.data["icon_search_misses"] = []
        self.save()

    @property
    def last_visited(self) -> str | None:
        return self.data.get("last_visited")

    def set_last_visited(self, path: str | None):
        self.data["last_visited"] = str(path) if path is not None else None
        self.save()

    @property
    def startup_location_mode(self) -> str:
        mode = str(self.data.setdefault("startup_location_mode", "last_visited"))
        if mode not in {"home", "last_visited", "custom"}:
            return "last_visited"
        return mode

    def set_startup_location_mode(self, mode: str):
        mode = str(mode or "").strip().lower()
        if mode not in {"home", "last_visited", "custom"}:
            return
        self.data["startup_location_mode"] = mode
        self.save()

    @property
    def startup_location_custom_path(self) -> str:
        path = self.data.setdefault("startup_location_custom_path", "")
        return str(path) if path is not None else ""

    def set_startup_location_custom_path(self, path: str):
        self.data["startup_location_custom_path"] = str(path or "")
        self.save()

    @property
    def recent_locations(self) -> list[str]:
        return list(self.data.setdefault("recent_locations", []))

    def add_recent_location(self, path: str, max_items: int = 10):
        recent = self.data.setdefault("recent_locations", [])
        path = str(path)
        if path in recent:
            recent.remove(path)
        recent.insert(0, path)
        while len(recent) > max_items:
            recent.pop()
        self.save()

    @property
    def recent_files(self) -> list[str]:
        return list(self.data.setdefault("recent_files", []))

    def add_recent_file(self, path: str, max_items: int = 10):
        recent = self.data.setdefault("recent_files", [])
        path = str(path)
        if path in recent:
            recent.remove(path)
        recent.insert(0, path)
        while len(recent) > max_items:
            recent.pop()
        self.save()

    def clear_recent_files(self):
        self.data["recent_files"] = []
        self.save()

    def add_folder_visit(self, path: str):
        counts = self.data.setdefault("folder_visit_counts", {})
        path = str(path)
        counts[path] = int(counts.get(path, 0)) + 1
        self.save()

    def frequent_folders(self, max_items: int = 5) -> list[str]:
        counts = self.data.setdefault("folder_visit_counts", {})
        ranked = sorted(
            counts.items(),
            key=lambda item: (-int(item[1]), item[0].casefold()),
        )
        return [path for path, _count in ranked[:max_items]]

    def clear_frequent_folders(self):
        self.data["folder_visit_counts"] = {}
        self.save()

    def get_folder_view(self, path: str) -> str | None:
        """Return the saved view mode for a folder (one of 'icon','list','details','compact')."""
        views = self.data.setdefault("folder_views", {})
        return views.get(str(path))

    def set_folder_view(self, path: str | None, view: str | None):
        """Persist a view mode for a folder. Passing `None` for view clears the entry."""
        views = self.data.setdefault("folder_views", {})
        if path is None:
            return
        key = str(path)
        if view is None:
            if key in views:
                del views[key]
        else:
            views[key] = str(view)
        self.save()

    def clear_folder_view(self, path: str | None):
        """Clear the stored view mode for a specific folder."""
        self.set_folder_view(path, None)

    def clear_all_folder_views(self):
        """Clear all persisted folder view settings."""
        self.data["folder_views"] = {}
        self.save()

    @property
    def remember_folder_view(self) -> bool:
        return bool(self.data.setdefault("remember_folder_view", True))

    def set_remember_folder_view(self, enabled: bool):
        self.data["remember_folder_view"] = bool(enabled)
        self.save()

    # ── Folder format (Phase 7.3 / P2: per-folder visual persistence) ──

    FOLDER_FORMAT_VERSION = 1

    @property
    def folder_format_inherit_from_parent(self) -> bool:
        return bool(self.data.setdefault("folder_format_inherit_from_parent", True))

    def set_folder_format_inherit_from_parent(self, enabled: bool):
        self.data["folder_format_inherit_from_parent"] = bool(enabled)
        self.save()

    def get_folder_format(self, path: str) -> dict | None:
        """Return the saved folder format for a path (validated dict or None)."""
        formats = self.data.setdefault("folder_formats", {})
        stored = formats.get(str(path))
        if isinstance(stored, dict) and stored.get("version") == self.FOLDER_FORMAT_VERSION:
            return stored
        return None

    def set_folder_format(self, path: str | None, fmt: dict | None):
        """Persist a folder format for a path. ``None`` clears the entry."""
        formats = self.data.setdefault("folder_formats", {})
        if path is None:
            return
        key = str(path)
        if fmt is None:
            if key in formats:
                del formats[key]
        else:
            formats[key] = dict(fmt)
        self.save()

    def clear_folder_format(self, path: str | None):
        """Clear the stored folder format for a specific folder."""
        self.set_folder_format(path, None)

    def clear_all_folder_formats(self):
        """Clear all persisted folder formats (views remain)."""
        self.data["folder_formats"] = {}
        self.save()

    # ── Appearance highlighting rules (P2: automatic highlighting) ──

    @property
    def highlighting_enabled(self) -> bool:
        return bool(self.data.setdefault("highlighting_enabled", True))

    def set_highlighting_enabled(self, enabled: bool):
        self.data["highlighting_enabled"] = bool(enabled)
        self.save()

    @property
    def show_folder_sizes(self) -> bool:
        return bool(self.data.setdefault("show_folder_sizes", False))

    def set_show_folder_sizes(self, enabled: bool):
        self.data["show_folder_sizes"] = bool(enabled)
        self.save()

    def get_highlight_rules(self) -> list[dict]:
        """Return the raw (unvalidated) stored rule list; callers sanitize."""
        rules = self.data.setdefault("highlight_rules", [])
        return list(rules) if isinstance(rules, list) else []

    def set_highlight_rules(self, rules: list[dict]):
        """Persist the full rule list (already serialized to dicts)."""
        self.data["highlight_rules"] = [dict(r) for r in rules if isinstance(r, dict)]
        self.save()

    @property
    def selection_checkboxes(self) -> bool:
        return bool(self.data.setdefault("selection_checkboxes", False))

    def set_selection_checkboxes(self, enabled: bool):
        self.data["selection_checkboxes"] = bool(enabled)
        self.save()

    @property
    def inline_tree_expansion(self) -> bool:
        return bool(self.data.setdefault("inline_tree_expansion", False))

    def set_inline_tree_expansion(self, enabled: bool):
        self.data["inline_tree_expansion"] = bool(enabled)
        self.save()

    @property
    def show_hidden_files(self) -> bool:
        return bool(self.data.setdefault("show_hidden_files", True))

    def set_show_hidden_files(self, enabled: bool):
        self.data["show_hidden_files"] = bool(enabled)
        self.save()

    @property
    def show_file_extensions(self) -> bool:
        return bool(self.data.setdefault("show_file_extensions", True))

    def set_show_file_extensions(self, enabled: bool):
        self.data["show_file_extensions"] = bool(enabled)
        self.save()

    @property
    def icon_grid_size(self) -> str:
        return str(self.data.setdefault("icon_grid_size", "medium"))

    def set_icon_grid_size(self, size: str):
        self.data["icon_grid_size"] = str(size)
        self.save()

    @property
    def extensions_enabled(self) -> bool:
        return bool(self.data.setdefault("extensions_enabled", False))

    def set_extensions_enabled(self, enabled: bool):
        self.data["extensions_enabled"] = bool(enabled)
        self.save()

    @property
    def enabled_extensions(self) -> list[str]:
        enabled = self.data.setdefault("enabled_extensions", [])
        if not isinstance(enabled, list):
            enabled = []
            self.data["enabled_extensions"] = enabled
        return [str(extension_id) for extension_id in enabled]

    def set_extension_enabled(self, extension_id: str, enabled: bool):
        extension_id = str(extension_id).strip()
        if not extension_id:
            return
        enabled_extensions = self.data.setdefault("enabled_extensions", [])
        if not isinstance(enabled_extensions, list):
            enabled_extensions = []
            self.data["enabled_extensions"] = enabled_extensions
        if enabled and extension_id not in enabled_extensions:
            enabled_extensions.append(extension_id)
        elif not enabled and extension_id in enabled_extensions:
            enabled_extensions.remove(extension_id)
        self.save()

    @property
    def archive_tool(self) -> str:
        tool = str(self.data.setdefault("archive_tool", "ark") or "").strip().lower()
        if tool not in {"ark", "peazip"}:
            return "ark"
        return tool

    def set_archive_tool(self, tool: str):
        tool = str(tool or "").strip().lower()
        if tool not in {"ark", "peazip"}:
            return
        self.data["archive_tool"] = tool
        self.save()

    @property
    def copy_tool(self) -> str:
        tool = str(self.data.setdefault("copy_tool", "native") or "").strip().lower()
        if tool not in {"native", "ultracopier"}:
            return "native"
        return tool

    def set_copy_tool(self, tool: str):
        tool = str(tool or "").strip().lower()
        if tool not in {"native", "ultracopier"}:
            return
        self.data["copy_tool"] = tool
        self.save()

    @property
    def preferred_terminal(self) -> str:
        terminal = self.data.setdefault("preferred_terminal", "")
        return str(terminal) if terminal is not None else ""

    def set_preferred_terminal(self, terminal: str):
        self.data["preferred_terminal"] = str(terminal or "")
        self.save()

    @property
    def window_remember_size(self) -> bool:
        return bool(self.data.setdefault("window_remember_size", True))

    def set_window_remember_size(self, enabled: bool):
        self.data["window_remember_size"] = bool(enabled)
        self.save()

    @property
    def window_width(self) -> int:
        try:
            return int(self.data.setdefault("window_width", 980))
        except Exception:
            return 980

    @property
    def window_height(self) -> int:
        try:
            return int(self.data.setdefault("window_height", 620))
        except Exception:
            return 620

    def set_window_size(self, width: int, height: int):
        try:
            width = int(width)
            height = int(height)
        except Exception:
            return
        if width < 640 or height < 420:
            return
        if width > 8192 or height > 8192:
            return
        self.data["window_width"] = width
        self.data["window_height"] = height
        self.save()

    @property
    def ui_font_family(self) -> str:
        family = self.data.setdefault("ui_font_family", "")
        return str(family) if family is not None else ""

    def set_ui_font_family(self, family: str):
        self.data["ui_font_family"] = str(family or "")
        self.save()

    @property
    def ui_font_size(self) -> int:
        try:
            size = int(self.data.setdefault("ui_font_size", 10))
        except Exception:
            size = 10
        if size < 6:
            return 6
        if size > 48:
            return 48
        return size

    def set_ui_font_size(self, size: int):
        try:
            size = int(size)
        except Exception:
            return
        if size < 6:
            size = 6
        if size > 48:
            size = 48
        self.data["ui_font_size"] = size
        self.save()

    @property
    def ui_font_weight(self) -> int:
        try:
            weight = int(self.data.setdefault("ui_font_weight", 400))
        except Exception:
            weight = 400
        if weight < 1:
            return 1
        if weight > 1000:
            return 1000
        return weight

    def set_ui_font_weight(self, weight: int):
        try:
            weight = int(weight)
        except Exception:
            return
        if weight < 1:
            weight = 1
        if weight > 1000:
            weight = 1000
        self.data["ui_font_weight"] = weight
        self.save()

    @property
    def ui_font_italic(self) -> bool:
        return bool(self.data.setdefault("ui_font_italic", False))

    def set_ui_font_italic(self, italic: bool):
        self.data["ui_font_italic"] = bool(italic)
        self.save()

    # ── Density (Phase 14.1) ──
    @property
    def ui_density(self) -> str:
        density = str(self.data.setdefault("ui_density", "auto") or "auto").strip().lower()
        if density not in {"auto", "compact", "normal", "comfortable"}:
            return "auto"
        return density

    def set_ui_density(self, density: str):
        density = str(density or "auto").strip().lower()
        if density not in {"auto", "compact", "normal", "comfortable"}:
            return
        self.data["ui_density"] = density
        self.save()

    # ── Address bar style (Phase 14.2 / B2) ──
    @property
    def address_bar_style(self) -> str:
        style = str(self.data.setdefault("address_bar_style", "breadcrumbs") or "breadcrumbs").strip().lower()
        if style not in {"breadcrumbs", "text_field"}:
            return "breadcrumbs"
        return style

    def set_address_bar_style(self, style: str):
        style = str(style or "breadcrumbs").strip().lower()
        if style not in {"breadcrumbs", "text_field"}:
            return
        self.data["address_bar_style"] = style
        self.save()
