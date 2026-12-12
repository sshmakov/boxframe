"""Guard test for the offline-HTMX e2e fixture (flaky-cause fix).

The e2e suite serves a pinned HTMX build (``tests/e2e/vendor/htmx-<ver>.min.js``)
instead of the unpkg CDN referenced in ``base.html`` (see ``conftest.htmx_offline``).
This keeps the tests network-independent, but the pinned file must stay in sync
with the version the app actually loads: if someone bumps the CDN tag in
``base.html`` and forgets the vendor file, the fixture would silently serve a
different HTMX than production. These tests fail loudly in that case.

They are pure (no browser): they only read the template and the vendor file.
"""

import pathlib
import re

import pytest

from .conftest import HTMX_LOCAL_PATH, HTMX_VERSION

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
BASE_TEMPLATE = REPO_ROOT / "boxframe" / "templates" / "pages" / "base.html"


def _cdn_htmx_version() -> str:
    """The HTMX version pinned in base.html's unpkg <script> tag."""
    text = BASE_TEMPLATE.read_text(encoding="utf-8")
    m = re.search(r"unpkg\.com/htmx\.org@([0-9][0-9.]*)", text)
    if not m:
        pytest.fail("base.html no longer loads HTMX from unpkg — "
                    "update the e2e offline fixture (conftest.htmx_offline)")
    return m.group(1)


def test_vendor_htmx_matches_base_template():
    """The vendored HTMX file version equals the CDN version in base.html."""
    assert _cdn_htmx_version() == HTMX_VERSION, (
        f"base.html pins HTMX {_cdn_htmx_version()} but the e2e vendor fixture "
        f"serves {HTMX_VERSION}; re-vendor tests/e2e/vendor/htmx-<ver>.min.js")


def test_vendor_htmx_file_present_and_nontrivial():
    """The pinned vendor file exists and is a real build (not a stub)."""
    assert HTMX_LOCAL_PATH.is_file(), f"missing {HTMX_LOCAL_PATH}"
    data = HTMX_LOCAL_PATH.read_bytes()
    assert len(data) > 10_000, "vendored htmx looks truncated"
    assert b"htmx" in data[:2000], "vendored htmx does not look like HTMX"
