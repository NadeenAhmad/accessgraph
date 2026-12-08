"""fp-sem-032: spending and income section headings are swapped (heading-not-descriptive)."""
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

CASE = "fp-sem-032"


async def inspect(page):
  return {
    "first": await page.get_by_test_id("spending-heading").inner_text(),
    "first_chart": await page.locator("#spending figcaption").inner_text(),
    "second": await page.get_by_test_id("income-heading").inner_text(),
    "second_chart": await page.locator("#income figcaption").inner_text(),
  }


def test_fp_sem_032_is_registered_as_paired_initial_accounts_case():
  assert_registered(CASE, "finance.accounts.incomeHeading", "text")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S001"], "routes": ["/accounts"]}
  assert len(variant["expected_evidence"]["all_of"]) == 2


def test_fp_sem_032_only_seeded_swapped_headings_are_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="accounts",
      focused_state_name="accounts", action_path=["open Accounts"], inspect=inspect,
    ))

  charts = {"first_chart": "This month", "second_chart": "January to March 2026"}
  assert seen["clean"] == {"first": "Spending by category", "second": "Income by month", **charts}
  assert seen["seeded"] == {"first": "Income by month", "second": "Spending by category", **charts}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  # One seed, two intentionally paired heading entries.
  assert score(runs["seeded"], CASE, "seeded") == (1, 2)
  # Counterfactual: with the second heading expected unchanged, the pair does not match.
  def one_half(variant):
    item = variant["expected_evidence"]["all_of"][1]
    item["attributes"]["text"] = "Income by month"
    item["candidate_evidence"]["primary"]["heading"]["text"] = "Income by month"

  assert score_counterfactual(runs["seeded"], CASE, "half", tmp_path, one_half) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S001", scope=("spending-heading", "income-heading"))
