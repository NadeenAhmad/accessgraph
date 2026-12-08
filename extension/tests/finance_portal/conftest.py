from __future__ import annotations

import asyncio

import pytest

from extension.scripts.finance_portal.spa_process import open_finance_spa


@pytest.fixture(scope="session")
def finance_spa():
  with open_finance_spa() as server:
    yield server


@pytest.fixture(scope="session")
def finance_browser():
  playwright = pytest.importorskip("playwright.async_api")
  loop = asyncio.new_event_loop()
  manager = None
  try:
    manager = loop.run_until_complete(playwright.async_playwright().start())
    browser = loop.run_until_complete(manager.chromium.launch(headless=True))
  except Exception as exc:  # noqa: BLE001
    if manager is not None:
      loop.run_until_complete(manager.stop())
    loop.close()
    pytest.skip(f"Playwright Chromium is unavailable: {exc}")
  try:
    yield loop, browser
  finally:
    loop.run_until_complete(browser.close())
    loop.run_until_complete(manager.stop())
    loop.close()
