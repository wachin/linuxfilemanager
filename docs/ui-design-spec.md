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
| Selection bar height | ≤ 28 px | ≤ 30 px | ≤ 34 px |
| Status bar height | ~22 px | ~24 px | ~28 px |
| Sidebar min width | ~48 px | ~56 px | ~64 px |
| Sidebar default width | ~170 px | ~190 px | ~220 px |
| Sidebar max width | ~320 px | ~360 px | ~400 px |
| Preview panel min width | ~160 px | ~180 px | ~200 px |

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
| Navigation toolbar | ~34 px | merged into path row |
| Context toolbar | ~34 px | removed |
| Path row | ~34 px | merged into toolbar row (~32 px total) |
| Tab bar | ~30 px | hidden when one tab (0 px) |
| Selection bar | ~34 px | 0 px when nothing selected; ≤ 28 px when selected |
| Column header | ~24 px | ~20 px (compact) |
| Status bar | ~26 px | ~22 px |
| Persist pill | ~24 px | removed |
| **Total chrome** | **~330 px** | **≤ ~140 px** |
| List rows visible | ~10 | ≥ 24 |

## 4. Layout diagram (ASCII)

```
+-----------------------------------------------------------------------+
| Menu bar (hideable, Ctrl+M)                                           |  ~26 px
+----------------------+------------------------------------------------+  ~32 px
| Back Fwd Up Home     | [breadcrumbs path bar………………………] [search ǃ] |  ← one row
+----------------------+------------------------------------------------+
| [tab bar: only if >1 tab]                                               |  0 or ≤26 px
+---------------------+-------------------------------------------------+
| Sidebar (icon rail or labels, resizable, F9) | Main file list         |
|  [icon rail / tabs]  | [column header]                                    |
|                      | [selection bar: only when selection, ≤ 28 px]      |
|                      | [file list rows … ≥ 24 visible]                    |
+---------------------+-------------------------------------------------+
| [optional preview panel, resizable, ✕ close]                          |  auto-hidden when narrow
+-----------------------------------------------------------------------+
| Status bar: N items · M selected (size) · free space   [jobs btn]     |  ~22 px
+-----------------------------------------------------------------------+
```

## 5. Before / after measurements

Measured with real rendered geometry (delegate sizeHint / visualRect, same
Fusion QStyle as the reference screenshots) via
`tests/test_chrome_budget.py` at 1360×768 and ~980×650, offscreen Qt.

| Metric | Before (reference screenshot) | After (measured) |
|---|---|---|
| Details row height | ~30 px | 24 px |
| Details icon size | 22 px | 16 px |
| Sidebar row height | ~34 px | ~24 px |
| Tab bar height | ~36 px | 0 px (one tab) / ≤ 26 px |
| Selection bar height | ~45 px | 0 px (empty) / 28 px |
| Status bar height | ~40 px | ~22 px |
| Non-list chrome height | ~330 px | 85 px |
| Details rows @ 1360×768 | ~10 | 27 |
| Details rows @ 980×650 | ~10 | 22 |

Chrome budget (1360×768): toolbar (~32 px) + status bar (~22 px) + hidden
tab bar (0 px) + hidden selection bar (0 px) = **85 px**, well under the
≤ 140 px target, and the details view shows **27 rows** (≥ 24 target).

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
