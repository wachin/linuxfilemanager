# UI Design Spec — Compact and Adaptive Interface (Phase 14)

> Companion to ROADMAP.md Phase 14 and ADR-0003. Defines the density tokens,
> responsive breakpoints, layout diagram and before/after measurements.

## 1. Density tokens (single source of truth)

All sizes, margins, spacings, icon sizes and font scales live in
`lfmapp/ui/density.py` under three densities: `compact`, `normal`, `comfortable`.

| Token | Compact | Normal | Comfortable |
|---|---|---|---|
| Row height | 24 px | 28 px | 34 px |
| Details icon size | 16 px | 18 px | 20 px |
| List icon size | 24 px | 28 px | 32 px |
| Icon view size | 48 px | 64 px | 96 px |
| Toolbar icon size | 18 px | 20 px | 24 px |
| Button padding (h) | 6 px | 8 px | 10 px |
| Button padding (v) | 2 px | 3 px | 4 px |
| Layout margin | 4 px | 6 px | 8 px |
| Layout spacing | 4 px | 6 px | 8 px |
| Font scale | 0.92 | 1.0 | 1.1 |
| Tab height | ≤ 26 px | ≤ 28 px | ≤ 30 px |
| Status bar height | ~22 px | ~24 px | ~28 px |
| Sidebar min width | ~48 px | ~56 px | ~64 px |
| Sidebar default width | ~170 px | ~190 px | ~220 px |
| Sidebar max width | ~320 px | ~360 px | ~400 px |
| Preview panel min width | ~160 px | ~180 px | ~200 px |

Row-height enforcement (the `_RowHeightDelegate`) applies **only** to
row-based views (Details, List, Flat).  The icon view disables row-height
enforcement (`enforce_row_height=False`) so its `sizeHint` returns the
icon-grid item size instead of a fixed row height — this prevents icons from
being squashed to ~24 px.

Default density: **compact** when window height ≤ 800 px or screen ≤ 1366×768,
otherwise normal. Overridable via Preferences (Auto / Compact / Normal /
Comfortable), persisted in `config.py` with automatic key backfill.

## 2. Responsive breakpoints (with hysteresis)

Driven by `lfmapp/ui/responsive.py` from the window width (and height).

| Window width | Behavior |
|---|---|
| ≥ 1280 px | Sidebar (labels) + list + optional preview |
| 1000–1279 px | Sidebar narrower; preview auto-hidden unless pinned; selection-bar buttons icon-only |
| 700–999 px | Sidebar becomes an icon rail; toolbar overflow `»`; status bar shows fewer fields |
| < 700 px | Sidebar hidden (toggle with `F9`); single-row toolbar with overflow; details view hides secondary columns (keep Name, Size, Modified) |

Height ≤ 720 → force compact density and hide tab bar / status extras first.
All layouts usable down to 640×480. Wayland and X11 behave the same — no
`move()` or global coordinates.

Hysteresis: a breakpoint must be crossed by a margin (e.g. 20 px) before the
controller switches, to avoid flicker when resizing near a boundary.

## 3. Chrome budget at 1360×768 maximized (title bar excluded)

Target: non-list chrome ≤ ~140 px, details view shows ≥ 24 compact rows.

| Chrome element | Before | After |
|---|---|---|
| Menu bar | ~26 px | ~26 px (hideable with `Ctrl+M`) |
| Top row (nav + breadcrumb + search + selection actions) | ~68 px | ~32 px |
| Context toolbar | ~34 px | removed |
| Tab bar | ~30 px | hidden when one tab (0 px) |
| Separate selection bar | ~34 px | removed (actions in top row) |
| Column header | ~24 px | ~20 px (compact) |
| Status bar | ~26 px | ~22 px |
| Persist pill | ~24 px | removed |
| **Total chrome** | **~330 px** | **≤ ~140 px** |
| List rows visible | ~10 | ≥ 24 |

The selection bar is removed entirely.  Selection actions (copy, cut, trash,
delete, clear, invert, select by) live as icon-only buttons on the right side
of the top row, visible only when something is selected — costing zero
vertical space when hidden.

## 4. Layout diagram (ASCII)

```
+-----------------------------------------------------------------------+
| Menu bar (hideable, Ctrl+M)                                           |  ~26 px
+----------------------+------------------------------------------------+  ~32 px
| Back Fwd Up Home     | [breadcrumbs path bar………………………] [search ǃ] [sel ⬭] |  ← one row
+----------------------+------------------------------------------------+
| [tab bar: only if >1 tab]                                               |  0 or ≤26 px
+---------------------+-------------------------------------------------+
| Sidebar (icon rail or labels, resizable, F9) | Main file list         |
|  [icon rail / tabs]  | [column header]                                    |
|                      | [file list rows … ≥ 24 visible]                    |
+---------------------+-------------------------------------------------+
| [optional preview panel, resizable, ✕ close]                          |  auto-hidden when narrow
+-----------------------------------------------------------------------+
| Status bar: N items \| M selected (size) \| free space   [jobs btn]   |  ~22 px
+-----------------------------------------------------------------------+
```

## 5. Before / after measurements

Measured with real rendered geometry (delegate sizeHint / visualRect,
same QStyle as the reference screenshots) via
`tests/test_chrome_budget.py` at 1360×768 and ~980×650, offscreen Qt.
Tests run under every installed QStyle (Breeze, Adwaita, Fusion, Windows).
Measurements taken with **two tabs open** (tab bar visible), a populated
folder (≥60 entries), Details column header visible, preview panel closed.

| Metric | Before (reference screenshot) | After (measured) |
|---|---|---|
| Details row height | ~30 px | 24 px |
| Details icon size | 22 px | 16 px |
| Sidebar row height | ~34 px | 22–24 px |
| Top row height | ~46 px | 32 px |
| Tab bar height | ~36 px | 0 px (one tab) / ≤ 26 px |
| Selection bar height | ~45 px | removed (0 px) |
| Status bar height | ~40 px | 22 px |
| Non-list chrome height | ~330 px | 74–81 px |
| Details rows @ 1360×768 (2 tabs) | ~10 | 22 |
| Details rows @ 980×650 (2 tabs) | ~10 | 18 |

Chrome budget (1360×768 maximized, 2 tabs): top row (~32 px) + tab bar (~26 px) + status bar (~22 px) + Details column header (~20 px) = **~100 px**, well under the ≤ 140 px target, and the details view shows **22 rows** (≥ 22 target).

At 980×650 (2 tabs): chrome ≈ **98 px**, details view shows **18 rows** (≥ 18 target).

## 6. Dialog minimum sizes (fit 1280×720)

| Dialog | Minimum size |
|---|---|
| Duplicate finder | 720×520 |
| Folder synchronization | 780×520 |
| Highlight rules | 640×460 |
| Keyboard shortcuts | 560×480 |

Use `adjustSize`, scroll areas and screen-aware `resize` so none exceeds ~90%
of the available screen.

## 7. Styling rules

- No `setFixedWidth` / `setMaximumWidth` / `setFixedHeight` that prevent
  resizing or collapsing (sidebar's old `setFixedWidth(220)` removed).
- No inline `setStyleSheet` colors (`#3a9d23`, `#d85a5a`, …); use palette roles
  (`palette(window)`, `palette(highlight)`, `palette(highlighted-text)`, …).
- Respect HiDPI and the system Qt theme; do not force a style.
- All user-visible actions remain reachable by menu, shortcut and command
  palette (ActionRegistry); toolbar icons are shortcuts, not the only access.

## 8. Icons view rules

The icon view (`View > Icons`) must not squash icons:

- Row-height enforcement (`_RowHeightDelegate`) is **disabled** in Icons mode.
  The delegate's `sizeHint` returns the icon-grid item size (icon + two text
  lines + padding), not the density row height.
- `QListView` runs in `IconMode` with `setUniformItemSizes(True)`, a square
  `iconSize` from the icon-grid preference (small/medium/large: 48/64/96 px,
  scaled with density but never below 32 px), and a `gridSize` that fits icon +
  two wrapped text lines plus spacing.
- Thumbnails keep aspect ratio (`KeepAspectRatio`, centered), never
  square-stretched.
- File names wrap to two lines and elide with "…" after that; the full name
  stays in the tooltip.
- Selection/hover rectangles cover the whole cell (icon and name), using
  palette highlight roles.
- Switching ICON → DETAILS → ICON → LIST → COMPACT → ICON restores the
  correct delegate, icon size, and grid each time.

## 9. Location bar (breadcrumb)

The address bar lives in the single top row and follows these invariants
(implemented in `lfmapp/ui/breadcrumb.py`, modelled on Dolphin's
`KUrlNavigator` — see `docs/dolphin-reference.md`):

- **No middle ellipsis.** Folder names are never shortened (`Facil…ibre` is
  forbidden). The collapse marker is Dolphin's drop-down button
  (`KUrlNavigatorDropDownButton`, a small triangle), never a `…` label.
- **Collapse from the left, fill from the right.** When the full path does not
  fit, whole segments are dropped from the left while the final segment is
  always kept; the drop-down button stands for the dropped prefix and its
  menu lists exactly those levels.
- **The home icon (or `/`) stays flush with the left edge.** The anchor is
  never pushed away from the left edge of the bar; it is the first widget of
  the segment area, exactly as in Dolphin.
- **The path packs left; the leftover sits next to the pencil.** The segment
  row has a single stretch at its **end** (never between segments), so the
  layout reads `🏠 ▼ › tail [free space] ✏`: the anchor is flush with the left
  edge, the segments pack against it with no gap in the middle of the path,
  and the free width is collected immediately before the pencil — bounded by
  the next hidden level, which is what makes the path fill the bar. Qt
  detail: with a chain of only `Fixed` items, `qGeomCalc()`'s "last resort"
  spreads the leftover equally around *every* item (segments drift apart as
  the window grows); one expansive item is required, hence the trailing
  stretch (see `docs/dolphin-reference.md` §4).
- **The search field keeps its fixed 220 px** and is never hidden by the
  breadcrumb. The available width for segments is
  `breadcrumb width − pencil − inner margins`, recomputed on resize.
- **Edit mode** (`Ctrl+L`, `F6`, pencil or clicking the empty area) replaces
  the segments with the full path in a `QLineEdit`; `Enter` navigates.

## 10. Cross-style testing

Geometry tests run under every installed QStyle (Breeze, Adwaita, Fusion,
Windows) via the `style` parametrized fixture in `tests/conftest.py`.  No
style-specific workarounds are used; explicit sizes, margins, and
`QFrame.NoFrame` keep rendering consistent across styles.
