/**
 * Tests for the mobile layout helpers in editor.js (Этап 2, issue #5).
 *
 * The DOM-free part of the bottom-sheet logic: the sheet state machine
 * (sheetClasses), the props-sheet fallback, the tab toggle, the canvas-tap
 * collapse, the narrow-screen geometry handoff (propsPanelStyle /
 * modalDialogStyle) and the swipe-down gesture. The CSS itself is locked
 * by tests/test_css_baseline.py; the browser behaviour by
 * tests/e2e/test_mobile_layout.py.
 *
 * Run with: node --test tests/js/
 */

const { test } = require("node:test");
const assert = require("node:assert");
require("../../boxframe/static/js/core/renderer.js");
require("../../boxframe/static/js/core/properties.js");
const { editorApp } = require("../../boxframe/static/js/editor.js");

function block(id, block_type, x, y, width, height, parent_id) {
    return {
        id, block_type, x, y, width, height,
        parent_id: parent_id || null, order: 0,
    };
}

function appWith(blocks) {
    const app = editorApp();
    app.blocks = blocks;
    // The DOM-touching preview marker is a no-op in node (the selection
    // bookkeeping itself is what these tests exercise).
    app._markSelectedPreviews = () => {};
    return app;
}

// ── sheet state machine ──────────────────────────────────────────────

test("sheetClasses: exactly one sheet class, default open palette", () => {
    const app = appWith([]);
    assert.equal(app.mobileSheet, "palette", "the palette sheet is open by default");
    assert.deepEqual(app.sheetClasses, { "sheet-palette": true });
});

test("sheetClasses: the props sheet falls back to the palette without a selection", () => {
    const app = appWith([block("b1", "box", 0, 0, 4, 4)]);
    app.mobileSheet = "props";
    // No selection → the props sheet cannot render; the sidebar sheet
    // stays visible so the canvas is never left without a handle.
    assert.deepEqual(app.sheetClasses, { "sheet-palette": true });

    app.selectedIds = ["b1"];
    assert.deepEqual(app.sheetClasses, { "sheet-props": true });
});

test("sheetClasses: null collapses the sheet (tab strip only)", () => {
    const app = appWith([]);
    app.mobileSheet = null;
    assert.deepEqual(app.sheetClasses, { "sheet-none": true });
});

test("setMobileSheet: pressing the open tab collapses it, another tab switches", () => {
    const app = appWith([]);
    app.setMobileSheet("palette");           // already open → collapse
    assert.equal(app.mobileSheet, null);
    app.setMobileSheet("elements");
    assert.equal(app.mobileSheet, "elements");
    app.setMobileSheet("elements");
    assert.equal(app.mobileSheet, null);
});

test("clearSelection: the props sheet collapses with the selection", () => {
    const app = appWith([block("b1", "box", 0, 0, 4, 4)]);
    app.selectedIds = ["b1"];
    app.mobileSheet = "props";
    app.clearSelection();
    assert.equal(app.mobileSheet, null, "the props sheet must close with the selection");
    assert.deepEqual(app.sheetClasses, { "sheet-none": true });
});

test("clearSelection: the sidebar sheet is left alone", () => {
    const app = appWith([block("b1", "box", 0, 0, 4, 4)]);
    app.selectedIds = ["b1"];
    app.mobileSheet = "elements";
    app.clearSelection();
    assert.equal(app.mobileSheet, "elements");
});

test("_closeCanvasSheets: a canvas tap dismisses palette/elements only", () => {
    const app = appWith([block("b1", "box", 0, 0, 4, 4)]);
    app.selectedIds = ["b1"];

    app.mobileSheet = "palette";
    app._closeCanvasSheets();
    assert.equal(app.mobileSheet, null);

    app.mobileSheet = "elements";
    app._closeCanvasSheets();
    assert.equal(app.mobileSheet, null);

    // The props sheet is owned by the selection, not by canvas taps.
    app.mobileSheet = "props";
    app._closeCanvasSheets();
    assert.equal(app.mobileSheet, "props");
});

// ── narrow-screen detection ──────────────────────────────────────────

test("_isNarrow: false without matchMedia (node/DOM-free)", () => {
    const app = appWith([]);
    assert.equal(app._isNarrow(), false);
});

test("_isNarrow: mirrors the CSS media conditions", () => {
    const app = appWith([]);
    const cases = [
        // [matches(sm), matches(landscape≤1023), expected]
        [true, false, true],    // portrait phone
        [false, true, true],    // landscape phone (wider than sm)
        [false, false, false],  // desktop / portrait tablet
    ];
    for (const [sm, land, expected] of cases) {
        global.window = {
            matchMedia: (q) => ({
                matches: q.includes("orientation") ? land : sm,
            }),
        };
        assert.equal(app._isNarrow(), expected,
            `sm=${sm} landscape=${land} → ${expected}`);
    }
    delete global.window;
});

test("_autoOpenPropsSheet: opens only on a narrow screen", () => {
    const app = appWith([block("b1", "box", 0, 0, 4, 4)]);
    app.mobileSheet = "palette";
    app._autoOpenPropsSheet();               // no window → not narrow
    assert.equal(app.mobileSheet, "palette");

    global.window = { matchMedia: () => ({ matches: true }) };
    app._autoOpenPropsSheet();
    assert.equal(app.mobileSheet, "props");
    delete global.window;
});

// ── geometry handoff (CSS owns the sheets on a phone) ────────────────

test("propsPanelStyle: no geometry on a narrow screen (CSS owns the sheet)", () => {
    const app = appWith([block("b1", "box", 0, 0, 4, 4)]);
    app.selectedIds = ["b1"];
    app.charWidth = 8;
    app.charHeight = 14;

    // Desktop: the floating geometry is emitted (264px panel). The DOM
    // lookups (container / panel element) resolve to null — the getter
    // falls back to Infinity/360 and still emits the geometry.
    global.document = { querySelector: () => null };
    const wide = app.propsPanelStyle;
    assert.match(wide, /left:/);
    assert.match(wide, /width:264px/);

    // Phone: the bottom sheet is positioned by CSS only.
    global.window = { matchMedia: () => ({ matches: true }) };
    assert.equal(app.propsPanelStyle, "");
    delete global.window;
    delete global.document;
});

test("modalDialogStyle: the swipe follows the finger; the drag position is ignored on a phone", () => {
    const app = appWith([block("b1", "box", 0, 0, 4, 4)]);

    // A desktop drag position is kept on desktop…
    app.modalPos = { x: 40, y: 60 };
    assert.deepEqual(app.modalDialogStyle, {
        position: "absolute", left: "40px", top: "60px",
    });

    // …but ignored on a phone (the full-width sheet is CSS-positioned).
    global.window = { matchMedia: () => ({ matches: true }) };
    assert.deepEqual(app.modalDialogStyle, {});

    // A swipe-down overrides everything while active.
    app.modalSwipe = { startY: 100 };
    app.modalSwipeDy = 37;
    assert.deepEqual(app.modalDialogStyle, { transform: "translateY(37px)" });
    delete global.window;
});

// ── swipe-down-to-close on the modal header ──────────────────────────

test("startModalDrag: on a phone the header press starts a swipe, not a drag", () => {
    const app = appWith([block("b1", "box", 0, 0, 4, 4)]);
    global.document = { querySelector: () => ({ getBoundingClientRect: () => ({ left: 10, top: 20 }) }) };
    let prevented = 0;
    const event = {
        pointerType: "touch", button: 0, clientX: 100, clientY: 120,
        target: { closest: () => null },
        currentTarget: null,
        preventDefault: () => { prevented++; },
    };

    // Desktop (no window): the drag path.
    app.startModalDrag(event);
    assert.ok(app.modalDrag, "the desktop press starts a drag");
    assert.equal(app.modalSwipe, null);

    // Phone: the same press starts a swipe-down instead.
    app.modalDrag = null;
    global.window = { matchMedia: () => ({ matches: true }) };
    app.startModalDrag(event);
    assert.equal(app.modalDrag, null, "no drag on a phone");
    assert.deepEqual(app.modalSwipe, { startY: 120 });
    assert.equal(app.modalSwipeDy, 0);
    assert.ok(prevented >= 1, "the gesture press must preventDefault");

    // The move tracks the finger, downward only.
    app._moveModalSwipe({ clientY: 160 });
    assert.equal(app.modalSwipeDy, 40);
    app._moveModalSwipe({ clientY: 90 });
    assert.equal(app.modalSwipeDy, 0, "an upward drag does nothing");
    delete global.window;
    delete global.document;
});

test("_onGlobalPointerUp: a swipe past the threshold closes the modal, a short one does not", () => {
    const app = appWith([block("b1", "box", 0, 0, 4, 4)]);
    app.showPropsModal = true;
    let closed = 0;
    app.closePropsModal = () => { closed++; };

    // A short press-release (no travel) keeps the modal open.
    app.modalSwipe = { startY: 100 };
    app.modalSwipeDy = 10;
    app._onGlobalPointerUp({ type: "pointerup" });
    assert.equal(closed, 0);
    assert.equal(app.modalSwipe, null, "the gesture state must reset");

    // A swipe down past the threshold closes it.
    app.modalSwipe = { startY: 100 };
    app.modalSwipeDy = 80;
    app._onGlobalPointerUp({ type: "pointerup" });
    assert.equal(closed, 1);

    // A cancelled gesture never closes.
    app.modalSwipe = { startY: 100 };
    app.modalSwipeDy = 120;
    app._onGlobalPointerUp({ type: "pointercancel" });
    assert.equal(closed, 1, "pointercancel must not close the modal");
    assert.equal(app.modalSwipe, null);
});
