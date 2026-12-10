"""Tests for scripts/roadmap_status.py — validates ROADMAP.md status markers.

Runs the roadmap_status script against ROADMAP.md and asserts:
  * it exits 0 (all roll-up markers consistent, no validation failures),
  * the progress table is emitted,
  * every phase heading that contains items has a roll-up marker present.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
ROADMAP = REPO_ROOT / "ROADMAP.md"
SCRIPT = REPO_ROOT / "scripts" / "roadmap_status.py"


def _run_script() -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), str(ROADMAP)],
        capture_output=True,
        text=True,
    )


def test_roadmap_status_exits_zero():
    """The roadmap_status script must exit 0 (no marker inconsistencies)."""
    result = _run_script()
    assert result.returncode == 0, result.stdout + result.stderr


def test_progress_table_emitted():
    """The progress table must be printed to stdout."""
    result = _run_script()
    assert result.returncode == 0
    assert "Progress table" in result.stdout or "[x]" in result.stdout
    assert "Phase 0" in result.stdout
    assert "Phase 14" in result.stdout


def test_phase_headings_have_rollup_markers():
    """Every # Phase N heading that contains items must carry a roll-up marker."""
    text = ROADMAP.read_text(encoding="utf-8")
    import re

    for match in re.finditer(r"^# Phase \d+ — .*$", text, re.MULTILINE):
        heading = match.group(0)
        # A roll-up marker is one of [x], [~], [ ] at the end of the heading.
        assert re.search(r"\s\[[x~ ]\]\s*$", heading), (
            f"Phase heading missing roll-up marker: {heading!r}"
        )


def test_phase_8_exists():
    """Phase 8 must exist (audit finding A2#1: it previously had no heading)."""
    text = ROADMAP.read_text(encoding="utf-8")
    assert "# Phase 8 — Accessibility and inclusive use" in text


def test_phase_14_exists():
    """Phase 14 must exist (compact and adaptive interface)."""
    text = ROADMAP.read_text(encoding="utf-8")
    assert "# Phase 14 — Compact and adaptive interface" in text


def test_status_legend_present():
    """The Status legend block must be present near the top."""
    text = ROADMAP.read_text(encoding="utf-8")
    assert "## Status legend" in text
    assert "[x]" in text and "[~]" in text and "[ ]" in text


def test_contradictory_done_claims_removed():
    """The old 'Phase 0–8 and P0–P2 are done' claims must be gone."""
    text = ROADMAP.read_text(encoding="utf-8")
    assert "Phase 0–8, P0–P2 and the delegated-tool phases" not in text
    assert "Phase 0, Phase 1 and the P0/P1/P2 backlog are complete" not in text
