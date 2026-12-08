"""fp-sem-048: pagination keeps Page 1 current after moving to Page 2 (aria-state-mismatch)."""
from __future__ import annotations

from urllib.parse import urlsplit

from extension.tests.finance_portal.helpers import (
  CLEAN,
  acquire,
  assert_registered,
  check_single_fault,
  profile_for,
  registry_variant,
  run_async,
  score,
)

CASE = "fp-sem-048"


async def inspect(page):
  return {
    "query": urlsplit(page.url).query,
    "range": await page.get_by_test_id("transactions-range").inner_text(),
    "current": await page.locator('[data-testid="pagination"] [aria-current="page"]').all_inner_texts(),
  }


def test_fp_sem_048_is_registered_for_the_page_two_state():
  assert_registered(CASE, "finance.transactions.pagination", "currentPageSource")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S010"], "routes": ["/transactions"]}


def test_fp_sem_048_only_seeded_stale_current_page_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded", "seeded-page-1")}
  seen = {}
  for label, profile, state in (
    ("clean", CLEAN, "transactions-page-2"),
    ("seeded", profile_for(CASE), "transactions-page-2"),
    ("seeded-page-1", profile_for(CASE), "transactions"),
  ):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state=state,
      focused_state_name=state, action_path=["open Transactions"] + (["activate Page 2"] if state.endswith("2") else []),
      inspect=inspect,
    ))

  page_two = {"query": "account=everyday&page=2", "range": "Showing transactions 11 to 20 of 30"}
  assert seen["clean"] == {**page_two, "current": ["Page 2"]}
  assert seen["seeded"] == {**page_two, "current": ["Page 1"]}
  # On page 1, Page 1 is legitimately current.
  assert seen["seeded-page-1"] == {"query": "account=everyday", "range": "Showing transactions 1 to 10 of 30", "current": ["Page 1"]}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the legitimate page-1 state (same Page 1 evidence) does not match.
  assert score(runs["seeded-page-1"], CASE, "page-1") == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S010", scope=("pagination-page-1", "pagination-page-2"))
