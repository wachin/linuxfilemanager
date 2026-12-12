# How the Dolphin location bar works (KUrlNavigator) — technical report

A precise, self-contained description of the **address bar (breadcrumb
location bar)** of the KDE file manager *Dolphin*, reconstructed line by line
from the pinned sources. Written so it can be quoted directly in an AI chat
or used as the specification for a re-implementation (this repository
re-expresses the behaviour in Python/PyQt6 — see
[`docs/adr/ADR-0004-address-bar-kurlnavigator-layout.md`](../adr/ADR-0004-address-bar-kurlnavigator-layout.md)).

> **Provenance rule.** Every code block below is quoted verbatim from the
> pinned files and annotated with `path:line`. Line numbers are valid for the
> exact revisions listed next; they drift on upstream `master`.

## 0. Sources, versions and integrity

| What | Pinned value |
|---|---|
| Dolphin source (vendored) | `third-party/dolphin/` @ `590e097ecc67ad79c04092a54b8fb9e2f9874272` (`26.11.70`, release-service branch, 2026-09-04) |
| KIO source (canonical for this report) | tag **`v6.13.0`** of <https://invent.kde.org/frameworks/kio> (GitLab project id `2729`), path `src/filewidgets/` |
| KIO actually installed on the target Debian 13 system | `libkf6kiofilewidgets6 6.13.0-6` (`dpkg -l`) — matches the tag above |
| Dolphin actually installed on the target system | `dolphin 25.04.3` (`/usr/bin/dolphin`) |
| Licence of the quoted code | KIO: `LGPL-2.0-or-later` / `LGPL-2.1-only`; Dolphin: `LGPL-2.1-only OR LGPL-3.0-only OR LicenseRef-KDE-Accepted-LGPL` (SPDX headers). Quoted here for study with attribution; **no code is copied into this repository**. |

### KIO files quoted in this report (sha256 of the fetched `v6.13.0` blobs)

| File (upstream path `src/filewidgets/`) | Lines | sha256 |
|---|---|---|
| `kurlnavigator.cpp` | 1429 | `79bf7ce82cb9f7b0f4357d0eb19a62cd9081cede68abc32b1ee86830ed0d7b33` |
| `kurlnavigatorbutton.cpp` | 734 | `eae714d11e2ae2fed54c82b251bccb6eb775a262cffa94f37da079a001368783` |
| `kurlnavigatorbuttonbase.cpp` | 130 | `ac9dfcd1c0c2313531100704535c21a3591dcbccabb1d49286e6701d148482d1` |
| `kurlnavigatordropdownbutton.cpp` | 74 | `f3a609c378bb52f94c85201331bf0da93427e9c29c1b29279545f6081ba1b8f7` |
| `kurlnavigatortogglebutton.cpp` | 93 | `4286f74feb718a10f56735387af34a8dc48b0d66d3d4e9c543ee4adf057f70f9` |
| `kurlnavigatormenu.cpp` | 87 | `6cd270a632328eb0e517f21fd21540fa9a53e77189d372a8cf710c36d639812e` |
| `kurlnavigatorpathselectoreventfilter.cpp` | 46 | `174a1f398f72a9f2a640001f96ad47c9b69e649f2a0ee10805e5b2194682612f` |
| `kurlnavigator.h` | 493 | `9e91b87d13e33b17e29371d6a19a70f6f23ba46c29dccdddd9e12af2cbb2e812` |

Fetch a file (GitLab raw API; project `2729` = `frameworks/kio`):

```bash
curl -L -o kurlnavigator.cpp \
  'https://invent.kde.org/api/v4/projects/2729/repository/files/src%2Ffilewidgets%2Fkurlnavigator.cpp/raw?ref=v6.13.0'
```

Private headers are named `*_p.h` (there is **no** `kurlnavigator_p.h` in
6.13 — `KUrlNavigatorPrivate` is declared inside `kurlnavigator.cpp`).

### Version-sensitive behaviour (read before quoting line numbers)

| Behaviour | `v6.13.0` (installed on Debian 13) | `≥ 6.14.0` | `≥ 6.23.0` |
|---|---|---|---|
| Separator drawn inside every crumb | `QStyle::CE_Splitter` line at the button's right edge (`kurlnavigatorbutton.cpp:266`) | **Arrow** `PE_IndicatorArrowRight` at the right of the text — commit `7067680d` *"KUrlNavigatorButton: Use arrow as separators"* (2025-04-04) | same arrow |
| Folder icon inside every crumb | drawn (`setIcon(QIcon::fromTheme(KIO::iconNameForUrl(...)))`, `kurlnavigatorbutton.cpp:90`) | drawn | **removed** — commit `79765b97` *"KUrlNavigatorButton: Don't set a button icon"* (2026-01-06); crumbs are text-only |
| Region that opens the sub-folder menu on press | left region of the button, `isAboveIcon()` (`:659`) | right region where the arrow sits, `isAboveSeparator()` (`:679` on master) | same |

Everything else in this report is identical across those versions.

---

## 1. Two layers: Dolphin on top of KIO

The widget is **not** implemented in Dolphin. Dolphin subclasses it and embeds
it; the whole logic lives in the KIO framework (`kfilewidgets`):

| Layer | Class | File |
|---|---|---|
| Dolphin (embedding) | `DolphinNavigatorsWidgetAction : QWidgetAction` | `third-party/dolphin/src/dolphinnavigatorswidgetaction.cpp` |
| Dolphin (subclass) | `DolphinUrlNavigator : KUrlNavigator` | `third-party/dolphin/src/dolphinurlnavigator.cpp` |
| KIO (the widget) | `KUrlNavigator : QWidget` + `KUrlNavigatorPrivate` | `src/filewidgets/kurlnavigator.cpp` (KIO) |
| KIO (one path level) | `KUrlNavigatorButton : KUrlNavigatorButtonBase` | `src/filewidgets/kurlnavigatorbutton.cpp` |
| KIO (shared button base) | `KUrlNavigatorButtonBase : QPushButton` | `src/filewidgets/kurlnavigatorbuttonbase.cpp` |
| KIO (collapse marker ▶) | `KUrlNavigatorDropDownButton` | `src/filewidgets/kurlnavigatordropdownbutton.cpp` |
| KIO (breadcrumb ↔ edit toggle) | `KUrlNavigatorToggleButton` | `src/filewidgets/kurlnavigatortogglebutton.cpp` |
| KIO (drop-down menus) | `KUrlNavigatorMenu : QMenu`, `KUrlNavigatorPathSelectorEventFilter` | `kurlnavigatormenu.cpp`, `kurlnavigatorpathselectoreventfilter.cpp` |
| KIO (history/URL state) | `KCoreUrlNavigator` | `kcoreurlnavigator.cpp` (not quoted here) |

### Widget tree inside `KUrlNavigator`

```
KUrlNavigator (QHBoxLayout m_layout: spacing 0, margins 0)
├── KUrlNavigatorPlacesSelector   "places" chip      (optional)
├── KUrlNavigatorSchemeCombo      protocol combo     (hidden in breadcrumb mode)
├── KUrlNavigatorDropDownButton   ▶ collapse marker
├── KUrlComboBox m_pathBox        path editor        (stretch = 1; hidden in breadcrumb mode)
│     └── one KUrlNavigatorButton per path level     (inserted left of badge+toggle)
├── QWidget m_badgeWidgetContainer  e.g. Dolphin's read-only badge
└── KUrlNavigatorToggleButton     pencil / ✔ toggle  (Expanding in breadcrumb mode)
```

---

## 2. Layout construction

`KUrlNavigatorPrivate::KUrlNavigatorPrivate()` — `kurlnavigator.cpp:211`:

```cpp
    m_layout->setSpacing(0);                    // kurlnavigator.cpp:216
    m_layout->setContentsMargins(0, 0, 0, 0);   // kurlnavigator.cpp:217
```

```cpp
    if (m_placesSelector != nullptr) {
        m_layout->addWidget(m_placesSelector);          // kurlnavigator.cpp:303
    }
    m_layout->addWidget(m_schemes);                     // :305
    m_layout->addWidget(m_dropDownButton);              // :306
    m_layout->addWidget(m_pathBox, 1);                  // :307  ← the ONE stretch (factor 1)
    m_layout->addWidget(m_badgeWidgetContainer);        // :308
    m_layout->addWidget(m_toggleEditableMode);          // :309
```

Path buttons are **not** added where you might expect; they are inserted just
before the badge and the toggle, i.e. after the drop-down:

```cpp
void KUrlNavigatorPrivate::appendWidget(QWidget *widget, int stretch)
{
    // insert to the left of: m_badgeWidgetContainer, m_toggleEditableMode
    m_layout->insertWidget(m_layout->count() - 2, widget, stretch);   // kurlnavigator.cpp:323-327
}
```

Consequences:

* In **breadcrumb mode** `m_pathBox` is hidden, so the layout has exactly one
  expanding/free cell — but note that free space is *not* given to the
  buttons: see §3, the Expanding toggle absorbs it.
* In **editable mode** `m_pathBox` is shown and `m_toggleEditableMode` becomes
  `Fixed` (§3), so the editor takes all free space.
* Constants: navigator inner padding `m_padding = 4`
  (`kurlnavigator.cpp:203`), navigator `setMinimumWidth(100)` (`:1035`),
  toggle `setMinimumWidth(20)` (`:297`).

---

## 3. The two modes, and why the "grey area" is a button

`KUrlNavigatorPrivate::updateContent()` — `kurlnavigator.cpp:688`, condensed
(the two branches are verbatim):

```cpp
    if (m_editable) {
        m_schemes->hide();
        m_dropDownButton->hide();
        m_badgeWidgetContainer->hide();

        deleteButtons();                                                    // :700
        m_toggleEditableMode->setSizePolicy(QSizePolicy::Fixed, QSizePolicy::Preferred);   // :701
        q->setSizePolicy(QSizePolicy::Minimum, QSizePolicy::Fixed);         // :702

        m_pathBox->show();
        m_pathBox->setUrl(currentUrl);
        ...
    } else {
        m_pathBox->hide();
        m_badgeWidgetContainer->show();

        m_schemes->hide();

        m_toggleEditableMode->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Preferred); // :715
        q->setSizePolicy(QSizePolicy::Expanding, QSizePolicy::Fixed);                        // :716

        // Calculate the start index for the directories that should be shown as buttons
        // and create the buttons
        ...
        const int startIndex = placePath.count(QLatin1Char('/'));          // :731
        updateButtons(startIndex);                                         // :733
    }
```

**Key fact:** in breadcrumb mode the toggle button is `QSizePolicy::Expanding`
(`:715`). Because `m_pathBox` is hidden, the toggle stretches across *all*
free width to the right of the badge, yet `KUrlNavigatorToggleButton::paintEvent`
paints **nothing** when it is unchecked and not hovered
(`kurlnavigatortogglebutton.cpp:57-75`):

```cpp
void KUrlNavigatorToggleButton::paintEvent(QPaintEvent *event)
{
    QPainter painter(this);
    painter.setClipRect(event->rect());

    // Draws the dialog-ok icon if checked, open-for-editing when unchecked
    const QSize tickIconSize = QSize(s_iconSize, s_iconSize).expandedTo(iconSize());
    if (isChecked()) {
        drawHoverBackground(&painter);
        m_pixmap = QIcon::fromTheme(QStringLiteral("dialog-ok")).pixmap(tickIconSize, devicePixelRatioF());
        style()->drawItemPixmap(&painter, rect(), Qt::AlignCenter, m_pixmap);
    } else {
        const bool isHighlighted = isDisplayHintEnabled(EnteredHint) || isDisplayHintEnabled(DraggedHint) || isDisplayHintEnabled(PopupActiveHint);
        if (isHighlighted) {
            m_pixmap = QIcon::fromTheme(QStringLiteral("open-for-editing")).pixmap(tickIconSize, devicePixelRatioF());
            style()->drawItemPixmap(&painter, rect(), Qt::AlignRight | Qt::AlignVCenter, m_pixmap);
        }
    }
}
```

So the handbook's *"clicking in the gray area to the right of the path with
the LMB switches the location bar to editable mode"*
(`third-party/dolphin/doc/index.docbook`, section `location-bar-editable`) is
literally a click on the **Expanding toggle button**, which draws nothing
until hover (then the `open-for-editing` pencil appears right-aligned) or
until checked (then the `dialog-ok` check mark is centred — *"click the check
mark at the right of the location bar … to switch back"*).

Mode switch, `KUrlNavigatorPrivate::switchView()` — `kurlnavigator.cpp:546`:

```cpp
void KUrlNavigatorPrivate::switchView()
{
    m_toggleEditableMode->setFocus();
    m_editable = !m_editable;
    m_toggleEditableMode->setChecked(m_editable);
    updateContent();
    if (q->isUrlEditable()) {
        m_pathBox->setFocus();
    }

    q->requestActivation();
    Q_EMIT q->editableStateChanged(m_editable);
}
```

| | Breadcrumb mode | Editable mode |
|---|---|---|
| `m_pathBox` (editor) | hidden | shown, holds the URL |
| path buttons | one per level (§4) | `deleteButtons()` |
| ▶ drop-down | normal | hidden |
| toggle policy | `Expanding` — absorbs the free width | `Fixed` — small ✔ at the right end |
| navigator policy | `Expanding, Fixed` | `Minimum, Fixed` |

Frame painting: `KUrlNavigator::paintEvent()` (`kurlnavigator.cpp:1411`)
draws `PE_FrameLineEdit` with `State_Sunken`, and switches the background to
`QPalette::Highlight` while the widget has focus — the bar looks like a line
edit in both modes.

---

## 4. One button per path level

`KUrlNavigatorPrivate::updateButtons(int startIndex)` — `kurlnavigator.cpp:735`:

```cpp
    const QString path = currentUrl.path();

    const int oldButtonCount = m_navButtons.count();

    int idx = startIndex;
    bool hasNext = true;
    do {
        const bool createButton = (idx - startIndex) >= oldButtonCount;
        const bool isFirstButton = (idx == startIndex);
        const QString dirName = path.section(QLatin1Char('/'), idx, idx);
        hasNext = isFirstButton || !dirName.isEmpty();
        if (hasNext) {
            KUrlNavigatorButton *button = nullptr;
            if (createButton) {
                button = new KUrlNavigatorButton(buttonUrl(idx), q);
                button->installEventFilter(q);
                button->setForegroundRole(QPalette::WindowText);
                ...
                appendWidget(button);
            } else {
                button = m_navButtons[idx - startIndex];
                button->setUrl(buttonUrl(idx));
            }

            if (isFirstButton) {
                button->setText(firstButtonText());
            }
            button->setActive(q->isActive());
            ...
            ++idx;
            button->setActiveSubDirectory(path.section(QLatin1Char('/'), idx, idx));
        }
    } while (hasNext);
```

* **Start index.** `updateContent()` computes `startIndex` as the number of
  `/` in the *place* path (e.g. `/home/user` → `2`), so the first button is
  the current place ("Home", "root", …). With *Show Full Path* enabled the
  place URL is discarded (`retrievePlaceUrl()` — `kurlnavigator.cpp:1014` —
  returns the current URL with an **empty path**), `startIndex` becomes `0`
  and the path is shown from `/`.
* **First button label**, `firstButtonText()` — `kurlnavigator.cpp:932`:
  the place text (`m_placesSelector->selectedPlaceText()`), else `/` for local
  files, else the `title` query item, else `scheme:` (+ host).
* **Button URL**, `buttonUrl(index)` — `kurlnavigator.cpp:971`: the current
  URL with `path = path.section('/', 0, index)` (index `0` → `/`), keeping
  scheme/host — so remote URLs (FTP, SFTP…) keep their authority.
* **Reuse instead of re-create:** existing buttons are updated via
  `setUrl()`, surplus buttons are `hide()` + `deleteLater()` (`:797-811`).
* **Active sub-directory:** each button receives the *next* path segment as
  `setActiveSubDirectory()`; the **last** button (the current folder) gets an
  empty string — that is what makes it **bold** (§5).
* The drop-down's tooltip is set here too (`:813-817`) and
  `updateButtonVisibility()` runs at the end (`:819`).

Signal wiring (`:754-766`): every button's `navigatorButtonActivated` goes to
`slotNavigatorButtonClicked()` (§9), and `finishedTextResolving` re-runs
`updateButtonVisibility()` (§5, asynchronous name resolution).

---

## 5. Anatomy of one segment button

### 5.1 Size: text + padding, clamped to [40, 150]

```cpp
QSize KUrlNavigatorButton::sizeHint() const
{
    QFont adjustedFont(font());
    adjustedFont.setBold(m_subDir.isEmpty());
    // preferred width is textWidth, iconWidth and padding combined
    // add extra padding in end to make sure the space between divider and button is consistent
    // the first padding is used between icon and text, second in the end of text
    const int width = QFontMetrics(adjustedFont).size(Qt::TextSingleLine, plainText()).width() + iconWidth() + (m_padding * 2);
    return QSize(width, KUrlNavigatorButtonBase::sizeHint().height());
}                                                             // kurlnavigatorbutton.cpp:127-136
```

```cpp
void KUrlNavigatorButton::updateMinimumWidth()
{
    const int oldMinWidth = minimumWidth();

    int minWidth = sizeHint().width();
    if (minWidth < 40) {
        minWidth = 40;
    } else if (minWidth > 150) {
        // don't let an overlong path name waste all the URL navigator space
        minWidth = 150;
    }
    if (oldMinWidth != minWidth) {
        setMinimumWidth(minWidth);
    }
}                                                             // kurlnavigatorbutton.cpp:678-692
```

Two hard rules that define the whole layout:

1. **Minimum = sizeHint clamped to 40…150 px.** A long folder name never
   demands more than 150 px; the collapse algorithm (§6) budgets with these
   minimums.
2. **Bold ⇔ current folder:** `adjustedFont.setBold(m_subDir.isEmpty())` —
   `m_subDir` is empty only for the last button (§4).

### 5.2 Clipped text = gradient fade + tooltip, never "…"

```cpp
    const bool clipped = isTextClipped();                       // :219
    QRect textRect(textLeft, 0, textWidth, buttonHeight);
    if (clipped) {
        QColor bgColor = fgColor;
        bgColor.setAlpha(0);
        QLinearGradient gradient(textRect.topLeft(), textRect.topRight());
        if (leftToRight) {
            gradient.setFinalStop(QPoint(gradient.finalStop().x() - m_padding, gradient.finalStop().y()));
            gradient.setColorAt(0.8, fgColor);
            gradient.setColorAt(1.0, bgColor);
        }
        ...
        QPen pen;
        pen.setBrush(QBrush(gradient));
        painter.setPen(pen);
    }                                                           // :219-237 (v6.13)
```

`isTextClipped()` (`:665`) compares the text against the button width minus
padding (minus `iconWidth()` when the button is not the last one); when the
text is clipped, `enterEvent` sets `setToolTip(plainText())` (`:270-279`).
**There is no ellipsis anywhere** — the text either fits or fades out and is
offered as tooltip.

### 5.3 Separator drawn inside the button

```cpp
    if (m_drawSeparator) {
        QStyleOption option;
        option.initFrom(this);
        if (leftToRight) {
            option.rect = QRect(rect().topRight(), rect().bottomRight());
        } else {
            option.rect = QRect(rect().topLeft(), rect().bottomLeft());
        }

        // Draw CE_Splitter instead of PE_IndicatorToolBarSeparator, since the latter
        // will be turned off if application style has separators turned off
        style()->drawControl(QStyle::CE_Splitter, &option, &painter, this);
    }                                                           // kurlnavigatorbutton.cpp:255-267 (v6.13)
```

The separator is *part of the button*, at its right edge; it is switched on/off
by `setDrawSeparator()` from the collapse pass (§6). Since `≥ 6.14` the same
block draws an arrow primitive instead:

```cpp
        style()->drawPrimitive(leftToRight ? QStyle::PE_IndicatorArrowRight : QStyle::PE_IndicatorArrowLeft, &option, &painter, this);
```

### 5.4 Shared base: never expands, view-item hover look

```cpp
KUrlNavigatorButtonBase::KUrlNavigatorButtonBase(KUrlNavigator *parent)
    : QPushButton(parent)
    , m_active(true)
    , m_displayHint(0)
{
    setFocusPolicy(Qt::TabFocus);
    setSizePolicy(QSizePolicy::Maximum, QSizePolicy::Fixed);
    setMinimumHeight(parent->minimumHeight());
    setAttribute(Qt::WA_LayoutUsesWidgetRect);

    connect(this, &QAbstractButton::pressed, parent, &KUrlNavigator::requestActivation);
}                                                             // kurlnavigatorbuttonbase.cpp:19-27
```

* `QSizePolicy::Maximum` horizontally → a crumb never stretches to absorb
  free space; `QSizePolicy::Fixed` vertically → uniform bar height.
* `WA_LayoutUsesWidgetRect` → layout coordinates == widget coordinates
  (important for hit-testing inside the button).
* Hover background is the *view item* highlight, not a button face:

```cpp
    QColor backgroundColor = isHighlighted ? palette().color(QPalette::Highlight) : Qt::transparent;
    ...
        option.state = QStyle::State_Enabled | QStyle::State_MouseOver;
        option.viewItemPosition = QStyleOptionViewItem::OnlyOne;
        style()->drawPrimitive(QStyle::PE_PanelItemViewItem, &option, painter, this);
                                                            // kurlnavigatorbuttonbase.cpp:89-106
```

* `foregroundColor()` (`:108-121`) keeps `QPalette::Text` and plays with
  alpha only: 255 when active, 128 when inactive (−25 % more when not
  hovered) — inactive crumbs are dimmed, never disabled.

### 5.5 Asynchronous display name and icon (v6.13)

```cpp
    static const QSet<QString> protocolBlacklist = QSet<QString>{
        QStringLiteral("nfs"), QStringLiteral("fish"), QStringLiteral("ftp"),
        QStringLiteral("sftp"), QStringLiteral("smb"), QStringLiteral("webdav"), QStringLiteral("mtp"),
    };

    const bool startTextResolving = m_url.isValid() && !m_url.isLocalFile() && !protocolBlacklist.contains(m_url.scheme());

    if (startTextResolving) {
        m_pendingTextChange = true;
        KIO::StatJob *job = KIO::stat(m_url, KIO::HideProgressInfo);
        connect(job, &KJob::result, this, &KUrlNavigatorButton::statFinished);
        Q_EMIT startedTextResolving();
    } else {
        setText(m_url.fileName().replace(QLatin1Char('&'), QLatin1String("&&")));
    }
    setIcon(QIcon::fromTheme(KIO::iconNameForUrl(url)));
}                                                             // kurlnavigatorbutton.cpp:60-91
```

Local paths get their text immediately; remote ones are resolved with
`KIO::stat()` (blacklisted protocols skip this to avoid connection limits).
`statFinished()` (`:474`) replaces the text with `UDS_DISPLAY_NAME`, sets the
icon from `UDS_ICON_NAME` and emits `finishedTextResolving()`, which the
navigator answers with a re-run of `updateButtonVisibility()`
(`kurlnavigator.cpp:761-763`) — i.e. **the collapse pass is re-evaluated when
a label changes**. Commit `91967a21` (2025-03-03) then made it prefer the
name from the stat; commit `79765b97` (≥ 6.23) removed the icon entirely.

---

## 6. The collapse algorithm (the heart of the widget)

`KUrlNavigatorPrivate::updateButtonVisibility()` — `kurlnavigator.cpp:815`,
quoted in full:

```cpp
void KUrlNavigatorPrivate::updateButtonVisibility()
{
    if (m_editable) {
        return;
    }

    const int buttonsCount = m_navButtons.count();
    if (buttonsCount == 0) {
        m_dropDownButton->hide();
        return;
    }

    // Subtract all widgets from the available width, that must be shown anyway
    // Make sure to take the padding into account
    int availableWidth = q->width() - (m_padding * 2) - m_toggleEditableMode->minimumWidth();

    availableWidth -= m_badgeWidgetContainer->width();

    if ((m_placesSelector != nullptr) && m_placesSelector->isVisible()) {
        availableWidth -= m_placesSelector->width();
    }

    if ((m_schemes != nullptr) && m_schemes->isVisible()) {
        availableWidth -= m_schemes->width();
    }

    // Check whether buttons must be hidden at all...
    int requiredButtonWidth = 0;
    for (const auto *button : std::as_const(m_navButtons)) {
        requiredButtonWidth += button->minimumWidth();
    }

    if (requiredButtonWidth > availableWidth) {
        // At least one button must be hidden. This implies that the
        // drop-down button must get visible, which again decreases the
        // available width.
        availableWidth -= m_dropDownButton->width();
    }

    // Hide buttons...
    bool isLastButton = true;
    bool hasHiddenButtons = false;
    QList<KUrlNavigatorButton *> buttonsToShow;
    for (auto it = m_navButtons.crbegin(); it != m_navButtons.crend(); ++it) {
        KUrlNavigatorButton *button = *it;
        availableWidth -= button->minimumWidth();
        if ((availableWidth <= 0) && !isLastButton) {
            button->hide();
            hasHiddenButtons = true;
        } else {
            // Don't show the button immediately, as setActive()
            // might change the size and a relayout gets triggered
            // after showing the button. So the showing of all buttons
            // is postponed until all buttons have the correct
            // activation state.
            buttonsToShow.append(button);
        }
        isLastButton = false;
    }

    // All buttons have the correct activation state and
    // can be shown now
    for (KUrlNavigatorButton *button : std::as_const(buttonsToShow)) {
        button->show();
    }

    if (hasHiddenButtons) {
        m_dropDownButton->show();
    } else {
        // Check whether going upwards is possible. If this is the case, show the drop-down button.
        QUrl url(m_navButtons.front()->url());
        const bool visible = !url.matches(KIO::upUrl(url), QUrl::StripTrailingSlash) //
            && url.scheme() != QLatin1String("baloosearch") //
            && url.scheme() != QLatin1String("filenamesearch");
        m_dropDownButton->setVisible(visible);
    }

    auto lastButton = m_navButtons.last();
    for (const auto &button : m_navButtons) {
        if (button != lastButton) {
            button->setDrawSeparator(true);
        } else {
            button->setDrawSeparator(false);
        }
    }

    updateTabOrder();
}
```

### Walk-through

1. **Budget.** `availableWidth = navigator width − 2·padding(4) −
   toggle->minimumWidth() (20) − badge − places selector − scheme combo`.
   Everything that is always visible is paid for first.
2. **Reserve the ▶ only if it will be needed.** If the sum of the buttons'
   `minimumWidth()` already exceeds the budget, `m_dropDownButton->width()`
   (≈ `height/2`, §7) is subtracted *before* the walk, so hiding decisions
   account for the marker that will appear.
3. **Right-to-left walk.** `crbegin() → crend()`: the *current* folder is
   visited first (`isLastButton == true`), each button's `minimumWidth()` is
   subtracted, and a button is hidden when the running total drops to `≤ 0`
   **and it is not the last button**. Because the walk starts at the right,
   the visible tail is always a contiguous suffix of the path —
   the **beginning** of the path is what gets summarized. Note that the
   leftmost (home/root) button can be hidden too; only the current folder is
   exempt.
4. **Deferred `show()`.** Buttons are collected first and shown afterwards,
   because `setActive()` may resize a button and would otherwise trigger
   relayout storms (`:866-869`).
5. **When does ▶ appear?**
   * something was hidden → `m_dropDownButton->show()`;
   * nothing hidden → show it only if navigation "up" is possible
     (current URL is not the root of its scheme, and not a Baloo search URL).
     So at `/` (or inside `baloosearch:`/`filenamesearch:`) there is no ▶.
6. **Separators:** every button except the last gets `setDrawSeparator(true)`
   (`:892-899`) — the current folder never shows a trailing separator.

### Worked example

Navigator width 400, no places selector/scheme/badge →
`availableWidth = 400 − 8 − 20 = 372`. Buttons (minimums, clamped 40…150):
`[60, 90, 110, 120]` = 380 > 372 → reserve ▶ (11 px) → 361.
Walk from the right:

| step | button | after subtract | visible? |
|---|---|---|---|
| 1 | `usr-share-Thunar-sendto` (last) | 361−120 = 241 | yes (exempt anyway) |
| 2 | `enviar a, integración con thunar` | 241−110 = 131 | yes |
| 3 | `indicator-kdeconnect Desarrollando` | 131−90 = 41 | yes |
| 4 | `Tutoriales` (would be next) | 41−60 = −19 ≤ 0 | **hidden** |

Result: `▶ › indicator-kdeconnect Desarrollando › … › usr-share-Thunar-sendto`,
and `▶`'s menu lists everything from the root up to the first visible level
(§7). The bar reads left→right with no gaps: buttons keep their `Maximum`
size policy and pack against the left edge.

### Re-run triggers

* `KUrlNavigator::resizeEvent()` — `kurlnavigator.cpp:1258`:

```cpp
void KUrlNavigator::resizeEvent(QResizeEvent *event)
{
    QTimer::singleShot(0, this, [this]() {
        d->updateButtonVisibility();
    });
    QWidget::resizeEvent(event);
}
```

  (deferred with `singleShot(0)` so the final geometry of the resize is known).
* every `updateButtons()` pass (`:819`), every async label resolution
  (`:761-763`), place-selector/data changes via `updateContent()`.

---

## 7. The ▶ drop-down button and its menu

### 7.1 The button

```cpp
KUrlNavigatorDropDownButton::KUrlNavigatorDropDownButton(KUrlNavigator *parent)
    : KUrlNavigatorButtonBase(parent)
{
    setText(i18nc("@action:button opening a list of locations", "Go to Location on Path"));
}                                                             // kurlnavigatordropdownbutton.cpp:15-22

QSize KUrlNavigatorDropDownButton::sizeHint() const
{
    QSize size = KUrlNavigatorButtonBase::sizeHint();
    size.setWidth(size.height() / 2);
    return size;
}                                                             // :28-33

void KUrlNavigatorDropDownButton::paintEvent(QPaintEvent *event)
{
    Q_UNUSED(event);

    QPainter painter(this);
    drawHoverBackground(&painter);
    ...
    if (layoutDirection() == Qt::LeftToRight) {
        style()->drawPrimitive(QStyle::PE_IndicatorArrowRight, &option, &painter, this);
    } else {
        style()->drawPrimitive(QStyle::PE_IndicatorArrowLeft, &option, &painter, this);
    }
}                                                             // :35-58
```

* width = `height / 2` (a small triangle/arrow);
* the glyph is **`PE_IndicatorArrowRight` in LTR** — i.e. a right-pointing
  arrow `▶` at the left end of the path (the handbook screenshot
  `third-party/dolphin/doc/locationbar-breadcrumb.png` shows exactly this);
* keyboard: `Enter`/`Return`/`Down` emit `clicked()` (`:60-68`);
* accessible name/tooltip: *"Go to Location on Path"*.

### 7.2 The menu — every level of the path, indented

`KUrlNavigatorPrivate::openPathSelectorMenu()` — `kurlnavigator.cpp:480`:

```cpp
    const QUrl firstVisibleUrl = m_navButtons.constFirst()->url();

    QString spacer;
    QPointer<QMenu> popup = new QMenu(q);

    auto *popupFilter = new KUrlNavigatorPathSelectorEventFilter(popup.data());
    q->connect(popupFilter, &KUrlNavigatorPathSelectorEventFilter::tabRequested, q, &KUrlNavigator::tabRequested);
    popup->installEventFilter(popupFilter);

    const QUrl placeUrl = retrievePlaceUrl();
    int idx = placeUrl.path().count(QLatin1Char('/')); // idx points to the first directory
    // after the place path
    ...
    do {
        const QString text = spacer + dirName;

        QAction *action = new QAction(text, popup);
        const QUrl currentUrl = buttonUrl(idx);
        if (currentUrl == firstVisibleUrl) {
            popup->addSeparator();
        }
        action->setData(QVariant(currentUrl.toString()));
        popup->addAction(action);

        ++idx;
        spacer.append(QLatin1String("  "));
        dirName = path.section(QLatin1Char('/'), idx, idx);
    } while (!dirName.isEmpty());

    const QPoint pos = q->mapToGlobal(m_dropDownButton->geometry().bottomRight());
    const QAction *activatedAction = popup->exec(pos);
    if (activatedAction != nullptr) {
        const QUrl url(activatedAction->data().toString());
        q->setLocationUrl(url);
    }
```

Behaviour:

* one action per path level, **indented by two spaces per level**
  (`spacer.append("  ")`) — for local files the walk starts at `/`
  (`retrievePlaceUrl()` clears the path, so `idx` starts at 0 and the first
  `dirName` falls back to `"/"`);
* a **separator is inserted right before the first level that is still
  visible** on the bar (`currentUrl == firstVisibleUrl`);
* the popup opens at the ▶'s bottom-right corner; choosing an action calls
  `setLocationUrl()`;
* middle-click inside the menu is turned into *"open in new tab"* by
  `KUrlNavigatorPathSelectorEventFilter::eventFilter()`
  (`kurlnavigatorpathselectoreventfilter.cpp:23-39`): on
  `MouseButtonRelease` with `Qt::MiddleButton` it reads
  `menu->activeAction()`, closes the menu and emits `tabRequested(url)`.

---

## 8. Every crumb can unfold its sub-folders

Independent of the ▶, each segment button can open a menu with **the
sub-directories of that folder** (the handbook: *"clicking the `>` sign to
the right of a folder opens a menu which allows you to quickly open a
subfolder of that folder"* — `third-party/dolphin/doc/index.docbook`,
section `location-bar-bread-crumb`).

### 8.1 Triggers (v6.13.0)

```cpp
    m_openSubDirsTimer = new QTimer(this);
    m_openSubDirsTimer->setSingleShot(true);
    m_openSubDirsTimer->setInterval(300);
    connect(m_openSubDirsTimer, &QTimer::timeout, this, &KUrlNavigatorButton::startSubDirsJob);

    connect(this, &QAbstractButton::pressed, this, &KUrlNavigatorButton::requestSubDirs);
}                                                             // kurlnavigatorbutton.cpp:48-54

void KUrlNavigatorButton::mousePressEvent(QMouseEvent *event)
{
    if (isAboveIcon(qRound(event->position().x())) && (event->button() == Qt::LeftButton)) {
        // the mouse is pressed above the folder button
        startSubDirsJob();
    }
    KUrlNavigatorButtonBase::mousePressEvent(event);
}                                                             // :368-375

void KUrlNavigatorButton::mouseReleaseEvent(QMouseEvent *event)
{
    if (!isAboveIcon(qRound(event->position().x())) || (event->button() != Qt::LeftButton)) {
        // the mouse has been released above the text area and not
        // above the folder button
        Q_EMIT navigatorButtonActivated(m_url, event->button(), event->modifiers());
        cancelSubDirsRequest();
    }
    KUrlNavigatorButtonBase::mouseReleaseEvent(event);
}                                                             // :377-386
```

| Gesture | Effect |
|---|---|
| press on the button's **icon region** (left, `isAboveIcon()` `:659`) | `startSubDirsJob()` immediately → menu opens after the listing |
| press **anywhere** and hold > 300 ms | single-shot timer fires → `startSubDirsJob()` → menu |
| quick click on the **text** | `navigatorButtonActivated` → navigate (§9); pending subdir request cancelled |
| `Down` or `Space` on a focused crumb | `startSubDirsJob()` → menu (`keyPressEvent` `:292-306`) |
| mouse **wheel** over a crumb | `m_replaceButton = true; startSubDirsJob()` → the button is *replaced* by the neighbouring sibling (`replaceButton()` `:574`) — wheel scrolling walks siblings |
| drag hovering the icon/arrow region | `requestSubDirs()` → menu opens so a file can be dropped into a sub-folder (`dragMoveEvent` `:330-357`) |

Since `≥ 6.14` the region is the **arrow at the right edge**
(`isAboveSeparator()`: `x >= width() - arrowWidth()`), and the arrow is
highlighted on hover (`m_hoverOverArrow`) — which is what the handbook text
describes.

### 8.2 The listing and the menu

`startSubDirsJob()` (`:417-437`) runs `KIO::listDir(url, KIO::HideProgressInfo, …)`
(`IncludeHidden` when the navigator shows hidden folders) and connects
`entries` → `addEntriesToSubDirs()` (directories only, skipping `.`/`..`),
`result` → `openSubDirsMenu()` (or `replaceButton()` for the wheel case).

```cpp
void KUrlNavigatorButton::initMenu(KUrlNavigatorMenu *menu, int startIndex)
{
    ...
    const int maxIndex = startIndex + 30; // Don't show more than 30 items in a menu
    const int subDirsSize = m_subDirs.size();
    const int lastIndex = std::min(subDirsSize - 1, maxIndex);
    for (int i = startIndex; i <= lastIndex; ++i) {
        const auto &[subDirName, subDirDisplayName] = m_subDirs[i];
        QString text = KStringHandler::csqueeze(subDirDisplayName, 60);
        text.replace(QLatin1Char('&'), QLatin1String("&&"));
        QAction *action = new QAction(text, this);
        if (m_subDir == subDirName) {
            QFont font(action->font());
            font.setBold(true);
            action->setFont(font);
        }
        action->setData(i);
        menu->addAction(action);
    }
    if (subDirsSize > maxIndex) {
        // If too much items are shown, move them into a sub menu
        menu->addSeparator();
        KUrlNavigatorMenu *subDirsMenu = new KUrlNavigatorMenu(menu);
        subDirsMenu->setTitle(i18nc("@action:inmenu", "More"));
        initMenu(subDirsMenu, maxIndex);
        menu->addMenu(subDirsMenu);
    }
}                                                             // kurlnavigatorbutton.cpp:694-731
```

* natural sort (`FolderNameNaturalLessThan`, respecting
  `showHiddenFolders`/`sortHiddenFoldersLast`), display names squeezed to 60
  characters, `&` escaped;
* the **sub-folder that is on the current path is bold**;
* more than 30 entries → a **"More"** sub-menu;
* choosing an entry emits `navigatorButtonActivated(url = crumb + "/" + subDir)`
  (`slotMenuActionClicked()` `:466-472`); dropping onto an entry emits
  `urlsDroppedOnNavButton` (`:458-464`);
* `KUrlNavigatorMenu` (`kurlnavigatormenu.cpp`) is a drop-capable `QMenu`
  that suppresses item highlighting until the mouse has actually moved.

---

## 9. Click semantics on a crumb

`KUrlNavigatorPrivate::slotNavigatorButtonClicked()` — `kurlnavigator.cpp:568`:

```cpp
void KUrlNavigatorPrivate::slotNavigatorButtonClicked(const QUrl &url, Qt::MouseButton button, Qt::KeyboardModifiers modifiers)
{
    if ((button & Qt::MiddleButton && modifiers & Qt::ShiftModifier) || (button & Qt::LeftButton && modifiers & (Qt::ControlModifier | Qt::ShiftModifier))) {
        Q_EMIT q->activeTabRequested(url);
    } else if (button & Qt::MiddleButton || (button & Qt::LeftButton && modifiers & Qt::ControlModifier)) {
        Q_EMIT q->tabRequested(url);
    } else if (button & Qt::LeftButton && modifiers & Qt::ShiftModifier) {
        Q_EMIT q->newWindowRequested(url);
    } else if (button & Qt::LeftButton) {
        q->setLocationUrl(url);
    }
}
```

| Input | Result |
|---|---|
| left click | navigate in place (`setLocationUrl`) |
| middle click, or `Ctrl`+left | open in a **new tab** (`tabRequested`) |
| `Shift`+middle, or `Ctrl+Shift`+left | open in the **active tab** (`activeTabRequested`) |
| `Shift`+left | open in a **new window** (`newWindowRequested`) |

Other pointer facts on the navigator itself:

* **middle-click on the toggle button** pastes the X selection into the
  location (`KUrlNavigator::mouseReleaseEvent` `kurlnavigator.cpp:1231-1257`);
* **right-click** opens `openContextMenu()` (`:581`): Copy / Paste, optional
  *Open in New Tab* / *New Window* for the crumb under the cursor, radio
  **Edit ⇄ Navigate**, **Show Full Path** (`:626-667`);
* wheel over the navigator requests activation (`:1266`).

---

## 10. Editable mode details

* `KUrlNavigator::setUrlEditable(bool)` (`:1103`) → `switchView()` (§3).
* **Esc** leaves edit mode — `KUrlNavigator::keyPressEvent()` (`:1209`):

```cpp
void KUrlNavigator::keyPressEvent(QKeyEvent *event)
{
    if (isUrlEditable() && (event->key() == Qt::Key_Escape)) {
        setUrlEditable(false);
    } else {
        QWidget::keyPressEvent(event);
    }
}
```

  Dolphin adds: Esc when *not* editable → `requestToLoseFocus()` so focus
  returns to the view (`third-party/dolphin/src/dolphinurlnavigator.cpp:149-156`),
  and `returnPressed` → leave edit mode unless the user's preference is a
  permanent editable bar (`slotReturnPressed()` `:142-147`, preference
  `GeneralSettings::editableUrl`).
* **`Ctrl+L`** (Dolphin's *Location* action, `dolphinmainwindow.cpp:775-790`):
  if the line edit already has focus and its text is fully selected, pressing
  the shortcut again returns to breadcrumb mode and focuses the view;
  otherwise it enters edit mode, focuses the bar and selects all text.
* The editor is a `KUrlComboBox` with `KUrlCompletion(KUrlCompletion::DirCompletion)`
  (`kurlnavigator.cpp:272-286`), frameless, background `QPalette::Base`.
* Committing text, `applyUncommittedUrl()` (`:367`): absolute paths replace
  the path; relative text is appended to the current path and verified with
  `KIO::stat()` (only applied if it is a directory); otherwise URI filters
  (`kshorturifilter`) fix up input like `ftp.kde.org` → `ftp://ftp.kde.org`.
  Methods: Apply / Tab / ActiveTab / NewWindow (`ApplyUrlMethod` `:74-79`).

---

## 11. The Dolphin layer

### 11.1 `DolphinUrlNavigator` — `third-party/dolphin/src/dolphinurlnavigator.cpp`

```cpp
DolphinUrlNavigator::DolphinUrlNavigator(const QUrl &url, QWidget *parent)
    : KUrlNavigator(DolphinPlacesModelSingleton::instance().placesModel(), url, parent)
{
    const GeneralSettings *settings = GeneralSettings::self();
    setUrlEditable(settings->editableUrl());
    setShowFullPath(settings->showFullPath());
    setHomeUrl(Dolphin::homeUrl());
    setPlacesSelectorVisible(DolphinUrlNavigatorsController::placesSelectorVisible());
    editor()->setCompletionMode(KCompletion::CompletionMode(settings->urlCompletionMode()));
    ...
    auto readOnlyBadge = new QLabel();
    readOnlyBadge->setPixmap(QIcon::fromTheme(QStringLiteral("emblem-readonly")).pixmap(12, 12));
    readOnlyBadge->setToolTip(i18nc("@info:tooltip of a 'locked' symbol in url navigator", "This folder is not writable for you."));
    readOnlyBadge->hide();
    setBadgeWidget(readOnlyBadge);
}                                                             // :29-60
```

* applies the user's settings, registers with
  `DolphinUrlNavigatorsController` (the static registry that pushes setting
  changes to every open navigator) and installs the **read-only badge**
  (12 px `emblem-readonly`) in the badge slot of the layout;
* `sizeHint()` (`:67-84`) — what the toolbar uses to lay the bar out:

```cpp
QSize DolphinUrlNavigator::sizeHint() const
{
    if (isUrlEditable()) {
        return editor()->lineEdit()->sizeHint();
    }
    int widthHint = 0;
    for (int i = 0; i < layout()->count(); ++i) {
        QWidget *widget = layout()->itemAt(i)->widget();
        const QAbstractButton *button = qobject_cast<QAbstractButton *>(widget);
        if (button && button->icon().isNull()) {
            widthHint += widget->minimumSizeHint().width();
        }
    }
    if (readOnlyBadgeVisible()) {
        widthHint += badgeWidget()->sizeHint().width();
    }
    return QSize(widthHint, KUrlNavigator::sizeHint().height());
}
```

  In breadcrumb mode it sums the `minimumSizeHint()` of the *text-only*
  buttons (with KIO ≥ 6.23 that is every crumb, since icons were removed) plus
  the badge; in editable mode it is the line edit's hint. The visible part is
  the **minimum**, so the bar asks for as little width as possible and lets
  the free space live to its right;
* `visualState()` / `setVisualState()` (`:86-113`) capture/restore mode,
  focus, text and selection — Dolphin saves this per tab so switching tabs
  keeps edit mode and cursor position;
* `keyPressEvent` (`:149-156`): Esc → `requestToLoseFocus()`.

### 11.2 `DolphinNavigatorsWidgetAction` — `third-party/dolphin/src/dolphinnavigatorswidgetaction.cpp`

The bar is a `QWidgetAction` whose widget is a `QSplitter` (one pane per
split view). `createNavigatorWidget()` (`:194-244`):

```cpp
QWidget *DolphinNavigatorsWidgetAction::createNavigatorWidget(Side side) const
{
    auto navigatorWidget = new QWidget(m_splitter.get());
    auto layout = new QHBoxLayout{navigatorWidget};
    layout->setSpacing(0);
    layout->setContentsMargins(0, 0, 0, 0);

    if (side == Primary) {
        auto leadingSpacing = new QWidget{navigatorWidget};
        layout->addWidget(leadingSpacing);
    }
    auto urlNavigator = new DolphinUrlNavigator(navigatorWidget);
    layout->addWidget(urlNavigator);

    auto emptyTrashButton = newEmptyTrashButton(urlNavigator, navigatorWidget);
    layout->addWidget(emptyTrashButton);
    ...
    auto trailingSpacing = new QWidget{navigatorWidget};
    layout->addWidget(trailingSpacing);
    return navigatorWidget;
}
```

and `adjustSpacing()` (`:46-99`, single-shot 100 ms timer) aligns the bar with
the view underneath:

```cpp
    int leadingSpacing = viewGeometries.globalXOfPrimary - viewGeometries.globalXOfNavigatorsWidget;
    ...
    const int widthLeftForUrlNavigator = m_splitter->widget(0)->width() - leadingSpacing - trailingSpacing;
    const int widthNeededForUrlNavigator = primaryUrlNavigator()->sizeHint().width() - widthLeftForUrlNavigator;
    if (widthNeededForUrlNavigator > 0) {
        trailingSpacing -= widthNeededForUrlNavigator;
        if (trailingSpacing < 0) {
            leadingSpacing += trailingSpacing;
            trailingSpacing = 0;
        }
        ...
    }
    spacing(Primary, Leading)->setMinimumWidth(leadingSpacing);
    spacing(Primary, Trailing)->setFixedWidth(trailingSpacing);
```

i.e. **trailing space is eaten first, then leading space**, so the navigator
keeps its minimum before the bar starts clipping. The trailing buttons
(Empty Trash / Network Folder / KDE Connect) zero the trailing spacing when
visible. `DolphinTabPage::insertNavigatorsWidget()`
(`third-party/dolphin/src/dolphintabpage.cpp:252`) puts the whole widget into
the tab's grid row 0.

`setBackgroundEnabled()` (`:157-165`) shows the style cooperation: Breeze
gets a plain `QPalette::Base` rectangle, other styles keep their own frame —
the navigator itself always paints a sunken line-edit frame (§3).

---

## 12. Interaction quick reference

| Target | Action | Result |
|---|---|---|
| crumb text | left click | navigate to that level |
| crumb text | `Ctrl`/`Shift`+click, middle click | new tab / active tab / new window (§9) |
| crumb icon (≤6.13) or arrow (≥6.14) | press | menu of that folder's sub-folders (§8) |
| crumb | press & hold 300 ms, `Down`, `Space` | same menu |
| crumb | mouse wheel | button swaps to previous/next sibling folder |
| ▶ marker | click, `Enter`/`Down` | menu of all path levels, indented (§7) |
| ▶ marker | middle-click an entry | open that level in a new tab |
| grey area right of the path | left click | enter edit mode (it *is* the Expanding toggle) |
| ✔ / pencil at the right end | click | toggle breadcrumb ↔ edit |
| edit box | `Enter` | navigate (`Apply`), `Ctrl`+`Enter` new tab, `Shift`+`Enter` new window |
| edit box | `Esc` | back to breadcrumb mode |
| bar | right-click | context menu: Copy/Paste, Edit/Navigate, Show Full Path |
| bar | middle-click on the toggle | paste X selection as location |
| anywhere | `Ctrl+L` (Dolphin action) | focus + select all / return to breadcrumb |

---

## 13. Mapping to Linux File Manager

| Dolphin / KIO mechanism | Where it lives here |
|---|---|
| `KUrlNavigatorPrivate::updateButtonVisibility()` (right-to-left hide pass, budget, ▶ reserve) | `lfmapp/ui/breadcrumb.py` → `_calculate_display_segments()` (`tail_from_right()`) |
| `KUrlNavigatorDropDownButton` (arrow, `height/2`, menu of hidden levels) | `lfmapp/ui/breadcrumb.py` → `DropDownButton` + `_build_hidden_menu()` |
| One button per level, bold current, no ellipsis, fade+tooltip when clipped | `lfmapp/ui/breadcrumb.py` → `_rebuild_buttons()` |
| Segments pack left; free width absorbed by an Expanding widget (the pencil in KIO) | `lfmapp/ui/breadcrumb.py` → single `addStretch(1)` **at the end** of the row — required, because Qt's `qGeomCalc()` spreads leftover equally among `Fixed`-only items (see `docs/dolphin-reference.md` §4) |
| One home icon only | address-bar anchor; the toolbar keeps Back/Forward/Up (ADR-0004) |
| Sub-folder menu per crumb, wheel-to-sibling, middle-click-to-tab | *not ported* (roadmap "links with recents" / unfold items) |
| `KUrlComboBox` editor with dir completion | `lfmapp/ui/breadcrumb.py` → `enter_edit_mode()` (`Ctrl+L`, `F6`, pencil, click on empty area) |

Read next: [`docs/dolphin-reference.md`](../dolphin-reference.md) (file-by-file
index), [`docs/ui-design-spec.md`](../ui-design-spec.md) §9 (invariants),
[`docs/adr/ADR-0004-address-bar-kurlnavigator-layout.md`](../adr/ADR-0004-address-bar-kurlnavigator-layout.md).

---

## 14. Source index (exact paths)

### Dolphin (vendored tree `third-party/dolphin/` @ `590e097e`, version 26.11.70)

| Path | Quoted parts |
|---|---|
| `src/dolphinnavigatorswidgetaction.cpp` | ctor + timer `:26-44`, `adjustSpacing()` `:46-99`, `createNavigatorWidget()` `:194-244`, `setBackgroundEnabled()` `:157-165` |
| `src/dolphinurlnavigator.cpp` | ctor `:29-60`, `sizeHint()` `:67-84`, `visualState()` `:86-113`, `slotReturnPressed()` `:142-147`, `keyPressEvent()` `:149-156` |
| `src/dolphinmainwindow.cpp` | `Ctrl+L` location action `:775-790`, `setUrlEditable` calls `:783`, `:1198`, `:1210-1213` |
| `src/dolphintabpage.cpp` | `insertNavigatorsWidget()` `:252` |
| `doc/index.docbook` | sections `location-bar`, `location-bar-bread-crumb`, `location-bar-editable` (≈ `:546-610`) |
| `doc/locationbar-breadcrumb.png` | official screenshot: `▶ Home › dolphin › src` with the sub-folder menu open |

### KIO (upstream `src/filewidgets/`, tag `v6.13.0`)

| Path | Quoted parts |
|---|---|
| `kurlnavigator.cpp` | `KUrlNavigatorPrivate` decl `:57-209`, ctor `:211-321`, `appendWidget()` `:323-327`, `openPathSelectorMenu()` `:480-535`, `switchView()` `:546-558`, `slotNavigatorButtonClicked()` `:568-579`, `openContextMenu()` `:581-669`, `updateContent()` `:688-734`, `updateButtons()` `:735-819`, **`updateButtonVisibility()` `:815-903`**, `firstButtonText()` `:932-969`, `buttonUrl()` `:971-998`, `retrievePlaceUrl()` `:1014-1018`, `setUrlEditable()` `:1103-1108`, `keyPressEvent()` `:1209-1216`, `mouseReleaseEvent()` `:1231-1257`, `resizeEvent()` `:1258-1264`, `eventFilter()` `:1278-1349`, `paintEvent()` `:1411-1428` |
| `kurlnavigatorbutton.cpp` | ctor `:30-54`, `setUrl()` `:60-91`, `setActiveSubDirectory()` `:113-118`, `sizeHint()` `:127-136`, `setDrawSeparator()` `:151-162`, `paintEvent()` `:164-268`, `keyPressEvent()` `:292-306`, `dropEvent()` `:308-318`, `dragMoveEvent()` `:330-357`, mouse handlers `:368-407`, `requestSubDirs()` `:410-415`, `startSubDirsJob()` `:417-437`, `addEntriesToSubDirs()` `:439-456`, `slotMenuActionClicked()` `:466-472`, `statFinished()` `:474-500`, `openSubDirsMenu()` `:527-572`, `replaceButton()` `:574-614`, `isAboveIcon()` `:659-663`, `isTextClipped()` `:665-676`, `updateMinimumWidth()` `:678-692`, `initMenu()` `:694-731` |
| `kurlnavigatorbuttonbase.cpp` | ctor `:19-27`, `drawHoverBackground()` `:89-106`, `foregroundColor()` `:108-121` |
| `kurlnavigatortogglebutton.cpp` | ctor `:15-27`, `sizeHint()` `:38-43`, `paintEvent()` `:57-75`, `updateToolTip()` `:77-84` |
| `kurlnavigatordropdownbutton.cpp` | ctor `:15-22`, `sizeHint()` `:28-33`, `paintEvent()` `:35-58`, `keyPressEvent()` `:60-68` |
| `kurlnavigatormenu.cpp` | ctor/drag-drop handling `:16-87` |
| `kurlnavigatorpathselectoreventfilter.cpp` | `eventFilter()` `:23-39` |

### Commands used to build this report

```bash
# KIO sources at the pinned tag (project 2729 = frameworks/kio)
for f in kurlnavigator kurlnavigatorbutton kurlnavigatorbuttonbase \
         kurlnavigatordropdownbutton kurlnavigatortogglebutton \
         kurlnavigatormenu kurlnavigatorpathselectoreventfilter; do
  curl -L -o "$f.cpp" "https://invent.kde.org/api/v4/projects/2729/repository/files/src%2Ffilewidgets%2F$f.cpp/raw?ref=v6.13.0"
done

# Dolphin sources are vendored (read-only submodule)
git -C third-party/dolphin rev-parse HEAD   # 590e097ecc67ad79c04092a54b8fb9e2f9874272

# which KIO/Dolphin the target system really runs
dpkg -l 'libkf6kio*' ; dolphin --version
```
