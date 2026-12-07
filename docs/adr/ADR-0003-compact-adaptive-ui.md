# ADR-0003 — Compact and adaptive interface (UX/UI density redesign)

- **Date:** 2026-12-07
- **Status:** Accepted
- **Scope:** `lfmapp/ui/density.py`, `lfmapp/ui/responsive.py`, `lfmapp/ui/toolbar_mixin.py`,
  `lfmapp/ui/central_status_mixin.py`, `lfmapp/ui/sidebar.py`, `lfmapp/ui/preview_panel.py`,
  `lfmapp/ui/selection_bar.py`, `lfmapp/ui/tabs_navigation_mixin.py`,
  `lfmapp/ui/main_window.py`, `lfmapp/core/config.py`, `tests/test_density.py`,
  `tests/test_responsive.py`, `tests/test_chrome_budget.py`, `scripts/ui_snapshots.py`
- **Related:** ROADMAP.md Phase 14, `docs/ui-design-spec.md`

## Context

The file manager's interface scores about 2/10 for UX/UI. On a 1360×768 screen,
roughly 330 px of 768 px is chrome (menu, toolbar, path row, tabs, selection bar,
column header, status bar), leaving only ~10 rows of the file list visible.
Specific problems:

- Two toolbars side by side (navigation toolbar + context toolbar).
- Duplicate, ambiguous "(i)" icons: the checkable Preview panel toggle and the
  context toolbar Preview action use the same `dialog-information` icon.
- A full-width path row with a `Path:` label and three text buttons (`Go`,
  `Search`, `Filters…`).
- A tab bar that is always shown, even with a single tab.
- A permanent selection bar with seven text+icon buttons.
- A sidebar with a fixed width of 220 px (`setFixedWidth(220)`), so it cannot be
  resized or collapsed by the splitter.
- A preview panel limited to 200–300 px with a big title, gallery (170 px),
  details box (180 px), and no close button inside the panel.
- Details view uses 22 px icons plus default row padding; list view uses 48 px icons.
- A status bar with three stretch labels, a jobs button and a green/red
  "Persist: On/Off" pill with hard-coded colors.
- Hard-coded `setStyleSheet` colors and fixed sizes scattered across widgets.

## Decision

Introduce a single source of truth for UI density and responsive behavior:

1. **`lfmapp/ui/density.py`** — named tokens for three densities
   (`compact`, `normal`, `comfortable`) covering row height, icon sizes
   (details 16–18 px, list 24–32 px, icon view 48–96 px), toolbar icon size,
   margins, spacing, button padding and font scale. Default is **compact** when
   the window height ≤ 800 px or the screen is ≤ 1366×768, otherwise normal. A
   Preferences option (Auto / Compact / Normal / Comfortable) is persisted in
   `config.py` with automatic key backfill.

2. **`lfmapp/ui/responsive.py`** — a small controller driven by the window's
   width (and height) with hysteresis so it doesn't flicker. Breakpoints:
   ≥ 1280 px (sidebar + list + optional preview), 1000–1279 px (narrower
   sidebar; preview auto-hidden unless pinned), 700–999 px (sidebar becomes an
   icon rail; toolbar overflow `»`), < 700 px (sidebar hidden, toggle with
   `F9`; single-row toolbar with overflow). Height ≤ 720 forces compact density
   and hides tab bar/status extras first. Usable down to 640×480.

3. **Chrome budget** — merge navigation toolbar and path bar into one row
   (~32 px) with an editable breadcrumb path bar; remove the `Path:` label and
   `Go` button; hide the tab bar when there is only one tab; the selection bar
   appears only while something is selected (single slim row ≤ 28 px); one
   compact status bar line (~22 px) with the **Persist pill removed** (feature
   stays reachable from `View > Remember folder view` and Preferences).

4. **Sidebar** — resizable (min ~48 px icon rail, default ~170 px, max ~320 px),
   collapsible by dragging or with a toolbar/View toggle and `F9`; remembers
   width and state. Five tabs reduced to an icon-only strip with tooltips.

5. **Preview panel** — default hidden unless the user enabled it before
   (`config.preview_visible`). Distinct toolbar button with a
   "sidebar-right / view-preview" icon, `View > Preview panel` (checked state),
   shortcut `F11` or `Alt+P`, plus a small ✕ close button in the panel header.
   Resizable (min ~160 px, no max); auto-hides when the window is narrow and
   restores when there is room again without overwriting the saved preference.

6. **No new business logic in `MainWindow`** — new UI code goes in
   `density.py`, `responsive.py`, and the existing per-concern mixins.
   `MainWindow` stays a thin composer.

7. **Styling** — replace scattered `setFixedWidth`, `setMaximum*`, margins and
   `setStyleSheet` colors with density tokens and palette roles
   (`palette(window)`, `palette(highlight)`, …). No hard-coded
   `#3a9d23`-style colors. Respect HiDPI and the system Qt theme; do not force
   a style.

## Consequences

### Positive

- The file list gains vertical space: at 1360×768 maximized, ≥ 24 compact rows
  are visible and non-list chrome is ≤ ~140 px.
- The sidebar can be resized or collapsed (`F9`), giving the list more room on
  small screens.
- The preview panel is clearly optional and discoverable, with a close button
  that never loses the selection.
- The context toolbar is removed; its actions move to the context menu, the
  selection bar and the command palette, eliminating duplicate icons.
- All user-visible actions remain reachable by menu, shortcut and command
  palette (ActionRegistry); toolbar icons are shortcuts, not the only access.
- Light, dark and high-contrast themes work via palette roles.

### Negative / trade-offs

- Removing the context toolbar and the "Persist: On/Off" pill removes visible
  surfaces; replacements are documented in ROADMAP.md Phase 14, README.md and
  the changelog.
- Existing tests that referenced removed widgets (`status_view_persistence`,
  `context_toolbar`, the always-visible selection bar, `Fixed` sidebar width)
  must be updated instead of deleting coverage.
- The sidebar's old `setFixedWidth(220)` is removed; code that assumed a fixed
  sidebar width must use the splitter instead.

### Risks

- Startup and folder-open speed must not regress: no new work on the GUI thread,
  no new startup scans. Verified with `scripts/bench_startup.py` and
  `scripts/bench_folder_open.py` before and after the change; results recorded
  in `docs/performance-baseline.md`.
- The responsive controller must not flicker: hysteresis on breakpoint
  transitions is required.
- Wayland and X11 must behave the same: no reliance on `move()` or global
  coordinates.

## Related records

- `docs/adr/ADR-0002-system-icon-loading.md` — icon loading remains via
  `QIcon.fromTheme`; no startup icon-tree scans are reintroduced.
- `docs/ui-design-spec.md` — density tokens, breakpoints, layout diagram and
  before/after measurements.
- ROADMAP.md Phase 14 — acceptance criteria and roll-up markers.
