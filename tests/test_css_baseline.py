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
