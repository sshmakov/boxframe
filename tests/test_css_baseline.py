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


# ── Mobile layout (Этап 2 — issue #5) ─────────────────────────────────
# These lock in the small-screen layout guarantees stage 2 adds, without a
# browser. Behavioural coverage lives in tests/e2e/test_mobile_layout.py.

# The mobile block is the combined media query (a landscape phone is wider
# than sm, so the phone layout is keyed on both conditions).
MOBILE_COND = r"\(max-width:\s*767px\),\s*\(max-width:\s*1023px\)\s*and\s*\(orientation:\s*landscape\)"


def _mobile_media_body() -> str:
    """The body of the combined mobile-layout ``@media`` block."""
    return _media_bodies(EDITOR_CSS, MOBILE_COND)


def test_mobile_layout_block_exists():
    """The phone layout lives in one combined media block (sm portrait +
    landscape up to a small tablet), not ad-hoc widths."""
    assert _mobile_media_body(), \
        "no combined `@media (max-width: 767px), (max-width: 1023px) and " \
        "(orientation: landscape)` block in editor.css"


def test_sidebar_is_a_bottom_sheet_on_mobile():
    """The sidebar becomes a fixed bottom sheet (overlay), not a column
    that eats the canvas, and its height is capped so the canvas keeps at
    least 60% of the viewport."""
    body = _mobile_media_body()
    sheet = re.search(r"\.editor-sidebar\s*\{([^}]*)\}", body)
    assert sheet, "no .editor-sidebar rule inside the mobile media block"
    rules = sheet.group(1)
    assert re.search(r"position:\s*fixed;", rules), \
        "the mobile sidebar must be an overlay (position: fixed)"
    assert re.search(r"bottom:\s*calc\(", rules), \
        "the mobile sidebar must sit at the bottom edge (above the keyboard)"
    assert re.search(r"max-height:\s*min\(\s*(\d+)dvh", rules), \
        "the mobile sidebar height must be capped in dvh"


def test_properties_panel_is_a_bottom_sheet_on_mobile():
    """The floating properties panel becomes a full-width bottom sheet on
    a phone: fixed, left/right 0, width auto, height capped in dvh."""
    body = _mobile_media_body()
    panel = re.search(r"\.block-props\s*\{([^}]*)\}", body)
    assert panel, "no .block-props rule inside the mobile media block"
    rules = panel.group(1)
    assert re.search(r"position:\s*fixed;", rules), \
        "the mobile properties panel must be a bottom sheet (position: fixed)"
    assert re.search(r"left:\s*0;", rules) and re.search(r"right:\s*0;", rules), \
        "the mobile properties sheet must span the full width"
    assert re.search(r"width:\s*auto;", rules), \
        "the JS panel width (264px) must not apply on a phone"
    m = re.search(r"max-height:\s*min\(\s*(\d+)dvh", rules)
    assert m, "the mobile properties sheet height must be capped in dvh"
    # 60% of the viewport must stay visible for the canvas: the sheet plus
    # the header cannot exceed 40dvh, so the cap must be ≤ 30dvh.
    assert int(m.group(1)) <= 30, \
        f"the properties sheet cap ({m.group(1)}dvh) leaves less than 60% of " \
        "the viewport for the canvas"


def test_properties_panel_body_no_fixed_400px():
    """The panel body's fixed 400px max-height is lifted on a phone (it
    exceeded the visible canvas area in a phone landscape)."""
    body = _mobile_media_body()
    m = re.search(r"\.block-props__body\s*\{([^}]*)\}", body)
    assert m, "no .block-props__body override inside the mobile media block"
    assert re.search(r"max-height:\s*none;", m.group(1)), \
        "the mobile panel body must scroll inside the sheet, not cap at 400px"


def test_modal_is_fullscreen_single_column_on_mobile():
    """The all-properties modal becomes full-screen and one-column on a
    phone, and its overlay starts catching taps (tap-to-close)."""
    body = _mobile_media_body()
    dialog = re.search(r"\.props-modal__dialog\s*\{([^}]*)\}", body)
    assert dialog, "no .props-modal__dialog rule inside the mobile media block"
    rules = dialog.group(1)
    assert re.search(r"width:\s*100%;", rules), \
        "the modal dialog must be full-width on a phone"
    assert re.search(r"max-width:\s*100vw;", rules), \
        "the modal dialog must not keep the desktop 440px/max-width cap"
    section = re.search(r"\.props-section__body\s*\{([^}]*)\}", body)
    assert section and re.search(r"grid-template-columns:\s*1fr;", section.group(1)), \
        "the modal sections must collapse to one column on a phone"
    overlay = re.search(r"\.props-modal__overlay\s*\{([^}]*)\}", body)
    assert overlay and re.search(r"pointer-events:\s*auto;", overlay.group(1)), \
        "the modal overlay must catch taps on a phone (tap-to-close)"


def test_modal_overlay_stays_click_through_on_desktop():
    """The desktop behaviour is unchanged: the overlay keeps letting the
    canvas through (live property tuning under the dimming)."""
    base = re.sub(r"@media[^{]+\{.*?\n\}", "", EDITOR_CSS, flags=re.DOTALL)
    modal = re.search(r"\.props-modal\s*\{([^}]*)\}", base)
    assert modal and re.search(r"pointer-events:\s*none;", modal.group(1)), \
        "the desktop modal container must stay pointer-transparent"


def test_compact_header_icons_on_mobile():
    """Text button labels swap for icons on a phone (the accessible name
    comes from aria-label, asserted on the markup below)."""
    body = _mobile_media_body()
    assert re.search(r"\.btn-icon\s*\{\s*display:\s*inline;", body), \
        "the icon twin must be shown on small screens"
    assert re.search(r"\.btn-label\s*\{\s*display:\s*none;", body), \
        "the text label must be hidden on small screens"
    # the base flow keeps the opposite (desktop look unchanged)
    base = re.sub(r"@media[^{]+\{.*?\n\}", "", EDITOR_CSS, flags=re.DOTALL)
    assert re.search(r"\.btn-icon\s*\{\s*display:\s*none;", base), \
        "the icon twin must stay hidden on desktop"


def test_mobile_tabs_are_touch_targets():
    """The bottom-sheet tab strip buttons reach the 44px touch target."""
    sm = _media_bodies(EDITOR_CSS, r"\(max-width:\s*767px\)")
    assert re.search(r"\.mobile-tab[^{]*\{[^}]*min-height:\s*44px;", sm), \
        ".mobile-tab lacks min-height: 44px under @media (max-width: 767px)"
    coarse = _media_bodies(EDITOR_CSS, r"\(hover:\s*none\),\s*\(pointer:\s*coarse\)")
    assert re.search(r"\.mobile-tab", coarse), \
        ".mobile-tab is not covered by the coarse-pointer 44px rule"


def test_keyboard_inset_variable_used():
    """The fixed sheets reserve room for the on-screen keyboard through
    the --kb-inset custom property (set by editor.js from visualViewport)."""
    body = _mobile_media_body()
    assert "--kb-inset" in body, \
        "the mobile sheets must offset by var(--kb-inset) (keyboard room)"
    editor_js = (STATIC / "js" / "editor.js").read_text(encoding="utf-8")
    assert "visualViewport" in editor_js, \
        "editor.js must watch visualViewport for the keyboard height"
    assert "--kb-inset" in editor_js, \
        "editor.js must publish the keyboard inset as --kb-inset"


def test_mobile_tabbar_height_is_exact_and_safe_area_free():
    """The mobile tab strip is exactly --mobile-tabbar-h tall (box-sizing
    border-box) and carries NO env(safe-area-inset-bottom) of its own: the
    safe-area inset is reserved once, by the bottom offset of the sheets
    (.editor-sidebar / .block-props / .props-modal__dialog). If the strip
    also added the inset to its own box (min-height + padding-bottom), its
    box grew 6+safe px past the 52px the sheets' bottom offset reserves —
    the strip's bottom band then poked under the properties sheet's lower
    edge and the tab row visually overlapped the properties window (the
    task bug)."""
    body = _mobile_media_body()
    tabs = re.search(r"\.mobile-tabs\s*\{([^}]*)\}", body)
    assert tabs, "no .mobile-tabs rule inside the mobile media block"
    rules = tabs.group(1)
    assert re.search(r"height:\s*var\(--mobile-tabbar-h\);", rules), \
        "the mobile tab strip must be exactly --mobile-tabbar-h tall (height:)"
    assert re.search(r"box-sizing:\s*border-box;", rules), \
        "the mobile tab strip must box-sizing: border-box so the height counts padding"
    assert "env(safe-area-inset-bottom)" not in rules, \
        "the mobile tab strip must not add its own safe-area inset (the sheets' bottom offset reserves it once)"


def test_properties_sheet_bottom_matches_tabbar_height():
    """The properties sheet's bottom offset reserves exactly the tab strip
    height (--mobile-tabbar-h) plus the keyboard inset and the safe-area
    inset — the same single source of truth as the strip's height, so the
    sheet's lower edge meets the strip's upper edge with zero overlap and
    zero gap."""
    body = _mobile_media_body()
    panel = re.search(r"\.block-props\s*\{([^}]*)\}", body)
    assert panel, "no .block-props rule inside the mobile media block"
    rules = panel.group(1)
    assert re.search(r"bottom:\s*calc\(var\(--kb-inset, 0px\) \+ var\(--mobile-tabbar-h\)", rules), \
        "the properties sheet bottom must reserve --mobile-tabbar-h (exact strip height)"
    assert "env(safe-area-inset-bottom)" in rules, \
        "the properties sheet bottom must also reserve the safe-area inset"


def test_props_modal_dialog_bottom_reserves_keyboard_and_safe_area():
    """The all-properties modal dialog on a phone rises above the on-screen
    keyboard and the home-indicator safe band: its bottom offset and its
    max-height both subtract var(--kb-inset) and env(safe-area-inset-bottom).
    Without the bottom offset the dialog stayed pinned to the layout-viewport
    bottom and its lower band hid behind the keyboard / in the safe band —
    the same 'window overlapped by the bottom UI' bug as the properties sheet."""
    body = _mobile_media_body()
    dialog = re.search(r"\.props-modal__dialog\s*\{([^}]*)\}", body)
    assert dialog, "no .props-modal__dialog rule inside the mobile media block"
    rules = dialog.group(1)
    assert re.search(r"bottom:\s*calc\(var\(--kb-inset, 0px\) \+ env\(safe-area-inset-bottom\)\);", rules), \
        "the mobile modal dialog must have a bottom offset (keyboard + safe-area)"
    assert re.search(r"max-height:\s*calc\(100dvh - 96px - var\(--kb-inset, 0px\)", rules), \
        "the mobile modal dialog max-height must subtract both kb-inset and the safe-area inset"


def test_props_modal_clears_the_tab_strip_in_portrait():
    """In portrait the all-properties window sits ABOVE the tab strip: the
    modal container's bottom offset reserves --mobile-tabbar-h (plus the
    safe-area inset), and the dialog's max-height subtracts it too, so the
    dialog's lower edge meets the strip's upper edge instead of covering it.

    This is the regression the task reports: fix #21 raised the properties
    SHEET (.block-props) above the strip but left the modal pinned to the
    viewport bottom, so the dialog (z-index 300) covered the whole
    'Palette/Elements/Properties' row — the strip was neither visible nor
    tappable under the window. The strip is the always-visible handle of the
    bottom sheets, so the window must clear it in every orientation."""
    body = _mobile_media_body()
    portrait = re.search(
        r"@media\s*\(max-width:\s*767px\)\s*and\s*\(orientation:\s*portrait\)\s*\{(.*?)\n    \}",
        body, re.DOTALL,
    )
    assert portrait, \
        "no portrait-only @media override inside the mobile block (the modal must clear the strip in portrait)"
    pbody = portrait.group(1)

    modal = re.search(r"\.props-modal\s*\{([^}]*)\}", pbody)
    assert modal, "the portrait block must override .props-modal (lift the whole container, dimming included)"
    assert re.search(r"bottom:\s*calc\(var\(--mobile-tabbar-h\)", modal.group(1)), \
        "the portrait modal container must reserve --mobile-tabbar-h so the strip stays visible and tappable"

    dialog = re.search(r"\.props-modal__dialog\s*\{([^}]*)\}", pbody)
    assert dialog, "the portrait block must override .props-modal__dialog"
    assert re.search(r"max-height:\s*calc\(100dvh - 96px - var\(--mobile-tabbar-h\)", dialog.group(1)), \
        "the portrait modal max-height must subtract --mobile-tabbar-h (the dialog must never reach the strip)"
    # the keyboard inset is still reserved on top of the strip height
    assert re.search(r"bottom:\s*var\(--kb-inset, 0px\)", dialog.group(1)), \
        "the portrait modal dialog must still rise above the keyboard (--kb-inset)"
    assert "env(safe-area-inset-bottom)" in dialog.group(1), \
        "the portrait modal max-height must still subtract the safe-area inset"


def test_props_actions_row_clears_the_tab_strip_in_portrait():
    """In portrait the properties SHEET's action row (Duplicate / Copy /
    Delete / Edit text / Properties) must stay fully visible and tappable
    ABOVE the tab strip — including at the narrow 300px width the user
    reported.

    The sheet is a flex column with a hard max-height. On a 300px portrait
    screen the five buttons wrap to three rows (~108px) and, together with
    the head (~45px), overflow the 26dvh cap (145.6px on a 560px viewport).
    With the default flex-shrink:1 the action row shrinks only to its wrap
    content, so the column overflows downward and the action row's bottom
    lands on (and under) the sticky tab strip — measured overlap −7.6px at
    300×560, −5.5px at 320×568. The fix pins the head and the action row to
    the top of the sheet (flex-shrink:0, so the body scrolls under them)
    and raises the cap to 30dvh. --kb-inset and env(safe-area-inset-bottom)
    are already reserved by the sheet's bottom offset in the combined
    mobile block. The behavioural check (rect + elementFromPoint at 300px)
    lives in tests/e2e/test_mobile_layout.py.
    """
    body = _mobile_media_body()
    # There may be more than one portrait-only @media block inside the mobile
    # block (the modal override and the sheet/action-row override) — join all
    # of them so the assertions below see every portrait rule.
    portrait_bodies = re.findall(
        r"@media\s*\(max-width:\s*767px\)\s*and\s*\(orientation:\s*portrait\)\s*\{(.*?)\n    \}",
        body, re.DOTALL,
    )
    assert portrait_bodies, \
        "no portrait-only @media override inside the mobile block (the action row must clear the strip in portrait)"
    pbody = "\n".join(portrait_bodies)

    # The action row and the head are pinned to the top of the sheet so they
    # never shrink into / under the tab strip; the body scrolls under them.
    actions = re.search(r"\.block-props__actions\s*\{([^}]*)\}", pbody)
    assert actions, "the portrait block must override .block-props__actions"
    assert re.search(r"flex-shrink:\s*0;", actions.group(1)), \
        "the portrait action row must be flex-shrink:0 (pinned above the tab strip)"

    head = re.search(r"\.block-props__head\s*\{([^}]*)\}", pbody)
    assert head, "the portrait block must override .block-props__head"
    assert re.search(r"flex-shrink:\s*0;", head.group(1)), \
        "the portrait sheet head must be flex-shrink:0 (so the body scrolls under it)"

    # The sheet cap is raised above 26dvh so head + wrapped action row + a
    # scrollable body all fit at narrow portrait widths.
    sheet = re.search(r"\.block-props\s*\{([^}]*)\}", pbody)
    assert sheet, "the portrait block must override .block-props (raise the cap)"
    m = re.search(r"max-height:\s*min\(\s*(\d+)dvh", sheet.group(1))
    assert m, "the portrait sheet cap must be expressed in dvh"
    assert int(m.group(1)) >= 30, (
        f"the portrait sheet cap must be >= 30dvh to fit head + wrapped action "
        f"row + a scrollable body at 300px (found {m.group(1)}dvh)")

    # Landscape must stay untouched: the drawer there is full-height
    # (max-height:none) and the strip is a right-side handle, so the
    # portrait-only pin must NOT leak into the landscape branch.
    landscape = re.search(
        r"@media\s*\(max-width:\s*1023px\)\s*and\s*\(orientation:\s*landscape\)\s*\{(.*?)\n\}",
        EDITOR_CSS, re.DOTALL,
    )
    assert landscape, "no landscape @media block (the drawer geometry must stay as-is)"
    assert not re.search(r"\.block-props__actions\s*\{[^}]*flex-shrink:\s*0", landscape.group(1)), \
        "the landscape drawer must keep the default action-row flex-shrink (fix is portrait-only)"


def test_props_action_row_is_a_compact_single_row_in_portrait():
    """In portrait the properties sheet's action row is a single compact
    row (nowrap + ellipsized buttons), so it cannot eat the sheet's whole
    height and leave the scrollable body shorter than one property control.

    This is the third iteration of the mobile overlay chain. Fix #24 pinned
    the head and the action row to the top of the sheet (flex-shrink:0) and
    capped the sheet at 30dvh — that saved the row from the tab strip but
    turned it into the sheet's height hog: at 300px the five buttons wrapped
    to ~108px, the head costs ~36px, so the 168px cap left the body 22.8px
    of client height while a labelled select control (the Arrows end-cap
    picker of a line block) is 48px tall. The body was scrollable in
    principle but the last control could never be scrolled fully into the
    visible band — its centre stayed under the pinned action row, so the
    end-cap select was unreachable (elementFromPoint -> block-props__actions).

    The invariant: the portrait action row must not wrap (nowrap) and its
    buttons must be able to shrink inside it (min-width:0 + ellipsis) — the
    row keeps flex-shrink:0 (the #24 pin), only the buttons give. The
    landscape branch must keep the wrapping row (the drawer is full-height,
    nothing to compact). Behavioural coverage (rect + elementFromPoint on
    the end-cap select after scrolling the body to its end) lives in
    tests/e2e/test_mobile_layout.py.
    """
    body = _mobile_media_body()
    portrait_bodies = re.findall(
        r"@media\s*\(max-width:\s*767px\)\s*and\s*\(orientation:\s*portrait\)\s*\{(.*?)\n    \}",
        body, re.DOTALL,
    )
    assert portrait_bodies, \
        "no portrait-only @media override inside the mobile block"
    pbody = "\n".join(portrait_bodies)

    actions = re.search(r"\.block-props__actions\s*\{([^}]*)\}", pbody)
    assert actions, "the portrait block must override .block-props__actions"
    assert re.search(r"flex-wrap:\s*nowrap;", actions.group(1)), (
        "the portrait action row must be a single row (flex-wrap:nowrap): a "
        "wrapped row (measured 108px at 300px) leaves the sheet body shorter "
        "than one property control, so the last control is unreachable")
    # The #24 pin must survive: the row itself never shrinks into the strip.
    assert re.search(r"flex-shrink:\s*0;", actions.group(1)), \
        "the portrait action row must stay flex-shrink:0 (the #24 invariant)"

    btn = re.search(r"\.block-props__actions\s+\.action-btn\s*\{([^}]*)\}", pbody)
    assert btn, ("the portrait block must override the action-row buttons "
                 "(they have to shrink inside the single row)")
    assert re.search(r"min-width:\s*0;", btn.group(1)), (
        "the portrait action buttons must have min-width:0 (otherwise they "
        "cannot shrink and the single row overflows the panel)")
    assert re.search(r"text-overflow:\s*ellipsis;", btn.group(1)), (
        "the portrait action buttons must ellipsize their label (the row must "
        "not scroll sideways and leave a button hanging past the panel edge)")

    # Landscape keeps the wrapping row (the drawer is full-height).
    landscape = re.search(
        r"@media\s*\(max-width:\s*1023px\)\s*and\s*\(orientation:\s*landscape\)\s*\{(.*?)\n\}",
        EDITOR_CSS, re.DOTALL,
    )
    assert landscape, "no landscape @media block (the drawer geometry must stay as-is)"
    assert not re.search(r"\.block-props__actions\s*\{[^}]*flex-wrap:\s*nowrap", landscape.group(1)), \
        "the landscape drawer must keep the wrapping action row (the compact row is portrait-only)"


def test_props_sheet_height_model_is_expressed_with_variables():
    """The portrait properties sheet's height budget is expressed as named
    custom properties (a single explicit model), not scattered magic numbers.

    This is the unifying refactor that closes the class of bugs "the
    properties content overlaps the sticky tab strip / does not fit the
    screen" in one pass. The sheet is a flex column: a fixed non-shrinking
    head (--props-head-h) and a fixed non-shrinking single-row action strip
    (--props-actions-h), and a body that gets the remainder and scrolls with
    scroll-padding-bottom = --props-body-pad so the last control always
    lands ABOVE the tab strip. The cap is min(30dvh, --props-sheet-max-h):
    30dvh keeps the canvas >= 60% (criterion #5), --props-sheet-max-h is the
    absolute ceiling on tall screens.

    The refactor MUST NOT change the measured heights (verified by the e2e
    rect measurements before/after) and MUST NOT weaken #21/#22/#24/#25:
    the action row keeps flex-shrink:0 (never flex-shrink:1 back) and the
    portrait row keeps flex-wrap:nowrap (never wrap back)."""
    # The budget variables are declared on :root with concrete values.
    # (There are several :root blocks; join them so the model block is seen.)
    roots = "\n".join(m.group(1) for m in re.finditer(r":root\s*\{([^}]*)\}", EDITOR_CSS))
    for var in ("--props-head-h", "--props-actions-h",
                "--props-min-control-h", "--props-body-pad",
                "--props-sheet-max-h"):
        assert re.search(rf"{var}\s*:\s*\d+px;", roots), \
            f":root must declare {var} as a concrete px value (the height model)"

    body = _mobile_media_body()
    portrait_bodies = re.findall(
        r"@media\s*\(max-width:\s*767px\)\s*and\s*\(orientation:\s*portrait\)\s*\{(.*?)\n    \}",
        body, re.DOTALL,
    )
    assert portrait_bodies, "no portrait-only @media override inside the mobile block"
    pbody = "\n".join(portrait_bodies)

    # The cap references the model variable (not a bare 280px literal).
    sheet = re.search(r"\.block-props\s*\{([^}]*)\}", pbody)
    assert sheet, "the portrait block must override .block-props"
    assert re.search(r"max-height:\s*min\(\s*30dvh,\s*var\(--props-sheet-max-h\)\s*\);",
                     sheet.group(1)), \
        "the portrait sheet cap must be min(30dvh, var(--props-sheet-max-h))"

    # The body scroll-padding is the model variable (not a bare 8px literal).
    body_rule = re.search(r"\.block-props__body\s*\{([^}]*)\}", pbody)
    assert body_rule, "the portrait block must override .block-props__body"
    assert re.search(r"scroll-padding-bottom:\s*var\(--props-body-pad\);",
                     body_rule.group(1)), \
        "the portrait body scroll-padding-bottom must use var(--props-body-pad)"

    # The #24/#25 pins survive the refactor (no flex-shrink:1 / wrap back).
    actions = re.search(r"\.block-props__actions\s*\{([^}]*)\}", pbody)
    assert actions and re.search(r"flex-shrink:\s*0;", actions.group(1)), \
        "#24 invariant: the portrait action row must keep flex-shrink:0"
    assert actions and re.search(r"flex-wrap:\s*nowrap;", actions.group(1)), \
        "#25 invariant: the portrait action row must keep flex-wrap:nowrap"


def test_editor_markup_has_mobile_sheets_and_labels():
    """Both entry templates carry the tab strip, the icon/label twins and
    the aria-labels that make the icon-only header accessible."""
    for path in (TEMPLATES / "pages" / "editor.html",
                 STATIC / "editor" / "index.html"):
        html = path.read_text(encoding="utf-8")
        assert 'class="mobile-tabs"' in html, f"{path.name}: no mobile tab strip"
        for tab in ("mobile-tab--palette", "mobile-tab--elements",
                    "mobile-tab--props"):
            assert tab in html, f"{path.name}: missing the {tab} tab"
        for cls in ("btn-icon", "btn-label"):
            assert cls in html, f"{path.name}: missing the .{cls} twin"
        # the icon-only header keeps an accessible name
        for label in ('aria-label="Import"', 'aria-label="Export"',
                      'aria-label="Copy layout as text"',
                      'aria-label="Clear layout"'):
            assert label in html, f"{path.name}: missing {label}"
        # the sheet classes drive the CSS (the root element is reactive)
        assert ':class="sheetClasses"' in html, \
            f"{path.name}: the editor root is not bound to sheetClasses"
        # the modal overlay closes the modal on a phone
        assert '@click="closePropsModal()"' in html, \
            f"{path.name}: the modal overlay is not tap-to-close"


# ── Properties panel actions row (regression: the "⚙ Properties" button
#    overflowed the panel box) ─────────────────────────────────────────
# The floating panel has a fixed width (propsPanelStyle emits
# width:264px) and the actions row holds five buttons. Without wrapping
# the row overflowed its box and the last button ("⚙ Properties") hung
# outside the panel's right border. These lock the wrapping contract in
# the shipped CSS; the behavioural check lives in
# tests/e2e/test_editor.py::test_props_panel_actions_fit_inside_panel.

def test_props_actions_row_wraps():
    """`.block-props__actions` is a wrapping flex row."""
    block = re.search(r"\.block-props__actions\s*\{([^}]*)\}", EDITOR_CSS).group(1)
    assert re.search(r"display:\s*flex;", block), \
        ".block-props__actions must be a flex row"
    assert re.search(r"flex-wrap:\s*wrap;", block), \
        ".block-props__actions must wrap (a fixed-width panel cannot fit " \
        "every action button on one line — the last one would overflow)"


def test_action_buttons_keep_labels_on_one_line():
    """`.action-btn` never breaks its label mid-word (wrap happens between
    buttons, never inside one — a wrapped label would change the touch
    target geometry)."""
    bodies = _rule_bodies_for(EDITOR_CSS, ".action-btn")
    assert bodies, "no .action-btn rule"
    assert any(re.search(r"white-space:\s*nowrap;", b) for b in bodies), \
        ".action-btn must set white-space: nowrap"


def test_props_panel_has_a_css_width_cap():
    """The floating panel is bounded by CSS, not only by the inline width.

    Wrapping only happens when the panel box is actually constrained: a
    shrink-to-fit absolutely positioned panel grows to its content, so the
    actions row never wraps and the last button hangs outside the panel.
    The inline `width:264px` from propsPanelStyle is the only thing that
    bounded the panel, and it is emitted by JS — the CSS must carry the
    same cap on its own so the layout survives a JS/style regression (and
    a stale published build, which is how the PR #18 fix stayed invisible
    on GitHub Pages).
    """
    block = re.search(r"\.block-props\s*\{([^}]*)\}", EDITOR_CSS).group(1)
    m = re.search(r"max-width:\s*(\d+)px;", block)
    assert m, ".block-props must cap its width in CSS (max-width: <n>px)"
    cap = int(m.group(1))

    # The cap must match the width propsPanelStyle positions the panel at
    # (panelW in editor.js) — a diverging pair would clip the panel or let
    # it float wider than the placement logic assumes.
    editor_js = (STATIC / "js" / "editor.js").read_text(encoding="utf-8")
    js = re.search(r"const panelW\s*=\s*(\d+);", editor_js)
    assert js, "propsPanelStyle must define panelW in editor.js"
    assert cap == int(js.group(1)), (
        f"CSS max-width ({cap}px) must equal panelW in propsPanelStyle "
        f"({js.group(1)}px)")


def test_props_panel_width_cap_is_lifted_for_sheets_and_drawers():
    """The mobile bottom sheet and the landscape drawer size the panel
    themselves (full width / 38vw) — the desktop 264px cap must be lifted
    there, otherwise the cap would shrink those layouts."""
    bodies = _rule_bodies_for(EDITOR_CSS, ".block-props")
    assert bodies, "no .block-props rule"
    lifted = [b for b in bodies if re.search(r"max-width:\s*none;", b)]
    # one for the phone bottom sheet, one for the landscape drawer
    assert len(lifted) >= 2, (
        f"expected the mobile sheet and the landscape drawer to lift the "
        f"desktop width cap (max-width: none); found {len(lifted)} such "
        f"rule(s) out of {len(bodies)} .block-props rules")


def test_static_pages_payload_is_self_contained():
    """Everything the published Pages payload references must live inside
    the uploaded folder.

    static.yml uploads `boxframe/static` as the whole site, so a reference
    escaping that folder (an absolute path, a repo-root asset, a missing
    file) silently ships a broken editor — the same class of failure as
    the empty-payload deploy that produced no `github-pages` artifact at
    all. This walks the entry page's local references and asserts each one
    resolves inside boxframe/static.
    """
    entry = STATIC / "editor" / "index.html"
    html = entry.read_text(encoding="utf-8")

    refs = re.findall(r'(?:href|src)\s*=\s*"([^"]+)"', html)
    local = [r for r in refs
             if not re.match(r"^(https?:|data:|mailto:|#|javascript:)", r)]
    assert local, f"{entry.name} unexpectedly references no local asset"

    missing = []
    for ref in local:
        target = (entry.parent / ref.split("?")[0].split("#")[0]).resolve()
        try:
            target.relative_to(STATIC.resolve())
        except ValueError:
            missing.append(f"{ref} (escapes boxframe/static)")
            continue
        if not target.exists():
            missing.append(f"{ref} (missing)")
    assert not missing, (
        "the Pages payload is not self-contained: " + ", ".join(missing))


def test_templates_markup_stays_in_sync():
    """The two editor entry points must keep the same body markup (the
    shared editor.js/properties.js contract): the sidebar, canvas, panel
    and modal blocks are byte-identical."""
    web = (TEMPLATES / "pages" / "editor.html").read_text(encoding="utf-8")
    static = (STATIC / "editor" / "index.html").read_text(encoding="utf-8")

    def body_of(html: str) -> str:
        start = html.index('<div class="editor-body">')
        end = html.index('<!-- All-properties modal')
        return html[start:end]

    assert body_of(web) == body_of(static), \
        "the editor-body markup diverged between editor.html and index.html"


# ── Canvas web-font (box-drawing coverage on mobile) ──────────────────

def test_canvas_webfont_is_declared_and_applied():
    """The pseudo-graphic canvas uses the JetBrains Mono web-font so the
    box-drawing (U+2500–U+257F) and block-element (U+2580–U+259F) glyphs
    render as continuous lines on mobile browsers whose system monospace
    lacks those ranges.

    Locks in: an @font-face for the family, the canvas selector pulling it
    in, and the FULL (not subset) woff2 + its OFL licence being shipped in
    static/.
    """
    # @font-face declares the family and points at the shipped font file
    face = re.search(r"@font-face\s*\{([^}]*)\}", EDITOR_CSS)
    assert face, "no @font-face in editor.css"
    body = face.group(1)
    assert re.search(r"font-family:\s*['\"]?JetBrains Mono", body), \
        "@font-face must declare the 'JetBrains Mono' family"
    assert "JetBrainsMono-Regular.woff2" in body, \
        "@font-face must reference the full JetBrainsMono-Regular.woff2"
    assert "subset" not in body, \
        "@font-face must not point at a subset build (Cyrillic/arrows " \
        "would fall back per-character to the system monospace)"
    assert "format(\"woff2\")" in body or "format('woff2')" in body, \
        "@font-face must declare the woff2 format"
    # font-display: swap keeps the canvas readable while the font loads
    assert "font-display: swap" in body, "@font-face must use font-display: swap"

    # the canvas layer actually pulls the family in (via the --font-canvas
    # custom property declared on :root)
    root = re.search(r":root\s*\{([^}]*)\}", EDITOR_CSS).group(1)
    assert re.search(r"--font-canvas:\s*['\"]?JetBrains Mono", root), \
        ":root must define --font-canvas starting with 'JetBrains Mono'"
    canvas = re.search(r"\.canvas-container \.ascii-art\s*\{([^}]*)\}",
                       EDITOR_CSS).group(1)
    assert "var(--font-canvas)" in canvas, \
        ".ascii-art must use var(--font-canvas)"

    # the full font file and its licence are shipped
    fonts = STATIC / "fonts"
    woff2 = fonts / "JetBrainsMono-Regular.woff2"
    assert woff2.is_file() and woff2.stat().st_size > 0, \
        "the full JetBrainsMono-Regular.woff2 must be present in static/fonts/"
    # A full JetBrains Mono woff2 is ~68 KB; the old ASCII+box-drawing
    # subset was ~6.6 KB. The size floor catches an accidental revert to a
    # narrow subset without needing a font parser in the test deps.
    assert woff2.stat().st_size > 40_000, \
        "the shipped woff2 looks like a subset (too small): the full font " \
        "is required so Cyrillic and arrow glyphs resolve from JetBrains " \
        "Mono instead of a per-character fallback"
    assert (fonts / "LICENSE.txt").is_file(), \
        "the font licence (SIL OFL 1.1) must ship in static/fonts/"
    lic = (fonts / "LICENSE.txt").read_text(encoding="utf-8")
    assert "SIL OPEN FONT LICENSE" in lic, \
        "static/fonts/LICENSE.txt must carry the SIL OFL text"

    # the relative url resolves identically from both entry points:
    # web (/static/css/ -> /static/fonts/) and static (../css -> ../fonts)
    assert "../fonts/JetBrainsMono-Regular.woff2" in EDITOR_CSS, \
        "@font-face must use a relative ../fonts/ url (works from web and file://)"


def test_canvas_font_glyph_coverage():
    """The shipped JetBrains Mono woff2 must actually contain the glyphs
    the canvas draws — the browser-free equivalent of
    ``document.fonts.check('12px "JetBrains Mono"', '─')`` and ``'А'``.

    The old subset covered only ASCII + box-drawing, so Cyrillic labels and
    arrows silently fell back per-character to the system monospace (the
    "font didn't change" symptom). This reads the cmap of the shipped file
    and asserts coverage of the ranges the editor relies on.
    """
    from fontTools.ttLib import TTFont

    woff2 = STATIC / "fonts" / "JetBrainsMono-Regular.woff2"
    cmap = TTFont(woff2).getBestCmap()

    # representative glyphs the canvas/labels draw (not just range bounds)
    required = (
        "─│┌┐└┘├┤┬┴┼"          # box drawing (solid + junctions)
        "═║╔╗╚╝╠╣╦╩╬"          # double-line style
        "┄┆┈┊"                  # dashed / dotted styles
        "█▀▄▌▐░▒▓"              # block elements (fill)
        "АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ"  # Cyrillic uppercase
        "абвгдеёжзийклмнопрстуфхцчшщъыьэюя"  # Cyrillic lowercase
        "→←↑↓"                  # arrows
        "—–…•«»"                # general punctuation
    )
    missing = sorted({f"U+{ord(c):04X} ({c})" for c in required
                      if ord(c) not in cmap})
    assert not missing, (
        "the shipped JetBrains Mono woff2 is missing glyphs the canvas "
        f"draws — they would fall back to the system monospace: {missing}"
    )

    # full box-drawing and block-element blocks (the renderer's core set)
    for start, end, label in ((0x2500, 0x257F, "box drawing"),
                              (0x2580, 0x259F, "block elements")):
        gaps = [cp for cp in range(start, end + 1) if cp not in cmap]
        assert not gaps, f"{label} block U+{start:04X}–U+{end:04X} incomplete: {gaps}"
