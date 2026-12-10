"""Density tokens — single source of truth for UI density (Phase 14.1).

Three densities: compact, normal, comfortable.  Each density defines:

- row height
- icon sizes (details 16–18 px, list 24–32 px, icon view 48–96 px)
- toolbar icon size
- margins, spacing, button padding
- font scale

Default is **compact** when the window height ≤ 800 px or the screen is ≤
1366×768, otherwise normal.  Overridable via Preferences (Auto / Compact /
Normal / Comfortable), persisted in `config.py` with automatic key backfill.

No hard-coded colors: consumers use palette roles
(`palette(window)`, `palette(highlight)`, …).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

DensityName = Literal["compact", "normal", "comfortable"]


@dataclass(frozen=True)
class DensityTokens:
    """Concrete pixel values for one density."""

    name: DensityName
    # Row / list geometry
    row_height: int
    details_icon_size: int
    list_icon_size: int
    icon_view_size: int
    # Toolbar
    toolbar_icon_size: int
    tab_height: int
    selection_bar_height: int
    status_bar_height: int
    # Sidebar
    sidebar_min_width: int
    sidebar_default_width: int
    sidebar_max_width: int
    # Preview panel
    preview_min_width: int
    # Layout
    layout_margin: int
    layout_spacing: int
    button_pad_h: int
    button_pad_v: int
    # Font
    font_scale: float


# compact: the default on small screens (≤ 800 px height or ≤ 1366×768).
DENSITY_COMPACT = DensityTokens(
    name="compact",
    row_height=24,
    details_icon_size=16,
    list_icon_size=24,
    icon_view_size=48,
    toolbar_icon_size=18,
    tab_height=26,
    selection_bar_height=28,
    status_bar_height=22,
    sidebar_min_width=48,
    sidebar_default_width=170,
    sidebar_max_width=320,
    preview_min_width=160,
    layout_margin=4,
    layout_spacing=4,
    button_pad_h=6,
    button_pad_v=2,
    font_scale=0.92,
)

# normal: the default on larger screens.
DENSITY_NORMAL = DensityTokens(
    name="normal",
    row_height=28,
    details_icon_size=18,
    list_icon_size=28,
    icon_view_size=64,
    toolbar_icon_size=20,
    tab_height=28,
    selection_bar_height=30,
    status_bar_height=24,
    sidebar_min_width=56,
    sidebar_default_width=190,
    sidebar_max_width=360,
    preview_min_width=180,
    layout_margin=6,
    layout_spacing=6,
    button_pad_h=8,
    button_pad_v=3,
    font_scale=1.0,
)

# comfortable: larger touch-friendly targets.
DENSITY_COMFORTABLE = DensityTokens(
    name="comfortable",
    row_height=34,
    details_icon_size=20,
    list_icon_size=32,
    icon_view_size=96,
    toolbar_icon_size=24,
    tab_height=30,
    selection_bar_height=34,
    status_bar_height=28,
    sidebar_min_width=64,
    sidebar_default_width=220,
    sidebar_max_width=400,
    preview_min_width=200,
    layout_margin=8,
    layout_spacing=8,
    button_pad_h=10,
    button_pad_v=4,
    font_scale=1.1,
)

_DENSITIES: dict[DensityName, DensityTokens] = {
    "compact": DENSITY_COMPACT,
    "normal": DENSITY_NORMAL,
    "comfortable": DENSITY_COMFORTABLE,
}


def tokens_for(name: DensityName) -> DensityTokens:
    """Return the token set for *name*, raising KeyError for unknown names."""
    return _DENSITIES[name]


def density_for_window(window_width: int, window_height: int,
                       screen_width: int, screen_height: int) -> DensityName:
    """Pick the default density from window + screen size.

    Compact when the window height ≤ 800 px or the screen is ≤ 1366×768,
    otherwise normal.
    """
    if window_height <= 800 or screen_width <= 1366 or screen_height <= 768:
        return "compact"
    return "normal"


DENSITY_CHOICES = ("auto", "compact", "normal", "comfortable")
"""Preferences values for the density setting.  'auto' means pick from the
screen/window size via :func:`density_for_window`."""
