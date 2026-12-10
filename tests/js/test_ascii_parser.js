/**
 * Tests for the ASCII reverse parser (core/ascii_parser.js).
 *
 * Run with: node --test tests/js/
 *
 * Round-trip strategy: render blocks → ASCII → parseAscii → re-render → identical.
 */

const { test } = require("node:test");
const assert = require("node:assert");
const { parseAscii } = require("../../boxframe/static/js/core/ascii_parser.js");
const PG = require("../../boxframe/static/js/core/renderer.js");

function render(blocks, width = 40, height = 12) {
    return PG.render(blocks, width, height);
}

// ── Basic parsing ───────────────────────────────────────────────────

test("parseAscii: empty input returns empty blocks", () => {
    const r = parseAscii("");
    assert.strictEqual(r.width, 0);
    assert.strictEqual(r.height, 0);
    assert.strictEqual(r.blocks.length, 0);
});

test("parseAscii: whitespace-only returns empty blocks", () => {
    const r = parseAscii("   \n   \n");
    assert.strictEqual(r.blocks.length, 0);
});

test("parseAscii: single box detected", () => {
    const r = parseAscii("┌───┐\n│   │\n└───┘");
    const boxes = r.blocks.filter(b => b.block_type === "box");
    assert.strictEqual(boxes.length, 1);
    assert.strictEqual(boxes[0].width, 5);
    assert.strictEqual(boxes[0].height, 3);
});

test("parseAscii: two separate boxes", () => {
    const r = parseAscii("┌───┐   ┌───┐\n│   │   │   │\n└───┘   └───┘");
    const boxes = r.blocks.filter(b => b.block_type === "box");
    assert.strictEqual(boxes.length, 2);
});

test("parseAscii: nested boxes get parent-child", () => {
    const art = "┌─────────┐\n│ ┌───┐   │\n│ │   │   │\n│ └───┘   │\n└─────────┘";
    const r = parseAscii(art);
    const boxes = r.blocks.filter(b => b.block_type === "box");
    assert.strictEqual(boxes.length, 2);
    const child = boxes.find(b => b.parent_id !== null);
    assert.ok(child, "Should have a child box");
});

test("parseAscii: double border style", () => {
    const r = parseAscii("╔═══╗\n║   ║\n╚═══╝");
    assert.strictEqual(r.blocks[0].border_style, "double");
});

test("parseAscii: dashed border style", () => {
    const r = parseAscii("┌┄┄┄┐\n┆   ┆\n└┄┄┄┘");
    assert.strictEqual(r.blocks[0].border_style, "dashed");
});

// ── Lines and dividers ──────────────────────────────────────────────

test("parseAscii: hline detected", () => {
    const art = render([{ id: "hl1", block_type: "hline", x: 0, y: 2, width: 10, height: 1, content: "", border_style: "solid" }], 12, 5);
    const r = parseAscii(art);
    assert.ok(r.blocks.some(b => b.block_type === "hline"));
});

test("parseAscii: vline detected", () => {
    const art = render([{ id: "vl1", block_type: "vline", x: 5, y: 0, width: 1, height: 5, content: "", border_style: "solid" }], 10, 7);
    const r = parseAscii(art);
    assert.ok(r.blocks.some(b => b.block_type === "vline"));
});

test("parseAscii: divider with label", () => {
    const art = render([{ id: "dv1", block_type: "divider", x: 0, y: 2, width: 20, height: 1, content: "or", border_style: "solid" }], 22, 5);
    const r = parseAscii(art);
    const div = r.blocks.find(b => b.block_type === "divider");
    assert.ok(div);
    assert.ok(div.content.includes("or"));
});

// ── Buttons ─────────────────────────────────────────────────────────

test("parseAscii: button h=1 with brackets", () => {
    const art = render([{ id: "btn1", block_type: "button", x: 2, y: 1, width: 10, height: 1, content: "Click", border_style: "solid" }], 15, 4);
    const r = parseAscii(art);
    const btn = r.blocks.find(b => b.block_type === "button");
    assert.ok(btn);
    assert.ok(btn.content.includes("Click"));
});

// ── Grid ────────────────────────────────────────────────────────────

test("parseAscii: grid with junctions", () => {
    const art = render([{ id: "g1", block_type: "grid", x: 0, y: 0, width: 12, height: 6, content: "", border_style: "solid", meta: { cols: 3, rows: 2 } }], 14, 8);
    const r = parseAscii(art);
    const grid = r.blocks.find(b => b.block_type === "grid");
    assert.ok(grid);
    assert.strictEqual(grid.meta.cols, 3);
    assert.strictEqual(grid.meta.rows, 2);
});

// ── Attached elements ───────────────────────────────────────────────

test("parseAscii: attached header detected", () => {
    const art = [
        "┌────────────────────┐",
        "│Title               │",
        "│                    │",
        "├────────────────────┤",
        "│                    │",
        "│                    │",
        "│                    │",
        "└────────────────────┘",
    ].join("\n");
    const r = parseAscii(art);
    const hdr = r.blocks.find(b => b.block_type === "header");
    assert.ok(hdr);
});

test("parseAscii: attached footer detected", () => {
    const art = [
        "┌────────────────────┐",
        "│body                │",
        "│                    │",
        "│                    │",
        "├────────────────────┤",
        "│Bottom              │",
        "│                    │",
        "└────────────────────┘",
    ].join("\n");
    const r = parseAscii(art);
    const ftr = r.blocks.find(b => b.block_type === "footer");
    assert.ok(ftr);
});

test("parseAscii: attached sidebar detected", () => {
    const art = [
        "┌─────┬────────────┐",
        "│nav  │            │",
        "│     │            │",
        "│     │            │",
        "│     │            │",
        "│     │            │",
        "│     │            │",
        "└─────┴────────────┘",
    ].join("\n");
    const r = parseAscii(art);
    const sbr = r.blocks.find(b => b.block_type === "sidebar");
    assert.ok(sbr);
    assert.strictEqual(sbr.x, -1);
});

// ── Text ────────────────────────────────────────────────────────────

test("parseAscii: text block (no border)", () => {
    const art = render([{ id: "tx1", block_type: "text", x: 3, y: 1, width: 5, height: 1, content: "hello", border_style: "none" }], 12, 4);
    const r = parseAscii(art);
    const txt = r.blocks.find(b => b.block_type === "text");
    assert.ok(txt);
    assert.ok(txt.content.includes("hello"));
});

// ── Round-trip ──────────────────────────────────────────────────────

test("round-trip: single box", () => {
    const blocks = [{ id: "r1", block_type: "box", x: 2, y: 1, width: 10, height: 4, content: "", border_style: "solid" }];
    const art = render(blocks, 20, 10);
    const r = parseAscii(art);
    const reRendered = render(r.blocks, 20, 10);
    assert.strictEqual(reRendered, art);
});

test("round-trip: box with content", () => {
    const blocks = [{ id: "r2", block_type: "box", x: 0, y: 0, width: 12, height: 3, content: "hello", border_style: "solid" }];
    const art = render(blocks, 20, 5);
    const r = parseAscii(art);
    const reRendered = render(r.blocks, 20, 5);
    assert.strictEqual(reRendered, art);
});

test("round-trip: double border", () => {
    const blocks = [{ id: "r3", block_type: "box", x: 0, y: 0, width: 8, height: 3, content: "", border_style: "double" }];
    const art = render(blocks, 10, 5);
    const r = parseAscii(art);
    const reRendered = render(r.blocks, 10, 5);
    assert.strictEqual(reRendered, art);
});

test("round-trip: hline", () => {
    const blocks = [{ id: "r4", block_type: "hline", x: 0, y: 2, width: 10, height: 1, content: "", border_style: "solid" }];
    const art = render(blocks, 12, 5);
    const r = parseAscii(art);
    const reRendered = render(r.blocks, 12, 5);
    assert.strictEqual(reRendered, art);
});

test("round-trip: grid", () => {
    const blocks = [{ id: "r5", block_type: "grid", x: 0, y: 0, width: 12, height: 6, content: "", border_style: "solid", meta: { cols: 3, rows: 2 } }];
    const art = render(blocks, 14, 8);
    const r = parseAscii(art);
    const reRendered = render(r.blocks, 14, 8);
    assert.strictEqual(reRendered, art);
});

test("round-trip: button h=1", () => {
    const blocks = [{ id: "r6", block_type: "button", x: 2, y: 1, width: 10, height: 1, content: "Click", border_style: "solid" }];
    const art = render(blocks, 15, 4);
    const r = parseAscii(art);
    const reRendered = render(r.blocks, 15, 4);
    assert.strictEqual(reRendered, art);
});

test("round-trip: attached header", () => {
    const blocks = [
        { id: "root-box", block_type: "box", x: 0, y: 0, width: 22, height: 8, content: "body", border_style: "solid" },
        { id: "hdr1", block_type: "header", x: 0, y: -1, width: 20, height: 3, content: "Title", border_style: "solid", parent_id: "root-box" },
    ];
    const art = render(blocks, 24, 10);
    const r = parseAscii(art);
    const reRendered = render(r.blocks, 24, 10);
    assert.strictEqual(reRendered, art);
});

test("round-trip: attached footer", () => {
    const blocks = [
        { id: "root-box", block_type: "box", x: 0, y: 0, width: 22, height: 8, content: "body", border_style: "solid" },
        { id: "ftr1", block_type: "footer", x: 0, y: 5, width: 20, height: 3, content: "Bottom", border_style: "solid", parent_id: "root-box" },
    ];
    const art = render(blocks, 24, 10);
    const r = parseAscii(art);
    const reRendered = render(r.blocks, 24, 10);
    assert.strictEqual(reRendered, art);
});

// ── Improvement #1: text_align / vertical_align inference ───────────

test("impr1: centered content sets text_align=center", () => {
    const r = parseAscii("┌──────────┐\n│  hello   │\n└──────────┘");
    assert.strictEqual(r.blocks[0].meta.text_align, "center");
});

test("impr1: left content sets text_align=left", () => {
    const r = parseAscii("┌──────────┐\n│hello     │\n└──────────┘");
    assert.strictEqual(r.blocks[0].meta.text_align, "left");
});

test("impr1: right content sets text_align=right", () => {
    const r = parseAscii("┌──────────┐\n│     world│\n└──────────┘");
    assert.strictEqual(r.blocks[0].meta.text_align, "right");
});

test("impr1: vertical_align=middle when content vertically centered", () => {
    const r = parseAscii("┌──────────┐\n│          │\n│  hi      │\n│          │\n└──────────┘");
    assert.strictEqual(r.blocks[0].meta.vertical_align, "middle");
});

// ── Improvement #6: grid col_widths / row_heights from junctions ────

test("impr6: grid col_widths and row_heights extracted", () => {
    const art = "┌───┬──┬───┐\n│   │  │   │\n│   │  │   │\n├───┼──┼───┤\n│   │  │   │\n│   │  │   │\n└───┴──┴───┘";
    const r = parseAscii(art);
    const grid = r.blocks.find(b => b.block_type === "grid");
    assert.deepStrictEqual(grid.meta.col_widths, [3, 3, 4]);
    assert.deepStrictEqual(grid.meta.row_heights, [2, 3]);
    const reRendered = render(r.blocks, 14, 8);
    assert.strictEqual(reRendered, art);
});

// ── Improvement #7: arrow glyph detection on hline/vline ────────────

test("impr7: hline arrow_start/arrow_end detected", () => {
    const r = parseAscii("\n\n◀──────▶\n\n");
    const hl = r.blocks.find(b => b.block_type === "hline");
    assert.strictEqual(hl.meta.arrow_start, "arrow");
    assert.strictEqual(hl.meta.arrow_end, "arrow");
});

test("impr7: vline arrow_start/arrow_end detected", () => {
    const r = parseAscii("  ▲\n  │\n  │\n  ▼\n");
    const vl = r.blocks.find(b => b.block_type === "vline");
    assert.strictEqual(vl.meta.arrow_start, "arrow");
    assert.strictEqual(vl.meta.arrow_end, "arrow");
});

test("impr7: plain hline has no arrow meta", () => {
    const r = parseAscii("\n\n──────────\n\n");
    const hl = r.blocks.find(b => b.block_type === "hline");
    assert.ok(!("arrow_start" in hl.meta));
    assert.ok(!("arrow_end" in hl.meta));
});
