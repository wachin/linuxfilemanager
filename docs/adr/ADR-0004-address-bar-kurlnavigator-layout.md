# ADR-0004 — Address bar layout: KUrlNavigator packing (single trailing stretch, one home icon)

- **Date:** 2026-12-11
- **Status:** Accepted
- **Scope:** `lfmapp/ui/breadcrumb.py`, `lfmapp/ui/toolbar_mixin.py`,
  `lfmapp/ui/preferences_dialog.py`, `lfmapp/core/config.py`,
  `tests/test_chrome_budget.py`, `docs/ui-design-spec.md` §9,
  `docs/dolphin-reference.md` §4
- **Related:** ROADMAP.md Phase 14.2 / 14.2.1, ADR-0003 (compact UI)

## Context

Dolphin's location bar (`KUrlNavigator`, KIO `src/filewidgets/`) was studied
file by file (see `docs/dolphin-reference.md`). Two properties were
regressed or ambiguous in our bar:

1. **Gap in the middle of the path.** The segment row must pack from the
   home/root anchor so the path reads as one continuous chain
   `🏠 ▼ › tail`, with no free space between segments.
2. **Duplicate home icon.** The navigation toolbar carried its own Home
   button while the address bar already starts with the home icon — two
   identical icons in the same row, something Dolphin never shows.
3. **Where the free width goes.** An earlier interpretation put the stretch
   *after* the anchor (tail flush against the pencil). The settled policy is
   Dolphin's: the leftover may sit **next to the pencil**, bounded by the
   next hidden level, so the path fills the bar only as far as the next
   level fits.

A naive "remove the stretch" change made the segments **drift apart**: gaps
grew proportionally with the window width (41 px at 1360 px). The cause is
in Qt's layout engine, not in our code — `qGeomCalc()`
(`qlayoutengine.cpp`), in its "last resort" branch, distributes leftover
space **equally around every item** when the chain contains no *expansive*
item. Every segment button is `QSizePolicy.Fixed`, so the chain had none.

## Decision

1. **Segments pack left from the home/root anchor.** `_rebuild_buttons()`
   never places a stretch between segments; the row ends with
   `self._button_layout.addStretch(1)` — the single expansive item, placed
   **after** the last segment so the leftover accumulates immediately before
   the pencil (`🏠 ▼ › tail [free space] ✏`). The stretch is what keeps
   `qGeomCalc()` from spreading the row; it is not optional decoration.
2. **Collapse happens only from the left, only via the ▼ drop-down**
   (`DropDownButton`, a port of `KUrlNavigatorDropDownButton`). Whole
   segments disappear; folder names are never shortened in the middle; the
   drop-down menu lists exactly the hidden levels (`self._hidden`).
   The anchor (home icon, or `/`) is always the first widget and never
   pushed off the left edge.
3. **Exactly one home icon.** The toolbar Home button was removed
   (`toolbar_mixin.py` no longer creates it; `("home", "Home")` removed from
   `TOOLBAR_BUTTON_LABELS` and from the `toolbar_visible_buttons` default).
   Home remains reachable from the address bar's own icon, `Go > Home` and
   `Alt+Home`.
4. **Search field stays 220 px and the pencil stays flush against it**; the
   leftover budget is `breadcrumb width − pencil − inner margins`.

## Evidence

- KIO `kurlnavigator.cpp`: `KUrlNavigatorPrivate` constructor lays out
  `… → m_pathBox → badge → m_toggleEditableMode`, and the toggle is
  `QSizePolicy::Expanding` — in Dolphin the Expanding pencil is the item
  that absorbs the leftover. `updateButtonVisibility()` walks buttons
  right→left and never hides the last one.
- Qt `qlayoutengine.cpp` `qGeomCalc()`: without an expansive item, the
  extra space is split equally among all items (the observed drift).
- Tests (`tests/test_chrome_budget.py`): every gap between consecutive
  segments ≤ 16 px, anchor flush at the left edge, leftover before the
  pencil ≤ width of the right-most hidden level + button padding + slack,
  drop-down paint test, single-home-icon assertions. Green under every
  installed QStyle via `scripts/run_style_tests.sh`.
- Reference renders (kept in the repository as visual reference):
  `docs/images/ui/lfm-toolbar.png` (merged top row at 1360 px — anchor and
  ▶ packed left, 2 px gaps, free width collected next to the pencil) and
  `docs/images/ui/lfm-window.png` (full window).

## Rejected alternatives

- **Stretch after the anchor (tail flush against the pencil).** Leaves the
  free space in the middle of the path — the exact defect reported.
- **No stretch at all.** `qGeomCalc()`'s last resort spreads the leftover
  around every segment; the gaps grow with the window width.
- **Keeping the toolbar Home** (or hiding the address-bar home instead).
  Two identical icons in one row; Dolphin shows one.

## Consequences

- The trailing stretch and the single home icon are invariants of the
  location bar (see `docs/ui-design-spec.md` §9). "Simplifying" either —
  removing the spacer, moving it between segments, re-adding a toolbar
  Home — is a regression, not a cleanup.
- If the policy changes again (e.g. the user wants the tail flush against
  the pencil), amend this ADR rather than adding a second mechanism.
