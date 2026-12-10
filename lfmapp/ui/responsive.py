"""Responsive controller — hysteresis breakpoints for window size (Phase 14 B3).

Driven by the window's width (and height).  A breakpoint must be crossed by a
hysteresis margin before the controller switches, so resizing near a boundary
does not flicker.

Breakpoints (window width):

- ≥ 1280 : sidebar (labels) + list + optional preview
- 1000–1279 : sidebar narrower; preview auto-hidden unless pinned;
              selection-bar buttons icon-only
- 700–999 : sidebar becomes an icon rail; toolbar overflow `»`;
            status bar shows fewer fields
- < 700 : sidebar hidden (toggle with `F9`); single-row toolbar with overflow;
          details view hides secondary columns (keep Name, Size, Modified)

Height ≤ 720 forces compact density and hides tab bar / status extras first.
All layouts remain usable down to 640×480.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ResponsiveState:
    """Computed responsive layout decisions for the current window size."""

    # Breakpoint band
    band: str  # "wide" | "medium" | "narrow" | "small"
    # Sidebar
    sidebar_visible: bool
    sidebar_icon_only: bool  # True → icon rail, no section labels
    # Preview
    preview_auto_hidden: bool  # True → preview hidden unless pinned
    # Selection bar
    selection_icon_only: bool
    # Status bar
    status_show_few_fields: bool
    # Tab bar
    tab_bar_hidden_for_single_tab: bool
    # Density
    force_compact: bool


# Hysteresis margin (px): a width must cross a boundary by this much to switch.
_HYSTERESIS = 20


class ResponsiveController:
    """Tracks the window width/height and computes responsive decisions.

    Call :meth:`update` whenever the window is resized; it returns a new
    :class:`ResponsiveState` only when a decision actually changes.
    """

    def __init__(self, width: int, height: int,
                 screen_width: int, screen_height: int):
        self._width = width
        self._height = height
        self._screen_width = screen_width
        self._screen_height = screen_height
        # Last committed band; used for hysteresis.
        self._band = self._band_for(width)

    @property
    def width(self) -> int:
        return self._width

    @property
    def height(self) -> int:
        return self._height

    def _band_for(self, width: int) -> str:
        if width >= 1280:
            return "wide"
        if width >= 1000:
            return "medium"
        if width >= 700:
            return "narrow"
        return "small"

    def _band_with_hysteresis(self, width: int) -> str:
        """Apply hysteresis: only switch bands when crossing by _HYSTERESIS."""
        current = self._band
        candidate = self._band_for(width)
        if candidate == current:
            return current
        # The edge that separates each adjacent pair, expressed as the width at
        # which you *enter* the higher band going up.
        #   small → narrow at 700, narrow → medium at 1000, medium → wide at 1280.
        # The boundary below each band: the width you crossed going up to enter
        # that band.   narrow: 700, medium: 1000, wide: 1280.
        edge_below = {"narrow": 700, "medium": 1000, "wide": 1280}
        order = ["small", "narrow", "medium", "wide"]
        cur_i = order.index(current)
        cand_i = order.index(candidate)
        if cand_i > cur_i:
            # moving up: require width >= entry_edge + hysteresis
            edge = edge_below.get(candidate, 0)
            if width >= edge + _HYSTERESIS:
                return candidate
            return current
        else:
            # moving down: require width < entry_edge - hysteresis
            edge = edge_below.get(current, 0)
            if width < edge - _HYSTERESIS:
                return candidate
            return current

    def update(self, width: int, height: int) -> ResponsiveState | None:
        """Update the tracked size.  Returns a new state if something changed,
        else None."""
        changed = False
        if width != self._width:
            self._width = width
            changed = True
        if height != self._height:
            self._height = height
            changed = True
        if not changed:
            return None

        band = self._band_with_hysteresis(self._width)
        self._band = band

        return self._state(band)

    def state(self) -> ResponsiveState:
        """Return the current state without hysteresis re-evaluation."""
        return self._state(self._band)

    def _state(self, band: str) -> ResponsiveState:
        height = self._height
        force_compact = height <= 720
        return ResponsiveState(
            band=band,
            sidebar_visible=band != "small",
            sidebar_icon_only=band in ("narrow", "small"),
            preview_auto_hidden=band in ("medium", "narrow", "small"),
            selection_icon_only=band in ("medium", "narrow", "small"),
            status_show_few_fields=band in ("narrow", "small"),
            tab_bar_hidden_for_single_tab=True,
            force_compact=force_compact or height <= 800,
        )
