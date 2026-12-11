"""Static (GitHub Pages) build e2e — the editor as it is published.

static.yml uploads ``boxframe/static`` as the whole Pages site, so the
published editor is exactly this folder opened as a plain file tree:
https://sshmakov.github.io/boxframe/editor/ serves the same files that
``file://…/boxframe/static/editor/index.html`` opens. These tests run that
variant over ``file://`` — no backend, no server on :8000 — because the
regression they guard was invisible to the web-mode suite:

PR #18 added ``flex-wrap: wrap`` to ``.block-props__actions`` so the five
action buttons never leave the fixed-width properties panel. The fix was
merged into develop, yet the button still hung outside the panel on
https://sshmakov.github.io/boxframe/editor/ — the Pages deploy job
(``actions/deploy-pages@v5``) failed with "No artifacts named
\"github-pages\" were found" while the upload step had succeeded, so Pages
kept serving the previous build. A web-mode e2e test could never see that:
it renders the working tree, not the published payload.

So the coverage here is deliberately two-sided:

  * the geometry contract, asserted on the published file tree itself
    (``file://``) — this is the test that reproduces the live Pages failure
    byte-for-byte (actions row overflow 32px, Properties button 20px past
    the panel's right border) when the shipped CSS lacks the fix;
  * an opt-in check against the live Pages URL (``BOXFRAME_PAGES_URL``),
    which catches "merged but never published".
"""

import os
import re
import shutil
from pathlib import Path

import pytest
from playwright.sync_api import BrowserContext, Page

ROOT = Path(__file__).resolve().parent.parent.parent
STATIC = ROOT / "boxframe" / "static"
STATIC_ENTRY = STATIC / "editor" / "index.html"

# The live Pages site (static.yml publishes boxframe/static to it). Opt-in:
# CI runs offline-safe tests, so this only runs when explicitly requested.
PAGES_URL = os.environ.get("BOXFRAME_PAGES_URL", "")

DESKTOP_VIEWPORTS = (1280, 1024)


@pytest.fixture
def static_root(tmp_path: Path) -> Path:
    """A copy of the published payload in a writable temp dir.

    The Pages artifact is exactly ``boxframe/static``; copying it keeps the
    test honest about what is published while isolating localStorage from
    other tests (each temp dir has its own file:// origin state).
    """
    dst = tmp_path / "static"
    shutil.copytree(STATIC, dst)
    return dst


def _open_static_editor(page: Page, entry: Path) -> None:
    page.goto(entry.as_uri(), wait_until="load")
    expect_title = "boxframe — static editor"
    assert page.title() == expect_title, (
        f"static editor entry did not load from {entry}: title={page.title()!r}")


def _select_a_block(page: Page) -> None:
    """Add a block from the palette and select it on the canvas."""
    page.locator(".palette-btn", has_text="box").click()
    preview = page.locator(".block-preview")
    preview.first.wait_for(state="visible", timeout=5000)
    preview.first.click()
    page.locator(".block-props").wait_for(state="visible", timeout=5000)


def _assert_actions_inside_panel(page: Page, where: str) -> None:
    """No action button may leave the properties panel rectangle.

    Mirrors tests/e2e/test_editor.py::test_props_panel_actions_fit_inside_panel
    but runs against the published static payload.
    """
    panel = page.locator(".block-props")
    pbox = panel.bounding_box()
    assert pbox is not None, f"{where}: panel has no box"

    overflow = page.locator(".block-props__actions").evaluate(
        "el => el.scrollWidth - el.clientWidth")
    assert overflow <= 1, (
        f"{where}: actions row overflows its own box by {overflow}px — the "
        f"row is not wrapping (flex-wrap missing, or the panel is not width-"
        f"bounded), so the last button hangs outside the panel")

    buttons = page.locator(".block-props .action-btn")
    count = buttons.count()
    assert count >= 5, f"{where}: expected 5 action buttons, found {count}"

    for i in range(count):
        btn = buttons.nth(i)
        name = btn.get_attribute("class")
        bbox = btn.bounding_box()
        assert bbox is not None, f"{where}: {name} has no box"
        assert bbox["x"] >= pbox["x"] - 1, (
            f"{where}: {name} overflows the panel's left edge "
            f"(button x={bbox['x']:.1f} < panel x={pbox['x']:.1f})")
        assert bbox["x"] + bbox["width"] <= pbox["x"] + pbox["width"] + 1, (
            f"{where}: {name} overflows the panel's right edge "
            f"(button right={bbox['x'] + bbox['width']:.1f} > "
            f"panel right={pbox['x'] + pbox['width']:.1f})")
        assert bbox["y"] + bbox["height"] <= pbox["y"] + pbox["height"] + 1, (
            f"{where}: {name} overflows the panel's bottom edge "
            f"(button bottom={bbox['y'] + bbox['height']:.1f} > "
            f"panel bottom={pbox['y'] + pbox['height']:.1f})")


def test_static_build_props_panel_actions_fit_inside_panel(
        context: BrowserContext, static_root: Path):
    page = context.new_page()
    page.set_viewport_size({"width": DESKTOP_VIEWPORTS[0], "height": 720})
    """Static build over file://: every action button stays inside the
    properties panel at desktop widths.

    This is the regression test for the live Pages symptom Sergey reported
    after PR #18 was merged: the panel's last button ("⚙ Properties") hung
    outside the panel's right border. On the pre-fix payload the actions
    row overflows its box by 32px and Properties sits ~20px past the panel
    edge — the same numbers observed on GitHub Pages.
    """
    _open_static_editor(page, static_root / "editor" / "index.html")
    _select_a_block(page)

    for width in DESKTOP_VIEWPORTS:
        page.set_viewport_size({"width": width, "height": 720})
        page.wait_for_timeout(200)
        _assert_actions_inside_panel(page, f"file:// static build @ {width}px")


def test_static_build_panel_width_is_bounded_without_inline_style(
        context: BrowserContext, static_root: Path):
    page = context.new_page()
    page.set_viewport_size({"width": DESKTOP_VIEWPORTS[0], "height": 720})
    """The panel stays bounded by CSS alone.

    propsPanelStyle emits ``width:264px`` inline; if that ever stops
    happening (JS regression, or a stale published bundle), a
    shrink-to-fit absolutely positioned panel grows to its content and the
    actions row stops wrapping — the exact failure mode that made the fix
    invisible. The CSS max-width cap must hold the geometry on its own.
    """
    _open_static_editor(page, static_root / "editor" / "index.html")
    _select_a_block(page)

    page.evaluate("""() => {
        const p = document.querySelector('.block-props');
        p.style.width = '';   // drop the inline width from propsPanelStyle
    }""")
    page.wait_for_timeout(200)

    pbox = page.locator(".block-props").bounding_box()
    assert pbox is not None
    assert pbox["width"] <= 265, (
        f"the panel grew to {pbox['width']:.1f}px without the inline width — "
        f"CSS must cap the panel itself (max-width on .block-props)")

    _assert_actions_inside_panel(page, "static build, inline width removed")


def test_static_build_serves_the_fixed_editor_css(static_root: Path):
    """The shipped stylesheet carries the wrapping contract.

    Guards the "merged but never published" class of failure at the payload
    level: the file that static.yml uploads must itself contain the fix.
    """
    css = (static_root / "css" / "editor.css").read_text(encoding="utf-8")
    actions = re.search(r"\.block-props__actions\s*\{([^}]*)\}", css)
    assert actions, ".block-props__actions rule missing from the shipped CSS"
    assert re.search(r"flex-wrap:\s*wrap;", actions.group(1)), (
        "the published editor.css does not wrap the actions row — Pages "
        "would serve the overflowing panel even if the repo is fixed")
    assert re.search(r"\.block-props\s*\{[^}]*max-width:\s*264px;", css), (
        "the published editor.css does not cap the panel width")


@pytest.mark.skipif(not PAGES_URL, reason=(
    "live Pages check is opt-in: set BOXFRAME_PAGES_URL to run it "
    "(e.g. https://sshmakov.github.io/boxframe/editor/)"))
def test_live_pages_props_panel_actions_fit_inside_panel(
        context: BrowserContext):
    page = context.new_page()
    page.set_viewport_size({"width": DESKTOP_VIEWPORTS[0], "height": 720})
    """The same geometry contract against the deployed site.

    Catches a failed Pages deploy: the repo can be green while
    https://sshmakov.github.io/boxframe/editor/ still serves an older
    build (the deploy-pages step failed after a successful upload).
    """
    page.goto(PAGES_URL, wait_until="load")
    page.wait_for_timeout(1000)
    _select_a_block(page)

    for width in DESKTOP_VIEWPORTS:
        page.set_viewport_size({"width": width, "height": 720})
        page.wait_for_timeout(200)
        _assert_actions_inside_panel(page, f"live Pages @ {width}px")
