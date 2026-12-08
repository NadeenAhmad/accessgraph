"""fp-sem-028: pagination link Page 3 loads page 2 (link-text-mismatch, graph context)."""
from __future__ import annotations

from urllib.parse import urlsplit

from extension.scripts.finance_portal.runner import wait_for_transactions_loaded
from extension.tests.finance_portal.helpers import (
  CLEAN,
  acquire_transition,
  assert_registered,
  check_single_fault,
  profile_for,
  registry_variant,
  run_async,
  score,
)

CASE = "fp-sem-028"


async def settle(page):
  await page.wait_for_url(lambda url: "page=" in url)
  await wait_for_transactions_loaded(page)


async def inspect(page):
  return {
    "url": f"{urlsplit(page.url).path}?{urlsplit(page.url).query}",
    "range": await page.get_by_test_id("transactions-range").inner_text(),
    "current": await page.locator('[data-testid="pagination"] [aria-current="page"]').inner_text(),
  }


def test_fp_sem_028_requires_the_observed_result_page():
  assert_registered(CASE, "finance.transactions.pageThreeLink", "activationTarget")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S002"], "routes": ["/transactions"]}
  assert {"bucket": "visual_cues", "tag": "a", "text": "Page 2"} in variant["expected_candidate"]["destination_elements"]


def test_fp_sem_028_only_observed_wrong_page_is_recovered(finance_spa, finance_browser, tmp_path):
  seen = {}
  for label, profile, destination_state in (
    ("source-only", profile_for(CASE), None),
    ("clean", CLEAN, "transactions"),
    ("seeded", profile_for(CASE), "transactions"),
  ):
    manifest, seen[label] = run_async(finance_browser, acquire_transition(
      finance_browser, finance_spa.base_url, tmp_path / label, profile=profile, state="transactions",
      source_name="transactions", trigger_testid="pagination-page-3", transition_text="activate Page 3",
      destination_state=destination_state, settle=settle, inspect=inspect,
    ))
    assert manifest["state_count"] == (1 if destination_state is None else 2)

  assert seen["clean"] == {
    "url": "/transactions?account=everyday&page=3", "range": "Showing transactions 21 to 30 of 30", "current": "Page 3",
  }
  assert seen["seeded"] == {
    "url": "/transactions?account=everyday&page=2", "range": "Showing transactions 11 to 20 of 30", "current": "Page 2",
  }

  assert score(tmp_path / "clean", CASE, "clean") == (0, 0)
  assert score(tmp_path / "seeded", CASE, "seeded") == (1, 1)
  # Without the observed transition the same source state is not enough.
  assert score(tmp_path / "source-only", CASE, "source-only") == (0, 0)
  # Source states are identical: the Page 3 text and href are unchanged.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "state_0000")
