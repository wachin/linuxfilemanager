#!/usr/bin/env python3
"""Render the main window offscreen at several sizes and palettes.

Writes PNGs to docs/images/ui/ for the README and manual review.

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

from PyQt6.QtWidgets import QApplication

import lfmapp.core.config as config_module
from lfmapp.ui.main_window import MainWindow


SIZES = [
    (1920, 1080),
    (1360, 768),
    (1280, 720),
    (1024, 600),
    (800, 600),
]

PALETTES = ["light", "dark", "highcontrast"]

OUT_DIR = Path(__file__).resolve().parents[1] / "docs" / "images" / "ui"


def _isolate_config(tmpdir: Path):
    config_module.CONFIG_DIR = tmpdir / "config"
    config_module.CONFIG_FILE = tmpdir / "config" / "config.json"


def _apply_palette(app: QApplication, name: str):
    if name == "dark":
        app.setStyle("Fusion")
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
    else:
        app.setStyle("Fusion")


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    app = QApplication.instance() or QApplication([])

    with tempfile.TemporaryDirectory() as td:
        _isolate_config(Path(td))

        for width, height in SIZES:
            for palette_name in PALETTES:
                _apply_palette(app, palette_name)
                window = MainWindow()
                window.resize(width, height)
                window.show()
                app.processEvents()

                file_name = f"lfmapp-{width}x{height}-{palette_name}.png"
                out_path = OUT_DIR / file_name
                pixmap = window.grab()
                pixmap.save(str(out_path), "PNG")
                print(f"wrote {out_path} ({pixmap.size().width()}x{pixmap.size().height()})")

                window.close()

    print(f"\nAll snapshots written to {OUT_DIR}")


if __name__ == "__main__":
    main()
