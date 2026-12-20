"""시작 스플래시(assets/web/splash.html)를 Playwright의 Chromium으로 띄워서,
사용량 팝업과 같은 유리 바탕·번역이 적용되는지 확인한다.

Chromium이 필요하다: playwright install chromium
"""

import json
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

SPLASH_PAGE = Path(__file__).parent.parent / "usage_widget" / "assets" / "web" / "splash.html"


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        browser = p.chromium.launch()
        yield browser
        browser.close()


def _open(browser, data):
    page = browser.new_page(viewport={"width": 260, "height": 220})
    page.add_init_script(
        f"window.pywebview = {{ api: {{ get_language: async () => ({json.dumps(data)}) }} }};"
    )
    page.goto(SPLASH_PAGE.as_uri())
    page.evaluate("window.dispatchEvent(new Event('pywebviewready'))")
    page.wait_for_function("document.documentElement.dataset.themeReady === '1'")
    return page


@pytest.mark.parametrize("service", ["claude", "codex", "none"])
def test_splash_always_shows_app_name(browser, monkeypatch, service):
    from usage_widget import webui

    monkeypatch.setattr(webui.runtime, "multi_service", lambda: True)
    monkeypatch.setattr(webui.runtime, "service", service)
    monkeypatch.setattr(webui.Config, "load", lambda: webui.Config())
    monkeypatch.setattr(webui, "_glass_mode", lambda: None)
    monkeypatch.setattr(webui, "_position_centered", lambda w, h: (0, 0))
    monkeypatch.setattr(webui, "_new_window", lambda title, path, api, *args: (title, api))

    title, api = webui.show_splash("ko")
    page = _open(browser, api.get_language())
    assert page.locator(".splash-name").inner_text() == "AI Usage Widget"
    assert title == "AI Usage Widget"
    page.close()


def test_glass_splash_uses_opacity_as_background_strength(browser):
    page = _open(browser, {"language": "en", "theme": "dark", "glass": "round", "opacity": 70})
    classes = page.evaluate("document.documentElement.className")
    assert "glass" in classes and "glass-round" in classes
    alpha = float(page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--panel-alpha')"))
    assert 0.35 < alpha < 0.9
    assert page.locator("#splash-status").inner_text() == "Starting..."
    page.close()


def test_splash_without_glass_keeps_solid_background(browser):
    page = _open(browser, {"language": "ko", "theme": "light", "glass": None, "opacity": 70})
    assert "glass" not in page.evaluate("document.documentElement.className")
    assert page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--panel-alpha')").strip() == "1"
    page.close()
