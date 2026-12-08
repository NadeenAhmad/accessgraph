"""fp-sem-034: search results headed No transactions found while results are shown (heading-not-descriptive)."""
from __future__ import annotations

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

CASE = "fp-sem-034"


async def search_coffee(page):
  await page.get_by_label("Search transactions").fill("coffee")
  await page.get_by_role("button", name="Search", exact=True).click()
  await page.get_by_test_id("search-results").wait_for()


async def inspect(page):
  return {
    "heading": await page.get_by_test_id("search-results-heading").inner_text(),
    "rows": await page.locator('[data-testid="search-results-table"] tbody tr').count(),
  }


def test_fp_sem_034_is_registered_as_post_search_case():
  assert_registered(CASE, "finance.transactions.searchResultsHeading", "text")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S002"], "routes": ["/transactions"]}


def test_fp_sem_034_only_seeded_results_heading_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded", "seeded-no-search")}
  seen = {}
  for label, profile, interact in (
    ("clean", CLEAN, search_coffee),
    ("seeded", profile_for(CASE), search_coffee),
    ("seeded-no-search", profile_for(CASE), None),
  ):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="transactions",
      focused_state_name="transactions-search-coffee" if interact else "transactions",
      action_path=["open Transactions", "search coffee"] if interact else ["open Transactions"],
      interact=interact, inspect=inspect if interact else None,
    ))

  assert seen["clean"] == {"heading": "3 transactions found", "rows": 3}
  assert seen["seeded"] == {"heading": "No transactions found", "rows": 3}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: before searching there is no results heading to match.
  assert score(runs["seeded-no-search"], CASE, "no-search") == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S002", scope=("search-results-heading",))
