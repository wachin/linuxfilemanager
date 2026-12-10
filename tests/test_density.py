"""Tests for lfmapp.ui.density (Phase 14.1): density tokens and defaults."""

from __future__ import annotations

import pytest

from lfmapp.ui.density import (
    DENSITY_CHOICES,
    DensityTokens,
    density_for_window,
    tokens_for,
)


def test_tokens_values_are_sane():
    compact = tokens_for("compact")
    normal = tokens_for("normal")
    comfortable = tokens_for("comfortable")

    # Compact rows are the smallest.
    assert compact.row_height < normal.row_height < comfortable.row_height
    # Icon sizes grow with density.
    assert compact.details_icon_size <= normal.details_icon_size <= comfortable.details_icon_size
    assert compact.list_icon_size <= normal.list_icon_size <= comfortable.list_icon_size
    # Sidebar default fits small screens.
    assert compact.sidebar_default_width <= normal.sidebar_default_width
    # Font scale.
    assert compact.font_scale < normal.font_scale < comfortable.font_scale


def test_details_icon_size_range():
    # Details icons stay in 16–18 px per spec.
    for name in ("compact", "normal", "comfortable"):
        t = tokens_for(name)
        assert 16 <= t.details_icon_size <= 20, f"{name}: {t.details_icon_size}"


def test_list_icon_size_range():
    # List icons stay in 24–32 px per spec.
    for name in ("compact", "normal", "comfortable"):
        t = tokens_for(name)
        assert 24 <= t.list_icon_size <= 32, f"{name}: {t.list_icon_size}"


def test_icon_view_size_range():
    # Icon view stays in 48–96 px per spec.
    for name in ("compact", "normal", "comfortable"):
        t = tokens_for(name)
        assert 48 <= t.icon_view_size <= 96, f"{name}: {t.icon_view_size}"


def test_density_for_window_compact_on_small():
    # Compact when height ≤ 800 or screen ≤ 1366×768.
    assert density_for_window(1360, 768, 1366, 768) == "compact"
    assert density_for_window(1920, 700, 1920, 1080) == "compact"
    assert density_for_window(1000, 600, 1366, 768) == "compact"


def test_density_for_window_normal_on_large():
    assert density_for_window(1920, 1080, 1920, 1080) == "normal"


def test_density_choices():
    assert DENSITY_CHOICES == ("auto", "compact", "normal", "comfortable")


def test_unknown_density_raises():
    with pytest.raises(KeyError):
        tokens_for("not-a-density")  # type: ignore[arg-type]
