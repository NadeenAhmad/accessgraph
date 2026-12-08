from __future__ import annotations

import asyncio

import pytest
from playwright import async_api as playwright

from extension.scripts.task_manager.spa_process import open_task_manager_spa


@pytest.fixture(scope="session")
def task_manager_spa():
  with open_task_manager_spa() as server:
    yield server


@pytest.fixture(scope="session")
def task_manager_browser():
  loop = asyncio.new_event_loop()
  manager = loop.run_until_complete(playwright.async_playwright().start())
  browser = loop.run_until_complete(manager.chromium.launch(headless=True))
  try:
    yield loop, browser
  finally:
    loop.run_until_complete(browser.close())
    loop.run_until_complete(manager.stop())
    loop.close()
