"""fp-sem-013: spending pie chart alt names the wrong largest category (image-alt-not-descriptive)."""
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

CASE = "fp-sem-013"
CLEAN_ALT = "Spending by category; Groceries is the largest share at 40 percent."
SEEDED_ALT = "Spending by category; Travel is the largest share at 40 percent."


async def inspect(page):
  return {
    "alt": await page.get_by_test_id("spending-chart-image").get_attribute("alt"),
    "src": await page.get_by_test_id("spending-chart-image").get_attribute("src"),
    "legend": await page.get_by_test_id("spending-legend").locator("li").all_inner_texts(),
    "income_alt": await page.get_by_test_id("income-chart-image").get_attribute("alt"),
  }


def test_fp_sem_013_is_registered_as_initial_accounts_case():
  assert_registered(CASE, "finance.accounts.spendingChart", "alt")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S001"], "routes": ["/accounts"]}


def test_fp_sem_013_only_seeded_chart_alt_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="accounts",
      focused_state_name="accounts", action_path=["open Accounts"], inspect=inspect,
    ))

  legend = ["Groceries: 40 percent", "Transport: 20 percent", "Eating out: 15 percent", "Utilities: 15 percent", "Travel: 10 percent"]
  assert seen["clean"]["alt"] == CLEAN_ALT
  assert seen["seeded"]["alt"] == SEEDED_ALT
  for label in ("clean", "seeded"):
    assert seen[label]["src"] == "/images/spending-month.svg"
    assert seen[label]["legend"] == legend
  assert seen["clean"]["income_alt"] == seen["seeded"]["income_alt"]

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the expectation moved to the neighbouring income chart does not match.
  def retarget(variant):
    variant["expected_evidence"].update(selector_hint='[data-testid="income-chart-image"]',
                                        attribute_contains={"src": "/images/income-by-month.svg"})

  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, retarget) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S001", scope=("spending-chart-image",))
