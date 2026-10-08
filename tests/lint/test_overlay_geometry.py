#!/usr/bin/env python3
"""Overlay geometry agreement lint (plan_hud_overlay_rects_single_source.md Stage 3 Item 2).

The ticket `hud-overlay-rects-single-source` made each example view draw from the
same rectangles the headless collision test checks
(``include/nosp/render/example/OverlayLayout.hpp`` -> ``*OverlayRects``), instead
of recomputing the geometry inline while drawing. A migration like that decays the
moment somebody adds one more overlay and reaches for the shell layout directly,
because nothing fails: the new literal is simply invisible to the collision test.

This lint is the guard. It reads every ``src/examples/**/*Example.cpp`` and fails
if a DRAW function touches the shell's layout slots. Those slots are only allowed
where the overlay geometry is DECLARED -- ``OnLayout`` / ``OnResize`` /
``RefreshOverlays`` / the ``OverlayRects`` override -- which is exactly the code
that feeds the single declaration call. A draw path must go through the declared
rects (``Overlay("<name>")``).

Forbidden inside any function whose name starts with ``Draw``:

* a member access on a shell slot: ``.sceneRect``, ``.topBand``,
  ``.bottomCentre``, ``.bottomRight``, ``.rightBelowInvariants``.

Anything else is allowed: a draw function may still place a graph's internal
points, a 3D scene, or a texture, because those are not HUD overlay geometry and
the collision test does not claim them. The rule is deliberately narrow -- it
bans exactly the drift the ticket exists to prevent, and nothing more, so it does
not need an allowlist that would rot.

``--selftest`` runs the seeded violations below and passes only when each is
caught and each clean sample is accepted, so the lint cannot silently become a
no-op.

Exit status is 0 when clean, 1 when a violation or a failed self-test is found.
Python standard library only; output is deterministic.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass
from typing import Iterable, Sequence

PROGRAM = "overlay_geometry_lint"

#: Shell layout slots (see include/nosp/render/example/HudLayout.hpp). A draw path
#: must never read one: the declared overlay rects are the only geometry a view
#: may position itself from.
SLOT_NAMES = (
    "sceneRect",
    "topBand",
    "bottomCentre",
    "bottomRight",
    "rightBelowInvariants",
)

#: Functions where reading a slot IS the point: they declare the overlay geometry
#: that the collision test checks. Anything else is a draw path.
DECLARATION_HOOKS = frozenset(
    {
        "OnLayout",
        "OnResize",
        "RefreshOverlays",
        "OverlayRects",
    }
)

#: A function whose name starts with one of these is a draw path.
DRAW_PREFIXES = ("Draw",)

_SLOT_RE = re.compile(r"\.(" + "|".join(SLOT_NAMES) + r")\b")

#: Identifier immediately before '(' on a line that opens a function body. Good
#: enough for these hand-written example views, and it errs towards NOT matching,
#: which makes a miss loud in the self-test rather than silent in the tree.
_FUNC_RE = re.compile(r"\b([A-Za-z_]\w*)\s*\([^;{}]*\)\s*(?:const\s*)?(?:noexcept\s*)?\{?\s*$")


@dataclass(frozen=True)
class Violation:
    path: str
    line: int
    function: str
    slot: str
    text: str

    def render(self) -> str:
        return (
            f"{self.path}:{self.line}: '{self.function}' reads the shell slot "
            f"'{self.slot}' while drawing. Declare the rectangle in the view's "
            f"*OverlayRects function and read it with Overlay(\"<name>\") instead.\n"
            f"    {self.text.strip()}"
        )


def _is_draw_function(name: str) -> bool:
    if name in DECLARATION_HOOKS:
        return False
    return any(name.startswith(prefix) for prefix in DRAW_PREFIXES)


def scan_source(text: str, path: str) -> list[Violation]:
    """Return every slot read that happens inside a draw function."""
    violations: list[Violation] = []
    current = ""

    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.split("//", 1)[0]

        # Track the enclosing function. A definition line ends with ') {' or ')'
        # followed by qualifiers; a call inside a body does not reset it because
        # a call line carries a trailing ';' or an argument list that the regex
        # above rejects.
        stripped = line.rstrip()
        if stripped.endswith("{"):
            match = _FUNC_RE.search(stripped)
            if match:
                current = match.group(1)

        for slot in _SLOT_RE.findall(line):
            if _is_draw_function(current):
                violations.append(
                    Violation(
                        path=path,
                        line=number,
                        function=current,
                        slot=slot,
                        text=raw,
                    )
                )

    return violations


def example_sources(root: str) -> Iterable[str]:
    """Every ``src/examples/**/*Example.cpp``, in a stable order."""
    base = os.path.join(root, "src", "examples")
    found: list[str] = []
    for directory, _dirs, files in os.walk(base):
        for name in files:
            if name.endswith("Example.cpp"):
                found.append(os.path.join(directory, name))
    return sorted(found)


def run(root: str) -> tuple[list[Violation], int]:
    violations: list[Violation] = []
    scanned = 0
    for path in example_sources(root):
        scanned += 1
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            text = handle.read()
        violations.extend(scan_source(text, os.path.relpath(path, root)))
    return violations, scanned


# --- seeded self-test --------------------------------------------------------
# Each case is (label, source, expected number of violations). The lint is only
# trusted if it catches the drift it exists for AND leaves ordinary drawing alone.

SEEDED_CASES: tuple[tuple[str, str, int], ...] = (
    (
        "slot read inside a Draw function is caught",
        """
        void DrawOverlay(const HudLayout& L) {
            const Rectangle area{ L.topBand.x + 4.0f, L.topBand.y, 330.0f, 20.0f };
            DrawRectangleRec(area, RED);
        }
        """,
        2,
    ),
    (
        "slot read inside RefreshOverlays is allowed",
        """
        void RefreshOverlays() {
            overlayCount_ = FibonacciOrbitOverlayRects(level, lines, layout_, overlays_);
            const float w = layout_.bottomCentre.w - 8.0f;
            (void)w;
        }
        """,
        0,
    ),
    (
        "slot read inside OnLayout / OnResize is allowed",
        """
        void OnResize(int width, int height) {
            layout_ = ComputeHudLayout(width, height, false);
        }
        void OnLayout(const HudLayout& layout) { layout_ = layout; }
        """,
        0,
    ),
    (
        "drawing from a declared rect is allowed",
        """
        void DrawBadge(const Rect& r) {
            DrawRectangleRec(Rectangle{ r.x, r.y, r.w, r.h }, GREEN);
            DrawText(text.data(), static_cast<int>(r.x + 10.0f), static_cast<int>(r.y + 8.0f), 15, WHITE);
        }
        """,
        0,
    ),
    (
        "drawing a graph from its own local geometry is allowed",
        """
        void DrawSpacingGraph(const Rect& box) {
            const float plotX = box.x + 6.0f;
            DrawLineEx(Vector2{ plotX, box.y }, Vector2{ plotX + 10.0f, box.y }, 1.0f, BLUE);
        }
        """,
        0,
    ),
    (
        "every slot name is covered",
        """
        void DrawEverything(const HudLayout& L) {
            use(L.sceneRect, L.topBand, L.bottomCentre, L.bottomRight, L.rightBelowInvariants);
        }
        """,
        5,
    ),
)


def selftest() -> int:
    failures = 0
    for label, source, expected in SEEDED_CASES:
        got = len(scan_source(source, "<seed>"))
        if got != expected:
            failures += 1
            print(f"FAIL selftest: {label}: expected {expected} violation(s), got {got}")
    total = len(SEEDED_CASES)
    if failures == 0:
        print(f"{PROGRAM}: selftest OK ({total} seeded cases)")
    return 1 if failures else 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "root",
        nargs="?",
        default=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
        help="repository root (defaults to the parent of this file's directory)",
    )
    parser.add_argument("--selftest", action="store_true", help="run the seeded cases and exit")
    args = parser.parse_args(argv)

    if args.selftest:
        return selftest()

    status = selftest()
    violations, scanned = run(args.root)

    if violations:
        for violation in violations:
            print(f"FAIL {violation.render()}")
        print(f"{PROGRAM}: {len(violations)} violation(s) in {scanned} example view(s)")
        return 1

    print(f"{PROGRAM}: OK -- {scanned} example view(s) draw only from declared rects")
    return status


if __name__ == "__main__":
    sys.exit(main())
