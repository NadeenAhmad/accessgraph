"""Focused-acquisition runner for the Finance Portal SPA.

Prepares a live state in an isolated browser context with the benchmark
profile injected before the SPA loads. Every state is reached through real
navigation and UI actions; the runner never looks for an expected fault.
"""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, AsyncIterator, Awaitable, Callable
from urllib.parse import urlsplit

from playwright.async_api import Browser, BrowserContext, Page


FINANCE_PROFILE_GLOBAL = "__ACCESSGRAPH_FINANCE_PORTAL_PROFILE__"
FINANCE_CLEAN_PROFILE = "finance-portal-clean"
FINANCE_CLEAN_INITIAL_STATE_GLOBAL = "__ACCESSGRAPH_FINANCE_PORTAL_CLEAN_INITIAL_STATE__"
FINANCE_RESOLVED_CLEAN_INITIAL_STATE_GLOBAL = (
  "__ACCESSGRAPH_FINANCE_PORTAL_RESOLVED_CLEAN_INITIAL_STATE__")
ACTION_TIMEOUT_MS = 10_000
VIEWPORT = {"width": 1280, "height": 900}

CANONICAL_RECIPIENT_NAME = "Jordan Weber"
CANONICAL_ACCOUNT_NUMBER = "12345678"
CANONICAL_AMOUNT = "500"
CANONICAL_REFERENCE = "FB-2026-000481"

# Stable benchmark state IDs for the route-level states.
BENCHMARK_STATE_IDS = {
  "accounts": "FP-S001",
  "transactions": "FP-S002",
  "transfer": "FP-S003",
  "transfer-review": "FP-S004",
  "transfer-sent": "FP-S005",
  "statements": "FP-S006",
  "profile": "FP-S007",
  "help": "FP-S008",
  "not-found": "FP-S009",
  "transactions-page-2": "FP-S010",
  "transaction-details": "FP-S011",
  # Pages outside the app, reached only by following an external link.
  "external-partner": "FP-X001",
}


class FinanceRunnerError(RuntimeError):
  """Raised when a Finance Portal run cannot establish its requested state."""


@dataclass(frozen=True)
class FinanceRunSession:
  page: Page
  context: BrowserContext
  base_url: str
  profile: str | None
  requested_state: str
  requested_initial_state: dict[str, Any] | None
  normalized_initial_state: dict[str, Any] | None


def _url(base_url: str, route: str) -> str:
  return f"{base_url.rstrip('/')}/{route.lstrip('/')}"


async def _open(page: Page, base_url: str, route: str) -> None:
  await page.goto(_url(base_url, route), wait_until="domcontentloaded")
  await page.locator('[data-testid="finance-portal-app"]').wait_for(state="visible")


async def _expect_h1(page: Page, expected: str) -> None:
  actual = (await page.locator("main h1").inner_text()).strip()
  if actual != expected:
    raise AssertionError(f"Expected h1 {expected!r}, got {actual!r}")


async def _expect_path(page: Page, expected: str) -> None:
  actual = urlsplit(page.url).path
  if actual != expected:
    raise AssertionError(f"Expected route {expected!r}, got {actual!r}")


async def wait_for_transactions_loaded(page: Page) -> None:
  """Wait until the simulated load has finished and the table rows render."""
  await page.locator('[data-testid="transactions-table"] tbody tr').first.wait_for(state="visible")
  await page.locator('[data-testid="transactions-loading"]').wait_for(state="detached")


async def reach_accounts(page: Page, base_url: str) -> None:
  await _open(page, base_url, "/accounts")
  await _expect_path(page, "/accounts")
  await _expect_h1(page, "Accounts overview")


async def reach_transactions(page: Page, base_url: str) -> None:
  await reach_accounts(page, base_url)
  await page.locator('[data-testid="nav-transactions"]').click()
  await page.wait_for_url("**/transactions?account=everyday")
  await _expect_h1(page, "Everyday account transactions")
  await wait_for_transactions_loaded(page)


async def reach_transactions_page_2(page: Page, base_url: str) -> None:
  await reach_transactions(page, base_url)
  await page.locator('[data-testid="pagination-page-2"]').click()
  await page.wait_for_url("**/transactions?account=everyday&page=2")
  await wait_for_transactions_loaded(page)
  actual = (await page.locator('[data-testid="transactions-range"]').inner_text()).strip()
  if actual != "Showing transactions 11 to 20 of 30":
    raise AssertionError(f"Unexpected transactions range {actual!r}")


async def reach_transfer(page: Page, base_url: str) -> None:
  await _open(page, base_url, "/transfer")
  await _expect_path(page, "/transfer")
  await _expect_h1(page, "Send a transfer")


async def fill_canonical_transfer(page: Page, *, amount: str = CANONICAL_AMOUNT) -> None:
  await page.locator('[data-testid="recipient-name"]').fill(CANONICAL_RECIPIENT_NAME)
  await page.locator('[data-testid="recipient-account"]').fill(CANONICAL_ACCOUNT_NUMBER)
  await page.locator('[data-testid="amount"]').fill(amount)


async def reach_transfer_review(page: Page, base_url: str) -> None:
  await reach_transfer(page, base_url)
  await fill_canonical_transfer(page)
  await page.locator('[data-testid="review-transfer"]').click()
  await page.wait_for_url("**/transfer/review")
  await _expect_h1(page, "Review your transfer")


async def reach_transfer_sent(page: Page, base_url: str) -> None:
  await reach_transfer_review(page, base_url)
  await page.locator('[data-testid="pay-button"]').click()
  await page.wait_for_url("**/transfer/sent")
  await _expect_h1(page, "Transfer sent")
  actual = (await page.locator('[data-testid="sent-reference"]').inner_text()).strip()
  if actual != CANONICAL_REFERENCE:
    raise AssertionError(f"Unexpected transfer reference {actual!r}")


async def reach_statements(page: Page, base_url: str) -> None:
  await _open(page, base_url, "/statements")
  await _expect_path(page, "/statements")
  await _expect_h1(page, "Statements")


async def reach_profile(page: Page, base_url: str) -> None:
  await _open(page, base_url, "/profile")
  await _expect_path(page, "/profile")
  await _expect_h1(page, "Profile and settings")


async def reach_help(page: Page, base_url: str) -> None:
  await _open(page, base_url, "/help")
  await _expect_path(page, "/help")
  await _expect_h1(page, "Help and support")
  # The default captions track loads asynchronously; wait for its cues.
  await page.wait_for_function(
    "() => { const v = document.querySelector('video');"
    " return !!v && v.textTracks.length > 0 && !!v.textTracks[0].cues"
    " && v.textTracks[0].cues.length > 0; }"
  )


async def reach_not_found(page: Page, base_url: str) -> None:
  await _open(page, base_url, "/no-such-page")
  await _expect_path(page, "/no-such-page")
  await _expect_h1(page, "Page not found")


STATE_SETUP: dict[str, Callable[[Page, str], Awaitable[None]]] = {
  "accounts": reach_accounts,
  "transactions": reach_transactions,
  "transactions-page-2": reach_transactions_page_2,
  "transfer": reach_transfer,
  "transfer-review": reach_transfer_review,
  "transfer-sent": reach_transfer_sent,
  "statements": reach_statements,
  "profile": reach_profile,
  "help": reach_help,
  "not-found": reach_not_found,
}
SUPPORTED_FUNCTIONAL_STATES = tuple(STATE_SETUP)


@asynccontextmanager
async def open_finance_run(
  browser: Browser,
  *,
  base_url: str,
  profile: str | None = None,
  target_state: str = "accounts",
  initial_state: dict[str, Any] | None = None,
) -> AsyncIterator[FinanceRunSession]:
  if target_state not in STATE_SETUP:
    raise FinanceRunnerError(
      f"Unsupported Finance Portal state {target_state!r}; expected one of {SUPPORTED_FUNCTIONAL_STATES}"
    )
  if initial_state is not None:
    if not isinstance(initial_state, dict):
      raise FinanceRunnerError("Finance clean initial state must be an object")
    if profile != FINANCE_CLEAN_PROFILE:
      raise FinanceRunnerError(
        "Finance clean initial state requires the finance-portal-clean profile")
  context = await browser.new_context(viewport=VIEWPORT)
  try:
    initial_values = {FINANCE_PROFILE_GLOBAL: profile}
    if initial_state is not None:
      initial_values[FINANCE_CLEAN_INITIAL_STATE_GLOBAL] = initial_state
    await context.add_init_script(script=(
      "Object.assign(window, " + json.dumps(initial_values, separators=(",", ":")) + ");"
    ))
    page = await context.new_page()
    page.set_default_timeout(ACTION_TIMEOUT_MS)
    page.set_default_navigation_timeout(ACTION_TIMEOUT_MS)
    page_errors: list[str] = []
    page.on("pageerror", lambda error: page_errors.append(str(error)))
    try:
      await STATE_SETUP[target_state](page, base_url)
      if page_errors:
        raise AssertionError("; ".join(page_errors))
      actual_profile = await page.evaluate(f"window[{json.dumps(FINANCE_PROFILE_GLOBAL)}]")
      if actual_profile != profile:
        raise AssertionError(f"Injected profile changed: expected {profile!r}, got {actual_profile!r}")
      actual_requested = await page.evaluate(
        f"window[{json.dumps(FINANCE_CLEAN_INITIAL_STATE_GLOBAL)}] ?? null")
      normalized_initial_state = await page.evaluate(
        f"window[{json.dumps(FINANCE_RESOLVED_CLEAN_INITIAL_STATE_GLOBAL)}] ?? null")
      if actual_requested != initial_state:
        raise AssertionError(
          f"Injected initial state changed: expected {initial_state!r}, got {actual_requested!r}")
      if normalized_initial_state != initial_state:
        raise AssertionError(
          "Finance Portal did not resolve the requested clean initial state exactly: "
          f"expected {initial_state!r}, got {normalized_initial_state!r}")
    except Exception as exc:
      raise FinanceRunnerError(
        f"Finance Portal runner failed (profile={profile!r}, state={target_state!r}, "
        f"server_url={base_url!r}): {'; '.join(page_errors) or exc}"
      ) from exc
    yield FinanceRunSession(
      page=page,
      context=context,
      base_url=base_url.rstrip("/"),
      profile=profile,
      requested_state=target_state,
      requested_initial_state=initial_state,
      normalized_initial_state=normalized_initial_state,
    )
  finally:
    await context.close()


def run_sync(coroutine):
  """Small helper for scripts: run one coroutine on a fresh event loop."""
  return asyncio.run(coroutine)
