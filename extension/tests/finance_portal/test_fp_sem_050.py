"""fp-sem-050: transactions pagination navigation is named Statement months (landmark-purpose-mismatch)."""
from __future__ import annotations

from extension.tests.finance_portal.helpers import (
  CLEAN,
  acquire,
  assert_dom_differs_only_by,
  assert_registered,
  check_single_fault,
  profile_for,
  registry_variant,
  run_async,
  score,
  score_counterfactual,
)

CASE = "fp-sem-050"
NAVS_JS = "navs => navs.map(nav => nav.getAttribute('aria-label'))"


async def inspect(page):
  return {
    "name": await page.get_by_test_id("pagination").get_attribute("aria-label"),
    "links": await page.get_by_test_id("pagination").locator("a").all_inner_texts(),
    "nav_names": await page.locator("nav[aria-label]").evaluate_all(NAVS_JS),
  }


def test_fp_sem_050_is_registered_as_initial_transactions_case():
  assert_registered(CASE, "finance.transactions.pagination", "accessibleName")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S002"], "routes": ["/transactions"]}


def test_fp_sem_050_only_seeded_navigation_name_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="transactions",
      focused_state_name="transactions", action_path=["open Transactions"], inspect=inspect,
    ))

  links = ["Page 1", "Page 2", "Page 3"]
  assert seen["clean"] == {"name": "Pagination", "links": links, "nav_names": ["Main", "Breadcrumb", "Pagination"]}
  assert seen["seeded"] == {"name": "Statement months", "links": links, "nav_names": ["Main", "Breadcrumb", "Statement months"]}
  # The seeded name is unique among the page's navigation landmarks.
  assert seen["seeded"]["nav_names"].count("Statement months") == 1

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the expectation moved to the neighbouring Breadcrumb navigation does not match.
  def retarget(variant):
    variant["expected_evidence"].update(selector_hint='[data-testid="breadcrumb"]')
    variant["expected_evidence"]["attributes"]["text"] = "Accounts Transactions"

  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, retarget) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S002", scope=("pagination",))
  assert_dom_differs_only_by(runs["clean"], runs["seeded"], 'aria-label="Pagination"', 'aria-label="Statement months"')
