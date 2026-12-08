"""
Mobile e2e smoke tests (Этап 0 — фиксация baseline, issue #3).

Runs the existing pages (index, project, editor) and the static editor
under mobile device emulation — iPhone 13 and Pixel 7, portrait and
landscape — and asserts the baseline that the mobile work (roadmap #2,
stages #4–#7) must not regress:

  * the page loads without console/page errors;
  * the document has no horizontal overflow (no sideways scrolling);
  * the key buttons are visible, enabled and inside the viewport
    (i.e. actually tappable).

Touch input / layout / zoom behaviour is intentionally NOT covered here —
that is stages #4–#7.

Requires a running server at http://127.0.0.1:8000.
Run separately from the API tests (playwright sync API conflicts with
pytest-asyncio in one process — see AGENTS.md):

    pytest tests/e2e/test_mobile.py -v
"""

import requests
from playwright.sync_api import Page, expect

from .conftest import BASE_URL

# The static editor is served by the app under /static/ as well as being
# openable straight from the filesystem; the served copy is the same file,
# so the e2e run exercises it over HTTP.
STATIC_EDITOR_URL = f"{BASE_URL}/static/editor/index.html"


# ── helpers ───────────────────────────────────────────────────────────

def _assert_no_horizontal_overflow(page: Page) -> None:
    """The document must not scroll sideways on a mobile viewport.

    A 1px tolerance absorbs sub-pixel rounding of borders/scrollbars.
    """
    metrics = page.evaluate(
        """() => ({
            docScroll: document.documentElement.scrollWidth,
            bodyScroll: document.body.scrollWidth,
            inner: window.innerWidth,
        })"""
    )
    width = metrics["inner"]
    assert metrics["docScroll"] <= width + 1, (
        f"documentElement overflows viewport: scrollWidth={metrics['docScroll']} "
        f"> innerWidth={width}"
    )
    assert metrics["bodyScroll"] <= width + 1, (
        f"body overflows viewport: scrollWidth={metrics['bodyScroll']} "
        f"> innerWidth={width}"
    )


def _assert_clickable(page: Page, locator, label: str) -> None:
    """The element is visible, enabled and reachable inside the viewport.

    ``bounding_box()`` is relative to the main frame's viewport, so after
    scrolling the element into view its box must fit the viewport — a
    tappable target.
    """
    expect(locator).to_be_visible()
    expect(locator).to_be_enabled()
    locator.scroll_into_view_if_needed()

    box = locator.bounding_box()
    assert box is not None, f"{label}: no bounding box"
    viewport = page.viewport_size
    assert box["x"] >= -1, f"{label}: starts left of the viewport (x={box['x']})"
    right = box["x"] + box["width"]
    assert right <= viewport["width"] + 1, (
        f"{label}: extends past the right viewport edge "
        f"(right={right} > {viewport['width']})"
    )
    bottom = box["y"] + box["height"]
    assert box["y"] >= -1, f"{label}: above the viewport (y={box['y']})"
    assert bottom <= viewport["height"] + 1, (
        f"{label}: extends below the viewport (bottom={bottom} > {viewport['height']})"
    )


def _assert_viewport_meta(page: Page) -> None:
    """The responsive viewport meta is present and zoom is not disabled."""
    content = page.get_attribute("meta[name='viewport']", "content") or ""
    assert "width=device-width" in content, f"viewport meta missing: {content!r}"
    assert "user-scalable=no" not in content.replace(" ", ""), (
        f"zoom must stay enabled: {content!r}"
    )
    assert "viewport-fit=cover" in content, (
        f"viewport-fit=cover missing (safe-area insets stay 0): {content!r}"
    )


def _watch_errors(page: Page) -> list[str]:
    """Collect JS page errors and console errors for the duration of a test.

    Network failures loading third-party resources (the web pages pull HTMX
    from a CDN) are ignored: the baseline smoke asserts the app's own JS is
    healthy, not that an external CDN is reachable. Real uncaught exceptions
    (``pageerror``) and application ``console.error`` calls are still caught.
    """
    errors: list[str] = []

    def _is_resource_load_failure(text: str) -> bool:
        t = text.lower()
        return "failed to load resource" in t or "net::err_" in t

    page.on("pageerror", lambda exc: errors.append(f"pageerror: {exc}"))

    def _on_console(msg) -> None:
        if msg.type == "error" and not _is_resource_load_failure(msg.text):
            errors.append(f"console.error: {msg.text}")

    page.on("console", _on_console)
    return errors


def _api_json(method: str, path: str, **kwargs):
    r = requests.request(method, f"{BASE_URL}{path}", timeout=5, **kwargs)
    assert r.status_code == 200, f"{method} {path} → {r.status_code}: {r.text}"
    return r.json()


def _create_e2e_layout(with_block: bool = False) -> str:
    """Create an ``E2E: Mobile Test`` project + layout (and one block).

    Returns the layout id. Data is removed by the autouse ``cleanup_db``
    fixture (the ``E2E: `` prefix).
    """
    project = _api_json(
        "POST", "/api/projects/", json={"name": "E2E: Mobile Test"}
    )
    layout = _api_json(
        "POST",
        f"/api/projects/{project['id']}/layouts",
        json={"name": "Mobile Layout"},
    )
    if with_block:
        _api_json(
            "POST",
            f"/api/layouts/{layout['id']}/blocks",
            json={
                "block_type": "box",
                "x": 2, "y": 2, "width": 20, "height": 6,
                "content": "Mobile",
            },
        )
    return layout["id"]


# ── tests ─────────────────────────────────────────────────────────────

def test_mobile_index_page(mobile_page: Page):
    """The projects index loads cleanly on a mobile viewport."""
    errors = _watch_errors(mobile_page)

    mobile_page.goto(BASE_URL)
    expect(mobile_page).to_have_title("Projects — boxframe")
    expect(mobile_page.get_by_role("heading", name="Projects")).to_be_visible()

    _assert_viewport_meta(mobile_page)
    _assert_no_horizontal_overflow(mobile_page)
    _assert_clickable(
        mobile_page,
        mobile_page.get_by_role("button", name="+ New Project"),
        "+ New Project button",
    )
    _assert_clickable(
        mobile_page,
        mobile_page.get_by_role("button", name="Import"),
        "Import button",
    )

    assert errors == [], f"unexpected browser errors: {errors}"


def test_mobile_new_project_form_is_usable(mobile_page: Page):
    """The "+ New Project" form opens and its fields stay inside the viewport."""
    mobile_page.goto(BASE_URL)
    mobile_page.get_by_role("button", name="+ New Project").click()

    field = mobile_page.get_by_placeholder("Project name...")
    _assert_clickable(mobile_page, field, "project name input")
    _assert_clickable(
        mobile_page,
        mobile_page.get_by_role("button", name="Create"),
        "Create button",
    )
    _assert_no_horizontal_overflow(mobile_page)


def test_mobile_project_page(mobile_page: Page):
    """A project page loads cleanly on a mobile viewport."""
    errors = _watch_errors(mobile_page)

    project = _api_json(
        "POST", "/api/projects/", json={"name": "E2E: Mobile Test"}
    )
    mobile_page.goto(f"{BASE_URL}/project/{project['id']}")
    expect(mobile_page).to_have_title("E2E: Mobile Test — boxframe")
    expect(
        mobile_page.get_by_role("heading", name="E2E: Mobile Test")
    ).to_be_visible()

    _assert_viewport_meta(mobile_page)
    _assert_no_horizontal_overflow(mobile_page)
    _assert_clickable(
        mobile_page,
        mobile_page.get_by_role("button", name="+ New Layout"),
        "+ New Layout button",
    )

    assert errors == [], f"unexpected browser errors: {errors}"


def test_mobile_editor_page(mobile_page: Page):
    """The web editor loads cleanly on a mobile viewport."""
    errors = _watch_errors(mobile_page)

    layout_id = _create_e2e_layout(with_block=True)
    mobile_page.goto(f"{BASE_URL}/layout/{layout_id}")
    expect(mobile_page.locator(".editor-root")).to_be_visible()
    # The block rendered — the canvas pipeline works on mobile too
    expect(mobile_page.locator(".canvas-container .ascii-art")).to_be_visible()

    _assert_viewport_meta(mobile_page)
    _assert_no_horizontal_overflow(mobile_page)
    _assert_clickable(mobile_page, mobile_page.locator(".import-btn"), "Import button")
    _assert_clickable(
        mobile_page,
        mobile_page.locator(".editor-header__actions .dropdown > button"),
        "Export button",
    )

    assert errors == [], f"unexpected browser errors: {errors}"


def test_mobile_static_editor(mobile_page: Page):
    """The static (no-backend) editor loads cleanly on a mobile viewport."""
    errors = _watch_errors(mobile_page)

    mobile_page.goto(STATIC_EDITOR_URL)
    expect(mobile_page.locator(".editor-root")).to_be_visible()
    expect(mobile_page.locator(".palette-btn").first).to_be_visible()

    _assert_viewport_meta(mobile_page)
    _assert_no_horizontal_overflow(mobile_page)
    _assert_clickable(mobile_page, mobile_page.locator(".import-btn"), "Import button")
    _assert_clickable(
        mobile_page,
        mobile_page.locator(".palette-btn").first,
        "first palette button",
    )

    assert errors == [], f"unexpected browser errors: {errors}"
