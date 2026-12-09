"""
E2E: mouse drag-and-drop from the palette keeps the DROP coordinates.

Regression guard for the bug introduced by MR #9 (touch input, issue #4):
the global canvas listeners moved from mouse* to Pointer Events, and the
document-level ``pointercancel`` handler started treating the cancel as a
release. A mouse drag over a ``draggable`` palette button IS an HTML5
drag-and-drop operation, and per the Pointer Events spec the browser fires
``pointercancel`` right after ``dragstart`` for it. The handler therefore
created the block at the cancel point (the palette — clamped to (0,0)) and
cleared ``dragMode``, so the real canvas ``drop`` bailed out and the drop
coordinates were lost: every palette drag landed at (0,0).

The existing ``test_drag_drop.py`` drags with ``page.drag_to`` and only
asserts the block COUNT, which the buggy path also satisfied — hence the
regression. This test drags with the real mouse and asserts the block's
GRID COORDINATES equal the drop point.

Requires a running server at http://127.0.0.1:8000. Run separately from the
API tests (playwright sync API conflicts with pytest-asyncio — see AGENTS.md):

    pytest tests/e2e/test_palette_drag_coords.py -v
"""

import math

import requests
from playwright.sync_api import Page, expect

from .conftest import BASE_URL


# Drop target inside the canvas content area, in CSS px from the canvas
# content origin (the task's "~300x200").
DROP_PX_X = 300
DROP_PX_Y = 200


def _open_empty_layout(page: Page) -> str:
    """Create a project + empty layout through the API and open the editor.

    Waits until the app has loaded, measured the character cell and rendered
    the canvas (the same readiness contract as test_touch.py).
    """
    project = requests.post(
        f"{BASE_URL}/api/projects/", json={"name": "E2E: Palette Drag Coords"}, timeout=5
    ).json()
    layout = requests.post(
        f"{BASE_URL}/api/projects/{project['id']}/layouts",
        json={"name": "Drag Layout"}, timeout=5,
    ).json()

    page.goto(f"{BASE_URL}/layout/{layout['id']}")
    page.wait_for_function(
        """() => {
            for (const el of document.querySelectorAll('[x-data]')) {
                const app = el._x_dataStack ? el._x_dataStack[0] : null;
                if (app && Array.isArray(app.blocks)) {
                    return !app.loading && app.charWidth > 0 && app.charHeight > 0;
                }
            }
            return false;
        }""",
        timeout=10000,
    )
    return layout["id"]


def _canvas_metrics(page: Page) -> dict:
    """Canvas container origin + the app's character cell size."""
    return page.evaluate(
        """() => {
            const c = document.querySelector('.canvas-container');
            if (!c) return null;
            let app = null;
            for (const el of document.querySelectorAll('[x-data]')) {
                const a = el._x_dataStack ? el._x_dataStack[0] : null;
                if (a && Array.isArray(a.blocks) && a.charWidth > 0) app = a;
            }
            if (!app) return null;
            const r = c.getBoundingClientRect();
            return { x: r.x, y: r.y, cw: app.charWidth, ch: app.charHeight };
        }"""
    )


def test_mouse_palette_drag_keeps_drop_coordinates(page: Page):
    """Drag a palette component with the MOUSE onto the canvas at ~300x200.

    The created block must land at the drop point, not at (0,0).
    """
    _open_empty_layout(page)

    m = _canvas_metrics(page)
    assert m is not None, "editor app never became ready"

    # The drop point in client coordinates: the canvas container origin plus
    # the 16px .render-wrapper padding plus the pixel offset (the same
    # mapping _pixelToGrid applies in reverse).
    drop_x = m["x"] + 16 + DROP_PX_X
    drop_y = m["y"] + 16 + DROP_PX_Y
    # The expected grid cell — floor of the pixel offset over the cell size.
    # A half-cell margin keeps the assertion insensitive to sub-pixel drift.
    exp_x = math.floor(DROP_PX_X / m["cw"])
    exp_y = math.floor(DROP_PX_Y / m["ch"])

    btn = page.locator('.palette-btn[data-block-type="box"]').first
    expect(btn).to_be_visible()
    bb = btn.bounding_box()
    assert bb is not None

    # A real mouse drag: press on the palette button, carry the cursor onto
    # the canvas, release. Chromium runs its native HTML5 drag-and-drop for
    # this gesture (dragstart → pointercancel → dragover → drop → dragend).
    page.mouse.move(bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2)
    page.mouse.down()
    steps = 12
    for i in range(1, steps + 1):
        page.mouse.move(
            bb["x"] + bb["width"] / 2 + (drop_x - bb["x"] - bb["width"] / 2) * i / steps,
            bb["y"] + bb["height"] / 2 + (drop_y - bb["y"] - bb["height"] / 2) * i / steps,
            steps=2,
        )
    page.mouse.up()

    # Exactly one block, created by the drop.
    items = page.locator(".block-item")
    expect(items).to_have_count(1, timeout=5000)
    expect(page.locator(".block-item strong")).to_have_text("box")

    coords = items.first.get_attribute("data-coords")
    assert coords is not None, "the element row must expose data-coords"
    got_x, got_y = (int(v) for v in coords.split(","))

    # The regression signature: the block lands at (0,0) when the drop
    # coordinates are lost.
    assert (got_x, got_y) != (0, 0), (
        f"the palette drag dropped at (0,0) — the drop point was lost "
        f"(expected ~({exp_x},{exp_y}))"
    )
    assert abs(got_x - exp_x) <= 1, (
        f"drop x lost: block at x={got_x}, expected {exp_x} "
        f"(drop {DROP_PX_X}px / cw {m['cw']:.2f})"
    )
    assert abs(got_y - exp_y) <= 1, (
        f"drop y lost: block at y={got_y}, expected {exp_y} "
        f"(drop {DROP_PX_Y}px / ch {m['ch']:.2f})"
    )
