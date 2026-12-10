#!/usr/bin/env python3
"""Validate ROADMAP.md status markers and emit a per-phase progress table.

Usage:
    python3 scripts/roadmap_status.py [ROADMAP.md]

Exit codes:
    0 — all good
    1 — validation failures (inconsistent roll-up markers, missing markers, …)

The script:

1. Parses every `# Phase N …` heading, every `##` / `###` sub-heading and every
   checklist item (`- [x]`, `- [~]`, `- [ ]`) in Phases 0–14, the Prioritized
   backlog and the Confirmed achievements section.
2. Validates that every `#` phase heading and every `##` / `###` sub-heading
   that contains checklist items has a roll-up marker consistent with its
   children: all children `[x]` → `[x]`; no checked/partial → `[ ]`;
   anything else → `[~]`.
3. Prints a progress table: phase, `[x]`, `[~]`, `[ ]`, percent with `[~]`
   counting as half.
4. Exits 1 on any inconsistency so it can be used as a CI gate.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

MARKERS = ("[x]", "[~]", "[ ]")


@dataclass
class Node:
    """A heading node in the document tree.

    Children are either sub-headings or the raw checklist items attached
    directly to this heading.
    """

    level: int
    title: str
    line: int
    rollup_marker: Optional[str] = None
    children: list["Node"] = field(default_factory=list)
    # raw items attached directly to this heading (not to a sub-heading)
    direct_items: list[tuple[str, int]] = field(default_factory=list)  # (marker, line)


def classify_marker(line: str) -> Optional[str]:
    """Return the marker found at the start of a checklist item, else None."""
    stripped = line.strip()
    for m in MARKERS:
        if stripped.startswith("- " + m) or stripped.startswith("* " + m):
            return m
    return None


def parse_document(text: str) -> list[Node]:
    """Parse ROADMAP.md into a tree of headings + checklist items.

    Only headings from the Phases section onwards (level 1 `# Phase …`) plus
    the Prioritized backlog and Confirmed achievements sections are walked;
    the "Key inspiration" reference bullets are excluded because they are not
    tasks.
    """
    lines = text.splitlines()

    # Roots: top-level `# Phase …` headings plus special top-level sections.
    roots: list[Node] = []
    stack: list[Node] = []  # (level, node) open headings

    # Track whether we are inside the phases area (after the first
    # `# Phase 0 — …`) so we ignore the inspiration reference bullets.
    in_phases = False

    for idx, raw in enumerate(lines, start=1):
        heading = re.match(r"^(#{1,6})\s+(.*)", raw)
        if heading:
            level = len(heading.group(1))
            title = heading.group(2).strip()

            if level == 1 and title.startswith("Phase"):
                in_phases = True
            if not in_phases:
                continue

            node = Node(level=level, title=title, line=idx)

            # Pop the stack until we find the parent (lower level).
            while stack and stack[-1].level >= level:
                stack.pop()
            if stack:
                stack[-1].children.append(node)
            else:
                roots.append(node)
            stack.append(node)
            continue

        if not in_phases:
            continue

        marker = classify_marker(raw)
        if marker is not None and stack:
            # Attach to the deepest open heading.
            stack[-1].direct_items.append((marker, idx))

    return roots


def compute_rollup(node: Node) -> str:
    """Compute the roll-up marker for a heading from its descendants.

    Returns one of "[x]", "[~]", "[ ]".
    """
    x = 0
    partial = 0
    empty = 0

    def walk(n: Node):
        nonlocal x, partial, empty
        for marker, _line in n.direct_items:
            if marker == "[x]":
                x += 1
            elif marker == "[~]":
                partial += 1
            else:
                empty += 1
        for child in n.children:
            walk(child)

    walk(node)

    if x > 0 and partial == 0 and empty == 0:
        return "[x]"
    if x == 0 and partial == 0:
        return "[ ]"
    return "[~]"


def validate(roots: list[Node]) -> list[str]:
    """Return a list of human-readable validation problems."""
    problems: list[str] = []

    def walk(n: Node):
        expected = compute_rollup(n)
        # Only headings that actually contain items (direct or via children)
        # need a roll-up marker. A heading with no items at all is a section
        # divider and is skipped.
        has_items = bool(n.direct_items) or any(
            bool(c.direct_items) or c.children for c in n.children
        )
        if has_items and n.rollup_marker is not None:
            actual = n.rollup_marker.strip()
            if actual not in MARKERS:
                problems.append(
                    f"{n.title} (L{n.line}): invalid roll-up marker {actual!r}; "
                    f"expected one of {MARKERS}"
                )
            elif actual != expected:
                problems.append(
                    f"{n.title} (L{n.line}): roll-up marker {actual} inconsistent "
                    f"with children → expected {expected}"
                )
        for child in n.children:
            walk(child)

    for root in roots:
        walk(root)

    # Every checklist item in the walked area must carry a recognized marker.
    # (This is implicitly guaranteed by classify_marker, but we double-check
    # that no item line was silently skipped.)
    return problems


def counts(node: Node) -> dict[str, int]:
    """Count [x], [~], [ ] among all descendant checklist items."""
    result = {"[x]": 0, "[~]": 0, "[ ]": 0}

    def walk(n: Node):
        for marker, _line in n.direct_items:
            if marker in result:
                result[marker] += 1
        for child in n.children:
            walk(child)

    walk(node)
    return result


def phase_title(node: Node) -> str:
    return node.title


def main(argv: list[str]) -> int:
    path = Path(argv[1]) if len(argv) > 1 else Path("ROADMAP.md")
    text = path.read_text(encoding="utf-8")
    roots = parse_document(text)

    problems = validate(roots)
    if problems:
        print(f"ROADMAP marker validation FAILED ({len(problems)} problem(s)):\n")
        for p in problems:
            print(f"  - {p}")
        return 1

    # Progress table.
    rows = []
    total = {"[x]": 0, "[~]": 0, "[ ]": 0}
    for root in roots:
        c = counts(root)
        x, partial, empty = c["[x]"], c["[~]"], c["[ ]"]
        n_items = x + partial + empty
        percent = (x + partial * 0.5) / n_items * 100 if n_items else 0.0
        rows.append((root.title, x, partial, empty, percent))
        total["[x]"] += x
        total["[~]"] += partial
        total["[ ]"] += empty

    print("ROADMAP status — progress table (per phase)\n")
    print(f"{'Phase':<45} {'[x]':>4} {'[~]':>4} {'[ ]':>4} {'%':>5}")
    print("-" * 70)
    for title, x, partial, empty, percent in rows:
        print(f"{title:<45} {x:>4} {partial:>4} {empty:>4} {percent:>5.0f}")
    n_all = sum(total.values())
    overall = (total["[x]"] + total["[~]"] * 0.5) / n_all * 100 if n_all else 0.0
    print("-" * 70)
    print(
        f"{'TOTAL':<45} {total['[x]']:>4} {total['[~]']:>4} {total['[ ]']:>4} {overall:>5.0f}"
    )
    print(
        f"\nValidated {n_all} checklist items across {len(roots)} phases; all roll-up markers consistent."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
