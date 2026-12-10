"""
Shared fixtures for e2e tests.

Provides page-state cleanup and database cleanup after each test so UI
state (open modals, filled forms) and test data never leak between tests,
plus the mobile device profiles used by the mobile smoke tests
(``test_mobile.py``).
"""

import pytest
import requests
from playwright.sync_api import Page

BASE_URL = "http://127.0.0.1:8000"

# ── Mobile profiles (Этап 0, issue #3) ───────────────────────────────
# Device names are Playwright's built-in descriptors (viewport, DPR,
# isMobile, hasTouch, UA). Landscape is the same descriptor with the
# viewport swapped — Chromium derives the CSS `orientation` media feature
# from the viewport aspect, so the swapped viewport is what the
# `@media (orientation: landscape)` rules see.
MOBILE_PROFILES = [
    {"id": "iphone13-portrait", "device": "iPhone 13", "orientation": "portrait"},
    {"id": "iphone13-landscape", "device": "iPhone 13", "orientation": "landscape"},
    {"id": "pixel7-portrait", "device": "Pixel 7", "orientation": "portrait"},
    {"id": "pixel7-landscape", "device": "Pixel 7", "orientation": "landscape"},
]


@pytest.fixture(autouse=True)
def reset_page_state(request):
    """Reset page state after each test.

    Navigates to the index page and closes any open Alpine.js dropdowns
    (e.g. the "+ New Project" form left open by a test) so subsequent
    tests start from a clean slate.

    Tests that use their own page fixture (``mobile_page``) own their
    page/context lifecycle, so the reset is skipped for them — otherwise
    this autouse fixture would pull in the plain desktop ``page`` fixture
    and open a second, unused browser context.
    """
    if "page" not in request.fixturenames:
        yield
        return
    page: Page = request.getfixturevalue("page")
    yield
    # Navigate away to reset all UI state
    page.goto(BASE_URL)
    # Close any open dropdowns / forms by pressing Escape
    page.keyboard.press("Escape")
    # Small wait for any animations to settle
    page.wait_for_timeout(200)


@pytest.fixture(autouse=True)
def cleanup_db():
    """Delete E2E test data from the database after each test.

    Calls ``DELETE /api/test/cleanup`` which removes all projects,
    layouts, and blocks whose names start with ``E2E: ``.
    """
    yield
    try:
        requests.delete(f"{BASE_URL}/api/test/cleanup", timeout=5)
    except requests.RequestException:
        # Server may not be running — skip silently
        pass


@pytest.fixture(params=MOBILE_PROFILES, ids=[p["id"] for p in MOBILE_PROFILES])
def mobile_profile(request):
    """One mobile device profile (device name + orientation)."""
    return request.param


@pytest.fixture
def mobile_page(playwright, browser, mobile_profile):
    """A page emulating the ``mobile_profile`` device (portrait/landscape).

    Uses the shared session-scoped ``browser`` from pytest-playwright
    (Chromium) and a fresh context per test, so localStorage (static
    editor) never leaks between tests. Chromium is used for every profile:
    the smoke tests assert viewport/touch-dependent CSS and layout, which
    does not require WebKit, and the CI job only installs Chromium.
    """
    name = mobile_profile["device"]
    if name not in playwright.devices:
        pytest.skip(f"Playwright device {name!r} is not available in this version")

    # `default_browser_type` is descriptor metadata, not a new_context() kwarg
    descriptor = {
        k: v for k, v in playwright.devices[name].items()
        if k != "default_browser_type"
    }
    if mobile_profile["orientation"] == "landscape":
        w, h = descriptor["viewport"]["width"], descriptor["viewport"]["height"]
        descriptor["viewport"] = {"width": max(w, h), "height": min(w, h)}

    context = browser.new_context(**descriptor)
    page = context.new_page()
    try:
        yield page
    finally:
        context.close()
