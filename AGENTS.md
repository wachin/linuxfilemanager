# AGENTS.md

Working guide for AI agents and collaborators who continue the development of **Linux File Manager** (a file manager for Linux in Python + PyQt6). Read it in full before touching any code.

## Project goal

Build the best file manager for Linux focused on productivity: fast with keyboard and mouse, safe on delicate operations, capable in batch workflows, unobtrusive, and sustainable at the architecture level. The strategy, phases, backlog and decisions made live in **`ROADMAP.md`** (the main planning document).

## Golden rule

**Do not repeat previous work or re-develop what already exists.** Before implementing or proposing anything, check:

- `ROADMAP.md` (what is planned, decided or discarded).
- `README.md` (overview, installation, structure).
- `lfmapp/` (whether the capability already exists in code).
- `tests/` (what behaviour is already covered by tests).
- `docs/ux-flow-audit.md` and `docs/performance-baseline.md` (workflow audit and performance baseline).
- `docs/dolphin-reference.md` (where Dolphin/KIO implement the location bar and its collapse algorithm) and `docs/ui-design-spec.md`.
- **`docs/adr/`** (settled architectural decisions — see the rule below).

## Locked decisions (do not re-open or re-solve)

Some designs are already solved and **must not be extended or reimplemented**.
Read the matching ADR before touching that area, and treat "improving" it by
adding a second mechanism as a regression:

- **System icon loading — ADR-0002 (`docs/adr/ADR-0002-system-icon-loading.md`).**
  Icons are resolved **by name through the toolkit theme engine** (`QIcon.fromTheme`,
  the Qt analogue of Thunar's `gtk_icon_theme_lookup_*` + `gtk-update-icon-cache`),
  with a lazy, memoized, self-healing file-index fallback for the bare-`hicolor`
  case. **Never add a startup scan of the icon trees** (`discover_system_icons`,
  `Path.rglob`, `os.walk` over `~/.icons` / `/usr/share/icons`): that was the
  8-27 s cold-startup regression. This rule is enforced by
  `tests/test_ui_icons.py::IconLoadingIsLockedTests` — if those tests fail, restore
  the theme-engine path, do not delete the tests.

- **Compact and adaptive UI — ADR-0003 (`docs/adr/ADR-0003-compact-adaptive-ui.md`).**
  The interface is governed by a single density system (`lfmapp/ui/density.py`:
  compact / normal / comfortable tokens for row height, icon sizes, margins,
  spacing, button padding and font scale) and a responsive controller
  (`lfmapp/ui/responsive.py`) with hysteresis breakpoints. Rules:
  - No per-widget `setFixedWidth` / `setMaximumWidth` / `setFixedHeight` that
    prevent resizing or collapsing (e.g. the sidebar's old `setFixedWidth(220)`).
  - No inline `setStyleSheet` colors (e.g. `#3a9d23`, `#d85a5a`); use palette
    roles (`palette(window)`, `palette(highlight)`, …) instead so light, dark
    and high-contrast themes work.
  - Density tokens are the one source of truth; default is **compact** when the
    window height ≤ 800 px or the screen is ≤ 1366×768, otherwise normal.
  - Chrome budget at 1360×768 maximized: non-list chrome ≤ ~140 px, details
    view shows ≥ 24 compact rows.
  - **Row-height enforcement (`_RowHeightDelegate`) applies only to row-based
    views (Details, List, Flat).  The icon view disables it
    (`enforce_row_height=False`) so its `sizeHint` returns the icon-grid item
    size — icons are never squashed to ~24 px.**  `HighlightDelegate` is
    installed on all views but with `enforce_row_height=False` for the icon
    view.

- **Address bar layout — ADR-0004 (`docs/adr/ADR-0004-address-bar-kurlnavigator-layout.md`).**
  The location bar packs like KIO's `KUrlNavigator`: segments start right
  after the home/root anchor (never a gap in the middle of the path), the
  row's only stretch sits **at the end** so the free width collects next to
  the pencil, collapse happens only from the left via the ▼ drop-down (no
  middle ellipsis), and there is **exactly one home icon** (the address-bar
  one; the toolbar keeps Back / Forward / Up, `Go > Home` and `Alt+Home`
  still work). The trailing stretch is required: without an expansive item,
  Qt's `qGeomCalc()` spreads the leftover equally around every segment and
  the gaps grow with the window. Do not remove it, move it between segments,
  or re-add a toolbar Home button.

- **Roadmap status — `scripts/roadmap_status.py`.** Before finishing a task, run
  `python3 scripts/roadmap_status.py` and `pytest tests/test_roadmap_status.py`
  to validate that every ROADMAP.md status marker and heading roll-up is
  consistent. Keep `ROADMAP.md` checkboxes truthful (see "How to deliver work").
- **Cross-style UI testing — `scripts/run_style_tests.sh`.** Geometry tests are
  tagged with `@pytest.mark.geometry` and run once per installed QStyle
  (Breeze, Adwaita, Fusion, Windows) as separate processes via
  `scripts/run_style_tests.sh`. The test style is selected once at process
  start via the `LFM_TEST_STYLE` environment variable (set by
  `scripts/run_style_tests.sh`), not per-test, to avoid segfaults and event
  storms. An autouse leak guard in `tests/conftest.py` `deleteLater()`s all
  top-level widgets after each test to prevent widget leakage between style
  runs.

## Current architecture (important)

`lfmapp/ui/main_window.py` is now a **thin composer** (~370 lines). All logic lives in modules with a single responsibility:

| Layer | Location | Contents |
|---|---|---|
| Action registry | `lfmapp/actions/` | `ActionRegistry` (stable ids, enablement predicates), core command catalog (`catalog.py`), Qt adapter (`qt.py`) |
| Pure controllers | `lfmapp/controllers/` | `NavigationController`, `SelectionController`, `SearchController`, `ViewController` (per-folder view persistence), `AppState` (observable state) — no QMainWindow dependency, testable in isolation |
| Services | `lfmapp/services/` | `file_operations.py`, `operation_queue.py`, `trash_service.py`, `search_service.py`, `preview_worker.py`, tags, vault, network, terminal, etc. |
| UI widgets and mixins | `lfmapp/ui/` | `MainWindow` + per-concern mixins: `menu_bar_mixin`, `toolbar_mixin`, `context_menu_mixin`, `file_actions_mixin`, `transfer_actions_mixin`, `operation_center_mixin`, `history_actions_mixin`, `search_actions_mixin`, `palette_actions`, `central_status_mixin`, `tabs_navigation_mixin`, `view_controls_mixin`, `archive_tag_vault_mixin` |
| Model | `lfmapp/models/` | `file_system_model.py` |
| Core | `lfmapp/core/` | `config.py` (with key backfill), `paths.py`, `xdg.py`, `translator.py` |

Architecture rules:

- **Do not mix logic into `MainWindow`** (or a mixin) when it can live in a service or controller: pure logic goes to `controllers/` or `services/`; the mixin only wires UI → logic.
- The surfaces (menu, toolbar, context menu, palette, shortcuts) must consume the **same action registry** (`lfmapp/actions/`) and the same observable state (`AppState`), avoiding duplicated actions with contradictory states.
- Every new capability must be testable **without showing the whole window** (controller/service tests) in addition to the GUI tests.
- No ideas enter the roadmap without being aligned with the phases and architecture already defined.
- **Linux-only APIs and packages.** Every capability must be expressible with freedesktop/XDG mechanisms and the Python/system packages already inventoried in `ROADMAP.md` (Debian 13). Never introduce a Windows-only concept: drive letters, `\\` paths, `.lnk`, registry, NTFS ACLs, `\\`-prefixed UNC paths. If a reference (especially Directory Opus) suggests such a thing, translate it to its Linux analogue (`gio`/`gvfs` URIs, `xdg-mime`/`shared-mime-info`, freedesktop Trash, `icon-theme.cache`, `keyring`/`libsecret`, SFTP via `paramiko`, `rsync`, etc.). Runtime availability must be detected (`shutil.which`, import guard) and degrade with a clear message when missing.

## Design inspiration

The interaction ideas in the roadmap come from reference desktop file managers, originally adapted to Python + PyQt6 (see "Sources of Inspiration" in the README and at the end of the ROADMAP). **No code or text is copied from those sources**: only the interaction logic is studied and rewritten for this project.

For Dolphin specifically, `docs/dolphin-reference.md` is a maintained map of
the consulted files: the widget lives in `src/dolphinurlnavigator.*` and
`src/dolphinnavigatorswidgetaction.*`, while the right-to-left collapse logic
lives in KIO's `src/filewidgets/kurlnavigator.cpp`
(`KUrlNavigatorPrivate::updateButtonVisibility()`). Update that map whenever a
new reference file is needed.

**Directory Opus is a Windows file manager.** Only its *interaction* ideas were studied; the "Sources of Inspiration" platform note in the ROADMAP maps each to a Linux equivalent. When reading that inspiration, prefer the concrete Linux tooling listed there over the Windows mechanism it was derived from.

## How to test

Run from the repository root:

```bash
python3 -m pytest -q                 # full suite (minimum requirement: everything green before finishing)
python3 -m pytest tests/test_X.py    # a specific test file
python3 -m compileall lfmapp         # verify the whole package compiles
```

GUI tests use `QT_QPA_PLATFORM=offscreen` (headless). When you add a function, add its test too; when you refactor, keep the full suite green.

## Practical tips

- User configuration lives in `~/.local/share/linux-file-manager/config.json`. If something "does not reflect" recent changes, that directory can be deleted so it regenerates with the default values.
- `docs/ux-flow-audit.md` documents 18 known inconsistencies (T1–T18) found in the audit: they are task candidates when you touch their area.
- `docs/performance-baseline.md` records the measured timings and budgets. **System-icon loading is a locked decision (`docs/adr/ADR-0002`): resolve via `QIcon.fromTheme` + the theme-engine cache; never scan the icon trees at startup.** The historical cold-startup icon cost is already fixed; do not reintroduce scanning.

## How to deliver work

- Leave a clear summary of what was done, verified (green tests), including the paths of the files touched.
- **Keep `ROADMAP.md` checkboxes truthful.** A box must be `[x]` only if the capability is actually implemented and tested, and `[ ]` for anything still to develop — never mark something `[x]` whose own note says "pending". When you finish or partially finish an item, update its box and add a `→ …` note describing what is done and what remains, so the next agent knows the real state.
- If a change settles (or re-opens) an architectural decision, add or update an ADR in `docs/adr/` and, if it is now locked, list it under **Locked decisions** above.
- Respect the language of visible texts (translations via `self.tr(...)`). Repository documentation is written in English; the audit notes under `docs/` (`ux-flow-audit.md`, `performance-baseline.md`) are the only Spanish documents left.
