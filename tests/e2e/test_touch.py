"""
End-to-end tests for touch input (Этап 1 — issue #4).

Exercise the canvas on a touch-capable mobile context (Pixel 7): select,
move, resize, edit text, add a block from the palette (placement mode) and
undo — the acceptance criteria of issue #4 — plus the 44px touch-target and
16px input-font guarantees (no iOS auto-zoom).

Pointer Events are dispatched synthetically (pointerType 'touch') because
Playwright's touchscreen API only supports taps; the editor listens on the
canvas (pointerdown) and on document (pointermove/up), and a bubbling
synthetic event reaches both. The editor's setPointerCapture is wrapped in
try/catch, so an unknown synthetic pointerId is ignored.

Requires a running server at http://127.0.0.1:8000. Run separately from the
API tests (playwright sync API conflicts with pytest-asyncio — see AGENTS.md):

    pytest tests/e2e/test_touch.py -v
"""

import re

import requests
from playwright.sync_api import Page, expect

from .conftest import BASE_URL


# ── helpers ───────────────────────────────────────────────────────────

def _create_layout_with_block(page: Page, specs: list[dict]) -> tuple[str, list[str]]:
    """Create an ``E2E: Touch`` project + layout and seed blocks via the API.

    Returns (layout_id, [block_ids]). The editor page is opened and the app
    is waited until it has loaded the blocks and measured the char size.
    """
    project = requests.post(
        f"{BASE_URL}/api/projects/", json={"name": "E2E: Touch"}, timeout=5
    ).json()
    layout = requests.post(
        f"{BASE_URL}/api/projects/{project['id']}/layouts",
        json={"name": "Touch Layout"}, timeout=5,
    ).json()
    block_ids = []
    for spec in specs:
        payload = {
            "block_type": spec["block_type"],
            "x": spec["x"], "y": spec["y"],
            "width": spec["width"], "height": spec["height"],
        }
        if "content" in spec:
            payload["content"] = spec["content"]
        if "parent_index" in spec:
            payload["parent_id"] = block_ids[spec["parent_index"]]
        r = requests.post(
            f"{BASE_URL}/api/layouts/{layout['id']}/blocks", json=payload, timeout=5
        )
        assert r.status_code == 200
        block_ids.append(r.json()["id"])

    page.goto(f"{BASE_URL}/layout/{layout['id']}")
    page.wait_for_function(
        """(n) => {
            for (const el of document.querySelectorAll('[x-data]')) {
                const app = el._x_dataStack ? el._x_dataStack[0] : null;
                if (app && Array.isArray(app.blocks)) {
                    return !app.loading && app.blocks.length === n && app.charWidth > 0;
                }
            }
            return false;
        }""",
        arg=len(block_ids), timeout=10000,
    )
    for bid in block_ids:
        expect(page.locator(f'.block-preview[data-block-id="{bid}"]')).to_be_visible()
    return layout["id"], block_ids


def _metrics(page: Page, block_id: str, bw: int, bh: int) -> dict:
    """Canvas container origin + char cell size (cw, ch), measured atomically."""
    for _ in range(20):
        m = page.evaluate(
            """(args) => {
                const [blockId, bw, bh] = args;
                const c = document.querySelector('.canvas-container');
                const b = document.querySelector('.block-preview[data-block-id="' + blockId + '"]');
                if (!c || !b) return null;
                const cr = c.getBoundingClientRect();
                const br = b.getBoundingClientRect();
                if (br.width === 0 || br.height === 0) return null;
                let app = null;
                for (const el of document.querySelectorAll('[x-data]')) {
                    const a = el._x_dataStack ? el._x_dataStack[0] : null;
                    if (a && Array.isArray(a.blocks) && a.charWidth > 0) app = a;
                }
                if (app && Math.abs(br.width - app.charWidth * bw) > 0.5) return null;
                return { container: {x: cr.x, y: cr.y}, cw: br.width / bw, ch: br.height / bh };
            }""",
            [block_id, bw, bh],
        )
        if m:
            return m
        page.wait_for_timeout(100)
    raise AssertionError("canvas metrics never settled")


def _dispatch_pointer(page: Page, etype: str, x: float, y: float, pid: int = 1) -> None:
    """Dispatch a bubbling synthetic PointerEvent (pointerType 'touch')."""
    page.evaluate(
        """(args) => {
            const [etype, x, y, pid] = args;
            const canvas = document.querySelector('.canvas-container');
            const ev = new PointerEvent(etype, {
                bubbles: true, cancelable: true, composed: true,
                pointerId: pid, pointerType: 'touch', isPrimary: true,
                clientX: x, clientY: y, button: 0, buttons: etype === 'pointerup' ? 0 : 1,
            });
            canvas.dispatchEvent(ev);
        }""",
        [etype, x, y, pid],
    )


def _touch_drag(page: Page, x0: float, y0: float, x1: float, y1: float,
                steps: int = 8, burst: int = 4) -> None:
    """A full touch drag: pointerdown → N pointermoves → pointerup.

    The first ``burst`` moves are dispatched in the SAME evaluate as the
    pointerdown. On a touch pointerdown the editor arms a 500 ms
    long-press timer, and a move that arrives after it fires is swallowed
    (``longPressFired`` blocks the pending→move transition): under CI load
    a per-move CDP round-trip can exceed 500 ms, the drag never starts and
    the block stays put — the `([4, 4], [4, 4])` flake (precedent 06a5e98).
    Dispatching the threshold-crossing moves synchronously right after the
    press (one JS task, no round-trip) makes the drag start deterministic;
    the remaining moves keep small pauses so the editor still sees a
    natural motion sequence.
    """
    points = [(x0 + (x1 - x0) * i / steps, y0 + (y1 - y0) * i / steps)
              for i in range(1, steps + 1)]
    page.evaluate(
        """(args) => {
            const [x0, y0, head] = args;
            const canvas = document.querySelector('.canvas-container');
            const send = (etype, x, y) => canvas.dispatchEvent(new PointerEvent(etype, {
                bubbles: true, cancelable: true, composed: true,
                pointerId: 1, pointerType: 'touch', isPrimary: true,
                clientX: x, clientY: y, button: 0, buttons: 1,
            }));
            send('pointerdown', x0, y0);
            for (const [x, y] of head) send('pointermove', x, y);
        }""",
        [x0, y0, points[:burst]],
    )
    for x, y in points[burst:]:
        _dispatch_pointer(page, "pointermove", x, y)
        page.wait_for_timeout(15)
    _dispatch_pointer(page, "pointerup", x1, y1)


def _block_center(page: Page, block_id: str) -> tuple[float, float]:
    """The viewport centre of a block's overlay (Playwright-accurate).

    The grid math (container origin + padding + N·char) is fragile under
    the mobile layout (the stacked sidebar shifts the canvas, and any
    scroll offset the editor applies is invisible to it), so a tap aimed
    by grid math can land on empty canvas and clear the selection. The
    overlay's own bounding box is the ground truth for where the block is
    on screen — the editor hit-tests the same rect.
    """
    box = page.locator(f'.block-preview[data-block-id="{block_id}"]').bounding_box()
    assert box is not None, f"block {block_id} has no bounding box"
    return box["x"] + box["width"] / 2, box["y"] + box["height"] / 2


def _tap_block(page: Page, block_id: str) -> None:
    """A touch tap on the centre of a block (down + up, no move)."""
    x, y = _block_center(page, block_id)
    _dispatch_pointer(page, "pointerdown", x, y)
    page.wait_for_timeout(50)
    _dispatch_pointer(page, "pointerup", x, y)
    page.wait_for_timeout(150)


def _long_press_block(page: Page, block_id: str, hold_ms: int = 650) -> None:
    """A touch long-press on the centre of a block (hold, no move)."""
    x, y = _block_center(page, block_id)
    _dispatch_pointer(page, "pointerdown", x, y)
    page.wait_for_timeout(hold_ms)
    _dispatch_pointer(page, "pointerup", x, y)
    page.wait_for_timeout(150)


def _block_coords(page: Page, block_id: str) -> tuple[int, int]:
    """The stored (x, y) of a block from the app state."""
    return page.evaluate(
        """(bid) => {
            for (const el of document.querySelectorAll('[x-data]')) {
                const app = el._x_dataStack ? el._x_dataStack[0] : null;
                if (app && Array.isArray(app.blocks)) {
                    const b = app.blocks.find(x => x.id === bid);
                    if (b) return [b.x, b.y];
                }
            }
            return null;
        }""",
        block_id,
    )


def _app_state(page: Page) -> dict:
    """A snapshot of the editor app's selection / placement / edit state."""
    return page.evaluate(
        """() => {
            for (const el of document.querySelectorAll('[x-data]')) {
                const app = el._x_dataStack ? el._x_dataStack[0] : null;
                if (app && Array.isArray(app.blocks)) {
                    return {
                        selected: app.selectedIds.slice(),
                        placement: app.placementType,
                        editing: !!app.editingBlock,
                        undo: app.undoCount,
                    };
                }
            }
            return null;
        }"""
    )


# ── tests ─────────────────────────────────────────────────────────────

def test_touch_tap_selects_block(mobile_page: Page):
    """A touch tap on a block selects it (no accidental drag)."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 4, "y": 4, "width": 12, "height": 6},
    ])
    m = _metrics(mobile_page, box_id, 12, 6)
    cx = m["container"]["x"] + 16 + 6 * m["cw"]   # inside the box
    cy = m["container"]["y"] + 16 + 6 * m["ch"]

    _dispatch_pointer(mobile_page, "pointerdown", cx, cy)
    mobile_page.wait_for_timeout(50)
    _dispatch_pointer(mobile_page, "pointerup", cx, cy)
    mobile_page.wait_for_timeout(150)

    assert _app_state(mobile_page)["selected"] == [box_id]


def test_touch_tap_on_list_row_highlights_block(mobile_page: Page):
    """A tap on an elements-tree row outlines the block on the canvas and
    the highlight clears on its own — the touch replacement for the hover
    highlight, which must not stay sticky after a tap (issue #4)."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 4, "y": 4, "width": 12, "height": 6},
    ])
    row = mobile_page.locator(".block-item", has_text="box").first
    row.tap()
    mobile_page.wait_for_timeout(100)

    sel = f'.block-preview--hover[data-block-id="{box_id}"]'
    expect(mobile_page.locator(sel)).to_have_count(1)

    # The tap highlight is transient (the hover clear timer).
    mobile_page.wait_for_timeout(1400)
    expect(mobile_page.locator(".block-preview--hover")).to_have_count(0)


def test_touch_drag_moves_block(mobile_page: Page):
    """A touch drag past the threshold moves the block (commit on release)."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 4, "y": 4, "width": 12, "height": 6},
    ])
    m = _metrics(mobile_page, box_id, 12, 6)
    # Anchor the drag on the block's on-screen centre (robust to the
    # mobile layout / any canvas scroll — see _block_center).
    start = _block_center(mobile_page, box_id)
    before = _block_coords(mobile_page, box_id)

    # drag +3 cells right, +2 down (well past the 10px touch threshold)
    _touch_drag(mobile_page, start[0], start[1],
                start[0] + 3 * m["cw"], start[1] + 2 * m["ch"])
    mobile_page.wait_for_timeout(400)

    after = _block_coords(mobile_page, box_id)
    assert after[0] == before[0] + 3, (before, after)
    assert after[1] == before[1] + 2, (before, after)


def test_touch_long_press_toggles_multiselect(mobile_page: Page):
    """A ~500ms long-press on a block toggles it into the multi-selection."""
    _, (a_id, b_id) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 8, "height": 4},
        {"block_type": "box", "x": 20, "y": 2, "width": 8, "height": 4},
    ])
    # select the first box with a tap (on its on-screen centre)
    _tap_block(mobile_page, a_id)
    assert _app_state(mobile_page)["selected"] == [a_id]

    # long-press the second box (hold > 500ms, no move)
    _long_press_block(mobile_page, b_id)

    sel = set(_app_state(mobile_page)["selected"])
    assert sel == {a_id, b_id}, sel


def test_touch_resize_via_selection_handle(mobile_page: Page):
    """Dragging the selection frame's corner handle resizes the block."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 4, "y": 4, "width": 12, "height": 6},
    ])
    m = _metrics(mobile_page, box_id, 12, 6)
    # select via a tap on the block's on-screen centre
    _tap_block(mobile_page, box_id)
    mobile_page.wait_for_timeout(200)

    handle = mobile_page.locator(".block-selection .sel-resize--se")
    expect(handle).to_be_visible()
    hb = handle.bounding_box()
    hx, hy = hb["x"] + hb["width"] / 2, hb["y"] + hb["height"] / 2
    before = _block_coords(mobile_page, box_id)

    # pointerdown must land on the handle itself (the canvas handler
    # ignores presses inside the selection frame); the moves and the
    # release are tracked by the document-level pointer listeners.
    _dispatch_pointer_on(mobile_page, ".block-selection .sel-resize--se",
                         "pointerdown", hx, hy)
    for i in range(1, 9):
        t = i / 8
        _dispatch_pointer(mobile_page, "pointermove",
                          hx + 3 * m["cw"] * t, hy + 2 * m["ch"] * t)
        mobile_page.wait_for_timeout(15)
    _dispatch_pointer(mobile_page, "pointerup", hx + 3 * m["cw"], hy + 2 * m["ch"])
    mobile_page.wait_for_timeout(400)

    # the block grew: width/height increased (stored size changes)
    new_size = mobile_page.evaluate(
        """(bid) => {
            for (const el of document.querySelectorAll('[x-data]')) {
                const app = el._x_dataStack ? el._x_dataStack[0] : null;
                if (app && Array.isArray(app.blocks)) {
                    const b = app.blocks.find(x => x.id === bid);
                    if (b) return [b.width, b.height];
                }
            }
            return null;
        }""",
        box_id,
    )
    assert new_size[0] >= 14 and new_size[1] >= 7, new_size
    assert before is not None


def test_edit_text_button_opens_inline_editor(mobile_page: Page):
    """The properties panel's Edit text button opens the inline editor."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 4, "y": 4, "width": 12, "height": 6,
         "content": "hello"},
    ])
    # select via a tap on the block's on-screen centre
    _tap_block(mobile_page, box_id)
    mobile_page.wait_for_timeout(200)

    btn = mobile_page.locator(".block-props .edit-text-btn")
    expect(btn).to_be_visible()
    btn.click()
    mobile_page.wait_for_timeout(200)
    expect(mobile_page.locator(".block-edit-overlay")).to_be_visible()
    assert _app_state(mobile_page)["editing"] is True


def test_palette_placement_mode_adds_block(mobile_page: Page):
    """Long-press a palette type → tap the canvas → the block is created."""
    layout_id, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 8, "height": 4},
    ])
    # long-press the "button" palette button (arms placement mode).
    # pointerdown must land on the palette button itself (its own
    # pointerdown handler arms the long-press); the release is caught by
    # the document-level pointerup listener.
    sel = '.palette-btn[data-block-type="button"]'
    bb = mobile_page.locator(sel).first.bounding_box()
    bx, by = bb["x"] + bb["width"] / 2, bb["y"] + bb["height"] / 2
    _dispatch_pointer_on(mobile_page, sel, "pointerdown", bx, by)
    mobile_page.wait_for_timeout(650)
    _dispatch_pointer(mobile_page, "pointerup", bx, by)
    mobile_page.wait_for_timeout(150)
    assert _app_state(mobile_page)["placement"] == "button"

    # tap the canvas to place it
    m = _metrics(mobile_page, box_id, 8, 4)
    tx = m["container"]["x"] + 16 + 30 * m["cw"]
    ty = m["container"]["y"] + 16 + 20 * m["ch"]
    _dispatch_pointer(mobile_page, "pointerdown", tx, ty)
    mobile_page.wait_for_timeout(50)
    _dispatch_pointer(mobile_page, "pointerup", tx, ty)
    mobile_page.wait_for_timeout(400)

    expect(mobile_page.locator(".block-item")).to_have_count(2)
    assert _app_state(mobile_page)["placement"] is None


def _dispatch_pointer_on(page: Page, selector: str, etype: str, x: float, y: float, pid: int = 1) -> None:
    """Dispatch a synthetic touch PointerEvent on the element matching
    ``selector`` (bubbles to document, so the global pointermove/up
    listeners see it too)."""
    page.evaluate(
        """(args) => {
            const [sel, etype, x, y, pid] = args;
            const el = document.querySelector(sel);
            const ev = new PointerEvent(etype, {
                bubbles: true, cancelable: true, composed: true,
                pointerId: pid, pointerType: 'touch', isPrimary: true,
                clientX: x, clientY: y, button: 0, buttons: etype === 'pointerup' ? 0 : 1,
            });
            el.dispatchEvent(ev);
        }""",
        [selector, etype, x, y, pid],
    )


def test_touch_targets_at_least_44px(mobile_page: Page):
    """Palette and header buttons reach a 44px touch target on mobile."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 8, "height": 4},
    ])
    # Select the block so the properties panel (and its action buttons)
    # is visible — hidden elements have no bounding box.
    _tap_block(mobile_page, box_id)
    mobile_page.wait_for_timeout(200)

    checked = 0
    for sel in (".palette-btn", ".btn-sm", ".action-btn", ".style-btn"):
        loc = mobile_page.locator(sel).first
        if loc.count() == 0 or not loc.is_visible():
            continue
        loc.scroll_into_view_if_needed()
        box = loc.bounding_box()
        assert box is not None, f"{sel}: no box"
        assert box["height"] >= 44, f"{sel} height {box['height']} < 44"
        checked += 1
    assert checked >= 3, f"expected ≥3 visible controls, got {checked}"


def test_input_font_size_16px_no_zoom(mobile_page: Page):
    """A focused editor field is 16px (iOS auto-zoom guard)."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 4, "y": 4, "width": 12, "height": 6},
    ])
    # select via a tap on the block's on-screen centre
    _tap_block(mobile_page, box_id)
    mobile_page.wait_for_timeout(200)

    # The number fields (Geometry) live in the all-properties modal — the
    # floating panel only carries the primary sections (Style/Fill/Text).
    # A typed number is exactly the field iOS would auto-zoom on, so the
    # 16px guarantee is checked where those inputs actually render.
    mobile_page.locator(".block-props .action-btn.props-modal-btn").click()
    modal = mobile_page.locator(".props-modal")
    expect(modal).to_be_visible()

    num = modal.locator(".prop input[type='number']").first
    expect(num).to_be_visible()
    fs = num.evaluate("el => parseFloat(getComputedStyle(el).fontSize)")
    assert fs >= 16, f"property input font-size {fs} < 16 (iOS would zoom)"
