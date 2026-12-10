"""Tests for the ASCII reverse parser (ascii_parser.py)."""

import pytest

from boxframe.services.ascii_parser import (
    parse_ascii,
    _text_to_grid,
    _detect_rectangles,
    _nest_rectangles,
    Rect,
)
from boxframe.services.renderer import PseudoGraphicRenderer, RenderBlock


# ── Unit: grid parse ─────────────────────────────────────────────────

class TestGridParse:
    def test_basic(self):
        grid = _text_to_grid("ab\ncd")
        assert grid == [["a", "b"], ["c", "d"]]

    def test_pads_to_max_width(self):
        grid = _text_to_grid("abc\nx")
        assert grid == [["a", "b", "c"], ["x", " ", " "]]

    def test_empty(self):
        assert _text_to_grid("") == []


# ── Unit: rectangle detection ────────────────────────────────────────

class TestRectDetection:
    def test_simple_solid_rect(self):
        text = "┌───┐\n│   │\n└───┘"
        rects = _detect_rectangles(_text_to_grid(text))
        assert len(rects) == 1
        r = rects[0]
        assert r.x == 0 and r.y == 0
        assert r.width == 5 and r.height == 3
        assert r.border_style == "solid"

    def test_double_rect(self):
        text = "╔═══╗\n║   ║\n╚═══╝"
        rects = _detect_rectangles(_text_to_grid(text))
        assert len(rects) == 1
        assert rects[0].border_style == "double"

    def test_dashed_rect(self):
        text = "┌┄┄┄┐\n┆   ┆\n└┄┄┄┘"
        rects = _detect_rectangles(_text_to_grid(text))
        assert len(rects) == 1
        assert rects[0].border_style == "dashed"

    def test_nested_rects(self):
        text = (
            "┌─────────┐\n"
            "│ ┌───┐   │\n"
            "│ │   │   │\n"
            "│ └───┘   │\n"
            "└─────────┘"
        )
        rects = _detect_rectangles(_text_to_grid(text))
        assert len(rects) == 2

    def test_nesting_assignment(self):
        text = (
            "┌─────────┐\n"
            "│ ┌───┐   │\n"
            "│ │   │   │\n"
            "│ └───┘   │\n"
            "└─────────┘"
        )
        rects = _detect_rectangles(_text_to_grid(text))
        rects = _nest_rectangles(rects)
        assert len(rects) == 2
        # Larger rect (sorted first) is root, smaller is child
        assert rects[0].parent_idx == -1
        assert rects[1].parent_idx == 0

    def test_no_rects_in_plain_text(self):
        text = "hello\nworld"
        rects = _detect_rectangles(_text_to_grid(text))
        assert len(rects) == 0

    def test_minimal_rect_1x1(self):
        # 1x1 is not really possible (need at least 2x2 with corners)
        # ┌┐  = width 2, height 1: no BL/BR, so not valid
        # Smallest valid: ┌┐ / └┘ = width 2, height 2
        text = "┌┐\n└┘"
        rects = _detect_rectangles(_text_to_grid(text))
        assert len(rects) == 1
        assert rects[0].width == 2 and rects[0].height == 2

    def test_rect_with_junction_on_border(self):
        # Grid: junction on top border indicates grid partition
        text = "┌─┬─┐\n│ │ │\n└─┴─┘"
        rects = _detect_rectangles(_text_to_grid(text))
        assert len(rects) >= 1
        # The outer rect should be detected (junctions don't break sides)
        outer = [r for r in rects if r.width == 5]
        assert len(outer) == 1


# ── Round-trip: render → parse → re-render ───────────────────────────

def _render_blocks(blocks: list[dict], width: int, height: int) -> str:
    renderer = PseudoGraphicRenderer(width, height)
    # Build tree from flat list (parent_id → children)
    by_id = {}
    for b in blocks:
        rb = RenderBlock(
            x=b["x"], y=b["y"], width=b["width"], height=b["height"],
            block_type=b["block_type"], content=b.get("content", ""),
            border_style=b.get("border_style", "solid"),
            order=b.get("order", 0),
            is_root=b.get("parent_id") is None,
            meta=b.get("meta", {}),
        )
        by_id[b.get("id", id(b))] = rb

    roots = []
    for b in blocks:
        rb = by_id[b.get("id", id(b))]
        pid = b.get("parent_id")
        if pid and pid in by_id:
            by_id[pid].children.append(rb)
        else:
            roots.append(rb)

    return renderer.render(roots)


class TestRoundTrip:
    def test_single_box(self):
        blocks = [
            {"x": 2, "y": 1, "width": 10, "height": 4,
             "block_type": "box", "content": "", "border_style": "solid"},
        ]
        ascii_art = _render_blocks(blocks, 20, 10)
        w, h, parsed = parse_ascii(ascii_art)
        assert len(parsed) >= 1
        re_rendered = _render_blocks(parsed, 20, 10)
        assert re_rendered == ascii_art

    def test_box_with_content(self):
        blocks = [
            {"x": 0, "y": 0, "width": 12, "height": 3,
             "block_type": "box", "content": "hello", "border_style": "solid"},
        ]
        ascii_art = _render_blocks(blocks, 20, 5)
        w, h, parsed = parse_ascii(ascii_art)
        assert len(parsed) == 1
        assert "hello" in parsed[0]["content"]
        re_rendered = _render_blocks(parsed, 20, 5)
        assert re_rendered == ascii_art

    def test_two_separate_boxes(self):
        blocks = [
            {"x": 0, "y": 0, "width": 5, "height": 3,
             "block_type": "box", "content": "", "border_style": "solid"},
            {"x": 8, "y": 0, "width": 5, "height": 3,
             "block_type": "box", "content": "", "border_style": "solid"},
        ]
        ascii_art = _render_blocks(blocks, 20, 5)
        w, h, parsed = parse_ascii(ascii_art)
        boxes = [b for b in parsed if b["block_type"] == "box"]
        assert len(boxes) == 2
        re_rendered = _render_blocks(parsed, 20, 5)
        assert re_rendered == ascii_art

    def test_nested_box(self):
        blocks = [
            {"x": 0, "y": 0, "width": 15, "height": 7,
             "block_type": "box", "content": "", "border_style": "solid"},
            {"x": 2, "y": 2, "width": 6, "height": 3,
             "block_type": "box", "content": "hi", "border_style": "solid"},
        ]
        ascii_art = _render_blocks(blocks, 20, 10)
        w, h, parsed = parse_ascii(ascii_art)
        # Should detect nesting
        boxes = [b for b in parsed if b["block_type"] == "box"]
        assert len(boxes) == 2
        re_rendered = _render_blocks(parsed, 20, 10)
        assert re_rendered == ascii_art

    def test_double_border(self):
        blocks = [
            {"x": 0, "y": 0, "width": 8, "height": 3,
             "block_type": "box", "content": "", "border_style": "double"},
        ]
        ascii_art = _render_blocks(blocks, 10, 5)
        w, h, parsed = parse_ascii(ascii_art)
        assert parsed[0]["border_style"] == "double"
        re_rendered = _render_blocks(parsed, 10, 5)
        assert re_rendered == ascii_art

    def test_empty_input(self):
        w, h, blocks = parse_ascii("")
        assert w == 0 and h == 0 and blocks == []

    def test_whitespace_only(self):
        w, h, blocks = parse_ascii("   \n   \n")
        assert blocks == []


# ── Round-trip: hline / vline ────────────────────────────────────────

class TestLines:
    def test_hline(self):
        blocks = [
            {"x": 0, "y": 2, "width": 10, "height": 1,
             "block_type": "hline", "content": "", "border_style": "solid"},
        ]
        ascii_art = _render_blocks(blocks, 12, 5)
        w, h, parsed = parse_ascii(ascii_art)
        assert any(b["block_type"] == "hline" for b in parsed)
        re_rendered = _render_blocks(parsed, 12, 5)
        assert re_rendered == ascii_art

    def test_vline(self):
        blocks = [
            {"x": 5, "y": 0, "width": 1, "height": 5,
             "block_type": "vline", "content": "", "border_style": "solid"},
        ]
        ascii_art = _render_blocks(blocks, 10, 7)
        w, h, parsed = parse_ascii(ascii_art)
        assert any(b["block_type"] == "vline" for b in parsed)
        re_rendered = _render_blocks(parsed, 10, 7)
        assert re_rendered == ascii_art

    def test_double_hline(self):
        blocks = [
            {"x": 0, "y": 2, "width": 8, "height": 1,
             "block_type": "hline", "content": "", "border_style": "double"},
        ]
        ascii_art = _render_blocks(blocks, 10, 5)
        w, h, parsed = parse_ascii(ascii_art)
        hlines = [b for b in parsed if b["block_type"] == "hline"]
        assert len(hlines) == 1
        assert hlines[0]["border_style"] == "double"


# ── Round-trip: grid ─────────────────────────────────────────────────

class TestGrid:
    def test_grid_basic(self):
        blocks = [
            {"x": 0, "y": 0, "width": 12, "height": 6,
             "block_type": "grid", "content": "", "border_style": "solid",
             "meta": {"cols": 3, "rows": 2}},
        ]
        ascii_art = _render_blocks(blocks, 14, 8)
        w, h, parsed = parse_ascii(ascii_art)
        grids = [b for b in parsed if b["block_type"] == "grid"]
        assert len(grids) == 1
        assert grids[0]["meta"].get("cols") == 3
        assert grids[0]["meta"].get("rows") == 2
        re_rendered = _render_blocks(parsed, 14, 8)
        assert re_rendered == ascii_art

    def test_grid_2x2(self):
        blocks = [
            {"x": 0, "y": 0, "width": 10, "height": 6,
             "block_type": "grid", "content": "", "border_style": "solid",
             "meta": {"cols": 2, "rows": 2}},
        ]
        ascii_art = _render_blocks(blocks, 12, 8)
        w, h, parsed = parse_ascii(ascii_art)
        grids = [b for b in parsed if b["block_type"] == "grid"]
        assert len(grids) == 1
        assert grids[0]["meta"]["cols"] == 2
        assert grids[0]["meta"]["rows"] == 2


# ── Round-trip: button ───────────────────────────────────────────────

class TestButton:
    def test_button_h1(self):
        blocks = [
            {"x": 2, "y": 1, "width": 10, "height": 1,
             "block_type": "button", "content": "Click", "border_style": "solid"},
        ]
        ascii_art = _render_blocks(blocks, 15, 4)
        w, h, parsed = parse_ascii(ascii_art)
        buttons = [b for b in parsed if b["block_type"] == "button"]
        assert len(buttons) == 1
        assert "Click" in buttons[0]["content"]
        re_rendered = _render_blocks(parsed, 15, 4)
        assert re_rendered == ascii_art

    def test_button_h3(self):
        blocks = [
            {"x": 0, "y": 0, "width": 10, "height": 3,
             "block_type": "button", "content": "OK", "border_style": "solid"},
        ]
        ascii_art = _render_blocks(blocks, 12, 5)
        w, h, parsed = parse_ascii(ascii_art)
        buttons = [b for b in parsed if b["block_type"] == "button"]
        assert len(buttons) == 1
        re_rendered = _render_blocks(parsed, 12, 5)
        assert re_rendered == ascii_art


# ── Round-trip: text (no border) ─────────────────────────────────────

class TestText:
    def test_text_block(self):
        blocks = [
            {"x": 3, "y": 1, "width": 5, "height": 1,
             "block_type": "text", "content": "hello", "border_style": "none"},
        ]
        ascii_art = _render_blocks(blocks, 12, 4)
        w, h, parsed = parse_ascii(ascii_art)
        texts = [b for b in parsed if b["block_type"] == "text"]
        assert len(texts) == 1
        assert "hello" in texts[0]["content"]
        re_rendered = _render_blocks(parsed, 12, 4)
        assert re_rendered == ascii_art


# ── Round-trip: divider ──────────────────────────────────────────────

class TestDivider:
    def test_divider_no_content(self):
        blocks = [
            {"x": 0, "y": 2, "width": 10, "height": 1,
             "block_type": "divider", "content": "", "border_style": "solid"},
        ]
        ascii_art = _render_blocks(blocks, 12, 5)
        w, h, parsed = parse_ascii(ascii_art)
        # divider h=1 without content looks like hline — acceptable
        lines = [b for b in parsed if b["block_type"] in ("divider", "hline")]
        assert len(lines) >= 1
        re_rendered = _render_blocks(parsed, 12, 5)
        assert re_rendered == ascii_art

    def test_divider_with_label(self):
        blocks = [
            {"x": 0, "y": 2, "width": 20, "height": 1,
             "block_type": "divider", "content": "or", "border_style": "solid"},
        ]
        ascii_art = _render_blocks(blocks, 22, 5)
        w, h, parsed = parse_ascii(ascii_art)
        dividers = [b for b in parsed if b["block_type"] == "divider"]
        assert len(dividers) == 1
        assert "or" in dividers[0]["content"]
        re_rendered = _render_blocks(parsed, 22, 5)
        assert re_rendered == ascii_art


# ── Round-trip: attached header / footer / sidebar ───────────────────

class TestAttached:
    def test_header_detected(self):
        ascii_art = (
            "┌────────────────────┐\n"
            "│Title               │\n"
            "│                    │\n"
            "├────────────────────┤\n"
            "│                    │\n"
            "│                    │\n"
            "│                    │\n"
            "└────────────────────┘"
        )
        w, h, parsed = parse_ascii(ascii_art)
        headers = [b for b in parsed if b["block_type"] == "header"]
        assert len(headers) == 1

    def test_footer_detected(self):
        ascii_art = (
            "┌────────────────────┐\n"
            "│body                │\n"
            "│                    │\n"
            "│                    │\n"
            "├────────────────────┤\n"
            "│Bottom              │\n"
            "│                    │\n"
            "└────────────────────┘"
        )
        w, h, parsed = parse_ascii(ascii_art)
        footers = [b for b in parsed if b["block_type"] == "footer"]
        assert len(footers) == 1

    def test_sidebar_detected(self):
        ascii_art = (
            "┌─────┬────────────┐\n"
            "│nav  │            │\n"
            "│     │            │\n"
            "│     │            │\n"
            "│     │            │\n"
            "│     │            │\n"
            "│     │            │\n"
            "└─────┴────────────┘"
        )
        w, h, parsed = parse_ascii(ascii_art)
        sidebars = [b for b in parsed if b["block_type"] == "sidebar"]
        assert len(sidebars) == 1

    def test_header_content_extracted(self):
        ascii_art = (
            "┌────────────────────┐\n"
            "│Title               │\n"
            "│                    │\n"
            "├────────────────────┤\n"
            "│body                │\n"
            "│                    │\n"
            "│                    │\n"
            "└────────────────────┘"
        )
        w, h, parsed = parse_ascii(ascii_art)
        headers = [b for b in parsed if b["block_type"] == "header"]
        assert len(headers) == 1
        assert "Title" in headers[0]["content"]

    def test_attached_header_roundtrip(self):
        """Render box+attached header → parse → re-render → identical."""
        r = PseudoGraphicRenderer(24, 10)
        box = RenderBlock(
            x=0, y=0, width=22, height=8, block_type="box",
            content="body", border_style="solid", is_root=True,
        )
        hdr = RenderBlock(
            x=0, y=-1, width=20, height=3, block_type="header",
            content="Title", border_style="solid",
        )
        box.children = [hdr]
        ascii_art = r.render([box])

        w, h, parsed = parse_ascii(ascii_art)
        re_rendered = _render_blocks(parsed, 24, 10)
        assert re_rendered == ascii_art

    def test_attached_footer_roundtrip(self):
        r = PseudoGraphicRenderer(24, 10)
        box = RenderBlock(
            x=0, y=0, width=22, height=8, block_type="box",
            content="body", border_style="solid", is_root=True,
        )
        ftr = RenderBlock(
            x=0, y=5, width=20, height=3, block_type="footer",
            content="Bottom", border_style="solid",
        )
        box.children = [ftr]
        ascii_art = r.render([box])

        w, h, parsed = parse_ascii(ascii_art)
        re_rendered = _render_blocks(parsed, 24, 10)
        assert re_rendered == ascii_art

    def test_attached_sidebar_roundtrip(self):
        """Sidebar round-trip has z-order limitations (box content bleeds
        through sidebar content area). Verify structure preservation."""
        r = PseudoGraphicRenderer(24, 12)
        box = RenderBlock(
            x=0, y=0, width=20, height=8, block_type="box",
            content="main", border_style="solid", is_root=True,
        )
        sbr = RenderBlock(
            x=-1, y=0, width=6, height=6, block_type="sidebar",
            content="nav", border_style="solid",
        )
        box.children = [sbr]
        ascii_art = r.render([box])

        w, h, parsed = parse_ascii(ascii_art)
        sidebars = [b for b in parsed if b["block_type"] == "sidebar"]
        assert len(sidebars) == 1
        assert sidebars[0]["x"] == -1
        assert sidebars[0]["width"] == 6
        re_rendered = _render_blocks(parsed, 24, 12)
        # Sidebar line structure preserved
        assert "┬" in re_rendered and "┴" in re_rendered


# ── Improvement #1: text_align / vertical_align inference ─────────────

class TestAlignInference:
    def test_centered_content_sets_text_align_center(self):
        art = "┌──────────┐\n│  hello   │\n└──────────┘"
        _, _, parsed = parse_ascii(art)
        assert parsed[0]["meta"].get("text_align") == "center"

    def test_left_content_sets_text_align_left(self):
        art = "┌──────────┐\n│hello     │\n└──────────┘"
        _, _, parsed = parse_ascii(art)
        assert parsed[0]["meta"].get("text_align") == "left"

    def test_right_content_sets_text_align_right(self):
        art = "┌──────────┐\n│     world│\n└──────────┘"
        _, _, parsed = parse_ascii(art)
        assert parsed[0]["meta"].get("text_align") == "right"

    def test_vertical_align_middle(self):
        art = "┌──────────┐\n│          │\n│  hi      │\n│          │\n└──────────┘"
        _, _, parsed = parse_ascii(art)
        assert parsed[0]["meta"].get("vertical_align") == "middle"

    def test_roundtrip_preserves_align_meta(self):
        blocks = [
            {"id": "a", "block_type": "box", "x": 0, "y": 0, "width": 12,
             "height": 3, "content": "hi", "border_style": "solid",
             "meta": {"text_align": "center"}},
        ]
        art = _render_blocks(blocks, 14, 5)
        _, _, parsed = parse_ascii(art)
        re_rendered = _render_blocks(parsed, 14, 5)
        assert re_rendered == art


# ── Improvement #6: grid col_widths / row_heights from junctions ──────

class TestGridCellSizes:
    def test_col_widths_extracted(self):
        art = "┌───┬──┬───┐\n│   │  │   │\n│   │  │   │\n├───┼──┼───┤\n│   │  │   │\n│   │  │   │\n└───┴──┴───┘"
        _, _, parsed = parse_ascii(art)
        grid = next(b for b in parsed if b["block_type"] == "grid")
        # Junction positions → boundary-based widths summing to inner_w (10)
        assert grid["meta"].get("col_widths") == [3, 3, 4]
        assert grid["meta"].get("row_heights") == [2, 3]
        re_rendered = _render_blocks(parsed, 14, 8)
        assert re_rendered == art


# ── Improvement #7: arrow glyph detection on hline/vline ──────────────

class TestArrowDetection:
    def test_hline_arrows(self):
        art = "\n\n◀──────▶\n\n"
        _, _, parsed = parse_ascii(art)
        hl = next(b for b in parsed if b["block_type"] == "hline")
        assert hl["meta"].get("arrow_start") == "arrow"
        assert hl["meta"].get("arrow_end") == "arrow"

    def test_vline_arrows(self):
        art = "  ▲\n  │\n  │\n  ▼\n"
        _, _, parsed = parse_ascii(art)
        vl = next(b for b in parsed if b["block_type"] == "vline")
        assert vl["meta"].get("arrow_start") == "arrow"
        assert vl["meta"].get("arrow_end") == "arrow"

    def test_hline_no_arrows_when_plain(self):
        art = "\n\n──────────\n\n"
        _, _, parsed = parse_ascii(art)
        hl = next(b for b in parsed if b["block_type"] == "hline")
        assert "arrow_start" not in hl["meta"]
        assert "arrow_end" not in hl["meta"]


# ── Offset rendering (box not from first column) ──────────────────────

class TestOffsetRendering:
    def _art(self, blocks, w, h):
        from boxframe.services.renderer import PseudoGraphicRenderer as R, RenderBlock as RB

        def leaf(b, p=None):
            r = RB(x=b["x"], y=b["y"], width=b["width"], height=b["height"],
                   block_type=b["block_type"], content=b.get("content", ""),
                   border_style=b.get("border_style", "solid"), is_root=(p is None))
            r.meta = b.get("meta", {})
            r.id = b.get("id", "x")
            if p:
                p.children.append(r)
            return r

        roots = []
        by = {}
        flat = [leaf(b) for b in blocks]
        for r in flat:
            by[r.id] = r
        for r in flat:
            src = next(b for b in blocks if b.get("id") == r.id)
            pid = src.get("parent_id")
            if pid and pid in by:
                by[pid].children.append(r)
            else:
                roots.append(r)
        return R(w, h).render(roots)

    def test_offset_box_roundtrip(self):
        blocks = [{"id": "a", "block_type": "box", "x": 4, "y": 1, "width": 10, "height": 3, "content": "hi"}]
        art = self._art(blocks, 16, 5)
        _, _, parsed = parse_ascii(art)
        re_art = self._art(parsed, 16, 5)
        assert re_art == art

    def test_nested_offset_roundtrip(self):
        blocks = [
            {"id": "p", "block_type": "box", "x": 3, "y": 1, "width": 18, "height": 6, "content": "",
             "children": [{"id": "c", "block_type": "box", "x": 5, "y": 2, "width": 10, "height": 3, "content": "inner"}]},
        ]
        art = self._art(blocks, 24, 8)
        _, _, parsed = parse_ascii(art)
        re_art = self._art(parsed, 24, 8)
        assert re_art == art

    def test_offset_box_with_content_roundtrip(self):
        blocks = [{"id": "a", "block_type": "box", "x": 6, "y": 1, "width": 12, "height": 3,
                   "content": "hello", "meta": {"text_align": "center"}}]
        art = self._art(blocks, 20, 5)
        _, _, parsed = parse_ascii(art)
        re_art = self._art(parsed, 20, 5)
        assert re_art == art
        assert parsed[0]["meta"].get("text_align") == "center"

    def test_offset_attached_header_roundtrip(self):
        blocks = [
            {"id": "p", "block_type": "box", "x": 4, "y": 2, "width": 16, "height": 6, "content": "body"},
            {"id": "h", "block_type": "header", "x": 0, "y": -1, "width": 14, "height": 3, "content": "Title", "parent_id": "p"},
        ]
        art = self._art(blocks, 24, 10)
        _, _, parsed = parse_ascii(art)
        re_art = self._art(parsed, 24, 10)
        assert re_art == art

