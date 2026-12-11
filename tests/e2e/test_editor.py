"""
End-to-end tests for the layout editor using Playwright.

Requires a running server at http://127.0.0.1:8000.
Run with: pytest tests/e2e/ -v --asyncio-mode=auto
"""

import json
import re
import time

import requests
from playwright.sync_api import Page, expect


BASE_URL = "http://127.0.0.1:8000"

# A nested export (the format produced by the Export → JSON action) used by
# the import tests. Two blocks: a box and a button.
IMPORT_JSON = {
    "id": "imported-layout",
    "name": "Imported",
    "width": 40,
    "height": 12,
    "blocks": [
        {
            "id": "imp-1",
            "type": "box",
            "x": 0, "y": 0, "width": 20, "height": 6,
            "content": "Imported Box",
            "border_style": "solid",
            "metadata": {},
            "order": 0,
        },
        {
            "id": "imp-2",
            "type": "button",
            "x": 2, "y": 1, "width": 10, "height": 1,
            "content": "Go",
            "border_style": "dashed",
            "metadata": {},
            "order": 1,
        },
    ],
}


def _import_file(page: Page) -> None:
    """Feed the import JSON to the editor's hidden file input."""
    page.set_input_files(
        ".import-file-input",
        {"name": "layout.json", "mimeType": "application/json",
         "buffer": json.dumps(IMPORT_JSON).encode()},
    )


def _drop_file(page: Page, selector: str = "body") -> None:
    """Drop the import JSON as a file drag-and-drop onto the given element."""
    page.locator(selector).drop({
        "files": [{"name": "layout.json", "mimeType": "application/json",
                   "buffer": json.dumps(IMPORT_JSON).encode()}],
    })


def _create_project_with_block(
    page: Page,
    block_type: str = "box",
    content: str = "Old",
    x: int = 2,
    y: int = 2,
    width: int = 20,
    height: int = 4,
) -> tuple[str, str]:
    """Create a project and layout via the UI, add a block via the API.

    Returns (layout_id, block_id).
    """
    page.goto(BASE_URL)
    page.get_by_role("button", name="+ New Project").click()
    page.get_by_placeholder("Project name...").fill("E2E: Editor Test")
    page.get_by_role("button", name="Create").click()
    expect(page).to_have_title("E2E: Editor Test — boxframe")

    page.get_by_role("button", name="+ New Layout").click()
    page.get_by_placeholder("Layout name...").fill("Editor Test Layout")
    page.get_by_role("button", name="Create").click()
    expect(page).to_have_url(re.compile(f"{BASE_URL}/layout/[0-9a-f-]+"))
    layout_id = re.search(r"/layout/([0-9a-f-]+)", page.url).group(1)

    r = requests.post(
        f"{BASE_URL}/api/layouts/{layout_id}/blocks",
        json={
            "block_type": block_type,
            "x": x, "y": y, "width": width, "height": height,
            "content": content,
        },
        timeout=5,
    )
    assert r.status_code == 200
    block_id = r.json()["id"]

    # Reload so the editor renders the new block
    page.reload()
    expect(page.locator(f'.block-preview[data-block-id="{block_id}"]')).to_be_visible()
    return layout_id, block_id


def _wait_for_block_content(page: Page, layout_id: str, block_id: str,
                            expected: str) -> str:
    """Poll the layout until the block's stored content equals `expected`.

    The inline editor closes as soon as the commit starts: `_commitEdit()`
    clears `editingBlock` synchronously and only then awaits
    `store.updateBlock()`, so the overlay is hidden while the PUT is still
    in flight. Reading the DB right after the overlay disappears can
    therefore observe the previous content — the flake. The same polling
    is already used by the sibling inline tests; this is the shared helper.
    The final assertion is unchanged (exact content), so a real save bug
    still fails the test — it only waits for the write to land.
    """
    content = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        block = next(b for b in r.json()["blocks"] if b["id"] == block_id)
        content = block["content"]
        if content == expected:
            break
        page.wait_for_timeout(100)
    return content


def test_editor_page_loads(page: Page):
    """Test that the editor page loads (404 for non-existent layout is expected)."""
    page.goto(f"{BASE_URL}/layout/00000000-0000-0000-0000-000000000000")
    expect(page).to_have_title("404 — boxframe")
    expect(page.get_by_text("Layout not found")).to_be_visible()


def test_project_page_loads(page: Page):
    """Test that the project page loads (404 for non-existent project is expected)."""
    page.goto(f"{BASE_URL}/project/00000000-0000-0000-0000-000000000000")
    expect(page).to_have_title("404 — boxframe")
    expect(page.get_by_text("Project not found")).to_be_visible()


def test_index_page_has_editor_link(page: Page):
    """Test that the index page has links to the editor."""
    page.goto(BASE_URL)

    # Check that the editor link exists
    expect(page.get_by_role("heading", name="Projects")).to_be_visible()
    expect(page.get_by_role("button", name="+ New Project")).to_be_visible()


def test_double_click_edits_block_content(page: Page):
    """Double-clicking a block opens inline editing; Enter saves the content."""
    layout_id, block_id = _create_project_with_block(page)

    # Double-click the block → inline editor opens with the current content
    page.locator(f'.block-preview[data-block-id="{block_id}"]').dblclick()
    textarea = page.locator(".block-edit-overlay textarea")
    expect(textarea).to_be_visible()
    expect(textarea).to_have_value("Old")

    # Replace the text and save with Enter
    textarea.fill("New text")
    textarea.press("Enter")

    # Editor closes after saving
    expect(page.locator(".block-edit-overlay")).not_to_be_visible()

    # Content is persisted in the database. The commit is fire-and-forget
    # from the keydown handler, so the PUT may still be in flight when the
    # overlay hides — poll until the server has stored the new content.
    content = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        block = next(b for b in r.json()["blocks"] if b["id"] == block_id)
        content = block["content"]
        if content == "New text":
            break
        page.wait_for_timeout(100)
    assert content == "New text"


def test_double_click_esc_cancels_edit(page: Page):
    """Esc in the inline editor cancels the edit without saving."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').dblclick()
    textarea = page.locator(".block-edit-overlay textarea")
    expect(textarea).to_be_visible()

    textarea.fill("Changed")
    textarea.press("Escape")

    # Editor closes and the content is unchanged
    expect(page.locator(".block-edit-overlay")).not_to_be_visible()
    r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
    block = next(b for b in r.json()["blocks"] if b["id"] == block_id)
    assert block["content"] == "Old"


def test_blur_saves_block_content(page: Page):
    """Clicking away from the inline editor (blur) saves the content —
    the same commit path as Enter."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').dblclick()
    textarea = page.locator(".block-edit-overlay textarea")
    expect(textarea).to_be_visible()

    textarea.fill("Saved on blur")
    # Click outside the textarea (the sidebar) — the blur commits the edit
    page.locator(".editor-sidebar .section-title").first.click()

    expect(page.locator(".block-edit-overlay")).not_to_be_visible()

    # The overlay hides before the PUT lands (see _wait_for_block_content).
    content = _wait_for_block_content(page, layout_id, block_id, "Saved on blur")
    assert content == "Saved on blur"


def test_shift_enter_inserts_newline(page: Page):
    """Shift+Enter inserts a newline in the inline editor (multi-line
    content) without saving; a plain Enter saves the result."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').dblclick()
    textarea = page.locator(".block-edit-overlay textarea")
    expect(textarea).to_be_visible()

    textarea.fill("line one")
    textarea.press("Shift+Enter")
    textarea.type("line two")
    # The editor is still open — Shift+Enter did not save
    expect(textarea).to_be_visible()

    textarea.press("Enter")
    expect(page.locator(".block-edit-overlay")).not_to_be_visible()

    # The overlay hides before the PUT lands (see _wait_for_block_content).
    content = _wait_for_block_content(page, layout_id, block_id, "line one\nline two")
    assert content == "line one\nline two"


def test_double_click_other_block_commits_first_edit(page: Page):
    """Double-clicking a second block while editing commits the
    in-progress edit and reopens the editor on the new block."""
    layout_id, block_id = _create_project_with_block(page)

    # A second block to switch to (below the first, no overlap)
    r = requests.post(
        f"{BASE_URL}/api/layouts/{layout_id}/blocks",
        json={"block_type": "box", "x": 2, "y": 10, "width": 20, "height": 4,
              "content": "Second"},
        timeout=5,
    )
    assert r.status_code == 200
    second_id = r.json()["id"]
    page.reload()
    expect(page.locator(f'.block-preview[data-block-id="{second_id}"]').first).to_be_visible()

    # Start editing the first block
    page.locator(f'.block-preview[data-block-id="{block_id}"]').dblclick()
    textarea = page.locator(".block-edit-overlay textarea")
    expect(textarea).to_be_visible()
    textarea.fill("First saved")

    # Double-click the second block: the first edit is committed and the
    # editor reopens on the second block with its content
    page.locator(f'.block-preview[data-block-id="{second_id}"]').dblclick()
    expect(textarea).to_be_visible()
    expect(textarea).to_have_value("Second")

    # The first edit landed in the database (the PUT was in flight while
    # the editor switched — poll)
    def db_content(block_id_):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        return next(b for b in r.json()["blocks"] if b["id"] == block_id_)["content"]

    for _ in range(20):
        if db_content(block_id) == "First saved":
            break
        page.wait_for_timeout(100)
    assert db_content(block_id) == "First saved"
    assert db_content(second_id) == "Second"


def test_enter_without_changes_sends_no_update(page: Page):
    """Pressing Enter in the inline editor without changing the content
    closes the editor and sends no update request (no-op commit)."""
    layout_id, block_id = _create_project_with_block(page)

    updates = []

    def on_request(req):
        if req.method == "PUT" and f"/blocks/{block_id}" in req.url:
            updates.append(req)

    page.on("request", on_request)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').dblclick()
    textarea = page.locator(".block-edit-overlay textarea")
    expect(textarea).to_be_visible()

    textarea.press("Enter")
    expect(page.locator(".block-edit-overlay")).not_to_be_visible()
    page.wait_for_timeout(300)

    assert updates == []


def test_inline_edit_autosizes_text_block(page: Page):
    """Saving longer text in the inline editor resizes the text block
    (autosize, task 0049); the canvas picks up the new size from the
    merged update response."""
    layout_id, block_id = _create_project_with_block(
        page, block_type="text", content="hello")

    preview = page.locator(f'.block-preview[data-block-id="{block_id}"]')
    expect(preview).to_be_visible()

    # The editor re-renders the canvas once after measuring the real
    # character size — poll until the preview has a box (bounding_box
    # does not retry on its own)
    def preview_width():
        for _ in range(20):
            box = preview.bounding_box()
            if box:
                return box["width"]
            page.wait_for_timeout(100)
        raise AssertionError("block preview has no bounding box")

    width_before = preview_width()

    preview.dblclick()
    textarea = page.locator(".block-edit-overlay textarea")
    expect(textarea).to_be_visible()
    expect(textarea).to_have_value("hello")

    textarea.fill("hello world")
    textarea.press("Enter")
    expect(page.locator(".block-edit-overlay")).not_to_be_visible()

    # The server autosized the block to the new content (11×1, no border).
    # Same fire-and-forget commit as above — poll until the PUT lands.
    size = (0, 0)
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        block = next(b for b in r.json()["blocks"] if b["id"] == block_id)
        size = (block["width"], block["height"])
        if size == (11, 1):
            break
        page.wait_for_timeout(100)
    assert size == (11, 1)

    # The canvas preview grew — the editor merged the stored result back.
    # The commit is fire-and-forget from the keydown handler, so the PUT
    # response (and the re-render) may still be in flight — poll.
    width_after = width_before
    for _ in range(20):
        box = preview.bounding_box()
        if box and box["width"] > width_before:
            width_after = box["width"]
            break
        page.wait_for_timeout(100)
    assert width_after > width_before


def test_single_click_selects_block(page: Page):
    """Single-clicking a block selects it: frame on canvas + highlight in list."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()

    # Semi-transparent selection frame with a resize handle on every
    # corner appears on the canvas; the block actions live in the
    # properties panel
    selection = page.locator(".block-selection")
    expect(selection).to_be_visible()
    expect(selection.locator(".sel-resize")).to_have_count(4)
    expect(selection.locator(".sel-resize--se")).to_be_visible()
    expect(selection.locator(".sel-icon")).to_have_count(0)

    # The block is highlighted in the sidebar list
    expect(page.locator(".block-item--selected")).to_have_count(1)
    expect(page.locator(".block-item--selected .block-item__info strong")).to_have_text("box")


def test_small_block_corner_handles_pushed_outward(page: Page):
    """A 1-char-wide block: the corner handles are pushed outward from
    the selection frame (per axis) so the block stays visible between
    them; a large block keeps the handles centered on its corners."""
    layout_id, box_id = _create_project_with_block(page)

    # Add a 1-char-wide vline next to the box
    r = requests.post(
        f"{BASE_URL}/api/layouts/{layout_id}/blocks",
        json={"block_type": "vline", "x": 30, "y": 2, "width": 1, "height": 10},
        timeout=5,
    )
    assert r.status_code == 200
    line_id = r.json()["id"]
    page.reload()

    def handle_geom(block_id: str) -> dict:
        page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
        return page.evaluate(
            """() => {
                const frame = document.querySelector('.block-selection').getBoundingClientRect();
                const se = document.querySelector('.block-selection .sel-resize--se').getBoundingClientRect();
                return {
                    frame: {x: frame.x, y: frame.y, w: frame.width, h: frame.height},
                    se: {x: se.x, y: se.y, w: se.width, h: se.height},
                };
            }"""
        )

    g = handle_geom(line_id)
    # 1 char wide — the SE handle sits fully to the right of the frame
    assert g["se"]["x"] > g["frame"]["x"] + g["frame"]["w"]
    # 10 rows tall — vertically the handle stays centered on the corner
    assert g["se"]["y"] < g["frame"]["y"] + g["frame"]["h"]

    g = handle_geom(box_id)
    # The 20x4 box is large — the SE handle is centered on the corner
    assert g["se"]["x"] < g["frame"]["x"] + g["frame"]["w"]
    assert g["se"]["y"] < g["frame"]["y"] + g["frame"]["h"]


def test_click_list_item_selects_block(page: Page):
    """Clicking an element in the sidebar list selects it on the canvas."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(".block-item__info").first.click()

    expect(page.locator(".block-selection")).to_be_visible()
    expect(page.locator(".block-item--selected")).to_have_count(1)


def test_click_empty_canvas_deselects(page: Page):
    """Clicking an empty canvas area clears the selection."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    expect(page.locator(".block-selection")).to_be_visible()

    # Click near the bottom-right corner of the render area (no block there)
    box = page.locator(".render-wrapper").bounding_box()
    page.mouse.click(box["x"] + box["width"] - 10, box["y"] + box["height"] - 10)

    expect(page.locator(".block-selection")).not_to_be_visible()
    expect(page.locator(".block-item--selected")).to_have_count(0)


def _create_borderless_box_with_child(page: Page) -> tuple[str, str, str]:
    """Create a project/layout, a borderless box and a content child.

    The box is 20x10 at (2,2) with border_style=none; the child is a
    10x4 content block at relative (2,2) — absolute (5,5). Returns
    (layout_id, box_id, child_id).
    """
    page.goto(BASE_URL)
    page.get_by_role("button", name="+ New Project").click()
    page.get_by_placeholder("Project name...").fill("E2E: Editor Test")
    page.get_by_role("button", name="Create").click()
    expect(page).to_have_title("E2E: Editor Test — boxframe")

    page.get_by_role("button", name="+ New Layout").click()
    page.get_by_placeholder("Layout name...").fill("Editor Test Layout")
    page.get_by_role("button", name="Create").click()
    expect(page).to_have_url(re.compile(f"{BASE_URL}/layout/[0-9a-f-]+"))
    layout_id = re.search(r"/layout/([0-9a-f-]+)", page.url).group(1)

    r = requests.post(
        f"{BASE_URL}/api/layouts/{layout_id}/blocks",
        json={"block_type": "box", "x": 2, "y": 2, "width": 20, "height": 10,
              "border_style": "none", "content": ""},
        timeout=5,
    )
    assert r.status_code == 200
    box_id = r.json()["id"]

    r = requests.post(
        f"{BASE_URL}/api/layouts/{layout_id}/blocks",
        json={"block_type": "content", "x": 2, "y": 2, "width": 10, "height": 4,
              "parent_id": box_id, "content": "hello"},
        timeout=5,
    )
    assert r.status_code == 200
    child_id = r.json()["id"]

    # Reload so the editor renders the new blocks
    page.reload()
    expect(page.locator(f'.block-preview[data-block-id="{child_id}"]')).to_be_visible()
    return layout_id, box_id, child_id


def test_click_borderless_box_child_selects_child(page: Page):
    """A content child of a borderless box is selectable: the child is
    drawn in both layers (ASCII + overlay) with the same 1-cell padding,
    so the hit-test must descend into the borderless container (0070)."""
    layout_id, box_id, child_id = _create_borderless_box_with_child(page)

    page.locator(f'.block-preview[data-block-id="{child_id}"]').click()

    expect(page.locator(".block-selection")).to_be_visible()
    expect(page.locator(".block-item--selected")).to_have_count(1)
    expect(page.locator(".block-item--selected .block-item__info strong")).to_have_text("content")


def test_click_borderless_box_outer_cell_selects_box(page: Page):
    """Clicking the borderless box's outer cell (inside the box, outside
    the child and outside the box's inner area) selects the box itself
    (0070)."""
    layout_id, box_id, child_id = _create_borderless_box_with_child(page)

    # The box's top-left cell (absolute (2,2)) — the child starts at
    # absolute (5,5), so the first cell is the box's own area
    page.locator(f'.block-preview[data-block-id="{box_id}"]').click(position={"x": 1, "y": 1})

    expect(page.locator(".block-selection")).to_be_visible()
    expect(page.locator(".block-item--selected")).to_have_count(1)
    expect(page.locator(".block-item--selected .block-item__info strong")).to_have_text("box")


def test_double_click_borderless_box_child_edits_child(page: Page):
    """Double-clicking the child of a borderless box opens inline
    editing for the child, not the parent (0070)."""
    layout_id, box_id, child_id = _create_borderless_box_with_child(page)

    page.locator(f'.block-preview[data-block-id="{child_id}"]').dblclick()
    textarea = page.locator(".block-edit-overlay textarea")
    expect(textarea).to_be_visible()
    expect(textarea).to_have_value("hello")

    textarea.press("Escape")
    expect(page.locator(".block-edit-overlay")).not_to_be_visible()


def test_panel_duplicate_creates_block_copy(page: Page):
    """The Duplicate action in the properties panel creates a copy of the block."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    page.locator(".block-props .action-btn", has_text="Duplicate").click()

    # Poll: the browser's POST may still be in flight
    blocks = []
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = r.json()["blocks"]
        if len(blocks) == 2:
            break
        page.wait_for_timeout(100)
    assert len(blocks) == 2
    # The copy is offset by one cell and keeps the same content
    copy = next(b for b in blocks if b["id"] != block_id)
    assert copy["content"] == "Old"
    assert (copy["x"], copy["y"]) == (3, 3)
    # The copy becomes the selected element
    expect(page.locator(".block-item--selected")).to_have_count(1)


# Container C at (2,2) 20×8 with two children: A at relative (1,1) 8×2
# and B at relative (1,4) 8×2.
DUPLICATE_NESTED = [
    {"block_type": "box", "x": 2, "y": 2, "width": 20, "height": 8,
     "content": "Container"},
    {"block_type": "box", "x": 1, "y": 1, "width": 8, "height": 2,
     "content": "Child A", "parent_index": 0},
    {"block_type": "box", "x": 1, "y": 4, "width": 8, "height": 2,
     "content": "Child B", "parent_index": 0},
]


def test_duplicate_container_copies_children(page: Page):
    """Duplicating a container copies its whole subtree: the container
    copy is offset by one cell and the children keep their relative
    positions, re-parented to the copy."""
    layout_id, (c_id, a_id, b_id) = _create_project_with_blocks(
        page, DUPLICATE_NESTED)

    # Click the container at a point not covered by a child
    metrics = _canvas_metrics(page, c_id, 20, 8)
    px, py = _grid_point(metrics, 15, 4)
    page.mouse.click(px, py)
    expect(page.locator(".block-item--selected")).to_have_count(1)

    page.locator(".block-props .action-btn", has_text="Duplicate").click()

    # Poll: the browser's replace request may still be in flight
    blocks = []
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = r.json()["blocks"]
        if len(blocks) == 6:
            break
        page.wait_for_timeout(100)
    assert len(blocks) == 6

    by_id = {b["id"]: b for b in blocks}
    originals = {c_id, a_id, b_id}
    copies = [b for b in blocks if b["id"] not in originals]
    assert len(copies) == 3

    c_copy = next(c for c in copies if c["content"] == "Container")
    # The container copy is offset by one cell, same size
    assert c_copy["parent_id"] is None
    assert (c_copy["x"], c_copy["y"]) == (3, 3)
    assert (c_copy["width"], c_copy["height"]) == (20, 8)

    # The children copies keep their relative coordinates and are
    # re-parented to the container copy
    for orig_id, content in ((a_id, "Child A"), (b_id, "Child B")):
        orig = by_id[orig_id]
        copy = next(c for c in copies if c["content"] == content)
        assert copy["parent_id"] == c_copy["id"]
        assert (copy["x"], copy["y"]) == (orig["x"], orig["y"])
        assert (copy["width"], copy["height"]) == (orig["width"], orig["height"])

    # The originals are untouched
    assert by_id[c_id]["parent_id"] is None
    assert by_id[a_id]["parent_id"] == c_id
    assert by_id[b_id]["parent_id"] == c_id

    # The copies become the selected elements
    expect(page.locator(".block-item--selected")).to_have_count(3)


def test_panel_delete_removes_block(page: Page):
    """The Delete action in the properties panel deletes the selected block."""
    layout_id, block_id = _create_project_with_block(page)

    page.on("dialog", lambda dialog: dialog.accept())

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    page.locator(".block-props .action-btn", has_text="Delete").click()

    # Poll: the browser's DELETE may still be in flight
    blocks = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = r.json()["blocks"]
        if blocks == []:
            break
        page.wait_for_timeout(100)
    assert blocks == []
    expect(page.locator(".block-selection")).not_to_be_visible()


def test_web_editor_clear_layout_with_confirmation(page: Page):
    """The Clear button in the web editor asks for confirmation and removes
    all blocks from the database (the layout itself is kept)."""
    layout_id, block_id = _create_project_with_block(page)

    clear_btn = page.locator(".clear-layout-btn")
    expect(clear_btn).to_be_visible()

    # Dismissing the dialog keeps the layout intact
    page.once("dialog", lambda dialog: dialog.dismiss())
    clear_btn.click()
    expect(page.locator(f'.block-preview[data-block-id="{block_id}"]')).to_be_visible()

    # Accepting the dialog clears the layout (blocks removed from the DB)
    page.once("dialog", lambda dialog: dialog.accept())
    clear_btn.click()

    # Poll: the browser's DELETE may still be in flight
    blocks = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = r.json()["blocks"]
        if blocks == []:
            break
        page.wait_for_timeout(100)
    assert blocks == []
    expect(page.locator(".block-preview")).to_have_count(0)
    expect(page.locator(".block-item")).to_have_count(0)

    # The layout itself still exists
    r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
    assert r.status_code == 200


def test_web_editor_undo_redo(page: Page):
    """Undo/Redo restore previous layout states in the database.

    The Undo button reverts the last edit, the Ctrl+Shift+Z hotkey
    re-applies it; the buttons track the stack state."""
    layout_id, block_id = _create_project_with_block(page)

    def db_content():
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        return next(b for b in r.json()["blocks"] if b["id"] == block_id)["content"]

    def wait_content(expected):
        # Poll: the browser's request may still be in flight
        for _ in range(20):
            if db_content() == expected:
                return
            page.wait_for_timeout(100)
        assert db_content() == expected

    # Edit the content: "Old" → "New text"
    page.locator(f'.block-preview[data-block-id="{block_id}"]').dblclick()
    textarea = page.locator(".block-edit-overlay textarea")
    expect(textarea).to_be_visible()
    textarea.fill("New text")
    textarea.press("Enter")
    expect(page.locator(".block-edit-overlay")).not_to_be_visible()
    wait_content("New text")

    undo_btn = page.locator(".undo-btn")
    redo_btn = page.locator(".redo-btn")
    expect(undo_btn).to_be_enabled()
    expect(redo_btn).to_be_disabled()

    # Undo: the content reverts to "Old"
    undo_btn.click()
    wait_content("Old")
    expect(undo_btn).to_be_disabled()
    expect(redo_btn).to_be_enabled()

    # Redo via the Ctrl+Shift+Z hotkey: "New text" comes back
    page.keyboard.press("Control+Shift+z")
    wait_content("New text")
    expect(redo_btn).to_be_disabled()


def test_web_editor_undo_redo_hotkey_series(page: Page):
    """Ctrl+Z / Ctrl+Shift+Z / Ctrl+Y drive the same history as the toolbar
    buttons, and the buttons stay in sync with the stacks.

    A series of hotkey presses leaves the document in a consistent state:
    every undo steps back exactly one edit, every redo steps forward one,
    and the Undo/Redo buttons enable/disable accordingly."""
    layout_id, block_id = _create_project_with_block(page)

    def db_content():
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        return next(b for b in r.json()["blocks"] if b["id"] == block_id)["content"]

    def wait_content(expected):
        for _ in range(20):
            if db_content() == expected:
                return
            page.wait_for_timeout(100)
        assert db_content() == expected

    undo_btn = page.locator(".undo-btn")
    redo_btn = page.locator(".redo-btn")

    # Nothing to undo yet — both buttons reflect the empty stacks
    expect(undo_btn).to_be_disabled()
    expect(redo_btn).to_be_disabled()

    # Three successive edits (each is one history entry; the coalescing
    # window is 500 ms, so the waits keep them separate)
    for text in ("First", "Second", "Third"):
        page.locator(f'.block-preview[data-block-id="{block_id}"]').dblclick()
        textarea = page.locator(".block-edit-overlay textarea")
        expect(textarea).to_be_visible()
        textarea.fill(text)
        textarea.press("Enter")
        expect(page.locator(".block-edit-overlay")).not_to_be_visible()
        wait_content(text)
        page.wait_for_timeout(600)

    expect(undo_btn).to_be_enabled()
    expect(redo_btn).to_be_disabled()

    # Undo the whole series with the hotkey, one edit at a time
    page.keyboard.press("Control+z")
    wait_content("Second")
    page.keyboard.press("Control+z")
    wait_content("First")
    expect(undo_btn).to_be_enabled()
    expect(redo_btn).to_be_enabled()

    # The toolbar button and the hotkey share one history: clicking Undo
    # steps back to the original content, and the button disables there
    undo_btn.click()
    wait_content("Old")
    expect(undo_btn).to_be_disabled()
    expect(redo_btn).to_be_enabled()

    # Redo the whole series back: Ctrl+Y (alternative) then Ctrl+Shift+Z
    page.keyboard.press("Control+y")
    wait_content("First")
    page.keyboard.press("Control+Shift+z")
    wait_content("Second")
    page.keyboard.press("Control+Shift+z")
    wait_content("Third")
    expect(redo_btn).to_be_disabled()
    expect(undo_btn).to_be_enabled()

    # Undoing one step and re-editing clears the redo stack
    page.keyboard.press("Control+z")
    wait_content("Second")
    page.locator(f'.block-preview[data-block-id="{block_id}"]').dblclick()
    textarea = page.locator(".block-edit-overlay textarea")
    textarea.fill("Branch")
    textarea.press("Enter")
    wait_content("Branch")
    expect(redo_btn).to_be_disabled()


def test_web_editor_undo_in_text_field_is_native(page: Page):
    """Ctrl+Z inside a text field is the browser's native text undo — it
    must NOT revert the document.

    The inline content editor is a <textarea>: typing into it and pressing
    Ctrl+Z undoes the typed characters inside the field while the layout
    (and the history stacks) stay untouched — the Undo button, disabled
    before the edit, is still disabled afterwards."""
    layout_id, block_id = _create_project_with_block(page, content="Old")

    undo_btn = page.locator(".undo-btn")
    expect(undo_btn).to_be_disabled()

    # Open the inline editor and type (real keystrokes — native undo
    # records them as typing steps)
    page.locator(f'.block-preview[data-block-id="{block_id}"]').dblclick()
    textarea = page.locator(".block-edit-overlay textarea")
    expect(textarea).to_be_visible()
    textarea.click()
    page.keyboard.type(" extra words")
    expect(textarea).to_have_value("Old extra words")

    # Ctrl+Z reverts the typed text INSIDE the field (Chromium groups
    # typing into undo steps, so assert the value changed rather than the
    # exact step granularity)...
    page.keyboard.press("Control+z")
    expect(textarea).not_to_have_value("Old extra words")

    # ...and does NOT touch the document: no history entry was created, so
    # the Undo button is still disabled and the inline editor is still open
    expect(undo_btn).to_be_disabled()
    expect(textarea).to_be_visible()

    # Cancel the edit — the stored content is untouched
    page.keyboard.press("Escape")
    expect(page.locator(".block-edit-overlay")).not_to_be_visible()

    def db_content():
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        return next(b for b in r.json()["blocks"] if b["id"] == block_id)["content"]

    assert db_content() == "Old"
    expect(undo_btn).to_be_disabled()


def test_web_editor_undo_in_props_field_is_native(page: Page):
    """Ctrl+Z inside a properties-panel field is native text undo too.

    The panel's Content field is a <textarea> in the all-properties modal:
    Ctrl+Z there reverts the field's own text and must not roll back the
    layout."""
    layout_id, block_id = _create_project_with_block(page, content="Old")

    undo_btn = page.locator(".undo-btn")
    expect(undo_btn).to_be_disabled()

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()
    panel.locator(".action-btn.props-modal-btn").click()
    modal = page.locator(".props-modal")
    expect(modal).to_be_visible()

    field = modal.locator("textarea")
    expect(field).to_have_value("Old")
    field.click()
    page.keyboard.type(" typed words")
    expect(field).to_have_value("Old typed words")

    # Native text undo inside the panel field (typing is grouped into
    # undo steps, so only "changed" is asserted)
    page.keyboard.press("Control+z")
    expect(field).not_to_have_value("Old typed words")
    # The document was not rolled back — the history is still empty
    expect(undo_btn).to_be_disabled()
    expect(modal).to_be_visible()

    # The block on the canvas is untouched
    expect(page.locator(f'.block-preview[data-block-id="{block_id}"]')).to_be_visible()


def test_drag_block_past_canvas_edges(page: Page):
    """A block can be dragged past the right/bottom edge of the rendered
    canvas — the drag keeps tracking while the cursor is outside the art."""
    layout_id, block_id = _create_project_with_block(page)

    # The editor re-renders the canvas once more after measuring the real
    # character size — poll until both boxes are available, captured
    # atomically (one evaluate) so they come from the same DOM generation.
    boxes = None
    for _ in range(20):
        boxes = page.evaluate("""(blockId) => {
            const w = document.querySelector('.render-wrapper');
            const b = document.querySelector('.block-preview[data-block-id="' + blockId + '"]');
            if (!w || !b) return null;
            const wr = w.getBoundingClientRect();
            const br = b.getBoundingClientRect();
            return {
                wrapper: {x: wr.x, y: wr.y, width: wr.width, height: wr.height},
                block: {x: br.x, y: br.y, width: br.width, height: br.height},
            };
        }""", block_id)
        if boxes:
            break
        page.wait_for_timeout(100)
    assert boxes is not None
    wrapper_box, block_box = boxes["wrapper"], boxes["block"]

    # Start the drag from the middle of the block (20×4 at (2,2))
    start_x = block_box["x"] + block_box["width"] / 2
    start_y = block_box["y"] + block_box["height"] / 2

    # Target: past the bottom-right corner of the canvas
    end_x = wrapper_box["x"] + wrapper_box["width"] + 50
    end_y = wrapper_box["y"] + wrapper_box["height"] + 50

    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(end_x, end_y, steps=10)
    page.mouse.up()

    # Poll: the browser's PUT may still be in flight
    block = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        block = next(b for b in r.json()["blocks"] if b["id"] == block_id)
        if block["x"] > 2 or block["y"] > 2:
            break
        page.wait_for_timeout(100)
    # The block extends past the original canvas (80×24) on both axes
    assert block["x"] + block["width"] > 80
    assert block["y"] + block["height"] > 24


def test_selection_resize_handle_resizes_block(page: Page):
    """Dragging the bottom-right handle on the selection frame resizes the
    block; the top-left corner stays in place."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()

    # Estimate the character cell size from the block's rendered size (20x4)
    block_box = page.locator(f'.block-preview[data-block-id="{block_id}"]').bounding_box()
    cw = block_box["width"] / 20
    ch = block_box["height"] / 4

    handle = page.locator(".block-selection .sel-resize--se")
    h = handle.bounding_box()
    start_x = h["x"] + h["width"] / 2
    start_y = h["y"] + h["height"] / 2

    # Drag +2 cells right, +1 cell down
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(start_x + 2 * cw, start_y + 1 * ch, steps=5)
    page.mouse.up()

    # Poll: the browser's PUT may still be in flight
    block = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        block = next(b for b in r.json()["blocks"] if b["id"] == block_id)
        if (block["width"], block["height"]) == (22, 5):
            break
        page.wait_for_timeout(100)
    assert (block["width"], block["height"]) == (22, 5)


def test_selection_nw_handle_resizes_block(page: Page):
    """Dragging the top-left handle moves the top-left corner; the
    bottom-right corner stays in place (x/y and the size all change)."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()

    # Estimate the character cell size from the block's rendered size (20x4)
    block_box = page.locator(f'.block-preview[data-block-id="{block_id}"]').bounding_box()
    cw = block_box["width"] / 20
    ch = block_box["height"] / 4

    handle = page.locator(".block-selection .sel-resize--nw")
    h = handle.bounding_box()
    start_x = h["x"] + h["width"] / 2
    start_y = h["y"] + h["height"] / 2

    # Drag -2 cells left, +1 cell down: (2,2,20,4) → (0,3,22,3)
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(start_x - 2 * cw, start_y + 1 * ch, steps=5)
    page.mouse.up()

    # Poll: the browser's PUT may still be in flight
    block = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        block = next(b for b in r.json()["blocks"] if b["id"] == block_id)
        if (block["x"], block["y"], block["width"], block["height"]) == (0, 3, 22, 3):
            break
        page.wait_for_timeout(100)
    assert (block["x"], block["y"], block["width"], block["height"]) == (0, 3, 22, 3)


def test_props_panel_hidden_during_move_and_resize(page: Page):
    """The properties panel is hidden while a move or resize drag is in
    progress and reappears once the drag ends."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()

    # Move drag: the panel hides mid-drag and comes back on mouseup
    block_box = page.locator(f'.block-preview[data-block-id="{block_id}"]').bounding_box()
    start_x = block_box["x"] + block_box["width"] / 2
    start_y = block_box["y"] + block_box["height"] / 2
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(start_x + 5, start_y + 5, steps=5)
    expect(panel).not_to_be_visible()
    page.mouse.up()
    expect(panel).to_be_visible()

    # Resize drag: same behavior for the corner handle
    handle = page.locator(".block-selection .sel-resize--se")
    h = handle.bounding_box()
    hx, hy = h["x"] + h["width"] / 2, h["y"] + h["height"] / 2
    page.mouse.move(hx, hy)
    page.mouse.down()
    page.mouse.move(hx + 5, hy + 5, steps=5)
    expect(panel).not_to_be_visible()
    page.mouse.up()
    expect(panel).to_be_visible()


def test_selection_group_resize_resizes_all_blocks(page: Page):
    """Dragging a corner handle of a multi-selection resizes the whole
    group: every block gets the bounding-box delta (position + size)."""
    layout_id, block_id = _create_project_with_block(page)

    # A second block to the right of the first (2,2,20,4) → (30,2,10,4)
    r = requests.post(
        f"{BASE_URL}/api/layouts/{layout_id}/blocks",
        json={
            "block_type": "box",
            "x": 30, "y": 2, "width": 10, "height": 4,
            "content": "B",
        },
        timeout=5,
    )
    assert r.status_code == 200
    block2_id = r.json()["id"]

    # Reload so the editor renders the new block
    page.reload()
    expect(page.locator(f'.block-preview[data-block-id="{block2_id}"]')).to_be_visible()

    # Select both blocks via the sidebar list (click + shift+click) — the
    # floating properties panel covers the second block on the canvas
    page.locator('.block-item[data-coords="2,2"]').click()
    page.locator('.block-item[data-coords="30,2"]').click(modifiers=["Shift"])
    expect(page.locator(".block-item--selected")).to_have_count(2)

    # Estimate the character cell size from the first block's rendered size
    block_box = page.locator(f'.block-preview[data-block-id="{block_id}"]').bounding_box()
    cw = block_box["width"] / 20
    ch = block_box["height"] / 4

    # Group bbox: (2,2,38,4). Drag the 'nw' handle -2 cells left, +1 down
    # → (0,3,40,3): every block shifts by (-2, +1) and grows by (+2, -1)
    handle = page.locator(".block-selection .sel-resize--nw")
    h = handle.bounding_box()
    start_x = h["x"] + h["width"] / 2
    start_y = h["y"] + h["height"] / 2
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(start_x - 2 * cw, start_y + 1 * ch, steps=5)
    page.mouse.up()

    # Poll: the browser's batch PUT may still be in flight
    blocks = {}
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = {b["id"]: b for b in r.json()["blocks"]}
        b1, b2 = blocks[block_id], blocks[block2_id]
        if (b1["x"], b1["y"], b1["width"], b1["height"]) == (0, 3, 22, 3) and \
           (b2["x"], b2["y"], b2["width"], b2["height"]) == (28, 3, 12, 3):
            break
        page.wait_for_timeout(100)
    b1, b2 = blocks[block_id], blocks[block2_id]
    assert (b1["x"], b1["y"], b1["width"], b1["height"]) == (0, 3, 22, 3)
    assert (b2["x"], b2["y"], b2["width"], b2["height"]) == (28, 3, 12, 3)


def test_properties_panel_shows_next_to_selected_block(page: Page):
    """Selecting a block shows a floating properties panel next to it."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()

    panel = page.locator(".block-props")
    expect(panel).to_be_visible()
    expect(panel.locator(".block-props__type")).to_have_text("box")

    # The panel floats to the right of the block (the preferred side) and
    # stays inside the visible canvas area
    block_box = page.locator(f'.block-preview[data-block-id="{block_id}"]').bounding_box()
    panel_box = panel.bounding_box()
    canvas_box = page.locator(".canvas-container").bounding_box()
    assert panel_box["x"] >= block_box["x"] + block_box["width"] - 1
    assert panel_box["x"] >= canvas_box["x"]
    assert panel_box["y"] >= canvas_box["y"]
    assert panel_box["x"] + panel_box["width"] <= canvas_box["x"] + canvas_box["width"]
    assert panel_box["y"] + panel_box["height"] <= canvas_box["y"] + canvas_box["height"]

    # The Line Style buttons reflect the current border style
    style = panel.locator('.props-section[data-section="Style"]')
    expect(style.locator(".style-btn")).to_have_count(5)
    expect(style.locator(".style-btn--active")).to_have_count(1)
    expect(style.locator(".style-btn--active")).to_have_attribute("title", "solid")


def test_properties_panel_updates_border_style(page: Page):
    """Changing the style in the properties panel persists to the database."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()

    panel.locator(
        '.props-section[data-section="Style"] .style-btn[title=\'dashed\']'
    ).click()

    # Poll: the browser's PUT may still be in flight
    block = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        block = next(b for b in r.json()["blocks"] if b["id"] == block_id)
        if block["border_style"] == "dashed":
            break
        page.wait_for_timeout(100)
    assert block["border_style"] == "dashed"


def test_props_modal_geometry_fields_in_one_row(page: Page):
    """The modal's Geometry fields sit in a three-column grid (X/Y/W,
    H/Order); each label sits to the left of its input, not above it."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    page.locator(".block-props .action-btn.props-modal-btn").click()
    modal = page.locator(".props-modal")
    expect(modal).to_be_visible()

    inputs = modal.locator(".props-section__body input[type=number]")
    expect(inputs).to_have_count(5)
    expect(inputs.first).to_be_visible()

    boxes = [inputs.nth(i).bounding_box() for i in range(5)]
    assert all(b is not None for b in boxes)

    # Three-column grid: X/Y/W share a row, H/Order the next — the same
    # top within a row (up to a couple of px), strictly increasing left
    # within a row, rows stacked top to bottom
    assert abs(boxes[0]["y"] - boxes[1]["y"]) <= 2
    assert abs(boxes[1]["y"] - boxes[2]["y"]) <= 2
    assert abs(boxes[3]["y"] - boxes[4]["y"]) <= 2
    assert boxes[3]["y"] > boxes[0]["y"]
    assert boxes[1]["x"] > boxes[0]["x"]
    assert boxes[2]["x"] > boxes[1]["x"]
    assert boxes[4]["x"] > boxes[3]["x"]

    # The label of each field is to the left of its input, vertically
    # centered against it
    for i in range(5):
        label = modal.locator(".props-section__body .prop--inline > span").nth(i).bounding_box()
        inp = boxes[i]
        assert label is not None
        assert label["x"] + label["width"] <= inp["x"] + 1
        label_cy = label["y"] + label["height"] / 2
        assert inp["y"] <= label_cy <= inp["y"] + inp["height"]


def test_properties_panel_section_order(page: Page):
    """The floating panel keeps the primary sections only (task 0054):
    actions, Style, Fill, Text (for a box — no Arrows); Geometry and
    Content live in the all-properties modal, which shows all five
    sections. Sections are always open (no headers/collapse)."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()

    sections = panel.locator(".props-section")
    expect(sections).to_have_count(3)
    assert [
        sections.nth(i).get_attribute("data-section") for i in range(3)
    ] == ["Style", "Fill", "Text"]

    tops = [panel.locator(".block-props__actions").bounding_box()["y"]]
    tops += [sections.nth(i).bounding_box()["y"] for i in range(3)]
    assert all(b > a for a, b in zip(tops, tops[1:]))

    # The modal: all sections (primary + secondary)
    panel.locator(".action-btn.props-modal-btn").click()
    modal = page.locator(".props-modal")
    expect(modal).to_be_visible()

    modal_sections = modal.locator(".props-section")
    expect(modal_sections).to_have_count(5)
    assert [
        modal_sections.nth(i).get_attribute("data-section") for i in range(5)
    ] == ["Style", "Fill", "Text", "Geometry", "Content"]


def test_props_panel_actions_fit_inside_panel(page: Page):
    """Every action button of the floating properties panel — including the
    last one ("⚙ Properties") — stays inside the panel box.

    Regression: the panel has a fixed width (propsPanelStyle emits
    width:264px) while the actions row held five buttons in a single
    non-wrapping flex row, so the row overflowed the panel and the
    Properties button hung outside its right border. The row now wraps
    between buttons (white-space: nowrap keeps each label on one line).
    """
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()

    # The floating (non-sheet) variant lives at lg widths (≥1024 — below
    # that the phone layout turns the panel into a sheet, covered by
    # tests/e2e/test_mobile_layout.py). Check the default width and the
    # narrowest desktop width.
    for width in (1280, 1024):
        page.set_viewport_size({"width": width, "height": 720})
        page.wait_for_timeout(200)

        pbox = panel.bounding_box()
        assert pbox is not None, f"panel has no box at width {width}"

        # The actions row must not overflow its own box (nothing clipped).
        overflow = page.locator(".block-props__actions").evaluate(
            "el => el.scrollWidth - el.clientWidth")
        assert overflow <= 1, (
            f"actions row overflows its box at viewport width {width}: "
            f"scrollWidth - clientWidth = {overflow}px")

        # Every button sits strictly inside the panel rectangle.
        for i in range(page.locator(".block-props .action-btn").count()):
            btn = page.locator(".block-props .action-btn").nth(i)
            name = btn.get_attribute("class")
            bbox = btn.bounding_box()
            assert bbox is not None, f"{name} has no box at width {width}"
            assert bbox["x"] >= pbox["x"] - 1, (
                f"{name} overflows the panel's left edge at width {width}: "
                f"button x={bbox['x']:.1f} < panel x={pbox['x']:.1f}")
            assert bbox["x"] + bbox["width"] <= pbox["x"] + pbox["width"] + 1, (
                f"{name} overflows the panel's right edge at width {width}: "
                f"button right={bbox['x'] + bbox['width']:.1f} > "
                f"panel right={pbox['x'] + pbox['width']:.1f}")
            assert bbox["y"] + bbox["height"] <= pbox["y"] + pbox["height"] + 1, (
                f"{name} overflows the panel's bottom edge at width {width}: "
                f"button bottom={bbox['y'] + bbox['height']:.1f} > "
                f"panel bottom={pbox['y'] + pbox['height']:.1f}")


def test_props_modal_esc_closes_modal_then_selection(page: Page):
    """Escape closes the modal first (even from its own fields); the
    second Escape clears the selection (the floating panel hides)."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()

    panel.locator(".action-btn.props-modal-btn").click()
    modal = page.locator(".props-modal")
    expect(modal).to_be_visible()

    # Wait for the Align icons to load: until `align-icons-ok` flips,
    # the button text is visible and the dialog height (and the field
    # positions inside it) can still shift
    expect(page.locator(".editor-root")).to_have_class(
        re.compile("align-icons-ok"))

    # Esc from a modal field closes the modal (the field doesn't
    # swallow it) — the selection (and the floating panel) survives
    modal.locator('.props-section[data-section="Geometry"] input[type=number]').first.click()
    page.keyboard.press("Escape")
    expect(modal).to_be_hidden()
    expect(panel).to_be_visible()

    # `closePropsModal()` returns focus to the canvas in a $nextTick
    # callback. The second Escape only clears the selection when it does
    # NOT land on a form control (the `!inField` guard): if it is pressed
    # while focus is still on the modal's input, the guard swallows it and
    # the selection survives — the flake (target=INPUT on the 2nd Escape).
    # Wait for the focus hand-back that the product guarantees, instead of
    # assuming the nextTick already ran.
    page.wait_for_function(
        """() => {
            const a = document.activeElement;
            return !!a && a.classList && a.classList.contains('canvas-container');
        }""",
        timeout=5000,
    )

    # Second Esc: the selection is cleared
    page.keyboard.press("Escape")
    expect(panel).to_be_hidden()


def test_props_modal_esc_from_close_button_closes_only_modal(page: Page):
    """Escape pressed while focus is on the × close button (the default
    state right after opening the modal) closes ONLY the modal — the
    selection survives.

    Guards against a duplicate document keydown listener (a double
    init()): with two listeners, one Escape both closed the modal (first
    listener) and cleared the selection (second listener, which saw
    showPropsModal already false). The existing Esc test presses from a
    modal field, where the inField guard masks the duplicate."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()

    panel.locator(".action-btn.props-modal-btn").click()
    modal = page.locator(".props-modal")
    expect(modal).to_be_visible()

    # Focus is on the × close button (openPropsModal focuses it) — a
    # non-input element, so the inField guard does not mask a duplicate
    # keydown listener
    expect(page.locator(".props-modal__close")).to_be_focused()

    page.keyboard.press("Escape")
    expect(modal).to_be_hidden()
    # Only the modal closes — the selection (and the floating panel)
    # survives
    expect(panel).to_be_visible()


def test_props_modal_draggable_by_header(page: Page):
    """The modal dialog can be dragged by its header. The position
    survives close/reopen within the session; the × button still closes
    the dialog (a press on it doesn't start a drag)."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()

    panel.locator(".action-btn.props-modal-btn").click()
    dialog = page.locator(".props-modal__dialog")
    expect(dialog).to_be_visible()

    # Wait for the Align icons to load: until `align-icons-ok` flips,
    # the dialog height can still shift
    expect(page.locator(".editor-root")).to_have_class(
        re.compile("align-icons-ok"))

    start = dialog.bounding_box()
    head = page.locator(".props-modal__head").bounding_box()
    page.mouse.move(head["x"] + head["width"] / 2,
                    head["y"] + head["height"] / 2)
    page.mouse.down()
    page.mouse.move(head["x"] + head["width"] / 2 + 60,
                    head["y"] + head["height"] / 2 + 40, steps=5)
    page.mouse.up()

    moved = dialog.bounding_box()
    assert moved["x"] > start["x"]
    assert moved["y"] > start["y"]

    # The × button still closes the dialog (a press on it doesn't
    # start a drag)
    page.locator(".props-modal__close").click()
    expect(dialog).to_be_hidden()

    # Reopen: the position is kept for the session
    panel.locator(".action-btn.props-modal-btn").click()
    expect(dialog).to_be_visible()
    kept = dialog.bounding_box()
    assert abs(kept["x"] - moved["x"]) < 2
    assert abs(kept["y"] - moved["y"]) < 2


def test_props_modal_updates_on_selection_change(page: Page):
    """The overlay is transparent to clicks: selecting another block
    while the modal is open updates its content in place (the sections
    follow the new block's type)."""
    layout_id, block_id = _create_project_with_block(page)

    # A second block of another type (hline — a line, no Fill section),
    # far from the dialog so the click isn't covered by it
    r = requests.post(
        f"{BASE_URL}/api/layouts/{layout_id}/blocks",
        json={
            "block_type": "hline",
            "x": 30, "y": 1, "width": 10, "height": 1,
            "content": "",
            "border_style": "solid",
        },
        timeout=5,
    )
    assert r.status_code == 200
    line_id = r.json()["id"]
    page.reload()

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    page.locator(".block-props .action-btn.props-modal-btn").click()
    modal = page.locator(".props-modal")
    expect(modal).to_be_visible()
    expect(modal.locator(".props-modal__type")).to_have_text("box")
    expect(modal.locator('.props-section[data-section="Fill"]')).to_have_count(1)

    # Click the line block THROUGH the dimming overlay: the modal
    # stays open and shows the line's sections (no Fill)
    page.locator(f'.block-preview[data-block-id="{line_id}"]').click()
    expect(modal).to_be_visible()
    expect(modal.locator(".props-modal__type")).to_have_text("hline")
    expect(modal.locator('.props-section[data-section="Fill"]')).to_have_count(0)
    expect(modal.locator('.props-section[data-section="Style"]')).to_have_count(1)
    expect(modal.locator('.props-section[data-section="Geometry"]')).to_have_count(1)


def test_props_modal_closes_when_selection_cleared(page: Page):
    """Deleting the selection while the modal is open closes it (the
    flag resets when the selection is cleared)."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    page.locator(".block-props .action-btn.props-modal-btn").click()
    modal = page.locator(".props-modal")
    expect(modal).to_be_visible()

    # Delete the selection with the Delete key (accept the
    # confirmation dialog)
    page.on("dialog", lambda d: d.accept())
    page.keyboard.press("Delete")
    expect(modal).to_be_hidden()
    expect(page.locator(".block-props")).to_be_hidden()


def test_props_modal_content_textarea_saves(page: Page):
    """The modal's Content section is a multi-line textarea; the value
    is committed on blur (closing the modal) and persists to the
    database."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    page.locator(".block-props .action-btn.props-modal-btn").click()
    modal = page.locator(".props-modal")
    expect(modal).to_be_visible()

    # Wait for the Text icons to load (the dialog height and the field
    # positions inside it settle only after `align-icons-ok` flips)
    expect(page.locator(".editor-root")).to_have_class(
        re.compile("align-icons-ok"))

    textarea = modal.locator('.props-section[data-section="Content"] textarea')
    expect(textarea).to_have_count(1)
    # No single-line input for the content in the modal
    expect(
        modal.locator('.props-section[data-section="Content"] input[type=text]')
    ).to_have_count(0)

    textarea.fill("line one\nline two")
    # Closing the modal blurs the textarea → the change is committed
    modal.locator(".props-modal__close").click()
    expect(modal).to_be_hidden()

    # Poll: the browser's PUT may still be in flight
    block = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        block = next(b for b in r.json()["blocks"] if b["id"] == block_id)
        if block["content"] == "line one\nline two":
            break
        page.wait_for_timeout(100)
    assert block["content"] == "line one\nline two"


def test_properties_panel_updates_fill(page: Page):
    """Picking a fill character persists to meta.fill; the ∅ option
    clears it (the meta key is removed)."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()

    fill_section = panel.locator('.props-section[data-section="Fill"]')
    # The char-picker: 6 fill characters + the space (␣) + the ∅ (none)
    # sentinel
    expect(fill_section.locator(".style-btn")).to_have_count(8)
    # No fill yet → the ∅ button is active
    expect(fill_section.locator(".style-btn--active")).to_have_count(1)
    expect(fill_section.locator(".style-btn--active")).to_have_attribute("title", "none")

    fill_section.locator(".style-btn[title='█']").click()

    # Poll: the browser's PUT may still be in flight
    block = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        block = next(b for b in r.json()["blocks"] if b["id"] == block_id)
        if block["meta"].get("fill") == "█":
            break
        page.wait_for_timeout(100)
    assert block["meta"].get("fill") == "█"

    # The picked character is now the active button
    expect(fill_section.locator(".style-btn--active")).to_have_attribute("title", "█")

    # ∅ clears the fill (the meta key is removed)
    fill_section.locator(".style-btn[title='none']").click()
    block = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        block = next(b for b in r.json()["blocks"] if b["id"] == block_id)
        if "fill" not in block["meta"]:
            break
        page.wait_for_timeout(100)
    assert "fill" not in block["meta"]

    # The space (␣) option stores a real " " value (erases the block below)
    fill_section.locator(".style-btn[title=' ']").click()
    block = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        block = next(b for b in r.json()["blocks"] if b["id"] == block_id)
        if block["meta"].get("fill") == " ":
            break
        page.wait_for_timeout(100)
    assert block["meta"].get("fill") == " "


def _wait_block_meta(page: Page, layout_id: str, block_id: str,
                     predicate) -> dict:
    """Poll the API until the block's meta satisfies the predicate."""
    block = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        block = next(b for b in r.json()["blocks"] if b["id"] == block_id)
        if predicate(block["meta"]):
            break
        page.wait_for_timeout(100)
    return block


def test_properties_panel_updates_alignment(page: Page):
    """Picking an alignment persists to meta.text_align /
    meta.vertical_align; picking the default clears the meta key
    (clearDefault — the default is implicit)."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()

    text_section = panel.locator('.props-section[data-section="Text"]')
    # Two segmented rows: H Align (left/center/right) + V Align
    # (top/middle/bottom) + the hide-text toggle (one icon button)
    expect(text_section.locator(".style-btn")).to_have_count(7)
    # The buttons show SVG icons (CSS-mask classes, static/icons/),
    # not the option text
    expect(text_section.locator(".style-btn--icon")).to_have_count(7)
    expect(text_section.locator(".style-btn--align-center")).to_have_count(1)
    expect(text_section.locator(".style-btn--align-middle")).to_have_count(1)
    # The icons load in the web editor — the editor flips `align-icons-ok`
    # on the root (the fallback option text is hidden by CSS)
    expect(page.locator(".editor-root")).to_have_class(
        re.compile("align-icons-ok"))
    # No alignment yet → the defaults are active (left / top); the
    # toggle is inactive (the text is visible)
    active_titles = text_section.locator(".style-btn--active")
    expect(active_titles).to_have_count(2)
    assert sorted(
        active_titles.nth(i).get_attribute("title") for i in range(2)
    ) == ["left", "top"]

    text_section.locator(".style-btn[title='center']").click()
    block = _wait_block_meta(
        page, layout_id, block_id,
        lambda m: m.get("text_align") == "center",
    )
    assert block["meta"].get("text_align") == "center"
    assert "vertical_align" not in block["meta"]

    text_section.locator(".style-btn[title='middle']").click()
    block = _wait_block_meta(
        page, layout_id, block_id,
        lambda m: m.get("vertical_align") == "middle",
    )
    assert block["meta"] == {"text_align": "center", "vertical_align": "middle"}

    # Picking the default (left) clears the meta key
    text_section.locator(".style-btn[title='left']").click()
    block = _wait_block_meta(
        page, layout_id, block_id,
        lambda m: "text_align" not in m,
    )
    assert block["meta"] == {"vertical_align": "middle"}


def test_properties_panel_hide_text_toggle(page: Page):
    """The hide-text toggle in the Text section persists meta.hide_text;
    the button shows the CURRENT state's icon (eye / eye-off) and a
    second click clears the meta key (the default is implicit)."""
    layout_id, block_id = _create_project_with_block(page)

    page.locator(f'.block-preview[data-block-id="{block_id}"]').click()
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()

    text_section = panel.locator('.props-section[data-section="Text"]')
    # Visible → the eye icon, title "Hide text", inactive
    toggle = text_section.locator(".style-btn--text-eye")
    expect(toggle).to_have_count(1)
    expect(toggle).to_have_attribute("title", "Hide text")
    expect(toggle).not_to_have_class(re.compile("style-btn--active"))

    # Click → meta.hide_text = true; the button flips to eye-off
    toggle.click()
    block = _wait_block_meta(
        page, layout_id, block_id,
        lambda m: m.get("hide_text") is True,
    )
    assert block["meta"].get("hide_text") is True
    toggle_off = text_section.locator(".style-btn--text-eye-off")
    expect(toggle_off).to_have_count(1)
    expect(toggle_off).to_have_attribute("title", "Show text")
    expect(toggle_off).to_have_class(re.compile("style-btn--active"))

    # Click again → the meta key is cleared
    toggle_off.click()
    block = _wait_block_meta(
        page, layout_id, block_id,
        lambda m: "hide_text" not in m,
    )
    assert "hide_text" not in block["meta"]
    expect(text_section.locator(".style-btn--text-eye")).to_have_count(1)


def test_properties_panel_updates_arrows(page: Page):
    """Picking an arrow persists to meta.arrow_start / meta.arrow_end;
    the ∅ option clears the meta key. Start/End are two selects sharing
    one row; the option labels are the head glyphs (hline ◀/▶/◆/◇/●/○)."""
    layout_id, [line_id] = _create_project_with_blocks(page, [
        {"block_type": "hline", "x": 2, "y": 2, "width": 12, "height": 1},
    ])
    _wait_editor_ready(page, 1)

    page.locator(f'.block-preview[data-block-id="{line_id}"]').click()
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()
    expect(panel.locator(".block-props__type")).to_have_text("hline")

    arrows = panel.locator('.props-section[data-section="Arrows"]')
    # Two selects side by side: Start + End (∅ + 6 shapes each)
    selects = arrows.locator("select")
    expect(selects).to_have_count(2)
    # One row: both selects share the same top (up to a couple of px)
    start_box = selects.nth(0).bounding_box()
    end_box = selects.nth(1).bounding_box()
    assert abs(start_box["y"] - end_box["y"]) <= 2
    assert end_box["x"] > start_box["x"]
    # The option labels are the head glyphs (hline direction)
    expect(selects.nth(0).locator("option")).to_have_count(7)
    expect(selects.nth(0).locator("option[value='arrow']")).to_have_text("◀")
    expect(selects.nth(1).locator("option[value='arrow']")).to_have_text("▶")
    # No arrows yet → both selects show the ∅ (none) default
    expect(selects.nth(0)).to_have_value("none")
    expect(selects.nth(1)).to_have_value("none")

    selects.nth(0).select_option("arrow")
    block = _wait_block_meta(
        page, layout_id, line_id,
        lambda m: m.get("arrow_start") == "arrow",
    )
    assert block["meta"].get("arrow_start") == "arrow"
    assert "arrow_end" not in block["meta"]

    selects.nth(1).select_option("diamond")
    block = _wait_block_meta(
        page, layout_id, line_id,
        lambda m: m.get("arrow_end") == "diamond",
    )
    assert block["meta"] == {"arrow_start": "arrow", "arrow_end": "diamond"}

    # ∅ clears the key (the meta key is removed)
    selects.nth(0).select_option("none")
    block = _wait_block_meta(
        page, layout_id, line_id,
        lambda m: "arrow_start" not in m,
    )
    assert block["meta"] == {"arrow_end": "diamond"}


def test_properties_panel_selects_show_existing_arrows(page: Page):
    """The Start/End selects show the block's existing arrow values on
    selection (regression: a :value binding on the select ran before the
    x-for options existed, so a freshly created select showed the first
    option — ∅ — instead of the stored value)."""
    layout_id, [line_id] = _create_project_with_blocks(page, [
        {"block_type": "hline", "x": 2, "y": 2, "width": 12, "height": 1,
         "meta": {"arrow_start": "diamond", "arrow_end": "circle"}},
    ])
    _wait_editor_ready(page, 1)

    selects = page.locator('.props-section[data-section="Arrows"] select')

    page.locator(f'.block-preview[data-block-id="{line_id}"]').click()
    expect(selects.nth(0)).to_have_value("diamond")
    expect(selects.nth(1)).to_have_value("circle")

    # Deselect and reselect: the selects are re-created — the stored
    # values must be shown again (the original repro)
    page.keyboard.press("Escape")
    page.locator(f'.block-preview[data-block-id="{line_id}"]').click()
    expect(selects.nth(0)).to_have_value("diamond")
    expect(selects.nth(1)).to_have_value("circle")


# ── Multi-selection (marquee + group operations) ──────────
#
# Two boxes side by side, used by the multi-selection tests:
# A at (2,2) 10×4, B at (14,2) 10×4 (a 2-cell gap between them).
TWO_BOXES = [
    {"block_type": "box", "x": 2, "y": 2, "width": 10, "height": 4},
    {"block_type": "box", "x": 14, "y": 2, "width": 10, "height": 4},
]


def _wait_editor_ready(page: Page, num_blocks: int) -> None:
    """Wait until the Alpine editor app has finished its initial load.

    The block previews are server-rendered (visible right after the reload),
    but the app binds its global mouse listeners and measures the character
    size only after init()'s async load — canvas interactions started before
    that are silently dropped (a drag that never commits).
    """
    page.wait_for_function(
        """(n) => {
            const els = document.querySelectorAll('[x-data]');
            for (const el of els) {
                const app = el._x_dataStack ? el._x_dataStack[0] : null;
                if (app && Array.isArray(app.blocks)) {
                    return !app.loading && app.blocks.length === n &&
                        app.charWidth > 0;
                }
            }
            return false;
        }""",
        arg=num_blocks,
        timeout=10000,
    )


def _create_project_with_blocks(page: Page, specs: list[dict]) -> tuple[str, list[str]]:
    """Create a project and layout via the UI, add blocks via the API.

    specs: list of {block_type, x, y, width, height, content?, border_style?,
    meta?}.
    Returns (layout_id, [block_ids]).
    """
    page.goto(BASE_URL)
    page.get_by_role("button", name="+ New Project").click()
    page.get_by_placeholder("Project name...").fill("E2E: Multi-Select Test")
    page.get_by_role("button", name="Create").click()
    expect(page).to_have_title("E2E: Multi-Select Test — boxframe")

    page.get_by_role("button", name="+ New Layout").click()
    page.get_by_placeholder("Layout name...").fill("Multi-Select Layout")
    page.get_by_role("button", name="Create").click()
    expect(page).to_have_url(re.compile(f"{BASE_URL}/layout/[0-9a-f-]+"))
    layout_id = re.search(r"/layout/([0-9a-f-]+)", page.url).group(1)

    block_ids = []
    for spec in specs:
        payload = {
            "block_type": spec["block_type"],
            "x": spec["x"], "y": spec["y"],
            "width": spec["width"], "height": spec["height"],
        }
        if "content" in spec:
            payload["content"] = spec["content"]
        if "border_style" in spec:
            payload["border_style"] = spec["border_style"]
        if "meta" in spec:
            payload["meta"] = spec["meta"]
        if "order" in spec:
            payload["order"] = spec["order"]
        # parent_index references an earlier block in the same list — used
        # to seed nested (container → child) layouts.
        if "parent_index" in spec:
            payload["parent_id"] = block_ids[spec["parent_index"]]
        r = requests.post(
            f"{BASE_URL}/api/layouts/{layout_id}/blocks",
            json=payload, timeout=5,
        )
        assert r.status_code == 200
        block_ids.append(r.json()["id"])

    # Reload so the editor renders the new blocks, and wait until the app
    # has loaded them (canvas drags before that are silently dropped).
    page.reload()
    _wait_editor_ready(page, len(block_ids))
    for bid in block_ids:
        expect(page.locator(f'.block-preview[data-block-id="{bid}"]')).to_be_visible()
    return layout_id, block_ids


def _canvas_metrics(page: Page, block_id: str, block_w: int, block_h: int) -> dict:
    """Measure the canvas geometry: the container origin and the char cell size.

    Polls until the canvas container and the given block are both laid out
    (the editor re-renders once after measuring the real character size),
    capturing everything atomically in one evaluate so the values come from
    the same DOM generation.

    Returns {container: {x, y}, cw, ch}.
    """
    metrics = None
    for _ in range(20):
        metrics = page.evaluate(
            """(args) => {
                const [blockId, bw, bh] = args;
                const c = document.querySelector('.canvas-container');
                const b = document.querySelector('.block-preview[data-block-id="' + blockId + '"]');
                if (!c || !b) return null;
                const cr = c.getBoundingClientRect();
                const br = b.getBoundingClientRect();
                if (br.width === 0 || br.height === 0) return null;
                // The editor re-renders once after measuring the real
                // character size — wait until the overlay matches the app's
                // measured size, otherwise the metrics come from the first
                // (default-size) render and canvas drags miss their targets.
                let app = null;
                for (const el of document.querySelectorAll('[x-data]')) {
                    const a = el._x_dataStack ? el._x_dataStack[0] : null;
                    if (a && Array.isArray(a.blocks) && a.charWidth > 0) app = a;
                }
                if (app && Math.abs(br.width - app.charWidth * bw) > 0.5) return null;
                return {
                    container: {x: cr.x, y: cr.y},
                    cw: br.width / bw,
                    ch: br.height / bh,
                };
            }""",
            [block_id, block_w, block_h],
        )
        if metrics:
            break
        page.wait_for_timeout(100)
    assert metrics is not None
    return metrics


def _grid_point(metrics: dict, gx: float, gy: float) -> tuple[float, float]:
    """Grid cell (gx, gy) → client (x, y) pixel coordinates.

    The grid origin sits 16px inside the canvas container (the
    .render-wrapper padding).
    """
    return (
        metrics["container"]["x"] + 16 + gx * metrics["cw"],
        metrics["container"]["y"] + 16 + gy * metrics["ch"],
    )


def _marquee_select(page: Page, metrics: dict, x1: float, y1: float,
                    x2: float, y2: float) -> None:
    """Rubber-band select on the canvas from grid (x1,y1) to (x2,y2).

    The start point must be on empty canvas (no block under it) or the
    editor starts a block drag instead of a marquee.
    """
    sx, sy = _grid_point(metrics, x1, y1)
    ex, ey = _grid_point(metrics, x2, y2)
    page.mouse.move(sx, sy)
    page.mouse.down()
    page.mouse.move(ex, ey, steps=10)
    page.mouse.up()


def test_marquee_selects_multiple_blocks(page: Page):
    """Dragging a rubber-band on the empty canvas selects every block fully
    inside it; the panel shows the count and the list/canvas highlight."""
    layout_id, (a_id, b_id) = _create_project_with_blocks(page, TWO_BOXES)

    metrics = _canvas_metrics(page, a_id, 10, 4)
    _marquee_select(page, metrics, 1, 1, 26, 8)

    panel = page.locator(".block-props")
    expect(panel).to_be_visible()
    expect(panel.locator(".block-props__type")).to_have_text("2 selected")
    expect(page.locator(".block-item--selected")).to_have_count(2)
    expect(page.locator(".block-preview--selected")).to_have_count(2)
    # The selection frame is the group's bounding box (spans both blocks)
    expect(page.locator(".block-selection")).to_be_visible()


def test_marquee_partial_overlap_not_selected(page: Page):
    """A block that the rubber-band only partially covers is NOT selected —
    the block must be fully inside the marquee."""
    layout_id, (a_id, b_id) = _create_project_with_blocks(page, TWO_BOXES)

    metrics = _canvas_metrics(page, a_id, 10, 4)
    # Marquee (1,1)→(5,5) overlaps A (2..12 × 2..6) but does not contain it
    _marquee_select(page, metrics, 1, 1, 5, 5)

    expect(page.locator(".block-item--selected")).to_have_count(0)
    expect(page.locator(".block-preview--selected")).to_have_count(0)


def test_shift_click_toggles_selection(page: Page):
    """Shift/Ctrl+click on a block toggles it in the selection without
    starting a drag.

    The rightmost block (B) is selected first so the floating properties
    panel opens to its right and does not cover the other block.
    """
    layout_id, (a_id, b_id) = _create_project_with_blocks(page, TWO_BOXES)

    # Click B → selects it alone
    page.locator(f'.block-preview[data-block-id="{b_id}"]').click()
    expect(page.locator(".block-item--selected")).to_have_count(1)
    expect(page.locator(".block-props__type")).to_have_text("box")

    # Shift+click A → adds it to the selection
    page.locator(f'.block-preview[data-block-id="{a_id}"]').click(modifiers=["Shift"])
    expect(page.locator(".block-item--selected")).to_have_count(2)
    expect(page.locator(".block-props__type")).to_have_text("2 selected")

    # Shift+click B again → removes it from the selection
    page.locator(f'.block-preview[data-block-id="{b_id}"]').click(modifiers=["Shift"])
    expect(page.locator(".block-item--selected")).to_have_count(1)
    expect(page.locator(".block-props__type")).to_have_text("box")


def test_group_move_drag_moves_all_selected(page: Page):
    """Dragging one block of a multi-selection moves the whole selection by
    the same delta (one batch update)."""
    layout_id, (a_id, b_id) = _create_project_with_blocks(page, TWO_BOXES)

    metrics = _canvas_metrics(page, a_id, 10, 4)
    _marquee_select(page, metrics, 1, 1, 26, 8)
    expect(page.locator(".block-item--selected")).to_have_count(2)

    # Drag block A by +5 cells right, +2 cells down
    a_box = page.locator(f'.block-preview[data-block-id="{a_id}"]').bounding_box()
    start_x = a_box["x"] + a_box["width"] / 2
    start_y = a_box["y"] + a_box["height"] / 2
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(start_x + 5 * metrics["cw"], start_y + 2 * metrics["ch"], steps=10)
    page.mouse.up()

    # Poll: the browser's batch request may still be in flight
    blocks = {}
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = {b["id"]: b for b in r.json()["blocks"]}
        a = blocks.get(a_id)
        if a and (a["x"], a["y"]) != (2, 2):
            break
        page.wait_for_timeout(100)
    a, b = blocks[a_id], blocks[b_id]
    # Both blocks moved by the same delta (rigid group move)
    assert a["x"] - 2 == b["x"] - 14
    assert a["y"] - 2 == b["y"] - 2
    assert a["x"] > 2 and a["y"] > 2  # a real move in the intended direction
    assert b["x"] - a["x"] == 12  # the 12-cell gap is preserved


def test_press_inside_selection_bbox_drags_group(page: Page):
    """Pressing inside the selection's bounding box — even on empty canvas
    between the blocks — drags the whole selection, not the block under the
    cursor (there is none in the gap)."""
    layout_id, (a_id, b_id) = _create_project_with_blocks(page, TWO_BOXES)

    metrics = _canvas_metrics(page, a_id, 10, 4)
    _marquee_select(page, metrics, 1, 1, 26, 8)
    expect(page.locator(".block-item--selected")).to_have_count(2)

    # Press in the gap between A (ends at x=12) and B (starts at x=14):
    # grid (13,4) is inside the selection bbox but on empty canvas.
    sx, sy = _grid_point(metrics, 13, 4)
    page.mouse.move(sx, sy)
    page.mouse.down()
    page.mouse.move(sx + 5 * metrics["cw"], sy + 2 * metrics["ch"], steps=10)
    page.mouse.up()

    # Poll: the browser's batch request may still be in flight
    blocks = {}
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = {b["id"]: b for b in r.json()["blocks"]}
        a = blocks.get(a_id)
        if a and (a["x"], a["y"]) != (2, 2):
            break
        page.wait_for_timeout(100)
    a, b = blocks[a_id], blocks[b_id]
    # Both blocks moved by the same delta (rigid group move)
    assert a["x"] - 2 == b["x"] - 14
    assert a["y"] - 2 == b["y"] - 2
    assert a["x"] > 2 and a["y"] > 2  # a real move in the intended direction
    assert b["x"] - a["x"] == 12  # the 12-cell gap is preserved


def test_click_inside_selection_bbox_keeps_group(page: Page):
    """A plain click inside the selection's bounding box (no drag) keeps the
    whole selection — it does not collapse to a single block."""
    layout_id, (a_id, b_id) = _create_project_with_blocks(page, TWO_BOXES)

    metrics = _canvas_metrics(page, a_id, 10, 4)
    _marquee_select(page, metrics, 1, 1, 26, 8)
    expect(page.locator(".block-item--selected")).to_have_count(2)

    # Click in the gap between the blocks (inside the bbox, empty canvas)
    sx, sy = _grid_point(metrics, 13, 4)
    page.mouse.click(sx, sy)

    # The selection is unchanged (both blocks still selected)
    expect(page.locator(".block-item--selected")).to_have_count(2)
    expect(page.locator(".block-props__type")).to_have_text("2 selected")


def test_delete_hotkey_deletes_group(page: Page):
    """The Delete key removes the whole multi-selection (one batch delete)."""
    layout_id, (a_id, b_id) = _create_project_with_blocks(page, TWO_BOXES)

    metrics = _canvas_metrics(page, a_id, 10, 4)
    _marquee_select(page, metrics, 1, 1, 26, 8)
    expect(page.locator(".block-item--selected")).to_have_count(2)

    page.on("dialog", lambda dialog: dialog.accept())
    page.keyboard.press("Delete")

    # Poll: the browser's batch request may still be in flight
    blocks = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = r.json()["blocks"]
        if blocks == []:
            break
        page.wait_for_timeout(100)
    assert blocks == []
    expect(page.locator(".block-preview")).to_have_count(0)
    expect(page.locator(".block-item")).to_have_count(0)


def test_panel_style_applies_to_all_selected(page: Page):
    """Changing the Line Style with a multi-selection applies it to every
    selected block (one batch update)."""
    layout_id, (a_id, b_id) = _create_project_with_blocks(page, TWO_BOXES)

    metrics = _canvas_metrics(page, a_id, 10, 4)
    _marquee_select(page, metrics, 1, 1, 26, 8)
    expect(page.locator(".block-props__type")).to_have_text("2 selected")

    panel = page.locator(".block-props")
    panel.locator(
        '.props-section[data-section="Style"] .style-btn[title=\'dotted\']'
    ).click()

    # Poll: the browser's batch request may still be in flight
    blocks = {}
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = {b["id"]: b for b in r.json()["blocks"]}
        a, b = blocks.get(a_id), blocks.get(b_id)
        if a and b and a["border_style"] == "dotted" and b["border_style"] == "dotted":
            break
        page.wait_for_timeout(100)
    assert blocks[a_id]["border_style"] == "dotted"
    assert blocks[b_id]["border_style"] == "dotted"
    # The active style button reflects the shared style
    style = panel.locator('.props-section[data-section="Style"]')
    expect(style.locator(".style-btn--active")).to_have_count(1)
    expect(style.locator(".style-btn--active")).to_have_attribute("title", "dotted")


def test_group_duplicate_copies_all_selected(page: Page):
    """The Duplicate action copies every selected block with a one-cell
    offset; the copies become the new selection."""
    layout_id, (a_id, b_id) = _create_project_with_blocks(page, TWO_BOXES)

    metrics = _canvas_metrics(page, a_id, 10, 4)
    _marquee_select(page, metrics, 1, 1, 26, 8)
    expect(page.locator(".block-item--selected")).to_have_count(2)

    page.locator(".block-props .action-btn", has_text="Duplicate").click()

    # Poll: the browser's batch request may still be in flight
    blocks = []
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = r.json()["blocks"]
        if len(blocks) == 4:
            break
        page.wait_for_timeout(100)
    assert len(blocks) == 4
    orig_a = next(b for b in blocks if b["id"] == a_id)
    orig_b = next(b for b in blocks if b["id"] == b_id)
    copies = [b for b in blocks if b["id"] not in (a_id, b_id)]
    assert len(copies) == 2
    # Each copy is offset by one cell from its original, same size
    for orig in (orig_a, orig_b):
        copy = next(
            c for c in copies
            if (c["x"], c["y"]) == (orig["x"] + 1, orig["y"] + 1)
        )
        assert (copy["width"], copy["height"]) == (orig["width"], orig["height"])
    # The copies become the selected elements
    expect(page.locator(".block-item--selected")).to_have_count(2)


# ── Group drag ↔ container (re-parenting) ─────────────────
#
# Container C at (2,2) 24×12 and two blocks to its right:
# A at (30,4) 6×3, B at (30,9) 6×3.
GROUP_REPARENT = [
    {"block_type": "box", "x": 2, "y": 2, "width": 24, "height": 12},
    {"block_type": "box", "x": 30, "y": 4, "width": 6, "height": 3},
    {"block_type": "box", "x": 30, "y": 9, "width": 6, "height": 3},
]


def test_group_drag_into_box_reparents(page: Page):
    """Dragging a multi-selection into a box makes every block a child of
    the box (relative coordinates, one batch update)."""
    layout_id, (c_id, a_id, b_id) = _create_project_with_blocks(
        page, GROUP_REPARENT
    )

    metrics = _canvas_metrics(page, a_id, 6, 3)
    # Marquee over A and B only (C is to the left, outside the band)
    _marquee_select(page, metrics, 29, 3, 37, 13)
    expect(page.locator(".block-item--selected")).to_have_count(2)

    # Drag A 15 cells left — the group lands inside C
    a_box = page.locator(f'.block-preview[data-block-id="{a_id}"]').bounding_box()
    start_x = a_box["x"] + a_box["width"] / 2
    start_y = a_box["y"] + a_box["height"] / 2
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(start_x - 15 * metrics["cw"], start_y, steps=10)
    page.mouse.up()

    # Poll: the browser's batch request may still be in flight
    blocks = {}
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = {b["id"]: b for b in r.json()["blocks"]}
        if blocks.get(a_id, {}).get("parent_id") == c_id:
            break
        page.wait_for_timeout(100)
    a, b = blocks[a_id], blocks[b_id]
    # Both blocks became children of the box
    assert a["parent_id"] == c_id
    assert b["parent_id"] == c_id
    # Relative to C's interior (C at (2,2) + 1-cell padding): A ≈ (12,1), B ≈ (12,6)
    assert abs(a["x"] - 12) <= 1 and abs(a["y"] - 1) <= 1
    assert abs(b["x"] - 12) <= 1 and abs(b["y"] - 6) <= 1
    # The rigid offset between the blocks is preserved
    assert b["x"] - a["x"] == 0
    assert b["y"] - a["y"] == 5


def test_group_drag_out_of_box_unparents(page: Page):
    """Dragging a multi-selection out of its container back onto the canvas
    un-parents every block (absolute coordinates, one batch update)."""
    layout_id, (c_id, a_id, b_id) = _create_project_with_blocks(page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 24, "height": 12},
        {"block_type": "box", "x": 4, "y": 2, "width": 6, "height": 3, "parent_index": 0},
        {"block_type": "box", "x": 4, "y": 7, "width": 6, "height": 3, "parent_index": 0},
    ])

    # A and B are inside C — a marquee cannot start on them (the cursor
    # would hit C), so select with click + shift+click
    page.locator(f'.block-preview[data-block-id="{a_id}"]').click()
    expect(page.locator(".block-item--selected")).to_have_count(1)
    page.locator(f'.block-preview[data-block-id="{b_id}"]').click(modifiers=["Shift"])
    expect(page.locator(".block-item--selected")).to_have_count(2)

    metrics = _canvas_metrics(page, a_id, 6, 3)
    # Drag A 20 cells right — the group lands outside C
    a_box = page.locator(f'.block-preview[data-block-id="{a_id}"]').bounding_box()
    start_x = a_box["x"] + a_box["width"] / 2
    start_y = a_box["y"] + a_box["height"] / 2
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(start_x + 20 * metrics["cw"], start_y, steps=10)
    page.mouse.up()

    # Poll: the browser's batch request may still be in flight
    blocks = {}
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = {b["id"]: b for b in r.json()["blocks"]}
        a = blocks.get(a_id, {})
        if a.get("parent_id") is None and a.get("x", 0) > 20:
            break
        page.wait_for_timeout(100)
    a, b = blocks[a_id], blocks[b_id]
    # Both blocks are back on the canvas (absolute coordinates)
    assert a["parent_id"] is None
    assert b["parent_id"] is None
    assert abs(a["x"] - 27) <= 1 and abs(a["y"] - 5) <= 1
    assert abs(b["x"] - 27) <= 1 and abs(b["y"] - 10) <= 1
    assert b["x"] - a["x"] == 0
    assert b["y"] - a["y"] == 5


def test_group_move_with_nested_block_keeps_delta(page: Page):
    """Dragging a multi-selection that includes a block nested in a box
    moves the whole group by the mouse delta (regression: the delta was
    computed against the nested block's RELATIVE coordinates, so the group
    overshot by the container's offset)."""
    layout_id, (c_id, a_id, d_id) = _create_project_with_blocks(page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 24, "height": 12},
        {"block_type": "box", "x": 4, "y": 2, "width": 6, "height": 3, "parent_index": 0},
        {"block_type": "box", "x": 30, "y": 5, "width": 6, "height": 3},
    ])

    # Click D (the rightmost block) first so the floating properties panel
    # opens to its right and does not cover A
    page.locator(f'.block-preview[data-block-id="{d_id}"]').click()
    expect(page.locator(".block-item--selected")).to_have_count(1)
    page.locator(f'.block-preview[data-block-id="{a_id}"]').click(modifiers=["Shift"])
    expect(page.locator(".block-item--selected")).to_have_count(2)

    metrics = _canvas_metrics(page, a_id, 6, 3)
    # Drag A 10 cells right — A stays inside C, D stays on the canvas
    a_box = page.locator(f'.block-preview[data-block-id="{a_id}"]').bounding_box()
    start_x = a_box["x"] + a_box["width"] / 2
    start_y = a_box["y"] + a_box["height"] / 2
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(start_x + 10 * metrics["cw"], start_y, steps=10)
    page.mouse.up()

    # Poll: the browser's batch request may still be in flight
    blocks = {}
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = {b["id"]: b for b in r.json()["blocks"]}
        if blocks.get(d_id, {}).get("x", 0) > 35:
            break
        page.wait_for_timeout(100)
    a, d = blocks[a_id], blocks[d_id]
    # A moved by the mouse delta (10 cells) and stayed a child of C
    assert a["parent_id"] == c_id
    assert abs(a["x"] - 14) <= 1 and abs(a["y"] - 2) <= 1
    # D moved by the same delta on the canvas
    assert d["parent_id"] is None
    assert abs(d["x"] - 40) <= 1 and abs(d["y"] - 5) <= 1


# ── Static editor (no backend, in-memory store) ───────────


def test_static_editor_loads_and_renders(page: Page):
    """The static editor page loads and renders an empty canvas client-side."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    expect(page).to_have_title("boxframe — static editor")

    # Palette is populated from the built-in constants (no API call)
    expect(page.locator(".palette-btn")).to_have_count(14)

    # The canvas is rendered by the local JS renderer: an empty 80x24 grid
    expect(page.locator(".render-wrapper")).to_be_visible()
    expect(page.locator(".canvas-container .ascii-art")).to_be_visible()
    # Static editor: dimensions are considered unset — no bounds line
    expect(page.locator(".layout-bounds")).to_have_count(0)


def test_static_editor_adds_block_in_memory(page: Page):
    """Clicking a palette button adds a block via the in-memory store."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    expect(page.locator(".palette-btn")).to_have_count(14)

    page.locator(".palette-btn", has_text="box").click()

    # The block appears on the canvas (JS-rendered overlay) and in the list
    expect(page.locator(".block-preview")).to_have_count(1)
    expect(page.locator(".block-item")).to_have_count(1)
    expect(page.locator(".block-item__info strong")).to_have_text("box")

    # The ASCII preview contains the box border drawn by the JS renderer
    expect(page.locator(".canvas-container .ascii-art")).to_contain_text("┌")


def test_static_editor_block_not_shifted_when_not_at_top(page: Page):
    """Regression: the HTML parser strips the first newline right after a
    <pre> start tag, so when the art's first row is empty (topmost block
    not at y=0) the art lost its first row and shifted up one row relative
    to the block overlays. The canvas text must keep all leading rows."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    page.locator(".palette-btn", has_text="box").click()
    expect(page.locator(".block-preview")).to_have_count(1)

    # Move the block (added at (1,1)) to y=5 so rows 0-4 of the art are
    # empty. Geometry lives in the all-properties modal (task 0054)
    page.locator(".block-preview").click()
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()
    panel.locator(".action-btn.props-modal-btn").click()
    modal = page.locator(".props-modal")
    expect(modal).to_be_visible()
    y_input = modal.locator(".props-section__body input[type=number]").nth(1)
    expect(y_input).to_be_visible()
    y_input.fill("5")
    y_input.dispatch_event("change")
    page.wait_for_timeout(300)

    # The number of leading empty rows in the canvas text equals the block's y
    leading_empty = page.evaluate(
        "() => {"
        " const t = document.querySelector('.canvas-container .ascii-art').textContent;"
        " const rows = t.split('\\n');"
        " let i = 0;"
        " while (i < rows.length && rows[i].trim() === '') i++;"
        " return i;"
        "}"
    )
    assert leading_empty == 5


def test_static_editor_panel_matches_web_layout(page: Page):
    """The static editor's panel keeps the web layout: an actions row
    (with the Properties button) and the same schema-generated primary
    sections (core/properties.js builds the markup for both editors);
    the all-properties modal works in the static editor too."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    page.locator(".palette-btn", has_text="box").click()
    expect(page.locator(".block-preview")).to_have_count(1)

    page.locator(".block-preview").click()
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()

    # Duplicate / Copy / Delete / Edit text / Properties (the Edit text
    # button was added by the touch-input work, issue #4 — both markups
    # carry it, so the static editor keeps the web panel layout)
    expect(panel.locator(".block-props__actions .action-btn")).to_have_count(5)

    # Primary sections only (task 0054): Style, Fill, Text
    expect(panel.locator(".props-section")).to_have_count(3)
    expect(
        panel.locator('.props-section[data-section="Style"] .style-btn')
    ).to_have_count(5)

    # Text: the SVG icons load in the static editor too (served over
    # HTTP here) — the editor flips `align-icons-ok` on the root
    expect(page.locator(".editor-root")).to_have_class(
        re.compile("align-icons-ok"))

    # The modal: all sections, Geometry in a three-column grid
    panel.locator(".action-btn.props-modal-btn").click()
    modal = page.locator(".props-modal")
    expect(modal).to_be_visible()
    expect(modal.locator(".props-section")).to_have_count(5)

    inputs = modal.locator(".props-section__body input[type=number]")
    expect(inputs).to_have_count(5)
    expect(inputs.first).to_be_visible()

    boxes = [inputs.nth(i).bounding_box() for i in range(5)]
    assert all(b is not None for b in boxes)
    assert abs(boxes[0]["y"] - boxes[1]["y"]) <= 2
    assert abs(boxes[1]["y"] - boxes[2]["y"]) <= 2
    assert abs(boxes[3]["y"] - boxes[4]["y"]) <= 2
    assert boxes[3]["y"] > boxes[0]["y"]
    assert boxes[1]["x"] > boxes[0]["x"]
    assert boxes[2]["x"] > boxes[1]["x"]
    assert boxes[4]["x"] > boxes[3]["x"]


def test_static_editor_delete_block_in_memory(page: Page):
    """Deleting a block in the static editor removes it from the canvas."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    page.locator(".palette-btn", has_text="box").click()
    expect(page.locator(".block-preview")).to_have_count(1)

    page.on("dialog", lambda dialog: dialog.accept())
    page.locator(".delete-block").click()

    expect(page.locator(".block-preview")).to_have_count(0)
    expect(page.locator(".block-item")).to_have_count(0)


def test_static_editor_inline_edit_saves(page: Page):
    """Double-clicking a block in the static editor opens inline editing;
    Enter saves the content to the local store and it survives a reload
    (localStorage)."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    page.locator(".palette-btn", has_text="box").click()
    expect(page.locator(".block-preview")).to_have_count(1)

    page.locator(".block-preview").dblclick()
    textarea = page.locator(".block-edit-overlay textarea")
    expect(textarea).to_be_visible()
    expect(textarea).to_have_value("[box]")

    textarea.fill("Static edit")
    textarea.press("Enter")
    expect(page.locator(".block-edit-overlay")).not_to_be_visible()

    # The JS renderer shows the new content on the canvas
    expect(page.locator(".canvas-container .ascii-art")).to_contain_text("Static edit")

    # The change is persisted in localStorage
    page.reload()
    expect(page.locator(".canvas-container .ascii-art")).to_contain_text("Static edit")


def test_static_editor_persists_layout_in_localstorage(page: Page):
    """Blocks added in the static editor survive a page reload (localStorage)."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    page.locator(".palette-btn", has_text="box").click()
    expect(page.locator(".block-preview")).to_have_count(1)

    page.reload()
    expect(page.locator(".block-preview")).to_have_count(1)
    expect(page.locator(".block-item__info strong")).to_have_text("box")


def test_static_editor_clear_layout_with_confirmation(page: Page):
    """The Clear button asks for confirmation and removes all blocks."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    page.locator(".palette-btn", has_text="box").click()
    page.locator(".palette-btn", has_text="header").click()
    expect(page.locator(".block-preview")).to_have_count(2)

    # Dismissing the dialog keeps the layout intact
    page.once("dialog", lambda dialog: dialog.dismiss())
    page.locator(".clear-layout-btn").click()
    expect(page.locator(".block-preview")).to_have_count(2)

    # Accepting the dialog clears the layout
    page.once("dialog", lambda dialog: dialog.accept())
    page.locator(".clear-layout-btn").click()
    expect(page.locator(".block-preview")).to_have_count(0)
    expect(page.locator(".block-item")).to_have_count(0)

    # The cleared state survives a reload
    page.reload()
    expect(page.locator(".block-preview")).to_have_count(0)


def test_static_editor_undo_redo(page: Page):
    """Undo/Redo in the static editor: a palette-added block is removed by
    undo and restored by redo; a new action clears the redo stack."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    undo_btn = page.locator(".undo-btn")
    redo_btn = page.locator(".redo-btn")

    expect(undo_btn).to_be_disabled()
    expect(redo_btn).to_be_disabled()

    page.locator(".palette-btn", has_text="box").click()
    expect(page.locator(".block-preview")).to_have_count(1)
    expect(undo_btn).to_be_enabled()

    # Undo removes the block
    undo_btn.click()
    expect(page.locator(".block-preview")).to_have_count(0)
    expect(undo_btn).to_be_disabled()
    expect(redo_btn).to_be_enabled()

    # Redo restores it
    redo_btn.click()
    expect(page.locator(".block-preview")).to_have_count(1)
    expect(redo_btn).to_be_disabled()

    # A new action after redo clears the redo stack
    page.locator(".palette-btn", has_text="header").click()
    expect(page.locator(".block-preview")).to_have_count(2)
    expect(redo_btn).to_be_disabled()


def test_static_editor_undo_redo_hotkey_series(page: Page):
    """The static editor's hotkeys drive the same history as its buttons.

    Ctrl+Z / Ctrl+Shift+Z walk the snapshot stacks one step at a time and
    the Undo/Redo buttons track the stacks (the static store is the same
    withHistory wrapper as in web mode)."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    undo_btn = page.locator(".undo-btn")
    redo_btn = page.locator(".redo-btn")
    canvas = page.locator(".block-preview")

    expect(undo_btn).to_be_disabled()
    expect(redo_btn).to_be_disabled()

    # Three additions → three history entries
    for _ in range(3):
        page.locator(".palette-btn", has_text="box").click()
    expect(canvas).to_have_count(3)
    expect(undo_btn).to_be_enabled()
    expect(redo_btn).to_be_disabled()

    # Undo the whole series with the hotkey
    page.keyboard.press("Control+z")
    expect(canvas).to_have_count(2)
    page.keyboard.press("Control+z")
    expect(canvas).to_have_count(1)
    expect(redo_btn).to_be_enabled()

    # The button and the hotkey share the stack
    undo_btn.click()
    expect(canvas).to_have_count(0)
    expect(undo_btn).to_be_disabled()
    expect(redo_btn).to_be_enabled()

    # Redo everything back with the hotkeys
    page.keyboard.press("Control+y")
    expect(canvas).to_have_count(1)
    page.keyboard.press("Control+Shift+z")
    expect(canvas).to_have_count(2)
    page.keyboard.press("Control+Shift+z")
    expect(canvas).to_have_count(3)
    expect(redo_btn).to_be_disabled()
    expect(undo_btn).to_be_enabled()


def test_static_editor_undo_buttons_sync_after_reload(page: Page):
    """The Undo/Redo buttons reflect the restored stacks after a reload.

    The history buffer survives a reload (localStorage); the buttons must
    be re-synchronised with it — Undo enabled, Redo disabled — so the
    toolbar never offers an action the history cannot perform."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    undo_btn = page.locator(".undo-btn")
    redo_btn = page.locator(".redo-btn")

    page.locator(".palette-btn", has_text="box").click()
    expect(page.locator(".block-preview")).to_have_count(1)
    expect(undo_btn).to_be_enabled()
    expect(redo_btn).to_be_disabled()

    page.reload()
    expect(page.locator(".block-preview")).to_have_count(1)
    # The stacks were restored from storage and the buttons track them
    expect(undo_btn).to_be_enabled()
    expect(redo_btn).to_be_disabled()

    # The restored history is usable through the hotkey
    page.keyboard.press("Control+z")
    expect(page.locator(".block-preview")).to_have_count(0)
    expect(undo_btn).to_be_disabled()
    expect(redo_btn).to_be_enabled()


def test_static_editor_undo_in_text_field_is_native(page: Page):
    """Ctrl+Z inside the static editor's inline textarea is native text
    undo — the layout is not rolled back."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    page.locator(".palette-btn", has_text="box").click()
    expect(page.locator(".block-preview")).to_have_count(1)

    # The block addition is one history entry; remember the button state
    undo_btn = page.locator(".undo-btn")
    expect(undo_btn).to_be_enabled()

    page.locator(".block-preview").first.dblclick()
    textarea = page.locator(".block-edit-overlay textarea")
    expect(textarea).to_be_visible()
    textarea.click()
    page.keyboard.type(" typed words")

    page.keyboard.press("Control+z")
    # Native undo reverted text inside the field; the document did not step
    # back — the block is still on the canvas and the editor is still open
    expect(page.locator(".block-preview")).to_have_count(1)
    expect(textarea).to_be_visible()

    page.keyboard.press("Escape")
    expect(page.locator(".block-edit-overlay")).not_to_be_visible()
    expect(page.locator(".block-preview")).to_have_count(1)


# ── Import from a JSON file ───────────────────────────────


def test_static_editor_import_into_empty(page: Page):
    """Importing a JSON file into the empty static editor loads its blocks."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    expect(page.locator(".block-preview")).to_have_count(0)

    _import_file(page)

    # Both imported blocks appear on the canvas and in the list, selected
    expect(page.locator(".block-preview")).to_have_count(2)
    expect(page.locator(".block-item")).to_have_count(2)
    types = page.locator(".block-item__info strong").all_inner_texts()
    assert sorted(types) == ["box", "button"]
    expect(page.locator(".block-item--selected")).to_have_count(2)
    expect(page.locator(".block-preview--selected")).to_have_count(2)


def test_static_editor_import_add_when_not_empty(page: Page):
    """A non-empty editor asks on import; OK adds the file's blocks on top."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    page.locator(".palette-btn", has_text="box").click()
    expect(page.locator(".block-preview")).to_have_count(1)

    page.once("dialog", lambda d: d.accept())  # OK = add
    _import_file(page)

    # 1 existing + 2 imported = 3 blocks
    expect(page.locator(".block-preview")).to_have_count(3)
    expect(page.locator(".block-item")).to_have_count(3)
    # The imported blocks (box @(0,0), button @(2,1)) are selected, the
    # pre-existing box @(1,1) is not
    expect(page.locator(".block-item--selected")).to_have_count(2)
    sel_types = page.locator(".block-item--selected .block-item__info strong").all_inner_texts()
    sel_coords = page.locator(".block-item--selected").evaluate_all(
        "els => els.map(el => el.dataset.coords)")
    assert any(t == "button" and c == "2,1" for t, c in zip(sel_types, sel_coords))
    assert any(t == "box" and c == "0,0" for t, c in zip(sel_types, sel_coords))
    all_coords = page.locator(".block-item").evaluate_all(
        "els => els.map(el => el.dataset.coords)")
    assert "1,1" in all_coords  # pre-existing block exists but not selected


def test_static_editor_import_replace_when_not_empty(page: Page):
    """A non-empty editor asks on import; Cancel replaces all content."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    page.locator(".palette-btn", has_text="box").click()
    expect(page.locator(".block-preview")).to_have_count(1)

    page.once("dialog", lambda d: d.dismiss())  # Cancel = replace
    _import_file(page)

    # Only the 2 imported blocks remain — and they are selected
    expect(page.locator(".block-preview")).to_have_count(2)
    expect(page.locator(".block-item")).to_have_count(2)
    expect(page.locator(".block-item--selected")).to_have_count(2)
    expect(page.locator(".block-preview--selected")).to_have_count(2)


def test_static_editor_import_invalid_json(page: Page):
    """A file that is not valid JSON is rejected with an alert (no blocks)."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    expect(page.locator(".block-preview")).to_have_count(0)

    page.once("dialog", lambda d: d.accept())  # the "not valid JSON" alert
    page.set_input_files(
        ".import-file-input",
        {"name": "bad.json", "mimeType": "application/json",
         "buffer": b"{not valid json"},
    )
    expect(page.locator(".block-preview")).to_have_count(0)


def test_web_editor_import_replaces_blocks(page: Page):
    """Importing into a non-empty web editor replaces the blocks (Cancel)."""
    layout_id, _ = _create_project_with_block(page)

    page.once("dialog", lambda d: d.dismiss())  # Cancel = replace
    _import_file(page)

    blocks = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = r.json()["blocks"]
        if len(blocks) == 2:
            break
        page.wait_for_timeout(100)
    assert blocks is not None and len(blocks) == 2
    assert sorted(b["block_type"] for b in blocks) == ["box", "button"]


def test_web_editor_import_adds_blocks(page: Page):
    """Accepting the import prompt adds the file's blocks on top (OK)."""
    layout_id, existing_id = _create_project_with_block(page)

    page.once("dialog", lambda d: d.accept())  # OK = add
    _import_file(page)

    blocks = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = r.json()["blocks"]
        if len(blocks) == 3:
            break
        page.wait_for_timeout(100)
    assert blocks is not None and len(blocks) == 3
    # The original block survives the add
    assert any(b["id"] == existing_id for b in blocks)


def test_static_editor_file_drop_imports_into_empty(page: Page):
    """Dragging a JSON file onto the static editor imports its blocks."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    expect(page.locator(".block-preview")).to_have_count(0)

    _drop_file(page)

    # Both imported blocks appear on the canvas and in the list
    expect(page.locator(".block-preview")).to_have_count(2)
    expect(page.locator(".block-item")).to_have_count(2)
    types = page.locator(".block-item__info strong").all_inner_texts()
    assert sorted(types) == ["box", "button"]


def test_web_editor_file_drop_on_canvas_imports(page: Page):
    """A file dropped on the canvas — whose own drop handler only deals
    with palette drags — is imported; the page does not navigate away
    to the file."""
    layout_id, _ = _create_project_with_block(page)

    page.once("dialog", lambda d: d.dismiss())  # Cancel = replace
    _drop_file(page, ".canvas-container")

    blocks = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = r.json()["blocks"]
        if len(blocks) == 2:
            break
        page.wait_for_timeout(100)
    assert blocks is not None and len(blocks) == 2
    assert sorted(b["block_type"] for b in blocks) == ["box", "button"]
    # Still on the editor page — the browser did not open the file
    expect(page).to_have_url(re.compile(f"{BASE_URL}/layout/[0-9a-f-]+"))


def test_web_editor_file_drop_on_sidebar_adds_blocks(page: Page):
    """A file dropped outside the canvas (on the sidebar) is imported
    too; OK adds the blocks on top of the existing ones."""
    layout_id, existing_id = _create_project_with_block(page)

    page.once("dialog", lambda d: d.accept())  # OK = add
    _drop_file(page, ".editor-sidebar")

    blocks = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = r.json()["blocks"]
        if len(blocks) == 3:
            break
        page.wait_for_timeout(100)
    assert blocks is not None and len(blocks) == 3
    # The original block survives the add
    assert any(b["id"] == existing_id for b in blocks)


def test_file_drop_overlay_shows_while_dragging(page: Page):
    """A file drag over the window shows the drop hint; leaving the
    window hides it again."""
    page.goto(f"{BASE_URL}/static/editor/index.html")

    page.evaluate("""() => {
        const dt = new DataTransfer();
        dt.items.add(new File(['{}'], 'layout.json', {type: 'application/json'}));
        document.body.dispatchEvent(new DragEvent('dragover',
            {dataTransfer: dt, bubbles: true, cancelable: true}));
    }""")
    expect(page.locator("body")).to_have_class(re.compile("file-drop-active"))

    page.evaluate("""() => {
        document.body.dispatchEvent(new DragEvent('dragleave',
            {relatedTarget: null, bubbles: true}));
    }""")
    expect(page.locator("body")).not_to_have_class(re.compile("file-drop-active"))


# ── Container (box) nesting: drag re-parenting ────────────


def _wait_block(page: Page, layout_id: str, block_id: str, predicate) -> dict:
    """Poll the layout until the given block satisfies predicate (the
    browser's PUT may still be in flight after a drag)."""
    block = None
    for _ in range(30):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        block = next(b for b in r.json()["blocks"] if b["id"] == block_id)
        if predicate(block):
            return block
        page.wait_for_timeout(100)
    return block


def test_drag_block_into_box_reparents(page: Page):
    """Dragging a block so its center lands inside a box re-parents it: the
    block becomes the box's child with coordinates relative to the box."""
    specs = [
        {"block_type": "box", "x": 0, "y": 0, "width": 30, "height": 10},  # container
        # The API autosizes the button (task 0060): "Go" → 4×1
        {"block_type": "button", "x": 40, "y": 20, "width": 4, "height": 1,
         "content": "Go"},  # free block, outside the container
    ]
    layout_id, (box_id, free_id) = _create_project_with_blocks(page, specs)
    metrics = _canvas_metrics(page, box_id, 30, 10)

    # Grab the free block at its center (40,20) 4×1 → (42, 20.5) and drop it
    # so its top-left lands at grid (8, 4): center (10, 4.5) is inside the box.
    start = _grid_point(metrics, 42, 20.5)
    end = _grid_point(metrics, 10, 4.5)
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(*end, steps=12)
    page.mouse.up()

    block = _wait_block(
        page, layout_id, free_id,
        lambda b: b["parent_id"] == box_id,
    )
    assert block["parent_id"] == box_id
    # Relative to the box at (0,0): abs (8, 4) → rel (8 - 1, 4 - 1)
    assert (block["x"], block["y"]) == (7, 3)


def test_drag_child_out_of_box_unparents(page: Page):
    """Dragging a child out of its box onto the canvas un-parents it: the
    block returns to the root with absolute coordinates."""
    specs = [
        {"block_type": "box", "x": 0, "y": 0, "width": 30, "height": 10},  # container
        # The API autosizes the button (task 0060): "Go" → 4×1
        {"block_type": "button", "x": 2, "y": 2, "width": 4, "height": 1,
         "content": "Go", "parent_index": 0},  # child inside the box
    ]
    layout_id, (box_id, child_id) = _create_project_with_blocks(page, specs)
    metrics = _canvas_metrics(page, box_id, 30, 10)

    # The child is at relative (2, 2) → absolute (3, 3), 4×1 → center (5, 3.5).
    # Drag it so its top-left lands at grid (43, 20): center (45, 20.5) is
    # outside the box → un-parent.
    start = _grid_point(metrics, 5, 3.5)
    end = _grid_point(metrics, 45, 20.5)
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(*end, steps=12)
    page.mouse.up()

    block = _wait_block(
        page, layout_id, child_id,
        lambda b: b["parent_id"] is None and b["x"] > 30,
    )
    assert block["parent_id"] is None
    assert (block["x"], block["y"]) == (43, 20)


def test_drag_preselected_child_out_of_box_stays_visible(page: Page):
    """Dragging a PRE-SELECTED child out of its parent box: the child's
    preview is not clipped by the parent's .block-clip wrapper while it
    crosses the border (the group-move path transforms the real preview
    element, which is nested inside the wrapper), and the selection
    frame follows the block. The re-parenting still happens on commit."""
    specs = [
        {"block_type": "box", "x": 0, "y": 0, "width": 30, "height": 10},  # container
        # The API autosizes the button (task 0060): "Go" → 4×1
        {"block_type": "button", "x": 2, "y": 2, "width": 4, "height": 1,
         "content": "Go", "parent_index": 0},  # child inside the box
    ]
    layout_id, (box_id, child_id) = _create_project_with_blocks(page, specs)
    metrics = _canvas_metrics(page, box_id, 30, 10)

    # The child is at relative (2, 2) → absolute (3, 3), 4×1 → center (5, 3.5).
    # Pre-select it with a click, then drag it outside the box.
    start = _grid_point(metrics, 5, 3.5)
    page.mouse.click(*start)
    expect(page.locator(".block-selection")).to_be_visible()

    end = _grid_point(metrics, 45, 20.5)
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(*end, steps=12)

    # Mid-drag: the child's preview extends past the box's border, the box's
    # .block-clip wrapper no longer clips it, and the selection frame sits
    # on the child.
    state = page.evaluate(
        """(args) => {
            const [boxId, childId] = args;
            const box = document.querySelector('.block-preview[data-block-id="' + boxId + '"]');
            const child = document.querySelector('.block-preview[data-block-id="' + childId + '"]');
            const sel = document.querySelector('.block-selection');
            const clip = box.querySelector('.block-clip');
            const br = box.getBoundingClientRect();
            const cr = child.getBoundingClientRect();
            const sr = sel.getBoundingClientRect();
            return {
                outside: cr.x > br.x + br.width || cr.y > br.y + br.height,
                boxClips: clip ? getComputedStyle(clip).overflow === 'hidden' : false,
                frameOnChild: Math.abs(sr.x - cr.x) < 2 && Math.abs(sr.y - cr.y) < 2,
            };
        }""",
        [box_id, child_id],
    )
    assert state["outside"], "child should be past the box border mid-drag"
    assert not state["boxClips"], "box must not clip the dragged child"
    assert state["frameOnChild"], "selection frame should follow the child"

    page.mouse.up()
    block = _wait_block(
        page, layout_id, child_id,
        lambda b: b["parent_id"] is None and b["x"] > 30,
    )
    assert block["parent_id"] is None
    assert (block["x"], block["y"]) == (43, 20)


# ── Drop-target highlight (the box that will become the parent) ──


def test_drag_block_highlights_drop_target(page: Page):
    """While dragging a block over a box that will become its parent, the
    box is highlighted; the highlight is removed on mouseup."""
    specs = [
        {"block_type": "box", "x": 0, "y": 0, "width": 30, "height": 10},  # container
        # The API autosizes the button (task 0060): "Go" → 4×1
        {"block_type": "button", "x": 40, "y": 20, "width": 4, "height": 1,
         "content": "Go"},
    ]
    layout_id, (box_id, free_id) = _create_project_with_blocks(page, specs)
    metrics = _canvas_metrics(page, box_id, 30, 10)

    # Grab the free block at its center (42, 20.5) and drag it so its
    # top-left lands at grid (8, 4): center (10, 4.5) is inside the box.
    start = _grid_point(metrics, 42, 20.5)
    end = _grid_point(metrics, 10, 4.5)
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(*end, steps=12)

    # Mid-drag: the container box is highlighted as the drop target
    expect(page.locator(f'.block-preview[data-block-id="{box_id}"]')) \
        .to_have_class(re.compile(r"block-preview--drop-target"))
    expect(page.locator(".block-preview--drop-target")).to_have_count(1)

    page.mouse.up()

    # The highlight is cleared after the drop...
    expect(page.locator(".block-preview--drop-target")).to_have_count(0)
    # ...and the block became the box's child
    block = _wait_block(
        page, layout_id, free_id,
        lambda b: b["parent_id"] == box_id,
    )
    assert block["parent_id"] == box_id


def test_drag_block_no_highlight_outside_box(page: Page):
    """Dragging a block over the empty canvas (no box under its center)
    shows no drop-target highlight."""
    specs = [
        {"block_type": "box", "x": 0, "y": 0, "width": 30, "height": 10},
        # The API autosizes the button (task 0060): "Go" → 4×1
        {"block_type": "button", "x": 40, "y": 20, "width": 4, "height": 1,
         "content": "Go"},
    ]
    layout_id, (box_id, free_id) = _create_project_with_blocks(page, specs)
    metrics = _canvas_metrics(page, box_id, 30, 10)

    # Drag the free block further away from the box
    start = _grid_point(metrics, 42, 20.5)
    end = _grid_point(metrics, 55, 20.5)
    page.mouse.move(*start)
    page.mouse.down()
    page.mouse.move(*end, steps=12)

    expect(page.locator(".block-preview--drop-target")).to_have_count(0)

    page.mouse.up()
    expect(page.locator(".block-preview--drop-target")).to_have_count(0)


def test_group_drag_highlights_drop_target(page: Page):
    """While dragging a multi-selection over a box that will become the
    blocks' parent, the box is highlighted; cleared on mouseup."""
    layout_id, (c_id, a_id, b_id) = _create_project_with_blocks(
        page, GROUP_REPARENT
    )

    metrics = _canvas_metrics(page, a_id, 6, 3)
    _marquee_select(page, metrics, 29, 3, 37, 13)
    expect(page.locator(".block-item--selected")).to_have_count(2)

    # Drag A 15 cells left — the group lands inside C
    a_box = page.locator(f'.block-preview[data-block-id="{a_id}"]').bounding_box()
    start_x = a_box["x"] + a_box["width"] / 2
    start_y = a_box["y"] + a_box["height"] / 2
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(start_x - 15 * metrics["cw"], start_y, steps=10)

    # Mid-drag: C is highlighted as the drop target for the group
    expect(page.locator(f'.block-preview[data-block-id="{c_id}"]')) \
        .to_have_class(re.compile(r"block-preview--drop-target"))
    expect(page.locator(".block-preview--drop-target")).to_have_count(1)

    page.mouse.up()
    expect(page.locator(".block-preview--drop-target")).to_have_count(0)

    # Poll: the browser's batch request may still be in flight
    blocks = {}
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = {b["id"]: b for b in r.json()["blocks"]}
        if blocks.get(a_id, {}).get("parent_id") == c_id:
            break
        page.wait_for_timeout(100)
    assert blocks[a_id]["parent_id"] == c_id


def test_static_palette_drag_highlights_drop_target(page: Page):
    """Dragging a palette button over a box highlights the box that will
    become the new block's parent (synthetic HTML5 drag events)."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    page.locator(".palette-btn", has_text="box").click()
    expect(page.locator(".block-preview")).to_have_count(1)

    box_id = page.locator(".block-preview").get_attribute("data-block-id")
    metrics = _canvas_metrics(page, box_id, 20, 3)
    # The box is at (1,1) 20×3; a button (16×1) dropped at grid (5,2) has
    # its center (13, 2.5) inside the box.
    x, y = _grid_point(metrics, 5.5, 2.5)

    page.evaluate(
        """(args) => {
            const [x, y] = args;
            const dt = new DataTransfer();
            const btn =
                document.querySelector('.palette-btn[data-block-type="button"]');
            btn.dispatchEvent(new DragEvent('dragstart', {
                bubbles: true, cancelable: true, dataTransfer: dt,
            }));
            const canvas = document.querySelector('.canvas-container');
            canvas.dispatchEvent(new DragEvent('dragover', {
                bubbles: true, cancelable: true, dataTransfer: dt,
                clientX: x, clientY: y,
            }));
        }""",
        [x, y],
    )

    expect(page.locator(f'.block-preview[data-block-id="{box_id}"]')) \
        .to_have_class(re.compile(r"block-preview--drop-target"))
    expect(page.locator(".block-preview--drop-target")).to_have_count(1)

    # Leaving the canvas clears the highlight
    page.evaluate(
        """() => {
            const canvas = document.querySelector('.canvas-container');
            canvas.dispatchEvent(new DragEvent('dragleave', {bubbles: true}));
        }"""
    )
    expect(page.locator(".block-preview--drop-target")).to_have_count(0)

    # End the synthetic drag to reset the editor's drag state
    page.evaluate(
        """() => {
            const btn =
                document.querySelector('.palette-btn[data-block-type="button"]');
            btn.dispatchEvent(new DragEvent('dragend', {bubbles: true}));
        }"""
    )


# ── Copy selection to the clipboard ───────────────────────


def test_panel_copy_selection_to_clipboard(page: Page):
    """The Copy action in the properties panel copies the selected block(s)
    with their children to the clipboard as pseudo-graphic text anchored at
    (0,0) — the child is not selected but comes along with its parent."""
    specs = [
        {"block_type": "box", "x": 2, "y": 2, "width": 20, "height": 4,
         "content": "Old"},
        # The API autosizes the button (task 0060): "Go" → 4×1
        {"block_type": "button", "x": 2, "y": 1, "width": 4, "height": 1,
         "content": "Go", "border_style": "dashed", "parent_index": 0},
    ]
    layout_id, (box_id, child_id) = _create_project_with_blocks(page, specs)

    page.context.grant_permissions(["clipboard-read", "clipboard-write"])

    # Select the box: click its top border row (grid (3, 2.5)) — inside the
    # box but outside the child button (absolute (4, 3)), so the hit-test
    # picks the box, not the child.
    metrics = _canvas_metrics(page, box_id, 20, 4)
    x, y = _grid_point(metrics, 3, 2.5)
    page.mouse.click(x, y)
    expect(page.locator(".block-item--selected")).to_have_count(1)

    page.locator(".block-props .action-btn", has_text="Copy").click()
    expect(page.locator(".copy-selection-btn")).to_have_text("Copied!")

    # Poll: the clipboard write may still be in flight
    text = ""
    for _ in range(20):
        text = page.evaluate("navigator.clipboard.readText()")
        if text:
            break
        page.wait_for_timeout(100)
    assert text == (
        "┌──────────────────┐\n"
        "│Old               │\n"
        "│  [Go]            │\n"
        "└──────────────────┘"
    )


# ── Grid (variant 1 — partitions, todo-0005) ───────────────


def _top_row_junctions(page: Page) -> int:
    """The number of ┬ (top frame nodes) on the first non-empty canvas row
    — for a lone grid that is the number of vertical partitions (cols − 1)."""
    return page.evaluate(
        """() => {
            const t = document.querySelector('.canvas-container .ascii-art').textContent;
            for (const r of t.split('\\n')) {
                if (r.trim() === '') continue;
                return (r.match(/┬/g) || []).length;
            }
            return -1;
        }"""
    )


def _poll_until(predicate, page: Page, timeout: float = 5.0) -> None:
    """Poll ``predicate(page)`` until truthy (this Playwright has no expect.poll)."""
    deadline = time.monotonic() + timeout
    while not predicate(page):
        if time.monotonic() >= deadline:
            raise AssertionError("polling timed out")
        page.wait_for_timeout(100)


def test_static_editor_grid_renders_partitions(page: Page):
    """Clicking the grid palette button adds a grid whose ASCII art shows
    the outer frame and the inner partitions (variant 1, todo-0005)."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    page.locator(".palette-btn", has_text="grid").click()
    expect(page.locator(".block-preview")).to_have_count(1)
    expect(page.locator(".block-item__info strong")).to_have_text("grid")

    # The default grid (24×8, 3 cols × 2 rows) renders the frame and the
    # inner partitions — the junction nodes appear in the ASCII art
    art = page.locator(".canvas-container .ascii-art")
    for ch in ["┌", "┬", "├", "┼", "┴", "┘"]:
        expect(art).to_contain_text(ch)
    # No [grid] hint and no content (a structural element)
    expect(art).not_to_contain_text("[grid]")


def test_web_editor_grid_cols_live_rerender(page: Page):
    """Changing the grid's cols in the properties panel re-renders the
    ASCII art with the new number of columns (live, todo-0005)."""
    layout_id, (grid_id,) = _create_project_with_blocks(page, [
        {"block_type": "grid", "x": 2, "y": 2, "width": 24, "height": 8},
    ])

    # Select the grid (click its center — it has no children)
    metrics = _canvas_metrics(page, grid_id, 24, 8)
    x, y = _grid_point(metrics, 2 + 12, 2 + 4)
    page.mouse.click(x, y)
    expect(page.locator(".block-item--selected")).to_have_count(1)

    panel = page.locator(".block-props")
    expect(panel).to_be_visible()

    # Default 3 cols → 2 vertical partitions → 2 ┬ on the top border
    _poll_until(lambda p: _top_row_junctions(p) == 2, page)

    # Change cols to 5 in the Grid section of the panel
    cols_input = panel.locator(
        '.props-section[data-section="Grid"] input[type=number]').first
    cols_input.fill("5")
    cols_input.dispatch_event("change")

    # 5 cols → 4 vertical partitions → 4 ┬ on the top border
    _poll_until(lambda p: _top_row_junctions(p) == 4, page)


def test_web_editor_grid_is_a_container(page: Page):
    """Dropping a palette block onto a grid makes it the grid's child —
    the grid is a container like a box (todo-0005)."""
    layout_id, (grid_id,) = _create_project_with_blocks(page, [
        {"block_type": "grid", "x": 2, "y": 2, "width": 24, "height": 8},
    ])

    metrics = _canvas_metrics(page, grid_id, 24, 8)
    # Drop a button (8×1) at grid (5, 4) — its center (9, 4.5) is inside
    # the grid (2..26 × 2..10)
    x, y = _grid_point(metrics, 5.5, 4.5)

    page.evaluate(
        """(args) => {
            const [x, y] = args;
            const dt = new DataTransfer();
            const btn = document.querySelector('.palette-btn[data-block-type="button"]');
            btn.dispatchEvent(new DragEvent('dragstart', {
                bubbles: true, cancelable: true, dataTransfer: dt,
            }));
            const canvas = document.querySelector('.canvas-container');
            canvas.dispatchEvent(new DragEvent('dragover', {
                bubbles: true, cancelable: true, dataTransfer: dt,
                clientX: x, clientY: y,
            }));
            canvas.dispatchEvent(new DragEvent('drop', {
                bubbles: true, cancelable: true, dataTransfer: dt,
                clientX: x, clientY: y,
            }));
            btn.dispatchEvent(new DragEvent('dragend', {bubbles: true}));
        }""",
        [x, y],
    )
    page.wait_for_timeout(400)

    # The new button is a child of the grid
    r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
    blocks = {b["id"]: b for b in r.json()["blocks"]}
    children = [b for b in blocks.values() if b["parent_id"] == grid_id]
    assert len(children) == 1
    assert children[0]["block_type"] == "button"


def test_web_editor_grid_span_suppresses_partitions(page: Page):
    """A child spanning two cells — the partition between them is not
    drawn in the ASCII art, the span looks like one intact cell (0062);
    the frame node over the spanned partition degrades to a plain line
    (0063). Under 0068 the child's bottom edge sits on the row boundary,
    which does not extend the span — the crossed partition is suppressed
    only across the top row, the junction keeps the drawn arms (┬), and
    the partition is drawn again in the bottom row."""
    layout_id, (grid_id, child_id) = _create_project_with_blocks(page, [
        {"block_type": "grid", "x": 2, "y": 2, "width": 24, "height": 8},
        # box (no autosize, unlike text) spanning cells 1–2: abs (3,3)
        # 13×3 covers the vertical partition at abs col 10; its bottom
        # edge (abs y=6) sits on the row boundary, which does not extend
        # the span (0068)
        {"block_type": "box", "x": 0, "y": 0, "width": 13, "height": 3,
         "content": "", "border_style": "solid", "parent_index": 0},
    ])

    def span_state(p):
        t = p.evaluate(
            "() => document.querySelector('.canvas-container .ascii-art')"
            ".textContent"
        )
        lines = t.split("\n")
        # grid at (2,2) 24×8: vertical partitions at abs cols 10, 17; the
        # box child (abs (3,3) 13×3) covers col 10; under 0068 the span
        # is the top row only, so the crossed partition x=10 is
        # suppressed there and drawn again in the bottom row
        return (
            lines[2][10] == "─"  # top frame node degraded (0063)
            and lines[3][10] == "─"  # box top border, partition suppressed
            and lines[4][10] == " "  # box interior, partition suppressed
            and lines[5][10] == "─"  # box bottom border, partition suppressed
            and lines[6][10] == "┬"  # junction keeps the drawn arms (0063)
            and lines[7][10] == "│"  # partition drawn again (0068)
            and lines[3][17] == "│"  # the other partition is untouched
        )

    _poll_until(span_state, page)


def test_web_editor_legacy_grid_renders_as_box(page: Page):
    """A grid without cols/rows in meta (a legacy layout) renders as a
    plain box — the border and the [grid] hint, no partitions (0069).

    The API injects cols/rows on create, so the grid is made legacy by
    clearing its meta (updates do not re-inject)."""
    layout_id, (grid_id,) = _create_project_with_blocks(page, [
        {"block_type": "grid", "x": 2, "y": 2, "width": 24, "height": 8},
    ])

    # Create injected the 3×2 structure — clear it to simulate a legacy
    # layout (a grid saved before structure existed).
    r = requests.put(
        f"{BASE_URL}/api/layouts/{layout_id}/blocks/{grid_id}",
        json={"meta": {}}, timeout=5,
    )
    assert r.status_code == 200
    assert r.json()["meta"] == {}

    page.reload()
    _wait_editor_ready(page, 1)

    lines = _ascii_lines(page)
    # The plain-box rendering: the [grid] hint in the first inner row and
    # no partition junctions anywhere.
    assert any(l.lstrip("│ ").startswith("[grid]") for l in lines)
    art = "\n".join(lines)
    assert "┬" not in art and "┼" not in art and "┴" not in art


def _make_grid_legacy(page: Page, layout_id: str, grid_id: str) -> None:
    """Clear the grid's meta (create injected cols/rows; updates do not
    re-inject) — simulates a legacy layout saved before structure
    existed (0069)."""
    r = requests.put(
        f"{BASE_URL}/api/layouts/{layout_id}/blocks/{grid_id}",
        json={"meta": {}}, timeout=5,
    )
    assert r.status_code == 200
    assert r.json()["meta"] == {}
    page.reload()
    _wait_editor_ready(page, 1)


def _select_grid_by_id(page: Page, grid_id: str, w: int = 24, h: int = 8) -> None:
    """Select a grid at (2,2) by clicking its center."""
    metrics = _canvas_metrics(page, grid_id, w, h)
    x, y = _grid_point(metrics, 2 + w / 2, 2 + h / 2)
    page.mouse.click(x, y)
    expect(page.locator(".block-item--selected")).to_have_count(1)


def test_web_editor_legacy_grid_panel_shows_1x1(page: Page):
    """A legacy grid (no cols/rows in meta) shows 1/1 in the properties
    panel — its effective structure (zero partitions), not the schema
    defaults 3/2 (0069)."""
    layout_id, (grid_id,) = _create_project_with_blocks(page, [
        {"block_type": "grid", "x": 2, "y": 2, "width": 24, "height": 8},
    ])
    _make_grid_legacy(page, layout_id, grid_id)

    _select_grid_by_id(page, grid_id)
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()

    inputs = panel.locator(
        '.props-section[data-section="Grid"] input[type=number]')
    expect(inputs.nth(0)).to_have_value("1")
    expect(inputs.nth(1)).to_have_value("1")


def test_web_editor_legacy_grid_first_change_materializes_1x1(page: Page):
    """The first cols/rows change of a legacy grid materializes the
    structure with the untouched axis seeded to 1: Cols 1→3 renders 3×1
    (2 vertical partitions, no horizontal one), the stored meta is
    {cols: 3, rows: 1}, the panel shows 3/1 (0069)."""
    layout_id, (grid_id,) = _create_project_with_blocks(page, [
        {"block_type": "grid", "x": 2, "y": 2, "width": 24, "height": 8},
    ])
    _make_grid_legacy(page, layout_id, grid_id)

    _select_grid_by_id(page, grid_id)
    panel = page.locator(".block-props")
    cols_input = panel.locator(
        '.props-section[data-section="Grid"] input[type=number]').first
    cols_input.fill("3")
    cols_input.dispatch_event("change")

    # 3 cols × 1 row: 2 vertical partitions, no horizontal one
    _poll_until(lambda p: _top_row_junctions(p) == 2, page)

    # The structure is stored with the seeded rows=1
    r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
    blocks = {b["id"]: b for b in r.json()["blocks"]}
    assert blocks[grid_id]["meta"] == {"cols": 3, "rows": 1}

    # The panel shows the stored values
    inputs = panel.locator(
        '.props-section[data-section="Grid"] input[type=number]')
    expect(inputs.nth(0)).to_have_value("3")
    expect(inputs.nth(1)).to_have_value("1")


def test_web_editor_import_legacy_json_grid_panel_shows_1x1(page: Page):
    """Importing a legacy layout JSON (a grid with metadata {}) through
    the Import button keeps the grid legacy: the server stores meta {}
    (no structure injection on the replace path) and, after a page
    reload, the panel shows 1/1 — the effective structure, not the
    schema defaults 3/2 (0069)."""
    import os

    layout_id, _ = _create_project_with_blocks(page, [])
    _wait_editor_ready(page, 0)

    # Import the legacy file through the hidden file input
    file_path = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(
            os.path.abspath(__file__)))),
        "tasks", "0061-0070", "legacy.json")
    page.set_input_files(".import-file-input", file_path)

    # The import replaces the (empty) layout content — 8 blocks appear
    _wait_editor_ready(page, 8)

    # The server stored the grid's meta as-is (no injection on replace)
    r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
    blocks = {b["id"]: b for b in r.json()["blocks"]}
    grids = [b for b in blocks.values() if b["block_type"] == "grid"]
    assert len(grids) == 1
    assert grids[0]["meta"] == {}

    # Reload — the editor loads the layout fresh from the server
    page.reload()
    _wait_editor_ready(page, 8)

    # Select the grid (1,10) 60×8. The center is covered by the
    # textarea (24,11) 34×5, so click (5,17) — inside the grid, outside
    # the textarea (the grid is topmost there, over the sidebar).
    grid_id = grids[0]["id"]
    metrics = _canvas_metrics(page, grid_id, 60, 8)
    x, y = _grid_point(metrics, 5, 17)
    page.mouse.click(x, y)
    expect(page.locator(".block-item--selected")).to_have_count(1)
    panel = page.locator(".block-props")
    expect(panel).to_be_visible()

    inputs = panel.locator(
        '.props-section[data-section="Grid"] input[type=number]')
    expect(inputs.nth(0)).to_have_value("1")
    expect(inputs.nth(1)).to_have_value("1")


def _ascii_lines(page: Page) -> list[str]:
    t = page.evaluate(
        "() => document.querySelector('.canvas-container .ascii-art')"
        ".textContent"
    )
    return t.split("\n")


def _select_grid(page: Page, grid_id: str, w: int, h: int) -> dict:
    """Select a grid by clicking its center; return the canvas metrics."""
    metrics = _canvas_metrics(page, grid_id, w, h)
    x, y = _grid_point(metrics, w / 2, h / 2)
    page.mouse.click(x, y)
    expect(page.locator(".block-item--selected")).to_have_count(1)
    return metrics


def _drag_handle(page: Page, handle, dx_cells: float, dy_cells: float,
                 metrics: dict, fx: float = 0.5, fy: float = 0.5) -> None:
    """Drag a grid handle by (dx_cells, dy_cells) char cells.

    The grab point is (fx, fy) across the handle's box (default: center).
    fx/fy let the caller avoid the orthogonal handle that overlaps at a
    partition crossing (the horizontal handles render after the vertical
    ones, so they win the mousedown at an intersection).
    """
    box = handle.bounding_box()
    sx = box["x"] + fx * box["width"]
    sy = box["y"] + fy * box["height"]
    tx = sx + dx_cells * metrics["cw"]
    ty = sy + dy_cells * metrics["ch"]
    page.mouse.move(sx, sy)
    page.mouse.down()
    page.mouse.move(tx, ty, steps=12)
    page.mouse.up()


def test_web_editor_grid_handles_appear_on_selection(page: Page):
    """Selecting a single grid shows handles on its inner partitions (0067):
    cols-1 vertical + rows-1 horizontal; deselecting hides them."""
    layout_id, (grid_id,) = _create_project_with_blocks(page, [
        {"block_type": "grid", "x": 2, "y": 2, "width": 24, "height": 8},
    ])

    # No selection → no handles
    expect(page.locator(".grid-handle")).to_have_count(0)

    _select_grid(page, grid_id, 24, 8)
    # Default 3×2 grid → 2 vertical + 1 horizontal handles
    expect(page.locator(".grid-handle--v")).to_have_count(2)
    expect(page.locator(".grid-handle--h")).to_have_count(1)

    # Deselect → the handles disappear
    page.keyboard.press("Escape")
    expect(page.locator(".grid-handle")).to_have_count(0)


def test_web_editor_grid_drag_vertical_handle(page: Page):
    """Dragging a vertical handle resizes the adjacent columns: the
    partition slides and the ASCII re-renders on commit (0067); the new
    col_widths are persisted to the block's meta."""
    layout_id, (grid_id,) = _create_project_with_blocks(page, [
        {"block_type": "grid", "x": 2, "y": 2, "width": 24, "height": 8},
    ])
    metrics = _select_grid(page, grid_id, 24, 8)

    # Even 3-col split: partitions at abs x=10 and x=17 (top border row 2)
    def even_state(p):
        ls = _ascii_lines(p)
        return ls[2][10] == "┬" and ls[2][17] == "┬"
    _poll_until(even_state, page)

    # Drag the first vertical handle 3 cells to the right: the first column
    # grows 7 → 10, the second shrinks 7 → 4 (col_widths [10, 4, 8]).
    # fy=0.25 grabs above the horizontal handle (which wins at the crossing).
    _drag_handle(page, page.locator(".grid-handle--v").first, 3, 0, metrics, fy=0.25)

    # The first partition moves to abs x=13; the second stays at x=17; the
    # old position is a plain line
    def moved_state(p):
        ls = _ascii_lines(p)
        return ls[2][13] == "┬" and ls[2][17] == "┬" and ls[2][10] == "─"
    _poll_until(moved_state, page)

    # The commit persisted col_widths on the block
    r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
    blocks = {b["id"]: b for b in r.json()["blocks"]}
    assert blocks[grid_id]["meta"]["col_widths"] == [10, 4, 8]


def test_web_editor_grid_drag_horizontal_handle(page: Page):
    """Dragging a horizontal handle resizes the adjacent rows: the
    partition slides and the ASCII re-renders on commit (0067); the new
    row_heights are persisted to the block's meta."""
    layout_id, (grid_id,) = _create_project_with_blocks(page, [
        {"block_type": "grid", "x": 2, "y": 2, "width": 24, "height": 8},
    ])
    metrics = _select_grid(page, grid_id, 24, 8)

    # Even 2-row split: the partition sits at abs y=6 (left border col 2)
    def even_state(p):
        ls = _ascii_lines(p)
        return ls[6][2] == "├"
    _poll_until(even_state, page)

    # Drag the only horizontal handle 1 cell down: the first row grows
    # 3 → 4, the second shrinks 3 → 2 (row_heights [4, 2])
    _drag_handle(page, page.locator(".grid-handle--h").first, 0, 1, metrics)

    # The partition moves to abs y=7; the old position is a plain border
    def moved_state(p):
        ls = _ascii_lines(p)
        return ls[7][2] == "├" and ls[6][2] == "│"
    _poll_until(moved_state, page)

    r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
    blocks = {b["id"]: b for b in r.json()["blocks"]}
    assert blocks[grid_id]["meta"]["row_heights"] == [4, 2]


def test_web_editor_grid_handle_clamps_to_one_cell(page: Page):
    """A handle can't be dragged past the minimum: a column/row keeps at
    least 1 cell (0067). Dragging the first vertical handle far left
    clamps the first column to a single cell."""
    layout_id, (grid_id,) = _create_project_with_blocks(page, [
        {"block_type": "grid", "x": 2, "y": 2, "width": 24, "height": 8},
    ])
    metrics = _select_grid(page, grid_id, 24, 8)

    # Drag the first vertical handle 10 cells left — far past the minimum
    # (fy=0.25 grabs above the horizontal handle, which wins at the crossing)
    _drag_handle(page, page.locator(".grid-handle--v").first, -10, 0, metrics, fy=0.25)

    # The first column clamps to 1 cell: the partition sits at abs x=4
    # (the grid's first inner column is x=3); it can't go further left
    def clamped_state(p):
        ls = _ascii_lines(p)
        return ls[2][4] == "┬" and ls[2][3] == "─"
    _poll_until(clamped_state, page)

    r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
    blocks = {b["id"]: b for b in r.json()["blocks"]}
    assert blocks[grid_id]["meta"]["col_widths"][0] == 1


# ── Sticky attached chrome on box resize (task 0080, todo-0010) ──

def _drag_selection_handle(page: Page, corner: str, dxc: float, dyc: float,
                           cw: float, ch: float) -> None:
    """Drag a selection-frame corner handle by dxc/dyc character cells."""
    handle = page.locator(f".block-selection .sel-resize--{corner}")
    h = handle.bounding_box()
    start_x = h["x"] + h["width"] / 2
    start_y = h["y"] + h["height"] / 2
    page.mouse.move(start_x, start_y)
    page.mouse.down()
    page.mouse.move(start_x + dxc * cw, start_y + dyc * ch, steps=5)
    page.mouse.up()


def _layout_blocks(layout_id: str) -> dict:
    r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
    return {b["id"]: b for b in r.json()["blocks"]}


def test_resize_top_edge_keeps_attached_header(page: Page):
    """Dragging a box's top-left handle 3 cells down keeps its attached
    header attached: the saved y is re-anchored to -1 (min(y + N, -1)),
    never dragged to y >= 0 where the attach condition would break."""
    layout_id, (box_id, header_id) = _create_project_with_blocks(page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 20, "height": 10},
        {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
         "parent_index": 0},
    ])
    box_box = page.locator(f'.block-preview[data-block-id="{box_id}"]').bounding_box()
    cw = box_box["width"] / 20
    ch = box_box["height"] / 10

    page.locator('.block-item[data-coords="2,2"]', has_text="box").click()
    _drag_selection_handle(page, "nw", 0, 3, cw, ch)

    def resized(p):
        return _layout_blocks(layout_id)[box_id]["y"] == 5
    _poll_until(resized, page)

    blocks = _layout_blocks(layout_id)
    # Box: top edge +3 down, bottom fixed → (2, 5, 20, 7)
    assert (blocks[box_id]["x"], blocks[box_id]["y"],
            blocks[box_id]["width"], blocks[box_id]["height"]) == (2, 5, 20, 7)
    # Header stays attached (y = min(-1 + 3, -1) = -1), x untouched
    assert (blocks[header_id]["x"], blocks[header_id]["y"]) == (0, -1)


def test_resize_bottom_growth_pushes_attached_footer(page: Page):
    """Growing a box downwards must not detach its attached footer: the
    saved y is re-anchored to the new inner height
    (max(y, inner_h' - h + 1)) so the attach condition y + h > inner_h
    keeps holding."""
    layout_id, (box_id, footer_id) = _create_project_with_blocks(page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 20, "height": 10},
        {"block_type": "footer", "x": 0, "y": 6, "width": 18, "height": 3,
         "parent_index": 0},
    ])
    box_box = page.locator(f'.block-preview[data-block-id="{box_id}"]').bounding_box()
    cw = box_box["width"] / 20
    ch = box_box["height"] / 10

    page.locator('.block-item[data-coords="2,2"]', has_text="box").click()
    _drag_selection_handle(page, "se", 0, 3, cw, ch)

    def pushed(p):
        return _layout_blocks(layout_id)[footer_id]["y"] == 9
    _poll_until(pushed, page)

    blocks = _layout_blocks(layout_id)
    assert blocks[box_id]["height"] == 13  # inner_h' = 11
    # Footer re-anchored: max(6, 11 - 3 + 1) = 9 → attached (9 + 3 > 11)
    assert (blocks[footer_id]["x"], blocks[footer_id]["y"]) == (0, 9)


def test_resize_attached_header_stores_only_height(page: Page):
    """Resizing an attached header via its handle stores only the height:
    the parallel dimension is the box's inner width (effective geometry)
    and the attach offset y = -1 must not be rewritten — the old commit
    wrote the effective rect and detached/inflated the block."""
    layout_id, (box_id, header_id) = _create_project_with_blocks(page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 20, "height": 10},
        {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
         "parent_index": 0, "content": "H"},
    ])
    box_box = page.locator(f'.block-preview[data-block-id="{box_id}"]').bounding_box()
    cw = box_box["width"] / 20
    ch = box_box["height"] / 10

    # Click the header's effective centre (abs (3+9, 3+1.5) = (12, 4.5))
    page.mouse.click(box_box["x"] + 10 * cw, box_box["y"] + 2.5 * ch)
    expect(page.locator(".block-item--selected .block-item__info strong")
           ).to_have_text("header")

    _drag_selection_handle(page, "se", 2, 1, cw, ch)

    def grown(p):
        return _layout_blocks(layout_id)[header_id]["height"] == 4
    _poll_until(grown, page)

    blocks = _layout_blocks(layout_id)
    h = blocks[header_id]
    # Only the height changed; y and the stored width stay untouched
    assert (h["x"], h["y"], h["width"], h["height"]) == (0, -1, 18, 4)
    assert (blocks[box_id]["x"], blocks[box_id]["width"],
            blocks[box_id]["height"]) == (2, 20, 10)


def test_resize_box_with_attached_header_clamps_to_4x4(page: Page):
    """A box carrying attached chrome cannot shrink below 4×4 (the inner
    area keeps ≥ 2×2 for the bands); a plain box still goes to 2×2."""
    layout_id, (box_id, header_id) = _create_project_with_blocks(page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 20, "height": 10},
        {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
         "parent_index": 0},
    ])
    box_box = page.locator(f'.block-preview[data-block-id="{box_id}"]').bounding_box()
    cw = box_box["width"] / 20
    ch = box_box["height"] / 10

    page.locator('.block-item[data-coords="2,2"]', has_text="box").click()
    _drag_selection_handle(page, "se", -17, -7, cw, ch)

    def clamped(p):
        b = _layout_blocks(layout_id)[box_id]
        return b["width"] == 4 and b["height"] == 4
    _poll_until(clamped, page)

    blocks = _layout_blocks(layout_id)
    assert (blocks[box_id]["x"], blocks[box_id]["y"]) == (2, 2)
    # Chrome is still attached inside the clamped box
    assert blocks[header_id]["y"] == -1


def test_group_resize_box_and_attached_header(page: Page):
    """Group-resizing a box together with its attached header: the header
    is excluded from the delta transform (it follows the box), stays
    attached, and an ordinary child in the group is not double-shifted
    (the bbox delta is not applied twice to carried children)."""
    layout_id, (box_id, header_id, child_id) = _create_project_with_blocks(page, [
        {"block_type": "box", "x": 4, "y": 4, "width": 20, "height": 10},
        {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
         "parent_index": 0},
        {"block_type": "text", "x": 2, "y": 4, "width": 8, "height": 1,
         "content": "t", "parent_index": 0},
    ])
    box_box = page.locator(f'.block-preview[data-block-id="{box_id}"]').bounding_box()
    cw = box_box["width"] / 20
    ch = box_box["height"] / 10

    page.locator('.block-item[data-coords="4,4"]', has_text="box").click()
    page.locator('.block-item[data-coords="0,-1"]', has_text="header").click(modifiers=["Shift"])
    page.locator('.block-item[data-coords="2,4"]', has_text="text").click(modifiers=["Shift"])
    expect(page.locator(".block-item--selected")).to_have_count(3)

    # Group bbox = the box (4,4,20,10); drag 'nw' -2 left, +1 down
    _drag_selection_handle(page, "nw", -2, 1, cw, ch)

    def moved(p):
        return _layout_blocks(layout_id)[box_id]["y"] == 5
    _poll_until(moved, page)

    blocks = _layout_blocks(layout_id)
    b = blocks[box_id]
    assert (b["x"], b["y"], b["width"], b["height"]) == (2, 5, 22, 9)
    # Header: untouched by the delta, still attached (min(-1 + 1, -1) = -1)
    assert (blocks[header_id]["x"], blocks[header_id]["y"]) == (0, -1)
    # Child carried by the box: relative offset kept (pre-fix: x=0, y=5 —
    # double shift). Only the size gets the bbox delta; the text child is
    # autosized to 1×1 by the server at creation (content "t"), so
    # w = 1 + dW(+2) = 3 and h = 1 + dH(−1) clamps to the text minimum of 1.
    c = blocks[child_id]
    assert (c["x"], c["y"], c["width"], c["height"]) == (2, 4, 3, 1)


def test_attached_header_trimmed_by_sidebar_selection_matches_render(page: Page):
    """A header attached to a box and trimmed on the left by a dominant
    sidebar (higher order) shows a selection frame at the trimmed effective
    rect — not at the box's inner-left edge. The editor used to stretch
    attached chrome to the full inner width without running the renderer's
    corner-dominance trim, so the selection frame reached the box's left
    border where no header chrome is actually drawn."""
    layout_id, (box_id, header_id, sidebar_id) = _create_project_with_blocks(page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 20, "height": 10},
        # header created first (order 1), sidebar second (order 2) → the
        # sidebar wins the shared top-left corner and trims the header's
        # left edge to the cell past the sidebar's line (col 6 → header
        # starts at col 7).
        {"block_type": "header", "x": 0, "y": -1, "width": 18, "height": 3,
         "parent_index": 0, "content": "H", "order": 1},
        {"block_type": "sidebar", "x": -1, "y": 0, "width": 4, "height": 8,
         "parent_index": 0, "content": "S", "order": 2},
    ])

    metrics = _canvas_metrics(page, box_id, 20, 10)
    cw, ch = metrics["cw"], metrics["ch"]
    origin_x = metrics["container"]["x"] + 16  # render-wrapper padding
    origin_y = metrics["container"]["y"] + 16

    # Select the header via the elements list (deterministic, unlike a
    # canvas hit-test); its stored coords are (0,-1).
    page.locator('.block-item[data-coords="0,-1"]', has_text="header").click()
    expect(page.locator(".block-selection")).to_be_visible()

    def frame_cells(p):
        geom = p.evaluate(
            """() => {
                const f = document.querySelector('.block-selection').getBoundingClientRect();
                return {x: f.x, y: f.y, w: f.width, h: f.height};
            }"""
        )
        return {
            "left": (geom["x"] - origin_x) / cw,
            "top": (geom["y"] - origin_y) / ch,
            "width": geom["w"] / cw,
        }

    # The trimmed header body spans cols 7..20, rows 3..5.
    def settled(p):
        g = frame_cells(p)
        return abs(g["left"] - 7) < 1.0 and abs(g["width"] - 14) < 1.0
    _poll_until(settled, page)

    g = frame_cells(page)
    assert abs(g["left"] - 7) < 1.0, g
    assert abs(g["top"] - 3) < 1.0, g
    assert abs(g["width"] - 14) < 1.0, g
    # Regression guard: the frame must NOT reach the box's inner-left column
    # (col 3, adjacent to the left border at col 2) as the old stretch did.
    assert g["left"] > 5.0, g


def test_attached_sidebar_trimmed_by_footer_hover_matches_render(page: Page):
    """Hovering the tree row of a left sidebar trimmed at its bottom by a
    dominant footer highlights the TRIMMED effective box, not the sidebar's
    full inner-height extent — the same single-source attach geometry the
    ASCII renderer uses. The bottom-left resize handle rides on this same
    box, so it sits at the trim rather than at the box's bottom border."""
    layout_id, (box_id, sidebar_id, footer_id) = _create_project_with_blocks(page, [
        {"block_type": "box", "x": 2, "y": 2, "width": 20, "height": 10},
        # sidebar (order 1) attaches left at full inner height (8); the
        # footer (order 2, taller) wins the shared bottom-left corner and
        # trims the sidebar so its body starts past the footer's line —
        # height 4 instead of 8.
        {"block_type": "sidebar", "x": -1, "y": 0, "width": 4, "height": 8,
         "parent_index": 0, "content": "S", "order": 1},
        {"block_type": "footer", "x": 0, "y": 5, "width": 18, "height": 4,
         "parent_index": 0, "content": "F", "order": 2},
    ])

    metrics = _canvas_metrics(page, box_id, 20, 10)
    ch = metrics["ch"]
    origin_y = metrics["container"]["y"] + 16  # render-wrapper padding

    page.locator('.block-item[data-coords="-1,0"]', has_text="sidebar").hover()
    sel = f'.block-preview--hover[data-block-id="{sidebar_id}"]'
    expect(page.locator(sel)).to_be_visible()

    def sidebar_cells(p):
        geom = p.evaluate(
            """(sel) => {
                const b = document.querySelector(sel).getBoundingClientRect();
                return {y: b.y, h: b.height};
            }""", sel)
        return {"top": (geom["y"] - origin_y) / ch, "height": geom["h"] / ch}

    def settled(p):
        return abs(sidebar_cells(p)["height"] - 4) < 1.0
    _poll_until(settled, page)

    g = sidebar_cells(page)
    assert abs(g["top"] - 3) < 1.0, g      # inner top row (box y=2 → row 3)
    assert abs(g["height"] - 4) < 1.0, g   # trimmed: rows 3..6, not 3..10
    # Regression guard: an untrimmed overlay would span the full inner
    # height (8 cells), reaching the box's bottom border.
    assert g["height"] < 6.0, g


def test_tree_row_hover_highlights_block(page: Page):
    """Hovering an elements-tree row (no click) outlines the matching block
    on the canvas; moving to another row moves the highlight (exactly one),
    and leaving the list clears it. Hovering must not change the selection."""
    layout_id, (a_id, b_id) = _create_project_with_blocks(page, TWO_BOXES)

    # Hover the tree row of the first box (2,2)
    page.locator('.block-item[data-coords="2,2"]', has_text="box").hover()
    expect(page.locator(f'.block-preview[data-block-id="{a_id}"]')) \
        .to_have_class(re.compile(r"block-preview--hover"))
    expect(page.locator(".block-preview--hover")).to_have_count(1)
    # Hovering is purely informational — nothing gets selected
    expect(page.locator(".block-preview--selected")).to_have_count(0)
    expect(page.locator(".block-item--selected")).to_have_count(0)

    # Moving the cursor to the second box's row moves the highlight
    page.locator('.block-item[data-coords="14,2"]', has_text="box").hover()
    expect(page.locator(f'.block-preview[data-block-id="{b_id}"]')) \
        .to_have_class(re.compile(r"block-preview--hover"))
    expect(page.locator(f'.block-preview[data-block-id="{a_id}"]')) \
        .not_to_have_class(re.compile(r"block-preview--hover"))
    expect(page.locator(".block-preview--hover")).to_have_count(1)

    # Leaving the element list (cursor over the palette, not a row) clears it
    page.locator(".palette-btn").first.hover()
    expect(page.locator(".block-preview--hover")).to_have_count(0)


def test_tree_row_hover_nested_child(page: Page):
    """Hovering a nested (child) row highlights the child block, not its
    container — the outline targets the exact block under the row."""
    layout_id, (box_id, child_id) = _create_project_with_blocks(page, [
        {"block_type": "box", "x": 4, "y": 4, "width": 20, "height": 10},
        {"block_type": "text", "x": 2, "y": 4, "width": 8, "height": 1,
         "content": "hi", "parent_index": 0},
    ])
    # The tree row's data-coords carries the saved (parent-relative) offset
    # of the text child → "2,4"
    page.locator('.block-item[data-coords="2,4"]', has_text="text").hover()
    expect(page.locator(f'.block-preview[data-block-id="{child_id}"]')) \
        .to_have_class(re.compile(r"block-preview--hover"))
    expect(page.locator(f'.block-preview[data-block-id="{box_id}"]')) \
        .not_to_have_class(re.compile(r"block-preview--hover"))
    expect(page.locator(".block-preview--hover")).to_have_count(1)


def test_move_order_same_order_blocks(page: Page):
    """↑/↓ buttons work correctly when sibling blocks share the same order
    (the common default: every new block gets order=0). After a move the
    blocks must actually swap in the tree."""
    layout_id, (a_id, b_id) = _create_project_with_blocks(page, TWO_BOXES)
    # Both boxes have order=0; B (created later, higher _seq) is on top.
    tree = page.locator(".block-item")
    expect(tree.nth(0)).to_have_attribute("data-coords", "14,2")
    expect(tree.nth(1)).to_have_attribute("data-coords", "2,2")

    # Click ↑ on the bottom box (A at 2,2)
    page.locator('.block-item[data-coords="2,2"]').locator("button[title*='Move up']").click()
    page.wait_for_timeout(200)

    # After the move, A (2,2) should be on top (higher order)
    expect(tree.nth(0)).to_have_attribute("data-coords", "2,2")
    expect(tree.nth(1)).to_have_attribute("data-coords", "14,2")

    # Verify order values are now unique (tooltip shows z#N)
    title_a = page.locator('.block-item[data-coords="2,2"]').get_attribute("title")
    title_b = page.locator('.block-item[data-coords="14,2"]').get_attribute("title")
    order_a = int(re.search(r"z#(\d+)", title_a).group(1))
    order_b = int(re.search(r"z#(\d+)", title_b).group(1))
    assert order_a > order_b


def test_move_order_same_order_move_down(page: Page):
    """↓ on the top block of a same-order pair swaps it below."""
    layout_id, (a_id, b_id) = _create_project_with_blocks(page, TWO_BOXES)
    tree = page.locator(".block-item")
    # B (14,2) is on top initially (higher _seq).
    expect(tree.nth(0)).to_have_attribute("data-coords", "14,2")

    # Click ↓ on the top box (B at 14,2)
    page.locator('.block-item[data-coords="14,2"]').locator("button[title*='Move down']").click()
    page.wait_for_timeout(200)

    # B should now be below A
    expect(tree.nth(0)).to_have_attribute("data-coords", "2,2")
    expect(tree.nth(1)).to_have_attribute("data-coords", "14,2")


# ── Import ASCII (paste pseudographics → blocks) ──────────────────────


ASCII_BOX = "┌──────────┐\n│  hello   │\n└──────────┘"


def test_web_editor_import_ascii_replaces_blocks(page: Page):
    """Import ASCII replaces existing blocks with parsed ones."""
    layout_id, _ = _create_project_with_block(page)

    page.locator("button.ascii-import-btn").click()
    expect(page.locator(".modal__panel h3")).to_have_text("Import ASCII")
    page.locator(".ascii-import-area").fill(ASCII_BOX)
    page.locator(".modal__actions .btn-primary").click()

    blocks = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = r.json()["blocks"]
        if len(blocks) == 1:
            break
        page.wait_for_timeout(100)
    assert blocks is not None and len(blocks) == 1
    assert blocks[0]["block_type"] == "box"


def test_web_editor_import_ascii_add_mode(page: Page):
    """Import ASCII in add-mode appends parsed blocks alongside existing."""
    layout_id, existing_id = _create_project_with_block(page)

    page.locator("button.ascii-import-btn").click()
    page.wait_for_selector(".ascii-import-area")
    page.evaluate("""() => {
        const el = document.querySelector('[x-data]');
        el._x_dataStack[0].asciiMode = 'add';
    }""")
    page.locator(".ascii-import-area").fill(ASCII_BOX)
    page.locator(".modal__actions .btn-primary").click()

    blocks = None
    for _ in range(20):
        r = requests.get(f"{BASE_URL}/api/layouts/{layout_id}", timeout=5)
        blocks = r.json()["blocks"]
        if len(blocks) == 2:
            break
        page.wait_for_timeout(100)
    assert blocks is not None and len(blocks) == 2
    assert any(b["id"] == existing_id for b in blocks)


def test_static_editor_import_ascii(page: Page):
    """Static editor: Import ASCII button parses art locally, blocks appear."""
    page.goto(f"{BASE_URL}/static/editor/index.html")
    expect(page.locator(".block-preview")).to_have_count(0)

    page.locator("button.ascii-import-btn").click()
    expect(page.locator(".modal__panel h3")).to_have_text("Import ASCII")
    page.locator(".ascii-import-area").fill(ASCII_BOX)
    page.locator(".modal__actions .btn-primary").click()

    expect(page.locator(".block-preview")).to_have_count(1, timeout=5000)

