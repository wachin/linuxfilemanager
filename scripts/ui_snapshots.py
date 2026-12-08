#!/usr/bin/env python3
"""Render the main window offscreen at several sizes, palettes and styles.

Writes PNGs to docs/images/ui/screenshots/ (git-ignored) for manual review.
This script is NOT committed with its output; add the output dir to .gitignore.

Usage:
    QT_QPA_PLATFORM=offscreen python3 scripts/ui_snapshots.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

# Ensure the repository root (package `lfmapp`) is importable when run as
# `python3 scripts/ui_snapshots.py`.
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication, QStyleFactory

import lfmapp.core.config as config_module
from lfmapp.ui.main_window import MainWindow
from lfmapp.ui.workspace import ViewMode


# Installed styles, intersected with the ones we care about.
STYLE_CANDIDATES = ["Breeze", "Adwaita", "Fusion", "Windows"]

SIZES = [
    (1920, 1080),
    (1360, 768),
    (1280, 720),
    (1024, 600),
    (800, 600),
]
# Sizes rendered maximized / populated (the Phase 14 chrome-budget targets).
MAXIMIZED_SIZES = [(1360, 768)]
COMPACT_SIZES = [(980, 650)]

PALETTES = ["light", "dark", "highcontrast"]

OUT_DIR = Path(__file__).resolve().parents[1] / "docs" / "images" / "ui" / "screenshots"


def _isolate_config(tmpdir: Path):
    config_module.CONFIG_DIR = tmpdir / "config"
    config_module.CONFIG_FILE = tmpdir / "config" / "config.json"


def _apply_palette(app: QApplication, name: str, style_name: str):
    app.setStyle(style_name)
    if name == "dark":
        from PyQt6.QtGui import QPalette, QColor

        pal = QPalette()
        pal.setColor(QPalette.ColorRole.Window, QColor(53, 53, 53))
        pal.setColor(QPalette.ColorRole.WindowText, QColor(255, 255, 255))
        pal.setColor(QPalette.ColorRole.Base, QColor(35, 35, 35))
        pal.setColor(QPalette.ColorRole.AlternateBase, QColor(53, 53, 53))
        pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(25, 25, 25))
        pal.setColor(QPalette.ColorRole.ToolTipText, QColor(255, 255, 255))
        pal.setColor(QPalette.ColorRole.Text, QColor(255, 255, 255))
        pal.setColor(QPalette.ColorRole.Button, QColor(53, 53, 53))
        pal.setColor(QPalette.ColorRole.ButtonText, QColor(255, 255, 255))
        pal.setColor(QPalette.ColorRole.Highlight, QColor(42, 130, 218))
        pal.setColor(QPalette.ColorRole.HighlightedText, QColor(255, 255, 255))
        app.setPalette(pal)
    elif name == "highcontrast":
        app.setStyle("HighContrast")


def _populate_folder(root: Path, count: int = 120) -> None:
    for i in range(count):
        (root / f"file{i:03d}.txt").write_text("x", encoding="utf-8")
    (root / "folder_a").mkdir()
    (root / "folder_b").mkdir()
    (root / "a_very_long_filename_that_should_be_elided.txt").write_text("x", encoding="utf-8")


def _render(window: MainWindow, tag: str, out_dir: Path, palette_name: str) -> None:
    pixmap = window.grab()
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"lfmapp-{tag}-{palette_name}.png"
    pixmap.save(str(out_path), "PNG")
    print(f"wrote {out_path} ({pixmap.size().width()}x{pixmap.size().height()})")


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])

    installed_styles = [
        s for s in STYLE_CANDIDATES if s in QStyleFactory.keys()
    ]
    if not installed_styles:
        installed_styles = [app.style().objectName()]

    with tempfile.TemporaryDirectory() as td:
        _isolate_config(Path(td))

        # Shared populated folder so snapshots show real list rows.
        root = Path(td) / "tree"
        root.mkdir()
        _populate_folder(root)

        for style_name in installed_styles:
            for width, height in SIZES + COMPACT_SIZES:
                for palette_name in PALETTES:
                    _apply_palette(app, palette_name, style_name)
                    window = MainWindow()
                    window.resize(width, height)
                    window.show()
                    app.processEvents()
                    window.go_to(root)
                    model = window.workspace.details_view.model()
                    idx = model.index(str(root))
                    for _ in range(200):
                        app.processEvents()
                        if model.rowCount(idx) >= 10:
                            break
                    _render(window, f"{style_name.lower()}-{width}x{height}", OUT_DIR, palette_name)
                    window.close()

            # 1360x768 maximized (Phase 14 chrome-budget target).
            for palette_name in PALETTES:
                _apply_palette(app, palette_name, style_name)
                window = MainWindow()
                window.resize(1360, 768)
                window.showMaximized()
                app.processEvents()
                window.go_to(root)
                model = window.workspace.details_view.model()
                idx = model.index(str(root))
                for _ in range(200):
                    app.processEvents()
                    if model.rowCount(idx) >= 10:
                        break
                _render(window, f"{style_name.lower()}-1360x768-maximized", OUT_DIR, palette_name)
                window.close()

            # Icons view snapshot (Phase 14.6 icons-view fix).
            for palette_name in PALETTES:
                _apply_palette(app, palette_name, style_name)
                window = MainWindow()
                window.resize(1360, 768)
                window.show()
                app.processEvents()
                window.workspace.set_view_mode(ViewMode.ICON)
                window.go_to(root)
                model = window.workspace.icon_view.model()
                idx = model.index(str(root))
                for _ in range(200):
                    app.processEvents()
                    if model.rowCount(idx) >= 10:
                        break
                _render(window, f"{style_name.lower()}-icons-view", OUT_DIR, palette_name)
                window.close()


if __name__ == "__main__":
    main()