"""
ASCII parser: reverse-renders pseudographic text into a flat block list.

Accepts the output of PseudoGraphicRenderer.render() and reconstructs a
layout (width, height, blocks) using hierarchical decomposition:
  1. Parse text → 2D char grid
  2. Detect rectangular outlines (closed box-drawing borders)
  3. Nest rectangles into a hierarchy
  4. Detect attached blocks (header/footer/sidebar)
  5. Classify block types by visual signature
  6. Extract content from interior areas
  7. Infer border_style from line characters

Public entry point: parse_ascii(text) → (width, height, blocks)
"""

from __future__ import annotations

from dataclasses import dataclass, field


# ── Character sets (must mirror BORDERS in renderer.py) ──────────────

TL_CHARS = frozenset("┌╔")
TR_CHARS = frozenset("┐╗")
BL_CHARS = frozenset("└╚")
BR_CHARS = frozenset("┘╝")

H_CHARS = frozenset("─┄┈═")
V_CHARS = frozenset("│┆┊║")

JUNCTION_CHARS = frozenset("├┤┬┴┼╠╣╦╩╬╤╥╧╨╞╟╡╢")

# Chars valid on a horizontal border segment (top/bottom side).
# Must connect left AND right: h-chars + junctions with horizontal through.
H_SIDE_CHARS = frozenset("─┄┈═┬┴┼╦╩╬╤╥╧╨├┤")

# Chars valid on a vertical border segment (left/right side).
# Must connect up AND down: v-chars + junctions with vertical through.
V_SIDE_CHARS = frozenset("│┆┊║├┤┼╠╣╬╞╟╡╢┬┴")

ALL_BORDER_CHARS = TL_CHARS | TR_CHARS | BL_CHARS | BR_CHARS | H_CHARS | V_CHARS | JUNCTION_CHARS

STYLE_BY_H_CHAR = {"─": "solid", "┄": "dashed", "┈": "dotted", "═": "double"}


# ── Data structures ──────────────────────────────────────────────────

@dataclass
class Rect:
    """A detected rectangular outline in the char grid."""
    x: int
    y: int
    width: int
    height: int
    border_style: str = "solid"
    # Index of enclosing rect (-1 = root)
    parent_idx: int = -1
    # Assigned after classification
    block_type: str = "box"
    content: str = ""
    meta: dict = field(default_factory=dict)
    # Attached info
    attached: bool = False
    attached_side: str = ""


def parse_ascii(text: str) -> tuple[int, int, list[dict]]:
    """Parse pseudographic ASCII into (width, height, blocks).

    Returns blocks as a flat list of dicts compatible with the editor's
    internal format:
        { id, block_type, x, y, width, height, content,
          border_style, meta, parent_id, order }
    """
    if not text or not text.strip():
        return (0, 0, [])

    grid = _text_to_grid(text)
    height = len(grid)
    width = max((len(row) for row in grid), default=0)

    rects = _detect_rectangles(grid)
    rects = _nest_rectangles(rects)
    rects = _classify_rectangles(grid, rects)
    rects = _detect_attached_junctions(grid, rects)
    _extract_content(grid, rects)
    rects = _detect_lines_and_texts(grid, rects)

    return (width, height, _rects_to_blocks(rects))


# ── Step 1: Grid parse ───────────────────────────────────────────────

def _text_to_grid(text: str) -> list[list[str]]:
    if not text:
        return []
    lines = text.split("\n")
    max_len = max((len(l) for l in lines), default=0)
    return [list(l.ljust(max_len)) for l in lines]


# ── Step 2: Rectangle outline detection ──────────────────────────────

def _detect_rectangles(grid: list[list[str]]) -> list[Rect]:
    """Find all closed rectangular outlines formed by box-drawing chars."""
    if not grid:
        return []
    h = len(grid)
    w = len(grid[0]) if grid else 0
    rects: list[Rect] = []

    for y0 in range(h):
        for x0 in range(w):
            if grid[y0][x0] not in TL_CHARS:
                continue
            # Scan right along row y0 for TR corners
            tr_positions = _scan_side(grid, y0, x0 + 1, w - 1,
                                      H_SIDE_CHARS, TR_CHARS, horizontal=True)
            # Scan down along col x0 for BL corners
            bl_positions = _scan_side(grid, x0, y0 + 1, h - 1,
                                      V_SIDE_CHARS, BL_CHARS, horizontal=False)

            for x1 in tr_positions:
                for y1 in bl_positions:
                    if grid[y1][x1] not in BR_CHARS:
                        continue
                    # Verify right side (x1, y0+1..y1-1) is V_SIDE_CHARS
                    if not _verify_segment(grid, x1, y0 + 1, y1 - 1,
                                           V_SIDE_CHARS, horizontal=False):
                        continue
                    # Verify bottom side (x0+1..x1-1, y1) is H_SIDE_CHARS
                    if not _verify_segment(grid, x0 + 1, y1, x1 - 1,
                                           H_SIDE_CHARS, horizontal=True):
                        continue
                    style = _infer_border_style(grid, x0, y0, x1, y1)
                    rects.append(Rect(
                        x=x0, y=y0,
                        width=x1 - x0 + 1,
                        height=y1 - y0 + 1,
                        border_style=style,
                    ))

    return rects


def _scan_side(
    grid: list[list[str]], fixed: int, start: int, end: int,
    valid_chars: frozenset[str], target_chars: frozenset[str],
    horizontal: bool,
) -> list[int]:
    """Scan from `start` to `end` along a side; return positions where
    `target_chars` appear, provided all preceding chars are in `valid_chars`."""
    positions: list[int] = []
    for i in range(start, end + 1):
        ch = grid[fixed][i] if horizontal else grid[i][fixed]
        if ch in target_chars:
            positions.append(i)
        elif ch not in valid_chars:
            break
    return positions


def _verify_segment(
    grid: list[list[str]], start: int, fixed: int, end: int,
    valid_chars: frozenset[str], horizontal: bool,
) -> bool:
    """Check that all cells in a segment are in `valid_chars`."""
    if start > end:
        return True
    for i in range(start, end + 1):
        ch = grid[fixed][i] if horizontal else grid[i][fixed]
        if ch not in valid_chars:
            return False
    return True


def _infer_border_style(grid: list[list[str]], x0: int, y0: int,
                        x1: int, y1: int) -> str:
    """Infer border_style from line characters on the rectangle sides."""
    counts: dict[str, int] = {}
    # Top and bottom sides
    for x in range(x0 + 1, x1):
        for y in (y0, y1):
            ch = grid[y][x]
            if ch in H_CHARS:
                counts[ch] = counts.get(ch, 0) + 1
    # Left and right sides
    for y in range(y0 + 1, y1):
        for x in (x0, x1):
            ch = grid[y][x]
            if ch in V_CHARS:
                counts[ch] = counts.get(ch, 0) + 1

    # Map h-chars to style
    style_counts: dict[str, int] = {}
    for ch, cnt in counts.items():
        style = STYLE_BY_H_CHAR.get(ch)
        if style:
            style_counts[style] = style_counts.get(style, 0) + cnt

    if not style_counts:
        return "solid"
    return max(style_counts, key=style_counts.get)


# ── Step 3: Hierarchy nesting ────────────────────────────────────────

def _nest_rectangles(rects: list[Rect]) -> list[Rect]:
    """Assign parent_idx based on geometric containment."""
    # Sort by area (largest first) — parents are found before children
    rects.sort(key=lambda r: r.width * r.height, reverse=True)

    for i, child in enumerate(rects):
        for j in range(i):
            parent = rects[j]
            if _contains(parent, child):
                child.parent_idx = j
                break
    return rects


def _contains(outer: Rect, inner: Rect) -> bool:
    """Check that inner is strictly inside outer (at least 1 cell margin)."""
    return (
        inner.x >= outer.x + 1
        and inner.y >= outer.y + 1
        and inner.x + inner.width <= outer.x + outer.width - 1
        and inner.y + inner.height <= outer.y + outer.height - 1
    )


# ── Step 4: Attached detection ───────────────────────────────────────

def _detect_attached(rects: list[Rect]) -> list[Rect]:
    """Detect attached children (header/footer/sidebar) within parent rects."""
    for i, r in enumerate(rects):
        if r.parent_idx < 0:
            continue
        parent = rects[r.parent_idx]
        inner_w = parent.width - 2
        inner_h = parent.height - 2
        # Relative coords within parent's interior
        rx = r.x - parent.x - 1
        ry = r.y - parent.y - 1

        # header: top clipped (ry < 0 means rect starts above interior)
        if ry < 0:
            r.attached = True
            r.attached_side = "top"
            r.block_type = "header"
        # footer: bottom clipped
        elif ry + r.height > inner_h:
            r.attached = True
            r.attached_side = "bottom"
            r.block_type = "footer"
        # sidebar left: left clipped
        elif rx < 0:
            r.attached = True
            r.attached_side = "left"
            r.block_type = "sidebar"
        # sidebar right: right clipped
        elif rx + r.width > inner_w:
            r.attached = True
            r.attached_side = "right"
            r.block_type = "sidebar"

    return rects


# ── Step 5: Classification ───────────────────────────────────────────

def _classify_rectangles(grid: list[list[str]], rects: list[Rect]) -> list[Rect]:
    """Classify unclassified rects into specific types."""
    rects = _detect_attached(rects)

    for r in rects:
        if r.attached:
            continue
        if r.block_type != "box":
            continue

        if _has_grid_partitions(grid, r):
            r.block_type = "grid"
            cols, rows = _grid_dims(grid, r)
            col_widths, row_heights = _grid_cell_sizes(grid, r)
            r.meta = {"cols": cols, "rows": rows}
            if col_widths and len(col_widths) == cols:
                r.meta["col_widths"] = col_widths
            if row_heights and len(row_heights) == rows:
                r.meta["row_heights"] = row_heights
        elif _is_button_by_centering(grid, r):
            r.block_type = "button"

    return rects


def _is_button_by_centering(grid: list[list[str]], r: Rect) -> bool:
    """Heuristic: content in the interior is centered → likely a button.

    Buttons default to center/middle alignment; boxes default to left/top.
    Requires at least one non-empty line to trigger.
    """
    inner_x0 = r.x + 1
    inner_x1 = r.x + r.width - 1
    inner_y0 = r.y + 1
    inner_y1 = r.y + r.height - 1
    inner_w = inner_x1 - inner_x0
    if inner_w < 3:
        return False

    has_content = False
    for y in range(inner_y0, inner_y1):
        row = grid[y][inner_x0:inner_x1]
        text = "".join(row).strip()
        if not text:
            continue
        # [hint] patterns are type-hints, not button labels
        if text.startswith("["):
            return False
        has_content = True
        first = next(i for i, c in enumerate(row) if c != " ")
        last = inner_w - 1 - next(i for i, c in enumerate(reversed(row)) if c != " ")
        lead = first
        trail = inner_w - 1 - last
        if abs(lead - trail) > 1:
            return False
    return has_content


def _has_grid_partitions(grid: list[list[str]], r: Rect) -> bool:
    """Check for junction chars inside the rect indicating grid structure.

    Excludes full-span attached lines (header/footer/sidebar): a single
    ├───┤ spanning the full interior is an attached line, not a grid.
    Grid requires either ┼/╬ in the interior, or MULTIPLE partition
    junctions on the same border, or BOTH horizontal AND vertical partitions.
    """
    # Interior ┼/╬ → definitely grid
    for y in range(r.y + 1, r.y + r.height - 1):
        for x in range(r.x + 1, r.x + r.width - 1):
            ch = grid[y][x]
            if ch in ("┼", "╬"):
                return True

    # Count junctions on top border (┬) — multiple → grid
    top_junctions = 0
    for x in range(r.x + 1, r.x + r.width - 1):
        ch = grid[r.y][x]
        if ch in ("┬", "╦"):
            top_junctions += 1
    if top_junctions > 1:
        return True

    # Count junctions on left border (├) — multiple → grid
    left_junctions = 0
    for y in range(r.y + 1, r.y + r.height - 1):
        ch = grid[y][r.x]
        if ch in ("├", "╠"):
            left_junctions += 1
    if left_junctions > 1:
        return True

    # Single junction on both top AND left → grid (both orientations)
    if top_junctions == 1 and left_junctions == 1:
        return True

    return False


def _grid_dims(grid: list[list[str]], r: Rect) -> tuple[int, int]:
    """Extract cols and rows from junction positions."""
    v_count = 0
    for x in range(r.x + 1, r.x + r.width - 1):
        ch = grid[r.y][x]
        if ch in ("┬", "┼", "╦", "╬"):
            v_count += 1
    h_count = 0
    for y in range(r.y + 1, r.y + r.height - 1):
        ch = grid[y][r.x]
        if ch in ("├", "┼", "╠", "╬"):
            h_count += 1
    return (v_count + 1, h_count + 1)


def _grid_cell_sizes(grid: list[list[str]], r: Rect) -> tuple[list[int], list[int]]:
    """Compute col_widths and row_heights from junction positions (impr. #6).

    Scans the top border for vertical-junction chars (┬╦┼╬) → column
    boundary positions; the left border for horizontal-junction chars
    (├╠┼╬) → row boundary positions. Returns (col_widths, row_heights)
    as lists of ints (each ≥1, summing to inner_w/inner_h), or empty
    lists when no interior partitions exist.
    """
    left_x = r.x
    right_x = r.x + r.width - 1
    top_y = r.y
    bottom_y = r.y + r.height - 1
    inner_w = r.width - 2
    inner_h = r.height - 2

    col_x: list[int] = []
    for x in range(left_x + 1, right_x):
        ch = grid[top_y][x]
        if ch in ("┬", "┼", "╦", "╬"):
            col_x.append(x - (left_x + 1))
    col_x = sorted(set(col_x))
    col_widths: list[int] = []
    if col_x:
        prev_b = 0
        for bx in col_x:
            w = bx - prev_b
            if w >= 1:
                col_widths.append(w)
            prev_b = bx
        last_w = inner_w - prev_b
        if last_w >= 1:
            col_widths.append(last_w)

    row_y: list[int] = []
    for y in range(top_y + 1, bottom_y):
        ch = grid[y][left_x]
        if ch in ("├", "┼", "╠", "╬"):
            row_y.append(y - (top_y + 1))
    row_y = sorted(set(row_y))
    row_heights: list[int] = []
    if row_y:
        prev_b = 0
        for by in row_y:
            h = by - prev_b
            if h >= 1:
                row_heights.append(h)
            prev_b = by
        last_h = inner_h - prev_b
        if last_h >= 1:
            row_heights.append(last_h)

    return (col_widths, row_heights)


# ── Attached junction detection (header/footer/sidebar) ──────────────

# Junctions indicating a horizontal attached line (header/footer)
_H_LEFT_JUNCTIONS = frozenset("├╠")
_H_RIGHT_JUNCTIONS = frozenset("┤╣")
# Junctions indicating a vertical attached line (sidebar)
_V_TOP_JUNCTIONS = frozenset("┬╦")
_V_BOTTOM_JUNCTIONS = frozenset("┴╩")


def _detect_attached_junctions(
    grid: list[list[str]], rects: list[Rect]
) -> list[Rect]:
    """Detect attached elements by junctions on parent rect borders.

    For each rect classified as 'box', scan its border for:
      - ├ on left + ┤ on right + continuous h-line between → header/footer
      - ┬ on top + ┴ on bottom + continuous v-line between → sidebar
    Creates child Rect entries marked as attached.
    """
    new_children: list[Rect] = []

    for idx, r in enumerate(rects):
        if r.block_type != "box":
            continue
        if r.width < 4 or r.height < 4:
            continue

        left_x = r.x
        right_x = r.x + r.width - 1
        top_y = r.y
        bottom_y = r.y + r.height - 1
        inner_w = r.width - 2

        # Horizontal attached lines (header/footer)
        for y in range(top_y + 1, bottom_y):
            ch_left = grid[y][left_x]
            ch_right = grid[y][right_x]
            if ch_left not in _H_LEFT_JUNCTIONS:
                continue
            if ch_right not in _H_RIGHT_JUNCTIONS:
                continue
            if not _all_in(grid[y][left_x + 1:right_x], H_CHARS):
                continue
            # Classify header vs footer by where the content lives
            # relative to the junction line (robust for short boxes).
            inner_x0 = left_x + 1
            inner_x1 = right_x
            any_above = False
            for ay in range(top_y + 1, y):
                if any(c not in (" ", "\n") for c in grid[ay][inner_x0:inner_x1]):
                    any_above = True
                    break
            any_below = False
            for by in range(y + 1, bottom_y):
                if any(c not in (" ", "\n") for c in grid[by][inner_x0:inner_x1]):
                    any_below = True
                    break
            # Classify header vs footer by where content lives relative
            # to the junction line; position is only the fallback.
            inner_x0 = left_x + 1
            inner_x1 = right_x
            any_above = False
            for ay in range(top_y + 1, y):
                if any(c not in (" ", "\n") for c in grid[ay][inner_x0:inner_x1]):
                    any_above = True
                    break
            any_below = False
            for by in range(y + 1, bottom_y):
                if any(c not in (" ", "\n") for c in grid[by][inner_x0:inner_x1]):
                    any_below = True
                    break
            if any_above and not any_below:
                side, block_type = "top", "header"
            elif any_below and not any_above:
                side, block_type = "bottom", "footer"
            else:
                # Both sides carry content (body + chrome) or neither:
                # header chrome keeps the junction in the top slice.
                interior = max(1, bottom_y - top_y)
                if (y - top_y) / interior <= 0.45:
                    side, block_type = "top", "header"
                else:
                    side, block_type = "bottom", "footer"

            child = Rect(
                x=r.x + 1,
                y=(top_y + 1 if side == "top" else y + 1),
                width=inner_w,
                height=(y - top_y) if side == "top" else (bottom_y - y),
                border_style=r.border_style,
                parent_idx=idx,
                block_type=block_type,
                attached=True,
                attached_side=side,
            )
            if child.height < 2:
                continue
            new_children.append(child)
            r.block_type = "box"  # parent stays box

        # Vertical attached lines (sidebar)
        for x in range(left_x + 1, right_x):
            ch_top = grid[top_y][x]
            ch_bottom = grid[bottom_y][x]
            if ch_top not in _V_TOP_JUNCTIONS:
                continue
            if ch_bottom not in _V_BOTTOM_JUNCTIONS:
                continue
            col_slice = [grid[ry][x] for ry in range(top_y + 1, bottom_y)]
            if not _all_in(col_slice, V_CHARS):
                continue
            # Determine left vs right sidebar
            if x - left_x <= right_x - x:
                side = "left"
                cx = left_x + 1
                cw = x - left_x - 1 + 1  # +1 for the line column
            else:
                side = "right"
                cx = x + 1
                cw = right_x - x - 1 + 1  # +1 for the line column
            if cw < 1:
                continue

            child = Rect(
                x=cx, y=top_y + 1,
                width=cw, height=bottom_y - top_y - 1,
                border_style=r.border_style,
                parent_idx=idx,
                block_type="sidebar",
                attached=True,
                attached_side=side,
            )
            new_children.append(child)

    return rects + new_children


def _all_in(chars, allowed: frozenset) -> bool:
    """Check all chars are in allowed set (skip non-relevant chars)."""
    return all(c in allowed for c in chars if c != " ")


# ── Step 6: Content extraction ───────────────────────────────────────

def _infer_alignments(grid: list[list[str]], r: Rect,
                       attached_cells: set[tuple[int, int]] | None = None) -> None:
    """Detect text_align / vertical_align from content positioning (impr. #1).

    Reads the interior of the rect and compares leading/trailing blank
    space on each content line/row against the type defaults. Attached
    children cells are masked as blank so junction/footprint rows don't
    distort the vertical count. Only sets the meta key when the observed
    alignment is unambiguous.
    """
    if r.block_type in ("grid", "hline", "vline"):
        return
    if r.attached:
        return
    if attached_cells is None:
        attached_cells = set()

    inner_x0 = r.x + 1
    inner_x1 = r.x + r.width - 1
    inner_y0 = r.y + 1
    inner_y1 = r.y + r.height - 1
    inner_w = inner_x1 - inner_x0
    if inner_w < 2 or inner_y0 >= inner_y1:
        return

    rows: list[str] = []
    for y in range(inner_y0, inner_y1):
        chars = []
        for x in range(inner_x0, inner_x1):
            if (x, y) in attached_cells:
                chars.append(" ")
            else:
                chars.append(grid[y][x])
        rows.append("".join(chars))

    # Filter to rows that actually carry content (not junction artifacts)
    content_rows = [row for row in rows if row.strip()]

    # ── text_align: per-line lead/trail space asymmetry ──
    if content_rows and r.block_type != "divider":
        align_votes: dict[str, int] = {"left": 0, "center": 0, "right": 0}
        for row in content_rows:
            last_char = len(row) - 1 - next((i for i, c in enumerate(reversed(row)) if c != " "), -1)
            first_char = next((i for i, c in enumerate(row) if c != " "), 0)
            lead = first_char
            trail = inner_w - 1 - last_char
            if lead < 2 and trail >= 2:
                align_votes["left"] += 1
            elif trail < 2 and lead >= 2:
                align_votes["right"] += 1
            elif abs(lead - trail) <= 1:
                align_votes["center"] += 1
            else:
                align_votes["left"] += 1
        dominant = max(align_votes, key=align_votes.get)
        if align_votes[dominant] >= len(content_rows) // 2 + (1 if len(content_rows) % 2 else 0):
            r.meta["text_align"] = dominant

    # ── vertical_align: leading vs trailing blank rows ──
    if rows:
        blank_top = 0
        for row in rows:
            if row.strip():
                break
            blank_top += 1
        blank_bottom = 0
        for row in reversed(rows):
            if row.strip():
                break
            blank_bottom += 1
        content_h = len(rows) - blank_top - blank_bottom
        if content_h > 0:
            if blank_top <= 1 and blank_bottom >= 2:
                r.meta["vertical_align"] = "top"
            elif blank_bottom <= 1 and blank_top >= 2:
                r.meta["vertical_align"] = "bottom"
            elif abs(blank_top - blank_bottom) <= 1:
                r.meta["vertical_align"] = "middle"
            else:
                r.meta["vertical_align"] = "top"


def _extract_content(grid: list[list[str]], rects: list[Rect]) -> None:
    """Extract text content from the interior of each rect."""
    # Build set of cells belonging to attached children (exclude from parent)
    attached_cells: set[tuple[int, int]] = set()
    for r in rects:
        if r.attached:
            for ay in range(r.y, r.y + r.height):
                for ax in range(r.x, r.x + r.width):
                    attached_cells.add((ax, ay))

    for r in rects:
        if r.block_type in ("grid",):
            continue

        if r.attached:
            # Attached rects have no border — extract content area
            # excluding the line itself (last col for left-sidebar,
            # first col for right-sidebar, last row for header,
            # first row for footer)
            if r.attached_side == "left":
                inner_x0 = r.x
                inner_x1 = r.x + r.width - 1  # exclude line column
            elif r.attached_side == "right":
                inner_x0 = r.x + 1  # skip line column
                inner_x1 = r.x + r.width
            elif r.attached_side == "top":
                inner_x0 = r.x
                inner_x1 = r.x + r.width
            else:  # bottom
                inner_x0 = r.x
                inner_x1 = r.x + r.width

            inner_y0 = r.y
            inner_y1 = r.y + r.height
            # header: line is at bottom of effective rect, content above
            if r.attached_side == "top":
                inner_y1 = r.y + r.height - 1
            # footer: rect starts below line; extra height row at bottom
            elif r.attached_side == "bottom":
                inner_y1 = r.y + r.height - 1
        else:
            inner_x0 = r.x + 1
            inner_y0 = r.y + 1
            inner_x1 = r.x + r.width - 1
            inner_y1 = r.y + r.height - 1

        if inner_x0 >= inner_x1 or inner_y0 >= inner_y1:
            continue

        lines: list[str] = []
        for y in range(inner_y0, inner_y1):
            row_chars: list[str] = []
            for x in range(inner_x0, inner_x1):
                # Skip cells belonging to attached children (for parent)
                if not r.attached and (x, y) in attached_cells:
                    row_chars.append(" ")
                else:
                    row_chars.append(grid[y][x])
            row = "".join(row_chars).rstrip()
            lines.append(row)

        # Strip trailing empty lines
        while lines and not lines[-1]:
            lines.pop()
        # Strip leading empty lines
        while lines and not lines[0].strip():
            lines.pop(0)
        content = "\n".join(lines)
        # For centered types (button), strip padding — the type handles alignment
        if r.block_type == "button":
            content = "\n".join(l.strip() for l in content.split("\n"))
        # For box parents, also strip junction line artifacts
        if not r.attached:
            content = "\n".join(
                l for l in content.split("\n")
                if not all(c in H_CHARS or c in JUNCTION_CHARS or c == " "
                           for c in l.strip())
            ) if content else ""
        r.content = content
        _infer_alignments(grid, r, attached_cells)


_HLINE_START_ARROW = {"◀": "arrow", "◁": "arrow-open", "◆": "diamond",
                      "◇": "diamond-open", "●": "circle", "○": "circle-open"}
_HLINE_END_ARROW = {"▶": "arrow", "▷": "arrow-open", "◆": "diamond",
                    "◇": "diamond-open", "●": "circle", "○": "circle-open"}
_VLINE_START_ARROW = {"▲": "arrow", "△": "arrow-open", "◆": "diamond",
                      "◇": "diamond-open", "●": "circle", "○": "circle-open"}
_VLINE_END_ARROW = {"▼": "arrow", "▽": "arrow-open", "◆": "diamond",
                    "◇": "diamond-open", "●": "circle", "○": "circle-open"}


def _arrow_meta_for_hline(grid, y: int, x0: int, x1: int) -> dict:
    """Detect arrow glyphs at the ends of an hline segment (impr. #7)."""
    meta: dict = {}
    start_ch = grid[y][x0]
    end_ch = grid[y][x1]
    if start_ch in _HLINE_START_ARROW:
        meta["arrow_start"] = _HLINE_START_ARROW[start_ch]
    if end_ch in _HLINE_END_ARROW:
        meta["arrow_end"] = _HLINE_END_ARROW[end_ch]
    return meta


def _arrow_meta_for_vline(grid, x: int, y0: int, y1: int) -> dict:
    """Detect arrow glyphs at the ends of a vline segment (impr. #7)."""
    meta: dict = {}
    start_ch = grid[y0][x]
    end_ch = grid[y1][x]
    if start_ch in _VLINE_START_ARROW:
        meta["arrow_start"] = _VLINE_START_ARROW[start_ch]
    if end_ch in _VLINE_END_ARROW:
        meta["arrow_end"] = _VLINE_END_ARROW[end_ch]
    return meta

def _detect_lines_and_texts(
    grid: list[list[str]], rects: list[Rect]
) -> list[Rect]:
    """Detect button(h=1), hline, vline, divider, and text elements."""
    h = len(grid)
    w = len(grid[0]) if grid else 0

    # Build coverage set
    covered: set[tuple[int, int]] = set()
    for r in rects:
        for y in range(r.y, r.y + r.height):
            for x in range(r.x, r.x + r.width):
                covered.add((x, y))

    new_rects: list[Rect] = []

    # ── Button h=1: detect [text] patterns ──
    for y in range(h):
        x = 0
        while x < w:
            if (x, y) in covered:
                x += 1
                continue
            if grid[y][x] == "[":
                close = _find_bracket_close(grid[y], x, w, covered)
                if close is not None:
                    label = "".join(grid[y][x + 1:close]).strip()
                    width = close - x + 1
                    new_rects.append(Rect(
                        x=x, y=y, width=width, height=1,
                        border_style="solid", block_type="button",
                        content=label,
                    ))
                    for cx in range(x, close + 1):
                        covered.add((cx, y))
                    x = close + 1
                    continue
            x += 1

    # ── Horizontal lines and dividers (row scan) ──
    for y in range(h):
        x = 0
        while x < w:
            if (x, y) in covered or (grid[y][x] not in H_CHARS
                                     and grid[y][x] not in _HLINE_START_ARROW
                                     and grid[y][x] not in _HLINE_END_ARROW):
                x += 1
                continue
            start_x = x
            # Collect the full "line segment": h-chars possibly interrupted
            # by short text (non-space, non-border chars). Arrow glyphs at
            # the ends are part of the line (impr. #7).
            has_text = False
            text_parts: list[str] = []
            while x < w and (x, y) not in covered:
                ch = grid[y][x]
                if ch in H_CHARS or ch in _HLINE_START_ARROW or ch in _HLINE_END_ARROW:
                    x += 1
                elif ch != " " and x - start_x >= 2:
                    has_text = True
                    text_parts.append(ch)
                    x += 1
                else:
                    break
            seg_len = x - start_x
            if seg_len >= 2:
                style = _dominant_h_style(grid, y, start_x, x - 1)
                arrow_meta = _arrow_meta_for_hline(grid, y, start_x, x - 1)
                if has_text:
                    new_rects.append(Rect(
                        x=start_x, y=y, width=seg_len, height=1,
                        border_style=style, block_type="divider",
                        content="".join(text_parts),
                        meta=dict(arrow_meta),
                    ))
                else:
                    new_rects.append(Rect(
                        x=start_x, y=y, width=seg_len, height=1,
                        border_style=style, block_type="hline",
                        meta=dict(arrow_meta),
                    ))
                for cx in range(start_x, x):
                    covered.add((cx, y))

    # ── Vertical lines ──
    for x in range(w):
        y = 0
        while y < h:
            if (x, y) in covered or (grid[y][x] not in V_CHARS
                                     and grid[y][x] not in _VLINE_START_ARROW
                                     and grid[y][x] not in _VLINE_END_ARROW):
                y += 1
                continue
            start_y = y
            while y < h and (grid[y][x] in V_CHARS or grid[y][x] in _VLINE_START_ARROW or grid[y][x] in _VLINE_END_ARROW) and (x, y) not in covered:
                y += 1
            line_len = y - start_y
            if line_len >= 2:
                v_arrow_meta = _arrow_meta_for_vline(grid, x, start_y, y - 1)
                new_rects.append(Rect(
                    x=x, y=start_y, width=1, height=line_len,
                    border_style=_dominant_v_style(grid, x, start_y, y - 1),
                    block_type="vline",
                    meta=dict(v_arrow_meta),
                ))
                for cy in range(start_y, y):
                    covered.add((x, cy))

    # ── Text blocks (remaining non-space content) ──
    for r in _detect_text_blocks(grid, covered, h, w):
        new_rects.append(r)

    return rects + new_rects


def _find_bracket_close(
    row: list[str], open_x: int, w: int, covered: set[tuple[int, int]]
) -> int | None:
    """Find closing ] for opening [ on the same row."""
    for x in range(open_x + 1, w):
        if (x, open_x + 1 - 1) in covered:
            return None
        if row[x] == "]":
            return x
        if row[x] == " " and x - open_x < 3:
            continue
    return None


def _dominant_h_style(
    grid: list[list[str]], y: int, x0: int, x1: int
) -> str:
    """Most common h-char style in a range."""
    counts: dict[str, int] = {}
    for x in range(x0, x1 + 1):
        ch = grid[y][x]
        if ch in H_CHARS:
            counts[ch] = counts.get(ch, 0) + 1
    if not counts:
        return "solid"
    top = max(counts, key=counts.get)
    return STYLE_BY_H_CHAR.get(top, "solid")


def _dominant_v_style(
    grid: list[list[str]], x: int, y0: int, y1: int
) -> str:
    """Most common v-char style in a range."""
    counts: dict[str, int] = {}
    for y in range(y0, y1 + 1):
        ch = grid[y][x]
        if ch in V_CHARS:
            counts[ch] = counts.get(ch, 0) + 1
    if not counts:
        return "solid"
    top = max(counts, key=counts.get)
    return STYLE_BY_H_CHAR.get(_v_to_h_style(top), "solid")


def _detect_text_blocks(
    grid: list[list[str]], covered: set[tuple[int, int]],
    h: int, w: int,
) -> list[Rect]:
    """Find text areas not covered by rects or lines."""
    visited = set[tuple[int, int]]()
    blocks: list[Rect] = []

    for y in range(h):
        for x in range(w):
            if (x, y) in covered or (x, y) in visited:
                continue
            if grid[y][x] == " ":
                continue
            # Flood-fill contiguous non-space text (row-by-row grouping)
            text_rect = _grow_text_block(grid, x, y, covered, visited)
            if text_rect:
                blocks.append(text_rect)

    return blocks


def _grow_text_block(
    grid: list[list[str]], x: int, y: int,
    covered: set[tuple[int, int]], visited: set[tuple[int, int]],
) -> Rect | None:
    """Grow a text block from seed (x,y), row-by-row."""
    h = len(grid)
    w = len(grid[0]) if grid else 0

    min_x, max_x = x, x
    max_y = y

    # Extend horizontally on same row
    while min_x > 0 and grid[y][min_x - 1] != " " and (min_x - 1, y) not in covered:
        min_x -= 1
    while max_x < w - 1 and grid[y][max_x + 1] != " " and (max_x + 1, y) not in covered:
        max_x += 1

    # Extend downward (rows with text in similar x-range)
    ny = y + 1
    while ny < h:
        row_has_text = False
        row_min, row_max = w, -1
        for cx in range(min_x, max_x + 1):
            if grid[ny][cx] != " " and (cx, ny) not in covered:
                row_has_text = True
                row_min = min(row_min, cx)
                row_max = max(row_max, cx)
        if not row_has_text:
            break
        min_x = min(min_x, row_min)
        max_x = max(max_x, row_max)
        max_y = ny
        ny += 1

    # Mark visited
    for ry in range(y, max_y + 1):
        for rx in range(min_x, max_x + 1):
            if grid[ry][rx] != " " and (rx, ry) not in covered:
                visited.add((rx, ry))

    width = max_x - min_x + 1
    height = max_y - y + 1
    if width < 1 or height < 1:
        return None

    # Extract content
    lines: list[str] = []
    for ry in range(y, max_y + 1):
        line = "".join(grid[ry][min_x:max_x + 1])
        lines.append(line.rstrip())
    while lines and not lines[-1]:
        lines.pop()

    return Rect(
        x=min_x, y=y, width=width, height=height,
        border_style="none", block_type="text",
        content="\n".join(lines),
    )


def _v_to_h_style(v_char: str) -> str:
    """Map a vertical char to its horizontal equivalent for style lookup."""
    mapping = {"│": "─", "┆": "┄", "┊": "┈", "║": "═"}
    return mapping.get(v_char, "─")


# ── Output: convert Rects to block dicts ─────────────────────────────

def _rects_to_blocks(rects: list[Rect]) -> list[dict]:
    """Convert Rect list to flat block dicts with generated IDs."""
    import uuid

    id_map: dict[int, str] = {}
    for i in range(len(rects)):
        id_map[i] = str(uuid.uuid4())

    blocks: list[dict] = []
    for i, r in enumerate(rects):
        parent_id = None
        if r.parent_idx >= 0 and r.parent_idx in id_map:
            parent_id = id_map[r.parent_idx]

        # Coordinates: relative to parent for children
        x, y = r.x, r.y
        if r.parent_idx >= 0:
            parent = rects[r.parent_idx]
            if r.attached:
                # Output coordinates that trigger renderer attachment detection
                inner_w = parent.width - 2
                inner_h = parent.height - 2
                if r.attached_side == "top":
                    x, y = 0, -1
                elif r.attached_side == "bottom":
                    x, y = 0, inner_h - r.height + 1
                elif r.attached_side == "left":
                    x, y = -1, 0
                elif r.attached_side == "right":
                    x, y = inner_w - r.width + 1, 0
            else:
                x = r.x - parent.x - 1
                y = r.y - parent.y - 1

        # Width/height for attached: use interior dimensions
        w, h = r.width, r.height
        if r.attached and r.parent_idx >= 0:
            parent = rects[r.parent_idx]
            if r.attached_side in ("top", "bottom"):
                w = parent.width - 2
            elif r.attached_side in ("left", "right"):
                h = parent.height - 2

        blocks.append({
            "id": id_map[i],
            "block_type": r.block_type,
            "x": x,
            "y": y,
            "width": w,
            "height": h,
            "content": r.content,
            "border_style": r.border_style,
            "meta": r.meta,
            "parent_id": parent_id,
            "order": i,
        })

    return blocks
