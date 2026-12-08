"""fp-sem-047: spending View keeps Monthly checked after choosing Yearly (aria-state-mismatch)."""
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

CASE = "fp-sem-047"


async def select_yearly(page):
  await page.get_by_test_id("view-yearly").click()
  await page.locator('[data-testid="spending-chart-caption"]', has_text="This year").wait_for()


async def inspect(page):
  return {
    "checked": await page.locator('[role="radio"][aria-checked="true"]').all_inner_texts(),
    "styled": await page.locator(".segmented .is-selected").all_inner_texts(),
    "caption": await page.get_by_test_id("spending-chart-caption").inner_text(),
  }


def test_fp_sem_047_is_registered_as_post_interaction_case():
  assert_registered(CASE, "finance.accounts.viewSwitch", "ariaCheckedSource")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S001"], "routes": ["/accounts"]}


def test_fp_sem_047_only_seeded_stale_checked_state_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded", "seeded-initial")}
  seen = {}
  for label, profile, interact in (
    ("clean", CLEAN, select_yearly),
    ("seeded", profile_for(CASE), select_yearly),
    ("seeded-initial", profile_for(CASE), None),
  ):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="accounts",
      focused_state_name="accounts-yearly-view" if interact else "accounts",
      action_path=["open Accounts", "select Yearly view"] if interact else ["open Accounts"],
      interact=interact, inspect=inspect,
    ))

  assert seen["clean"] == {"checked": ["Yearly"], "styled": ["Yearly"], "caption": "This year"}
  assert seen["seeded"] == {"checked": ["Monthly"], "styled": ["Yearly"], "caption": "This year"}
  # Before choosing Yearly, Monthly is legitimately checked with the monthly chart.
  assert seen["seeded-initial"] == {"checked": ["Monthly"], "styled": ["Monthly"], "caption": "This month"}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the legitimate initial state (Monthly checked, This month shown) does not match.
  assert score(runs["seeded-initial"], CASE, "initial") == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S001", scope=("view-monthly", "view-yearly"))
