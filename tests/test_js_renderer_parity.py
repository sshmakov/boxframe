"""Parity tests: the Python and JS pseudo-graphic renderers must agree.

The JS renderer (boxframe/static/js/core/renderer.js) is a port of
boxframe/services/renderer.py used by the static (backend-less) editor.
These tests run the same block sets through both implementations and
compare the ASCII output byte-for-byte.

Requires Node.js on PATH — skipped otherwise.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from boxframe.services.renderer import PseudoGraphicRenderer

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")

RENDERER_JS = str(
    Path(__file__).resolve().parent.parent
    / "boxframe" / "static" / "js" / "core" / "renderer.js"
)


def render_js(blocks: list[dict], width: int | None, height: int | None) -> str:
    """Render blocks with the JS renderer via a node one-liner."""
    script = (
        f"const PG = require({json.dumps(RENDERER_JS)});"
        f"process.stdout.write(PG.render({json.dumps(blocks)}, "
        f"{json.dumps(width)}, {json.dumps(height)}));"
    )
    result = subprocess.run(
        [NODE, "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def render_js_html(blocks: list[dict]) -> str:
    """Render the HTML preview with the JS renderer via a node one-liner."""
    script = (
        f"const PG = require({json.dumps(RENDERER_JS)});"
        f"process.stdout.write(PG.renderHtmlPreview({json.dumps(blocks)}));"
    )
    result = subprocess.run(
        [NODE, "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout


def text_size_js(content: str, border_style: str) -> tuple[int, int]:
    """Compute the text fit size with the JS renderer via a node one-liner."""
    script = (
        f"const PG = require({json.dumps(RENDERER_JS)});"
        f"process.stdout.write(JSON.stringify(PG.textBlockSize("
        f"{json.dumps(content)}, {json.dumps(border_style)})));")
    result = subprocess.run(
        [NODE, "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    w, h = json.loads(result.stdout)
    return w, h


def button_size_js(content: str, border_style: str) -> tuple[int, int]:
    """Compute the button fit size with the JS renderer via a node one-liner."""
    script = (
        f"const PG = require({json.dumps(RENDERER_JS)});"
        f"process.stdout.write(JSON.stringify(PG.buttonBlockSize("
        f"{json.dumps(content)}, {json.dumps(border_style)})));")
    result = subprocess.run(
        [NODE, "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    w, h = json.loads(result.stdout)
    return w, h


def divider_fit_size_js(content: str, width: int, height: int) -> tuple[int, int]:
    """Compute the divider grow-only fit size via a node one-liner."""
    script = (
        f"const PG = require({json.dumps(RENDERER_JS)});"
        f"process.stdout.write(JSON.stringify(PG.dividerFitSize("
        f"{json.dumps(content)}, {json.dumps(width)}, {json.dumps(height)})));")
    result = subprocess.run(
        [NODE, "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    w, h = json.loads(result.stdout)
    return w, h


def to_nested(blocks: list[dict]) -> list[dict]:
    """Convert a flat block list (parent_id refs) to nested dicts (children).

    The JS renderer takes a flat list; the Python renderer takes nested dicts.
    Children keep their document order in both.
    """
    node_by_id: dict[str, dict] = {}
    for b in blocks:
        node = dict(b)
        node["children"] = []
        node_by_id[b["id"]] = node
    roots: list[dict] = []
    for b in blocks:
        node = node_by_id[b["id"]]
        if b.get("parent_id") and b["parent_id"] in node_by_id:
            node_by_id[b["parent_id"]]["children"].append(node)
        else:
            roots.append(node)
    return roots


def test_parity_simple_blocks():
    blocks = [
        {"id": "b1", "block_type": "header", "x": 0, "y": 0, "width": 30, "height": 3,
         "content": "My App", "border_style": "solid", "order": 0},
        {"id": "b2", "block_type": "content", "x": 0, "y": 3, "width": 30, "height": 6,
         "content": "Main content area", "border_style": "solid", "order": 1},
        {"id": "b3", "block_type": "button", "x": 2, "y": 10, "width": 12, "height": 1,
         "content": "Submit", "border_style": "dashed", "order": 2},
    ]
    # Python render_simple takes nested dicts (no children here — same shape)
    py_blocks = [{k: v for k, v in b.items() if k != "id"} for b in blocks]
    assert render_js(blocks, 40, 14) == PseudoGraphicRenderer.render_simple(py_blocks, 40, 14)


def test_parity_all_border_styles():
    for style in ["solid", "dashed", "dotted", "double", "none"]:
        blocks = [{"id": "b1", "block_type": "box", "x": 1, "y": 1, "width": 12, "height": 4,
                   "content": f"style {style}", "border_style": style, "order": 0}]
        py_blocks = [{k: v for k, v in b.items() if k != "id"} for b in blocks]
        assert render_js(blocks, 30, 8) == PseudoGraphicRenderer.render_simple(py_blocks, 30, 8), style


def test_parity_fill():
    """Fill (meta.fill) renders identically in both renderers."""
    cases = [
        # (block_type, meta, content, border_style)
        ("box", {"fill": "░"}, "", "solid"),
        ("box", {"fill": "█"}, "Hi", "solid"),
        ("box", {"fill": "·"}, "Hello World", "solid"),
        ("box", {"fill": " "}, "", "solid"),   # space fill (erases below)
        ("box", {"fill": "▒"}, "", "none"),
        ("header", {"fill": "▒"}, "Header", "double"),
        ("footer", {"fill": "▓"}, "", "dashed"),
        ("sidebar", {"fill": "░"}, "Side", "solid"),
        ("content", {"fill": "×"}, "Some content here that wraps", "solid"),
        ("grid", {"fill": "░"}, "", "dotted"),
        ("image", {"fill": "█"}, "", "solid"),
        ("box", {"fill": "░"}, "x", "none"),
        ("box", {"fill": "ab"}, "x", "solid"),  # invalid: more than one cell
        ("box", {"fill": ""}, "", "solid"),     # invalid: empty
        ("box", {"fill": 5}, "", "solid"),      # invalid: not a string
        # Framed types added to the matrix (task 0073)
        ("button", {"fill": "░"}, "Btn", "solid"),
        ("button", {"fill": "░"}, "Btn", "none"),
        ("text", {"fill": "░"}, "t", "none"),
        ("text", {"fill": "░"}, "Hello", "solid"),
        ("input", {"fill": "░"}, "", "solid"),
        ("textarea", {"fill": "▒"}, "", "solid"),
        ("textarea", {"fill": "▒"}, "Some text", "dashed"),
        ("divider", {"fill": "░"}, "", "solid"),     # not in the matrix
        ("hline", {"fill": "░"}, "", "solid"),       # not in the matrix
        ("vline", {"fill": "░"}, "", "solid"),       # not in the matrix
    ]
    for block_type, meta, content, base in cases:
        blocks = [{"id": "b1", "block_type": block_type, "x": 0, "y": 0,
                   "width": 12, "height": 5, "content": content,
                   "border_style": base, "meta": meta, "order": 0}]
        py_blocks = [{k: v for k, v in b.items() if k != "id"} for b in blocks]
        assert render_js(blocks, 30, 8) == PseudoGraphicRenderer.render_simple(py_blocks, 30, 8), \
            (block_type, meta, content, base)


def test_parity_fill_children_container():
    """A filled container with children: the child overwrites the fill."""
    js_blocks = [
        {"id": "p", "block_type": "box", "x": 0, "y": 0, "width": 20, "height": 6,
         "content": "", "border_style": "solid", "meta": {"fill": "░"}, "order": 0},
        {"id": "c", "block_type": "text", "x": 1, "y": 1, "width": 8, "height": 1,
         "content": "Hello", "border_style": "none", "parent_id": "p", "order": 0},
    ]
    py_blocks = [{
        "block_type": "box", "x": 0, "y": 0, "width": 20, "height": 6,
        "content": "", "border_style": "solid", "meta": {"fill": "░"}, "order": 0,
        "children": [
            {"block_type": "text", "x": 1, "y": 1, "width": 8, "height": 1,
             "content": "Hello", "border_style": "none", "order": 0},
        ],
    }]
    assert render_js(js_blocks, 30, 8) == PseudoGraphicRenderer.render_simple(py_blocks, 30, 8)


def test_parity_fill_space_erases_block_below():
    """A space fill erases the block underneath — identical in both
    renderers (the show-through case)."""
    js_blocks = [
        {"id": "a", "block_type": "box", "x": 0, "y": 0, "width": 12, "height": 3,
         "content": "ABCDEFGHIJ", "border_style": "solid", "order": 0},
        {"id": "b", "block_type": "box", "x": 0, "y": 0, "width": 12, "height": 3,
         "content": "", "border_style": "solid", "meta": {"fill": " "}, "order": 1},
    ]
    py_blocks = [{k: v for k, v in b.items() if k != "id"} for b in js_blocks]
    assert render_js(js_blocks, 40, 12) == PseudoGraphicRenderer.render_simple(py_blocks, 40, 12)


def test_parity_lines():
    blocks = [
        {"id": "h1", "block_type": "hline", "x": 2, "y": 2, "width": 15, "height": 1,
         "content": "", "border_style": "double", "order": 0},
        {"id": "v1", "block_type": "vline", "x": 20, "y": 1, "width": 1, "height": 8,
         "content": "", "border_style": "dotted", "order": 1},
        {"id": "h2", "block_type": "hline", "x": 5, "y": 10, "width": 10, "height": 1,
         "content": "", "border_style": "none", "order": 2},
    ]
    py_blocks = [{k: v for k, v in b.items() if k != "id"} for b in blocks]
    assert render_js(blocks, 40, 12) == PseudoGraphicRenderer.render_simple(py_blocks, 40, 12)


def test_parity_arrows():
    """Arrows (meta.arrow_start / meta.arrow_end) render identically."""
    cases = [
        # (block_type, meta, border_style, width, height)
        ("hline", {"arrow_start": "arrow", "arrow_end": "arrow"}, "solid", 8, 1),
        ("hline", {"arrow_start": "arrow-open", "arrow_end": "arrow-open"}, "solid", 8, 1),
        ("hline", {"arrow_start": "diamond", "arrow_end": "diamond-open"}, "solid", 8, 1),
        ("hline", {"arrow_end": "circle"}, "dashed", 5, 1),
        ("hline", {"arrow_start": "circle-open"}, "dotted", 3, 1),
        ("hline", {"arrow_start": "diamond", "arrow_end": "arrow"}, "double", 6, 1),
        ("vline", {"arrow_start": "arrow", "arrow_end": "arrow"}, "solid", 1, 8),
        ("vline", {"arrow_start": "arrow-open", "arrow_end": "circle"}, "solid", 1, 8),
        ("vline", {"arrow_end": "diamond"}, "dashed", 1, 5),
        ("vline", {"arrow_start": "circle-open"}, "double", 1, 3),
        ("hline", {"arrow_start": "arrow", "arrow_end": "arrow"}, "solid", 1, 1),  # too short
        ("hline", {"arrow_start": "diamond", "arrow_end": "diamond"}, "solid", 2, 1),  # exactly 2
        ("hline", {"arrow_start": "foo", "arrow_end": "bar"}, "solid", 6, 1),  # invalid
        ("hline", {"arrow_start": "double", "arrow_end": "double"}, "solid", 6, 1),  # legacy value
        ("box", {"arrow_start": "arrow", "arrow_end": "diamond"}, "solid", 8, 3),  # not a line
        ("button", {"arrow_start": "arrow"}, "solid", 8, 1),  # not a line
    ]
    for block_type, meta, base, w, h in cases:
        blocks = [{"id": "b1", "block_type": block_type, "x": 0, "y": 0,
                   "width": w, "height": h, "content": "",
                   "border_style": base, "meta": meta, "order": 0}]
        py_blocks = [{k: v for k, v in b.items() if k != "id"} for b in blocks]
        assert render_js(blocks, 30, 12) == PseudoGraphicRenderer.render_simple(py_blocks, 30, 12), \
            (block_type, meta, base)


def test_parity_alignment():
    """text_align / vertical_align render identically."""
    cases = [
        # (block_type, meta, content, border_style, width, height)
        ("box", {"text_align": "center"}, "Hi", "solid", 10, 4),
        ("box", {"text_align": "right"}, "Hi", "solid", 10, 4),
        ("box", {"vertical_align": "middle"}, "Hi", "solid", 10, 5),
        ("box", {"vertical_align": "bottom"}, "Hi", "solid", 10, 5),
        ("box", {"text_align": "center", "vertical_align": "middle"}, "Hi", "solid", 10, 5),
        ("box", {"text_align": "right", "vertical_align": "bottom"}, "Hello World", "solid", 10, 5),
        ("box", {"text_align": "center", "fill": "░"}, "Hi", "solid", 10, 4),
        ("box", {"vertical_align": "bottom", "fill": "█"}, "a\nb\nc", "solid", 10, 4),
        ("box", {"text_align": "center"}, "Hi", "none", 10, 4),
        ("text", {"text_align": "right", "vertical_align": "middle"}, "t", "none", 10, 5),
        ("header", {"text_align": "center"}, "Header", "double", 20, 4),
        ("button", {"text_align": "center"}, "Button", "solid", 14, 2),
        ("button", {"text_align": "right"}, "Button", "dashed", 14, 3),
        ("button", {"vertical_align": "bottom"}, "Button", "solid", 14, 3),  # no-op: one line, one inner row
        ("button", {}, "hi\nthere", "solid", 7, 4),  # multiline, default center/middle
        ("button", {"vertical_align": "top"}, "hi\nthere", "solid", 7, 6),
        ("button", {"vertical_align": "bottom"}, "hi\nthere", "dashed", 7, 6),
        ("button", {"text_align": "left"}, "hi\nthere", "solid", 7, 4),
        ("button", {"text_align": "right", "vertical_align": "middle"}, "hi\nthere", "double", 7, 6),
        ("button", {}, "A very long label", "solid", 10, 3),  # wrap + clip
        ("button", {}, "a\nb", "solid", 12, 1),  # multiline clipped to h=1
        ("button", {}, "hi\nthere", "none", 5, 2),  # no border, whole block inner
        ("hline", {"text_align": "center"}, "", "solid", 8, 1),  # lines ignore alignment
        ("vline", {"vertical_align": "bottom"}, "", "solid", 1, 8),
    ]
    for block_type, meta, content, base, w, h in cases:
        blocks = [{"id": "b1", "block_type": block_type, "x": 0, "y": 0,
                   "width": w, "height": h, "content": content,
                   "border_style": base, "meta": meta, "order": 0}]
        py_blocks = [{k: v for k, v in b.items() if k != "id"} for b in blocks]
        assert render_js(blocks, 30, 12) == PseudoGraphicRenderer.render_simple(py_blocks, 30, 12), \
            (block_type, meta, content, base)


def test_parity_hide_text():
    """meta.hide_text (content/hint/placeholder/label suppression) renders
    identically in both renderers."""
    cases = [
        # (block_type, meta, content, border_style, width, height)
        ("box", {"hide_text": True}, "Hi", "solid", 10, 4),
        ("box", {"hide_text": True}, "", "solid", 10, 4),  # hint suppressed
        ("box", {"hide_text": False}, "Hi", "solid", 10, 4),  # explicit false
        ("box", {"hide_text": True, "fill": "░"}, "Hi", "solid", 10, 4),  # fill stays
        ("box", {"hide_text": True, "fill": " "}, "", "solid", 10, 4),  # space fill stays
        ("box", {"hide_text": True, "text_align": "center"}, "Hello World", "solid", 10, 5),
        ("box", {"hide_text": True}, "Hi", "none", 10, 4),
        ("content", {"hide_text": True}, "", "solid", 12, 4),  # lorem suppressed
        ("content", {"hide_text": True}, "Real text", "solid", 12, 4),
        ("header", {"hide_text": True}, "Header", "double", 20, 3),
        ("button", {"hide_text": True}, "Button", "solid", 16, 1),
        ("button", {"hide_text": True}, "Button", "solid", 16, 2),
        ("button", {"hide_text": True}, "Button", "solid", 16, 4),
        ("button", {"hide_text": True}, "hi\nthere", "solid", 12, 3),
        ("button", {"hide_text": True}, "Button", "none", 16, 2),
        ("text", {"hide_text": True}, "Hi", "none", 10, 2),
        ("text", {"hide_text": True}, "Hi", "solid", 10, 2),
        ("input", {"hide_text": True}, "", "solid", 10, 3),  # hint suppressed
        ("image", {"hide_text": True}, "", "solid", 10, 3),  # hint suppressed
        ("divider", {"hide_text": True}, "or", "solid", 20, 1),
        ("divider", {"hide_text": True}, "a\nbb\nccc", "solid", 20, 3),
        ("divider", {"hide_text": True, "text_align": "left"}, "or", "dashed", 20, 2),
        ("divider", {"hide_text": True}, "or", "none", 20, 1),  # fully empty
        ("hline", {"hide_text": True}, "", "solid", 8, 1),  # lines ignore it
        ("vline", {"hide_text": True}, "", "solid", 1, 8),
    ]
    for block_type, meta, content, base, w, h in cases:
        blocks = [{"id": "b1", "block_type": block_type, "x": 0, "y": 0,
                   "width": w, "height": h, "content": content,
                   "border_style": base, "meta": meta, "order": 0}]
        py_blocks = [{k: v for k, v in b.items() if k != "id"} for b in blocks]
        assert render_js(blocks, 30, 12) == PseudoGraphicRenderer.render_simple(py_blocks, 30, 12), \
            (block_type, meta, content, base)


def test_parity_text_block_size():
    """The text fit size (autosize) must agree between the renderers."""
    from boxframe.services.renderer import text_block_size
    cases = [
        ("", "none"),
        ("", "solid"),
        ("hi", "none"),
        ("hi", "solid"),
        ("hi", "double"),
        ("hello\nworld", "none"),
        ("hello\nworld", "dashed"),
        ("ab\ncdef", "dotted"),
        ("a\n", "none"),
        ("  spaced  ", "solid"),
    ]
    for content, style in cases:
        assert text_block_size(content, style) == text_size_js(content, style), (content, style)


def test_parity_divider_ascii():
    """Dividers (variant E, tasks/0003) render identically in both renderers."""
    cases = [
        # (content, meta, border_style, width, height)
        ("", None, "solid", 20, 3),                      # empty: N parallel lines
        ("or", None, "solid", 20, 1),                    # default center
        ("a\nbb\nccc", None, "solid", 20, 3),            # multiline, per-line align
        ("  a  \n  bb  \n  ccc  ", None, "solid", 20, 3),  # spaces spread the line
        ("a\nbb\nccc", {"text_align": "left"}, "solid", 20, 3),
        ("a\nbb\nccc", {"text_align": "right"}, "solid", 20, 3),
        ("abcdefghij", None, "solid", 8, 1),             # truncation to width
        ("a\nbb\nccc\ndddd", None, "solid", 20, 2),      # more lines than height
        ("x", None, "dashed", 20, 2),
        ("x", None, "dotted", 20, 2),
        ("x", None, "double", 20, 2),
        ("or", None, "none", 20, 1),                     # invisible line, label drawn
        ("or", {"arrow_start": "arrow", "fill": "░"}, "solid", 20, 1),  # meta ignored
        # Vertical alignment (default middle — unlike box's top)
        ("or", None, "solid", 20, 3),                    # default middle
        ("or", {"vertical_align": "top"}, "solid", 20, 3),
        ("or", {"vertical_align": "bottom"}, "solid", 20, 3),
        ("a\nbb", {"vertical_align": "middle"}, "solid", 20, 5),  # multiline block shift
        ("a\nbb\nccc\ndddd", {"vertical_align": "bottom"}, "solid", 20, 2),  # overflow: no shift
        ("a\nbb\nc", {"text_align": "left", "vertical_align": "bottom"}, "dashed", 12, 5),
    ]
    for content, meta, base, w, h in cases:
        block = {"id": "b1", "block_type": "divider", "x": 0, "y": 0,
                 "width": w, "height": h, "content": content,
                 "border_style": base, "order": 0}
        if meta is not None:
            block["meta"] = meta
        py_blocks = [{k: v for k, v in block.items() if k != "id"}]
        assert render_js([block], 40, 12) == PseudoGraphicRenderer.render_simple(py_blocks, 40, 12), \
            (content, meta, base, w, h)


def test_parity_divider_in_container():
    """A divider as a child is clipped to the container's inner area."""
    js_blocks = [
        {"id": "p", "block_type": "box", "x": 0, "y": 0, "width": 12, "height": 6,
         "content": "", "border_style": "solid", "order": 0},
        {"id": "d", "block_type": "divider", "x": 0, "y": 1, "width": 10, "height": 2,
         "content": "wide", "border_style": "solid", "parent_id": "p", "order": 0},
    ]
    assert render_js(js_blocks, 40, 12) == PseudoGraphicRenderer.render_simple(
        to_nested(js_blocks), 40, 12
    )


def test_parity_divider_html():
    """The divider HTML overlay (line segments) matches byte-for-byte."""
    cases = [
        # (content, meta, border_style, width, height)
        ("", None, "solid", 10, 3),                      # one full segment per row
        ("or\n", None, "dashed", 20, 2),                 # segments around the label
        ("abcd", None, "solid", 4, 1),                   # label fills the row
        ("a\nbb\nccc", {"text_align": "left"}, "double", 20, 3),
        ("  a  ", None, "dotted", 20, 1),                # spaces count as label cells
        # Vertical alignment: the segments follow the label's row shift
        ("or", None, "solid", 20, 3),                    # default middle
        ("or", {"vertical_align": "top"}, "solid", 20, 3),
        ("or", {"vertical_align": "bottom"}, "dashed", 20, 3),
        ("a\nbb", {"vertical_align": "middle"}, "double", 20, 5),
    ]
    for content, meta, base, w, h in cases:
        block = {"id": "b1", "block_type": "divider", "x": 0, "y": 0,
                 "width": w, "height": h, "content": content,
                 "border_style": base, "order": 0}
        if meta is not None:
            block["meta"] = meta
        assert render_js_html([block]) == PseudoGraphicRenderer.render_html_preview(
            to_nested([block])
        ), (content, meta, base, w, h)


def test_parity_divider_fit_size():
    """The divider grow-only fit size must agree between the renderers."""
    from boxframe.services.renderer import divider_fit_size
    cases = [
        ("", 20, 1),
        ("", 20, 3),
        ("a", 20, 3),
        ("a\nbb\nccc", 20, 1),
        ("a\nbb\nccc", 2, 3),
        ("a\nbb\nccc", 4, 3),
        ("a\n", 20, 1),
        ("  spaced  ", 5, 1),
    ]
    for content, w, h in cases:
        assert divider_fit_size(content, w, h) == divider_fit_size_js(content, w, h), \
            (content, w, h)


def test_parity_word_wrap():
    blocks = [{"id": "b1", "block_type": "box", "x": 0, "y": 0, "width": 14, "height": 6,
               "content": "The quick brown fox jumps over the lazy dog and keeps going",
               "border_style": "solid", "order": 0}]
    py_blocks = [{k: v for k, v in b.items() if k != "id"} for b in blocks]
    assert render_js(blocks, 30, 8) == PseudoGraphicRenderer.render_simple(py_blocks, 30, 8)


def test_parity_word_wrap_spaces():
    """Runs of spaces (formatting) are kept/dropped identically by both renderers."""
    blocks = [{"id": "b1", "block_type": "box", "x": 0, "y": 0, "width": 18, "height": 5,
               "content": "Name        Price\n  indented    text",
               "border_style": "solid", "order": 0}]
    py_blocks = [{k: v for k, v in b.items() if k != "id"} for b in blocks]
    assert render_js(blocks, 30, 8) == PseudoGraphicRenderer.render_simple(py_blocks, 30, 8)


def test_parity_order_overlap():
    blocks = [
        {"id": "low", "block_type": "box", "x": 0, "y": 0, "width": 10, "height": 5,
         "content": "LOW", "border_style": "solid", "order": 0},
        {"id": "high", "block_type": "box", "x": 2, "y": 1, "width": 10, "height": 5,
         "content": "HIGH", "border_style": "solid", "order": 10},
    ]
    py_blocks = [{k: v for k, v in b.items() if k != "id"} for b in blocks]
    assert render_js(blocks, 30, 8) == PseudoGraphicRenderer.render_simple(py_blocks, 30, 8)


def test_parity_children_order_overlap():
    """Children inside a container render by order (z-index), not position:
    the higher-order child overwrites the lower one at the overlap, in both
    renderers, even when the higher-order child is positioned above."""
    js_blocks = [
        {"id": "p", "block_type": "box", "x": 0, "y": 0, "width": 20, "height": 8,
         "content": "", "border_style": "solid", "order": 0},
        {"id": "high", "block_type": "box", "x": 2, "y": 1, "width": 10, "height": 3,
         "content": "HIGH", "border_style": "solid", "parent_id": "p", "order": 10},
        {"id": "low", "block_type": "box", "x": 2, "y": 2, "width": 10, "height": 3,
         "content": "LOW", "border_style": "solid", "parent_id": "p", "order": 0},
        {"id": "t_high", "block_type": "text", "x": 12, "y": 1, "width": 6, "height": 2,
         "content": "TOP", "border_style": "none", "parent_id": "p", "order": 5},
        {"id": "t_low", "block_type": "text", "x": 12, "y": 1, "width": 6, "height": 2,
         "content": "BOT", "border_style": "none", "parent_id": "p", "order": 1},
    ]
    py_blocks = [{
        "block_type": "box", "x": 0, "y": 0, "width": 20, "height": 8,
        "content": "", "border_style": "solid", "order": 0,
        "children": [
            {"block_type": "box", "x": 2, "y": 1, "width": 10, "height": 3,
             "content": "HIGH", "border_style": "solid", "order": 10},
            {"block_type": "box", "x": 2, "y": 2, "width": 10, "height": 3,
             "content": "LOW", "border_style": "solid", "order": 0},
            {"block_type": "text", "x": 12, "y": 1, "width": 6, "height": 2,
             "content": "TOP", "border_style": "none", "order": 5},
            {"block_type": "text", "x": 12, "y": 1, "width": 6, "height": 2,
             "content": "BOT", "border_style": "none", "order": 1},
        ],
    }]
    assert render_js(js_blocks, 40, 12) == PseudoGraphicRenderer.render_simple(py_blocks, 40, 12)


def test_parity_nested_blocks():
    """Nested children: JS takes a flat list with parent_id, Python takes children inline."""
    js_blocks = [
        {"id": "p", "block_type": "box", "x": 0, "y": 0, "width": 24, "height": 8,
         "content": "", "border_style": "solid", "order": 0},
        {"id": "c1", "block_type": "button", "x": 1, "y": 1, "width": 10, "height": 2,
         "content": "Click", "border_style": "dashed", "parent_id": "p", "order": 0},
        {"id": "c2", "block_type": "text", "x": 1, "y": 4, "width": 12, "height": 2,
         "content": "Hello world", "border_style": "none", "parent_id": "p", "order": 1},
    ]
    py_blocks = [{
        "block_type": "box", "x": 0, "y": 0, "width": 24, "height": 8,
        "content": "", "border_style": "solid", "order": 0,
        "children": [
            {"block_type": "button", "x": 1, "y": 1, "width": 10, "height": 2,
             "content": "Click", "border_style": "dashed", "order": 0},
            {"block_type": "text", "x": 1, "y": 4, "width": 12, "height": 2,
             "content": "Hello world", "border_style": "none", "order": 1},
        ],
    }]
    assert render_js(js_blocks, 40, 12) == PseudoGraphicRenderer.render_simple(py_blocks, 40, 12)


def test_parity_deep_nesting():
    """ASCII: grandchildren (3+ levels) render identically in both renderers."""
    js_blocks = [
        {"id": "p", "block_type": "box", "x": 0, "y": 0, "width": 24, "height": 10,
         "content": "", "border_style": "solid", "order": 0},
        {"id": "c", "block_type": "box", "x": 1, "y": 1, "width": 16, "height": 6,
         "content": "", "border_style": "solid", "parent_id": "p", "order": 0},
        {"id": "g", "block_type": "text", "x": 1, "y": 1, "width": 6, "height": 1,
         "content": "Deep", "border_style": "none", "parent_id": "c", "order": 0},
    ]
    assert render_js(js_blocks, 40, 14) == PseudoGraphicRenderer.render_simple(
        to_nested(js_blocks), 40, 14
    )


def test_parity_borderless_container_children():
    """ASCII: children of a borderless container (1-cell padding, inner
    clip) render identically in both renderers."""
    js_blocks = [
        {"id": "p", "block_type": "box", "x": 0, "y": 0, "width": 20, "height": 8,
         "content": "", "border_style": "none", "order": 0},
        {"id": "c1", "block_type": "content", "x": 2, "y": 2, "width": 10, "height": 3,
         "content": "", "border_style": "solid", "parent_id": "p", "order": 0},
    ]
    assert render_js(js_blocks, 40, 12) == PseudoGraphicRenderer.render_simple(
        to_nested(js_blocks), 40, 12
    )

    # A child bigger than the borderless parent is clipped to the inner area
    js_blocks = [
        {"id": "p", "block_type": "box", "x": 0, "y": 0, "width": 10, "height": 4,
         "content": "", "border_style": "none", "order": 0},
        {"id": "c", "block_type": "box", "x": 0, "y": 0, "width": 20, "height": 10,
         "content": "", "border_style": "solid", "parent_id": "p", "order": 0},
    ]
    assert render_js(js_blocks, 40, 12) == PseudoGraphicRenderer.render_simple(
        to_nested(js_blocks), 40, 12
    )

    # Borderless containers compose (3 levels, all borderless)
    js_blocks = [
        {"id": "p", "block_type": "box", "x": 0, "y": 0, "width": 24, "height": 10,
         "content": "", "border_style": "none", "order": 0},
        {"id": "c", "block_type": "box", "x": 1, "y": 1, "width": 16, "height": 6,
         "content": "", "border_style": "none", "parent_id": "p", "order": 0},
        {"id": "g", "block_type": "text", "x": 1, "y": 1, "width": 6, "height": 1,
         "content": "Deep", "border_style": "none", "parent_id": "c", "order": 0},
    ]
    assert render_js(js_blocks, 40, 14) == PseudoGraphicRenderer.render_simple(
        to_nested(js_blocks), 40, 14
    )


def test_parity_button_heights():
    """Buttons of all heights (h=1 [label], h=2 no top border, h>=3 full box),
    multiline labels, and manual resizes smaller than the fit (task 0060)."""
    blocks = [
        {"id": "b1", "block_type": "button", "x": 0, "y": 0, "width": 16, "height": 1,
         "content": "Button", "border_style": "solid", "order": 0},
        {"id": "b2", "block_type": "button", "x": 0, "y": 2, "width": 16, "height": 2,
         "content": "Button", "border_style": "dashed", "order": 1},
        {"id": "b3", "block_type": "button", "x": 0, "y": 5, "width": 16, "height": 3,
         "content": "Button", "border_style": "double", "order": 2},
        {"id": "b4", "block_type": "button", "x": 0, "y": 9, "width": 16, "height": 5,
         "content": "Button", "border_style": "solid", "order": 3},
        {"id": "b5", "block_type": "button", "x": 20, "y": 0, "width": 10, "height": 4,
         "content": "A very long label", "border_style": "none", "order": 4},
        {"id": "b6", "block_type": "button", "x": 20, "y": 5, "width": 7, "height": 4,
         "content": "hi\nthere", "border_style": "solid", "order": 5},
        {"id": "b7", "block_type": "button", "x": 20, "y": 10, "width": 7, "height": 6,
         "content": "hi\nthere", "border_style": "solid",
         "meta": {"vertical_align": "bottom"}, "order": 6},
        {"id": "b8", "block_type": "button", "x": 30, "y": 5, "width": 10, "height": 3,
         "content": "A very long label", "border_style": "solid", "order": 7},
        {"id": "b9", "block_type": "button", "x": 30, "y": 9, "width": 3, "height": 1,
         "content": "", "border_style": "solid", "order": 8},
    ]
    py_blocks = [{k: v for k, v in b.items() if k != "id"} for b in blocks]
    assert render_js(blocks, 40, 14) == PseudoGraphicRenderer.render_simple(py_blocks, 40, 14)


def test_parity_button_block_size():
    """The button fit size (autosize) must agree between the renderers."""
    from boxframe.services.renderer import button_block_size
    cases = [
        ("", "none"),
        ("", "solid"),
        ("Button", "solid"),
        ("a", "solid"),
        ("a\nb", "solid"),
        ("hi\nthere", "solid"),
        ("hi\nthere", "dashed"),
        ("a\n", "solid"),
        ("  spaced  ", "solid"),
        ("hi", "none"),
        ("a\nbb", "none"),
    ]
    for content, style in cases:
        assert button_block_size(content, style) == button_size_js(content, style), (content, style)


def test_parity_grid_expansion():
    """Blocks outside the layout bounds expand the canvas identically."""
    blocks = [
        {"id": "b1", "block_type": "box", "x": 35, "y": 10, "width": 10, "height": 4,
         "content": "edge", "border_style": "solid", "order": 0},
        {"id": "h1", "block_type": "hline", "x": 30, "y": 0, "width": 20, "height": 1,
         "content": "", "border_style": "solid", "order": 1},
    ]
    py_blocks = [{k: v for k, v in b.items() if k != "id"} for b in blocks]
    assert render_js(blocks, 40, 14) == PseudoGraphicRenderer.render_simple(py_blocks, 40, 14)


def test_parity_grid_ascii():
    """Grids (variant 1 — partitions, todo-0005) render identically in
    both renderers — structured grids (meta cols/rows, 0069) and legacy
    grids (no cols/rows — the plain box path)."""
    cases = [
        # (meta, border_style, width, height)
        ({"cols": 3, "rows": 2}, "solid", 24, 8),            # new grid 3×2
        ({"cols": 4, "rows": 2}, "solid", 21, 7),            # remainder split
        ({"cols": 20, "rows": 2}, "solid", 10, 10),          # clamp cols
        ({"cols": 2, "rows": 20}, "solid", 10, 10),          # clamp rows
        ({"cols": 3, "rows": 2}, "none", 24, 8),             # no outer border
        ({"cols": 2, "rows": 2, "fill": "░"}, "solid", 12, 6),  # fill under partitions
        ({"cols": 1, "rows": 1}, "solid", 24, 8),            # no partitions
        ({"cols": 3, "rows": 2}, "double", 24, 8),           # double style
        ({"cols": 3, "rows": 2}, "dashed", 24, 8),           # dashed style
        ({"cols": 3, "rows": 2}, "dotted", 24, 8),           # dotted style
        ({"cols": 4}, "solid", 24, 8),                       # cols only (rows default)
        ({"cols": 3, "rows": 2}, "solid", 6, 4),             # small: clamped hard
        ({"cols": 3, "rows": 2}, "solid", 2, 2),             # degenerate: no inner
        ({"cols": 3, "rows": 2}, "solid", 1, 1),             # degenerate 1×1
        # Legacy grids (no cols/rows in meta — the plain box path, 0069)
        (None, "solid", 24, 8),                              # border + [grid] hint
        (None, "none", 24, 8),                               # borderless: empty
        (None, "double", 24, 8),                             # double frame + hint
        (None, "dashed", 24, 8),                             # dashed frame + hint
        (None, "dotted", 24, 8),                             # dotted frame + hint
        ({"fill": "░"}, "solid", 24, 8),                     # fill inset by border
        ({"cols": 0, "rows": -1}, "solid", 24, 8),           # invalid meta → legacy
        ({"cols": "3", "rows": 2.5}, "solid", 24, 8),        # invalid meta (non-int)
        (None, "solid", 2, 2),                               # degenerate: no inner
        (None, "solid", 1, 1),                               # degenerate 1×1
    ]
    for meta, base, w, h in cases:
        block = {"id": "b1", "block_type": "grid", "x": 0, "y": 0,
                 "width": w, "height": h, "content": "",
                 "border_style": base, "order": 0}
        if meta is not None:
            block["meta"] = meta
        py_blocks = [{k: v for k, v in block.items() if k != "id"}]
        assert render_js([block], 40, 12) == PseudoGraphicRenderer.render_simple(py_blocks, 40, 12), \
            (meta, base, w, h)


def test_parity_grid_content_and_hint():
    """A structured grid's content is not rendered and the hint is
    suppressed — identically in both renderers (0069)."""
    block = {"id": "b1", "block_type": "grid", "x": 0, "y": 0,
             "width": 24, "height": 8, "content": "hello world",
             "border_style": "solid", "meta": {"cols": 3, "rows": 2}, "order": 0}
    py_blocks = [{k: v for k, v in block.items() if k != "id"}]
    js = render_js([block], 40, 12)
    py = PseudoGraphicRenderer.render_simple(py_blocks, 40, 12)
    assert js == py
    assert "hello" not in js
    assert "[grid]" not in js


def test_parity_grid_legacy_content_and_hint():
    """A legacy grid (no cols/rows in meta) renders its content and the
    [grid] hint like a plain box — identically in both renderers (0069)."""
    block = {"id": "b1", "block_type": "grid", "x": 0, "y": 0,
             "width": 24, "height": 8, "content": "hello world",
             "border_style": "solid", "meta": {}, "order": 0}
    py_blocks = [{k: v for k, v in block.items() if k != "id"}]
    js = render_js([block], 40, 12)
    py = PseudoGraphicRenderer.render_simple(py_blocks, 40, 12)
    assert js == py
    assert "hello" in js
    assert "[grid]" not in js  # the content wins over the hint


def test_parity_grid_children():
    """Children inside a grid render over the partitions, identically in
    both renderers (clipped to the grid's inner area)."""
    js_blocks = [
        {"id": "g", "block_type": "grid", "x": 0, "y": 0, "width": 24, "height": 8,
         "content": "", "border_style": "solid", "meta": {"cols": 3, "rows": 2}, "order": 0},
        {"id": "c1", "block_type": "box", "x": 0, "y": 0, "width": 10, "height": 3,
         "content": "0123456789", "border_style": "solid", "parent_id": "g", "order": 0},
        {"id": "c2", "block_type": "text", "x": 12, "y": 4, "width": 8, "height": 2,
         "content": "cell", "border_style": "none", "parent_id": "g", "order": 1},
        {"id": "c3", "block_type": "box", "x": 18, "y": 1, "width": 20, "height": 10,
         "content": "big", "border_style": "dashed", "parent_id": "g", "order": 2},
    ]
    assert render_js(js_blocks, 40, 12) == PseudoGraphicRenderer.render_simple(
        to_nested(js_blocks), 40, 12
    )


def test_parity_grid_span():
    """Partitions under the children's rectangles are not drawn (0062) —
    identically in both renderers: aligned spans, a 2×2 span, a
    misaligned child, fill under the child, a child covering the whole
    inner area, and a borderless grid."""
    def grid_case(grid: dict, children: list[dict]) -> list[dict]:
        blocks = [grid]
        for i, c in enumerate(children):
            blocks.append(dict(c, id=f"c{i}", parent_id=grid["id"]))
        return blocks

    cases = [
        # aligned horizontal span (borderless child, 2 cells)
        ({"id": "g", "block_type": "grid", "x": 0, "y": 0, "width": 24, "height": 8,
          "content": "", "border_style": "solid", "meta": {"cols": 3, "rows": 2}, "order": 0},
         [{"block_type": "text", "x": 0, "y": 0, "width": 14, "height": 3,
           "content": "SPAN", "border_style": "none", "order": 0}]),
        # aligned vertical span
        ({"id": "g", "block_type": "grid", "x": 0, "y": 0, "width": 24, "height": 8,
          "content": "", "border_style": "solid", "meta": {"cols": 3, "rows": 2}, "order": 0},
         [{"block_type": "text", "x": 0, "y": 0, "width": 7, "height": 6,
           "content": "", "border_style": "none", "order": 0}]),
        # 2×2 span
        ({"id": "g", "block_type": "grid", "x": 0, "y": 0, "width": 24, "height": 8,
          "content": "", "border_style": "solid", "meta": {"cols": 3, "rows": 2}, "order": 0},
         [{"block_type": "text", "x": 0, "y": 0, "width": 14, "height": 6,
           "content": "", "border_style": "none", "order": 0}]),
        # misaligned child
        ({"id": "g", "block_type": "grid", "x": 0, "y": 0, "width": 24, "height": 8,
          "content": "", "border_style": "solid", "meta": {"cols": 3, "rows": 2}, "order": 0},
         [{"block_type": "text", "x": 2, "y": 2, "width": 10, "height": 3,
           "content": "", "border_style": "none", "order": 0}]),
        # fill under the child
        ({"id": "g", "block_type": "grid", "x": 0, "y": 0, "width": 12, "height": 6,
          "content": "", "border_style": "solid",
          "meta": {"cols": 2, "rows": 2, "fill": "░"}, "order": 0},
         [{"block_type": "text", "x": 0, "y": 0, "width": 10, "height": 2,
           "content": "", "border_style": "none", "order": 0}]),
        # child covering the whole inner area
        ({"id": "g", "block_type": "grid", "x": 0, "y": 0, "width": 24, "height": 8,
          "content": "", "border_style": "solid", "meta": {"cols": 3, "rows": 2}, "order": 0},
         [{"block_type": "text", "x": 0, "y": 0, "width": 22, "height": 6,
           "content": "", "border_style": "none", "order": 0}]),
        # borderless grid + span
        ({"id": "g", "block_type": "grid", "x": 0, "y": 0, "width": 24, "height": 8,
          "content": "", "border_style": "none", "meta": {"cols": 3, "rows": 2}, "order": 0},
         [{"block_type": "text", "x": 0, "y": 0, "width": 8, "height": 4,
           "content": "", "border_style": "none", "order": 0}]),
        # two children: one spanning, one in a single cell
        ({"id": "g", "block_type": "grid", "x": 0, "y": 0, "width": 24, "height": 8,
          "content": "", "border_style": "solid", "meta": {"cols": 3, "rows": 2}, "order": 0},
         [{"block_type": "text", "x": 0, "y": 0, "width": 14, "height": 3,
           "content": "SPAN", "border_style": "none", "order": 0},
          {"block_type": "box", "x": 16, "y": 4, "width": 6, "height": 2,
           "content": "ok", "border_style": "solid", "order": 1}]),
        # framed child spanning (its border over the suppressed partition)
        ({"id": "g", "block_type": "grid", "x": 0, "y": 0, "width": 24, "height": 8,
          "content": "", "border_style": "solid", "meta": {"cols": 3, "rows": 2}, "order": 0},
         [{"block_type": "box", "x": 0, "y": 0, "width": 14, "height": 3,
           "content": "0123456789", "border_style": "solid", "order": 0}]),
        # left edge flush with a partition (0066/0068: counts as touching)
        ({"id": "g", "block_type": "grid", "x": 0, "y": 0, "width": 38, "height": 11,
          "content": "", "border_style": "solid", "meta": {"cols": 3, "rows": 2}, "order": 0},
         [{"block_type": "box", "x": 12, "y": 0, "width": 14, "height": 3,
           "content": "lorem ipsum", "border_style": "double", "order": 0}]),
        # top edge flush with a partition (0066/0068: counts as touching)
        ({"id": "g", "block_type": "grid", "x": 0, "y": 0, "width": 38, "height": 11,
          "content": "", "border_style": "solid", "meta": {"cols": 3, "rows": 2}, "order": 0},
         [{"block_type": "box", "x": 12, "y": 4, "width": 14, "height": 3,
           "content": "lorem ipsum", "border_style": "double", "order": 0}]),
    ]
    for grid, children in cases:
        js_blocks = grid_case(grid, children)
        assert render_js(js_blocks, 40, 12) == PseudoGraphicRenderer.render_simple(
            to_nested(js_blocks), 40, 12
        ), (grid.get("meta"), [c.get("width") for c in children])


def test_parity_grid_custom_widths():
    """Custom column/row widths (0067) render identically in both
    renderers: uneven split, the last column absorbing a sum mismatch,
    an overflow clamped to >= 1 cell, invalid widths falling back to the
    even split, row heights, and span suppression on an uneven split."""
    cases = [
        # (meta, border_style, width, height, children)
        ({"cols": 3, "col_widths": [4, 10, 8]}, "solid", 24, 8, []),   # exact sum
        ({"cols": 3, "col_widths": [8, 8, 4]}, "solid", 24, 8, []),    # sum < inner
        ({"cols": 3, "col_widths": [10, 10, 10]}, "solid", 24, 8, []), # sum > inner
        ({"cols": 3, "col_widths": [1, 1, 20]}, "solid", 24, 8, []),   # clamp to >= 1
        ({"cols": 3, "col_widths": [4, 10]}, "solid", 24, 8, []),      # wrong length
        ({"cols": 3, "col_widths": [0, 10, 12]}, "solid", 24, 8, []),  # a zero
        ({"cols": 3, "col_widths": "4,10,8"}, "solid", 24, 8, []),     # not a list
        ({"rows": 2, "row_heights": [2, 4]}, "solid", 24, 8, []),      # row heights
        ({"cols": 3, "rows": 3, "col_widths": [2, 9, 11],
          "row_heights": [1, 2, 3]}, "dashed", 24, 8, []),             # both axes
        ({"cols": 3, "col_widths": [4, 10, 8]}, "none", 24, 8, []),    # borderless
        ({"cols": 3, "col_widths": [4, 10, 8], "fill": "░"}, "solid", 24, 8, []),
        # span suppression on an uneven split
        ({"cols": 3, "col_widths": [4, 10, 8], "rows": 2}, "solid", 24, 8,
         [{"block_type": "box", "x": 0, "y": 0, "width": 13, "height": 3,
           "content": "", "border_style": "solid", "order": 0}]),
        ({"cols": 3, "col_widths": [4, 10, 8], "rows": 2}, "solid", 24, 8,
         [{"block_type": "text", "x": 0, "y": 0, "width": 14, "height": 6,
           "content": "", "border_style": "none", "order": 0}]),
        # span with right/bottom edges flush with partitions (0068: a
        # right/bottom flush edge does not extend the span)
        ({"cols": 4, "rows": 4, "col_widths": [7, 13, 11, 5],
          "row_heights": [1, 3, 3, 2]}, "double", 38, 11,
         [{"block_type": "content", "x": 8, "y": 2, "width": 23, "height": 5,
           "content": "", "border_style": "solid", "order": 0}]),
    ]
    for meta, base, w, h, children in cases:
        block = {"id": "g", "block_type": "grid", "x": 0, "y": 0,
                 "width": w, "height": h, "content": "",
                 "border_style": base, "meta": meta, "order": 0}
        js_blocks = [block]
        for i, c in enumerate(children):
            js_blocks.append(dict(c, id=f"c{i}", parent_id="g"))
        assert render_js(js_blocks, 40, 12) == PseudoGraphicRenderer.render_simple(
            to_nested(js_blocks), 40, 12
        ), (meta, base, w, h, len(children))


def test_parity_no_dimensions():
    """Unset layout dimensions: the canvas is the 80×24 default floor."""
    blocks = [
        {"id": "b1", "block_type": "box", "x": 3, "y": 2, "width": 10, "height": 4,
         "content": "edge", "border_style": "solid", "order": 0},
        {"id": "h1", "block_type": "hline", "x": 0, "y": 8, "width": 12, "height": 1,
         "content": "", "border_style": "dashed", "order": 1},
    ]
    py_blocks = [{k: v for k, v in b.items() if k != "id"} for b in blocks]
    assert render_js(blocks, None, None) == PseudoGraphicRenderer.render_simple(py_blocks, None, None)


def test_parity_html_preview_nested():
    """HTML preview: children nested in the parent's .block-clip wrapper."""
    blocks = [
        {"id": "p", "block_type": "box", "x": 0, "y": 0, "width": 24, "height": 8,
         "content": "", "border_style": "solid", "order": 0},
        {"id": "c1", "block_type": "button", "x": 1, "y": 1, "width": 10, "height": 2,
         "content": "Click", "border_style": "dashed", "parent_id": "p", "order": 0},
        {"id": "c2", "block_type": "text", "x": 1, "y": 4, "width": 12, "height": 2,
         "content": "Hello", "border_style": "none", "parent_id": "p", "order": 1},
    ]
    assert render_js_html(blocks) == PseudoGraphicRenderer.render_html_preview(to_nested(blocks))


def test_parity_html_preview_box_in_box():
    """HTML preview: nested containers, each clipping its children."""
    blocks = [
        {"id": "outer", "block_type": "box", "x": 0, "y": 0, "width": 40, "height": 12,
         "content": "", "border_style": "solid", "order": 0},
        {"id": "inner", "block_type": "box", "x": 2, "y": 2, "width": 20, "height": 6,
         "content": "", "border_style": "dashed", "parent_id": "outer", "order": 0},
        {"id": "leaf", "block_type": "text", "x": 1, "y": 1, "width": 8, "height": 2,
         "content": "hi", "border_style": "none", "parent_id": "inner", "order": 0},
    ]
    assert render_js_html(blocks) == PseudoGraphicRenderer.render_html_preview(to_nested(blocks))


def test_parity_html_preview_child_bigger_than_parent():
    """HTML preview: an oversized child is still nested and clipped."""
    blocks = [
        {"id": "parent", "block_type": "box", "x": 0, "y": 0, "width": 10, "height": 4,
         "content": "", "border_style": "solid", "order": 0},
        {"id": "big", "block_type": "box", "x": 2, "y": 1, "width": 30, "height": 10,
         "content": "", "border_style": "dashed", "parent_id": "parent", "order": 0},
    ]
    assert render_js_html(blocks) == PseudoGraphicRenderer.render_html_preview(to_nested(blocks))


def _box_with_header_blocks(header: dict, box_w: int = 20, box_h: int = 8,
                            box_border: str = "solid") -> list[dict]:
    """A flat box + header-child pair (the attach parity fixture)."""
    h = dict(header)
    h.setdefault("id", "h")
    h["parent_id"] = "b"
    return [
        {"id": "b", "block_type": "box", "x": 0, "y": 0, "width": box_w, "height": box_h,
         "content": "", "border_style": box_border, "order": 0},
        h,
    ]


def test_parity_attached_header():
    """The attached-header render (todo-0007) matches byte-for-byte."""
    cases = [
        # (header, box_w, box_h, box_border)
        ({"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
          "content": "Title", "border_style": "solid"}, 20, 8, "solid"),
        ({"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 1,
          "content": "x", "border_style": "solid"}, 20, 8, "solid"),          # h=1: line only
        ({"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
          "content": "Title", "border_style": "solid"}, 20, 4, "solid"),      # ch > inner_h
        ({"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
          "content": "Title", "border_style": "solid"}, 20, 8, "none"),       # borderless parent
        ({"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
          "content": "", "border_style": "dashed"}, 20, 8, "solid"),          # dashed line
        ({"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
          "content": "Title", "border_style": "none"}, 20, 8, "solid"),       # no line
        ({"block_type": "header", "x": 0, "y": 2, "width": 18, "height": 3,
          "content": "Title", "border_style": "solid"}, 20, 8, "solid"),      # detached
        ({"block_type": "header", "x": 0, "y": 0, "width": 18, "height": 3,
          "content": "Title", "border_style": "solid"}, 20, 8, "solid"),      # exact touch (not attached)
        ({"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
          "content": "", "border_style": "solid"}, 20, 8, "solid"),           # [header] hint
        ({"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
          "content": "Title", "border_style": "solid",
          "meta": {"fill": "░"}}, 20, 8, "solid"),                            # fill
        ({"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
          "content": "Title", "border_style": "solid",
          "meta": {"hide_text": True}}, 20, 8, "solid"),                      # hide_text
        ({"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
          "content": "Title", "border_style": "solid",
          "meta": {"text_align": "center", "vertical_align": "middle"}}, 20, 8, "solid"),
    ]
    for header, bw, bh, bb in cases:
        blocks = _box_with_header_blocks(header, bw, bh, bb)
        assert render_js(blocks, 40, 12) == PseudoGraphicRenderer.render_simple(
            to_nested(blocks), 40, 12
        ), (header, bw, bh, bb)


def test_parity_attached_header_in_grid():
    """A header in a grid is out of scope — a plain box, identical output."""
    blocks = [
        {"id": "g", "block_type": "grid", "x": 0, "y": 0, "width": 24, "height": 8,
         "content": "", "border_style": "solid", "meta": {"cols": 3, "rows": 2}, "order": 0},
        {"id": "h", "block_type": "header", "x": 0, "y": 0, "width": 18, "height": 3,
         "content": "Title", "border_style": "solid", "parent_id": "g", "order": 0},
    ]
    assert render_js(blocks, 40, 12) == PseudoGraphicRenderer.render_simple(
        to_nested(blocks), 40, 12
    )


def test_parity_attached_header_html():
    """The attached-header HTML overlay (effective geometry + bottom line)
    matches byte-for-byte."""
    cases = [
        # (header, box_w, box_h, box_border)
        ({"block_type": "header", "x": 1, "y": -1, "width": 10, "height": 2,
          "content": "Title", "border_style": "solid"}, 30, 10, "solid"),
        ({"block_type": "header", "x": 1, "y": -1, "width": 10, "height": 2,
          "content": "", "border_style": "dashed"}, 30, 10, "solid"),
        ({"block_type": "header", "x": 1, "y": -1, "width": 10, "height": 2,
          "content": "", "border_style": "none"}, 30, 10, "solid"),
        ({"block_type": "header", "x": 1, "y": 2, "width": 10, "height": 2,
          "content": "Title", "border_style": "solid"}, 30, 10, "solid"),  # detached
        ({"block_type": "header", "x": 1, "y": 0, "width": 10, "height": 2,
          "content": "Title", "border_style": "solid"}, 30, 10, "solid"),  # exact touch (not attached)
        ({"block_type": "header", "x": 1, "y": -1, "width": 10, "height": 2,
          "content": "Title", "border_style": "solid"}, 30, 10, "none"),   # borderless parent
    ]
    for header, bw, bh, bb in cases:
        blocks = _box_with_header_blocks(header, bw, bh, bb)
        assert render_js_html(blocks) == PseudoGraphicRenderer.render_html_preview(
            to_nested(blocks)
        ), (header, bw, bh, bb)


def _box_with_footer_blocks(footer: dict, box_w: int = 20, box_h: int = 8,
                            box_border: str = "solid") -> list[dict]:
    """A flat box + footer-child pair (the attach parity fixture)."""
    f = dict(footer)
    f.setdefault("id", "f")
    f["parent_id"] = "b"
    return [
        {"id": "b", "block_type": "box", "x": 0, "y": 0, "width": box_w, "height": box_h,
         "content": "", "border_style": box_border, "order": 0},
        f,
    ]


def test_parity_attached_footer():
    """The attached-footer render (todo-0008) matches byte-for-byte."""
    cases = [
        # (footer, box_w, box_h, box_border)
        ({"block_type": "footer", "x": 0, "y": 4, "width": 18, "height": 3,
          "content": "Footer", "border_style": "solid"}, 20, 8, "solid"),
        ({"block_type": "footer", "x": 0, "y": 6, "width": 18, "height": 1,
          "content": "x", "border_style": "solid"}, 20, 8, "solid"),          # h=1: line only
        ({"block_type": "footer", "x": 0, "y": 0, "width": 18, "height": 3,
          "content": "Footer", "border_style": "solid"}, 20, 4, "solid"),     # ch > inner_h
        ({"block_type": "footer", "x": 0, "y": 4, "width": 18, "height": 3,
          "content": "Footer", "border_style": "solid"}, 20, 8, "none"),      # borderless parent
        ({"block_type": "footer", "x": 0, "y": 4, "width": 18, "height": 3,
          "content": "", "border_style": "dashed"}, 20, 8, "solid"),          # dashed line
        ({"block_type": "footer", "x": 0, "y": 4, "width": 18, "height": 3,
          "content": "Footer", "border_style": "none"}, 20, 8, "solid"),      # no line
        ({"block_type": "footer", "x": 0, "y": 1, "width": 18, "height": 3,
          "content": "Footer", "border_style": "solid"}, 20, 8, "solid"),     # detached
        ({"block_type": "footer", "x": 0, "y": 3, "width": 18, "height": 3,
          "content": "Footer", "border_style": "solid"}, 20, 8, "solid"),     # exact touch (not attached)
        ({"block_type": "footer", "x": 0, "y": 4, "width": 18, "height": 3,
          "content": "", "border_style": "solid"}, 20, 8, "solid"),           # [footer] hint
        ({"block_type": "footer", "x": 0, "y": 4, "width": 18, "height": 3,
          "content": "Footer", "border_style": "solid",
          "meta": {"fill": "░"}}, 20, 8, "solid"),                            # fill
        ({"block_type": "footer", "x": 0, "y": 4, "width": 18, "height": 3,
          "content": "Footer", "border_style": "solid",
          "meta": {"hide_text": True}}, 20, 8, "solid"),                      # hide_text
        ({"block_type": "footer", "x": 0, "y": 4, "width": 18, "height": 3,
          "content": "Footer", "border_style": "solid",
          "meta": {"text_align": "center", "vertical_align": "middle"}}, 20, 8, "solid"),
        ({"block_type": "footer", "x": 0, "y": 2, "width": 18, "height": 3,
          "content": "Footer", "border_style": "solid"}, 20, 6, "solid"),     # auto-attach (shrink)
    ]
    for footer, bw, bh, bb in cases:
        blocks = _box_with_footer_blocks(footer, bw, bh, bb)
        assert render_js(blocks, 40, 12) == PseudoGraphicRenderer.render_simple(
            to_nested(blocks), 40, 12
        ), (footer, bw, bh, bb)


def test_parity_attached_footer_in_grid():
    """A footer in a grid is out of scope — a plain box, identical output."""
    blocks = [
        {"id": "g", "block_type": "grid", "x": 0, "y": 0, "width": 24, "height": 8,
         "content": "", "border_style": "solid", "meta": {"cols": 3, "rows": 2}, "order": 0},
        {"id": "f", "block_type": "footer", "x": 0, "y": 0, "width": 18, "height": 3,
         "content": "Footer", "border_style": "solid", "parent_id": "g", "order": 0},
    ]
    assert render_js(blocks, 40, 12) == PseudoGraphicRenderer.render_simple(
        to_nested(blocks), 40, 12
    )


def test_parity_attached_footer_html():
    """The attached-footer HTML overlay (effective geometry + top line)
    matches byte-for-byte."""
    cases = [
        # (footer, box_w, box_h, box_border)
        ({"block_type": "footer", "x": 1, "y": 7, "width": 10, "height": 2,
          "content": "Footer", "border_style": "solid"}, 30, 10, "solid"),
        ({"block_type": "footer", "x": 1, "y": 7, "width": 10, "height": 2,
          "content": "", "border_style": "dashed"}, 30, 10, "solid"),
        ({"block_type": "footer", "x": 1, "y": 7, "width": 10, "height": 2,
          "content": "", "border_style": "none"}, 30, 10, "solid"),
        ({"block_type": "footer", "x": 1, "y": 5, "width": 10, "height": 2,
          "content": "Footer", "border_style": "solid"}, 30, 10, "solid"),  # detached
        ({"block_type": "footer", "x": 1, "y": 6, "width": 10, "height": 2,
          "content": "Footer", "border_style": "solid"}, 30, 10, "solid"),  # exact touch (not attached)
        ({"block_type": "footer", "x": 1, "y": 7, "width": 10, "height": 2,
          "content": "Footer", "border_style": "solid"}, 30, 10, "none"),   # borderless parent
    ]
    for footer, bw, bh, bb in cases:
        blocks = _box_with_footer_blocks(footer, bw, bh, bb)
        assert render_js_html(blocks) == PseudoGraphicRenderer.render_html_preview(
            to_nested(blocks)
        ), (footer, bw, bh, bb)


# ── sidebar-attach parity (todo-0009) ────────────────────────

def _box_with_sidebar_blocks(sidebar: dict, box_w: int = 20, box_h: int = 8,
                             box_border: str = "solid") -> list[dict]:
    """A flat box + sidebar-child pair (the attach parity fixture)."""
    s = dict(sidebar)
    s.setdefault("id", "s")
    s["parent_id"] = "b"
    return [
        {"id": "b", "block_type": "box", "x": 0, "y": 0, "width": box_w, "height": box_h,
         "content": "", "border_style": box_border, "order": 0},
        s,
    ]


def _box_with_corner_blocks(header: dict, sidebar: dict, box_w: int = 20,
                            box_h: int = 10, box_border: str = "solid") -> list[dict]:
    """A flat box + header-child + sidebar-child (the corner-dominance fixture)."""
    h = dict(header)
    h.setdefault("id", "h")
    h["parent_id"] = "b"
    s = dict(sidebar)
    s.setdefault("id", "s")
    s["parent_id"] = "b"
    return [
        {"id": "b", "block_type": "box", "x": 0, "y": 0, "width": box_w, "height": box_h,
         "content": "", "border_style": box_border, "order": 0},
        h,
        s,
    ]


def test_parity_attached_sidebar():
    """The attached-sidebar render (todo-0009) matches byte-for-byte."""
    cases = [
        # (sidebar, box_w, box_h, box_border)
        ({"block_type": "sidebar", "x": -1, "y": 0, "width": 6, "height": 3,
          "content": "Sidebar", "border_style": "solid"}, 20, 8, "solid"),
        ({"block_type": "sidebar", "x": 13, "y": 0, "width": 6, "height": 3,
          "content": "Sidebar", "border_style": "solid"}, 20, 8, "solid"),   # right attach
        ({"block_type": "sidebar", "x": -1, "y": 0, "width": 1, "height": 3,
          "content": "x", "border_style": "solid"}, 20, 8, "solid"),         # w==1 line only
        ({"block_type": "sidebar", "x": -1, "y": 0, "width": 20, "height": 3,
          "content": "wide", "border_style": "solid"}, 20, 8, "solid"),      # w > inner_w (clipped)
        ({"block_type": "sidebar", "x": -1, "y": 0, "width": 6, "height": 3,
          "content": "Sidebar", "border_style": "solid"}, 20, 8, "none"),    # borderless parent
        ({"block_type": "sidebar", "x": -1, "y": 0, "width": 6, "height": 3,
          "content": "", "border_style": "dashed"}, 20, 8, "solid"),         # dashed line
        ({"block_type": "sidebar", "x": -1, "y": 0, "width": 6, "height": 3,
          "content": "Sidebar", "border_style": "none"}, 20, 8, "solid"),    # no line
        ({"block_type": "sidebar", "x": 2, "y": 0, "width": 6, "height": 3,
          "content": "Sidebar", "border_style": "solid"}, 20, 8, "solid"),   # detached (0<=x, x+w<=inner_w)
        ({"block_type": "sidebar", "x": 0, "y": 0, "width": 6, "height": 3,
          "content": "Sidebar", "border_style": "solid"}, 20, 8, "solid"),   # exact left touch (not attached)
        ({"block_type": "sidebar", "x": 12, "y": 0, "width": 6, "height": 3,
          "content": "Sidebar", "border_style": "solid"}, 20, 8, "solid"),   # exact right touch (x+w==inner_w)
        ({"block_type": "sidebar", "x": -1, "y": 0, "width": 6, "height": 3,
          "content": "", "border_style": "solid"}, 20, 8, "solid"),          # [sidebar] hint
        ({"block_type": "sidebar", "x": -1, "y": 0, "width": 6, "height": 3,
          "content": "Sidebar", "border_style": "solid",
          "meta": {"fill": "░"}}, 20, 8, "solid"),                           # fill
        ({"block_type": "sidebar", "x": -1, "y": 0, "width": 6, "height": 3,
          "content": "Sidebar", "border_style": "solid",
          "meta": {"hide_text": True}}, 20, 8, "solid"),                     # hide_text
        ({"block_type": "sidebar", "x": -1, "y": 0, "width": 8, "height": 3,
          "content": "Sidebar", "border_style": "solid",
          "meta": {"text_align": "center", "vertical_align": "middle"}}, 20, 8, "solid"),
        ({"block_type": "sidebar", "x": -1, "y": 0, "width": 6, "height": 3,
          "content": "Sidebar", "border_style": "double"}, 20, 8, "solid"),  # mixed ╥/╨ (box solid, child double)
        ({"block_type": "sidebar", "x": -1, "y": 0, "width": 6, "height": 3,
          "content": "Sidebar", "border_style": "solid"}, 20, 8, "double"),  # mixed ╤/╧ (box double, child solid)
    ]
    for sidebar, bw, bh, bb in cases:
        blocks = _box_with_sidebar_blocks(sidebar, bw, bh, bb)
        assert render_js(blocks, 40, 14) == PseudoGraphicRenderer.render_simple(
            to_nested(blocks), 40, 14
        ), (sidebar, bw, bh, bb)


def test_parity_attached_corner():
    """The header/footer × sidebar corner dominance (todo-0009) matches
    byte-for-byte (trimming + inner T-junctions)."""
    corner_cases = [
        # (header, sidebar, note)
        ({"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
          "content": "Header", "border_style": "solid"},
         {"block_type": "sidebar", "x": -1, "y": 3, "width": 5, "height": 3,
          "content": "Side", "border_style": "solid"}, "header dominant (sidebar below)"),
        ({"block_type": "header", "x": 7, "y": -1, "width": 10, "height": 3,
          "content": "Header", "border_style": "solid"},
         {"block_type": "sidebar", "x": -1, "y": 0, "width": 6, "height": 3,
          "content": "Side", "border_style": "solid"}, "offset header, tie -> header dominant (effective rects collide)"),
        ({"block_type": "header", "x": -1, "y": -1, "width": 18, "height": 3,
          "content": "Header", "border_style": "solid"},
         {"block_type": "sidebar", "x": -1, "y": -1, "width": 6, "height": 3,
          "content": "Side", "border_style": "solid"}, "tie -> header dominant"),
        ({"block_type": "header", "x": -1, "y": -1, "width": 18, "height": 3,
          "content": "Header", "border_style": "solid", "order": 0},
         {"block_type": "sidebar", "x": -1, "y": -1, "width": 6, "height": 3,
          "content": "Side", "border_style": "solid", "order": 5}, "sidebar higher order -> sidebar dominant"),
        ({"block_type": "footer", "x": 0, "y": 7, "width": 18, "height": 3,
          "content": "Footer", "border_style": "solid"},
         {"block_type": "sidebar", "x": -1, "y": 0, "width": 5, "height": 3,
          "content": "Side", "border_style": "solid"}, "footer dominant (sidebar above)"),
        ({"block_type": "footer", "x": 6, "y": 8, "width": 12, "height": 2,
          "content": "Footer", "border_style": "solid"},
         {"block_type": "sidebar", "x": -1, "y": 0, "width": 5, "height": 3,
          "content": "Side", "border_style": "solid"}, "offset footer, tie -> merged corner (no double framing)"),
        ({"block_type": "header", "x": 7, "y": -1, "width": 12, "height": 3,
          "content": "Header", "border_style": "solid"},
         {"block_type": "sidebar", "x": 12, "y": 0, "width": 6, "height": 3,
          "content": "Side", "border_style": "solid"}, "right sidebar dominant (header left of it)"),
    ]
    for header, sidebar, _note in corner_cases:
        blocks = [
            {"id": "b", "block_type": "box", "x": 0, "y": 0, "width": 20, "height": 10,
             "content": "", "border_style": "solid", "order": 0},
        ]
        h = dict(header); h.setdefault("id", "h"); h["parent_id"] = "b"
        s = dict(sidebar); s.setdefault("id", "s"); s["parent_id"] = "b"
        blocks += [h, s]
        assert render_js(blocks, 40, 14) == PseudoGraphicRenderer.render_simple(
            to_nested(blocks), 40, 14
        ), _note


def test_parity_attached_corner_composition():
    """Corner trims that compose on BOTH sides of one attached block (a
    sidebar trimmed top+bottom by header+footer; a header trimmed left+right
    by two sidebars) match byte-for-byte — the opposite edge must be kept,
    not re-anchored at the box's inner edge (fixes the bleed of a line into
    the adjacent chrome block)."""
    three_way = [
        {"id": "b", "block_type": "box", "x": 0, "y": 0, "width": 20, "height": 10,
         "content": "", "border_style": "solid", "order": 0},
        {"id": "h", "block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
         "content": "H", "border_style": "solid", "order": 0, "parent_id": "b"},
        {"id": "f", "block_type": "footer", "x": 0, "y": 7, "width": 18, "height": 3,
         "content": "F", "border_style": "solid", "order": 0, "parent_id": "b"},
        {"id": "s", "block_type": "sidebar", "x": -1, "y": 0, "width": 5, "height": 3,
         "content": "S", "border_style": "solid", "order": 0, "parent_id": "b"},
    ]
    dual_sidebar = [
        {"id": "b", "block_type": "box", "x": 0, "y": 0, "width": 20, "height": 10,
         "content": "", "border_style": "solid", "order": 0},
        {"id": "h", "block_type": "header", "x": -1, "y": -1, "width": 18, "height": 3,
         "content": "H", "border_style": "solid", "order": 0, "parent_id": "b"},
        {"id": "sl", "block_type": "sidebar", "x": -1, "y": 0, "width": 4, "height": 3,
         "content": "L", "border_style": "solid", "order": 5, "parent_id": "b"},
        {"id": "sr", "block_type": "sidebar", "x": 15, "y": 0, "width": 4, "height": 3,
         "content": "R", "border_style": "solid", "order": 5, "parent_id": "b"},
    ]
    for blocks, note in ((three_way, "three-way"), (dual_sidebar, "dual-sidebar")):
        assert render_js(blocks, 40, 14) == PseudoGraphicRenderer.render_simple(
            to_nested(blocks), 40, 14
        ), note


def test_parity_attached_corner_mixed_styles():
    """Corner meeting junctions between chrome lines of DIFFERENT border
    styles (solid×double) match byte-for-byte — the meeting T honours the
    stem's own weight (╧╨/╞╟), not just the dominant's."""
    def corner(footer_style, sidebar_style, sidebar_order):
        return [
            {"id": "b", "block_type": "box", "x": 0, "y": 0, "width": 20,
             "height": 10, "content": "", "border_style": "solid", "order": 0},
            {"id": "f", "block_type": "footer", "x": 0, "y": 7, "width": 18,
             "height": 3, "content": "", "border_style": footer_style,
             "order": 0, "parent_id": "b"},
            {"id": "s", "block_type": "sidebar", "x": -1, "y": 0, "width": 5,
             "height": 3, "content": "", "border_style": sidebar_style,
             "order": sidebar_order, "parent_id": "b"},
        ]
    cases = {
        "footer-double/sidebar-solid (H dom)": corner("double", "solid", 0),
        "footer-solid/sidebar-double (H dom)": corner("solid", "double", 0),
        "sidebar-double dominant": corner("solid", "double", 5),
        "sidebar-solid dominant/footer-double": corner("double", "solid", 5),
        "dashed/double mix": corner("dashed", "double", 0),
        "double/dotted mix": corner("double", "dotted", 5),
    }
    for note, blocks in cases.items():
        assert render_js(blocks, 40, 14) == PseudoGraphicRenderer.render_simple(
            to_nested(blocks), 40, 14
        ), note


def test_parity_attached_sidebar_html():
    """The attached-sidebar HTML overlay (effective geometry + vertical
    line) matches byte-for-byte."""
    cases = [
        ({"block_type": "sidebar", "x": -1, "y": 1, "width": 5, "height": 4,
          "content": "Sidebar", "border_style": "solid"}, 30, 10, "solid"),
        ({"block_type": "sidebar", "x": 24, "y": 1, "width": 5, "height": 4,
          "content": "Sidebar", "border_style": "solid"}, 30, 10, "solid"),  # right attach
        ({"block_type": "sidebar", "x": -1, "y": 1, "width": 5, "height": 4,
          "content": "", "border_style": "dashed"}, 30, 10, "solid"),
        ({"block_type": "sidebar", "x": 2, "y": 1, "width": 5, "height": 4,
          "content": "Sidebar", "border_style": "solid"}, 30, 10, "solid"),  # detached
        ({"block_type": "sidebar", "x": -1, "y": 1, "width": 5, "height": 4,
          "content": "Sidebar", "border_style": "solid"}, 30, 10, "none"),   # borderless parent
    ]
    for sidebar, bw, bh, bb in cases:
        blocks = _box_with_sidebar_blocks(sidebar, bw, bh, bb)
        assert render_js_html(blocks) == PseudoGraphicRenderer.render_html_preview(
            to_nested(blocks)
        ), (sidebar, bw, bh, bb)


def test_parity_attached_corner_html():
    """Corner dominance (header/footer × sidebar trim) in the HTML overlay
    matches byte-for-byte. This is the single-source guarantee: the trimmed
    overlay divs — which the hover outline, selection outline and resize
    handle all ride on — must mirror the trimmed ASCII, not a per-block
    full-inner-extent stretch."""
    corner_cases = [
        # header dominant → sidebar trimmed at its top edge
        ({"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
          "content": "Header", "border_style": "solid"},
         {"block_type": "sidebar", "x": -1, "y": 3, "width": 5, "height": 3,
          "content": "Side", "border_style": "solid"}, "header dominant"),
        # tie (equal order) → header dominant, sidebar trimmed top
        ({"block_type": "header", "x": -1, "y": -1, "width": 18, "height": 3,
          "content": "Header", "border_style": "solid", "order": 0},
         {"block_type": "sidebar", "x": -1, "y": -1, "width": 6, "height": 3,
          "content": "Side", "border_style": "solid", "order": 0}, "tie -> header"),
        # sidebar higher order → header trimmed at its left edge
        ({"block_type": "header", "x": -1, "y": -1, "width": 18, "height": 3,
          "content": "Header", "border_style": "solid", "order": 0},
         {"block_type": "sidebar", "x": -1, "y": -1, "width": 6, "height": 3,
          "content": "Side", "border_style": "solid", "order": 5}, "sidebar dominant"),
        # right sidebar dominant → header trimmed at its right edge
        ({"block_type": "header", "x": 7, "y": -1, "width": 12, "height": 3,
          "content": "Header", "border_style": "solid"},
         {"block_type": "sidebar", "x": 12, "y": 0, "width": 6, "height": 3,
          "content": "Side", "border_style": "solid"}, "right sidebar dominant"),
        # footer × sidebar (bottom corner)
        ({"block_type": "footer", "x": 0, "y": 7, "width": 18, "height": 3,
          "content": "Footer", "border_style": "solid"},
         {"block_type": "sidebar", "x": -1, "y": 0, "width": 5, "height": 3,
          "content": "Side", "border_style": "solid"}, "footer dominant"),
        # mixed border styles at the meeting (double × solid)
        ({"block_type": "footer", "x": 0, "y": 7, "width": 18, "height": 3,
          "content": "Footer", "border_style": "double"},
         {"block_type": "sidebar", "x": -1, "y": 0, "width": 5, "height": 3,
          "content": "Side", "border_style": "solid", "order": 5}, "mixed styles"),
    ]
    for header, sidebar, _note in corner_cases:
        blocks = _box_with_corner_blocks(header, sidebar, 20, 10, "solid")
        assert render_js_html(blocks) == PseudoGraphicRenderer.render_html_preview(
            to_nested(blocks)
        ), _note


def test_parity_borderless_last_row_column_clamp():
    """Borderless blocks on the last canvas row/column (clamp by border
    need, not a hard grid - 2): the Python and JS ASCII output must match.

    A borderless block occupies a single row/column, so its origin may sit
    on the last one (grid - 1); a framed block still clamps to grid - 2.
    """
    cases = [
        # borderless text on the last row (y = canvas_height - 1)
        [{"id": "b1", "block_type": "text", "x": 5, "y": 39, "width": 6,
          "height": 1, "content": "Hello", "border_style": "none", "order": 0}],
        # borderless box h=1 on the last row
        [{"id": "b1", "block_type": "box", "x": 5, "y": 39, "width": 6,
          "height": 1, "content": "Hello", "border_style": "none", "order": 0}],
        # borderless block on the last column (the 80-column default floor)
        [{"id": "b1", "block_type": "text", "x": 79, "y": 5, "width": 1,
          "height": 1, "content": "H", "border_style": "none", "order": 0}],
        # framed h=1 on the last row still draws nothing (old clamp kept)
        [{"id": "b1", "block_type": "box", "x": 5, "y": 39, "width": 6,
          "height": 1, "content": "Hello", "border_style": "solid", "order": 0}],
        # framed block at the bottom edge grows the canvas (not clamped)
        [{"id": "b1", "block_type": "text", "x": 5, "y": 39, "width": 7,
          "height": 3, "content": "Hello", "border_style": "solid", "order": 0}],
    ]
    for blocks in cases:
        py_blocks = [{k: v for k, v in b.items() if k != "id"} for b in blocks]
        assert render_js(blocks, 40, 40) == PseudoGraphicRenderer.render_simple(
            py_blocks, 40, 40
        ), blocks

