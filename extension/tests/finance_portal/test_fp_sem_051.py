"""fp-sem-051: transaction search field is labeled Recipient IBAN (form-label-mismatch)."""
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
  score_counterfactual,
)

CASE = "fp-sem-051"


async def search_coffee(page):
  field = page.get_by_test_id("transaction-search-input")
  await field.fill("coffee")
  await page.get_by_role("button", name="Search", exact=True).click()
  return await page.get_by_test_id("search-results-heading").inner_text()


async def inspect(page):
  field = page.get_by_test_id("transaction-search-input")
  return {
    "label": await page.get_by_test_id("transaction-search-label").inner_text(),
    "type": await field.get_attribute("type"),
    "search_forms": await page.get_by_role("search").count(),
  }


def test_fp_sem_051_is_registered_as_initial_transactions_case():
  assert_registered(CASE, "finance.transactions.searchInput", "labelText")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S002"], "routes": ["/transactions"]}


def test_fp_sem_051_only_seeded_search_label_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="transactions",
      focused_state_name="transactions", action_path=["open Transactions"], inspect=inspect,
    ))

  assert seen["clean"] == {"label": "Search transactions", "type": "search", "search_forms": 1}
  assert seen["seeded"] == {"label": "Recipient IBAN", "type": "search", "search_forms": 1}
  # Behaviour is unchanged: the field still searches transaction descriptions.
  results = run_async(finance_browser, acquire(
    finance_browser, finance_spa.base_url, tmp_path / "seeded-search", profile=profile_for(CASE),
    state="transactions", focused_state_name="search", action_path=["search coffee"], inspect=search_coffee,
  ))
  assert results == "3 transactions found"

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the neighbouring Account selector does not match the expectation.
  def retarget(variant):
    evidence = variant["expected_evidence"]
    evidence.update(selector_hint="select#account-select", control={"id": "account-select"})
    evidence["attributes"].pop("type")

  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, retarget) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S002", scope=("transaction-search-label",))
