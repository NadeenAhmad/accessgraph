import os
import sys
from pathlib import Path
from threading import Thread

import pytest

from test_explorer_server import explorer  # noqa: F401

playwright = pytest.importorskip("playwright.sync_api")


def test_saved_explorer_workflows(explorer, monkeypatch):
  from scripts.benchmarks.explorer import live as live_api

  monkeypatch.setattr(live_api, "managed_live_supported", lambda: True)
  origin, _ = explorer
  with playwright.sync_playwright() as runtime:
    if not Path(runtime.chromium.executable_path).is_file():
      pytest.skip("Playwright Chromium is not installed")
    with runtime.chromium.launch() as browser:
      page = browser.new_page(viewport={"width": 1440, "height": 1000})
      page.goto(origin)
      playwright.expect(page.locator("#metrics")).to_contain_text("300")
      playwright.expect(page.get_by_text("Graph-dependent", exact=False)).to_have_count(0)
      screenshot_dir = os.environ.get("ACCESSGRAPH_EXPLORER_SCREENSHOTS")
      if screenshot_dir:
        page.screenshot(path=str(Path(screenshot_dir) / "coverage.png"))

      cell = page.get_by_role("button", name="cases: Booking Scheduler, link-text-mismatch")
      cell.focus()
      page.keyboard.press("Enter")
      playwright.expect(page.get_by_role("heading", name="Cases", exact=True)).to_be_focused()
      playwright.expect(page.locator("#filter-app")).to_have_value("booking-scheduler")
      page.get_by_role("button", name="bs-sem-115", exact=False).click()
      comparison = page.locator(".comparison")
      playwright.expect(comparison.locator(".transition")).to_have_count(2)
      for side, route in (("Clean", "/services"), ("Seeded", "/schedule")):
        panel = comparison.get_by_role("article").filter(has=page.get_by_role("heading", name=side, exact=True))
        sequence = panel.locator(".transition")
        playwright.expect(sequence.locator("dt")).to_have_text(["Source", "Action", "Destination"])
        playwright.expect(sequence.locator("dd")).to_have_text(["/review", "Click: Change service", route])
        image = panel.get_by_role("img", name=f"{side} destination screenshot, {route}")
        image.scroll_into_view_if_needed()
        page.wait_for_function("(img) => img.complete && img.naturalWidth > 0", arg=image.element_handle())
        url = f"/api/evidence/bs-sem-115/{side.lower()}-1-screenshot"
        playwright.expect(image).to_have_attribute("src", url)
        playwright.expect(panel.get_by_role("link", name="View full-size destination screenshot")).to_have_attribute("href", url)
        playwright.expect(panel.get_by_text("DOM / HTML", exact=True)).to_have_count(2)
        playwright.expect(panel.get_by_text("AX snapshot", exact=True)).to_have_count(2)
        playwright.expect(panel.get_by_text("Semantic context", exact=True)).to_have_count(2)
      playwright.expect(page.get_by_role("heading", name="Reference evidence")).to_have_count(0)
      playwright.expect(page.locator("#detail")).not_to_contain_text("Change appointment")
      playwright.expect(page.get_by_label("Show affected element")).to_be_disabled()
      playwright.expect(page.get_by_text("No verified screenshot coordinates.", exact=False)).to_be_visible()
      live = page.get_by_role("region", name="Live exploration")
      playwright.expect(live.get_by_role("combobox", name="Variant")).to_have_value("seeded")
      playwright.expect(live.get_by_role("button", name="Launch SPA")).to_be_enabled()
      playwright.expect(live.get_by_role("button", name="Stop")).to_have_count(0)
      playwright.expect(live.get_by_role("status")).to_have_text("No live session running.")
      playwright.expect(live).to_contain_text("On Review appointment, activate Change service.")
      assert live.evaluate("(panel) => panel.nextElementSibling.textContent === 'Recorded comparison'")
      if screenshot_dir:
        page.screenshot(path=str(Path(screenshot_dir) / "booking-graph.png"))
      technical = live.locator("details")
      playwright.expect(technical).to_have_js_property("open", False)
      disclosure = technical.get_by_text("Technical details", exact=True)
      disclosure.focus()
      page.keyboard.press("Enter")
      playwright.expect(technical).to_contain_text("booking-bs-sem-115")
      playwright.expect(technical).to_contain_text("state_0000")
      playwright.expect(technical).not_to_contain_text("Change service")
      page.keyboard.press("Enter")
      playwright.expect(technical).to_have_js_property("open", False)
      page.set_viewport_size({"width": 390, "height": 844})
      assert live.evaluate("""(panel) => {
        const bounds = panel.getBoundingClientRect();
        return [...panel.querySelectorAll('button:not([hidden]), select')].every(button => {
          const target = button.getBoundingClientRect();
          return target.width > 0 && target.left >= bounds.left && target.right <= bounds.right;
        });
      }""")
      assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
      if screenshot_dir:
        live.screenshot(path=str(Path(screenshot_dir) / "live-narrow.png"))
      page.set_viewport_size({"width": 1440, "height": 1000})
      if screenshot_dir:
        live.screenshot(path=str(Path(screenshot_dir) / "live-desktop.png"))

      page.get_by_role("button", name="Reset filters").click()
      page.get_by_role("searchbox").fill("co-sem-012")
      page.get_by_role("button", name="co-sem-012", exact=False).click()
      playwright.expect(page.get_by_text("HTML lang:", exact=False)).to_have_count(2)
      playwright.expect(page.locator(".comparison .transition")).to_have_count(0)
      playwright.expect(page.locator(".comparison img")).to_have_count(2)
      image = page.get_by_role("img", name="Clean screenshot", exact=False).first
      image.scroll_into_view_if_needed()
      page.wait_for_function("(img) => img.complete && img.naturalWidth > 0", arg=image.element_handle())
      page.get_by_text("DOM / HTML", exact=True).first.click()
      playwright.expect(page.locator("pre").first).to_contain_text("<html")
      playwright.expect(page.get_by_role("heading", name="Ground truth")).to_be_visible()

      page.set_viewport_size({"width": 390, "height": 844})
      columns = page.locator(".comparison article").evaluate_all(
        "(panels) => panels.map(p => Math.round(p.getBoundingClientRect().x))"
      )
      assert len(columns) == 2 and columns[0] == columns[1]
      assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
      if screenshot_dir:
        image.scroll_into_view_if_needed()
        page.screenshot(path=str(Path(screenshot_dir) / "clean-seeded-mobile.png"))

      page.get_by_role("searchbox").fill("co-sem-139")
      page.get_by_role("button", name="co-sem-139", exact=False).click()
      page.get_by_text("Seeded caption cues", exact=True).click()
      playwright.expect(page.locator("pre:visible").last).to_contain_text("WEBVTT")
      page.get_by_text("Narration / transcript", exact=True).click()
      playwright.expect(page.locator("pre:visible").last).to_contain_text("Shopping with Brightlane")
      page.locator("video").scroll_into_view_if_needed()
      page.wait_for_function("() => document.querySelector('video').readyState >= 1")
      if screenshot_dir:
        page.screenshot(path=str(Path(screenshot_dir) / "checkout-multimedia.png"))


def test_missing_destination_screenshot_is_not_replaced_by_a_reference(explorer):
  origin, _ = explorer
  with playwright.sync_playwright() as runtime, runtime.chromium.launch() as browser:
    page = browser.new_page()
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    page.route("**/api/evidence/bs-sem-115/seeded-1-screenshot", lambda route: route.abort())
    page.goto(origin + "/?case=bs-sem-115")
    seeded = page.locator(".comparison article").filter(has=page.get_by_role("heading", name="Seeded", exact=True))
    playwright.expect(seeded.locator(".transition")).to_contain_text("/schedule")
    seeded.get_by_role("heading", name="Destination capture").scroll_into_view_if_needed()
    playwright.expect(seeded.get_by_text("Screenshot unavailable.")).to_be_visible()
    playwright.expect(seeded.get_by_role("link", name="View full-size destination screenshot")).to_have_count(0)
    assert not any("/api/evidence/bs-sem-115/ref-" in url for url in requests)


@pytest.mark.skipif(os.environ.get("ACCESSGRAPH_LIVE_SMOKE") != "1", reason="Requires optional live dependencies")
@pytest.mark.skipif(sys.platform != "win32", reason="Managed launching requires Windows")
def test_live_controls_launch_and_stop_both_variants_with_keyboard():
  from scripts.benchmarks.explorer.dataset import Dataset
  from scripts.benchmarks.explorer.live import LiveExplorer
  from scripts.benchmarks.explorer.live_session import BenchmarkExplorerSession
  from scripts.benchmarks.explorer.server import create_server

  dataset = Dataset()
  controller = LiveExplorer(dataset, session_factory=lambda: BenchmarkExplorerSession(headless=True))
  with create_server(dataset=dataset, live=controller) as server:
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
      with playwright.sync_playwright() as runtime, runtime.chromium.launch() as browser:
        page = browser.new_page(viewport={"width": 390, "height": 844})
        page.goto(f"http://127.0.0.1:{server.server_port}/?case=bs-sem-115")
        live = page.get_by_role("region", name="Live exploration")
        stop = live.get_by_role("button", name="Stop", include_hidden=True)
        selector = live.get_by_role("combobox", name="Variant")
        launch = live.get_by_role("button", name="Launch SPA")
        status = live.get_by_role("status")
        playwright.expect(status).to_have_text("No live session running.")
        playwright.expect(selector).to_have_value("seeded")
        for variant in ("clean", "seeded"):
          playwright.expect(stop).to_be_hidden()
          selector.select_option(variant)
          launch.focus()
          playwright.expect(launch).to_be_focused()
          page.keyboard.press("Enter")
          playwright.expect(status).to_contain_text("Starting")
          playwright.expect(launch).to_be_disabled()
          playwright.expect(selector).to_be_disabled()
          playwright.expect(status).to_have_text(f"Running: {variant.title()} / bs-sem-115", timeout=60000)
          assert controller.status()["mode"] == variant
          playwright.expect(stop).to_be_enabled()
          playwright.expect(launch).to_be_disabled()
          playwright.expect(selector).to_be_disabled()
          search = page.get_by_role("searchbox")
          search.fill("bs-sem-112")
          page.get_by_role("button", name="bs-sem-112", exact=False).click()
          playwright.expect(status).to_have_text(f"Running: {variant.title()} / bs-sem-115")
          stop.focus()
          page.keyboard.press("Space")
          playwright.expect(stop).to_be_disabled()
          playwright.expect(status).to_have_text("No live session running.", timeout=15000)
          search.fill("bs-sem-115")
          page.get_by_role("button", name="bs-sem-115", exact=False).click()
        playwright.expect(stop).to_be_hidden()
    finally:
      controller.shutdown()
      server.shutdown()
      thread.join()


def test_live_controls_offer_retry_without_enabling_launch(explorer):
  origin, _ = explorer
  failed = {"state": "cleanup_failed", "case_id": "bs-sem-115", "mode": "seeded",
            "message": "Cleanup failed for bs-sem-115: controlled error"}
  current = failed

  def stop(route):
    nonlocal current
    current = {"state": "idle"}
    route.fulfill(json=current)

  with playwright.sync_playwright() as runtime, runtime.chromium.launch() as browser:
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.route("**/api/live", lambda route: route.fulfill(json=current))
    page.route("**/api/live/stop", stop)
    page.goto(origin + "/?case=bs-sem-115")
    live = page.get_by_role("region", name="Live exploration")
    status = live.get_by_role("status")
    retry = live.get_by_role("button", name="Retry cleanup")
    launch = live.get_by_role("button", name="Launch SPA")
    variant = live.get_by_role("combobox", name="Variant")
    playwright.expect(status).to_have_text("Cleanup failed: Seeded / bs-sem-115")
    playwright.expect(live.get_by_role("alert")).to_have_text(failed["message"])
    playwright.expect(launch).to_be_disabled()
    playwright.expect(variant).to_be_disabled()
    retry.focus()
    page.keyboard.press("Enter")
    playwright.expect(status).to_have_text("No live session running.")
    playwright.expect(launch).to_be_enabled()
    playwright.expect(variant).to_be_enabled()
    playwright.expect(live.get_by_role("button", name="Stop", include_hidden=True)).to_be_hidden()


def test_unsupported_platform_shows_manual_setup_and_recorded_evidence(explorer, monkeypatch):
  from scripts.benchmarks.explorer import live as live_api

  monkeypatch.setattr(live_api, "managed_live_supported", lambda: False)
  origin, _ = explorer
  with playwright.sync_playwright() as runtime, runtime.chromium.launch() as browser:
    page = browser.new_page(viewport={"width": 390, "height": 844})
    page.goto(origin + "/?case=bs-sem-115")
    live = page.get_by_role("region", name="Live exploration")
    playwright.expect(live.get_by_text(live_api.MANAGED_LIVE_UNSUPPORTED, exact=True)).to_be_visible()
    playwright.expect(live.get_by_role("combobox", name="Variant")).to_have_count(0)
    playwright.expect(live.get_by_role("button")).to_have_count(0)
    playwright.expect(live.get_by_role("status")).to_have_count(0)
    playwright.expect(page.get_by_role("heading", name="Recorded comparison")).to_be_visible()
    playwright.expect(page.get_by_role("heading", name="Ground truth")).to_be_visible()
    live.get_by_role("link", name="Manual SPA setup", exact=False).click()
    playwright.expect(page.locator("body")).to_contain_text("### Manual SPA setup")
    playwright.expect(page.locator("body")).to_contain_text("npm run dev")
