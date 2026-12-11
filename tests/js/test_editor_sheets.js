/**
 * Tests for the mobile sheet-switch decision helper in editor.js:
 *
 *   sheetSwitchPlan(currentSheet, pressedSheet, modalOpen)
 *     → { sheet, closeModal }
 *
 * The tab strip is the always-visible handle of the bottom sheets, and the
 * all-properties modal is positioned ABOVE it (the portrait block in
 * editor.css reserves --mobile-tabbar-h), so a tab press reaches the strip
 * while the modal is open and must dismiss the modal first — otherwise the
 * modal (z-index 300) would sit on top of the sheet the tab just opened.
 * The tab itself always selects a sheet (pressing the active tab collapses
 * it).
 *
 * Plus an integration check of setMobileSheet against a stubbed app state.
 *
 * Run with: node --test tests/js/
 */

const { test } = require("node:test");
const assert = require("node:assert");
require("../../boxframe/static/js/core/renderer.js");     // global.PGRenderer
require("../../boxframe/static/js/core/properties.js");   // global.PGProperties
const { editorApp, sheetSwitchPlan } = require("../../boxframe/static/js/editor.js");

// ── sheetSwitchPlan ───────────────────────────────────────

test("pressing another tab activates it", () => {
    assert.deepEqual(sheetSwitchPlan("props", "palette", false),
                     { sheet: "palette", closeModal: false });
});

test("pressing the active tab collapses the sheet (toggle)", () => {
    assert.deepEqual(sheetSwitchPlan("palette", "palette", false),
                     { sheet: null, closeModal: false });
});

test("a tab press while the modal is open closes the modal", () => {
    assert.deepEqual(sheetSwitchPlan("props", "palette", true),
                     { sheet: "palette", closeModal: true });
});

test("collapsing the active tab with the modal open still closes the modal", () => {
    assert.deepEqual(sheetSwitchPlan("palette", "palette", true),
                     { sheet: null, closeModal: true });
});

test("no modal open → closeModal is false (a plain sheet switch)", () => {
    assert.equal(sheetSwitchPlan(null, "elements", false).closeModal, false);
    assert.equal(sheetSwitchPlan(null, "elements", false).sheet, "elements");
});

test("falsy modalOpen normalizes closeModal to a boolean", () => {
    assert.equal(sheetSwitchPlan("props", "elements", undefined).closeModal, false);
    assert.equal(sheetSwitchPlan("props", "elements", 1).closeModal, true);
});

// ── setMobileSheet integration ────────────────────────────

test("setMobileSheet: opens the pressed sheet and leaves the modal alone", () => {
    const app = editorApp();
    app.mobileSheet = "props";
    app.showPropsModal = false;
    app.setMobileSheet("palette");
    assert.equal(app.mobileSheet, "palette");
    assert.equal(app.showPropsModal, false);
});

test("setMobileSheet: closes the all-properties modal when a tab is pressed", () => {
    const app = editorApp();
    app.mobileSheet = "props";
    app.showPropsModal = true;
    app.setMobileSheet("elements");
    assert.equal(app.showPropsModal, false, "the modal must not stay on top of the new sheet");
    assert.equal(app.mobileSheet, "elements");
});

test("setMobileSheet: toggling the active tab collapses it and closes the modal", () => {
    const app = editorApp();
    app.mobileSheet = "palette";
    app.showPropsModal = true;
    app.setMobileSheet("palette");
    assert.equal(app.mobileSheet, null);
    assert.equal(app.showPropsModal, false);
});
