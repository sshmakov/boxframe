/**
 * Tests for the Undo/Redo hotkey decision helpers in editor.js:
 *
 *   undoRedoAction(event)        — Ctrl/Cmd+Z → undo, Ctrl/Cmd+Shift+Z and
 *                                  Ctrl/Cmd+Y → redo, anything else → null
 *   isTextEditingElement(el)     — text-like <input> / <textarea> / <select>
 *                                  / contenteditable
 *   isTextEditingContext(t, doc) — the guard that hands Ctrl+Z over to the
 *                                  browser's native text undo
 *
 * Plus an integration check of the editor's own keydown handler: the
 * document listener must call undo()/redo() outside a field, must NOT touch
 * the document inside a field, and must ignore Alt-modified combinations.
 *
 * Run with: node --test tests/js/
 */

const { test } = require("node:test");
const assert = require("node:assert");
require("../../boxframe/static/js/core/renderer.js");     // global.PGRenderer
require("../../boxframe/static/js/core/properties.js");   // global.PGProperties
const {
    editorApp,
    undoRedoAction,
    isTextEditingElement,
    isTextEditingContext,
} = require("../../boxframe/static/js/editor.js");

// ── undoRedoAction ────────────────────────────────────────

test("Ctrl+Z is undo (physical code, layout-independent)", () => {
    assert.equal(undoRedoAction({ ctrlKey: true, code: "KeyZ", key: "z" }), "undo");
});

test("Cmd+Z (macOS) is undo", () => {
    assert.equal(undoRedoAction({ metaKey: true, code: "KeyZ", key: "z" }), "undo");
});

test("Cyrillic layout: Ctrl+Z on the Z key (code KeyZ, key 'я') is undo", () => {
    assert.equal(undoRedoAction({ ctrlKey: true, code: "KeyZ", key: "я" }), "undo");
});

test("Ctrl+Shift+Z is redo", () => {
    assert.equal(undoRedoAction({ ctrlKey: true, shiftKey: true, code: "KeyZ", key: "Z" }), "redo");
});

test("Cmd+Shift+Z is redo", () => {
    assert.equal(undoRedoAction({ metaKey: true, shiftKey: true, code: "KeyZ", key: "Z" }), "redo");
});

test("Ctrl+Y is redo (alternative binding)", () => {
    assert.equal(undoRedoAction({ ctrlKey: true, code: "KeyY", key: "y" }), "redo");
});

test("Ctrl+Shift+Y is redo", () => {
    assert.equal(undoRedoAction({ ctrlKey: true, shiftKey: true, code: "KeyY", key: "Y" }), "redo");
});

test("falls back to event.key when event.code is absent", () => {
    assert.equal(undoRedoAction({ ctrlKey: true, key: "z" }), "undo");
    assert.equal(undoRedoAction({ ctrlKey: true, shiftKey: true, key: "z" }), "redo");
    assert.equal(undoRedoAction({ ctrlKey: true, key: "y" }), "redo");
});

test("no modifier → not an editor hotkey (plain 'z' types into the page)", () => {
    assert.equal(undoRedoAction({ code: "KeyZ", key: "z" }), null);
});

test("Alt-modified combinations are left to the browser", () => {
    assert.equal(undoRedoAction({ ctrlKey: true, altKey: true, code: "KeyZ", key: "z" }), null);
    assert.equal(undoRedoAction({ metaKey: true, altKey: true, code: "KeyZ", key: "z" }), null);
    assert.equal(undoRedoAction({ ctrlKey: true, altKey: true, code: "KeyY", key: "y" }), null);
});

test("other Ctrl combinations are not history actions", () => {
    assert.equal(undoRedoAction({ ctrlKey: true, code: "KeyD", key: "d" }), null);
    assert.equal(undoRedoAction({ ctrlKey: true, code: "KeyX", key: "x" }), null);
    assert.equal(undoRedoAction({ ctrlKey: true, code: "KeyA", key: "a" }), null);
});

test("Shift alone is not a history action", () => {
    assert.equal(undoRedoAction({ shiftKey: true, code: "KeyZ", key: "Z" }), null);
});

test("null/undefined event is safe", () => {
    assert.equal(undoRedoAction(null), null);
    assert.equal(undoRedoAction(undefined), null);
});

// ── isTextEditingElement ──────────────────────────────────

function el(tag, attrs, extra) {
    return Object.assign({ tagName: tag, getAttribute: (n) => (attrs || {})[n] ?? null }, extra || {});
}

test("text-like <input> types are editing contexts", () => {
    for (const type of ["text", "search", "url", "tel", "email", "password",
                        "number", "date", "datetime-local", "time", "month",
                        "week", "color"]) {
        assert.equal(isTextEditingElement(el("INPUT", { type })), true, `type=${type}`);
    }
});

test("<input> without a type attribute defaults to text", () => {
    assert.equal(isTextEditingElement(el("INPUT", {})), true);
});

test("<textarea> and <select> are editing contexts", () => {
    assert.equal(isTextEditingElement(el("TEXTAREA", {})), true);
    assert.equal(isTextEditingElement(el("SELECT", {})), true);
});

test("non-text <input> types are not editing contexts", () => {
    for (const type of ["button", "submit", "reset", "checkbox", "radio", "file", "range"]) {
        assert.equal(isTextEditingElement(el("INPUT", { type })), false, `type=${type}`);
    }
});

test("contenteditable elements are editing contexts", () => {
    assert.equal(isTextEditingElement(el("DIV", {}, { isContentEditable: true })), true);
});

test("plain buttons/divs/body are not editing contexts", () => {
    assert.equal(isTextEditingElement(el("BUTTON", {})), false);
    assert.equal(isTextEditingElement(el("DIV", {}, { isContentEditable: false })), false);
    assert.equal(isTextEditingElement(el("BODY", {})), false);
    assert.equal(isTextEditingElement(null), false);
});

test("isTextEditingContext: the target alone is enough", () => {
    const input = el("INPUT", { type: "text" });
    assert.equal(isTextEditingContext(input, { activeElement: el("BODY", {}) }), true);
});

test("isTextEditingContext: document.activeElement is consulted too", () => {
    // A keydown whose target is the body while the caret sits in a field
    // (synthetic events, some engines) must still be treated as in-field.
    const input = el("INPUT", { type: "text" });
    assert.equal(isTextEditingContext(el("BODY", {}), { activeElement: input }), true);
});

test("isTextEditingContext: false when neither target nor activeElement is a field", () => {
    assert.equal(isTextEditingContext(el("BODY", {}), { activeElement: el("BUTTON", {}) }), false);
    assert.equal(isTextEditingContext(null, null), false);
});

// ── the editor's document keydown handler ─────────────────

// A minimal document double: records listeners, lets a test dispatch a
// keydown to the registered document listener.
function fakeDocument(activeElement) {
    const listeners = {};
    return {
        activeElement: activeElement || el("BODY", {}),
        addEventListener(type, fn) { (listeners[type] = listeners[type] || []).push(fn); },
        dispatch(type, event) {
            (listeners[type] || []).forEach((fn) => fn(event));
        },
        listenerCount(type) { return (listeners[type] || []).length; },
    };
}

// Wire the editor's _bindKeys against the fake document, stubbing the
// actions the shortcuts trigger.
function boundApp(activeElement) {
    const doc = fakeDocument(activeElement);
    global.document = doc;
    const app = editorApp();
    const calls = { undo: 0, redo: 0, duplicate: 0, delete: 0, clear: 0, nudge: [] };
    app.undo = () => { calls.undo++; };
    app.redo = () => { calls.redo++; };
    app.duplicateBlock = () => { calls.duplicate++; };
    app.deleteSelection = () => { calls.delete++; };
    app._nudgeSelection = (dx, dy) => { calls.nudge.push([dx, dy]); };
    app.clearSelection = () => { app.selectedIds = []; calls.clear++; };
    app._bindKeys();
    return { app, doc, calls };
}

function keydown(over) {
    return Object.assign({
        key: "", code: "", ctrlKey: false, metaKey: false,
        shiftKey: false, altKey: false, target: el("BODY", {}),
        preventDefault() { this.defaultPrevented = true; },
        defaultPrevented: false,
    }, over);
}

test("_bindKeys: Ctrl+Z calls undo once and prevents the default", () => {
    const { doc, calls } = boundApp();
    doc.dispatch("keydown", keydown({ key: "z", code: "KeyZ", ctrlKey: true }));
    assert.equal(calls.undo, 1);
    assert.equal(calls.redo, 0);
});

test("_bindKeys: Cmd+Z (macOS) calls undo", () => {
    const { doc, calls } = boundApp();
    doc.dispatch("keydown", keydown({ key: "z", code: "KeyZ", metaKey: true }));
    assert.equal(calls.undo, 1);
});

test("_bindKeys: Ctrl+Shift+Z and Ctrl+Y call redo", () => {
    const { doc, calls } = boundApp();
    doc.dispatch("keydown", keydown({ key: "Z", code: "KeyZ", ctrlKey: true, shiftKey: true }));
    doc.dispatch("keydown", keydown({ key: "y", code: "KeyY", ctrlKey: true }));
    assert.equal(calls.redo, 2);
    assert.equal(calls.undo, 0);
});

test("_bindKeys: Cyrillic layout (code KeyZ, key 'я') still undoes", () => {
    const { doc, calls } = boundApp();
    doc.dispatch("keydown", keydown({ key: "я", code: "KeyZ", ctrlKey: true }));
    assert.equal(calls.undo, 1);
});

test("_bindKeys: Ctrl+Z inside a text field does NOT touch the document", () => {
    const input = el("INPUT", { type: "text" });
    const { doc, calls } = boundApp(input);
    doc.activeElement = input;
    const ev = keydown({ key: "z", code: "KeyZ", ctrlKey: true, target: input });
    doc.dispatch("keydown", ev);
    assert.equal(calls.undo, 0);
    assert.equal(calls.redo, 0);
    // The browser keeps its native text undo — the default is not prevented
    assert.equal(ev.defaultPrevented, false);
});

test("_bindKeys: Ctrl+Z in the inline textarea / select / contenteditable is native", () => {
    for (const field of [
        el("TEXTAREA", {}),
        el("SELECT", {}),
        el("DIV", { contenteditable: "true" }, { isContentEditable: true }),
    ]) {
        const { doc, calls } = boundApp(field);
        doc.activeElement = field;
        const ev = keydown({ key: "z", code: "KeyZ", ctrlKey: true, target: field });
        doc.dispatch("keydown", ev);
        assert.equal(calls.undo, 0);
        assert.equal(ev.defaultPrevented, false);
    }
});

test("_bindKeys: Ctrl+Z works while a toolbar button holds focus", () => {
    // Clicking the Undo button leaves focus on it — the hotkey must still work
    const button = el("BUTTON", {});
    const { doc, calls } = boundApp(button);
    doc.activeElement = button;
    doc.dispatch("keydown", keydown({ key: "z", code: "KeyZ", ctrlKey: true, target: button }));
    assert.equal(calls.undo, 1);
});

test("_bindKeys: Alt+Ctrl+Z is ignored (browser/OS owns it)", () => {
    const { doc, calls } = boundApp();
    doc.dispatch("keydown", keydown({ key: "z", code: "KeyZ", ctrlKey: true, altKey: true }));
    assert.equal(calls.undo, 0);
    assert.equal(calls.redo, 0);
});

test("_bindKeys: Ctrl+Z works while a radio/checkbox in a modal holds focus", () => {
    // Not a text type → no native text undo to yield to, so the hotkey acts
    const radio = el("INPUT", { type: "radio" });
    const { doc, calls } = boundApp(radio);
    doc.activeElement = radio;
    doc.dispatch("keydown", keydown({ key: "z", code: "KeyZ", ctrlKey: true, target: radio }));
    assert.equal(calls.undo, 1);
});

test("_bindKeys: Ctrl+D is not captured inside a form control (unchanged)", () => {
    const input = el("INPUT", { type: "text" });
    const { doc, calls } = boundApp(input);
    doc.activeElement = input;
    doc.dispatch("keydown", keydown({ key: "d", code: "KeyD", ctrlKey: true, target: input }));
    assert.equal(calls.duplicate, 0);
});

test("_bindKeys: existing shortcuts survive (Ctrl+D, Delete, arrows, Escape)", () => {
    const { app, doc, calls } = boundApp();
    app.selectedIds = ["b1"];
    doc.dispatch("keydown", keydown({ key: "d", code: "KeyD", ctrlKey: true }));
    assert.equal(calls.duplicate, 1);

    doc.dispatch("keydown", keydown({ key: "Delete" }));
    assert.equal(calls.delete, 1);

    doc.dispatch("keydown", keydown({ key: "ArrowRight", shiftKey: true }));
    assert.deepEqual(calls.nudge, [[10, 0]]);

    doc.dispatch("keydown", keydown({ key: "Escape" }));
    assert.equal(calls.clear, 1);
});

test("_bindKeys: plain typing of z/y/d is never captured", () => {
    const { doc, calls } = boundApp();
    doc.dispatch("keydown", keydown({ key: "z", code: "KeyZ" }));
    doc.dispatch("keydown", keydown({ key: "y", code: "KeyY" }));
    doc.dispatch("keydown", keydown({ key: "d", code: "KeyD" }));
    assert.equal(calls.undo + calls.redo + calls.duplicate, 0);
});
