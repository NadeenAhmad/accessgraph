"""fp-sem-017: everyday account transactions titled as Savings (page-title-not-descriptive)."""
from __future__ import annotations

from extension.scripts.finance_portal.runner import wait_for_transactions_loaded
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

CASE = "fp-sem-017"


async def inspect(page):
  return {
    "title": await page.title(),
    "h1": await page.locator("main h1").inner_text(),
    "account": await page.get_by_test_id("account-select").input_value(),
    "first_row": await page.locator('[data-testid="transactions-table"] tbody th').first.inner_text(),
  }


async def switch_to_savings(page):
  await page.get_by_label("Account", exact=True).select_option("savings")
  await page.wait_for_url("**/transactions?account=savings")
  await wait_for_transactions_loaded(page)


def test_fp_sem_017_is_registered_as_initial_transactions_case():
  assert_registered(CASE, "finance.page.transactions", "title")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S002"], "routes": ["/transactions"]}


def test_fp_sem_017_only_seeded_title_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded", "clean-savings")}
  seen = {}
  for label, profile, interact in (
    ("clean", CLEAN, None),
    ("seeded", profile_for(CASE), None),
    ("clean-savings", CLEAN, switch_to_savings),
  ):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="transactions",
      focused_state_name="transactions", action_path=["open Transactions"], interact=interact, inspect=inspect,
    ))

  everyday = {"h1": "Everyday account transactions", "account": "everyday", "first_row": "Coffee at Bean There"}
  assert seen["clean"] == {"title": "Everyday account transactions | Fennick Bank", **everyday}
  assert seen["seeded"] == {"title": "Savings account transactions | Fennick Bank", **everyday}
  assert seen["clean-savings"] == {
    "title": "Savings account transactions | Fennick Bank",
    "h1": "Savings account transactions", "account": "savings", "first_row": "Interest payment",
  }

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the legitimately titled savings-account page does not match.
  assert score(runs["clean-savings"], CASE, "clean-savings") == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S002", allow=("title",))
