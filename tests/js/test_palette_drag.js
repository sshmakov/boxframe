/**
 * Tests for the mouse palette drag-and-drop path (regression after MR #9 —
 * the global canvas listeners moved from mouse* to Pointer Events).
 *
 * A mouse drag started on a `draggable` palette button is HTML5
 * drag-and-drop: per the Pointer Events spec the browser fires
 * `pointercancel` immediately after `dragstart` (the pointer gesture is
 * converted into a DnD operation). The global pointerup handler must NOT
 * treat that cancel as a release: doing so created the block at the cancel
 * point (the palette, clamped to (0,0)) and cleared dragMode, so the real
 * canvas `drop` bailed out early and the drop coordinates were lost.
 *
 * Run with: node --test tests/js/
 */

const { test } = require("node:test");
const assert = require("node:assert");
// renderer.js sets global.PGRenderer (used by _blockDefaults)
require("../../boxframe/static/js/core/renderer.js");
// properties.js sets global.PGProperties (editorApp requires it at init)
require("../../boxframe/static/js/core/properties.js");
const { editorApp } = require("../../boxframe/static/js/editor.js");

function appWith(blocks) {
    const app = editorApp();
    app.blocks = blocks;
    return app;
}

// A DOM double with a canvas-container at a known origin so _pixelToGrid
// maps client coords to grid cells deterministically (container at
// (100, 50), 16px wrapper padding, 10px cells).
function dropStub(app) {
    // onPaletteDragStart defers the button dim to the next frame.
    global.requestAnimationFrame = (fn) => 0;
    global.document = {
        querySelector: (sel) => {
            if (sel === ".canvas-container") {
                return {
                    getBoundingClientRect: () => ({ left: 100, top: 50 }),
                    scrollLeft: 0, scrollTop: 0,
                    classList: { add() {}, remove() {}, toggle() {} },
                    querySelector: () => null,
                };
            }
            return null;
        },
    };
    const calls = [];
    app.store = {
        createBlock: async (p) => { calls.push(p); return Object.assign({ id: "n" }, p); },
    };
    app.refreshRender = async () => {};
    app._reorderBlocks = () => {};
    app.charWidth = 10;
    app.charHeight = 10;
    return calls;
}

function dragStart(app) {
    app.onPaletteDragStart({
        target: { closest: () => ({ dataset: { blockType: "box" }, style: {} }) },
        dataTransfer: { effectAllowed: "", setData() {} },
    });
}

test("mouse palette drag: a pointercancel after dragstart must not create a block", () => {
    const app = appWith([]);
    const calls = dropStub(app);
    dragStart(app);
    assert.equal(app.dragMode, "palette");
    assert.equal(app.dragType, "box");

    // The browser converts the mouse gesture into DnD → pointercancel.
    app._onGlobalPointerUp({
        type: "pointercancel", pointerType: "mouse", clientX: 20, clientY: 30,
    });
    assert.equal(calls.length, 0, "pointercancel must not create a block");
    assert.equal(app.dragMode, "palette", "the DnD must stay live for the drop");
    assert.equal(app.dragType, "box");
    delete global.document;
});

test("mouse palette drag: the canvas drop creates the block at the drop point", () => {
    const app = appWith([]);
    const calls = dropStub(app);
    dragStart(app);
    // pointercancel (mouse) — ignored, the drag stays live.
    app._onGlobalPointerUp({
        type: "pointercancel", pointerType: "mouse", clientX: 20, clientY: 30,
    });
    // The real drop on the canvas: client (416, 166) with the container at
    // (100, 50) and the 16px wrapper padding → grid cell
    // ((416-100-16)/10, (166-50-16)/10) = (30, 10).
    app.onCanvasDrop({ preventDefault() {}, clientX: 416, clientY: 166 });
    assert.equal(calls.length, 1, "the drop must create exactly one block");
    assert.equal(calls[0].block_type, "box");
    assert.equal(calls[0].x, 30, "the drop x coordinate must be kept");
    assert.equal(calls[0].y, 10, "the drop y coordinate must be kept");
    assert.equal(app.dragMode, null, "the state must be cleared after the drop");
    delete global.document;
});

test("mouse palette drag: dragend after a cancelled DnD clears the state", () => {
    const app = appWith([]);
    const calls = dropStub(app);
    dragStart(app);
    app._onGlobalPointerUp({
        type: "pointercancel", pointerType: "mouse", clientX: 20, clientY: 30,
    });
    // The drag was dropped outside the canvas: dragend fires, no block.
    app.onPaletteDragEnd({ target: { closest: () => ({ style: {} }) } });
    assert.equal(calls.length, 0, "no block for a drag cancelled outside the canvas");
    assert.equal(app.dragMode, null);
    delete global.document;
});

test("touch palette drag: the release still creates the block at the finger", () => {
    const app = appWith([]);
    const calls = dropStub(app);
    // A touch palette drag is not HTML5 DnD — the pointerup owns it
    // (issue #4 behaviour must not regress).
    app.pointerType = "touch";
    app.dragMode = "palette";
    app.dragType = "box";
    app._onGlobalPointerUp({
        type: "pointerup", pointerType: "touch", clientX: 416, clientY: 166,
    });
    assert.equal(calls.length, 1, "the touch release must create the block");
    assert.equal(calls[0].x, 30);
    assert.equal(calls[0].y, 10);
    delete global.document;
});

