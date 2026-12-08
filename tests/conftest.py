"""Shared fixtures for Fase 0.3: critical-flow tests.

Provides a pytest fixture that builds a realistic temporary tree with:
- nested folders and files of several types,
- a symlink (when the platform allows it),
- a file with permissions removed (chmod 000),
- files with Unicode names,
- a hidden dotfile.
"""

import os
import stat
import sys
from unittest.mock import patch

import pytest
from PyQt6.QtCore import QEvent
from PyQt6.QtWidgets import QApplication, QMessageBox, QStyleFactory

# ---------------------------------------------------------------------------
# Cross-style geometry testing
# ---------------------------------------------------------------------------

# Styles used for geometry/cross-style tests.  Only styles actually installed
# in Qt are exercised; the list is intersected with QStyleFactory.keys().
_CROSS_STYLE_CANDIDATES = ("Breeze", "Adwaita", "Fusion", "Windows")


def cross_style_names():
    """Return the subset of candidate styles available in this Qt build."""
    available = {s.lower() for s in QStyleFactory.keys()}
    return [s for s in _CROSS_STYLE_CANDIDATES if s.lower() in available]


# Read LFM_TEST_STYLE once at import time.  scripts/run_style_tests.sh sets
# this to a single QStyleFactory key and runs pytest once per style, so the
# style is applied exactly once at process start -- before any widget exists --
# instead of being flipped per test (which caused segfaults and event-loop
  # slowdowns under pytest-qt).
_LFM_TEST_STYLE = os.environ.get("LFM_TEST_STYLE", "").strip()


def pytest_configure(config):
    """Apply the test style (from LFM_TEST_STYLE) once at startup, before any
    widgets exist.  Also register the ``geometry`` marker."""
    config.addinivalue_line("markers", "geometry(name): geometry test that should only run under the named style (or under LFM_TEST_STYLE if no name is given).")
    if _LFM_TEST_STYLE:
        app = QApplication.instance()
        if app is None:
            app = QApplication([])
        style = QStyleFactory.create(_LFM_TEST_STYLE)
        if style is not None:
            app.setStyle(style)


def current_style_name():
    """Return the objectName of the current QApplication style."""
    app = QApplication.instance()
    if app is None:
        return ""
    return app.style().objectName()


@pytest.fixture
def geometry_style(request):
    """Fixture for geometry tests: skip unless the current process style matches
    the marker argument (or LFM_TEST_STYLE if no argument is given)."""
    marker = request.node.get_closest_marker("geometry")
    if marker is None:
        yield
        return
    requested = marker.args[0] if marker.args else _LFM_TEST_STYLE
    current = current_style_name()
    if requested and requested.lower() != current.lower():
        pytest.skip(f"geometry test for style {requested!r}, current style is {current!r}")
    yield


# ---------------------------------------------------------------------------
# Leak guard: after every test, close all top-level widgets and fail if any
# visible top-level widget remains (catches leaked dialogs/windows that would
# be re-polished on the next style change and cause segfaults / event storms).
# ---------------------------------------------------------------------------

@pytest.fixture(autouse=True)
def _leak_guard():
    """Close and deleteLater all top-level widgets after each test, then fail
    if any visible top-level widget remains."""
    yield
    app = QApplication.instance()
    if app is None:
        return
    # Close and deleteLater every top-level widget created during the test,
    # whether visible or not. Closed-but-not-deleted widgets still receive
    # style-change events and can cause an event storm.
    for w in list(app.topLevelWidgets()):
        w.deleteLater()
    app.processEvents()
    app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    app.processEvents()
    leaked = [w for w in app.topLevelWidgets() if w.isVisible()]
    if leaked:
        names = ", ".join(f"{w!r} ({w.objectName()})" for w in leaked)
        pytest.fail(f"Leaked visible top-level widget(s) after test: {names}")


def _make_tree(root):
    """Build the Fase 0.3 sample tree inside root and return its path."""
    root = root / "tree"
    (root / "docs").mkdir(parents=True)
    (root / "docs" / "readme.md").write_text("# Hola\n", encoding="utf-8")
    (root / "docs" / "manual.pdf").write_bytes(b"%PDF-1.4 fake")
    (root / "images").mkdir()
    (root / "images" / "foto_ñandú.png").write_bytes(b"\x89PNG\r\n\x1a\nfake")
    (root / "images" / "foto áéíóú.jpg").write_bytes(b"\xff\xd8\xff\xe0 fake")
    (root / "data.bin").write_bytes(os.urandom(2048))
    (root / ".hidden").write_text("secret", encoding="utf-8")
    (root / "fotos finales").mkdir()  # name with space
    (root / "fotos finales" / "a.txt").write_text("a", encoding="utf-8")
    # Symlink target (skipped on platforms without symlink support).
    target = root / "docs" / "readme.md"
    link = root / "link_to_readme.md"
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        link = None
    # A file without any permissions (only where chmod is meaningful).
    locked = root / "no_perm.txt"
    locked.write_text("locked", encoding="utf-8")
    try:
        os.chmod(locked, 0)
    except OSError:
        pass
    return {
        "root": root,
        "symlink": link,
        "locked": locked if os.access(locked, os.W_OK) is False and sys.platform != "win32" else None,
    }


@pytest.fixture
def sample_tree(tmp_path):
    """Return a dict describing the sample tree (see _make_tree)."""
    return _make_tree(tmp_path)


@pytest.fixture
def empty_folder(tmp_path):
    """A fresh, empty folder to use as a destination in copy/move tests."""
    dest = tmp_path / "destino_vacío"
    dest.mkdir()
    return dest


@pytest.fixture
def unicode_only_tree(tmp_path):
    """Tree with only Unicode and space-containing names (edge cases)."""
    root = tmp_path / "ñandú vuelo"
    root.mkdir()
    (root / "árbol de archivos").mkdir()
    (root / "árbol de archivos" / "día soleado.txt").write_text("x", encoding="utf-8")
    (root / "café_naïve.odt").write_text("y", encoding="utf-8")
    return root