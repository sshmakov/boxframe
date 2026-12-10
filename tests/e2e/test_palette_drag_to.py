"""
E2E: Playwright ``locator.drag_to()`` from the palette onto the canvas.

This exercises the HTML5 drag-and-drop path end-to-end with Playwright's
high-level ``drag_to`` helper (``dragstart`` on the palette button ->
``dragover``/``drop`` on the canvas) and asserts BOTH that a block appears
AND that its ``data-coords`` equal the drop point — not just the block
count. The old ``test_drag_drop.py`` only asserted the count, which the
MR#9 regression (drop coordinates lost, block clamped to (0,0)) also
satisfied; asserting the coordinates is what actually guards the drop
point.

Coverage note (verified empirically): in Playwright 1.52/1.65
``locator.drag_to()`` performs a REAL mouse-based drag (hover source ->
mouse down -> move -> mouse up), which Chromium converts into an HTML5
drag-and-drop operation. That gesture DOES trigger the ``pointercancel``
race described above, so this test reproduces the (0,0) regression on the
un-fixed editor (it fails there) and passes once the fix is in place. It
complements ``test_palette_drag_coords.py`` (which drives the same race
with an explicit ``page.mouse`` drag): both assert the drop coordinates,
this one through Playwright's high-level ``drag_to`` helper.

Requires a running server at http://127.0.0.1:8000. Run separately from the
API tests (playwright sync API conflicts with pytest-asyncio — see AGENTS.md):

    pytest tests/e2e/test_palette_drag_to.py -v
"""

import math

import requests
from playwright.sync_api import Page, expect

from .conftest import BASE_URL


def _open_empty_layout(page: Page) -> str:
    """Create a project + empty layout through the API and open the editor.

    Waits until the app has loaded, measured the character cell and rendered
    the canvas (the same readiness contract as test_touch.py /
    test_palette_drag_coords.py).
    """
    project = requests.post(
        f"{BASE_URL}/api/projects/", json={"name": "E2E: Palette DragTo"}, timeout=5
    ).json()
    layout = requests.post(
        f"{BASE_URL}/api/projects/{project['id']}/layouts",
        json={"name": "DragTo Layout"}, timeout=5,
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
    """Canvas container rect (client px) + the app's character cell size."""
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
            return {
                x: r.x, y: r.y, w: r.width, h: r.height,
                cw: app.charWidth, ch: app.charHeight,
            };
        }"""
    )


def test_drag_to_palette_creates_block_at_drop_point(page: Page):
    """``locator.drag_to()`` a palette box onto the canvas center.

    The created block must appear AND its ``data-coords`` must equal the
    grid cell under the drop point (the canvas-container center), not (0,0).
    """
    _open_empty_layout(page)

    m = _canvas_metrics(page)
    assert m is not None, "editor app never became ready"

    btn = page.locator('.palette-btn[data-block-type="box"]').first
    expect(btn).to_be_visible()
    canvas = page.locator(".canvas-container").first
    expect(canvas).to_be_visible()

    # drag_to drops at the CENTER of the target (canvas-container). Reproduce
    # that point in client coordinates, then map it to the grid cell exactly
    # as _pixelToGrid does (content origin = container origin + scroll(0);
    # 16px wrapper padding; floor of px/cell).
    drop_x = m["x"] + m["w"] / 2
    drop_y = m["y"] + m["h"] / 2
    exp_x = math.floor((drop_x - m["x"] - 16) / m["cw"])
    exp_y = math.floor((drop_y - m["y"] - 16) / m["ch"])

    # Real high-level Playwright drag-and-drop.
    btn.drag_to(canvas, force=True)

    # The block appears (count contract).
    items = page.locator(".block-item")
    expect(items).to_have_count(1, timeout=5000)
    expect(page.locator(".block-item strong")).to_have_text("box")

    # The drop-point contract: data-coords == the grid cell under the drop.
    coords = items.first.get_attribute("data-coords")
    assert coords is not None, "the element row must expose data-coords"
    got_x, got_y = (int(v) for v in coords.split(","))

    # Regression signature: the block lands at (0,0) when the drop is lost.
    assert (got_x, got_y) != (0, 0), (
        f"the palette drag_to dropped at (0,0) — the drop point was lost "
        f"(expected ~({exp_x},{exp_y}))"
    )
    assert abs(got_x - exp_x) <= 1, (
        f"drop x lost: block at x={got_x}, expected {exp_x} "
        f"(drop {drop_x - m['x']:.0f}px / cw {m['cw']:.2f})"
    )
    assert abs(got_y - exp_y) <= 1, (
        f"drop y lost: block at y={got_y}, expected {exp_y} "
        f"(drop {drop_y - m['y']:.0f}px / ch {m['ch']:.2f})"
    )
