"""Parity tests: Python and JS ASCII parsers must produce identical block lists.

The JS parser (boxframe/static/js/core/ascii_parser.js) is a port of
boxframe/services/ascii_parser.py used by the static (backend-less) editor.
These tests feed the same ASCII art through both implementations and compare
the resulting block lists (ignoring generated ids — comparing structure,
geometry, type, style, content, and parent-child relationships).

Requires Node.js on PATH — skipped otherwise.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from boxframe.services.ascii_parser import parse_ascii

NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(NODE is None, reason="node is not installed")

ASCII_PARSER_JS = str(
    Path(__file__).resolve().parent.parent
    / "boxframe" / "static" / "js" / "core" / "ascii_parser.js"
)


def parse_ascii_js(text: str) -> dict:
    """Parse ASCII art with the JS parser via a node one-liner."""
    script = (
        f"const {{ parseAscii }} = require({json.dumps(ASCII_PARSER_JS)});"
        f"const r = parseAscii({json.dumps(text)});"
        f"process.stdout.write(JSON.stringify(r));"
    )
    result = subprocess.run(
        [NODE, "-e", script],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(result.stdout)


def normalize_blocks(blocks: list[dict]) -> list[dict]:
    """Strip generated ids and map parent_id references to indices for comparison."""
    id_to_idx = {b["id"]: i for i, b in enumerate(blocks)}
    out = []
    for b in blocks:
        norm = {
            "block_type": b["block_type"],
            "x": b["x"],
            "y": b["y"],
            "width": b["width"],
            "height": b["height"],
            "content": b["content"],
            "border_style": b["border_style"],
            "meta": b.get("meta", {}),
            "parent_id": id_to_idx.get(b.get("parent_id")) if b.get("parent_id") else None,
            "order": b.get("order", 0),
        }
        out.append(norm)
    return out


# ── Test cases: (name, ascii_art) ────────────────────────────────────────

CASES = [
    (
        "single_box",
        "┌──────────┐\n│          │\n│  hello   │\n│          │\n└──────────┘",
    ),
    (
        "double_border",
        "╔════╗\n║    ║\n║    ║\n╚════╝",
    ),
    (
        "dashed_border",
        "┌┄┄┄┄┄┐\n┆     ┆\n┆     ┆\n└┄┄┄┄┄┘",
    ),
    (
        "two_boxes",
        "┌───┐   ┌───┐\n│   │   │   │\n└───┘   └───┘",
    ),
    (
        "nested_boxes",
        "┌─────────┐\n│ ┌───┐   │\n│ │   │   │\n│ └───┘   │\n└─────────┘",
    ),
    (
        "hline",
        "\n\n──────────\n\n",
    ),
    (
        "vline",
        "     │\n     │\n     │\n     │\n",
    ),
    (
        "divider_with_label",
        "──────or──────\n",
    ),
    (
        "button_h1",
        "  [Click]  \n",
    ),
    (
        "grid_basic",
        "┌──────────┐\n│    │     │\n│    │     │\n├────┼─────┤\n│    │     │\│    │     │\n└──────────┘",
    ),
    (
        "attached_header",
        "┌────────────────────┐\n│Title               │\n│                    │\n├────────────────────┤\n│                    │\n│                    │\n│                    │\n└────────────────────┘",
    ),
    (
        "attached_footer",
        "┌────────────────────┐\n│                    │\n│                    │\n├────────────────────┤\n│Bottom              │\n│                    │\n└────────────────────┘",
    ),
    (
        "attached_sidebar",
        "┌─────┬────────────┐\n│nav  │            │\n│     │            │\n│     │            │\n│     │            │\n└─────┴────────────┘",
    ),
    (
        "text_block",
        "\n   hello\n",
    ),
    (
        "align_center",
        "┌──────────┐\n│  hello   │\n└──────────┘",
    ),
    (
        "align_right",
        "┌──────────┐\n│     world│\n└──────────┘",
    ),
    (
        "grid_unequal_widths",
        "┌───┬──┬───┐\n│   │  │   │\n│   │  │   │\n├───┼──┼───┤\n│   │  │   │\n│   │  │   │\n└───┴──┴───┘",
    ),
    (
        "hline_with_arrows",
        "\n\n◀──────▶\n\n",
    ),
    (
        "vline_with_arrows",
        "  ▲\n  │\n  │\n  ▼\n",
    ),
    (
        "empty",
        "",
    ),
    (
        "whitespace_only",
        "   \n   \n",
    ),
]


@pytest.mark.parametrize("name,ascii_art", CASES, ids=[c[0] for c in CASES])
def test_parity(name: str, ascii_art: str) -> None:
    py_result = parse_ascii(ascii_art)
    js_result = parse_ascii_js(ascii_art)

    assert py_result[0] == js_result["width"], f"{name}: width mismatch"
    assert py_result[1] == js_result["height"], f"{name}: height mismatch"

    py_blocks = normalize_blocks(py_result[2])
    js_blocks = normalize_blocks(js_result["blocks"])

    assert len(py_blocks) == len(js_blocks), (
        f"{name}: block count mismatch: py={len(py_blocks)} js={len(js_blocks)}"
    )
    for i, (pb, jb) in enumerate(zip(py_blocks, js_blocks)):
        assert pb == jb, f"{name}: block[{i}] mismatch:\n  py={pb}\n  js={jb}"
