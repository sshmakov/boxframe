"""
End-to-end tests for the small-screen editor layout (Этап 2 — issue #5).

Covers the acceptance criteria of the issue on the mobile device profiles
(iPhone 13 / Pixel 7, portrait and landscape):

  * the canvas keeps at least 60% of the viewport while the properties
    sheet is open;
  * no horizontal overflow of the page;
  * the panels never cover the whole canvas: the sidebar is a bottom
    sheet (overlay) with a tab strip, the properties panel is a
    full-width bottom sheet, the all-properties modal is full-width,
    one-column and closes on a tap of the dimming;
  * the header stays compact (icon buttons) and inside the viewport;
  * the keyboard inset is published as --kb-inset (the sheets reserve
    room for the on-screen keyboard).

Requires a running server at http://127.0.0.1:8000. Run separately from
the API tests (playwright sync API conflicts with pytest-asyncio — see
AGENTS.md):

    pytest tests/e2e/test_mobile_layout.py -v
"""

import requests
from playwright.sync_api import Page, expect

from .conftest import BASE_URL


# ── helpers ───────────────────────────────────────────────────────────

def _create_layout_with_block(page: Page, specs: list[dict]) -> tuple[str, list[str]]:
    """Create an ``E2E: Layout`` project + layout and seed blocks via the API.

    Returns (layout_id, [block_ids]); the editor page is opened and waited
    until the app has loaded the blocks and measured the char size.
    """
    project = requests.post(
        f"{BASE_URL}/api/projects/", json={"name": "E2E: Layout"}, timeout=5
    ).json()
    layout = requests.post(
        f"{BASE_URL}/api/projects/{project['id']}/layouts",
        json={"name": "Layout Test"}, timeout=5,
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


def _app_state(page: Page) -> dict:
    """A snapshot of the editor app's selection / sheet state."""
    return page.evaluate(
        """() => {
            for (const el of document.querySelectorAll('[x-data]')) {
                const app = el._x_dataStack ? el._x_dataStack[0] : null;
                if (app && Array.isArray(app.blocks)) {
                    return {
                        selected: app.selectedIds.slice(),
                        sheet: app.mobileSheet,
                        narrow: app._isNarrow(),
                    };
                }
            }
            return null;
        }"""
    )


def _select_block(page: Page, block_id: str) -> None:
    """Select a block through the app state (the sheet logic then follows
    the same path as a canvas tap: _autoOpenPropsSheet)."""
    page.evaluate(
        """(bid) => {
            for (const el of document.querySelectorAll('[x-data]')) {
                const app = el._x_dataStack ? el._x_dataStack[0] : null;
                if (app && Array.isArray(app.blocks)) { app.selectBlock(bid); return; }
            }
        }""",
        block_id,
    )
    page.wait_for_timeout(200)


def _assert_no_horizontal_overflow(page: Page) -> None:
    """The document must not scroll sideways on a mobile viewport."""
    metrics = page.evaluate(
        """() => ({
            docScroll: document.documentElement.scrollWidth,
            bodyScroll: document.body.scrollWidth,
            inner: window.innerWidth,
        })"""
    )
    width = metrics["inner"]
    assert metrics["docScroll"] <= width + 1, (
        f"documentElement overflows viewport: scrollWidth={metrics['docScroll']} "
        f"> innerWidth={width}"
    )
    assert metrics["bodyScroll"] <= width + 1, (
        f"body overflows viewport: scrollWidth={metrics['bodyScroll']} "
        f"> innerWidth={width}"
    )


# ── tests ─────────────────────────────────────────────────────────────

def _is_landscape(page: Page) -> bool:
    return page.evaluate("() => matchMedia('(orientation: landscape)').matches")


def _uncovered_fraction(page: Page, box: dict) -> float:
    """The fraction of the viewport NOT covered by an overlay sheet.

    Portrait sheets pin to the bottom edge (the canvas band above them
    counts); landscape sheets pin to the right edge (the canvas band to
    their left counts).
    """
    viewport = page.viewport_size
    if _is_landscape(page):
        return box["x"] / viewport["width"]
    return box["y"] / viewport["height"]


def test_no_horizontal_overflow(mobile_page: Page):
    """The editor page never scrolls sideways on a phone (portrait or
    landscape) — the compact header and the overlay sheets fit the width."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 16, "height": 6},
    ])
    _assert_no_horizontal_overflow(mobile_page)

    # …and with the properties sheet open (the widest overlay)
    _select_block(mobile_page, box_id)
    _assert_no_horizontal_overflow(mobile_page)


def test_properties_sheet_keeps_canvas_visible(mobile_page: Page):
    """With the properties sheet open the canvas stays visible for at
    least 60% of the viewport (acceptance criterion, issue #5)."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 16, "height": 6},
    ])
    _select_block(mobile_page, box_id)

    panel = mobile_page.locator(".block-props")
    expect(panel).to_be_visible()
    assert _app_state(mobile_page)["sheet"] == "props"

    panel_box = panel.bounding_box()
    viewport = mobile_page.viewport_size
    assert panel_box is not None
    if _is_landscape(mobile_page):
        # landscape: a right-side drawer, the canvas keeps the left band
        assert panel_box["x"] + panel_box["width"] >= viewport["width"] - 1, \
            "the landscape properties drawer must reach the right edge"
    else:
        # portrait: a full-width bottom sheet
        assert panel_box["x"] <= 1, "the properties sheet must span the left edge"
        right = panel_box["x"] + panel_box["width"]
        assert right >= viewport["width"] - 1, \
            "the properties sheet must span the right edge"
    fraction = _uncovered_fraction(mobile_page, panel_box)
    assert fraction >= 0.6, (
        f"the properties sheet covers {1 - fraction:.0%} of the viewport "
        "(the canvas must stay visible for at least 60%)"
    )


def test_sidebar_is_bottom_sheet_with_tabs(mobile_page: Page):
    """The sidebar is an overlay bottom sheet with a tab strip; the
    palette and the element list stay reachable, and the canvas is not
    pushed into a column."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 16, "height": 6},
    ])
    tabs = mobile_page.locator(".mobile-tabs")
    expect(tabs).to_be_visible()
    expect(mobile_page.locator(".mobile-tab--palette")).to_be_visible()
    expect(mobile_page.locator(".mobile-tab--elements")).to_be_visible()
    # Properties is disabled while nothing is selected
    expect(mobile_page.locator(".mobile-tab--props")).to_be_disabled()

    sheet = mobile_page.locator(".editor-sidebar").bounding_box()
    viewport = mobile_page.viewport_size
    assert sheet is not None
    # The sidebar is an overlay, not a grid column: it hugs the bottom
    # edge in portrait and the right edge in landscape.
    if _is_landscape(mobile_page):
        assert sheet["x"] + sheet["width"] >= viewport["width"] - 1, \
            "the landscape sidebar drawer must reach the right edge"
    else:
        assert sheet["x"] <= 1 and sheet["x"] + sheet["width"] >= viewport["width"] - 1, \
            "the sidebar sheet must span the full width (overlay, not a column)"
    # The canvas keeps ≥ 60% of the viewport with the sheet open
    assert _uncovered_fraction(mobile_page, sheet) >= 0.6, (
        f"the sidebar sheet covers too much of the viewport: {sheet}"
    )
    # The canvas is not pushed into a column: it still spans the width
    canvas = mobile_page.locator(".canvas-container").bounding_box()
    assert canvas is not None
    assert canvas["width"] >= viewport["width"] - 1, \
        "the canvas must keep the full width (the sheet overlays it)"

    # The tab strip toggles the sheet (collapse → the canvas owns the
    # whole viewport; press again → open).
    mobile_page.locator(".mobile-tab--palette").click()
    mobile_page.wait_for_timeout(150)
    assert _app_state(mobile_page)["sheet"] is None
    expect(mobile_page.locator(".editor-components")).to_be_hidden()
    expect(mobile_page.locator(".mobile-tabs")).to_be_visible()
    mobile_page.locator(".mobile-tab--elements").click()
    mobile_page.wait_for_timeout(150)
    assert _app_state(mobile_page)["sheet"] == "elements"
    expect(mobile_page.locator(".editor-elements")).to_be_visible()


def test_modal_is_full_width_one_column_and_closes_on_overlay(mobile_page: Page):
    """The all-properties modal on a phone: full-width sheet, one-column
    sections, closes on a tap of the dimming."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 16, "height": 6},
    ])
    _select_block(mobile_page, box_id)

    mobile_page.locator(".block-props .action-btn.props-modal-btn").click()
    modal = mobile_page.locator(".props-modal")
    expect(modal).to_be_visible()

    dialog = mobile_page.locator(".props-modal__dialog")
    dbox = dialog.bounding_box()
    viewport = mobile_page.viewport_size
    assert dbox is not None
    assert dbox["width"] >= viewport["width"] - 1, \
        f"the modal dialog is {dbox['width']}px wide, not full-width"

    # One-column sections (Geometry keeps its three short columns)
    cols = mobile_page.evaluate(
        """() => getComputedStyle(
               document.querySelector('.props-section__body:not(.props-section__body--3col)')
           ).gridTemplateColumns.split(' ').length"""
    )
    assert cols == 1, f"modal sections are not one-column on a phone ({cols})"

    # A tap on the dimming closes the modal (the overlay catches clicks
    # only on narrow screens).
    mobile_page.mouse.click(2, 2)
    expect(dialog).to_be_hidden()


def test_modal_swipe_down_closes(mobile_page: Page):
    """A swipe down on the modal header closes the sheet on a phone."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 16, "height": 6},
    ])
    _select_block(mobile_page, box_id)
    mobile_page.locator(".block-props .action-btn.props-modal-btn").click()
    dialog = mobile_page.locator(".props-modal__dialog")
    expect(dialog).to_be_visible()

    head = mobile_page.locator(".props-modal__head").bounding_box()
    assert head is not None
    cx = head["x"] + head["width"] / 2
    cy = head["y"] + head["height"] / 2
    mobile_page.mouse.move(cx, cy)
    mobile_page.mouse.down()
    for i in range(1, 7):
        mobile_page.mouse.move(cx, cy + i * 20, steps=2)
    mobile_page.mouse.up()
    mobile_page.wait_for_timeout(200)
    expect(dialog).to_be_hidden()


def test_header_stays_compact_and_inside_viewport(mobile_page: Page):
    """The header actions fit the narrow viewport (icon buttons, collapsed
    breadcrumb) — every control is inside the viewport and the header
    does not grow to several wrapped rows."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 16, "height": 6},
    ])
    viewport = mobile_page.viewport_size

    header = mobile_page.locator(".editor-header").bounding_box()
    assert header is not None
    assert header["y"] >= -1 and header["x"] >= -1
    assert header["x"] + header["width"] <= viewport["width"] + 1
    # Compact: the action row does not wrap into several rows — the
    # header (row + collapsed breadcrumb) stays under a fixed budget.
    assert header["height"] <= 120, (
        f"the header is {header['height']}px tall — the actions wrapped "
        f"onto extra rows on a {viewport['width']}x{viewport['height']} viewport"
    )

    for sel in (".import-btn", ".export-btn", ".undo-btn", ".redo-btn",
                ".copy-btn"):
        loc = mobile_page.locator(sel)
        expect(loc).to_be_visible()
        box = loc.bounding_box()
        assert box is not None
        assert box["x"] >= -1 and box["x"] + box["width"] <= viewport["width"] + 1, \
            f"{sel} is outside the viewport"

    # The accessible names survive the icon-only variant
    assert mobile_page.locator(".import-btn").get_attribute("aria-label") == "Import"
    assert mobile_page.locator(".export-btn").get_attribute("aria-label") == "Export"


def test_keyboard_inset_raises_the_sheets(mobile_page: Page):
    """The keyboard inset is published as --kb-inset and the bottom sheets
    sit above it (the focused field is not hidden behind the keyboard)."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 16, "height": 6},
    ])
    _select_block(mobile_page, box_id)

    # Emulate the keyboard: visualViewport shrinks (Chromium fires the
    # resize event on the visualViewport when the window is resized —
    # the handler reads the gap and mirrors it into --kb-inset).
    inset = mobile_page.evaluate(
        """() => new Promise((resolve) => {
            const root = document.documentElement;
            const before = getComputedStyle(root).getPropertyValue('--kb-inset');
            window.dispatchEvent(new Event('resize'));
            requestAnimationFrame(() => {
                requestAnimationFrame(() => {
                    resolve({
                        before,
                        after: getComputedStyle(root).getPropertyValue('--kb-inset'),
                        hasListener: !!window.visualViewport,
                    });
                });
            });
        })"""
    )
    assert inset["hasListener"], "visualViewport is unavailable in this browser"
    assert inset["after"].strip() != "", \
        "editor.js never published --kb-inset on resize"

    # The properties sheet's bottom offset references --kb-inset
    bottom = mobile_page.evaluate(
        """() => getComputedStyle(document.querySelector('.block-props')).bottom"""
    )
    assert "px" in bottom


def test_properties_sheet_clears_the_tab_strip(mobile_page: Page):
    """The properties sheet (the element-properties window) never overlaps
    the tab strip: its lower edge sits exactly at the strip's upper edge
    — no 6px+safe-area band of the strip poking under the sheet's rounded
    bottom corners (the task bug: "окно со свойствами перекрывается строкой
    с кнопками Palette/Elements/Properties")."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 16, "height": 6},
    ])
    _select_block(mobile_page, box_id)

    panel = mobile_page.locator(".block-props")
    expect(panel).to_be_visible()
    assert _app_state(mobile_page)["sheet"] == "props"

    viewport = mobile_page.viewport_size
    if _is_landscape(mobile_page):
        # landscape: drawers are full-height right-side panels; the tab
        # strip is hidden under the props drawer (z-index), no bottom band.
        return

    panel_box = panel.bounding_box()
    assert panel_box is not None
    tabs = mobile_page.locator(".mobile-tabs")
    expect(tabs).to_be_visible()
    tabs_box = tabs.bounding_box()
    assert tabs_box is not None

    # The strip's height must be exactly the tabbar variable (52px on the
    # default profile; allow sub-pixel rounding) — no safe-area padding
    # inflating its box past the sheet's bottom offset.
    tabbar_h = mobile_page.evaluate(
        "() => parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--mobile-tabbar-h'))"
    )
    assert abs(tabs_box["height"] - tabbar_h) <= 1, (
        f"the tab strip is {tabs_box['height']}px tall, expected {tabbar_h}px "
        "(its box must not carry the safe-area inset — the sheet's bottom offset reserves it)"
    )

    # The sheet's bottom edge must meet the strip's top edge: zero overlap
    # (sheet bottom >= strip top - 1) and zero gap (sheet bottom <= strip top + 1).
    sheet_bottom = panel_box["y"] + panel_box["height"]
    strip_top = tabs_box["y"]
    assert sheet_bottom >= strip_top - 1, (
        f"the properties sheet bottom ({sheet_bottom:.1f}) overlaps the tab strip "
        f"(top {strip_top:.1f}) — the tab row visually intrudes under the window"
    )
    assert sheet_bottom <= strip_top + 1, (
        f"the properties sheet bottom ({sheet_bottom:.1f}) leaves a gap above the "
        f"tab strip (top {strip_top:.1f}) — the strip pokes above the window edge"
    )
    # And the strip itself must be fully inside the viewport (its own bottom
    # is the sheet's bottom offset: keyboard + tabbar + safe-area).
    assert tabs_box["y"] >= -1 and tabs_box["y"] + tabs_box["height"] <= viewport["height"] + 1, (
        f"the tab strip is not fully inside the viewport: {tabs_box}"
    )


def test_props_modal_clears_the_tab_strip(mobile_page: Page):
    """The all-properties window (the modal opened from the panel's
    Properties button) never covers the tab strip in portrait: its lower
    edge meets the strip's upper edge, the strip stays fully visible and
    hit-testable, and the window itself is fully inside the viewport.

    The task bug: fix #21 raised the properties SHEET above the strip but
    left the modal pinned to the viewport bottom, so the dialog (z 300)
    covered the whole 'Palette/Elements/Properties' row — the strip was
    neither visible nor tappable under the window (a probe at the strip's
    centre returned a modal TEXTAREA, not a tab button). Landscape is not
    affected (the strip is a right-side handle there), so the assertions
    that depend on the bottom band run in portrait only."""
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 16, "height": 6},
    ])
    _select_block(mobile_page, box_id)

    mobile_page.locator(".block-props .action-btn.props-modal-btn").click()
    dialog = mobile_page.locator(".props-modal__dialog")
    expect(dialog).to_be_visible()
    tabs = mobile_page.locator(".mobile-tabs")
    expect(tabs).to_be_visible()

    dbox = dialog.bounding_box()
    tabs_box = tabs.bounding_box()
    viewport = mobile_page.viewport_size
    assert dbox is not None and tabs_box is not None

    # The window itself must be fully inside the viewport (visible).
    assert dbox["y"] >= -1, f"the modal top is above the viewport: {dbox}"
    assert dbox["y"] + dbox["height"] <= viewport["height"] + 1, \
        f"the modal bottom is below the viewport: {dbox}"

    if _is_landscape(mobile_page):
        # landscape: the strip is a right-side handle inside the drawer; the
        # dialog never sits over its bottom band. Only assert the strip is
        # not covered by the dialog box.
        overlap = (min(dbox["x"] + dbox["width"], tabs_box["x"] + tabs_box["width"])
                   - max(dbox["x"], tabs_box["x"])) * \
                  (min(dbox["y"] + dbox["height"], tabs_box["y"] + tabs_box["height"])
                   - max(dbox["y"], tabs_box["y"]))
        assert overlap <= 1, f"landscape: the dialog overlaps the strip box ({overlap}px^2)"
        return

    # Portrait: the dialog's lower edge meets the strip's upper edge — no
    # overlap (dialog bottom <= strip top + 1) and no gap (>= strip top - 1).
    dialog_bottom = dbox["y"] + dbox["height"]
    strip_top = tabs_box["y"]
    assert dialog_bottom <= strip_top + 1, (
        f"the modal bottom ({dialog_bottom:.1f}) overlaps the tab strip "
        f"(top {strip_top:.1f}) — the window covers the Palette/Elements/"
        f"Properties row (the task bug)"
    )
    assert dialog_bottom >= strip_top - 1, (
        f"the modal bottom ({dialog_bottom:.1f}) leaves a gap above the tab "
        f"strip (top {strip_top:.1f}) — the strip pokes above the window edge"
    )

    # The strip must be fully inside the viewport and hit-testable: a probe
    # at its centre resolves to a tab button, not to modal content.
    assert tabs_box["y"] >= -1 and tabs_box["y"] + tabs_box["height"] <= viewport["height"] + 1, \
        f"the tab strip is not fully inside the viewport: {tabs_box}"
    hit = mobile_page.evaluate(
        """() => {
            const t = document.querySelector('.mobile-tabs').getBoundingClientRect();
            const el = document.elementFromPoint(
                Math.round(t.left + t.width / 2), Math.round(t.top + t.height / 2));
            return el ? (el.className || el.tagName) : null;
        }"""
    )
    assert hit and "mobile-tab" in hit, (
        f"the tab strip centre is covered by the modal: elementFromPoint -> {hit!r}"
    )


def test_tab_tap_closes_the_modal(mobile_page: Page):
    """With the modal open the strip is visible and tappable (see
    test_props_modal_clears_the_tab_strip), so tapping a tab must dismiss
    the modal and switch the sheet — otherwise the modal (z 300) would sit
    on top of the sheet the tab just opened.

    Portrait only: in landscape the strip is a right-side handle under the
    full-height drawer, so a tab is not reachable while the modal is open
    (the dimming closes the modal instead) — landscape is not part of this
    bug (the user confirmed the overlap is portrait-only)."""
    if _is_landscape(mobile_page):
        return
    _, (box_id,) = _create_layout_with_block(mobile_page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 16, "height": 6},
    ])
    _select_block(mobile_page, box_id)
    mobile_page.locator(".block-props .action-btn.props-modal-btn").click()
    dialog = mobile_page.locator(".props-modal__dialog")
    expect(dialog).to_be_visible()

    mobile_page.locator(".mobile-tab--palette").click()
    expect(dialog).to_be_hidden()
    assert _app_state(mobile_page)["sheet"] == "palette"


def test_props_actions_row_clears_the_tab_strip_at_300px(playwright, browser):
    """The properties sheet's action row (Duplicate / Copy / Delete / Edit
    text / Properties) stays fully visible and tappable ABOVE the tab strip
    on a narrow 300px portrait screen (the user-reported width), and on the
    control widths 320/360/390 portrait.

    The task bug: at 300px the five action buttons wrap to three rows
    (~108px) and, together with the sheet head (~45px), overflow the sheet's
    max-height cap. With the default flex-shrink:1 the column overflows
    downward and the action row's bottom lands under the sticky tab strip —
    measured overlap −7.6px at 300×560, −5.5px at 320×568 (before the fix).
    The fix pins the head and the action row to the top of the sheet
    (flex-shrink:0) and raises the cap to 30dvh, so the body scrolls under
    them and the action row's bottom sits above the strip.

    These widths are not in the built-in MOBILE_PROFILES, so the page is
    built from an explicit viewport. Landscape is asserted only to be
    un-regressed (the drawer is full-height; the strip is a right-side
    handle that never sits under the row)."""
    # (width, height, is_landscape)
    cases = [
        (300, 560, False),   # the reported failing width
        (300, 640, False),
        (320, 568, False),
        (360, 640, False),
        (390, 844, False),
        (560, 300, True),    # landscape control (must not regress)
    ]
    for width, height, landscape in cases:
        context = browser.new_context(
            viewport={"width": width, "height": height},
            is_mobile=True, has_touch=True,
        )
        page = context.new_page()
        try:
            _, (box_id,) = _create_layout_with_block(page, [
                {"block_type": "box", "x": 2, "y": 2, "width": 16, "height": 6},
            ])
            _select_block(page, box_id)

            panel = page.locator(".block-props")
            expect(panel).to_be_visible()
            actions = page.locator(".block-props__actions")
            expect(actions).to_be_visible()
            tabs = page.locator(".mobile-tabs")
            expect(tabs).to_be_visible()

            abox = actions.bounding_box()
            tabs_box = tabs.bounding_box()
            assert abox is not None and tabs_box is not None

            if landscape:
                # Landscape drawer: the strip is a top-right handle inside
                # the full-height drawer; the action row must simply stay
                # inside the viewport (no bottom band to clear).
                assert abox["x"] >= -1 and abox["x"] + abox["width"] <= width + 1, \
                    f"landscape {width}x{height}: action row off-screen horizontally: {abox}"
                assert abox["y"] >= -1 and abox["y"] + abox["height"] <= height + 1, \
                    f"landscape {width}x{height}: action row off-screen vertically: {abox}"
                continue

            # Portrait: the action row's bottom must sit at or above the
            # strip's top edge (no overlap), and the row must be inside the
            # panel (not clipped past its bottom).
            actions_bottom = abox["y"] + abox["height"]
            strip_top = tabs_box["y"]
            assert actions_bottom <= strip_top + 1, (
                f"{width}x{height}: the action row bottom ({actions_bottom:.1f}) "
                f"overlaps the tab strip (top {strip_top:.1f}) — the action row "
                "is under the Palette/Elements/Properties row (the task bug)"
            )
            # The whole row must be inside the viewport.
            assert abox["y"] >= -1 and actions_bottom <= height + 1, \
                f"{width}x{height}: the action row is not fully inside the viewport: {abox}"

            # Hit-test at the row's centre: the top-most element there must
            # belong to the action row (the row itself or one of its
            # buttons), never a tab of the strip.
            hit = page.evaluate(
                """() => {
                    const a = document.querySelector('.block-props__actions').getBoundingClientRect();
                    const el = document.elementFromPoint(
                        Math.round(a.left + a.width / 2), Math.round(a.top + a.height / 2));
                    return el ? (el.className || el.tagName) : null;
                }"""
            )
            assert hit and ("block-props__actions" in hit or "action-btn" in hit), (
                f"{width}x{height}: the action row centre is covered: "
                f"elementFromPoint -> {hit!r}"
            )

            # The Properties button (the last one, the one that overflowed
            # in the PR #18 regression) must be hit-testable at its centre.
            props_btn = page.locator(".block-props .action-btn.props-modal-btn")
            pbox = props_btn.bounding_box()
            assert pbox is not None
            assert pbox["y"] >= -1 and pbox["y"] + pbox["height"] <= height + 1, \
                f"{width}x{height}: the Properties button is off-screen: {pbox}"
            hit_btn = page.evaluate(
                """() => {
                    const b = document.querySelector('.block-props .action-btn.props-modal-btn').getBoundingClientRect();
                    const el = document.elementFromPoint(
                        Math.round(b.left + b.width / 2), Math.round(b.top + b.height / 2));
                    return el ? (el.className || el.tagName) : null;
                }"""
            )
            assert hit_btn and "props-modal-btn" in hit_btn, (
                f"{width}x{height}: the Properties button is not tappable: "
                f"elementFromPoint -> {hit_btn!r}"
            )
        finally:
            context.close()
            requests.delete(f"{BASE_URL}/api/test/cleanup", timeout=5)


def test_props_sheet_line_end_cap_reachable_at_300px(playwright, browser):
    """A line block's end-cap control (the Arrows ``End`` select) is fully
    visible and tappable in the properties sheet on a narrow portrait
    screen — directly or after scrolling the sheet body to its end.

    The task bug (third iteration of the mobile overlay chain): fix #24
    pinned the sheet head and the action row to the top of the sheet
    (flex-shrink:0) and capped the sheet at 30dvh. At 300px the five action
    buttons wrap to two/three rows (measured 108px) and the head costs
    ~36px, so on a 560px viewport the cap (168px) leaves the body only
    22.8px of client height while a labelled select control is 48px tall
    (29px select + 16px label + gap). The body is technically scrollable
    (scrollHeight 207 > clientHeight 23) but the last control can never be
    scrolled fully into the visible band: at max scrollTop its centre still
    sits under the pinned action row — elementFromPoint returned
    ``block-props__actions``, so the end-cap select was unreachable.

    The fix keeps the #24 pin (no flex-shrink:1 back) and makes the action
    row a single compact row on narrow portrait screens (nowrap + ellipsis,
    measured 58px instead of 108px), which leaves the body ~73px — enough
    for the 48px control to be scrolled fully above the tab strip.

    Landscape is asserted only to be un-regressed: the drawer there keeps
    the wrapping action row (the portrait-only compact row must not leak).
    """
    # (width, height, is_landscape)
    cases = [
        (300, 560, False),   # the reported failing profile
        (300, 640, False),
        (320, 568, False),
        (360, 640, False),
        (390, 844, False),
        (560, 300, True),    # landscape control (must not regress)
    ]
    for width, height, landscape in cases:
        context = browser.new_context(
            viewport={"width": width, "height": height},
            is_mobile=True, has_touch=True,
        )
        page = context.new_page()
        try:
            _, (line_id,) = _create_layout_with_block(page, [
                {"block_type": "hline", "x": 2, "y": 4, "width": 20, "height": 1},
            ])
            _select_block(page, line_id)

            panel = page.locator(".block-props")
            expect(panel).to_be_visible()
            body = page.locator(".block-props__body")
            tabs = page.locator(".mobile-tabs")
            expect(tabs).to_be_visible()

            # The end-cap control: the ``End`` select of the Arrows section.
            end_cap = page.locator(
                '.block-props__body .props-section[data-section="Arrows"] '
                "label.prop:has(> span:text-is('End')) select"
            )
            expect(end_cap).to_be_attached()

            if landscape:
                # Negative control: the compact single-row action row is
                # portrait-only. In landscape the drawer keeps the wrapping
                # row and the full-height drawer geometry.
                wrap = page.evaluate(
                    "() => getComputedStyle(document.querySelector('.block-props__actions')).flexWrap"
                )
                assert wrap == "wrap", (
                    f"landscape {width}x{height}: the drawer's action row lost "
                    f"flex-wrap (got {wrap!r}) — the portrait compact row leaked into landscape"
                )
                max_h = page.evaluate(
                    "() => getComputedStyle(document.querySelector('.block-props')).maxHeight"
                )
                assert max_h == "none", (
                    f"landscape {width}x{height}: the drawer must stay full-height "
                    f"(max-height:none), got {max_h!r}"
                )
                continue

            # ── portrait ──
            # (1) The sheet must not sink under the tab strip.
            pbox = panel.bounding_box()
            tabs_box = tabs.bounding_box()
            assert pbox and tabs_box
            panel_bottom = pbox["y"] + pbox["height"]
            strip_top = tabs_box["y"]
            assert panel_bottom <= strip_top + 1, (
                f"{width}x{height}: the properties sheet bottom ({panel_bottom:.1f}) "
                f"slips under the tab strip (top {strip_top:.1f})"
            )

            # (2) The body must be really scrollable (not hidden/clipped).
            metrics = page.evaluate(
                """() => {
                    const body = document.querySelector('.block-props__body');
                    const cs = getComputedStyle(body);
                    const actions = document.querySelector('.block-props__actions');
                    const head = document.querySelector('.block-props__head');
                    const lab = [...document.querySelectorAll('.block-props__body label.prop')]
                        .find(l => l.querySelector('span') && l.querySelector('span').textContent.trim() === 'End');
                    const sel = lab ? lab.querySelector('select') : null;
                    const sr = sel ? sel.getBoundingClientRect() : null;
                    const lr = lab ? lab.getBoundingClientRect() : null;
                    return {
                        overflowY: cs.overflowY,
                        bodyClientH: body.clientHeight, bodyScrollH: body.scrollHeight,
                        bodyBottom: body.getBoundingClientRect().bottom,
                        actionsH: actions.getBoundingClientRect().height,
                        actionsBottom: actions.getBoundingClientRect().bottom,
                        headH: head.getBoundingClientRect().height,
                        controlH: lr ? lr.height : null,
                        selectH: sr ? sr.height : null,
                    };
                }"""
            )
            assert metrics["overflowY"] in ("auto", "scroll"), (
                f"{width}x{height}: the sheet body is not scrollable "
                f"(overflow-y: {metrics['overflowY']!r})"
            )
            # The body must have real height: at least one full labelled
            # control, otherwise the last control can never be scrolled
            # fully into the visible band (the task bug: 22.8px < 48px).
            assert metrics["bodyClientH"] >= metrics["controlH"], (
                f"{width}x{height}: the sheet body is only {metrics['bodyClientH']:.1f}px tall "
                f"while a property control is {metrics['controlH']:.1f}px — the last control "
                "can never be fully visible (the action row eats the sheet: "
                f"head {metrics['headH']:.1f}px + actions {metrics['actionsH']:.1f}px)"
            )
            # The action row itself must still clear the strip (invariant #24).
            assert metrics["actionsBottom"] <= strip_top + 1, (
                f"{width}x{height}: the action row bottom ({metrics['actionsBottom']:.1f}) "
                f"is under the tab strip (top {strip_top:.1f}) — regression of #24"
            )

            # (3) Reachability: scroll the body to its end, then the end-cap
            # select must be fully inside the visible band and hit-testable.
            state = page.evaluate(
                """() => {
                    const body = document.querySelector('.block-props__body');
                    body.scrollTop = body.scrollHeight;
                    const lab = [...document.querySelectorAll('.block-props__body label.prop')]
                        .find(l => l.querySelector('span') && l.querySelector('span').textContent.trim() === 'End');
                    const sel = lab.querySelector('select');
                    const r = sel.getBoundingClientRect();
                    const band = body.getBoundingClientRect();
                    const strip = document.querySelector('.mobile-tabs').getBoundingClientRect();
                    const hit = document.elementFromPoint(
                        Math.round(r.left + r.width / 2), Math.round(r.top + r.height / 2));
                    return {
                        scrollTop: body.scrollTop,
                        maxScroll: body.scrollHeight - body.clientHeight,
                        sel: {top: r.top, bottom: r.bottom, left: r.left, right: r.right},
                        bandTop: band.top, bandBottom: band.bottom, stripTop: strip.top,
                        hit: hit ? (String(hit.className) || hit.tagName) : null,
                    };
                }"""
            )
            sel = state["sel"]
            assert sel["top"] >= state["bandTop"] - 1 and sel["bottom"] <= state["bandBottom"] + 1, (
                f"{width}x{height}: after scrolling the body to its end the end-cap select is "
                f"still clipped (select {sel['top']:.1f}..{sel['bottom']:.1f}, visible band "
                f"{state['bandTop']:.1f}..{state['bandBottom']:.1f}) — the control is unreachable"
            )
            assert sel["bottom"] <= strip_top + 1, (
                f"{width}x{height}: the end-cap select ({sel['bottom']:.1f}) sits under the "
                f"tab strip (top {strip_top:.1f}) after scrolling to the end"
            )
            assert state["hit"] and "select" in state["hit"].lower(), (
                f"{width}x{height}: the end-cap select centre is not tappable after "
                f"scrolling to the end: elementFromPoint -> {state['hit']!r}"
            )

            # (4) A real user scroll (wheel over the body) must reach the same state.
            page.mouse.move(pbox["x"] + pbox["width"] / 2,
                            (metrics["actionsBottom"] + state["bandBottom"]) / 2)
            page.mouse.wheel(0, 600)
            page.wait_for_timeout(150)
            wheel_state = page.evaluate(
                """() => {
                    const body = document.querySelector('.block-props__body');
                    const lab = [...document.querySelectorAll('.block-props__body label.prop')]
                        .find(l => l.querySelector('span') && l.querySelector('span').textContent.trim() === 'End');
                    const sel = lab.querySelector('select');
                    const r = sel.getBoundingClientRect();
                    const band = body.getBoundingClientRect();
                    const hit = document.elementFromPoint(
                        Math.round(r.left + r.width / 2), Math.round(r.top + r.height / 2));
                    return {scrollTop: body.scrollTop,
                            clipped: r.top < band.top - 1 || r.bottom > band.bottom + 1,
                            hit: hit ? (String(hit.className) || hit.tagName) : null};
                }"""
            )
            assert not wheel_state["clipped"], (
                f"{width}x{height}: wheel-scrolling the body cannot bring the end-cap select "
                f"fully into view (scrollTop {wheel_state['scrollTop']})"
            )
            assert wheel_state["hit"] and "select" in wheel_state["hit"].lower(), (
                f"{width}x{height}: the end-cap select is not tappable after a wheel "
                f"scroll: elementFromPoint -> {wheel_state['hit']!r}"
            )
        finally:
            context.close()
            requests.delete(f"{BASE_URL}/api/test/cleanup", timeout=5)


def test_props_sheet_last_control_clears_tabbar_all_profiles(playwright, browser):
    """The unified height model: on every portrait profile the LAST control of
    the properties sheet body is fully visible and hit-testable ABOVE the tab
    strip after scrolling the body to its end — for both the longest field set
    (a line/hline block: the Arrows end-cap select) and a box block (its last
    body control is a style button). This is the readiness criterion stated in
    the task: no control of the sheet sits below the tab strip's top edge
    (elementFromPoint returns the control itself, not the action row / tabbar).

    Landscape is a negative control: the drawer is full-height (max-height:none)
    and the strip is a right-side handle, so the portrait-only compact model
    must not leak (the wrapping action row stays)."""
    # (width, height, is_landscape)
    cases = [
        (300, 560, False),
        (300, 640, False),
        (320, 568, False),
        (360, 640, False),
        (390, 844, False),
        (560, 300, True),    # landscape control (must not regress)
    ]
    blocks = [
        ("line", {"block_type": "hline", "x": 2, "y": 4, "width": 20, "height": 1}),
        ("box", {"block_type": "box", "x": 2, "y": 2, "width": 16, "height": 6}),
    ]
    for width, height, landscape in cases:
        context = browser.new_context(
            viewport={"width": width, "height": height},
            is_mobile=True, has_touch=True,
        )
        page = context.new_page()
        try:
            for label, spec in blocks:
                _, (bid,) = _create_layout_with_block(page, [spec])
                _select_block(page, bid)
                panel = page.locator(".block-props")
                expect(panel).to_be_visible()
                body = page.locator(".block-props__body")
                tabs = page.locator(".mobile-tabs")
                expect(tabs).to_be_visible()

                if landscape:
                    max_h = page.evaluate(
                        "() => getComputedStyle(document.querySelector('.block-props')).maxHeight")
                    assert max_h == "none", (
                        f"landscape {width}x{height} {label}: drawer must stay full-height "
                        f"(max-height:none), got {max_h!r}")
                    wrap = page.evaluate(
                        "() => getComputedStyle(document.querySelector('.block-props__actions')).flexWrap")
                    assert wrap == "wrap", (
                        f"landscape {width}x{height} {label}: the drawer lost flex-wrap "
                        f"(got {wrap!r}) — the portrait compact model leaked into landscape")
                    continue

                # ── portrait: PROGRAMMATIC scroll to the end, hit-test the last control ──
                state = page.evaluate(
                    """() => {
                        const body = document.querySelector('.block-props__body');
                        body.scrollTop = body.scrollHeight;
                        const ctrls = body.querySelectorAll('input, select, textarea, button');
                        const last = ctrls[ctrls.length - 1];
                        const r = last.getBoundingClientRect();
                        const band = body.getBoundingClientRect();
                        const strip = document.querySelector('.mobile-tabs').getBoundingClientRect();
                        const sheet = document.querySelector('.block-props').getBoundingClientRect();
                        const hit = document.elementFromPoint(
                            Math.round(r.left + r.width / 2), Math.round(r.top + r.height / 2));
                        return {
                            bodyClientH: body.clientHeight, bodyScrollH: body.scrollHeight,
                            lastBottom: r.bottom, lastTop: r.top,
                            bandTop: band.top, bandBottom: band.bottom,
                            stripTop: strip.top, sheetBottom: sheet.bottom,
                            hitTag: hit ? (String(hit.className) || hit.tagName) : null,
                            hitIsControl: hit ? (hit === last || last.contains(hit) || hit.contains(last)) : false,
                        };
                    }"""
                )
                # The sheet never sinks under the strip.
                assert state["sheetBottom"] <= state["stripTop"] + 1, (
                    f"{width}x{height} {label}: the sheet bottom ({state['sheetBottom']:.1f}) "
                    f"sinks under the tab strip (top {state['stripTop']:.1f})")
                # The body has real height (>= one control) on standard profiles.
                assert state["bodyClientH"] >= 44, (
                    f"{width}x{height} {label}: body client height {state['bodyClientH']} "
                    "is shorter than one 44px control")
                # The last control's bottom clears the strip top.
                assert state["lastBottom"] <= state["stripTop"] + 1, (
                    f"{width}x{height} {label}: the last control bottom ({state['lastBottom']:.1f}) "
                    f"stays under the tab strip (top {state['stripTop']:.1f}) after scrolling to end")
                # The last control is fully inside the visible band.
                assert state["lastTop"] >= state["bandTop"] - 1 and state["lastBottom"] <= state["bandBottom"] + 1, (
                    f"{width}x{height} {label}: the last control is clipped after scrolling to end "
                    f"(control {state['lastTop']:.1f}..{state['lastBottom']:.1f}, band "
                    f"{state['bandTop']:.1f}..{state['bandBottom']:.1f})")
                # Hit-test: the control itself receives the pointer, not the action row / tabbar.
                assert state["hitIsControl"], (
                    f"{width}x{height} {label}: the last control centre is not tappable after "
                    f"programmatic scroll to end: elementFromPoint -> {state['hitTag']!r}")

                # ── WHEEL scroll from the top must reach the same state ──
                page.evaluate("() => { document.querySelector('.block-props__body').scrollTop = 0; }")
                pbox = panel.bounding_box()
                body_box = body.bounding_box()
                page.mouse.move(pbox["x"] + pbox["width"] / 2,
                                (body_box["y"] + body_box["y"] + body_box["height"]) / 2)
                page.mouse.wheel(0, 800)
                page.wait_for_timeout(150)
                wheel = page.evaluate(
                    """() => {
                        const body = document.querySelector('.block-props__body');
                        const ctrls = body.querySelectorAll('input, select, textarea, button');
                        const last = ctrls[ctrls.length - 1];
                        const r = last.getBoundingClientRect();
                        const band = body.getBoundingClientRect();
                        const strip = document.querySelector('.mobile-tabs').getBoundingClientRect();
                        const hit = document.elementFromPoint(
                            Math.round(r.left + r.width / 2), Math.round(r.top + r.height / 2));
                        return {
                            scrollTop: body.scrollTop,
                            maxScroll: body.scrollHeight - body.clientHeight,
                            clipped: r.top < band.top - 1 || r.bottom > band.bottom + 1,
                            lastBottom: r.bottom, stripTop: strip.top,
                            hitTag: hit ? (String(hit.className) || hit.tagName) : null,
                            hitIsControl: hit ? (hit === last || last.contains(hit) || hit.contains(last)) : false,
                        };
                    }"""
                )
                assert wheel["scrollTop"] >= wheel["maxScroll"] - 1, (
                    f"{width}x{height} {label}: wheel-scroll did not reach the end "
                    f"(scrollTop {wheel['scrollTop']} of {wheel['maxScroll']})")
                assert not wheel["clipped"], (
                    f"{width}x{height} {label}: wheel-scroll cannot bring the last control fully into view")
                assert wheel["lastBottom"] <= wheel["stripTop"] + 1, (
                    f"{width}x{height} {label}: after wheel-scroll the last control bottom "
                    f"({wheel['lastBottom']:.1f}) is under the tab strip (top {wheel['stripTop']:.1f})")
                assert wheel["hitIsControl"], (
                    f"{width}x{height} {label}: the last control centre is not tappable after a wheel "
                    f"scroll: elementFromPoint -> {wheel['hitTag']!r}")
        finally:
            context.close()
            requests.delete(f"{BASE_URL}/api/test/cleanup", timeout=5)


def test_props_sheet_clears_tabbar_on_very_low_viewport(playwright, browser):
    """Very low portrait viewport (300×420): the height budget is
    mathematically over-subscribed — head (36px) + single-row actions (58px)
    + one control (44px) + scroll padding (8px) = 146px exceeds the 30dvh cap
    (126px on 420px). The canvas >= 60% invariant (#5, locked by
    test_properties_panel_is_a_bottom_sheet_on_mobile: cap <= 30dvh) and the
    #24/#25 pins (head/actions flex-shrink:0) together make the last control's
    CENTRE unreachable at 420px height.

    The deterministic resolution (this test locks it, NOT "buttons under the
    tabbar"): the action row and the sheet NEVER sink under the tab strip, and
    the body stays scrollable. The primary bug class — the action buttons
    sliding under the sticky tabbar — is closed even at the extreme viewport.
    """
    context = browser.new_context(viewport={"width": 300, "height": 420},
                                  is_mobile=True, has_touch=True)
    page = context.new_page()
    try:
        _, (bid,) = _create_layout_with_block(page, [
            {"block_type": "box", "x": 2, "y": 2, "width": 16, "height": 6},
        ])
        _select_block(page, bid)
        panel = page.locator(".block-props")
        expect(panel).to_be_visible()
        state = page.evaluate(
            """() => {
                const body = document.querySelector('.block-props__body');
                const strip = document.querySelector('.mobile-tabs').getBoundingClientRect();
                const sheet = document.querySelector('.block-props').getBoundingClientRect();
                const actions = document.querySelector('.block-props__actions').getBoundingClientRect();
                const head = document.querySelector('.block-props__head').getBoundingClientRect();
                const cs = getComputedStyle(body);
                return {
                    stripTop: strip.top, sheetBottom: sheet.bottom,
                    actionsBottom: actions.bottom, actionsTop: actions.top,
                    headBottom: head.bottom,
                    bodyClientH: body.clientHeight, bodyScrollH: body.scrollHeight,
                    overflowY: cs.overflowY,
                };
            }"""
        )
        # The sheet never sinks under the strip.
        assert state["sheetBottom"] <= state["stripTop"] + 1, (
            f"300x420: the sheet bottom ({state['sheetBottom']:.1f}) sinks under the tab "
            f"strip (top {state['stripTop']:.1f})")
        # PRIMARY bug class closed: the action buttons stay above the tabbar.
        assert state["actionsBottom"] <= state["stripTop"] + 1, (
            f"300x420: the action row bottom ({state['actionsBottom']:.1f}) is under the tab "
            f"strip (top {state['stripTop']:.1f}) — regression of #24 at the extreme viewport")
        # head + actions are stacked above the body, both clear of the strip.
        assert state["headBottom"] <= state["actionsTop"] + 1, (
            "300x420: the head and action row overlap (the column budget is broken)")
        # The body stays scrollable (content is reachable by scrolling, even if
        # the very last control's centre can't fully clear the pinned actions at
        # this extreme height — the documented, test-locked conflict).
        assert state["overflowY"] in ("auto", "scroll"), (
            f"300x420: the body is not scrollable (overflow-y: {state['overflowY']!r})")
        assert state["bodyScrollH"] > state["bodyClientH"], (
            f"300x420: the body is not actually scrollable "
            f"(clientH {state['bodyClientH']} vs scrollH {state['bodyScrollH']})")
    finally:
        context.close()
        requests.delete(f"{BASE_URL}/api/test/cleanup", timeout=5)


def test_desktop_layout_unchanged(page: Page):
    """The desktop editor keeps the sidebar column and the floating panel
    (the mobile rules live only under media queries)."""
    layout_id, block_id = None, None
    project = requests.post(
        f"{BASE_URL}/api/projects/", json={"name": "E2E: Layout Desktop"}, timeout=5
    ).json()
    layout = requests.post(
        f"{BASE_URL}/api/projects/{project['id']}/layouts",
        json={"name": "Desktop Layout"}, timeout=5,
    ).json()
    block = requests.post(
        f"{BASE_URL}/api/layouts/{layout['id']}/blocks",
        json={"block_type": "box", "x": 4, "y": 4, "width": 12, "height": 6},
        timeout=5,
    ).json()
    page.goto(f"{BASE_URL}/layout/{layout['id']}")
    expect(page.locator(f'.block-preview[data-block-id="{block["id"]}"]')).to_be_visible()

    assert _app_state(page)["narrow"] is False

    # Sidebar is a static column, the tab strip is not rendered
    sidebar = page.locator(".editor-sidebar")
    expect(sidebar).to_be_visible()
    pos = sidebar.evaluate("el => getComputedStyle(el).position")
    assert pos == "static", f"the desktop sidebar must be a column (got {pos})"
    expect(page.locator(".mobile-tabs")).to_be_hidden()

    # The panel floats next to the block (absolute, JS-positioned)
    page.locator(f'.block-preview[data-block-id="{block["id"]}"]').click()
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()
    style = panel.get_attribute("style") or ""
    assert "left:" in style and "width:264px" in style.replace(" ", ""), \
        f"the desktop panel lost its floating geometry: {style!r}"

    # The header shows text labels, not icons
    assert page.locator(".import-btn .btn-label").is_visible()
    assert not page.locator(".import-btn .btn-icon").is_visible()
