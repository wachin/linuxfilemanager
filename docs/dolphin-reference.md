# Dolphin source map — location bar / breadcrumbs

Quick index of the Dolphin and KIO sources that explain how Dolphin's
**location bar** (breadcrumb) behaves. Use it before opening the big
`third-party/dolphin` tree: it points straight at the files and functions
that matter, so the next change does not start from a blind search.

> **Full report:** [`docs/third-party/dolphin-location-bar.md`](third-party/dolphin-location-bar.md)
> is the line-by-line technical description of the widget (pinned KIO `v6.13.0`
> + Dolphin `26.11` sources, verbatim C++ snippets, algorithms and interaction
> tables). This file stays the short index; that one is the specification.

> **Study only.** Dolphin is GPL and Linux File Manager is not a copy of it.
> We read the interaction logic and re-express it in Python + PyQt6. Never
> paste Dolphin/KIO code into this repository.

## Snapshot in this repository

| Item | Value |
|---|---|
| Path | `third-party/dolphin/` (git submodule, read-only) |
| Version (`CMakeLists.txt`) | `26.11.70` (KDE release-service branch 26.11) |
| Upstream | <https://invent.kde.org/system/dolphin> |

The pinned Dolphin tree does **not** contain the breadcrumb widget itself:
the collapsing logic lives in **KIO** (`KUrlNavigator`), which Dolphin links
against. KIO is not vendored here; the upstream files are listed in
[§3](#3-the-actual-collapsing-logic-kio--kurlnavigator).

## 1. Where to start (Dolphin tree)

| File | What it contains | Why it matters |
|---|---|---|
| `src/dolphinurlnavigator.h` | `class DolphinUrlNavigator : public KUrlNavigator` | Dolphin's thin subclass: visual state, read-only badge, key handling. |
| `src/dolphinurlnavigator.cpp` | `DolphinUrlNavigator::sizeHint()` (≈ lines 67-84), `visualState()` / `setVisualState()` | Shows the two modes: editable → line edit's `sizeHint`; breadcrumb → sum of the buttons' `minimumSizeHint`. |
| `src/dolphinurlnavigatorscontroller.h` / `.cpp` | Static registry of every navigator | Applies settings to all windows at once: `setUrlEditable`, `setShowFullPath`, `setHomeUrl`, places selector, completion mode. Start here to see *which options exist*. |
| `src/dolphinnavigatorswidgetaction.h` / `.cpp` | `DolphinNavigatorsWidgetAction` (`QWidgetAction`) and `createNavigatorWidget()` (≈ line 194) | **Key file for layout.** Builds a `QHBoxLayout` with a leading spacing widget, the `DolphinUrlNavigator`, trailing buttons and a **trailing spacing widget**, then embeds it in the toolbar. This is how the address bar stretches and how trailing controls are pinned right. |
| `src/dolphintabpage.cpp` | `insertNavigatorsWidget()` (≈ line 250) | Inserts the navigators widget into the tab's grid/toolbar, one navigator per split view. |
| `src/dolphinviewcontainer.cpp` | `m_urlNavigator{new DolphinUrlNavigator(url)}` (≈ line 73), `connectUrlNavigator()` (≈ line 279) | URL synchronisation between the view and the navigator. |
| `src/dolphinmainwindow.cpp` | `slotEditableStateChanged()` (≈ line 399), history actions (≈ lines 974-1075) | Non-widget concerns: toggling editable mode and wiring Back/Forward/Up. |
| `src/settings/interface/statusandlocationbarssettingspage.cpp` / `.h` | Preferences page | Exposes "editable location bar", "show full path", etc. |
| `src/settings/dolphin_statusandlocationbarssettings.upd` | KConfigXT schema | The canonical list of location-bar settings. |
| `doc/index.docbook` — section `id="location-bar"` (≈ line 545) | User documentation | Defines breadcrumb vs editable mode; notes that clicking the grey area right of the path enters edit mode. |
| `doc/locationbar-breadcrumb.png`, `doc/locationbar-editable.png` | Screenshots | Visual reference for the two modes. |

## 2. The algorithm in one paragraph

Dolphin does **not** shorten individual folder names. It lays the segments out
left to right, then measures the available width from the right edge: it walks
the buttons **from the last to the first**, hiding whole buttons that no longer
fit and **never hiding the last one**. When anything was hidden it shows a
single drop-down button — `KUrlNavigatorDropDownButton`, a small **downward
triangle** with the accessible name *"Go to Location on Path"* — positioned
**before** the visible segments, i.e. at the left end of the path; clicking it
opens a menu with the hidden levels. The final segment is always visible; the
beginning of the path is the only part that gets summarized.

## 3. The actual collapsing logic (KIO — `KUrlNavigator`)

Upstream: <https://invent.kde.org/frameworks/kio> → `src/filewidgets/`

The logic was verified against KIO `6.13` (the version installed on the
target Debian 13 system) and `master` at the time of writing.

| File | Function / lines | Relevance |
|---|---|---|
| `src/filewidgets/kurlnavigator.cpp` | `KUrlNavigatorPrivate::updateButtonVisibility()` (≈ lines 877-956) | **The algorithm.** `availableWidth = q->width()`; subtracts the always-visible widgets (`m_toggleEditableMode`, badge, places selector, scheme combo, `m_dropDownButton`, paddings); walks `m_navButtons` in reverse (`crbegin`→`crend`) subtracting `button->minimumWidth()`; hides a button when `availableWidth <= 0 && !isLastButton`; if anything was hidden, shows `m_dropDownButton`. |
| `src/filewidgets/kurlnavigator.cpp` | `KUrlNavigatorPrivate` constructor (≈ lines 304-333) | Layout order: places selector → scheme combo → **drop-down button (▼)** → `m_pathBox` (stretch 1) → badge → toggle-editable button. The drop-down therefore sits at the **start** of the path. |
| `src/filewidgets/kurlnavigator.cpp` | `KUrlNavigator::resizeEvent()` (≈ lines 1312-1318) | Re-runs `updateButtonVisibility()` on resize via `QTimer::singleShot(0, …)` so the hide/show pass happens after the final geometry is known. |
| `src/filewidgets/kurlnavigator.cpp` | `updateButtons()`, `appendWidget()` | Creates/destroys one `KUrlNavigatorButton` per path segment, inserted left of the badge container. |
| `src/filewidgets/kurlnavigatorbutton.cpp`, `kurlnavigatorbuttonbase.cpp` | button painting | Segment text, hover/active painting, separators. |
| `src/filewidgets/kurlnavigatordropdownbutton.cpp`, `kurlnavigatormenu.cpp` | `KUrlNavigatorDropDownButton` | The ▼ drop-down: `sizeHint().width = height / 2`, `paintEvent()` draws a downward triangle, and its menu lists the hidden parent folders. |
| `src/filewidgets/kurlnavigatortogglebutton.cpp` | mode toggle | Breadcrumb ↔ editable switch (the pencil/check equivalent). |
| `src/filewidgets/kurlnavigatorpathselectoreventfilter.cpp` | grey-area click | Turns a click on the empty area into edit mode. |

To fetch the current upstream copy without cloning:

```bash
curl -L -o /tmp/kurlnavigator.cpp \
  'https://invent.kde.org/api/v4/projects/2729/repository/files/src%2Ffilewidgets%2Fkurlnavigator.cpp/raw?ref=master'
```

(Project id `2729` = `frameworks/kio`; the same URL works with `ref=6.13.0`
or any release tag.)

## 4. Mapping to Linux File Manager

Our implementation follows the same model, including the drop-down: the marker
is a `DropDownButton` (a painted downward triangle) whose menu lists exactly the
levels that were dropped from the left.

| Dolphin / KIO | Linux File Manager (`lfmapp/ui/breadcrumb.py`) |
|---|---|
| Toolbar `QWidgetAction` with leading + trailing spacers (`dolphinnavigatorswidgetaction.cpp`) | `BreadcrumbPathBar` is added to the `QToolBar`; the segment area is the expanding item and holds the bar's free space. |
| Breadcrumb mode makes the edit toggle expand and paints its icon right-aligned (`m_toggleEditableMode->setSizePolicy(QSizePolicy::Expanding, …)`, `KUrlNavigatorToggleButton::paintEvent` → `Qt::AlignRight`) | Our pencil is always visible and small, so the leftover width is collected by a single stretch at the **end** of the segment row, immediately before the pencil: the anchor stays flush left, the segments stay packed against it, and free space never lands in the middle of the path. |
| `KUrlNavigatorPrivate::updateButtonVisibility()` — walk buttons right→left, hide until the last | `_calculate_display_segments()` — `tail_from_right()` keeps the right-most contiguous segments, drops the rest. |
| Drop-down (▼) button placed before `m_pathBox`, menu of the hidden folders | `DropDownButton` inserted after the anchor's free space, `setMenu(_build_hidden_menu())`; `self._hidden` records the dropped levels. |
| Last button never hidden | Last segment always kept (step 2/3/4 of the algorithm). |
| `KUrlNavigator::resizeEvent()` → `QTimer::singleShot(0, …)` | `resizeEvent()` → `_update_available_width()` with a re-entrancy guard. |
| Editable mode replaces the buttons with a `QLineEdit` | `enter_edit_mode()` / `leave_edit_mode()` (`Ctrl+L`, `F6`, pencil button). |

Dolphin's `kurlnavigatorpathselectoreventfilter.cpp` turns a click on the grey
area into edit mode; we get the same behaviour from
`BreadcrumbPathBar.setFocusPolicy(ClickFocus)` + `focusInEvent()`.

### Why the stretch sits at the end (Qt layout engine)

KIO gets its packed row for free: `m_toggleEditableMode` is
`QSizePolicy::Expanding`, so it is the one *expansive* item that absorbs the
leftover width. Qt's box-layout engine (`qGeomCalc()` in
`qlayoutengine.cpp`) only behaves that way when the chain contains an
expansive item: **with every item `Fixed`, its "last resort" branch spreads
the extra space equally around each item**, so the segments drift apart as
the window grows (gaps grow proportionally to the width). This is the exact
opposite of Dolphin's look and the reason a naive "remove the stretch" change
regresses.

`BreadcrumbPathBar._rebuild_buttons()` therefore ends with
`self._button_layout.addStretch(1)` — **after** the last segment, never
between segments. The result matches KIO's behaviour with a small pencil:
`🏠 ▼ › tail [free space] ✏` — the path packs from the home/root anchor, and
the free width accumulates immediately before the pencil, bounded by the next
hidden level (so the path fills the bar only as far as the next level fits).

## 5. Quick search recipes

```bash
# Every place the navigator is created or connected
grep -rn "DolphinUrlNavigator\|connectUrlNavigator" third-party/dolphin/src

# How the toolbar embeds it
grep -rn "createNavigatorWidget\|trailingSpacing\|leadingSpacing" \
  third-party/dolphin/src/dolphinnavigatorswidgetaction.cpp

# Settings that affect the location bar
grep -rn "editableUrl\|showFullPath" \
  third-party/dolphin/src/settings/dolphin_statusandlocationbarssettings.upd

# The collapse algorithm (KIO, fetch first — see §3)
grep -n "updateButtonVisibility\|m_dropDownButton\|availableWidth" /tmp/kurlnavigator.cpp
```

## 6. Keeping this map fresh

- If the Dolphin submodule is updated, re-check the line ranges above; the
  function names are stable, the numbers are not.
- If KIO is upgraded, re-fetch `kurlnavigator.cpp` and confirm that
  `updateButtonVisibility()` still walks the buttons in reverse and still
  exempts the last one.
- Record any *new* reference file you needed in the relevant row of §1/§3 so
  the next agent does not have to rediscover it.
