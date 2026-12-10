"""Tests for lfmapp.ui.responsive (Phase 14 B3): breakpoint hysteresis."""

from __future__ import annotations

from lfmapp.ui.responsive import ResponsiveController


def _state(controller):
    return controller.state()


def test_wide_band_shows_sidebar_labels_and_preview():
    c = ResponsiveController(1400, 900, 1920, 1080)
    s = _state(c)
    assert s.band == "wide"
    assert s.sidebar_visible is True
    assert s.sidebar_icon_only is False
    assert s.preview_auto_hidden is False
    assert s.selection_icon_only is False
    assert s.status_show_few_fields is False
    assert s.tab_bar_hidden_for_single_tab is True


def test_medium_band_narrows_sidebar_and_hides_preview_unless_pinned():
    c = ResponsiveController(1100, 900, 1920, 1080)
    s = _state(c)
    assert s.band == "medium"
    assert s.sidebar_visible is True
    assert s.sidebar_icon_only is False
    assert s.preview_auto_hidden is True
    assert s.selection_icon_only is True


def test_narrow_band_icon_rail_and_few_status_fields():
    c = ResponsiveController(800, 900, 1920, 1080)
    s = _state(c)
    assert s.band == "narrow"
    assert s.sidebar_visible is True
    assert s.sidebar_icon_only is True
    assert s.preview_auto_hidden is True
    assert s.selection_icon_only is True
    assert s.status_show_few_fields is True


def test_small_band_hides_sidebar():
    c = ResponsiveController(600, 900, 1920, 1080)
    s = _state(c)
    assert s.band == "small"
    assert s.sidebar_visible is False
    assert s.sidebar_icon_only is True
    assert s.preview_auto_hidden is True


def test_height_le_720_forces_compact():
    c = ResponsiveController(1400, 700, 1920, 1080)
    s = _state(c)
    assert s.force_compact is True


def test_height_above_720_no_force_compact_on_large_screen():
    c = ResponsiveController(1920, 900, 1920, 1080)
    s = _state(c)
    assert s.force_compact is False


def test_hysteresis_prevents_flicker_at_boundary():
    # Start wide; moving just below 1280 should not switch until crossing by
    # the hysteresis margin (20 px).
    c = ResponsiveController(1300, 900, 1920, 1080)
    assert c.state().band == "wide"
    # 1260 is within hysteresis of 1280 → stay wide.
    c.update(1260, 900)
    assert c.state().band == "wide"
    # 1240 is below 1280 - 20 → switch to medium.
    c.update(1240, 900)
    assert c.state().band == "medium"

    # Coming back up: 1260 within hysteresis of 1280 → stay medium.
    c.update(1260, 900)
    assert c.state().band == "medium"
    # 1300 ≥ 1280 + 20 → switch back to wide.
    c.update(1300, 900)
    assert c.state().band == "wide"


def test_update_returns_none_when_unchanged():
    c = ResponsiveController(1400, 900, 1920, 1080)
    assert c.update(1400, 900) is None


def test_no_change_returns_none():
    c = ResponsiveController(1400, 900, 1920, 1080)
    first = c.state()
    assert c.update(1400, 900) is None
    assert c.state() == first
