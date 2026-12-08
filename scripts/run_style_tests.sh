#!/usr/bin/env bash
"""Run the geometry test suite once per installed QStyle, as separate processes.

This avoids the segfaults and event-loop slowdowns that occur when
QApplication.setStyle() is called per-test while other widgets are alive.

Usage:
    scripts/run_style_tests.sh

The script runs ``pytest -m geometry`` once per installed style among
Breeze, Adwaita, Fusion, Windows (QStyleFactory.keys()), and once with
QT_QPA_PLATFORMTHEME=qt6ct.  Each run is a separate Python process so the
style is applied before any widget exists.

Environment variables:
    LFMM_TEST_TIMEOUT   Timeout in seconds per test (default: 120)
    LFMM_TEST_PARALLEL  Set to 1 to run style subprocesses in parallel
"""
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_DIR}"

TIMEOUT="${LFMM_TEST_TIMEOUT:-120}"
PARALLEL="${LFMM_TEST_PARALLEL:-0}"

# Build the pytest command for geometry tests.
RUN_PYTEST() {
    local style="$1"
    local theme="$2"
    local env_vars="QT_QPA_PLATFORM=offscreen LFM_TEST_STYLE=${style}"
    if [[ -n "${theme}" ]]; then
        env_vars="QT_QPA_PLATFORM=offscreen QT_QPA_PLATFORMTHEME=${theme} LFM_TEST_STYLE=${style}"
    fi
    echo "=== Running geometry tests with style=${style} ${theme:+theme=${theme}} ==="
    eval "${env_vars}" python3 -m pytest -m geometry -q -p no:cacheprovider \
        "--timeout=${TIMEOUT}" "--timeout-method=thread" \
        --durations=15 tests/
}

# Determine installed styles.
mapfile -t INSTALLED_STYLES < <(QT_QPA_PLATFORM=offscreen python3 -c "
from PyQt6.QtWidgets import QApplication, QStyleFactory
app = QApplication([])
for s in ['Breeze', 'Adwaita', 'Fusion', 'Windows']:
    if QStyleFactory.create(s):
        print(s)
" 2>/dev/null)

if [[ ${#INSTALLED_STYLES[@]} -eq 0 ]]; then
    echo "No installable styles found; running with default style."
    RUN_PYTEST "" ""
    exit $?
fi

EXIT_CODE=0
if [[ "${PARALLEL}" == "1" ]]; then
    # Run styles in parallel.
    for style in "${INSTALLED_STYLES[@]}"; do
        RUN_PYTEST "${style}" "" &
    done
    wait
    # Collect exit codes (not available with simple wait; check for failures).
    for job in $(jobs -p); do
        wait "${job}" || EXIT_CODE=1
    done
else
    # Run styles sequentially.
    for style in "${INSTALLED_STYLES[@]}"; do
        RUN_PYTEST "${style}" "" || EXIT_CODE=1
    done
fi

# Also run with qt6ct platform theme if available.
if command -v qt6ct >/dev/null 2>&1 || [[ -n "${QT_QPA_PLATFORMTHEME:-}" ]]; then
    RUN_PYTEST "" "qt6ct" || EXIT_CODE=1
fi

if [[ "${EXIT_CODE}" -ne 0 ]]; then
    echo "ERROR: One or more style test runs failed (exit code ${EXIT_CODE})."
    exit "${EXIT_CODE}"
fi

echo "All style test runs passed."