"""Tests for the pseudo-graphic renderer."""

from boxframe.services.renderer import RenderBlock, PseudoGraphicRenderer


def _render(blocks_data: list[dict], width: int = 40, height: int = 12) -> str:
    return PseudoGraphicRenderer.render_simple(blocks_data, width, height)


def test_empty_layout():
    result = _render([], 40, 12)
    lines = result.strip().split("\n")
    assert len(lines) <= 12


def test_render_strips_trailing_empty_rows():
    """Trailing empty rows are not part of the art (clean exports/copies)."""
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 10, "height": 4,
        "content": "",
        "border_style": "solid",
    }], width=40, height=12)
    lines = result.split("\n")
    assert len(lines) == 4  # canvas is 40×12, the box ends at row 3
    assert not result.endswith("\n")


def test_render_empty_layout_is_empty_string():
    assert _render([], 40, 12) == ""


def test_single_box():
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 10, "height": 4,
        "content": "",
        "border_style": "solid",
    }])
    lines = result.split("\n")
    # Top border
    assert lines[0][0] == "┌"
    assert lines[0][9] == "┐"
    assert all(c == "─" for c in lines[0][1:9])
    # Middle row
    assert lines[1][0] == "│"
    assert lines[1][9] == "│"
    # Bottom border
    assert lines[3][0] == "└"
    assert lines[3][9] == "┘"
    assert all(c == "─" for c in lines[3][1:9])


def test_box_with_content():
    result = _render([{
        "block_type": "button",
        "x": 0, "y": 0,
        "width": 12, "height": 3,
        "content": "Submit",
        "border_style": "solid",
    }])
    lines = result.split("\n")
    # Content on second line
    assert "Submit" in lines[1]


def test_nested_blocks():
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 20, "height": 6,
        "content": "",
        "border_style": "solid",
        "children": [{
            "block_type": "text",
            "x": 1, "y": 1,
            "width": 8, "height": 1,
            "content": "Hello",
            "border_style": "none",
        }],
    }])
    lines = result.split("\n")
    assert lines[0][0] == "┌"
    # "Hello" should be inside the box
    assert "Hello" in lines[2]


def test_render_simple_deep_nesting():
    """render_simple recurses at arbitrary depth — a grandchild is drawn."""
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 24, "height": 10,
        "content": "",
        "border_style": "solid",
        "children": [{
            "block_type": "box",
            "x": 1, "y": 1,
            "width": 16, "height": 6,
            "content": "",
            "border_style": "solid",
            "children": [{
                "block_type": "text",
                "x": 1, "y": 1,
                "width": 6, "height": 1,
                "content": "Deep",
                "border_style": "none",
            }],
        }],
    }])
    lines = result.split("\n")
    # Child absolute position: (0+1+1, 0+1+1) = (2, 2); grandchild:
    # (2+1+1, 2+1+1) = (4, 4)
    assert "Deep" in lines[4]


def test_borderless_box_renders_children():
    """A borderless container renders its children: the child's border is
    drawn at the same 1-cell padding as inside a framed container."""
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 20, "height": 8,
        "content": "",
        "border_style": "none",
        "children": [{
            "block_type": "content",
            "x": 2, "y": 2,
            "width": 10, "height": 3,
            "content": "",
            "border_style": "solid",
        }],
    }])
    lines = result.split("\n")
    # Child absolute rect: (0+1+2, 0+1+2) = (3, 3), 10×3
    assert lines[3][3] == "┌"
    assert lines[3][12] == "┐"
    assert lines[5][3] == "└"
    assert lines[5][12] == "┘"
    # The lorem placeholder is drawn inside the child
    assert "lorem" in lines[4]
    # The borderless parent draws nothing of its own (rows 0–2 are empty)
    assert lines[0] == ""
    assert lines[1] == ""
    assert lines[2] == ""


def test_borderless_box_clips_children_to_inner_area():
    """A borderless container clips children to the same inner area as a
    framed one (1 cell inside the block's edge)."""
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 10, "height": 4,
        "content": "",
        "border_style": "none",
        "children": [{
            "block_type": "box",
            "x": 0, "y": 0,
            "width": 20, "height": 10,
            "content": "",
            "border_style": "solid",
        }],
    }])
    lines = result.split("\n")
    # Child absolute rect: (1, 1)–(21, 11); clipped to (1, 1)–(9, 3):
    # row 1 — "┌" + top border to the clip edge (no ┐), row 2 — "│" + the
    # child's [box] hint (cols 2–6), nothing at col 8 (right border
    # clipped away), the bottom border is clipped away too
    assert lines[1][1] == "┌"
    assert lines[1][8] == "─"
    assert len(lines[1]) == 9
    assert lines[2] == " │[box]"
    assert len(lines) == 3


def test_borderless_box_deep_nesting():
    """Borderless containers compose: every level keeps its 1-cell padding."""
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 24, "height": 10,
        "content": "",
        "border_style": "none",
        "children": [{
            "block_type": "box",
            "x": 1, "y": 1,
            "width": 16, "height": 6,
            "content": "",
            "border_style": "none",
            "children": [{
                "block_type": "text",
                "x": 1, "y": 1,
                "width": 6, "height": 1,
                "content": "Deep",
                "border_style": "none",
            }],
        }],
    }])
    lines = result.split("\n")
    # Grandchild absolute position: (0+1+1+1+1, 0+1+1+1+1) = (4, 4)
    assert "Deep" in lines[4]


def test_border_styles():
    corners = {
        "solid": ("┌", "┐"),
        "dashed": ("┌", "┐"),
        "dotted": ("┌", "┐"),
        "double": ("╔", "╗"),
    }
    for style in ["solid", "dashed", "dotted", "double"]:
        result = _render([{
            "block_type": "box",
            "x": 0, "y": 0,
            "width": 6, "height": 3,
            "content": "",
            "border_style": style,
        }])
        lines = result.split("\n")
        tl, tr = corners[style]
        assert lines[0][0] == tl
        assert lines[0][5] == tr


def test_no_border():
    result = _render([{
        "block_type": "text",
        "x": 2, "y": 2,
        "width": 10, "height": 2,
        "content": "Free text",
        "border_style": "none",
    }])
    lines = result.split("\n")
    assert "Free text" in lines[2]


def test_multiple_blocks():
    result = _render([
        {
            "block_type": "header",
            "x": 0, "y": 0,
            "width": 30, "height": 3,
            "content": "My App",
            "border_style": "solid",
        },
        {
            "block_type": "content",
            "x": 0, "y": 3,
            "width": 30, "height": 6,
            "content": "Main content area",
            "border_style": "solid",
        },
    ])
    lines = result.split("\n")
    assert "My App" in lines[1]
    assert "Main content area" in lines[4]


def test_grid_expansion():
    """Blocks extending beyond the layout bounds expand the canvas."""
    result = _render([{
        "block_type": "box",
        "x": 35, "y": 10,
        "width": 10, "height": 4,
        "content": "",
        "border_style": "solid",
    }], width=40, height=14)
    lines = result.split("\n")
    # Canvas is the 80×24 default floor — the full box is drawn, not clamped
    assert lines[10][35] == "┌"
    assert lines[10][44] == "┐"
    assert lines[13][35] == "└"
    assert lines[13][44] == "┘"


def test_render_keeps_layout_size_when_blocks_fit():
    """Canvas stays at the layout size when all blocks fit inside
    (layout size above the default floor)."""
    r = PseudoGraphicRenderer(100, 30)
    r.render([RenderBlock(
        x=0, y=0, width=10, height=3,
        block_type="box", content="", border_style="solid",
    )])
    assert len(r.grid) == 30
    assert len(r.grid[0]) == 100


def test_canvas_size_expands_for_blocks_outside_layout():
    inside = RenderBlock(
        x=0, y=0, width=10, height=3,
        block_type="box", content="", border_style="solid",
    )
    # Set dimensions below the default floor keep the floor
    assert PseudoGraphicRenderer.canvas_size([inside], 40, 12) == (80, 24)

    # A block past the floor expands the canvas
    outside = RenderBlock(
        x=75, y=20, width=10, height=5,
        block_type="box", content="", border_style="solid",
    )
    assert PseudoGraphicRenderer.canvas_size([outside], 40, 14) == (85, 25)


def test_canvas_size_counts_children():
    """Children are counted with their 1-cell container padding."""
    child = RenderBlock(
        x=5, y=0, width=10, height=2,
        block_type="text", content="hi", border_style="none",
    )
    parent = RenderBlock(
        x=70, y=0, width=10, height=10,
        block_type="box", content="", border_style="solid",
        children=[child],
    )
    # Child absolute x = 70 + 1 + 5 = 76, extends to 86 > 80
    assert PseudoGraphicRenderer.canvas_size([parent], 80, 24) == (86, 24)


def test_canvas_size_without_dimensions():
    """Unset layout dimensions (None) fall back to the default canvas (80×24)."""
    block = RenderBlock(
        x=5, y=2, width=10, height=3,
        block_type="box", content="", border_style="solid",
    )
    assert PseudoGraphicRenderer.canvas_size([block], None, None) == (80, 24)
    assert PseudoGraphicRenderer.canvas_size([], None, None) == (80, 24)
    # A set dimension smaller than the default keeps the default floor
    assert PseudoGraphicRenderer.canvas_size([block], 40, None) == (80, 24)
    # A set dimension larger than the default raises the floor for that axis
    assert PseudoGraphicRenderer.canvas_size([block], 100, None) == (100, 24)


def test_render_bounds_html():
    """Bounds overlay: a set width/height draws a line, unset draws nothing."""
    html = PseudoGraphicRenderer.render_bounds_html(40, 12, 12.0, 14.4, 16.0)
    assert 'class="layout-bounds layout-bounds--v"' in html
    assert 'class="layout-bounds layout-bounds--h"' in html
    # Vertical line at x=40: 16 + 40*12 = 496px; horizontal at y=12: 16 + 12*14.4
    assert "left:496px" in html
    assert "top:188.8px" in html

    assert PseudoGraphicRenderer.render_bounds_html(None, None) == ""
    assert "layout-bounds--v" not in PseudoGraphicRenderer.render_bounds_html(None, 12)
    assert "layout-bounds--h" not in PseudoGraphicRenderer.render_bounds_html(40, None)


def test_double_border():
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 6, "height": 3,
        "content": "",
        "border_style": "double",
    }])
    lines = result.split("\n")
    assert lines[0][0] == "╔"
    assert lines[0][5] == "╗"
    assert all(c == "═" for c in lines[0][1:5])


# ── Fill tests (tasks/0051, phase 2) ──────────────────────


def _fill_box(meta=None, border_style="solid", width=8, height=4, content=""):
    data = {
        "block_type": "box",
        "x": 0, "y": 0,
        "width": width, "height": height,
        "content": content,
        "border_style": border_style,
    }
    if meta is not None:
        data["meta"] = meta
    return [data]


def test_fill_char():
    from boxframe.services.renderer import fill_char
    assert fill_char("box", {"fill": "░"}) == "░"
    assert fill_char("image", {"fill": "█"}) == "█"
    assert fill_char("box", {"fill": " "}) == " "  # space is a valid fill
    assert fill_char("box", None) == ""
    assert fill_char("box", {}) == ""
    assert fill_char("box", {"fill": ""}) == ""
    assert fill_char("box", {"fill": "ab"}) == ""  # more than one cell
    assert fill_char("box", {"fill": 5}) == ""     # not a string
    # Every framed type is in the matrix (task 0073)
    for t in ["button", "input", "textarea", "text"]:
        assert fill_char(t, {"fill": "░"}) == "░"
    # Lines are not frames — not in the fill matrix
    for t in ["divider", "hline", "vline"]:
        assert fill_char(t, {"fill": "░"}) == ""


def test_fill_empty_box():
    """fill paints the content area; the [type] hint is suppressed."""
    result = _render(_fill_box({"fill": "░"}))
    lines = result.split("\n")
    assert lines[0] == "┌──────┐"
    assert lines[1] == "│░░░░░░│"
    assert lines[2] == "│░░░░░░│"
    assert lines[3] == "└──────┘"


def test_fill_suppresses_type_hint():
    result = _render(_fill_box({"fill": "█"}))
    assert "[box]" not in result


def test_fill_content_on_top():
    """Content is drawn over the fill (content wins)."""
    result = _render(_fill_box({"fill": "░"}, content="Hi"))
    lines = result.split("\n")
    assert lines[1] == "│Hi░░░░│"
    assert lines[2] == "│░░░░░░│"


def test_fill_wrapped_content():
    """Wrapped lines are each drawn over the fill. The wrap keeps the
    trailing space of the first line (spaces are formatting) — it is
    drawn over the fill like any content cell."""
    result = _render(_fill_box({"fill": "·"}, content="Hello World"))
    lines = result.split("\n")
    assert lines[1] == "│Hello │"  # trailing space overwrites the fill
    assert lines[2] == "│World·│"


def test_fill_no_border_fills_whole_area():
    """A block without a border fills its whole area."""
    result = _render(_fill_box({"fill": "▒"}, border_style="none", width=6, height=3))
    lines = result.split("\n")
    assert lines[0] == "▒▒▒▒▒▒"
    assert lines[1] == "▒▒▒▒▒▒"
    assert lines[2] == "▒▒▒▒▒▒"


def test_fill_ignored_for_lines():
    """fill applies only to framed types (matrix, task 0073): lines
    (divider/hline/vline) render identically with and without meta.fill."""
    cases = [
        {"block_type": "divider", "width": 10, "height": 1, "content": ""},
        {"block_type": "hline", "width": 10, "height": 1, "content": ""},
        {"block_type": "vline", "width": 1, "height": 5, "content": ""},
    ]
    for case in cases:
        base = {"x": 0, "y": 0, "border_style": "solid", "order": 0}
        plain = _render([dict(case, **base)])
        with_fill = _render([dict(case, **base, meta={"fill": "░"})])
        assert with_fill == plain, case["block_type"]


def test_fill_invalid_values():
    """Invalid meta.fill (multi-char, empty, non-string) → no fill."""
    plain = _render(_fill_box(None))
    for bad in ["ab", "", 5, None]:
        assert _render(_fill_box({"fill": bad})) == plain, bad


def test_fill_image_block():
    """image is in the fill matrix: the hint is suppressed, the area filled."""
    result = _render([{
        "block_type": "image",
        "x": 0, "y": 0,
        "width": 10, "height": 4,
        "content": "",
        "border_style": "solid",
        "meta": {"fill": "█"},
    }])
    lines = result.split("\n")
    assert lines[0] == "┌────────┐"
    assert lines[1] == "│████████│"
    assert lines[2] == "│████████│"
    assert lines[3] == "└────────┘"


def test_fill_input_block():
    """input is in the fill matrix (task 0073): the hint is suppressed,
    the content area filled."""
    result = _render([{
        "block_type": "input",
        "x": 0, "y": 0,
        "width": 10, "height": 3,
        "content": "",
        "border_style": "solid",
        "meta": {"fill": "░"},
    }])
    lines = result.split("\n")
    assert lines[0] == "┌────────┐"
    assert lines[1] == "│░░░░░░░░│"
    assert lines[2] == "└────────┘"
    assert "[input]" not in result


def test_fill_textarea_block():
    """textarea is in the fill matrix (task 0073): the hint is
    suppressed, the content area filled."""
    result = _render([{
        "block_type": "textarea",
        "x": 0, "y": 0,
        "width": 10, "height": 4,
        "content": "",
        "border_style": "solid",
        "meta": {"fill": "▒"},
    }])
    lines = result.split("\n")
    assert lines[0] == "┌────────┐"
    assert lines[1] == "│▒▒▒▒▒▒▒▒│"
    assert lines[2] == "│▒▒▒▒▒▒▒▒│"
    assert lines[3] == "└────────┘"
    assert "[textarea]" not in result


def test_fill_text_block():
    """text is in the fill matrix (task 0073): with a border the content
    area fills and the content is drawn on top; without a border the
    whole block fills."""
    result = _render([{
        "block_type": "text",
        "x": 0, "y": 0,
        "width": 8, "height": 3,
        "content": "Hi",
        "border_style": "solid",
        "meta": {"fill": "░"},
    }])
    lines = result.split("\n")
    assert lines[0] == "┌──────┐"
    assert lines[1] == "│Hi░░░░│"
    assert lines[2] == "└──────┘"
    result = _render([{
        "block_type": "text",
        "x": 0, "y": 0,
        "width": 6, "height": 2,
        "content": "",
        "border_style": "none",
        "meta": {"fill": "▓"},
    }])
    lines = result.split("\n")
    assert lines[0] == "▓▓▓▓▓▓"
    assert lines[1] == "▓▓▓▓▓▓"


def test_fill_button_block():
    """button is in the fill matrix (task 0073): the fill paints the
    inner area for every height form, the label is drawn on top
    (center/middle by default)."""
    # h=1: [label] — the row between the brackets fills (label centered:
    # 3 fill cells left, 4 right)
    result = _render([{
        "block_type": "button",
        "x": 0, "y": 0,
        "width": 12, "height": 1,
        "content": "Btn",
        "border_style": "solid",
        "meta": {"fill": "░"},
    }])
    assert result == "[░░░Btn░░░░]"
    # h=2: no top border — the single inner row fills, the bottom border
    # stays
    result = _render([{
        "block_type": "button",
        "x": 0, "y": 0,
        "width": 12, "height": 2,
        "content": "Btn",
        "border_style": "solid",
        "meta": {"fill": "░"},
    }])
    lines = result.split("\n")
    assert lines[0] == "│░░░Btn░░░░│"
    assert lines[1] == "└──────────┘"
    # h>=3: full box — the area between the borders fills
    result = _render([{
        "block_type": "button",
        "x": 0, "y": 0,
        "width": 12, "height": 4,
        "content": "Btn",
        "border_style": "solid",
        "meta": {"fill": "░"},
    }])
    lines = result.split("\n")
    assert lines[0] == "┌──────────┐"
    assert lines[1] == "│░░░Btn░░░░│"
    assert lines[2] == "│░░░░░░░░░░│"
    assert lines[3] == "└──────────┘"
    # border none: the whole block fills
    result = _render([{
        "block_type": "button",
        "x": 0, "y": 0,
        "width": 6, "height": 2,
        "content": "Hi",
        "border_style": "none",
        "meta": {"fill": "▒"},
    }])
    lines = result.split("\n")
    assert lines[0] == "▒▒Hi▒▒"
    assert lines[1] == "▒▒▒▒▒▒"


def test_fill_button_hide_text_keeps_fill():
    """meta.hide_text suppresses the button label but the fill stays."""
    result = _render([{
        "block_type": "button",
        "x": 0, "y": 0,
        "width": 10, "height": 3,
        "content": "Btn",
        "border_style": "solid",
        "meta": {"fill": "░", "hide_text": True},
    }])
    lines = result.split("\n")
    assert lines[0] == "┌────────┐"
    assert lines[1] == "│░░░░░░░░│"
    assert lines[2] == "└────────┘"
    assert "Btn" not in result


def test_fill_children_container():
    """A filled container: children are drawn on top of the fill."""
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 20, "height": 6,
        "content": "",
        "border_style": "solid",
        "meta": {"fill": "░"},
        "children": [{
            "block_type": "text",
            "x": 1, "y": 1,
            "width": 8, "height": 1,
            "content": "Hello",
            "border_style": "none",
        }],
    }])
    lines = result.split("\n")
    assert lines[0] == "┌" + "─" * 18 + "┐"
    assert lines[1] == "│" + "░" * 18 + "│"
    assert lines[2] == "│░Hello" + "░" * 12 + "│"
    assert lines[3] == "│" + "░" * 18 + "│"
    assert lines[4] == "│" + "░" * 18 + "│"
    assert lines[5] == "└" + "─" * 18 + "┘"


def test_fill_space_erases_block_below():
    """A space fill (meta.fill=" ") erases the block underneath — the
    'show through' case. Without a fill the lower block's content shows
    through the upper (empty) block; with a space fill the upper block's
    blank fill overwrites it (the grid is space-initialized, so writing a
    space overwrites whatever was drawn before)."""
    lower = {
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 12, "height": 3,
        "content": "ABCDEFGHIJ",
        "border_style": "solid",
        "order": 0,
    }
    # Upper block with no fill: the lower content shows through (the
    # upper [box] hint covers the first cells, the rest stays visible)
    show_through = _render([lower, dict(lower, content="", order=1)])
    assert "FGHIJ" in show_through

    # Upper block with a space fill: the lower content is erased
    result = _render([lower, dict(lower, content="", order=1,
                                  meta={"fill": " "})])
    lines = result.split("\n")
    assert lines[0] == "┌──────────┐"
    assert lines[1] == "│          │"  # 10 spaces — the lower content is erased
    assert lines[2] == "└──────────┘"
    assert "ABCDEFGHIJ" not in result


# ── Line block tests (hline / vline) ──────────────────────


def test_hline_solid():
    result = _render([{
        "block_type": "hline",
        "x": 2, "y": 3,
        "width": 8, "height": 1,
        "content": "",
        "border_style": "solid",
    }])
    lines = result.split("\n")
    assert lines[3][2:10] == "────────"


def test_hline_all_styles():
    chars = {"solid": "─", "dashed": "┄", "dotted": "┈", "double": "═"}
    for style, ch in chars.items():
        result = _render([{
            "block_type": "hline",
            "x": 0, "y": 0,
            "width": 5, "height": 1,
            "content": "",
            "border_style": style,
        }])
        assert result.split("\n")[0][:5] == ch * 5


def test_vline_solid():
    result = _render([{
        "block_type": "vline",
        "x": 4, "y": 1,
        "width": 1, "height": 4,
        "content": "",
        "border_style": "solid",
    }])
    lines = result.split("\n")
    for i in range(1, 5):
        assert lines[i][4] == "│"


def test_vline_all_styles():
    chars = {"solid": "│", "dashed": "┆", "dotted": "┊", "double": "║"}
    for style, ch in chars.items():
        result = _render([{
            "block_type": "vline",
            "x": 0, "y": 0,
            "width": 1, "height": 4,
            "content": "",
            "border_style": style,
        }])
        lines = result.split("\n")
        for i in range(4):
            assert lines[i][0] == ch


def test_line_none_is_invisible():
    result = _render([{
        "block_type": "hline",
        "x": 0, "y": 0,
        "width": 5, "height": 1,
        "content": "",
        "border_style": "none",
    }])
    assert result.strip() == ""


def test_line_ignores_content():
    result = _render([{
        "block_type": "hline",
        "x": 0, "y": 0,
        "width": 8, "height": 1,
        "content": "text",
        "border_style": "solid",
    }])
    assert result.split("\n")[0] == "────────"


def test_hline_beyond_layout():
    """An hline extending past the layout bounds is drawn in full."""
    result = _render([{
        "block_type": "hline",
        "x": 35, "y": 0,
        "width": 20, "height": 1,
        "content": "",
        "border_style": "solid",
    }], width=40, height=12)
    lines = result.split("\n")
    assert lines[0][35:] == "─" * 20  # canvas is the 80×24 default floor


# ── Line arrows (tasks/0051 phase 3) ──────────────────────


def test_arrow_glyph():
    from boxframe.services.renderer import arrow_glyph
    hline = {
        "arrow": ("◀", "▶"),
        "arrow-open": ("◁", "▷"),
        "diamond": ("◆", "◆"),
        "diamond-open": ("◇", "◇"),
        "circle": ("●", "●"),
        "circle-open": ("○", "○"),
    }
    vline = {
        "arrow": ("▲", "▼"),
        "arrow-open": ("△", "▽"),
        "diamond": ("◆", "◆"),
        "diamond-open": ("◇", "◇"),
        "circle": ("●", "●"),
        "circle-open": ("○", "○"),
    }
    for value, (start, end) in hline.items():
        assert arrow_glyph("hline", value, "start") == start
        assert arrow_glyph("hline", value, "end") == end
    for value, (start, end) in vline.items():
        assert arrow_glyph("vline", value, "start") == start
        assert arrow_glyph("vline", value, "end") == end
    # Absent / "none" / invalid → no arrow (the legacy "double" is invalid)
    for value in [None, "none", "", "foo", 5, "double"]:
        assert arrow_glyph("hline", value, "start") == ""
        assert arrow_glyph("vline", value, "end") == ""
    # Not a line type
    assert arrow_glyph("box", "arrow", "start") == ""


def test_hline_arrow_both_ends():
    result = _render([{
        "block_type": "hline",
        "x": 0, "y": 0,
        "width": 8, "height": 1,
        "content": "",
        "border_style": "solid",
        "meta": {"arrow_start": "arrow", "arrow_end": "arrow"},
    }])
    assert result.split("\n")[0][:8] == "◀──────▶"


def test_hline_all_arrow_shapes():
    shapes = {
        "arrow": "◀──────▶",
        "arrow-open": "◁──────▷",
        "diamond": "◆──────◆",
        "diamond-open": "◇──────◇",
        "circle": "●──────●",
        "circle-open": "○──────○",
    }
    for value, expected in shapes.items():
        result = _render([{
            "block_type": "hline",
            "x": 0, "y": 0,
            "width": 8, "height": 1,
            "content": "",
            "border_style": "solid",
            "meta": {"arrow_start": value, "arrow_end": value},
        }])
        assert result.split("\n")[0][:8] == expected, value


def test_hline_arrow_one_end():
    result = _render([{
        "block_type": "hline",
        "x": 0, "y": 0,
        "width": 8, "height": 1,
        "content": "",
        "border_style": "solid",
        "meta": {"arrow_end": "arrow"},
    }])
    assert result.split("\n")[0][:8] == "───────▶"


def test_vline_arrow_both_ends():
    result = _render([{
        "block_type": "vline",
        "x": 0, "y": 0,
        "width": 1, "height": 8,
        "content": "",
        "border_style": "solid",
        "meta": {"arrow_start": "arrow", "arrow_end": "arrow"},
    }])
    lines = result.split("\n")
    assert lines[0][0] == "▲"
    assert lines[7][0] == "▼"
    for i in range(1, 7):
        assert lines[i][0] == "│"


def test_vline_all_arrow_shapes():
    shapes = {
        "arrow": ("▲", "▼"),
        "arrow-open": ("△", "▽"),
        "diamond": ("◆", "◆"),
        "diamond-open": ("◇", "◇"),
        "circle": ("●", "●"),
        "circle-open": ("○", "○"),
    }
    for value, (top, bottom) in shapes.items():
        result = _render([{
            "block_type": "vline",
            "x": 0, "y": 0,
            "width": 1, "height": 8,
            "content": "",
            "border_style": "solid",
            "meta": {"arrow_start": value, "arrow_end": value},
        }])
        lines = result.split("\n")
        assert lines[0][0] == top, value
        assert lines[7][0] == bottom, value


def test_arrow_short_line_ignored():
    """A line shorter than 2 cells has no arrows."""
    result = _render([{
        "block_type": "hline",
        "x": 0, "y": 0,
        "width": 1, "height": 1,
        "content": "",
        "border_style": "solid",
        "meta": {"arrow_start": "arrow", "arrow_end": "arrow"},
    }])
    assert result.split("\n")[0][:1] == "─"


def test_arrow_two_cell_line():
    """A 2-cell line is exactly the two arrow cells."""
    result = _render([{
        "block_type": "hline",
        "x": 0, "y": 0,
        "width": 2, "height": 1,
        "content": "",
        "border_style": "solid",
        "meta": {"arrow_start": "arrow", "arrow_end": "arrow"},
    }])
    assert result.split("\n")[0][:2] == "◀▶"


def test_arrow_all_line_styles():
    chars = {"solid": "─", "dashed": "┄", "dotted": "┈", "double": "═"}
    for style, ch in chars.items():
        result = _render([{
            "block_type": "hline",
            "x": 0, "y": 0,
            "width": 5, "height": 1,
            "content": "",
            "border_style": style,
            "meta": {"arrow_start": "arrow", "arrow_end": "arrow"},
        }])
        assert result.split("\n")[0][:5] == "◀" + ch * 3 + "▶"


def test_arrow_ignored_for_other_types():
    """Arrows apply only to hline/vline: other blocks render identically
    with and without meta.arrow_*."""
    cases = [
        {"block_type": "box", "width": 10, "height": 3, "content": "x"},
        {"block_type": "button", "width": 10, "height": 1, "content": "B"},
        {"block_type": "text", "width": 10, "height": 2, "content": "t",
         "border_style": "none"},
    ]
    meta = {"arrow_start": "arrow", "arrow_end": "diamond"}
    for case in cases:
        base = {"x": 0, "y": 0, "border_style": "solid", "order": 0}
        plain = _render([dict(case, **base)])
        with_arrows = _render([dict(case, **base, meta=meta)])
        assert with_arrows == plain, case["block_type"]


def test_arrow_invalid_values():
    """Invalid meta.arrow_* (not one of the six shapes) → the line is
    unchanged (the legacy "double" is invalid)."""
    plain = _render([{
        "block_type": "hline",
        "x": 0, "y": 0,
        "width": 6, "height": 1,
        "content": "",
        "border_style": "solid",
    }])
    for bad in ["foo", "", 5, None, "ARROW", "double"]:
        assert _render([{
            "block_type": "hline",
            "x": 0, "y": 0,
            "width": 6, "height": 1,
            "content": "",
            "border_style": "solid",
            "meta": {"arrow_start": bad, "arrow_end": bad},
        }]) == plain, bad


# ── Text alignment (tasks/0051 phase 3) ───────────────────


def _align_box(meta: dict | None, content: str = "Hi",
               width: int = 10, height: int = 4) -> list[dict]:
    data = {
        "block_type": "box",
        "x": 0, "y": 0,
        "width": width, "height": height,
        "content": content,
        "border_style": "solid",
    }
    if meta is not None:
        data["meta"] = meta
    return [data]


def test_h_align_offset():
    from boxframe.services.renderer import h_align_offset
    assert h_align_offset(2, 8, "left") == 0
    assert h_align_offset(2, 8, None) == 0
    assert h_align_offset(2, 8, "center") == 3   # gap 6 → 3 left
    assert h_align_offset(1, 8, "center") == 3   # gap 7 → 3 left, 4 right
    assert h_align_offset(2, 8, "right") == 6
    assert h_align_offset(8, 8, "center") == 0   # fills the area
    assert h_align_offset(9, 8, "right") == 0    # overflow — not shifted


def test_v_align_offset():
    from boxframe.services.renderer import v_align_offset
    assert v_align_offset(1, 3, "top") == 0
    assert v_align_offset(1, 3, None) == 0
    assert v_align_offset(1, 3, "middle") == 1   # (3-1)//2
    assert v_align_offset(1, 4, "middle") == 1   # (4-1)//2 = 1
    assert v_align_offset(1, 3, "bottom") == 2
    assert v_align_offset(3, 3, "middle") == 0   # fills the area
    assert v_align_offset(5, 3, "bottom") == 0   # overflow — not shifted


def test_text_align_center():
    """Each wrapped line is centered inside the content area."""
    result = _render(_align_box({"text_align": "center"}))
    lines = result.split("\n")
    # content_w = 8, "Hi" (2) → offset 3
    assert lines[1] == "│   Hi   │"


def test_text_align_right():
    result = _render(_align_box({"text_align": "right"}))
    lines = result.split("\n")
    assert lines[1] == "│      Hi│"


def test_text_align_default_left_unchanged():
    """No meta / left — the current output (regression)."""
    plain = _render(_align_box(None))
    assert plain == _render(_align_box({"text_align": "left"}))
    lines = plain.split("\n")
    assert lines[1] == "│Hi      │"


def test_text_align_wrapped_lines():
    """Every wrapped line is aligned independently."""
    # content_w = 8: "Hello World" wraps to "Hello " (6) + "World" (5)
    result = _render(_align_box({"text_align": "right"}, content="Hello World"))
    lines = result.split("\n")
    assert lines[1] == "│  Hello │"  # "Hello " (6 cells) → offset 2
    assert lines[2] == "│   World│"  # "World" (5) → offset 3


def test_vertical_align_middle():
    result = _render(_align_box({"vertical_align": "middle"}, height=5))
    lines = result.split("\n")
    # content_h = 3, one line → offset 1
    assert lines[1] == "│        │"
    assert lines[2] == "│Hi      │"
    assert lines[3] == "│        │"


def test_vertical_align_bottom():
    result = _render(_align_box({"vertical_align": "bottom"}, height=5))
    lines = result.split("\n")
    # content_h = 3, one line → offset 2
    assert lines[1] == "│        │"
    assert lines[2] == "│        │"
    assert lines[3] == "│Hi      │"


def test_vertical_align_overflow_not_shifted():
    """More lines than content_h: the block is not shifted (top)."""
    # content_h = 2 (height 4), "a\nb\nc" → 3 lines, only 2 fit
    result = _render(_align_box({"vertical_align": "bottom"},
                                content="a\nb\nc", height=4))
    lines = result.split("\n")
    assert lines[1] == "│a       │"
    assert lines[2] == "│b       │"
    assert lines[3] == "└────────┘"


def test_alignment_with_fill():
    """Alignment offsets position the content over the fill; the fill
    stays in the cells the content does not cover."""
    result = _render(_align_box({"text_align": "center", "fill": "░"}))
    lines = result.split("\n")
    # "Hi" at offset 3 over the ░ fill
    assert lines[1] == "│░░░Hi░░░│"


def test_alignment_ignored_for_lines():
    """Alignment applies only to content blocks: lines render identically
    with and without meta.text_align / meta.vertical_align."""
    meta = {"text_align": "center", "vertical_align": "bottom"}
    for block_type, size in [("hline", {"width": 8, "height": 1}),
                             ("vline", {"width": 1, "height": 8})]:
        plain = _render([{"block_type": block_type, "x": 0, "y": 0, **size,
                          "content": "", "border_style": "solid", "order": 0}])
        with_align = _render([{"block_type": block_type, "x": 0, "y": 0, **size,
                               "content": "", "border_style": "solid", "order": 0,
                               "meta": meta}])
        assert with_align == plain, block_type


def test_button_text_align():
    """text_align positions the button label (the label is already
    vertically centered)."""
    for align, expected in [("left", "│Button      │"),
                            ("center", "│   Button   │"),
                            ("right", "│      Button│")]:
        result = _render([{
            "block_type": "button",
            "x": 0, "y": 0,
            "width": 14, "height": 2,
            "content": "Button",
            "border_style": "solid",
            "meta": {"text_align": align},
        }])
        assert result.split("\n")[0] == expected, align


# ── Hide text (meta.hide_text) ──────────────────────────────


def test_hide_text_box_content():
    """meta.hide_text suppresses the content — the border stays."""
    plain = _render(_align_box(None, content="Hi"))
    hidden = _render(_align_box({"hide_text": True}, content="Hi"))
    assert "Hi" not in hidden
    assert hidden == "┌────────┐\n│        │\n│        │\n└────────┘"
    # The border rows are identical to the visible render
    assert hidden.split("\n")[0] == plain.split("\n")[0]
    assert hidden.split("\n")[-1] == plain.split("\n")[-1]


def test_hide_text_box_hint():
    """meta.hide_text also suppresses the [type] hint (empty content)."""
    hidden = _render([{"block_type": "box", "x": 0, "y": 0, "width": 10,
                       "height": 4, "content": "", "border_style": "solid",
                       "meta": {"hide_text": True}}])
    assert "[box]" not in hidden
    assert hidden == "┌────────┐\n│        │\n│        │\n└────────┘"


def test_hide_text_false_and_absent_render_as_before():
    """hide_text absent or false — the content is drawn (backward
    compatibility)."""
    plain = _render(_align_box(None))
    false = _render(_align_box({"hide_text": False}))
    assert plain == false


def test_hide_text_fill_stays():
    """The fill is not text — it stays under hide_text."""
    result = _render(_align_box({"hide_text": True, "fill": "░"}))
    lines = result.split("\n")
    assert lines[1] == "│░░░░░░░░│"
    assert lines[2] == "│░░░░░░░░│"


def test_hide_text_content_placeholder():
    """The lorem placeholder is text — hide_text suppresses it."""
    blocks = [{"block_type": "content", "x": 0, "y": 0, "width": 12,
               "height": 3, "content": "", "border_style": "solid",
               "meta": {"hide_text": True}}]
    result = _render(blocks)
    assert result == "┌──────────┐\n│          │\n└──────────┘"


def test_hide_text_button_label():
    """The button label is suppressed — the frame stays."""
    result = _render([{
        "block_type": "button", "x": 0, "y": 0, "width": 16, "height": 3,
        "content": "Button", "border_style": "solid",
        "meta": {"hide_text": True},
    }])
    assert result == "┌──────────────┐\n│              │\n└──────────────┘"


def test_hide_text_button_h1():
    """h=1 button: [        ] — the brackets stay, the label goes."""
    result = _render([{
        "block_type": "button", "x": 0, "y": 0, "width": 10, "height": 1,
        "content": "Button", "border_style": "solid",
        "meta": {"hide_text": True},
    }])
    assert result == "[        ]"


def test_hide_text_divider_label():
    """The divider label is suppressed — the line stays."""
    result = _render([{
        "block_type": "divider", "x": 0, "y": 0, "width": 10, "height": 1,
        "content": "or", "border_style": "solid",
        "meta": {"hide_text": True},
    }])
    assert result == "──────────"


def test_hide_text_text_block():
    """A text block (no border by default) becomes empty."""
    result = _render([{
        "block_type": "text", "x": 0, "y": 0, "width": 10, "height": 2,
        "content": "Hi", "border_style": "none",
        "meta": {"hide_text": True},
    }])
    assert result == ""


# ── Button tests (tasks/0021-0030/0022-button.md, 0060) ─────


def _button(height: int, width: int = 16, content: str = "Button",
            border_style: str = "solid", meta: dict | None = None) -> list[dict]:
    return [{
        "block_type": "button",
        "x": 0, "y": 0,
        "width": width, "height": height,
        "content": content,
        "border_style": border_style,
        "meta": meta or {},
    }]


def test_button_height_1():
    result = _render(_button(1))
    assert result.split("\n")[0] == "[    Button    ]"


def test_button_height_2():
    result = _render(_button(2))
    lines = result.split("\n")
    assert lines[0] == "│    Button    │"
    assert lines[1] == "└──────────────┘"


def test_button_height_3():
    result = _render(_button(3))
    lines = result.split("\n")
    assert lines[0] == "┌──────────────┐"
    assert lines[1] == "│    Button    │"
    assert lines[2] == "└──────────────┘"


def test_button_height_4_label_upper_middle():
    result = _render(_button(4))
    lines = result.split("\n")
    assert lines[0] == "┌──────────────┐"
    assert lines[1] == "│    Button    │"
    assert lines[2] == "│              │"
    assert lines[3] == "└──────────────┘"


def test_button_height_5_label_centered():
    result = _render(_button(5))
    lines = result.split("\n")
    assert lines[0] == "┌──────────────┐"
    assert lines[1] == "│              │"
    assert lines[2] == "│    Button    │"
    assert lines[3] == "│              │"
    assert lines[4] == "└──────────────┘"


def test_button_border_styles():
    # h=2: side + bottom border use the style characters
    result = _render(_button(2, border_style="dashed"))
    lines = result.split("\n")
    assert lines[0] == "┆    Button    ┆"
    assert lines[1] == "└" + "┄" * 14 + "┘"

    # h=3: full box in the style
    result = _render(_button(3, border_style="double"))
    lines = result.split("\n")
    assert lines[0] == "╔══════════════╗"
    assert lines[1] == "║    Button    ║"
    assert lines[2] == "╚══════════════╝"

    # h=1: [label] for any style
    for style in ["solid", "dashed", "dotted", "double"]:
        result = _render(_button(1, border_style=style))
        assert result.split("\n")[0] == "[    Button    ]", style


def test_button_border_none():
    result = _render(_button(3, border_style="none"))
    lines = result.split("\n")
    assert lines[0] == ""
    assert lines[1] == "     Button"
    assert len(lines) == 2  # trailing empty rows are stripped


def test_button_label_word_wrapped():
    """The label is word-wrapped to the inner width; lines past the
    inner height are not drawn (manual resize smaller than the fit)."""
    result = _render(_button(3, width=10, content="A very long label"))
    lines = result.split("\n")
    # Inner 8×1: "A very " / "long " / "label" → only the first line
    assert lines[0] == "┌" + "─" * 8 + "┐"
    assert lines[1] == "│A very  │"
    assert lines[2] == "└" + "─" * 8 + "┘"


def test_button_multiline():
    """Explicit newlines are kept: each line on its row, centered."""
    result = _render(_button(4, width=7, content="hi\nthere"))
    lines = result.split("\n")
    assert lines[0] == "┌─────┐"
    assert lines[1] == "│ hi  │"
    assert lines[2] == "│there│"
    assert lines[3] == "└─────┘"


def test_button_multiline_h1_clips_to_first_line():
    result = _render(_button(1, width=12, content="a\nb"))
    assert result.split("\n")[0] == "[    a     ]"


def test_button_multiline_h2_manual_form():
    """The manual h=2 form (no top border) keeps one inner row."""
    result = _render(_button(2, content="Line1\nLine2"))
    lines = result.split("\n")
    assert lines[0] == "│    Line1     │"
    assert lines[1] == "└──────────────┘"
    assert "Line2" not in result


def test_button_vertical_align():
    """vertical_align shifts the line block inside the inner height
    (default middle)."""
    for valign, hi_row, there_row in [
        ("top", 1, 2),
        ("middle", 2, 3),
        ("bottom", 3, 4),
    ]:
        result = _render(_button(
            6, width=7, content="hi\nthere",
            meta={"vertical_align": valign},
        ))
        lines = result.split("\n")
        assert lines[hi_row] == "│ hi  │", valign
        assert lines[there_row] == "│there│", valign


def test_button_text_align_multiline():
    """text_align aligns each line (default center)."""
    for align, hi, there in [
        ("left", "│hi   │", "│there│"),
        ("center", "│ hi  │", "│there│"),
        ("right", "│   hi│", "│there│"),
    ]:
        result = _render(_button(
            4, width=7, content="hi\nthere",
            meta={"text_align": align},
        ))
        lines = result.split("\n")
        assert lines[1] == hi, align
        assert lines[2] == there, align


def test_button_border_none_multiline():
    result = _render(_button(2, width=5, content="hi\nthere",
                             border_style="none"))
    lines = result.split("\n")
    assert lines[0] == " hi"  # rstripped
    assert lines[1] == "there"


def test_button_empty_content():
    result = _render(_button(3, content=""))
    lines = result.split("\n")
    assert lines[0] == "┌──────────────┐"
    assert lines[1] == "│              │"
    assert lines[2] == "└──────────────┘"


def test_button_empty_content_h1():
    """An empty framed button keeps the canonical h=1 form."""
    result = _render(_button(1, width=3, content=""))
    assert result.split("\n")[0] == "[ ]"


# ── button_block_size tests (task 0060) ───────────────────


def test_button_block_size_unit():
    """Fit size: 1 line → [label] (h=1), N>=2 lines → full box (h=N+2),
    none → the text's extent."""
    from boxframe.services.renderer import button_block_size

    assert button_block_size("", "solid") == (3, 1)
    assert button_block_size("Button", "solid") == (8, 1)
    assert button_block_size("a", "solid") == (3, 1)
    assert button_block_size("a\nb", "solid") == (3, 4)
    assert button_block_size("hi\nthere", "solid") == (7, 4)
    assert button_block_size("a\n", "solid") == (3, 4)
    assert button_block_size("hi\nthere", "dashed") == (7, 4)
    assert button_block_size("", "none") == (1, 1)
    assert button_block_size("hi", "none") == (2, 1)
    assert button_block_size("a\nbb", "none") == (2, 2)


# ── Word wrap tests ───────────────────────────────────────


def test_wrap_text_unit():
    """_wrap_text wraps by words, preserves newlines, hard-splits long words."""
    r = PseudoGraphicRenderer(10, 5)
    assert r._wrap_text("hello world", 5) == ["hello", "world"]
    assert r._wrap_text("hello", 10) == ["hello"]
    assert r._wrap_text("a b c", 1) == ["a", "b", "c"]
    assert r._wrap_text("ab\ncd", 3) == ["ab", "cd"]
    assert r._wrap_text("abcdefgh", 3) == ["abc", "def", "gh"]
    assert r._wrap_text("", 5) == [""]


def test_wrap_text_preserves_spaces():
    """Runs of spaces are formatting — kept verbatim, dropped only on wrap."""
    r = PseudoGraphicRenderer(10, 5)
    # Spaces kept when the line fits
    assert r._wrap_text("hello    world", 20) == ["hello    world"]
    # Leading spaces kept
    assert r._wrap_text("  hello", 10) == ["  hello"]
    # Space run that doesn't fit is dropped when the word wraps
    assert r._wrap_text("a   b", 2) == ["a", "b"]
    # Explicit newlines still separate lines with their own spacing
    assert r._wrap_text("a  b\nc  d", 10) == ["a  b", "c  d"]


# ── Text autosize tests ───────────────────────────────────


def test_text_block_size_no_border():
    """Without a border the fit size is the content's extent (min 1×1)."""
    from boxframe.services.renderer import text_block_size
    assert text_block_size("", "none") == (1, 1)
    assert text_block_size("hi", "none") == (2, 1)
    assert text_block_size("hello\nworld", "none") == (5, 2)
    # The longest line sets the width, every explicit line sets a row
    assert text_block_size("ab\ncdef", "none") == (4, 2)
    # A trailing newline adds an empty line
    assert text_block_size("a\n", "none") == (1, 2)


def test_text_block_size_with_border():
    """A border (any style except none) adds one cell on each side."""
    from boxframe.services.renderer import text_block_size
    assert text_block_size("", "solid") == (2, 3)
    assert text_block_size("hi", "solid") == (4, 3)
    assert text_block_size("hi", "double") == (4, 3)
    assert text_block_size("hello\nworld", "dashed") == (7, 4)


def test_word_wrap_in_border():
    """Long content wraps by words inside the frame instead of truncating."""
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 12, "height": 4,
        "content": "Hello world foo",
        "border_style": "solid",
    }])
    lines = result.split("\n")
    # Content width = 10: "Hello" + " world" = 11 > 10 → wrap
    assert "Hello" in lines[1]
    assert "world foo" in lines[2]
    # Border intact on all content rows
    assert lines[1][0] == "│" and lines[1][11] == "│"
    assert lines[2][0] == "│" and lines[2][11] == "│"


def test_word_wrap_hard_split_long_word():
    """Words longer than the content width are split character by character."""
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 8, "height": 4,
        "content": "abcdefgh",
        "border_style": "solid",
    }])
    lines = result.split("\n")
    # Content width = 6: "abcdef" / "gh"
    assert "abcdef" in lines[1]
    assert "gh" in lines[2]


def test_word_wrap_preserves_explicit_newlines():
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 12, "height": 5,
        "content": "one two\nthree four",
        "border_style": "solid",
    }])
    lines = result.split("\n")
    # Each explicit line fits (7 and 10 ≤ 10) — no extra wrapping
    assert "one two" in lines[1]
    assert "three four" in lines[2]


def test_word_wrap_clipped_by_height():
    """Wrapped lines beyond the content height are not drawn."""
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 8, "height": 3,
        "content": "aa bb cc dd",
        "border_style": "solid",
    }])
    lines = result.split("\n")
    # Content height = 1: only the first wrapped line fits
    assert "aa bb" in lines[1]
    assert "cc" not in lines[1]
    # Bottom border intact
    assert lines[2][0] == "└" and lines[2][7] == "┘"


def test_word_wrap_no_border():
    """Borderless blocks wrap by their own width."""
    result = _render([{
        "block_type": "text",
        "x": 0, "y": 0,
        "width": 8, "height": 3,
        "content": "hello world",
        "border_style": "none",
    }])
    lines = result.split("\n")
    assert "hello" in lines[0]
    assert "world" in lines[1]


def test_word_wrap_preserves_spaces_in_render():
    """Runs of spaces are formatting — kept verbatim when the line fits."""
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 20, "height": 3,
        "content": "Name        Price",
        "border_style": "solid",
    }])
    lines = result.split("\n")
    # Content width = 18: "Name        Price" (17) fits on one line
    assert "Name        Price" in lines[1]


def test_word_wrap_drops_gap_on_wrap():
    """A space run that doesn't fit is dropped when the word wraps."""
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 10, "height": 4,
        "content": "Name        Price",
        "border_style": "solid",
    }])
    lines = result.split("\n")
    # Content width = 8: "Name" + 8 spaces = 12 > 8 → gap dropped
    assert "Name" in lines[1]
    assert "Price" in lines[2]


# ── Divider tests (variant E, tasks/0003) ─────────────────


def _divider_block(content="", width=20, height=1, meta=None,
                   border_style="solid", x=0, y=0):
    data = {
        "block_type": "divider",
        "x": x, "y": y,
        "width": width, "height": height,
        "content": content,
        "border_style": border_style,
    }
    if meta is not None:
        data["meta"] = meta
    return [data]


def test_divider_fit_size():
    """Grow-only fit: the size grows to fit the content, never shrinks
    (unlike text_block_size, which is an exact fit)."""
    from boxframe.services.renderer import divider_fit_size
    # Empty content — one empty line, the size is kept
    assert divider_fit_size("", 20, 1) == (20, 1)
    # Height grows to the line count
    assert divider_fit_size("a\nbb\nccc", 20, 1) == (20, 3)
    # Width grows to the longest line
    assert divider_fit_size("a\nbb\nccc", 2, 3) == (3, 3)
    # Stored width larger than the longest line — no shrink
    assert divider_fit_size("a\nbb\nccc", 4, 3) == (4, 3)
    # Smaller content (down to empty) — no shrink
    assert divider_fit_size("a", 20, 3) == (20, 3)
    assert divider_fit_size("", 20, 3) == (20, 3)
    # A trailing newline adds an empty line
    assert divider_fit_size("a\n", 20, 1) == (20, 2)


def test_divider_empty_is_lines():
    """Empty content: a line on every row (old 20×3 → 3 parallel lines)."""
    result = _render(_divider_block(width=20, height=3))
    lines = result.split("\n")
    for i in range(3):
        assert lines[i][:20] == "─" * 20


def test_divider_label_centered_by_default():
    """The label is centered by default (meta.text_align absent)."""
    result = _render(_divider_block(content="or"))
    assert result.split("\n")[0][:20] == "─" * 9 + "or" + "─" * 9


def test_divider_multiline_label():
    """Each content line is drawn over its row, as-is (no wrap, no
    collapse), each line aligned independently."""
    result = _render(_divider_block(content="a\nbb\nccc", height=3))
    lines = result.split("\n")
    assert lines[0][:20] == "─" * 9 + "a" + "─" * 10
    assert lines[1][:20] == "─" * 9 + "bb" + "─" * 9
    assert lines[2][:20] == "─" * 8 + "ccc" + "─" * 9


def test_divider_spaces_spread_line():
    """The label's own spaces spread the line (spaces matter in
    pseudo-graphics)."""
    result = _render(_divider_block(content="  a  \n  bb  \n  ccc  ", height=3))
    lines = result.split("\n")
    assert lines[0][:20] == "─" * 7 + "  a  " + "─" * 8
    assert lines[1][:20] == "─" * 7 + "  bb  " + "─" * 7
    assert lines[2][:20] == "─" * 6 + "  ccc  " + "─" * 7


def test_divider_alignment():
    """meta.text_align aligns every line (left/right)."""
    result = _render(_divider_block(
        content="a\nbb\nccc", height=3, meta={"text_align": "left"}))
    lines = result.split("\n")
    assert lines[0][:20] == "a" + "─" * 19
    assert lines[1][:20] == "bb" + "─" * 18
    assert lines[2][:20] == "ccc" + "─" * 17

    result = _render(_divider_block(
        content="a\nbb\nccc", height=3, meta={"text_align": "right"}))
    lines = result.split("\n")
    assert lines[0][:20] == "─" * 19 + "a"
    assert lines[1][:20] == "─" * 18 + "bb"
    assert lines[2][:20] == "─" * 17 + "ccc"


def test_divider_vertical_align_default_middle():
    """The label block is vertically centered by default
    (meta.vertical_align absent — unlike box, whose default is top)."""
    result = _render(_divider_block(content="or", height=3))
    lines = result.split("\n")
    assert lines[0][:20] == "─" * 20
    assert lines[1][:20] == "─" * 9 + "or" + "─" * 9
    assert lines[2][:20] == "─" * 20


def test_divider_vertical_align_top():
    result = _render(_divider_block(
        content="or", height=3, meta={"vertical_align": "top"}))
    lines = result.split("\n")
    assert lines[0][:20] == "─" * 9 + "or" + "─" * 9
    assert lines[1][:20] == "─" * 20
    assert lines[2][:20] == "─" * 20


def test_divider_vertical_align_bottom():
    result = _render(_divider_block(
        content="or", height=3, meta={"vertical_align": "bottom"}))
    lines = result.split("\n")
    assert lines[0][:20] == "─" * 20
    assert lines[1][:20] == "─" * 20
    assert lines[2][:20] == "─" * 9 + "or" + "─" * 9


def test_divider_vertical_align_multiline():
    """A multiline label: the whole line block is shifted (middle — the
    extra row goes to the bottom)."""
    result = _render(_divider_block(
        content="a\nbb", height=5, meta={"vertical_align": "middle"}))
    lines = result.split("\n")
    # v_off = (5-2)//2 = 1
    assert lines[0][:20] == "─" * 20
    assert lines[1][:20] == "─" * 9 + "a" + "─" * 10
    assert lines[2][:20] == "─" * 9 + "bb" + "─" * 9
    assert lines[3][:20] == "─" * 20
    assert lines[4][:20] == "─" * 20


def test_divider_vertical_align_overflow_not_shifted():
    """Content taller than the block: no shift, the tail is clipped
    (same rule as box)."""
    result = _render(_divider_block(
        content="a\nbb\nccc\ndddd", height=2, meta={"vertical_align": "bottom"}))
    lines = result.split("\n")
    assert lines[0][:20] == "─" * 9 + "a" + "─" * 10
    assert lines[1][:20] == "─" * 9 + "bb" + "─" * 9
    assert "ccc" not in result
    assert "dddd" not in result


def test_divider_truncates_to_width():
    """A line longer than the stored width is truncated (no word wrap)."""
    result = _render(_divider_block(content="abcdefghij", width=8))
    assert result.split("\n")[0][:8] == "abcdefgh"


def test_divider_more_lines_than_height():
    """Content lines beyond the stored height are not drawn."""
    result = _render(_divider_block(content="a\nbb\nccc\ndddd", height=2))
    lines = result.split("\n")
    assert lines[0][:20] == "─" * 9 + "a" + "─" * 10
    assert lines[1][:20] == "─" * 9 + "bb" + "─" * 9
    assert "ccc" not in result
    assert "dddd" not in result


def test_divider_all_styles():
    chars = {"solid": "─", "dashed": "┄", "dotted": "┈", "double": "═"}
    for style, ch in chars.items():
        result = _render(_divider_block(
            content="x", height=2, border_style=style))
        lines = result.split("\n")
        assert lines[0][:20] == ch * 9 + "x" + ch * 10
        assert lines[1][:20] == ch * 20


def test_divider_none_line_invisible():
    """border_style none: the line is invisible, the label is drawn."""
    result = _render(_divider_block(content="or", border_style="none"))
    assert result.split("\n")[0] == "         or"


def test_divider_ignores_children():
    """Children are not drawn (a line is an atomic element)."""
    blocks = [{
        "block_type": "divider",
        "x": 0, "y": 0,
        "width": 20, "height": 3,
        "content": "",
        "border_style": "solid",
        "children": [{
            "block_type": "text", "x": 1, "y": 1, "width": 8, "height": 1,
            "content": "child", "border_style": "none", "order": 0,
        }],
    }]
    result = _render(blocks)
    assert "child" not in result
    lines = result.split("\n")
    assert len(lines) == 3
    for i in range(3):
        assert lines[i][:20] == "─" * 20


def test_divider_ignores_arrows_and_fill():
    """Arrows and fill do not apply to dividers."""
    base = _divider_block(content="or")[0]
    plain = _render([base])
    with_meta = _render([{
        **base,
        "meta": {"arrow_start": "arrow", "arrow_end": "diamond",
                 "fill": "░"},
    }])
    assert with_meta == plain


def test_divider_in_container():
    """A divider as a child is clipped to the container's inner area."""
    blocks = [{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 12, "height": 6,
        "content": "",
        "border_style": "solid",
        "children": [{
            "block_type": "divider", "x": 0, "y": 1, "width": 10, "height": 2,
            "content": "wide", "border_style": "solid", "order": 0,
        }],
    }]
    result = _render(blocks)
    lines = result.split("\n")
    assert lines[2] == "│───wide───│"
    assert lines[3] == "│──────────│"


# ── HTML preview tests ────────────────────────────────────


def test_render_block_to_html_preview():
    rb = RenderBlock(
        x=2, y=1, width=10, height=3,
        block_type="box", content="", border_style="solid",
    )
    html = rb.to_html_preview("block-123")
    assert 'data-block-id="block-123"' in html
    assert 'class="block-preview"' in html
    assert 'class="resize-handle"' in html
    # Default char_width_px=12, char_height_px=14.4, padding_offset=16
    assert "left:40px" in html  # 16 + 2*12
    assert "top:30.4px" in html  # 16 + 1*14.4
    assert "width:120px" in html
    assert "height:43.2px" in html


def test_render_block_to_html_preview_no_border():
    rb = RenderBlock(
        x=0, y=0, width=5, height=2,
        block_type="text", content="hello", border_style="none",
    )
    html = rb.to_html_preview("block-456")
    assert 'data-block-id="block-456"' in html
    assert 'class="resize-handle"' in html


def test_render_html_preview_single_block():
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "b1",
        "x": 0, "y": 0,
        "width": 20, "height": 3,
        "block_type": "box",
        "content": "Header",
        "border_style": "solid",
    }])
    assert 'data-block-id="b1"' in html
    assert 'class="block-preview"' in html
    assert 'class="resize-handle"' in html
    # Default char_width_px=12, padding_offset=16 → left:16px, width:240px
    assert "left:16px" in html
    assert "width:240px" in html


def test_render_html_preview_with_children():
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "parent",
        "x": 0, "y": 0,
        "width": 30, "height": 10,
        "block_type": "box",
        "content": "",
        "border_style": "solid",
        "children": [{
            "id": "child-1",
            "x": 1, "y": 1,
            "width": 10, "height": 2,
            "block_type": "button",
            "content": "Click",
            "border_style": "dashed",
        }],
    }])
    # Both parent and child should have resize handles
    assert 'data-block-id="parent"' in html
    assert 'data-block-id="child-1"' in html
    # Count resize handles — should be 2
    assert html.count('class="resize-handle"') == 2


def _opening_tag(html: str, block_id: str) -> str:
    """Return the opening ``<div ...>`` tag for the block with the given id."""
    idx = html.index(f'data-block-id="{block_id}"')
    start = html.rindex("<div", 0, idx)
    end = html.index(">", idx) + 1
    return html[start:end]


def test_render_html_preview_child_nested_in_parent():
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "parent", "x": 0, "y": 0, "width": 30, "height": 10,
        "block_type": "box", "content": "", "border_style": "solid",
        "children": [{
            "id": "child-1", "x": 1, "y": 1, "width": 10, "height": 2,
            "block_type": "button", "content": "Click", "border_style": "dashed",
        }],
    }])
    parent_tag = _opening_tag(html, "parent")
    child_tag = _opening_tag(html, "child-1")
    # The clip lives on a .block-clip wrapper inside the parent (NOT on
    # .block-preview itself, so the parent's outline is not clipped);
    # the child has no clip wrapper of its own
    assert "overflow:hidden" not in parent_tag
    assert html.index('class="block-clip"') > html.index('data-block-id="parent"')
    assert html.index('class="block-clip"') < html.index('data-block-id="child-1"')
    assert "overflow:hidden" not in child_tag
    # The child is nested inside the parent: the parent's tag opens first
    assert html.index('data-block-id="parent"') < html.index('data-block-id="child-1"')


def test_render_html_preview_child_positioned_relative_to_parent():
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "parent", "x": 0, "y": 0, "width": 30, "height": 10,
        "block_type": "box", "content": "", "border_style": "solid",
        "children": [{
            "id": "child-1", "x": 1, "y": 1, "width": 10, "height": 2,
            "block_type": "button", "content": "Click", "border_style": "dashed",
        }],
    }])
    child_tag = _opening_tag(html, "child-1")
    # Child positioned relative to the parent: 1-cell padding + relative grid
    # (1+1)*12 = 24px, (1+1)*14.4 = 28.8px — NOT 16 + 1*12 = 28px (flattened)
    assert "left:24px" in child_tag
    assert "top:28.8px" in child_tag


def test_render_html_preview_box_in_box():
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "outer", "x": 0, "y": 0, "width": 40, "height": 12,
        "block_type": "box", "content": "", "border_style": "solid",
        "children": [{
            "id": "inner", "x": 2, "y": 2, "width": 20, "height": 6,
            "block_type": "box", "content": "", "border_style": "dashed",
            "children": [{
                "id": "leaf", "x": 1, "y": 1, "width": 8, "height": 2,
                "block_type": "text", "content": "hi", "border_style": "none",
            }],
        }],
    }])
    outer_tag = _opening_tag(html, "outer")
    inner_tag = _opening_tag(html, "inner")
    leaf_tag = _opening_tag(html, "leaf")
    # Both containers wrap their children in .block-clip; no block preview
    # itself carries overflow (the clip lives on the wrapper)
    assert "overflow:hidden" not in outer_tag
    assert "overflow:hidden" not in inner_tag
    assert "overflow:hidden" not in leaf_tag
    assert html.count('class="block-clip"') == 2
    # Nesting order: outer < inner < leaf
    assert html.index('data-block-id="outer"') < html.index('data-block-id="inner"')
    assert html.index('data-block-id="inner"') < html.index('data-block-id="leaf"')
    # inner positioned relative to outer: (1+2)*12=36px, (1+2)*14.4=43.2px
    assert "left:36px" in inner_tag
    assert "top:43.2px" in inner_tag
    # leaf positioned relative to inner: (1+1)*12=24px, (1+1)*14.4=28.8px
    assert "left:24px" in leaf_tag
    assert "top:28.8px" in leaf_tag


def test_render_html_preview_child_bigger_than_parent():
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "parent", "x": 0, "y": 0, "width": 10, "height": 4,
        "block_type": "box", "content": "", "border_style": "solid",
        "children": [{
            "id": "big", "x": 2, "y": 1, "width": 30, "height": 10,
            "block_type": "box", "content": "", "border_style": "dashed",
        }],
    }])
    parent_tag = _opening_tag(html, "parent")
    big_tag = _opening_tag(html, "big")
    # The oversized child is still nested and clipped by the parent's
    # .block-clip wrapper
    assert "overflow:hidden" not in parent_tag
    assert 'class="block-clip"' in html
    assert html.index('data-block-id="parent"') < html.index('data-block-id="big"')
    # The child keeps its full size — clipping is visual (.block-clip)
    assert "width:360px" in big_tag   # 30*12
    assert "height:144px" in big_tag  # 10*14.4


def test_render_html_preview_dashed_border():
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "b1",
        "x": 0, "y": 0,
        "width": 10, "height": 4,
        "block_type": "box",
        "content": "",
        "border_style": "dashed",
    }])
    assert 'class="block-border block-border--dashed"' in html


def test_render_html_preview_double_border():
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "b1",
        "x": 0, "y": 0,
        "width": 10, "height": 4,
        "block_type": "box",
        "content": "",
        "border_style": "double",
    }])
    assert 'class="block-border block-border--double"' in html


def test_render_html_preview_hline():
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "l1",
        "x": 0, "y": 0,
        "width": 10, "height": 1,
        "block_type": "hline",
        "content": "",
        "border_style": "dashed",
    }])
    assert 'data-block-id="l1"' in html
    assert 'class="block-line block-line--h block-line--dashed"' in html


def test_render_html_preview_vline():
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "l2",
        "x": 0, "y": 0,
        "width": 1, "height": 4,
        "block_type": "vline",
        "content": "",
        "border_style": "double",
    }])
    assert 'class="block-line block-line--v block-line--double"' in html


def test_render_html_preview_line_none():
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "l3",
        "x": 0, "y": 0,
        "width": 10, "height": 1,
        "block_type": "hline",
        "content": "",
        "border_style": "none",
    }])
    assert 'class="block-line block-line--h block-line--none"' in html


def test_render_html_preview_divider_empty():
    """Empty content: one full-width segment per row."""
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "d1",
        "x": 0, "y": 0,
        "width": 10, "height": 3,
        "block_type": "divider",
        "content": "",
        "border_style": "solid",
    }])
    assert html.count('class="block-line block-line--h block-line--seg') == 3
    # Row centers: 7.2 / 21.6 / 36 px (char_height_px=14.4)
    assert 'style="top:7.2px;left:0px;width:120px;"' in html
    assert 'style="top:21.6px;left:0px;width:120px;"' in html
    assert 'style="top:36px;left:0px;width:120px;"' in html


def test_render_html_preview_divider_segments():
    """A labeled row: up to two segments around the label (the overlay
    sits above the ASCII layer and must not cross the text)."""
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "d2",
        "x": 0, "y": 0,
        "width": 20, "height": 2,
        "block_type": "divider",
        "content": "or\n",
        "border_style": "dashed",
    }])
    assert 'block-line--seg block-line--dashed' in html
    # "or" centered in 20: offset 9 → left segment 9 cells (108px),
    # right segment 9 cells (108px) at left 11*12=132px
    assert 'style="top:7.2px;left:0px;width:108px;"' in html
    assert 'style="top:7.2px;left:132px;width:108px;"' in html
    # The empty second line — one full-width segment
    assert 'style="top:21.6px;left:0px;width:240px;"' in html
    assert html.count('block-line--seg') == 3


def test_render_html_preview_divider_label_fills_row():
    """A label that fills the row: no segments (the text covers it)."""
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "d3",
        "x": 0, "y": 0,
        "width": 4, "height": 1,
        "block_type": "divider",
        "content": "abcd",
        "border_style": "solid",
    }])
    assert "block-line--seg" not in html


def test_render_html_preview_divider_vertical_align():
    """The segments follow the vertical shift of the label block
    (default middle — the label sits on the middle row)."""
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "d4",
        "x": 0, "y": 0,
        "width": 20, "height": 3,
        "block_type": "divider",
        "content": "or",
        "border_style": "solid",
    }])
    # "or" centered in 20: offset 9 → 9-cell segments (108px) at 0 and
    # 132px on the middle row (center 21.6px); rows 0 and 2 are full-width
    assert 'style="top:7.2px;left:0px;width:240px;"' in html
    assert 'style="top:21.6px;left:0px;width:108px;"' in html
    assert 'style="top:21.6px;left:132px;width:108px;"' in html
    assert 'style="top:36px;left:0px;width:240px;"' in html
    assert html.count('block-line--seg') == 4

    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "d5",
        "x": 0, "y": 0,
        "width": 20, "height": 3,
        "block_type": "divider",
        "content": "or",
        "border_style": "solid",
        "meta": {"vertical_align": "top"},
    }])
    # top: the label sits on row 0 (center 7.2px)
    assert 'style="top:7.2px;left:0px;width:108px;"' in html
    assert 'style="top:7.2px;left:132px;width:108px;"' in html
    assert 'style="top:21.6px;left:0px;width:240px;"' in html
    assert 'style="top:36px;left:0px;width:240px;"' in html


def test_render_html_preview_border_none():
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "b1",
        "x": 0, "y": 0,
        "width": 10, "height": 4,
        "block_type": "box",
        "content": "",
        "border_style": "none",
    }])
    assert 'class="block-border block-border--none"' in html


def test_render_html_preview_border_none_with_children():
    """A borderless box with children still gets the (weak) block-border
    overlay and clips its children — the border div is generated
    regardless of border_style."""
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "parent", "x": 0, "y": 0, "width": 20, "height": 8,
        "block_type": "box", "content": "", "border_style": "none",
        "children": [{
            "id": "child-1", "x": 1, "y": 1, "width": 8, "height": 3,
            "block_type": "text", "content": "hi", "border_style": "solid",
        }],
    }])
    parent_tag = _opening_tag(html, "parent")
    child_tag = _opening_tag(html, "child-1")
    # The parent keeps the weak dashed outline despite border_style=none
    assert 'class="block-border block-border--none"' in html
    # The child is nested inside the parent and clipped by the parent's
    # .block-clip wrapper — the parent's own outline is not clipped
    assert "overflow:hidden" not in parent_tag
    assert 'class="block-clip"' in html
    assert "overflow:hidden" not in child_tag
    assert html.index('data-block-id="parent"') < html.index('data-block-id="child-1"')
    # Child positioned relative to the parent: (1+1)*12=24px, (1+1)*14.4=28.8px
    assert "left:24px" in child_tag
    assert "top:28.8px" in child_tag


# ── Order / z-index tests ──────────────────────────────────


def test_render_sorts_by_order():
    """Blocks with higher order render on top."""
    result = _render([
        {
            "block_type": "box",
            "x": 0, "y": 0,
            "width": 10, "height": 5,
            "content": "LOW",
            "border_style": "solid",
            "order": 0,
        },
        {
            "block_type": "box",
            "x": 2, "y": 1,
            "width": 10, "height": 5,
            "content": "HIGH",
            "border_style": "solid",
            "order": 10,
        },
    ])
    lines = result.split("\n")
    # HIGH (order=10) should overwrite LOW at overlapping positions
    assert "HIGH" in lines[2]
    assert "LOW" not in lines[2]


def test_render_default_order_zero():
    """Blocks without explicit order default to 0."""
    result = _render([
        {
            "block_type": "box",
            "x": 0, "y": 0,
            "width": 10, "height": 5,
            "content": "A",
            "border_style": "solid",
        },
        {
            "block_type": "box",
            "x": 2, "y": 1,
            "width": 10, "height": 5,
            "content": "B",
            "border_style": "solid",
        },
    ])
    lines = result.split("\n")
    # Both have order=0, so insertion order decides (B is second → on top)
    assert "B" in lines[2]


def test_render_children_sorted_by_order():
    """Children inside a container render by order, not insertion order."""
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 20, "height": 6,
        "content": "",
        "border_style": "solid",
        "order": 0,
        "children": [
            # Inserted first but higher order — must render on top
            {"block_type": "text", "x": 2, "y": 1, "width": 8, "height": 2,
             "content": "HIGH", "border_style": "none", "order": 10},
            {"block_type": "text", "x": 2, "y": 1, "width": 8, "height": 2,
             "content": "LOW", "border_style": "none", "order": 0},
        ],
    }])
    lines = result.split("\n")
    # Both children at the same position: HIGH (order=10) overwrites LOW
    assert "HIGH" in lines[2]
    assert "LOW" not in lines[2]


def test_render_children_order_beats_position():
    """A higher-order child renders on top even when positioned above
    (smaller y) a lower-order sibling — z-index, not position, decides."""
    result = _render([{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 20, "height": 8,
        "content": "",
        "border_style": "solid",
        "order": 0,
        "children": [
            # Higher order, positioned higher (smaller y)
            {"block_type": "box", "x": 2, "y": 1, "width": 10, "height": 3,
             "content": "HIGH", "border_style": "solid", "order": 10},
            # Lower order, positioned lower (larger y), overlaps HIGH
            {"block_type": "box", "x": 2, "y": 2, "width": 10, "height": 3,
             "content": "LOW", "border_style": "solid", "order": 0},
        ],
    }])
    lines = result.split("\n")
    # Overlap cell (3,3): HIGH's left border wins over LOW's top-left
    # corner — if position decided, LOW (drawn last) would leave "┌" here.
    assert lines[3][3] == "│"
    # HIGH's content survives the overlap (drawn on top of LOW's border)
    assert "HIGH" in lines[3]


def test_render_block_html_preview_z_index():
    """to_html_preview emits z-index based on order."""
    rb = RenderBlock(
        x=0, y=0, width=10, height=3,
        block_type="box", content="", border_style="solid",
        order=5,
    )
    html = rb.to_html_preview("block-xyz")
    assert "z-index:15" in html  # 10 + 5
    assert 'data-order="5"' in html


def test_render_block_html_preview_default_z_index():
    """Default order=0 → z-index:10."""
    rb = RenderBlock(
        x=0, y=0, width=10, height=3,
        block_type="box", content="", border_style="solid",
    )
    html = rb.to_html_preview("block-abc")
    assert "z-index:10" in html
    assert 'data-order="0"' in html


def test_render_html_preview_with_order():
    """render_html_preview passes order from data dicts."""
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "b1",
        "x": 0, "y": 0,
        "width": 10, "height": 3,
        "block_type": "box",
        "content": "Low",
        "border_style": "solid",
        "order": 0,
    }, {
        "id": "b2",
        "x": 3, "y": 0,
        "width": 10, "height": 3,
        "block_type": "box",
        "content": "High",
        "border_style": "solid",
        "order": 5,
    }])
    assert "z-index:10" in html
    assert "z-index:15" in html
    assert 'data-order="0"' in html
    assert 'data-order="5"' in html


# ── Content placeholder (todo-0004) ──────────────────────────────


def test_content_placeholder_default_size():
    """Empty content block 40×10 → lorem placeholder, 8 lines, last shorter."""
    result = _render([{
        "block_type": "content",
        "x": 0, "y": 0,
        "width": 40, "height": 10,
        "content": "",
        "border_style": "solid",
    }], width=40, height=10)
    lines = result.split("\n")
    assert len(lines) == 10
    # Border rows
    assert lines[0][0] == "┌"
    assert lines[0][39] == "┐"
    assert lines[9][0] == "└"
    assert lines[9][39] == "┘"
    # Content rows: 8 lines (rows 1–8)
    content_lines = []
    for i in range(1, 9):
        row = lines[i]
        assert row[0] == "│"
        assert row[39] == "│"
        content_lines.append(row[1:39])
    # First line starts with "lorem"
    assert content_lines[0].startswith("lorem")
    # Last line is shorter than the others (~70% of 38 = 26)
    assert len(content_lines[-1].rstrip()) < len(content_lines[0].rstrip())
    # All lines are non-empty
    for cl in content_lines:
        assert cl.strip()


def test_content_placeholder_deterministic():
    """Same size → same placeholder (deterministic)."""
    block = {
        "block_type": "content",
        "x": 0, "y": 0,
        "width": 30, "height": 6,
        "content": "",
        "border_style": "solid",
    }
    r1 = _render([block], width=30, height=6)
    r2 = _render([block], width=30, height=6)
    assert r1 == r2


def test_content_placeholder_resize_rewraps():
    """Different sizes → different placeholder lines (live re-layout)."""
    small = _render([{
        "block_type": "content",
        "x": 0, "y": 0,
        "width": 20, "height": 4,
        "content": "",
        "border_style": "solid",
    }], width=20, height=4)
    large = _render([{
        "block_type": "content",
        "x": 0, "y": 0,
        "width": 40, "height": 10,
        "content": "",
        "border_style": "solid",
    }], width=40, height=10)
    # Different sizes produce different content
    small_content = "\n".join(l[1:19] for l in small.split("\n")[1:3])
    large_content = "\n".join(l[1:39] for l in large.split("\n")[1:9])
    assert small_content != large_content
    # Both start with "lorem"
    assert small_content.startswith("lorem")
    assert large_content.startswith("lorem")


def test_content_placeholder_last_line_shorter():
    """Last line is ~70% of content width (only when h>=2 and w>=4)."""
    result = _render([{
        "block_type": "content",
        "x": 0, "y": 0,
        "width": 40, "height": 10,
        "content": "",
        "border_style": "solid",
    }], width=40, height=10)
    lines = result.split("\n")
    content_lines = [l[1:39] for l in lines[1:9]]
    # Content width is 38; last line should be <= 26 chars (38*7//10=26)
    last_len = len(content_lines[-1].rstrip())
    assert last_len <= 26
    assert last_len >= 3
    # Last line is shorter than the longest content line
    max_len = max(len(cl.rstrip()) for cl in content_lines[:-1])
    assert last_len < max_len


def test_content_nonempty_content_no_placeholder():
    """Non-empty content → word-wrap as before, no lorem placeholder."""
    result = _render([{
        "block_type": "content",
        "x": 0, "y": 0,
        "width": 20, "height": 5,
        "content": "Hello World",
        "border_style": "solid",
    }], width=20, height=5)
    lines = result.split("\n")
    # Content should show "Hello World", not lorem
    content_text = "\n".join(l[1:19] for l in lines[1:4])
    assert "Hello" in content_text
    assert "lorem" not in content_text


def test_content_fill_suppresses_placeholder():
    """Fill suppresses the lorem placeholder."""
    result = _render([{
        "block_type": "content",
        "x": 0, "y": 0,
        "width": 20, "height": 5,
        "content": "",
        "border_style": "solid",
        "meta": {"fill": "░"},
    }], width=20, height=5)
    lines = result.split("\n")
    # Content area should be filled with ░, no lorem
    for i in range(1, 4):
        row = lines[i][1:19]
        assert "lorem" not in row
        assert all(c == "░" for c in row)


def test_content_placeholder_text_align():
    """Placeholder follows meta.text_align."""
    # Left-aligned (default)
    left = _render([{
        "block_type": "content",
        "x": 0, "y": 0,
        "width": 30, "height": 4,
        "content": "",
        "border_style": "solid",
        "meta": {"text_align": "left"},
    }], width=30, height=4)
    # Center-aligned
    center = _render([{
        "block_type": "content",
        "x": 0, "y": 0,
        "width": 30, "height": 4,
        "content": "",
        "border_style": "solid",
        "meta": {"text_align": "center"},
    }], width=30, height=4)
    # Last content line (row 2, shorter) should be positioned differently
    left_last = left.split("\n")[2][1:29]
    center_last = center.split("\n")[2][1:29]
    assert left_last != center_last
    # Left-aligned: starts at position 0 (no leading spaces)
    assert left_last[0] != " "
    # Center-aligned: has leading spaces (shorter line centered)
    assert center_last[0] == " "


def test_content_placeholder_no_border():
    """Content block without border → placeholder in full area."""
    result = _render([{
        "block_type": "content",
        "x": 0, "y": 0,
        "width": 20, "height": 4,
        "content": "",
        "border_style": "none",
    }], width=20, height=4)
    lines = result.split("\n")
    assert len(lines) == 4
    # No border characters, content starts at column 0
    assert lines[0].startswith("lorem")


def test_content_placeholder_small_block():
    """Very small content block (2×2) → no placeholder (no content area)."""
    result = _render([{
        "block_type": "content",
        "x": 0, "y": 0,
        "width": 2, "height": 2,
        "content": "",
        "border_style": "solid",
    }], width=20, height=10)
    lines = result.split("\n")
    # 2×2 block: just border, no content area
    assert lines[0] == "┌┐"
    assert lines[1] == "└┘"
    assert "lorem" not in result


# ── Grid tests (variant 1 — partitions, todo-0005) ─────────────────

def _grid_block(width=24, height=8, meta=None, border_style="solid",
                x=0, y=0, content="", children=None):
    """A grid block. meta=None means a NEW grid — explicit structure
    {cols: 3, rows: 2} (what the editor/API create, 0069); pass meta={}
    for a LEGACY grid (no cols/rows — renders as a plain box)."""
    data = {
        "block_type": "grid",
        "x": x, "y": y,
        "width": width, "height": height,
        "content": content,
        "border_style": border_style,
    }
    data["meta"] = {"cols": 3, "rows": 2} if meta is None else meta
    if children is not None:
        data["children"] = children
    return [data]


def test_grid_meta_int():
    """cols/rows from meta: a positive int, otherwise the default
    (absent, < 1, non-int, bool, float all fall back)."""
    from boxframe.services.renderer import grid_meta_int
    assert grid_meta_int(None, "cols", 3) == 3
    assert grid_meta_int({}, "cols", 3) == 3
    assert grid_meta_int({"cols": 5}, "cols", 3) == 5
    assert grid_meta_int({"cols": 1}, "cols", 3) == 1
    assert grid_meta_int({"cols": 0}, "cols", 3) == 3
    assert grid_meta_int({"cols": -1}, "cols", 3) == 3
    assert grid_meta_int({"cols": "5"}, "cols", 3) == 3
    assert grid_meta_int({"cols": True}, "cols", 3) == 3
    assert grid_meta_int({"cols": 2.5}, "cols", 3) == 3
    assert grid_meta_int({"rows": 4}, "rows", 2) == 4


def test_grid_has_structure():
    """A grid has structure when meta carries a valid cols or rows
    (positive int); absent/invalid values and other keys do not count
    (0069)."""
    from boxframe.services.renderer import grid_has_structure
    assert grid_has_structure(None) is False
    assert grid_has_structure({}) is False
    assert grid_has_structure({"fill": "░"}) is False
    assert grid_has_structure({"cols": 3}) is True
    assert grid_has_structure({"rows": 2}) is True
    assert grid_has_structure({"cols": 1}) is True
    assert grid_has_structure({"cols": 0}) is False
    assert grid_has_structure({"cols": -1}) is False
    assert grid_has_structure({"cols": "3"}) is False
    assert grid_has_structure({"cols": True}) is False
    assert grid_has_structure({"cols": 2.5}) is False
    assert grid_has_structure({"cols": 0, "rows": 4}) is True


def test_grid_create_meta():
    """A new grid's meta gets cols/rows defaulted (3/2) when absent or
    invalid; valid values and other keys are kept (0069)."""
    from boxframe.services.renderer import grid_create_meta
    assert grid_create_meta(None) == {"cols": 3, "rows": 2}
    assert grid_create_meta({}) == {"cols": 3, "rows": 2}
    assert grid_create_meta({"cols": 4}) == {"cols": 4, "rows": 2}
    assert grid_create_meta({"rows": 3}) == {"cols": 3, "rows": 3}
    assert grid_create_meta({"cols": 4, "rows": 3}) == {"cols": 4, "rows": 3}
    assert grid_create_meta({"cols": 0}) == {"cols": 3, "rows": 2}
    assert grid_create_meta({"cols": "4", "rows": -1}) == {"cols": 3, "rows": 2}
    assert grid_create_meta({"fill": "░"}) == {"fill": "░", "cols": 3, "rows": 2}
    # the input dict is not mutated
    src = {"fill": "░"}
    grid_create_meta(src)
    assert src == {"fill": "░"}


def test_grid_legacy_no_meta_renders_as_box():
    """A legacy grid (no cols/rows in meta) renders as a plain box — the
    border and the [grid] hint, no partitions (0069, backward compat)."""
    result = _render(_grid_block(meta={}))
    expected = "\n".join([
        "┌" + "─" * 22 + "┐",
        "│[grid]" + " " * 16 + "│",
        "│" + " " * 22 + "│",
        "│" + " " * 22 + "│",
        "│" + " " * 22 + "│",
        "│" + " " * 22 + "│",
        "│" + " " * 22 + "│",
        "└" + "─" * 22 + "┘",
    ])
    assert result == expected
    assert "┬" not in result and "┼" not in result and "┴" not in result


def test_grid_legacy_none_border_renders_empty():
    """A legacy grid without a border renders nothing — no border, no
    hint (the hint needs a border), no partitions (0069)."""
    result = _render(_grid_block(meta={}, border_style="none"))
    assert result.strip() == ""


def test_grid_legacy_double_border():
    """A legacy grid with a double border: the double frame and the
    [grid] hint, no partitions (0069)."""
    result = _render(_grid_block(meta={}, border_style="double"))
    lines = result.split("\n")
    assert lines[0][0] == "╔"
    assert lines[0][23] == "╗"
    assert lines[7][0] == "╚"
    assert lines[7][23] == "╝"
    assert lines[1][1:7] == "[grid]"
    assert "╦" not in result and "╬" not in result


def test_grid_legacy_fill_inset_by_border():
    """A legacy grid with fill: the fill is inset by the border (the box
    path), no partitions, the hint is suppressed by the fill (0069)."""
    result = _render(_grid_block(meta={"fill": "░"}))
    lines = result.split("\n")
    assert lines[0] == "┌" + "─" * 22 + "┐"
    assert lines[1] == "│" + "░" * 22 + "│"
    assert lines[7] == "└" + "─" * 22 + "┘"
    assert "[grid]" not in result
    assert "┬" not in result and "┼" not in result


def test_grid_legacy_children_render_without_partitions():
    """A legacy grid with a child: the child renders in the inner area,
    no partitions are drawn (0069)."""
    result = _render(_grid_block(meta={}, children=[{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 10, "height": 3,
        "content": "0123456789",
        "border_style": "solid",
    }]))
    lines = result.split("\n")
    # child box at abs (1,1) 10×3
    assert lines[1][1:11] == "┌────────┐"
    assert lines[2][1:11] == "│01234567│"
    # no partitions anywhere
    assert "┬" not in result and "┼" not in result and "┴" not in result


def test_grid_cols_only_activates_structure():
    """A grid with only meta.cols (no rows) has structure — it renders
    the partitions with the default rows=2 (0069)."""
    result = _render(_grid_block(meta={"cols": 4}))
    lines = result.split("\n")
    # inner 22, 4 cols → partitions at inner 5, 11, 16 → abs 6, 12, 17
    assert lines[0][6] == "┬"
    assert lines[0][12] == "┬"
    assert lines[0][17] == "┬"
    # rows default 2 → the horizontal partition at inner 3 → abs row 4
    assert lines[4][0] == "├"
    assert "[grid]" not in result


def test_grid_invalid_meta_is_legacy():
    """A grid whose meta carries only invalid cols/rows has no structure
    — it renders as a plain box (0069)."""
    result = _render(_grid_block(meta={"cols": "3", "rows": 2.5}))
    lines = result.split("\n")
    assert lines[0] == "┌" + "─" * 22 + "┐"
    assert lines[1][1:7] == "[grid]"
    assert "┬" not in result and "┼" not in result


def test_grid_default_3x2():
    """A new grid (meta cols=3/rows=2 — the create default, 0069), solid
    border: the outer frame plus inner partitions with junction nodes;
    the content area is empty (no hint, no content)."""
    result = _render(_grid_block())
    expected = "\n".join([
        "┌───────┬──────┬───────┐",
        "│       │      │       │",
        "│       │      │       │",
        "│       │      │       │",
        "├───────┼──────┼───────┤",
        "│       │      │       │",
        "│       │      │       │",
        "└───────┴──────┴───────┘",
    ])
    assert result == expected


def test_grid_split_with_remainder():
    """Uneven inner width: integer division, the remainder goes to the
    last column (partitions at the requested column starts)."""
    # 21×7 → inner 19×5, cols=4 → partitions at inner 4, 9, 14
    result = _render(_grid_block(width=21, height=7, meta={"cols": 4, "rows": 2}))
    lines = result.split("\n")
    # inner_x = 1, so partitions at absolute cols 5, 10, 15
    assert lines[0][5] == "┬"
    assert lines[0][10] == "┬"
    assert lines[0][15] == "┬"
    assert lines[6][5] == "┴"
    assert lines[6][10] == "┴"
    assert lines[6][15] == "┴"
    # rows=2 → the single horizontal partition at inner 2 → absolute row 3
    assert lines[3][0] == "├"
    assert lines[3][20] == "┤"
    assert lines[3][5] == "┼"
    assert lines[3][10] == "┼"
    assert lines[3][15] == "┼"


def test_grid_clamps_cols_to_inner_width():
    """meta.cols larger than the inner width is clamped (every column is
    at least 1 cell): a 10×10 grid (inner 8) with cols=20 → 8 columns."""
    result = _render(_grid_block(width=10, height=10, meta={"cols": 20, "rows": 2}))
    lines = result.split("\n")
    # inner_x=1, inner_w=8 → partitions at every inner col 1..7 → abs 2..8
    for col in range(2, 9):
        assert lines[0][col] == "┬"
        assert lines[1][col] == "│"


def test_grid_clamps_rows_to_inner_height():
    """meta.rows larger than the inner height is clamped: a 10×10 grid
    (inner 8) with rows=20 → 8 rows."""
    result = _render(_grid_block(width=10, height=10, meta={"cols": 2, "rows": 20}))
    lines = result.split("\n")
    # inner_y=1, inner_h=8 → partitions at every inner row 1..7 → abs 2..8
    for row in range(2, 9):
        assert lines[row][1] == "─"
        assert lines[row][8] == "─"


def test_grid_none_border():
    """border_style none — no outer border, solid partitions over the
    whole block area."""
    result = _render(_grid_block(border_style="none"))
    lines = result.split("\n")
    # 24×8, inner = whole block, cols=3 → partitions at inner 8, 16;
    # rows=2 → the horizontal partition at inner 4
    assert lines[0][8] == "│"
    assert lines[0][16] == "│"
    assert lines[4][0] == "─"
    assert lines[4][8] == "┼"
    assert lines[4][16] == "┼"
    assert lines[7][8] == "│"
    # no outer border characters
    assert "┌" not in result and "┐" not in result
    assert "└" not in result and "┘" not in result


def test_grid_fill_under_partitions():
    """meta.fill paints the inner area under the partitions."""
    result = _render(_grid_block(
        width=12, height=6, meta={"cols": 2, "rows": 2, "fill": "░"}))
    lines = result.split("\n")
    # inner 10×4, partition at inner 5 → abs col 6 (the partition takes a
    # cell, so the columns are 5 and 4 wide); row partition at abs 3
    assert lines[1] == "│░░░░░│░░░░│"
    assert lines[2] == "│░░░░░│░░░░│"
    # the partition row: fill except the junction
    assert lines[3] == "├─────┼────┤"
    assert lines[4] == "│░░░░░│░░░░│"


def test_grid_children_render_over_partitions():
    """Children are drawn after the partitions: the partition under the
    child is not drawn at all (0062), the child's border and content are
    drawn there; the partition stays visible outside the child's span.
    Under 0066 the child's bottom edge sits on the row boundary, so the
    span extends into the row below and the crossed partition x=8 is
    suppressed there; the uncrossed partition x=15 stays visible."""
    result = _render(_grid_block(children=[{
        "block_type": "box",
        "x": 0, "y": 0,
        "width": 10, "height": 3,
        "content": "0123456789",
        "border_style": "solid",
    }]))
    lines = result.split("\n")
    # child box at abs (1,1) 10×3 covers the partition at abs col 8, rows 1..3
    assert lines[1][8] == "─"  # child top border overwrote the partition
    assert lines[2][8] == "6"  # child content overwrote the partition
    assert lines[3][8] == "─"  # child bottom border overwrote the partition
    assert lines[5][15] == "│"  # uncrossed partition x=15 stays visible


def test_grid_degenerate_2x2_is_plain_border():
    """A 2×2 grid has no inner area → just the border, no partitions."""
    result = _render(_grid_block(width=2, height=2))
    lines = result.split("\n")
    assert lines[0] == "┌┐"
    assert lines[1] == "└┘"


def test_grid_hint_suppressed():
    """A grid is a structural element: no [grid] hint is drawn."""
    result = _render(_grid_block())
    assert "[grid]" not in result


def test_grid_content_not_rendered():
    """The grid's content is not rendered (like a line)."""
    result = _render(_grid_block(content="hello"))
    assert "hello" not in result


def test_grid_single_col_single_row():
    """cols=1, rows=1 → no partitions, just the outer border."""
    result = _render(_grid_block(meta={"cols": 1, "rows": 1}))
    lines = result.split("\n")
    assert lines[0] == "┌" + "─" * 22 + "┐"
    assert lines[3] == "│" + " " * 22 + "│"
    assert lines[7] == "└" + "─" * 22 + "┘"
    # no interior partition nodes
    assert "┬" not in result and "┼" not in result and "┴" not in result


def test_grid_double_border():
    """border_style double — the frame and the partitions use the double
    style map."""
    result = _render(_grid_block(border_style="double"))
    lines = result.split("\n")
    assert lines[0][0] == "╔"
    assert lines[0][8] == "╦"
    assert lines[0][15] == "╦"
    assert lines[0][23] == "╗"
    assert lines[1][0] == "║"
    assert lines[1][8] == "║"
    assert lines[4][0] == "╠"
    assert lines[4][8] == "╬"
    assert lines[4][23] == "╣"
    assert lines[7][0] == "╚"
    assert lines[7][8] == "╩"
    assert lines[7][23] == "╝"


# ── Grid span: partitions are not drawn under children (0062) ─────────


def test_grid_span_suppresses_partitions_under_child():
    """A borderless child at the top-left (14×3) spans cols 1–2 × the top
    row (0064): its right edge sits inside the second column and its
    bottom edge is flush with the row boundary, which does not extend the
    span (0068). The partition x=8 the child straddles is suppressed
    across the spanned rows, the horizontal partition y=4 stays fully
    drawn (the child does not straddle it), the junction (8,4) keeps only
    the drawn arms (┬) and the frame node over x=8 degrades to a plain
    line (0063)."""
    result = _render(_grid_block(children=[{
        "block_type": "text",
        "x": 0, "y": 0,
        "width": 14, "height": 3,
        "content": "SPAN",
        "border_style": "none",
    }]))
    assert result == "\n".join([
        "┌──────────────┬───────┐",
        "│SPAN          │       │",
        "│              │       │",
        "│              │       │",
        "├───────┬──────┼───────┤",
        "│       │      │       │",
        "│       │      │       │",
        "└───────┴──────┴───────┘",
    ])


def test_grid_span_vertical():
    """A child at the left (7×6) spans the first column × both rows
    (0064): its right edge is flush with the column boundary, which does
    not extend the span (0068). The horizontal partition y=4 the child
    straddles is suppressed across the spanned column (x=1..7), the
    vertical partitions stay, and the junction (8,4) keeps only the drawn
    arms (├) (0063)."""
    result = _render(_grid_block(children=[{
        "block_type": "text",
        "x": 0, "y": 0,
        "width": 7, "height": 6,
        "content": "",
        "border_style": "none",
    }]))
    assert result == "\n".join([
        "┌───────┬──────┬───────┐",
        "│       │      │       │",
        "│       │      │       │",
        "│       │      │       │",
        "│       ├──────┼───────┤",
        "│       │      │       │",
        "│       │      │       │",
        "└───────┴──────┴───────┘",
    ])


def test_grid_span_2x2():
    """A child at the top-left (14×6) spans cols 1–2 × both rows (0064):
    its right edge is flush with the column boundary, which does not
    extend the span (0068). The partition x=8 the child straddles is
    suppressed across the full height, the horizontal partition y=4 is
    suppressed across the spanned columns (the junction at x=15, which
    the child does not straddle, degrades to ├), and the frame nodes over
    the suppressed segments degrade to plain lines (0063)."""
    result = _render(_grid_block(children=[{
        "block_type": "text",
        "x": 0, "y": 0,
        "width": 14, "height": 6,
        "content": "",
        "border_style": "none",
    }]))
    assert result == "\n".join([
        "┌──────────────┬───────┐",
        "│              │       │",
        "│              │       │",
        "│              │       │",
        "│              ├───────┤",
        "│              │       │",
        "│              │       │",
        "└──────────────┴───────┘",
    ])


def test_grid_span_misaligned_child():
    """A child not aligned to the cell boundaries spans the whole cells
    it touches (0064): the partitions inside the spanned cells are not
    drawn, including segments outside the child's own rectangle; the
    partitions outside the spanned cells stay."""
    result = _render(_grid_block(children=[{
        "block_type": "text",
        "x": 2, "y": 2,
        "width": 10, "height": 3,
        "content": "",
        "border_style": "none",
    }]))
    lines = result.split("\n")
    # child at abs (3,3) 10×3 intersects cols 1–2 (abs x [1,15)) and both
    # rows (abs y [1,7)) — the span region is the whole 2×2 block
    assert lines[1][8] == " "  # col partition inside the span — suppressed
    assert lines[3][8] == " "  # under the child
    assert lines[6][8] == " "  # ...including above/below the child's rect
    assert lines[1][15] == "│"  # col partition outside the span — stays
    assert lines[4][15] == "├"  # junction: the left arm is suppressed
    assert lines[4][2] == " "  # row partition inside the span — suppressed
    assert lines[4][14] == " "
    assert lines[4][16] == "─"  # row partition outside the span — stays
    assert lines[0][8] == "─"  # frame node over a suppressed segment
    assert lines[0][15] == "┬"
    assert lines[7][8] == "─"
    assert lines[7][15] == "┴"


def test_grid_span_fill_kept_under_child():
    """meta.fill is kept under the child: a suppressed partition cell
    shows the fill, not a space. The child (10×2 at the top) spans both
    columns × the top row (0064): its bottom edge is flush with the row
    boundary, which does not extend the span (0068). The partition x=6
    the child straddles is suppressed across the spanned row (showing
    the fill), and the horizontal partition y=3 stays fully drawn (the
    child does not straddle it)."""
    result = _render(_grid_block(
        width=12, height=6, meta={"cols": 2, "rows": 2, "fill": "░"},
        children=[{
            "block_type": "text",
            "x": 0, "y": 0,
            "width": 10, "height": 2,
            "content": "",
            "border_style": "none",
        }]))
    lines = result.split("\n")
    assert lines[0] == "┌" + "─" * 10 + "┐"  # top frame node degraded (0063)
    assert lines[1] == "│░░░░░░░░░░│"
    assert lines[2] == "│░░░░░░░░░░│"
    assert lines[3] == "├─────┬────┤"  # y=3 stays drawn (not straddled)
    assert lines[4] == "│░░░░░│░░░░│"  # x=6 drawn in the bottom row
    assert lines[5] == "└─────┴────┘"  # bottom frame node over x=6


def test_grid_span_child_covers_whole_inner_area():
    """A child covering the whole inner area — no inner partitions and
    the frame nodes on the outer border degrade to plain line
    characters (0063): no line ends stick out of the spanned cell."""
    result = _render(_grid_block(children=[{
        "block_type": "text",
        "x": 0, "y": 0,
        "width": 22, "height": 6,
        "content": "",
        "border_style": "none",
    }]))
    lines = result.split("\n")
    # the inner partitions are gone and every frame node (┬┴├┤) degrades
    # to the plain line of its border
    assert lines[0] == "┌" + "─" * 22 + "┐"
    assert lines[7] == "└" + "─" * 22 + "┘"
    assert lines[4] == "│" + " " * 22 + "│"
    assert "┼" not in result


def test_grid_span_none_border():
    """border_style none (solid partitions over the whole area) — the
    suppression works the same: the child spans the whole cells it
    touches (0064), so the partitions inside them are not drawn and the
    junction at the span's edge keeps only the drawn arms."""
    result = _render(_grid_block(border_style="none", children=[{
        "block_type": "text",
        "x": 0, "y": 0,
        "width": 8, "height": 4,
        "content": "",
        "border_style": "none",
    }]))
    lines = result.split("\n")
    # child at abs (1,1) 8×4 intersects cols 1–2 (abs x [0,16)) and both
    # rows (abs y [0,8)) — the span region is the whole 2×2 block
    assert lines[0][8] == " "  # col partition inside the span — suppressed
    assert lines[2][8] == " "
    assert lines[5][8] == " "  # ...including above/below the child's rect
    assert lines[4][0] == " "  # row partition inside the span — suppressed
    assert lines[4][1] == " "
    assert lines[4][8] == " "  # junction inside the span — suppressed
    assert lines[4][16] == "├"  # junction at the span's edge: left arm gone
    assert lines[2][16] == "│"  # the other vertical partition stays


def test_grid_span_frame_nodes_full_picture():
    """A child at the top-left (24×9) spans cols 1–2 × both rows (0064):
    its right edge is flush with the column boundary, which does not
    extend the span (0068). The partition x=13 the child straddles is
    suppressed across the full height, the horizontal partition y=5 is
    suppressed across the spanned columns (the junction at x=25, which
    the child does not straddle, degrades to ├), and the frame nodes over
    the suppressed segments degrade to plain lines (0063)."""
    result = _render([
        {
            "block_type": "grid",
            "x": 0, "y": 0,
            "width": 38, "height": 11,
            "content": "",
            "border_style": "solid",
            "meta": {"cols": 3, "rows": 2},
            "children": [{
                "block_type": "text",
                "x": 0, "y": 0,
                "width": 24, "height": 9,
                "content": "",
                "border_style": "none",
            }],
        }
    ], width=40, height=12)
    expected = "\n".join([
        "┌────────────────────────┬───────────┐",
        "│                        │           │",
        "│                        │           │",
        "│                        │           │",
        "│                        │           │",
        "│                        ├───────────┤",
        "│                        │           │",
        "│                        │           │",
        "│                        │           │",
        "│                        │           │",
        "└────────────────────────┴───────────┘",
    ])
    assert result == expected


def test_grid_span_tobe_change_cells():
    """The TO BE picture from tasks/0061-0070/change-cells-span.md, case
    «grid с одним дочерним элементом, пересекающим внутренние границы»:
    a child smaller than the spanned cells still spans the whole cells
    it touches (0064) — the partition column between cells 1–2 is not
    drawn above/below the child either, and the row partition starts at
    the span's edge (├, not ┼)."""
    result = _render([
        {
            "block_type": "grid",
            "x": 0, "y": 0,
            "width": 38, "height": 11,
            "content": "",
            "border_style": "solid",
            "meta": {"cols": 3, "rows": 2},
            "children": [{
                "block_type": "box",
                "x": 2, "y": 2,
                "width": 19, "height": 5,
                "content": "lorem ipsum dolor\nsit amet,\nconsectetur",
                "border_style": "double",
            }],
        }
    ], width=40, height=12)
    expected = "\n".join([
        "┌────────────────────────┬───────────┐",
        "│                        │           │",
        "│                        │           │",
        "│  ╔═════════════════╗   │           │",
        "│  ║lorem ipsum dolor║   │           │",
        "│  ║sit amet,        ║   ├───────────┤",
        "│  ║consectetur      ║   │           │",
        "│  ╚═════════════════╝   │           │",
        "│                        │           │",
        "│                        │           │",
        "└────────────────────────┴───────────┘",
    ])
    assert result == expected


def test_grid_span_tobe_change_cells_2():
    """The TO BE picture from tasks/0061-0070/change-cells-span2.md: a
    child in the bottom-right area (rel (16,5), 18×3) crossing only the
    vertical partition x=25 — under the crossing rule (0065) the
    horizontal partition y=5 stays fully drawn (the child does not
    straddle it), the left partition x=13 stays drawn (not crossed),
    and only x=25 is removed across the spanned rows; the junction
    (25,5) and the bottom frame nodes keep only the drawn arms
    ((25,5) → ┴, (25,10) → ─, (13,10) → ┴)."""
    result = _render([
        {
            "block_type": "grid",
            "x": 0, "y": 0,
            "width": 38, "height": 11,
            "content": "",
            "border_style": "solid",
            "meta": {"cols": 3, "rows": 2},
            "children": [{
                "block_type": "box",
                "x": 16, "y": 5,
                "width": 18, "height": 3,
                "content": "lorem ipsum",
                "border_style": "double",
            }],
        }
    ], width=40, height=12)
    expected = "\n".join([
        "┌────────────┬───────────┬───────────┐",
        "│            │           │           │",
        "│            │           │           │",
        "│            │           │           │",
        "│            │           │           │",
        "├────────────┼───────────┴───────────┤",
        "│            │   ╔════════════════╗  │",
        "│            │   ║lorem ipsum     ║  │",
        "│            │   ╚════════════════╝  │",
        "│            │                       │",
        "└────────────┴───────────────────────┘",
    ])
    assert result == expected


def test_grid_span_tobe_change_cells_3_1():
    """The TO BE (1) picture from tasks/0061-0070/change-cells-span3.md:
    a child in the top row whose left edge is flush with the partition
    x=13 (rel (12,0), 14×3). Under 0066 a partition under the child's
    own left border counts as crossed, so x=13 is suppressed across the
    spanned row (top frame node ┬ → ─, the junction (13,5) ┼ → ┬); x=25
    (straddled) is also suppressed, and y=5 (not straddled) stays fully
    drawn."""
    result = _render([
        {
            "block_type": "grid",
            "x": 0, "y": 0,
            "width": 38, "height": 11,
            "content": "",
            "border_style": "solid",
            "meta": {"cols": 3, "rows": 2},
            "children": [{
                "block_type": "box",
                "x": 12, "y": 0,
                "width": 14, "height": 3,
                "content": "lorem ipsum",
                "border_style": "double",
            }],
        }
    ], width=40, height=12)
    expected = "\n".join([
        "┌────────────────────────────────────┐",
        "│            ╔════════════╗          │",
        "│            ║lorem ipsum ║          │",
        "│            ╚════════════╝          │",
        "│                                    │",
        "├────────────┬───────────┬───────────┤",
        "│            │           │           │",
        "│            │           │           │",
        "│            │           │           │",
        "│            │           │           │",
        "└────────────┴───────────┴───────────┘",
    ])
    assert result == expected


def test_grid_span_tobe_change_cells_3_2():
    """The TO BE (2) picture from tasks/0061-0070/change-cells-span3.md:
    a child in the bottom row whose top edge is flush with the row
    boundary y=5 (rel (12,4), 14×3). Under 0066 the span extends into
    the row above (a touched cell counts) and y=5 counts as crossed, so
    both vertical partitions (x=13, x=25) are suppressed across the full
    height and y=5 is suppressed across the spanned columns — the whole
    grid looks like one intact cell with the child inside."""
    result = _render([
        {
            "block_type": "grid",
            "x": 0, "y": 0,
            "width": 38, "height": 11,
            "content": "",
            "border_style": "solid",
            "meta": {"cols": 3, "rows": 2},
            "children": [{
                "block_type": "box",
                "x": 12, "y": 4,
                "width": 14, "height": 3,
                "content": "lorem ipsum",
                "border_style": "double",
            }],
        }
    ], width=40, height=12)
    expected = "\n".join([
        "┌────────────────────────────────────┐",
        "│                                    │",
        "│                                    │",
        "│                                    │",
        "│                                    │",
        "│            ╔════════════╗          │",
        "│            ║lorem ipsum ║          │",
        "│            ╚════════════╝          │",
        "│                                    │",
        "│                                    │",
        "└────────────────────────────────────┘",
    ])
    assert result == expected


def test_grid_span_tobe_change_cells_4():
    """The TO BE picture from tasks/0061-0070/change-cells-span4.md: a
    4×4 double grid with custom col_widths/row_heights (partitions at
    abs x=8,21,32 and y=2,5,8) and a content child 23×5 at abs x[9,32)
    y[3,8) whose right edge is flush with the C2|C3 partition (x=32) and
    its bottom edge with the R1|R2 partition (y=8). Under 0068 a
    right/bottom edge flush with a boundary does not extend the span, so
    the span is cols 2–3 × rows 2–3 (abs x[8,32) y[2,8)): the partition
    x=21 the child straddles is suppressed across the spanned rows, the
    partition y=5 across the spanned columns, and the boundaries x=32 /
    y=8 (and the cells beyond them) stay fully drawn."""
    result = _render([
        {
            "block_type": "grid",
            "x": 0, "y": 0,
            "width": 38, "height": 11,
            "content": "",
            "border_style": "double",
            "meta": {"cols": 4, "rows": 4,
                     "col_widths": [7, 13, 11, 5],
                     "row_heights": [1, 3, 3, 2]},
            "children": [{
                "block_type": "content",
                "x": 8, "y": 2,
                "width": 23, "height": 5,
                "content": "",
                "border_style": "solid",
            }],
        }
    ], width=38, height=11)
    expected = "\n".join([
        "╔═══════╦════════════╦══════════╦════╗",
        "║       ║            ║          ║    ║",
        "╠═══════╬════════════╩══════════╬════╣",
        "║       ║┌─────────────────────┐║    ║",
        "║       ║│lorem ipsum dolor sit│║    ║",
        "╠═══════╣│amet, consectetur    │╠════╣",
        "║       ║│adipiscing eli       │║    ║",
        "║       ║└─────────────────────┘║    ║",
        "╠═══════╬════════════╦══════════╬════╣",
        "║       ║            ║          ║    ║",
        "╚═══════╩════════════╩══════════╩════╝",
    ])
    assert result == expected


def _grid3x3_child(ax: int, ay: int, aw: int, ah: int) -> list[dict]:
    """A 24×12 grid (3 cols × 3 rows, solid) with one borderless, empty
    child at absolute rect (ax, ay, aw, ah) — the child renders nothing,
    only its span region is visible. Inner x[1,23) y[1,11); vertical
    partitions at abs x=8,15; horizontal at abs y=4,7; cells C1 x[1,8),
    C2 x[8,15), C3 x[15,23), R1 y[1,4), R2 y[4,7), R3 y[7,11)."""
    return _grid_block(
        width=24, height=12, meta={"cols": 3, "rows": 3},
        children=[{
            "block_type": "text",
            "x": ax - 1, "y": ay - 1,
            "width": aw, "height": ah,
            "content": "", "border_style": "none",
        }],
    )


def test_grid_span_top_horizontal():
    """Child in the top row crossing the C1|C2 boundary (x=8): the span
    is C1-C2 × R1 (abs x[1,15) y[1,4)) — the vertical partition x=8 is
    not drawn across the whole top row (including above the child's own
    line), the top frame node over it degrades to ─, and the junction
    below the span (8,4) loses its upper arm (┬)."""
    result = _render(_grid3x3_child(2, 2, 12, 1))
    assert result == "\n".join([
        "┌──────────────┬───────┐",
        "│              │       │",
        "│              │       │",
        "│              │       │",
        "├───────┬──────┼───────┤",
        "│       │      │       │",
        "│       │      │       │",
        "├───────┼──────┼───────┤",
        "│       │      │       │",
        "│       │      │       │",
        "│       │      │       │",
        "└───────┴──────┴───────┘",
    ])


def test_grid_span_right_vertical():
    """Child in the right column crossing the R1|R2 boundary (y=4): the
    span is C3 × R1-R2 (abs x[15,23) y[1,7)) — the child straddles only
    the horizontal partition y=4, so it is suppressed across the spanned
    columns (x=16-22) while the vertical partition x=15 is kept (the child
    does not cross it, 0065); the right frame node at (23,4) degrades to
    │, and the junctions (15,4)/(15,7) keep only the drawn arms (┤/┼)."""
    result = _render(_grid3x3_child(18, 2, 4, 4))
    assert result == "\n".join([
        "┌───────┬──────┬───────┐",
        "│       │      │       │",
        "│       │      │       │",
        "│       │      │       │",
        "├───────┼──────┤       │",
        "│       │      │       │",
        "│       │      │       │",
        "├───────┼──────┼───────┤",
        "│       │      │       │",
        "│       │      │       │",
        "│       │      │       │",
        "└───────┴──────┴───────┘",
    ])


def test_grid_span_bottom_horizontal():
    """Child in the bottom row crossing the C2|C3 boundary (x=15): the
    span is C2-C3 × R3 (abs x[8,23) y[7,11)) — the child straddles only
    the vertical partition x=15, so it is suppressed across the spanned
    rows (y=8-10) while the horizontal partition y=7 is kept (the child
    does not cross it, 0065); the bottom frame node over x=15 degrades to
    ─, and the junctions (8,7)/(15,7) keep only the drawn arms (┼/┴)."""
    result = _render(_grid3x3_child(10, 8, 12, 2))
    assert result == "\n".join([
        "┌───────┬──────┬───────┐",
        "│       │      │       │",
        "│       │      │       │",
        "│       │      │       │",
        "├───────┼──────┼───────┤",
        "│       │      │       │",
        "│       │      │       │",
        "├───────┼──────┴───────┤",
        "│       │              │",
        "│       │              │",
        "│       │              │",
        "└───────┴──────────────┘",
    ])


def test_grid_span_middle_row_horizontal():
    """Child in the middle row crossing the C1|C2 boundary (x=8): the
    span is C1-C2 × R2 (abs x[1,15) y[4,7)) — the child straddles only
    the vertical partition x=8, so it is suppressed across the spanned
    rows (y=5-6) while both horizontal partitions (y=4, y=7) are kept
    (the child does not cross them, 0065); the junctions (8,4)/(8,7)
    keep only the drawn arms (┴/┬)."""
    result = _render(_grid3x3_child(2, 5, 12, 1))
    assert result == "\n".join([
        "┌───────┬──────┬───────┐",
        "│       │      │       │",
        "│       │      │       │",
        "│       │      │       │",
        "├───────┴──────┼───────┤",
        "│              │       │",
        "│              │       │",
        "├───────┬──────┼───────┤",
        "│       │      │       │",
        "│       │      │       │",
        "│       │      │       │",
        "└───────┴──────┴───────┘",
    ])


def test_grid_span_left_vertical():
    """Child in the left column crossing the R2|R3 boundary (y=7): the
    span is C1 × R2-R3 (abs x[1,8) y[4,11)) — the child straddles only
    the horizontal partition y=7, so it is suppressed across the spanned
    columns (x=1-7) while the vertical partition x=8 and the horizontal
    partition y=4 are kept (the child does not cross them, 0065); the
    left frame node at (1,7) degrades to │, and the junctions (8,4)/(8,7)
    keep only the drawn arms (┼/├)."""
    result = _render(_grid3x3_child(2, 5, 4, 4))
    assert result == "\n".join([
        "┌───────┬──────┬───────┐",
        "│       │      │       │",
        "│       │      │       │",
        "│       │      │       │",
        "├───────┼──────┼───────┤",
        "│       │      │       │",
        "│       │      │       │",
        "│       ├──────┼───────┤",
        "│       │      │       │",
        "│       │      │       │",
        "│       │      │       │",
        "└───────┴──────┴───────┘",
    ])


def test_grid_span_center_2x2():
    """Child in the center crossing both the C1|C2 boundary (x=8) and the
    R1|R2 boundary (y=4): the span is C1-C2 × R1-R2 (abs x[1,15) y[1,7))
    — a 2×2 block; the vertical partition x=8 and the horizontal
    partition y=4 are not drawn across it, the top frame node over x=8
    degrades to ─, the left frame node at (1,4) degrades to │, and the
    interior junction (8,4) keeps all four drawn arms (┼)."""
    result = _render(_grid3x3_child(2, 2, 12, 4))
    assert result == "\n".join([
        "┌──────────────┬───────┐",
        "│              │       │",
        "│              │       │",
        "│              │       │",
        "│              ├───────┤",
        "│              │       │",
        "│              │       │",
        "├───────┬──────┼───────┤",
        "│       │      │       │",
        "│       │      │       │",
        "│       │      │       │",
        "└───────┴──────┴───────┘",
    ])


def test_grid_span_single_cell_no_suppression():
    """Control: a child inside a single cell (C1R1) does not cross any
    boundary — its span region is exactly that cell, which contains no
    partition cells, so nothing is suppressed and the grid renders
    normally (all frame nodes and junctions intact)."""
    result = _render(_grid3x3_child(2, 2, 4, 1))
    assert result == "\n".join([
        "┌───────┬──────┬───────┐",
        "│       │      │       │",
        "│       │      │       │",
        "│       │      │       │",
        "├───────┼──────┼───────┤",
        "│       │      │       │",
        "│       │      │       │",
        "├───────┼──────┼───────┤",
        "│       │      │       │",
        "│       │      │       │",
        "│       │      │       │",
        "└───────┴──────┴───────┘",
    ])


def test_grid_junction_char_table():
    """_grid_junction: the junction character from the four drawn arms
    (0063) — full crosses, degraded nodes, corners, single arms, and
    nothing."""
    from boxframe.services.renderer import BORDERS, _grid_junction
    p = BORDERS["solid"]
    assert _grid_junction(p, True, True, True, True) == "┼"
    assert _grid_junction(p, True, True, True, False) == "┤"
    assert _grid_junction(p, True, True, False, True) == "├"
    assert _grid_junction(p, True, True, False, False) == "│"
    assert _grid_junction(p, True, False, True, True) == "┴"
    assert _grid_junction(p, False, True, True, True) == "┬"
    assert _grid_junction(p, False, False, True, True) == "─"
    assert _grid_junction(p, True, False, True, False) == "└"
    assert _grid_junction(p, True, False, False, True) == "┐"
    assert _grid_junction(p, False, True, True, False) == "┘"
    assert _grid_junction(p, False, True, False, True) == "┌"
    assert _grid_junction(p, True, False, False, False) == "│"
    assert _grid_junction(p, False, True, False, False) == "│"
    assert _grid_junction(p, False, False, True, False) == "─"
    assert _grid_junction(p, False, False, False, True) == "─"
    assert _grid_junction(p, False, False, False, False) is None


# ── Grid tests (custom column/row widths, 0067) ───────────────


def test_grid_split_custom_widths():
    """grid_split (0067): even split without widths; custom widths —
    prefix sums; the last column/row absorbs the delta when the widths
    don't sum to the inner size; invalid widths → the even split."""
    from boxframe.services.renderer import grid_split
    # No widths — the even split (backward compatible)
    assert grid_split({}, 22, 6) == (3, 2, [0, 7, 14, 22], [0, 3, 6])
    # Custom widths, exact sum
    assert grid_split({"cols": 3, "col_widths": [4, 10, 8]}, 22, 6) == \
        (3, 2, [0, 4, 14, 22], [0, 3, 6])
    # Sum < total — the last column absorbs the remainder
    assert grid_split({"cols": 3, "col_widths": [8, 8, 4]}, 22, 6) == \
        (3, 2, [0, 8, 16, 22], [0, 3, 6])
    # Sum > total — the last column shrinks (>= 1 cell)
    assert grid_split({"cols": 3, "col_widths": [10, 10, 10]}, 22, 6) == \
        (3, 2, [0, 10, 20, 22], [0, 3, 6])
    # Invalid (wrong length, a zero) — the even split
    assert grid_split({"cols": 3, "col_widths": [4, 10]}, 22, 6) == \
        (3, 2, [0, 7, 14, 22], [0, 3, 6])
    assert grid_split({"cols": 3, "col_widths": [0, 10, 12]}, 22, 6) == \
        (3, 2, [0, 7, 14, 22], [0, 3, 6])
    # Row heights
    assert grid_split({"rows": 2, "row_heights": [2, 4]}, 22, 6) == \
        (3, 2, [0, 7, 14, 22], [0, 2, 6])


def test_grid_custom_col_widths():
    """meta.col_widths — the partitions sit at the prefix sums of the
    widths (0067): 24×8 (inner 22) with [4, 10, 8] → partitions at
    inner 4 and 14 (absolute 5 and 15)."""
    result = _render(_grid_block(meta={"cols": 3, "col_widths": [4, 10, 8]}))
    lines = result.split("\n")
    assert lines[0][5] == "┬"
    assert lines[0][15] == "┬"
    assert lines[7][5] == "┴"
    assert lines[7][15] == "┴"
    # The even-split positions are gone
    assert lines[0][8] == "─"
    assert lines[0][14] == "─"
    # The rows stay even (no row_heights): the partition at absolute row 4
    assert lines[4][5] == "┼"
    assert lines[4][15] == "┼"


def test_grid_custom_widths_last_absorbs():
    """The widths don't sum to the inner width — the last column absorbs
    the delta (0067): [8, 8, 4] (sum 20) in an inner 22 → [0, 8, 16, 22]."""
    result = _render(_grid_block(meta={"cols": 3, "col_widths": [8, 8, 4]}))
    lines = result.split("\n")
    # Partitions at inner 8 and 16 (absolute 9 and 17); the even-split
    # positions (absolute 8 and 15) are plain line
    assert lines[0][9] == "┬"
    assert lines[0][17] == "┬"
    assert lines[0][8] == "─"
    assert lines[0][15] == "─"


def test_grid_custom_widths_overflow_clamped():
    """The widths sum to more than the inner width — the last column
    shrinks to at least 1 cell (0067): [10, 10, 10] (sum 30) in an inner
    22 → [0, 10, 20, 22]."""
    result = _render(_grid_block(meta={"cols": 3, "col_widths": [10, 10, 10]}))
    lines = result.split("\n")
    # Partitions at inner 10 and 20 (absolute 11 and 21)
    assert lines[0][11] == "┬"
    assert lines[0][21] == "┬"
    # The last column is a single cell between the partition and the frame
    assert lines[1][21] == "│"
    assert lines[1][22] == " "
    assert lines[1][23] == "│"


def test_grid_custom_widths_invalid_fallback():
    """Invalid col_widths (not a list, wrong length, a zero) — the even
    split (0067, backward compatible)."""
    even = _render(_grid_block(meta={"cols": 3}))
    for bad in ("x", [4, 10], [0, 10, 12], [4.5, 10, 7], True):
        assert _render(_grid_block(meta={"cols": 3, "col_widths": bad})) == even


def test_grid_custom_row_heights():
    """meta.row_heights — the horizontal partitions sit at the prefix
    sums of the heights (0067): inner 6 with [2, 4] → the partition at
    inner 2 (absolute row 3), not the even 3 (absolute 4)."""
    result = _render(_grid_block(meta={"rows": 2, "row_heights": [2, 4]}))
    lines = result.split("\n")
    assert lines[3][0] == "├"
    assert lines[3][23] == "┤"
    assert lines[4][0] == "│"  # the even position is a plain border


def test_grid_span_with_uneven_split():
    """Span suppression (0062–0068) works on an uneven split (0067): a
    child spanning cells 0–1 of a [4, 10, 8] grid × the top row
    suppresses the partition between them (absolute x=5) across the
    spanned rows, the other partition (absolute x=15) is untouched, and
    the horizontal partition y=4 stays drawn (the child's bottom edge is
    flush with it, which does not extend the span, 0068)."""
    result = _render(_grid_block(
        meta={"cols": 3, "col_widths": [4, 10, 8], "rows": 2},
        children=[{"block_type": "box", "x": 0, "y": 0,
                   "width": 13, "height": 3, "content": "",
                   "border_style": "solid"}],
    ))
    lines = result.split("\n")
    # The partition x=5 is suppressed across the span (rows 1–3)
    for row in range(1, 4):
        assert lines[row][5] != "│"
    # ...and drawn again in the bottom row (the span does not reach it)
    assert lines[5][5] == "│"
    assert lines[6][5] == "│"
    # The partition x=15 is drawn where the child doesn't cover it
    assert lines[1][15] == "│"
    assert lines[5][15] == "│"
    # The top frame node over x=5 degrades (suppressed in the top row)
    assert lines[0][5] == "─"
    # ...the bottom one keeps its up arm (x=5 drawn in the bottom row)
    assert lines[7][5] == "┴"
    # The junction at (5,4) keeps only the drawn arms (0063)
    assert lines[4][5] == "┬"
    assert lines[4][15] == "┼"


# ── Header attach (todo-0007) ─────────────────────────────

def _box_with_header(header=None, box_w=20, box_h=8, box_border="solid"):
    """A box with a single header child (the attach test fixture).

    The default header sits at y=-1 — its top border is clipped by the
    box's top edge (the attach condition, todo-0007).
    """
    if header is None:
        header = {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
                  "content": "Title", "border_style": "solid"}
    return [{
        "block_type": "box", "x": 0, "y": 0, "width": box_w, "height": box_h,
        "content": "", "border_style": box_border, "children": [header],
    }]


def test_attached_header_basic():
    """Attached (y=0): no top/left/right border, the bottom line across
    the full inner width, ├/┤ junctions on the box's border, the content
    area is the full width × h−1 rows above the line."""
    lines = _render(_box_with_header()).split("\n")
    # The box's top border is untouched
    assert lines[0] == "┌" + "─" * 18 + "┐"
    # Content (default left/top) in the first content row
    assert lines[1][1:6] == "Title"
    assert lines[1][6:19] == " " * 13
    # The second content row is empty (no line yet)
    assert lines[2][1:19] == " " * 18
    # The bottom line with junctions (row py+ch = 3)
    assert lines[3] == "├" + "─" * 18 + "┤"
    # The rest of the box is empty
    assert lines[4] == "│" + " " * 18 + "│"
    assert lines[7] == "└" + "─" * 18 + "┘"


def test_attached_header_h1():
    """ch == 1: the content area is 0 rows — the header is the line only
    (a divider attached to the top)."""
    header = {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 1,
              "content": "x", "border_style": "solid"}
    lines = _render(_box_with_header(header)).split("\n")
    assert lines[0] == "┌" + "─" * 18 + "┐"
    assert lines[1] == "├" + "─" * 18 + "┤"
    # The content is not drawn (0 content rows)
    assert lines[2] == "│" + " " * 18 + "│"


def test_attached_header_taller_than_inner():
    """ch > inner_h: the line is clipped (the box's bottom border stands
    in for it) and the junctions are not drawn."""
    header = {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
              "content": "Title", "border_style": "solid"}
    lines = _render(_box_with_header(header, box_w=20, box_h=4)).split("\n")
    # Content is clipped to the inner area (rows 1–2)
    assert lines[1][1:6] == "Title"
    # Row 3 is the box's bottom border — no line, no junctions
    assert lines[3] == "└" + "─" * 18 + "┘"


def test_attached_header_borderless_parent():
    """A borderless box (border_style=none): the line is drawn across the
    inner width, but there is no border to join — no junctions."""
    lines = _render(_box_with_header(box_border="none")).split("\n")
    # No box border at all (row 0 is empty)
    assert lines[0] == ""
    assert lines[1][:6] == " Title"
    # The line ends in plain ─ (no ├/┤); the empty rows below it are
    # stripped from the art
    assert lines[3] == " " + "─" * 18
    assert len(lines) == 4


def test_attached_header_dashed_line():
    """The line uses the header's own border_style (dashed in a solid
    box); the junctions use the box's style map."""
    header = {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
              "content": "", "border_style": "dashed"}
    lines = _render(_box_with_header(header)).split("\n")
    assert lines[3] == "├" + "┄" * 18 + "┤"
    # The box's border stays solid
    assert lines[0] == "┌" + "─" * 18 + "┐"
    assert lines[7] == "└" + "─" * 18 + "┘"


def test_attached_header_none_border():
    """border_style=none on the header: no line, the content area is the
    full height (no line row), no junctions."""
    header = {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
              "content": "Title", "border_style": "none"}
    lines = _render(_box_with_header(header)).split("\n")
    assert lines[1][1:6] == "Title"
    # Row 3 (the would-be line row) is empty — the box's border is intact
    assert lines[3] == "│" + " " * 18 + "│"


def test_attached_header_detached():
    """y > 0: the header is detached — a plain box at its stored
    position/width, no junctions."""
    header = {"block_type": "header", "x": 0, "y": 2, "width": 18, "height": 3,
              "content": "Title", "border_style": "solid"}
    lines = _render(_box_with_header(header)).split("\n")
    # The full border at the stored position (absolute row 3)
    assert lines[3] == "│" + "┌" + "─" * 16 + "┐" + "│"
    assert lines[4] == "│" + "│" + "Title" + " " * 11 + "│" + "│"
    assert lines[5] == "│" + "└" + "─" * 16 + "┘" + "│"
    # No junctions on the box's border
    assert lines[3][0] == "│"
    assert lines[3][19] == "│"


def test_header_exact_touch_not_attached():
    """y == 0: the header touches the top edge but its top border is not
    clipped — it is NOT attached (a plain box at the stored position,
    full border, no junctions)."""
    header = {"block_type": "header", "x": 0, "y": 0, "width": 18, "height": 3,
              "content": "Title", "border_style": "solid"}
    lines = _render(_box_with_header(header)).split("\n")
    # The full border at the stored position (absolute rows 1–3)
    assert lines[1] == "│" + "┌" + "─" * 16 + "┐" + "│"
    assert lines[2] == "│" + "│" + "Title" + " " * 11 + "│" + "│"
    assert lines[3] == "│" + "└" + "─" * 16 + "┘" + "│"
    # No junctions on the box's border
    assert lines[1][0] == "│"
    assert lines[1][19] == "│"


def test_attached_header_follows_box_width():
    """The stored x/width are ignored while attached — the header spans
    the box's inner width, so a box resize stretches it (render-time)."""
    narrow = _render(_box_with_header(box_w=20)).split("\n")
    wide = _render(_box_with_header(box_w=30)).split("\n")
    assert narrow[3] == "├" + "─" * 18 + "┤"
    assert wide[3] == "├" + "─" * 28 + "┤"


def test_attached_header_empty_content_hint():
    """Empty content: the [header] hint at the top-left of the content
    area (the box's rules)."""
    header = {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
              "content": "", "border_style": "solid"}
    lines = _render(_box_with_header(header)).split("\n")
    assert lines[1][1:9] == "[header]"
    assert lines[3] == "├" + "─" * 18 + "┤"


def test_attached_header_fill_and_hide_text():
    """fill paints the content area (the content on top); hide_text
    suppresses the content and the hint — the line remains."""
    filled = {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
              "content": "Title", "border_style": "solid", "meta": {"fill": "░"}}
    lines = _render(_box_with_header(filled)).split("\n")
    assert lines[1][1:6] == "Title"
    assert lines[1][6:19] == "░" * 13
    assert lines[2][1:19] == "░" * 18
    assert lines[3] == "├" + "─" * 18 + "┤"

    hidden = {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
              "content": "Title", "border_style": "solid", "meta": {"hide_text": True}}
    out = _render(_box_with_header(hidden))
    lines = out.split("\n")
    # The header's content and hint are suppressed (the box's own [box]
    # hint is unrelated and may show through the empty header area)
    assert "Title" not in out
    assert "[header]" not in out
    # The line remains
    assert lines[3] == "├" + "─" * 18 + "┤"


def test_attached_header_in_grid_unchanged():
    """A grid parent is out of scope — the header renders as a plain box
    (full border), no junctions on the grid's frame."""
    blocks = [{
        "block_type": "grid", "x": 0, "y": 0, "width": 24, "height": 8,
        "content": "", "border_style": "solid", "meta": {"cols": 3, "rows": 2},
        "children": [{
            "block_type": "header", "x": 0, "y": 0, "width": 18, "height": 3,
            "content": "Title", "border_style": "solid",
        }],
    }]
    lines = _render(blocks).split("\n")
    # The header's full border at the stored position (absolute 1..18 × 1..3)
    assert lines[1][1] == "┌"
    assert lines[1][18] == "┐"
    assert lines[2][2:7] == "Title"
    assert lines[3][1] == "└"
    assert lines[3][18] == "┘"
    # No junctions on the grid's frame (row 3)
    assert lines[3][0] == "│"
    assert lines[3][23] == "│"
    # The vertical partition under the header's span is suppressed...
    assert lines[1][8] != "│"
    # ...and drawn again below the span
    assert lines[5][8] == "│"


def test_render_html_preview_attached_header():
    """The attached header's overlay: the effective geometry (flush with
    the inner top, full inner width) and the bottom line instead of the
    full outline."""
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "parent", "x": 0, "y": 0, "width": 30, "height": 10,
        "block_type": "box", "content": "", "border_style": "solid",
        "children": [{
            "id": "head", "x": 1, "y": -1, "width": 10, "height": 2,
            "block_type": "header", "content": "Title", "border_style": "solid",
        }],
    }])
    tag = _opening_tag(html, "head")
    # Effective geometry: 1-cell padding + (0, 0), width 30−2 = 28
    assert "left:12px" in tag
    assert "top:14.4px" in tag
    assert "width:336px" in tag
    assert "height:28.8px" in tag
    # The bottom line at the last row's vertical center: (2−0.5)×14.4
    assert 'class="block-line block-line--h block-line--seg block-line--solid"' in html
    assert "top:21.6px;left:0;width:100%" in html
    # No full outline for the header (the parent keeps its own)
    head_start = html.index('data-block-id="head"')
    assert "block-border" not in html[head_start:]
    assert 'class="block-border block-border--solid"' in html


def test_render_html_preview_attached_header_dashed():
    """The line overlay uses the header's own border_style."""
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "parent", "x": 0, "y": 0, "width": 30, "height": 10,
        "block_type": "box", "content": "", "border_style": "solid",
        "children": [{
            "id": "head", "x": 1, "y": -1, "width": 10, "height": 2,
            "block_type": "header", "content": "", "border_style": "dashed",
        }],
    }])
    assert "block-line--dashed" in html
    head_start = html.index('data-block-id="head"')
    assert "block-border" not in html[head_start:]


def test_render_html_preview_detached_header_full_border():
    """y > 0: the header overlay is a plain block at its stored
    position/size with the full outline."""
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "parent", "x": 0, "y": 0, "width": 30, "height": 10,
        "block_type": "box", "content": "", "border_style": "solid",
        "children": [{
            "id": "head", "x": 1, "y": 2, "width": 10, "height": 2,
            "block_type": "header", "content": "Title", "border_style": "solid",
        }],
    }])
    tag = _opening_tag(html, "head")
    # Stored geometry: 1-cell padding + (1, 2)
    assert "left:24px" in tag
    assert "top:43.2px" in tag
    assert "width:120px" in tag
    assert "height:28.8px" in tag
    head_start = html.index('data-block-id="head"')
    assert "block-border--solid" in html[head_start:]
    assert "block-line--seg" not in html[head_start:]


def test_render_html_preview_attached_header_trimmed_by_sidebar():
    """A higher-order sidebar at the corner trims the attached header's
    overlay to begin past the sidebar's line — the single-source
    `_attached_geometry` core drives both ASCII and HTML. So the hover
    outline, selection outline and resize handle that ride on the overlay
    div match the trimmed ASCII instead of stretching to the box's full
    inner width."""
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "parent", "x": 0, "y": 0, "width": 30, "height": 10,
        "block_type": "box", "content": "", "border_style": "solid", "order": 0,
        "children": [
            {"id": "head", "x": 0, "y": -1, "width": 28, "height": 2,
             "block_type": "header", "content": "T", "border_style": "solid", "order": 0},
            {"id": "side", "x": -1, "y": 0, "width": 5, "height": 8,
             "block_type": "sidebar", "content": "S", "border_style": "solid", "order": 5},
        ],
    }])
    # Sidebar (left, width 5) line column = 4 → header trimmed on the left:
    # eff = [5, 0, 23, 2] in inner coords → left (1+5)×12, width 23×12.
    tag = _opening_tag(html, "head")
    assert "left:72px" in tag
    assert "width:276px" in tag
    assert "top:14.4px" in tag
    # The dominant sidebar keeps its full inner-height extent (untrimmed):
    # left (1+0)×12, top (1+0)×14.4, height 8×14.4.
    stag = _opening_tag(html, "side")
    assert "left:12px" in stag
    assert "top:14.4px" in stag
    assert "height:115.2px" in stag


def test_render_html_preview_attached_sidebar_trimmed_by_header():
    """The mirror case: a header dominant at the corner trims the sidebar's
    overlay so its body begins below the header's line — the sidebar's
    bottom-left resize handle must sit at the trim, not at the box's bottom
    border."""
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "parent", "x": 0, "y": 0, "width": 30, "height": 10,
        "block_type": "box", "content": "", "border_style": "solid", "order": 0,
        "children": [
            {"id": "head", "x": 0, "y": -1, "width": 28, "height": 2,
             "block_type": "header", "content": "T", "border_style": "solid", "order": 5},
            {"id": "side", "x": -1, "y": 0, "width": 5, "height": 8,
             "block_type": "sidebar", "content": "S", "border_style": "solid", "order": 0},
        ],
    }])
    # Header (top, height 2) line row = 1 → sidebar trimmed on top: eff
    # body starts at row 2, keeping its bottom edge → eff = [0, 2, 5, 6].
    # top = (1+2)×14.4 = 43.2, height = 6×14.4 = 86.4.
    stag = _opening_tag(html, "side")
    assert "top:43.2px" in stag
    assert "height:86.4px" in stag
    assert "left:12px" in stag
    # The dominant header spans the full inner width (untrimmed).
    tag = _opening_tag(html, "head")
    assert "left:12px" in tag
    assert "width:336px" in tag


# ── Footer attach (todo-0008) ─────────────────────────────


def _box_with_footer(footer=None, box_w=20, box_h=8, box_border="solid"):
    """A box with a single footer child (the attach test fixture).

    The default footer (h=3) sits at y = inner_h − h + 1 = 6 − 3 + 1 = 4
    — its bottom border is clipped by the box's bottom edge (the attach
    condition, todo-0008).
    """
    if footer is None:
        footer = {"block_type": "footer", "x": 0, "y": 4, "width": 18, "height": 3,
                  "content": "Footer", "border_style": "solid"}
    return [{
        "block_type": "box", "x": 0, "y": 0, "width": box_w, "height": box_h,
        "content": "", "border_style": box_border, "children": [footer],
    }]


def test_attached_footer_basic():
    """Attached (y+h == inner_h): no bottom/left/right border, the top
    line across the full inner width, ├/┤ junctions on the box's border,
    the content area is the full width × h−1 rows below the line."""
    lines = _render(_box_with_footer()).split("\n")
    # The box's top border is untouched
    assert lines[0] == "┌" + "─" * 18 + "┐"
    # The rows above the line are empty (the box's own [box] hint shows
    # through the empty area, as in the header test)
    assert lines[1][1:6] == "[box]"
    assert lines[2][1:19] == " " * 18
    assert lines[3][1:19] == " " * 18
    # The top line with junctions (row py+1+inner_h−ch = 1+6−3 = 4)
    assert lines[4] == "├" + "─" * 18 + "┤"
    # Content (default left/top) in the first content row (below the line)
    assert lines[5][1:7] == "Footer"
    assert lines[5][7:19] == " " * 12
    # The rest of the content area is empty
    assert lines[6][1:19] == " " * 18
    # The box's bottom border is untouched
    assert lines[7] == "└" + "─" * 18 + "┘"


def test_attached_footer_h1():
    """ch == 1: the content area is 0 rows — the footer is the line only
    (a divider attached to the bottom)."""
    footer = {"block_type": "footer", "x": 0, "y": 6, "width": 18, "height": 1,
              "content": "x", "border_style": "solid"}
    lines = _render(_box_with_footer(footer)).split("\n")
    assert lines[0] == "┌" + "─" * 18 + "┐"
    assert lines[5] == "│" + " " * 18 + "│"
    # The line at the last inner row (py+1+inner_h−ch = 1+6−1 = 6)
    assert lines[6] == "├" + "─" * 18 + "┤"


def test_attached_footer_taller_than_inner():
    """ch > inner_h: the line is clipped (the box's top border stands in
    for it) and the junctions are not drawn."""
    footer = {"block_type": "footer", "x": 0, "y": 0, "width": 18, "height": 3,
              "content": "Footer", "border_style": "solid"}
    lines = _render(_box_with_footer(footer, box_w=20, box_h=4)).split("\n")
    # Row 0 is the box's top border — no line, no junctions
    assert lines[0] == "┌" + "─" * 18 + "┐"
    # Content is clipped to the inner area (rows 1–2)
    assert lines[1][1:7] == "Footer"
    assert lines[3] == "└" + "─" * 18 + "┘"


def test_attached_footer_borderless_parent():
    """A borderless box (border_style=none): the line is drawn across the
    inner width, but there is no border to join — no junctions."""
    lines = _render(_box_with_footer(box_border="none")).split("\n")
    # No box border at all (the rows above the line are empty)
    assert lines[0] == ""
    assert lines[1] == ""
    assert lines[2] == ""
    assert lines[3] == ""
    # The line ends in plain ─ (no ├/┤)
    assert lines[4] == " " + "─" * 18
    assert lines[5][:7] == " Footer"
    assert len(lines) == 6


def test_attached_footer_dashed_line():
    """The line uses the footer's own border_style (dashed in a solid
    box); the junctions use the box's style map."""
    footer = {"block_type": "footer", "x": 0, "y": 4, "width": 18, "height": 3,
              "content": "", "border_style": "dashed"}
    lines = _render(_box_with_footer(footer)).split("\n")
    assert lines[4] == "├" + "┄" * 18 + "┤"
    # The box's border stays solid
    assert lines[0] == "┌" + "─" * 18 + "┐"
    assert lines[7] == "└" + "─" * 18 + "┘"


def test_attached_footer_none_border():
    """border_style=none on the footer: no line, the content area is the
    full height (no line row), no junctions."""
    footer = {"block_type": "footer", "x": 0, "y": 4, "width": 18, "height": 3,
              "content": "Footer", "border_style": "none"}
    lines = _render(_box_with_footer(footer)).split("\n")
    # The content starts at the effective top (row 4), no line
    assert lines[4][1:7] == "Footer"
    assert lines[4][0] == "│"
    assert lines[4][19] == "│"


def test_attached_footer_detached():
    """y + h < inner_h: the footer is detached — a plain box at its
    stored position/width, no junctions."""
    footer = {"block_type": "footer", "x": 0, "y": 1, "width": 18, "height": 3,
              "content": "Footer", "border_style": "solid"}
    lines = _render(_box_with_footer(footer)).split("\n")
    # The full border at the stored position (absolute rows 2–4)
    assert lines[2] == "│" + "┌" + "─" * 16 + "┐" + "│"
    assert lines[3] == "│" + "│" + "Footer" + " " * 10 + "│" + "│"
    assert lines[4] == "│" + "└" + "─" * 16 + "┘" + "│"
    # No junctions on the box's border
    assert lines[2][0] == "│"
    assert lines[2][19] == "│"


def test_footer_exact_touch_not_attached():
    """y + h == inner_h — the footer touches the bottom edge but its
    bottom border is not clipped — it is NOT attached (a plain box at
    the stored position, full border, no junctions)."""
    footer = {"block_type": "footer", "x": 0, "y": 3, "width": 18, "height": 3,
              "content": "Footer", "border_style": "solid"}
    lines = _render(_box_with_footer(footer)).split("\n")
    # The full border at the stored position (absolute rows 4–6)
    assert lines[4] == "│" + "┌" + "─" * 16 + "┐" + "│"
    assert lines[5] == "│" + "│" + "Footer" + " " * 10 + "│" + "│"
    assert lines[6] == "│" + "└" + "─" * 16 + "┘" + "│"
    # No junctions on the box's border
    assert lines[4][0] == "│"
    assert lines[4][19] == "│"


def test_attached_footer_follows_box_size():
    """The stored x/y/width are ignored while attached — the footer spans
    the box's inner width and follows its bottom edge, so a box resize
    moves it (render-time)."""
    narrow = _render(_box_with_footer(box_w=20, box_h=8)).split("\n")
    wide_footer = {"block_type": "footer", "x": 0, "y": 6, "width": 18, "height": 3,
                   "content": "Footer", "border_style": "solid"}
    wide = _render(_box_with_footer(wide_footer, box_w=30, box_h=10)).split("\n")
    # box 20×8: inner 18×6, line at row 1+6−3 = 4
    assert narrow[4] == "├" + "─" * 18 + "┤"
    # box 30×10: inner 28×8, line at row 1+8−3 = 6
    assert wide[6] == "├" + "─" * 28 + "┤"


def test_attached_footer_auto_attach_on_shrink():
    """Shrinking the box so y + h > inner_h attaches the footer
    automatically (decision 11, accepted temporarily)."""
    # Detached in a 20×8 box (2 + 3 = 5 < 6)...
    footer = {"block_type": "footer", "x": 0, "y": 2, "width": 18, "height": 3,
              "content": "Footer", "border_style": "solid"}
    detached = _render(_box_with_footer(footer, box_h=8)).split("\n")
    assert detached[3][1] == "┌"  # the full border at the stored position
    # ...attached in a 20×6 box (2 + 3 = 5 > 4)
    attached = _render(_box_with_footer(footer, box_h=6)).split("\n")
    assert attached[2] == "├" + "─" * 18 + "┤"
    assert attached[3][1:7] == "Footer"


def test_attached_footer_empty_content_hint():
    """Empty content: the [footer] hint at the top-left of the content
    area (below the line)."""
    footer = {"block_type": "footer", "x": 0, "y": 4, "width": 18, "height": 3,
              "content": "", "border_style": "solid"}
    lines = _render(_box_with_footer(footer)).split("\n")
    assert lines[5][1:9] == "[footer]"
    assert lines[4] == "├" + "─" * 18 + "┤"


def test_attached_footer_fill_and_hide_text():
    """fill paints the content area (the content on top); hide_text
    suppresses the content and the hint — the line remains."""
    filled = {"block_type": "footer", "x": 0, "y": 4, "width": 18, "height": 3,
              "content": "Footer", "border_style": "solid", "meta": {"fill": "░"}}
    lines = _render(_box_with_footer(filled)).split("\n")
    assert lines[5][1:7] == "Footer"
    assert lines[5][7:19] == "░" * 12
    assert lines[6][1:19] == "░" * 18
    assert lines[4] == "├" + "─" * 18 + "┤"

    hidden = {"block_type": "footer", "x": 0, "y": 4, "width": 18, "height": 3,
              "content": "Footer", "border_style": "solid", "meta": {"hide_text": True}}
    out = _render(_box_with_footer(hidden))
    lines = out.split("\n")
    # The footer's content and hint are suppressed (the box's own [box]
    # hint is unrelated and may show through the empty footer area)
    assert "Footer" not in out
    assert "[footer]" not in out
    # The line remains
    assert lines[4] == "├" + "─" * 18 + "┤"


def test_attached_footer_in_grid_unchanged():
    """A grid parent is out of scope — the footer renders as a plain box
    (full border), no junctions on the grid's frame."""
    blocks = [{
        "block_type": "grid", "x": 0, "y": 0, "width": 24, "height": 8,
        "content": "", "border_style": "solid", "meta": {"cols": 3, "rows": 2},
        "children": [{
            "block_type": "footer", "x": 0, "y": 0, "width": 18, "height": 3,
            "content": "Footer", "border_style": "solid",
        }],
    }]
    lines = _render(blocks).split("\n")
    # The footer's full border at the stored position (absolute 1..18 × 1..3)
    assert lines[1][1] == "┌"
    assert lines[1][18] == "┐"
    assert lines[2][2:8] == "Footer"
    assert lines[3][1] == "└"
    assert lines[3][18] == "┘"
    # No junctions on the grid's frame (row 3)
    assert lines[3][0] == "│"
    assert lines[3][23] == "│"
    # The vertical partition under the footer's span is suppressed...
    assert lines[1][8] != "│"
    # ...and drawn again below the span
    assert lines[5][8] == "│"


def test_render_html_preview_attached_footer():
    """The attached footer's overlay: the effective geometry (flush with
    the inner bottom, full inner width) and the top line instead of the
    full outline."""
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "parent", "x": 0, "y": 0, "width": 30, "height": 10,
        "block_type": "box", "content": "", "border_style": "solid",
        "children": [{
            "id": "foot", "x": 1, "y": 7, "width": 10, "height": 2,
            "block_type": "footer", "content": "Footer", "border_style": "solid",
        }],
    }])
    tag = _opening_tag(html, "foot")
    # Effective geometry: 1-cell padding + (0, inner_h−h = 8−2 = 6),
    # width 30−2 = 28
    assert "left:12px" in tag
    assert "top:100.8px" in tag
    assert "width:336px" in tag
    assert "height:28.8px" in tag
    # The top line at the first row's vertical center: 0.5×14.4
    assert 'class="block-line block-line--h block-line--seg block-line--solid"' in html
    assert "top:7.2px;left:0;width:100%" in html
    # No full outline for the footer (the parent keeps its own)
    foot_start = html.index('data-block-id="foot"')
    assert "block-border" not in html[foot_start:]
    assert 'class="block-border block-border--solid"' in html


def test_render_html_preview_attached_footer_dashed():
    """The line overlay uses the footer's own border_style."""
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "parent", "x": 0, "y": 0, "width": 30, "height": 10,
        "block_type": "box", "content": "", "border_style": "solid",
        "children": [{
            "id": "foot", "x": 1, "y": 7, "width": 10, "height": 2,
            "block_type": "footer", "content": "", "border_style": "dashed",
        }],
    }])
    assert "block-line--dashed" in html
    foot_start = html.index('data-block-id="foot"')
    assert "block-border" not in html[foot_start:]


def test_render_html_preview_detached_footer_full_border():
    """y + h < inner_h: the footer overlay is a plain block at its stored
    position/size with the full outline."""
    html = PseudoGraphicRenderer.render_html_preview([{
        "id": "parent", "x": 0, "y": 0, "width": 30, "height": 10,
        "block_type": "box", "content": "", "border_style": "solid",
        "children": [{
            "id": "foot", "x": 1, "y": 5, "width": 10, "height": 2,
            "block_type": "footer", "content": "Footer", "border_style": "solid",
        }],
    }])
    tag = _opening_tag(html, "foot")
    # Stored geometry: 1-cell padding + (1, 5)
    assert "left:24px" in tag
    assert "top:86.4px" in tag
    assert "width:120px" in tag
    assert "height:28.8px" in tag
    foot_start = html.index('data-block-id="foot"')
    assert "block-border--solid" in html[foot_start:]
    assert "block-line--seg" not in html[foot_start:]


# ── Mixed junctions for attached header/footer (Unicode mixed box-drawing) ──


def test_mixed_attached_junction_unit():
    """_mixed_attached_junction: same styles → t_l/t_r; solid×double →
    Unicode mixed (╞╡/╟╢); dashed/dotted combinations fall back to the
    box's junction (Unicode has no dashed junctions)."""
    from boxframe.services.renderer import _mixed_attached_junction as J
    # Same style → style-map junction
    assert J("solid", "solid", "left") == "├"
    assert J("solid", "solid", "right") == "┤"
    assert J("double", "double", "left") == "╠"
    assert J("double", "double", "right") == "╣"
    # Mixed solid/double
    assert J("solid", "double", "left") == "╞"
    assert J("solid", "double", "right") == "╡"
    assert J("double", "solid", "left") == "╟"
    assert J("double", "solid", "right") == "╢"
    # dashed/dotted → fallback to box's junction
    assert J("solid", "dashed", "left") == "├"
    assert J("dashed", "solid", "left") == "├"
    assert J("solid", "dotted", "left") == "├"
    assert J("dotted", "solid", "left") == "├"
    assert J("double", "dashed", "left") == "╠"
    assert J("dashed", "double", "left") == "├"


def test_two_line_junction_unit():
    """_two_line_junction (corner where two attached chrome lines meet):
    same styles → style-map T (t_t/b_l/t_l/t_r); solid×double → the mixed
    T keyed on (through, stem) so the stem keeps its own weight (down ╤╥,
    up ╧╨ horizontal-through; right ╞╟, left ╡╢ vertical-through);
    dashed/dotted combinations fall back to the through line's glyph."""
    from boxframe.services.renderer import _two_line_junction as J
    # Same style → style-map glyph
    assert J("solid", "solid", "down") == "┬"
    assert J("double", "double", "up") == "╩"
    assert J("double", "double", "right") == "╠"
    assert J("solid", "solid", "left") == "┤"
    # horizontal through (down/up): stem keeps its own vertical weight
    assert J("double", "solid", "down") == "╤"   # double h, single stem down
    assert J("solid", "double", "down") == "╥"   # single h, double stem down
    assert J("double", "solid", "up") == "╧"     # double h, single stem up
    assert J("solid", "double", "up") == "╨"     # single h, double stem up
    # vertical through (right/left): stem keeps its own horizontal weight
    assert J("solid", "double", "right") == "╞"  # single v, double stem right
    assert J("double", "solid", "right") == "╟"  # double v, single stem right
    assert J("solid", "double", "left") == "╡"   # single v, double stem left
    assert J("double", "solid", "left") == "╢"   # double v, single stem left
    # dashed/dotted → fallback to the through line's glyph
    assert J("solid", "dashed", "up") == "┴"
    assert J("dashed", "solid", "up") == "┴"
    assert J("double", "dashed", "down") == "╦"
    assert J("dashed", "double", "down") == "┬"
    assert J("double", "dotted", "right") == "╠"
    assert J("dotted", "double", "right") == "├"


def test_corner_footer_double_sidebar_solid():
    """Footer(double)+sidebar(solid), footer dominant: the meeting T on the
    footer's double line keeps the single-stem sidebar → ╧ (was ╩ before the
    corner junction honoured the stem's weight)."""
    footer = {"block_type": "footer", "x": 0, "y": 7, "width": 18, "height": 3,
              "content": "", "border_style": "double"}
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 5, "height": 3,
          "content": "", "border_style": "solid"}
    blocks = [{"block_type": "box", "x": 0, "y": 0, "width": 20, "height": 10,
               "content": "", "border_style": "solid", "children": [footer, sb]}]
    lines = _render(blocks).split("\n")
    assert lines[6] == "╞════╧═════════════╡"


def test_corner_footer_solid_sidebar_double():
    """Footer(solid)+sidebar(double), footer dominant: the double sidebar
    line terminates in a double-stem junction on the solid footer line → ╨."""
    footer = {"block_type": "footer", "x": 0, "y": 7, "width": 18, "height": 3,
              "content": "", "border_style": "solid"}
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 5, "height": 3,
          "content": "", "border_style": "double"}
    blocks = [{"block_type": "box", "x": 0, "y": 0, "width": 20, "height": 10,
               "content": "", "border_style": "solid", "children": [footer, sb]}]
    lines = _render(blocks).split("\n")
    assert lines[6] == "├────╨─────────────┤"


def test_corner_sidebar_double_footer_solid_dominant():
    """Sidebar(double) dominant over a solid footer: the meeting T sits on
    the sidebar's double line and keeps the single-stem footer → ╟."""
    footer = {"block_type": "footer", "x": 0, "y": 7, "width": 18, "height": 3,
              "content": "", "border_style": "solid"}
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 5, "height": 3,
          "content": "", "border_style": "double", "order": 5}
    blocks = [{"block_type": "box", "x": 0, "y": 0, "width": 20, "height": 10,
               "content": "", "border_style": "solid", "children": [footer, sb]}]
    lines = _render(blocks).split("\n")
    assert lines[6] == "│    ╟─────────────┤"


def test_corner_sidebar_solid_footer_double_dominant():
    """Sidebar(solid) dominant over a double footer: the meeting T sits on
    the sidebar's single line and keeps the double-stem footer → ╞."""
    footer = {"block_type": "footer", "x": 0, "y": 7, "width": 18, "height": 3,
              "content": "", "border_style": "double"}
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 5, "height": 3,
          "content": "", "border_style": "solid", "order": 5}
    blocks = [{"block_type": "box", "x": 0, "y": 0, "width": 20, "height": 10,
               "content": "", "border_style": "solid", "children": [footer, sb]}]
    lines = _render(blocks).split("\n")
    assert lines[6] == "│    ╞═════════════╡"


def test_attached_header_double_line_solid_box():
    """box solid + header double: line uses ═, junctions use ╞/╡
    (single vertical + double horizontal)."""
    header = {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
              "content": "", "border_style": "double"}
    lines = _render(_box_with_header(header)).split("\n")
    assert lines[0] == "┌" + "─" * 18 + "┐"
    assert lines[3] == "╞" + "═" * 18 + "╡"
    assert lines[4] == "│" + " " * 18 + "│"


def test_attached_header_solid_line_double_box():
    """box double + header solid: line uses ─, junctions use ╟/╢
    (double vertical + single horizontal)."""
    lines = _render(_box_with_header(box_border="double")).split("\n")
    assert lines[0] == "╔" + "═" * 18 + "╗"
    assert lines[3] == "╟" + "─" * 18 + "╢"
    assert lines[4] == "║" + " " * 18 + "║"
    assert lines[7] == "╚" + "═" * 18 + "╝"


def test_attached_header_double_both():
    """Both solid-both and double-both keep the same-style junction."""
    header = {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
              "content": "", "border_style": "double"}
    lines = _render(_box_with_header(header, box_border="double")).split("\n")
    assert lines[0] == "╔" + "═" * 18 + "╗"
    assert lines[3] == "╠" + "═" * 18 + "╣"


def test_attached_footer_double_line_solid_box():
    """box solid + footer double: line uses ═, junctions use ╞/╡."""
    footer = {"block_type": "footer", "x": 0, "y": 5, "width": 18, "height": 3,
              "content": "", "border_style": "double"}
    blocks = [{
        "block_type": "box", "x": 0, "y": 0, "width": 20, "height": 8,
        "content": "", "border_style": "solid", "children": [footer],
    }]
    lines = _render(blocks).split("\n")
    assert lines[0] == "┌" + "─" * 18 + "┐"
    # The footer line at y+1+inner_h−ch = 1+6−3 = 4
    assert lines[4] == "╞" + "═" * 18 + "╡"
    assert lines[7] == "└" + "─" * 18 + "┘"


def test_attached_footer_solid_line_double_box():
    """box double + footer solid: line uses ─, junctions use ╟/╢."""
    footer = {"block_type": "footer", "x": 0, "y": 5, "width": 18, "height": 3,
              "content": "Footer", "border_style": "solid"}
    blocks = [{
        "block_type": "box", "x": 0, "y": 0, "width": 20, "height": 8,
        "content": "", "border_style": "double", "children": [footer],
    }]
    lines = _render(blocks).split("\n")
    assert lines[0] == "╔" + "═" * 18 + "╗"
    assert lines[4] == "╟" + "─" * 18 + "╢"
    assert lines[7] == "╚" + "═" * 18 + "╝"


# ── sidebar-attach (todo-0009) ───────────────────────────────

def _box_with_sidebar(sidebar=None, box_w=20, box_h=8, box_border="solid"):
    """A box with a single sidebar child (the attach test fixture). The
    default sidebar sits at x=-1 — its left border is clipped by the box's
    left edge (the attach condition, todo-0009)."""
    if sidebar is None:
        sidebar = {"block_type": "sidebar", "x": -1, "y": 0, "width": 6,
                   "height": 3, "content": "Side", "border_style": "solid"}
    return [{"block_type": "box", "x": 0, "y": 0, "width": box_w, "height": box_h,
             "content": "", "border_style": box_border, "children": [sidebar]}]


def _box_with_corner(header, sidebar, box_w=20, box_h=10, box_border="solid"):
    return [{"block_type": "box", "x": 0, "y": 0, "width": box_w, "height": box_h,
             "content": "", "border_style": box_border, "children": [header, sidebar]}]


def test_attached_sidebar_basic():
    """Attached left (x<0): no left/top/bottom border on the sidebar, the
    vertical line across the full inner height, ┬/┴ junctions on the box's
    top/bottom border, the content area on the near side of the line."""
    lines = _render(_box_with_sidebar()).split("\n")
    # Top border: ┌ then ─ to the sidebar line, ┬ junction, ─ to ┐
    assert lines[0] == "┌─────┬────────────┐"
    # The sidebar's vertical line at column 6 (x=1, w=6 → col x+w−1)
    assert lines[2][6] == "│"
    # Bottom border has the ┴ junction at the same column
    assert lines[7] == "└─────┴────────────┘"


def test_attached_sidebar_right():
    """Attached right (x+w > inner_w): the vertical line on the sidebar's
    left column, content to its right."""
    sb = {"block_type": "sidebar", "x": 13, "y": 0, "width": 6,
          "height": 3, "content": "Side", "border_style": "solid"}
    lines = _render(_box_with_sidebar(sb)).split("\n")
    assert lines[0] == "┌────────────┬─────┐"   # ┬ at the line column 13
    assert lines[7] == "└────────────┴─────┘"


def test_attached_sidebar_w1_line_only():
    """w == 1: only the vertical line, no content column."""
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 1,
          "height": 3, "content": "x", "border_style": "solid"}
    lines = _render(_box_with_sidebar(sb)).split("\n")
    assert lines[0] == "┌┬─────────────────┐"
    assert lines[2][0:2] == "││"


def test_attached_sidebar_wider_than_inner():
    """w > inner_w: the line is clipped (no line, no junctions) — like a
    sidebar taller... wider than the inner area."""
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 20,
          "height": 3, "content": "wide", "border_style": "solid"}
    art = _render(_box_with_sidebar(sb))
    assert "┬" not in art and "┴" not in art
    assert art.split("\n")[0] == "┌" + "─" * 18 + "┐"


def test_attached_sidebar_borderless_parent():
    """A borderless box: the vertical line is drawn but there is no border
    to join — no ┬/┴ junctions."""
    art = _render(_box_with_sidebar(box_border="none"))
    assert "┬" not in art and "┴" not in art


def test_attached_sidebar_dashed_line():
    """A dashed sidebar line in a solid box: ┆ vertical, junctions fall
    back to the box's solid ┬/┴ (no dashed junction glyphs)."""
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 6,
          "height": 3, "content": "", "border_style": "dashed"}
    lines = _render(_box_with_sidebar(sb)).split("\n")
    assert lines[0][6] == "┬"
    assert lines[2][6] == "┆"


def test_attached_sidebar_none_border():
    """border_style=none: no line, no junctions — the sidebar keeps its
    content but draws no divider."""
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 6,
          "height": 3, "content": "Side", "border_style": "none"}
    art = _render(_box_with_sidebar(sb))
    assert "┬" not in art and "┴" not in art


def test_attached_sidebar_detached():
    """0 <= x and x+w <= inner_w: not clipped — a plain box, unchanged."""
    sb = {"block_type": "sidebar", "x": 2, "y": 0, "width": 6,
          "height": 3, "content": "Side", "border_style": "solid"}
    lines = _render(_box_with_sidebar(sb)).split("\n")
    assert lines[0] == "┌" + "─" * 18 + "┐"   # no ┬ on the top border
    assert "┬" not in lines[0]


def test_attached_sidebar_exact_touch_not_attached():
    """x == 0 (left) and x+w == inner_w (right): touching, not clipped —
    the sidebar renders as a plain box (no attach)."""
    left = {"block_type": "sidebar", "x": 0, "y": 0, "width": 6,
            "height": 3, "content": "Side", "border_style": "solid"}
    assert "┬" not in _render(_box_with_sidebar(left))
    right = {"block_type": "sidebar", "x": 12, "y": 0, "width": 6,
             "height": 3, "content": "Side", "border_style": "solid"}
    assert "┬" not in _render(_box_with_sidebar(right))


def test_attached_sidebar_hint():
    """Empty content: the [sidebar] hint in the content area."""
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 6,
          "height": 3, "content": "", "border_style": "solid"}
    lines = _render(_box_with_sidebar(sb)).split("\n")
    assert lines[1][1:6] == "[side"


def test_attached_sidebar_fill():
    """meta.fill paints the content area (not the line column)."""
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 6,
          "height": 3, "content": "Side", "border_style": "solid",
          "meta": {"fill": "░"}}
    lines = _render(_box_with_sidebar(sb)).split("\n")
    # Row 2 is fully filled in the content area (cols 1..5), line at 6
    assert lines[2] == "│" + "░" * 5 + "│" + " " * 12 + "│"


def test_attached_sidebar_double_line_solid_box():
    """box solid + sidebar double: line ║, junctions ╥ (top) / ╨ (bottom)
    (single horizontal border + double vertical line)."""
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 6,
          "height": 3, "content": "", "border_style": "double"}
    lines = _render(_box_with_sidebar(sb)).split("\n")
    assert lines[0] == "┌─────╥────────────┐"
    assert lines[7] == "└─────╨────────────┘"


def test_attached_sidebar_solid_line_double_box():
    """box double + sidebar solid: line │, junctions ╤ (top) / ╧ (bottom)
    (double horizontal border + single vertical line)."""
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 6,
          "height": 3, "content": "Side", "border_style": "solid"}
    lines = _render(_box_with_sidebar(sb, box_border="double")).split("\n")
    assert lines[0] == "╔═════╤════════════╗"
    assert lines[7] == "╚═════╧════════════╝"


def test_attached_sidebar_in_grid_unchanged():
    """A sidebar in a grid is out of scope — it renders as a plain box."""
    blocks = [{
        "block_type": "grid", "x": 0, "y": 0, "width": 24, "height": 8,
        "content": "", "border_style": "solid", "meta": {"cols": 3, "rows": 2},
        "children": [{"block_type": "sidebar", "x": -1, "y": 0, "width": 6,
                      "height": 3, "content": "Side", "border_style": "solid"}],
    }]
    art = _render(blocks)
    # The sidebar renders as a plain box (its own border + content), not
    # attached — no full-height divider, no attach junctions.
    assert "│Side│" in art


# ── corner dominance: header/footer × sidebar (todo-0009) ────

def test_corner_header_dominant():
    """Header full width + sidebar placed below it (y below the header):
    the header keeps ├/┤ on the box borders, the sidebar is trimmed to
    start below the header line with an inner ┬ on the header line."""
    header = {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
              "content": "Head", "border_style": "solid"}
    sb = {"block_type": "sidebar", "x": -1, "y": 3, "width": 5, "height": 3,
          "content": "Si", "border_style": "solid"}
    lines = _render(_box_with_corner(header, sb)).split("\n")
    # Header line at row 3 (full width): box ├ on left border, ┬ where the
    # sidebar line meets the header line, ┤ on right border
    assert lines[3] == "├────┬─────────────┤"
    # The box top border is untouched by the (trimmed) sidebar
    assert lines[0] == "┌" + "─" * 18 + "┐"


def test_corner_sidebar_dominant():
    """A higher-order sidebar dominates the shared corner even with the
    header placed off to its right: position no longer decides (the
    attached header stretches to the full inner width, so the effective
    rects collide and `order` decides). The sidebar keeps ┬/┴ on the box
    top/bottom borders, the header is trimmed with an inner ├ on the
    sidebar line and ┤ on the box right border."""
    header = {"block_type": "header", "x": 7, "y": -1, "width": 10, "height": 3,
              "content": "Head", "border_style": "solid", "order": 0}
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 6, "height": 3,
          "content": "Si", "border_style": "solid", "order": 5}
    lines = _render(_box_with_corner(header, sb)).split("\n")
    # Sidebar full height: ┬ on the top border at the line column
    assert lines[0] == "┌─────┬────────────┐"
    # Header line trimmed: inner ├ on the sidebar line, ┤ on right border
    assert lines[3] == "│     ├────────────┤"


def test_corner_offset_tie_header_dominant():
    """Header placed to the sidebar's right with an equal order: the
    attached header stretches to the full inner width, so its effective
    rect collides with the full-height sidebar and the order tie falls to
    the horizontal block (app-chrome) → header dominant. Saved positions
    looking "apart" no longer produce a double-framed corner."""
    header = {"block_type": "header", "x": 7, "y": -1, "width": 10, "height": 3,
              "content": "Head", "border_style": "solid"}
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 6, "height": 3,
          "content": "Si", "border_style": "solid"}
    lines = _render(_box_with_corner(header, sb)).split("\n")
    # Sidebar trimmed below the header line — the box top border is untouched
    assert lines[0] == "┌" + "─" * 18 + "┐"
    # Header line full width: ├/┤ on box borders, ┬ at the sidebar line
    assert lines[3] == "├─────┬────────────┤"


def test_corner_tie_header_dominant():
    """Both blocks overlap the corner (no placement signal): the default
    is header-dominant (the classic app-chrome)."""
    header = {"block_type": "header", "x": -1, "y": -1, "width": 18, "height": 3,
              "content": "Head", "border_style": "solid"}
    sb = {"block_type": "sidebar", "x": -1, "y": -1, "width": 6, "height": 3,
          "content": "Si", "border_style": "solid"}
    lines = _render(_box_with_corner(header, sb)).split("\n")
    assert lines[3] == "├─────┬────────────┤"   # header dominant


def test_corner_order_tiebreak():
    """Overlapping corner, sidebar has a higher order → sidebar dominant."""
    header = {"block_type": "header", "x": -1, "y": -1, "width": 18, "height": 3,
              "content": "Head", "border_style": "solid", "order": 0}
    sb = {"block_type": "sidebar", "x": -1, "y": -1, "width": 6, "height": 3,
          "content": "Si", "border_style": "solid", "order": 5}
    lines = _render(_box_with_corner(header, sb)).split("\n")
    assert lines[3] == "│     ├────────────┤"   # sidebar dominant


def test_corner_footer_dominant():
    """Footer full width + sidebar above it: the footer keeps ├/┤, the
    sidebar is trimmed with an inner ┴ on the footer line."""
    footer = {"block_type": "footer", "x": 0, "y": 7, "width": 18, "height": 3,
              "content": "Foot", "border_style": "solid"}
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 5, "height": 3,
          "content": "Si", "border_style": "solid"}
    blocks = [{"block_type": "box", "x": 0, "y": 0, "width": 20, "height": 10,
               "content": "", "border_style": "solid", "children": [footer, sb]}]
    lines = _render(blocks).split("\n")
    # Footer line at row 6 (full width), ┴ where the sidebar line meets it
    assert lines[6] == "├────┴─────────────┤"


def test_corner_footer_offset_merges():
    """Footer placed off to the right with an equal order (the double-framing
    variant-B case): the attached footer stretches to the full inner width,
    so its effective rect collides with the full-height sidebar and the
    corner merges (order tie → footer dominant) instead of leaving both
    full lines crossing."""
    footer = {"block_type": "footer", "x": 6, "y": 8, "width": 12, "height": 2,
              "content": "Foot", "border_style": "solid"}
    sb = {"block_type": "sidebar", "x": -1, "y": 0, "width": 5, "height": 3,
          "content": "Si", "border_style": "solid"}
    blocks = [{"block_type": "box", "x": 0, "y": 0, "width": 20, "height": 10,
               "content": "", "border_style": "solid", "children": [footer, sb]}]
    lines = _render(blocks).split("\n")
    # Sidebar full up to the footer line (┬ on the top border), footer line
    # merges the corner with an inner ┴ — no sidebar ┴ on the bottom border
    assert lines[0] == "┌────┬─────────────┐"
    assert lines[7] == "├────┴─────────────┤"


def test_corner_three_way_no_bleed():
    """Header(top)+footer(bottom)+sidebar(left) all attached: the sidebar is
    trimmed on BOTH opposing sides, and the two trims must compose — the
    sidebar line stops at each chrome line, never bleeding into the footer
    body. (Regression: the bottom trim re-anchored at the box inner top,
    over-extending the sidebar past the footer line.)"""
    blocks = [{"block_type": "box", "x": 0, "y": 0, "width": 20, "height": 10,
               "content": "", "border_style": "solid", "children": [
        {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
         "content": "H", "border_style": "solid"},
        {"block_type": "footer", "x": 0, "y": 7, "width": 18, "height": 3,
         "content": "F", "border_style": "solid"},
        {"block_type": "sidebar", "x": -1, "y": 0, "width": 5, "height": 3,
         "content": "S", "border_style": "solid"},
    ]}]
    lines = _render(blocks).split("\n")
    assert lines[0] == "┌" + "─" * 18 + "┐"      # sidebar top trimmed → no ┬
    assert lines[3] == "├────┬─────────────┤"    # header line, ┬ meeting
    assert lines[6] == "├────┴─────────────┤"    # footer line, ┴ meeting
    assert lines[7] == "│F" + " " * 17 + "│"     # NO sidebar line inside footer
    assert lines[8] == "│" + " " * 18 + "│"
    assert lines[9] == "└" + "─" * 18 + "┘"      # sidebar bottom trimmed → no ┴


def test_corner_dual_sidebar_no_bleed():
    """Header(top) between a left and a right sidebar (both higher order →
    both dominant): the header is trimmed on BOTH horizontal sides and the
    trims compose — its line spans only the inner columns between the two
    sidebar lines (regression: the right trim re-anchored at the box inner
    left, over-extending the header through the right sidebar)."""
    blocks = [{"block_type": "box", "x": 0, "y": 0, "width": 20, "height": 10,
               "content": "", "border_style": "solid", "children": [
        {"block_type": "header", "x": -1, "y": -1, "width": 18, "height": 3,
         "content": "H", "border_style": "solid"},
        {"block_type": "sidebar", "x": -1, "y": 0, "width": 4, "height": 3,
         "content": "L", "border_style": "solid", "order": 5},
        {"block_type": "sidebar", "x": 15, "y": 0, "width": 4, "height": 3,
         "content": "R", "border_style": "solid", "order": 5},
    ]}]
    lines = _render(blocks).split("\n")
    assert lines[0] == "┌───┬──────────┬───┐"    # both sidebars full (┬/┴)
    assert lines[3] == "│   ├──────────┤   │"    # header line trimmed ├ … ┤
    assert lines[9] == "└───┴──────────┴───┘"


# ── Degenerate chrome on a shrunk box (task 0080, todo-0010) ──
# The editor keeps chrome attached on any box resize (re-anchoring at
# commit), but degenerate saved coordinates can still reach the renderer
# through API/import clients. These tests FIXATE the current degenerate
# art (no new rules — the 0078 composition/junction rules decide); a
# sticky-attach regression in the editor shows up as a change here.

def test_attached_header_footer_lines_overlap_in_shrunk_box():
    """header ch=3 + footer ch=3 in inner_h=5: both lines land on the same
    row — the overlap is deterministic (single ─ row, ├/┤ junctions from
    both chrome), the content areas collapse above/below it."""
    blocks = [{
        "block_type": "box", "x": 0, "y": 0, "width": 8, "height": 7,
        "content": "", "border_style": "solid", "meta": {"hide_text": True},
        "children": [
            {"block_type": "header", "x": 0, "y": -1, "width": 6, "height": 3,
             "content": "H", "border_style": "solid"},
            {"block_type": "footer", "x": 0, "y": 3, "width": 6, "height": 3,
             "content": "F", "border_style": "solid"},
        ],
    }]
    assert _render(blocks).split("\n") == [
        "┌──────┐",
        "│H     │",
        "│      │",
        "├──────┤",
        "│F     │",
        "│      │",
        "└──────┘",
    ]


def test_attached_header_footer_lines_swapped_inner_3():
    """inner_h=3 with both chrome ch=3: the lines swap — the footer's on
    the first inner row, the header's on the last; contents clip each
    other (still attached, the art is just degenerate)."""
    blocks = [{
        "block_type": "box", "x": 0, "y": 0, "width": 8, "height": 5,
        "content": "", "border_style": "solid", "meta": {"hide_text": True},
        "children": [
            {"block_type": "header", "x": 0, "y": -1, "width": 6, "height": 3,
             "content": "H", "border_style": "solid"},
            {"block_type": "footer", "x": 0, "y": 1, "width": 6, "height": 3,
             "content": "F", "border_style": "solid"},
        ],
    }]
    assert _render(blocks).split("\n") == [
        "┌──────┐",
        "├──────┤",
        "│F     │",
        "├──────┤",
        "└──────┘",
    ]


def test_attached_chrome_early_return_tiny_box():
    """inner_h < 1 (box height 2): `_plan_attached` early-returns and the
    attachment is silently lost — the header draws nothing (a plain box
    inside the empty inner area). The editor's 4×4 clamp (0080) keeps
    such layouts from being created; external clients get this fixed art."""
    blocks = [{
        "block_type": "box", "x": 0, "y": 0, "width": 6, "height": 2,
        "content": "", "border_style": "solid", "meta": {"hide_text": True},
        "children": [
            {"block_type": "header", "x": 0, "y": -1, "width": 4, "height": 3,
             "content": "H", "border_style": "solid"},
        ],
    }]
    art = _render(blocks)
    assert art.split("\n") == ["┌────┐", "└────┘"]
    assert "H" not in art


# ── Borderless blocks on the last canvas row/column (clamp by border need) ─
#
# The ASCII layer clamps a block's origin to the grid. A framed block needs
# at least 2 cells (border + content) so its origin clamps to grid - 2; a
# borderless block occupies a single row/column and must be allowed to start
# on the last one (grid - 1). Clamping it to grid - 2 shifted its glyphs one
# cell up/left relative to the HTML overlay and the editor's outline, which
# use the saved y/x without any clamp.


def _glyph_row(art: str, needle: str) -> int:
    """Index of the ASCII row containing `needle` (raises if absent)."""
    for i, line in enumerate(art.split("\n")):
        if needle in line:
            return i
    raise AssertionError(f"{needle!r} not found in the ASCII output")


def _overlay_top(html: str) -> float:
    """The `top:` pixel of the (single) root block in the HTML preview."""
    marker = "top:"
    i = html.index(marker) + len(marker)
    end = html.index("px", i)
    return float(html[i:end])


def test_borderless_text_on_last_row_matches_overlay():
    """A one-row borderless `text` at y = canvas_height - 1 draws its glyphs
    on that row — no shift up relative to the HTML overlay."""
    blocks = [{
        "block_type": "text", "x": 5, "y": 39, "width": 6, "height": 1,
        "content": "Hello", "border_style": "none",
    }]
    art = _render(blocks, width=40, height=40)
    row = _glyph_row(art, "Hello")
    assert row == 39  # the saved y, not grid_height - 2 = 38
    # The overlay uses the saved y without a clamp — ASCII and overlay agree.
    html = PseudoGraphicRenderer.render_html_preview([{"id": "b1", **blocks[0]}], 40, 40)
    assert _overlay_top(html) == 16 + 39 * 14.4


def test_borderless_box_h1_on_last_row_matches_overlay():
    """Same for a borderless `box` with h=1: content on the last row."""
    blocks = [{
        "block_type": "box", "x": 5, "y": 39, "width": 6, "height": 1,
        "content": "Hello", "border_style": "none",
    }]
    art = _render(blocks, width=40, height=40)
    row = _glyph_row(art, "Hello")
    assert row == 39
    html = PseudoGraphicRenderer.render_html_preview([{"id": "b1", **blocks[0]}], 40, 40)
    assert _overlay_top(html) == 16 + 39 * 14.4


def test_borderless_block_on_last_column_matches_overlay():
    """X-symmetric: a borderless block starting on the last column
    (grid_width - 1, the 80-column default floor) is not shifted left."""
    blocks = [{
        "block_type": "text", "x": 79, "y": 5, "width": 1, "height": 1,
        "content": "H", "border_style": "none",
    }]
    art = _render(blocks, width=40, height=40)
    line = art.split("\n")[5]
    assert len(line) == 80  # the glyph sits on column 79, not 78
    assert line[79] == "H"
    html = PseudoGraphicRenderer.render_html_preview([{"id": "b1", **blocks[0]}], 40, 40)
    i = html.index("left:") + 5
    left = float(html[i:html.index("px", i)])
    assert left == 16 + 79 * 12.0


def test_framed_block_last_row_clamp_unchanged():
    """Blocks WITH a border keep the old clamp (grid - 2): a framed h=1
    block on the last row still draws nothing (border + content need 2
    rows) — no regression from the borderless relaxation."""
    blocks = [{
        "block_type": "box", "x": 5, "y": 39, "width": 6, "height": 1,
        "content": "Hello", "border_style": "solid",
    }]
    art = _render(blocks, width=40, height=40)
    assert "Hello" not in art


def test_framed_block_grows_canvas_not_clamped():
    """A framed block that needs 2 rows at the bottom edge grows the canvas
    instead of being clamped (unchanged behaviour)."""
    blocks = [{
        "block_type": "text", "x": 5, "y": 39, "width": 7, "height": 3,
        "content": "Hello", "border_style": "solid",
    }]
    art = _render(blocks, width=40, height=40)
    assert _glyph_row(art, "Hello") == 40  # framed: y+1, canvas grew to 42 rows
