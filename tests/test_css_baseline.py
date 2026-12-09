"""
CSS baseline tests (Этап 0 — фиксация baseline, issue #3).

These lock in the mobile-friendliness guarantees that the later roadmap
stages (#4–#7) must not regress, without needing a browser:

  * viewport units use ``dvh`` with a ``vh`` fallback (URL-bar safe);
  * ``env(safe-area-inset-*)`` is applied to the headers;
  * the responsive breakpoint system (xs ≤480, sm ≤767, md 768–1023)
    replaces the single 800px media query;
  * every entry page carries a responsive viewport meta with
    ``viewport-fit=cover`` and without ``user-scalable=no``.

The checks are textual on the shipped CSS/HTML — deliberately simple and
robust, matching the "fix the baseline" scope (behavioural coverage lives
in tests/e2e/test_mobile.py).
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "boxframe" / "static"
TEMPLATES = ROOT / "boxframe" / "templates"

EDITOR_CSS = (STATIC / "css" / "editor.css").read_text(encoding="utf-8")
STYLE_CSS = (STATIC / "css" / "style.css").read_text(encoding="utf-8")

# Entry points that must carry the responsive viewport meta.
ENTRY_HTML = [
    STATIC / "editor" / "index.html",
    STATIC / "index.html",
    TEMPLATES / "pages" / "base.html",
    ROOT / "index.html",  # GitHub Pages redirect entry
]


def _pairs(css: str, prop: str) -> list[str]:
    """All declared values of ``prop`` across the stylesheet."""
    return re.findall(rf"{prop}\s*:\s*([^;]+);", css)


# ── dvh with vh fallback ──────────────────────────────────────────────

def test_editor_root_uses_dvh_with_vh_fallback():
    """`.editor-root` declares height:100vh then height:100dvh (fallback pair)."""
    block = re.search(r"\.editor-root\s*\{([^}]*)\}", EDITOR_CSS).group(1)
    assert "height: 100vh;" in block
    assert "height: 100dvh;" in block
    # the dvh declaration must come after the vh one (later wins where both
    # are understood)
    assert block.index("100dvh") > block.index("100vh")


def test_body_min_height_uses_dvh_with_vh_fallback():
    """`body` declares min-height:100vh then min-height:100dvh."""
    block = re.search(r"\bbody\s*\{([^}]*)\}", STYLE_CSS).group(1)
    assert "min-height: 100vh;" in block
    assert "min-height: 100dvh;" in block
    assert block.index("100dvh") > block.index("100vh")


def test_props_modal_max_height_uses_dvh_with_vh_fallback():
    """The properties modal caps its height with dvh over a vh fallback."""
    block = re.search(r"\.props-modal__dialog\s*\{([^}]*)\}", EDITOR_CSS).group(1)
    assert "calc(100vh - 64px)" in block
    assert "calc(100dvh - 64px)" in block
    assert block.index("100dvh") > block.index("100vh")


def test_no_bare_100vh_without_dvh_pair():
    """Every 100vh height in the two stylesheets is followed by a 100dvh.

    Guards against a new bare 100vh slipping in without its fallback.
    """
    for css, name in ((EDITOR_CSS, "editor.css"), (STYLE_CSS, "style.css")):
        for m in re.finditer(r"(height|min-height|max-height)\s*:\s*[^;]*100vh[^;]*;", css):
            prop = m.group(1)
            tail = css[m.end():m.end() + 160]
            # the next declaration for the same property must be the dvh pair
            nxt = re.search(rf"\b{prop}\s*:\s*[^;]*100dvh[^;]*;", tail)
            assert nxt, f"{name}: 100vh at offset {m.start()} has no 100dvh fallback"


# ── safe-area insets ──────────────────────────────────────────────────

def test_editor_header_has_safe_area_padding():
    """`.editor-header` pads with env(safe-area-inset-*)."""
    block = re.search(r"\.editor-header\s*\{([^}]*)\}", EDITOR_CSS).group(1)
    for side in ("top", "right", "bottom", "left"):
        assert f"env(safe-area-inset-{side})" in block, f"missing inset-{side}"


def test_page_header_has_safe_area_padding():
    """`.header` (base.html) pads with env(safe-area-inset-*)."""
    block = re.search(r"\.header\s*\{([^}]*)\}", STYLE_CSS).group(1)
    for side in ("top", "right", "bottom", "left"):
        assert f"env(safe-area-inset-{side})" in block, f"missing inset-{side}"


# ── breakpoint system ─────────────────────────────────────────────────

def test_single_800px_breakpoint_is_gone():
    """The old single `@media (max-width: 800px)` is no longer used."""
    assert not re.search(r"@media[^{]*max-width:\s*800px", EDITOR_CSS)
    assert not re.search(r"@media[^{]*max-width:\s*800px", STYLE_CSS)


def test_breakpoint_system_present():
    """The xs/sm/md breakpoints (480 / 767 / 768–1023) are defined."""
    for css, name in ((EDITOR_CSS, "editor.css"), (STYLE_CSS, "style.css")):
        media = re.findall(r"@media[^{]+", css)
        joined = " ".join(media)
        assert re.search(r"max-width:\s*480px", joined), f"{name}: missing xs (≤480)"
        assert re.search(r"max-width:\s*767px", joined), f"{name}: missing sm (≤767)"
        assert re.search(r"min-width:\s*768px", joined) and \
               re.search(r"max-width:\s*1023px", joined), f"{name}: missing md (768–1023)"


def test_editor_sm_breakpoint_stacks_sidebar():
    """The sidebar stack layout now lives under sm (≤767), not 800px."""
    sm = re.search(
        r"@media \(max-width: 767px\)\s*\{(.*?editor-body.*?)\}\s*\}",
        EDITOR_CSS, re.DOTALL,
    )
    assert sm, "no `@media (max-width: 767px)` block stacking .editor-body"


def test_landscape_media_query_present():
    """At least one orientation-aware rule exists for mobile landscape."""
    assert re.search(r"@media[^{]*orientation:\s*landscape", EDITOR_CSS)


# ── viewport meta ─────────────────────────────────────────────────────

def test_entry_pages_have_responsive_viewport_meta():
    """Each entry page sets a responsive viewport with cover and no zoom lock."""
    for path in ENTRY_HTML:
        html = path.read_text(encoding="utf-8")
        m = re.search(
            r"<meta[^>]*name=[\"']viewport[\"'][^>]*content=[\"']([^\"']+)[\"']",
            html,
        )
        assert m, f"{path.name}: no viewport meta"
        content = m.group(1)
        assert "width=device-width" in content, f"{path.name}: not responsive"
        assert "user-scalable=no" not in content.replace(" ", ""), \
            f"{path.name}: zoom disabled"
        assert "viewport-fit=cover" in content, f"{path.name}: missing viewport-fit=cover"


def test_redirect_entry_pages_use_dvh_pair():
    """The GitHub Pages redirect pages cap their height with dvh over vh."""
    for path in (STATIC / "index.html", ROOT / "index.html"):
        html = path.read_text(encoding="utf-8")
        assert "height: 100vh;" in html and "height: 100dvh;" in html, \
            f"{path.name}: missing the 100vh/100dvh fallback pair"


# ── Touch input (Этап 1 — issue #4) ───────────────────────────────────
# These lock in the touch-input guarantees stage 1 adds, without a
# browser. Behavioural coverage lives in tests/e2e/test_touch.py.

def _media_bodies(css: str, condition: str) -> str:
    """Concatenate the bodies of every ``@media`` block matching
    ``condition``.

    The nested rule blocks are indented, so the outer ``}`` is the first
    one at column zero — that is where the non-greedy body ends.
    """
    bodies = [
        m.group(1) for m in re.finditer(
            rf"@media\s*{condition}\s*\{{(.*?)\n\}}", css, re.DOTALL)
    ]
    return "\n".join(bodies)


def _hover_media_blocks(css: str) -> str:
    """Concatenate the bodies of every ``@media (hover: hover)`` block."""
    return _media_bodies(css, r"\(hover:\s*hover\)")


def _rule_bodies_for(css: str, selector: str) -> list[str]:
    """Bodies of every rule whose selector list contains ``selector``.

    Handles grouped selectors (``.a::before, .b::before { … }``), which a
    plain ``selector {`` search would miss.
    """
    out = []
    for m in re.finditer(r"([^{}]+)\{([^{}]*)\}", css):
        sel_group = m.group(1)
        # split the comma-separated selector list, ignoring comments
        sels = [s.strip() for s in re.sub(r"/\*.*?\*/", "", sel_group,
                                          flags=re.DOTALL).split(",")]
        if any(s.endswith(selector) or s == selector for s in sels):
            out.append(m.group(2))
    return out


def test_canvas_has_touch_action():
    """The canvas is a touch scroller at rest and locks during a drag."""
    block = re.search(r"\.canvas-container\s*\{([^}]*)\}", EDITOR_CSS).group(1)
    assert re.search(r"touch-action:\s*pan-x pan-y;", block), \
        "canvas-container must keep pan-x pan-y at rest"
    interacting = re.search(
        r"\.canvas-container\.is-interacting\s*\{([^}]*)\}", EDITOR_CSS)
    assert interacting, "no .canvas-container.is-interacting rule"
    assert re.search(r"touch-action:\s*none;", interacting.group(1)), \
        "is-interacting must set touch-action: none"


def test_canvas_handles_disable_browser_gestures():
    """The block overlays and the resize / selection / grid handles opt out
    of browser gestures (touch-action is not inherited)."""
    for sel in (".block-preview", ".resize-handle", ".sel-resize",
                ".grid-handle--v", ".grid-handle--h"):
        block = re.search(re.escape(sel) + r"\s*\{([^}]*)\}", EDITOR_CSS)
        assert block, f"missing rule for {sel}"
        assert re.search(r"touch-action:\s*none;", block.group(1)), \
            f"{sel} must set touch-action: none"


def test_hover_affordances_are_gated():
    """Hover-only styling lives inside ``@media (hover: hover)`` so a touch
    device never shows a sticky hover state after a tap (issue #4)."""
    hover = _hover_media_blocks(EDITOR_CSS)
    for sel in (".palette-btn:hover", ".block-item:hover",
                ".order-btn:hover", ".sel-resize:hover",
                ".block-props__close:hover", ".props-modal__close:hover",
                ".action-btn:hover", ".style-btn:hover",
                ".block-preview:hover .resize-handle"):
        assert sel in hover, f"{sel} not found inside a @media (hover: hover) block"
    # the base flow must NOT carry these hover rules any more
    base = re.sub(r"@media\s*\(hover:\s*hover\)\s*\{.*?\n\}", "", EDITOR_CSS,
                  flags=re.DOTALL)
    for sel in (".palette-btn:hover", ".block-item:hover"):
        assert sel not in base, f"{sel} still present outside @media (hover: hover)"


def test_small_controls_have_44px_hit_zones():
    """The tiny controls get an invisible 44px hit-zone pseudo-element."""
    for sel in (".order-btn", ".delete-block", ".block-props__close",
                ".props-modal__close", ".resize-handle", ".sel-resize"):
        bodies = _rule_bodies_for(EDITOR_CSS, sel + "::before")
        assert bodies, f"missing ::before hit-zone for {sel}"
        assert any(re.search(r"width:\s*44px;", b) and
                   re.search(r"height:\s*44px;", b) for b in bodies), \
            f"{sel}::before hit-zone is not 44x44"


def test_touch_targets_min_height_on_small_screens():
    """Palette / header / action buttons reach 44px min-height under sm."""
    sm = _media_bodies(EDITOR_CSS, r"\(max-width:\s*767px\)")
    for sel in (".palette-btn", ".btn-sm", ".action-btn", ".style-btn"):
        assert re.search(re.escape(sel) + r"[^{]*\{[^}]*min-height:\s*44px;", sm), \
            f"{sel} lacks min-height: 44px under @media (max-width: 767px)"


def test_input_fields_16px_on_small_screens():
    """Editor fields reach font-size 16px under sm (iOS auto-zoom guard)."""
    sm = _media_bodies(EDITOR_CSS, r"\(max-width:\s*767px\)")
    assert re.search(r"\.prop input[^{]*\{[^}]*font-size:\s*16px;", sm), \
        "editor fields must be font-size: 16px under sm"
    # the inline content editor textarea too
    assert "block-edit-overlay textarea" in sm, \
        "the inline editor textarea is not covered by the 16px rule"


def test_page_fields_16px_and_targets_on_small_screens():
    """style.css: page inputs are 16px and buttons reach 44px under sm."""
    sm = _media_bodies(STYLE_CSS, r"\(max-width:\s*767px\)")
    assert re.search(r"font-size:\s*16px;", sm), \
        "page inputs must be font-size: 16px under sm"
    assert re.search(r"\.btn,[^{]*\{[^}]*min-height:\s*44px;", sm), \
        "page buttons must reach min-height: 44px under sm"


def test_element_list_rows_use_pointer_events_not_hover():
    """The elements-tree rows drive the canvas highlight through Pointer
    Events, not ``@mouseenter``/``@mouseleave`` (issue #4): a tap on a
    touch device must not leave a sticky highlight behind."""
    for path in (TEMPLATES / "pages" / "editor.html",
                 STATIC / "editor" / "index.html"):
        html = path.read_text(encoding="utf-8")
        assert "@mouseenter" not in html and "@mouseleave" not in html, \
            f"{path.name}: the rows still bind Alpine hover handlers"
        for attr in ("@pointerenter", "@pointerleave", "@pointerdown"):
            assert attr in html, f"{path.name}: missing {attr} on the rows"


def test_layout_checkbox_touch_target_on_small_screens():
    """The label wrapping a layout checkbox is a 44px touch target on
    sm (issue #4: every interactive element ≥ 44x44)."""
    sm = _media_bodies(STYLE_CSS, r"\(max-width:\s*767px\)")
    block = re.search(r"\.layout-checkbox\s*\{([^}]*)\}", sm)
    assert block, "no .layout-checkbox rule under @media (max-width: 767px)"
    body = block.group(1)
    assert re.search(r"min-height:\s*44px;", body) and \
        re.search(r"min-width:\s*44px;", body), \
        "the layout-checkbox label must be a 44x44 touch target under sm"


def test_number_property_inputs_have_inputmode():
    """Numeric property inputs request a numeric keypad (properties.js)."""
    props_js = (STATIC / "js" / "core" / "properties.js").read_text(encoding="utf-8")
    num_input = re.search(r"<input type=\"number\"[^>]*>", props_js, re.DOTALL)
    assert num_input, "no number input found in properties.js"
    assert "inputmode=\"numeric\"" in num_input.group(0), \
        "number input must set inputmode=\"numeric\""
