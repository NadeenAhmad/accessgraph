"""fp-sem-021: transactions main landmark is named Account settings (landmark-purpose-mismatch)."""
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

CASE = "fp-sem-021"


async def inspect(page):
  main = page.get_by_test_id("transactions-main")
  return {
    "name": await main.get_attribute("aria-label"),
    "h1": await main.locator("h1").inner_text(),
    "rows": await main.locator('[data-testid="transactions-table"] tbody tr').count(),
  }


def test_fp_sem_021_is_registered_as_initial_transactions_case():
  assert_registered(CASE, "finance.transactions.main", "accessibleName")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S002"], "routes": ["/transactions"]}


def test_fp_sem_021_only_seeded_main_name_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded", "seeded-profile")}
  seen = {}
  for label, profile, state in (
    ("clean", CLEAN, "transactions"),
    ("seeded", profile_for(CASE), "transactions"),
    ("seeded-profile", profile_for(CASE), "profile"),
  ):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state=state,
      focused_state_name=state, action_path=[f"open {state}"],
      inspect=inspect if state == "transactions" else None,
    ))

  assert seen["clean"] == {"name": "Transactions", "h1": "Everyday account transactions", "rows": 10}
  assert seen["seeded"] == {"name": "Account settings", "h1": "Everyday account transactions", "rows": 10}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the profile page (where account settings really live) is not matched.
  assert score(runs["seeded-profile"], CASE, "profile") == (0, 0)
  # The scope covers all of main, so also compare the saved DOMs with only the name normalized.
  check_single_fault(runs["clean"], runs["seeded"], "FP-S002", scope=("transactions-main",))
  clean_dom = (runs["clean"] / "states" / "state_0000" / "dom.html").read_text(encoding="utf-8")
  seeded_dom = (runs["seeded"] / "states" / "state_0000" / "dom.html").read_text(encoding="utf-8")
  assert seeded_dom.count('aria-label="Account settings"') == 1
  assert seeded_dom.replace('aria-label="Account settings"', 'aria-label="Transactions"') == clean_dom
