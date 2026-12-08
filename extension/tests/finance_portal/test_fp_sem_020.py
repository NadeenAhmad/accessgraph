"""fp-sem-020: Main and account-section navigation names are swapped (landmark-purpose-mismatch)."""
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

CASE = "fp-sem-020"
NAVS_JS = "navs => navs.map(nav => [nav.getAttribute('aria-label'), nav.innerText.split('\\n').filter(Boolean).join(' ')])"


def test_fp_sem_020_is_registered_as_paired_initial_accounts_case():
  assert_registered(CASE, "finance.navigation.accountSections", "accessibleName")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S001"], "routes": ["/accounts"]}
  assert [item["attributes"]["accessible_name"] for item in variant["expected_evidence"]["all_of"]] == [
    "Account sections", "Main",
  ]


def test_fp_sem_020_only_seeded_swapped_pair_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="accounts",
      focused_state_name="accounts", action_path=["open Accounts"],
      inspect=lambda page: page.locator("nav[aria-label]").evaluate_all(NAVS_JS),
    ))

  primary = "Accounts Transactions Transfer Statements Profile Help"
  sections = "Your accounts Spending Income Savings goal Card Statements"
  assert seen["clean"] == [["Main", primary], ["Account sections", sections]]
  assert seen["seeded"] == [["Account sections", primary], ["Main", sections]]

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  # One seed, two intentionally paired landmark entries.
  assert score(runs["seeded"], CASE, "seeded") == (1, 2)
  # Counterfactual: only one half of the pair (sub-navigation named Main) is not enough when the other is clean.
  def one_half(variant):
    variant["expected_evidence"]["all_of"][0]["attributes"].update(accessible_name="Main", aria_label="Main")
    variant["expected_evidence"]["all_of"][0]["candidate_evidence"]["primary"]["landmark"]["accessible_name"] = "Main"

  assert score_counterfactual(runs["seeded"], CASE, "half", tmp_path, one_half) == (0, 0)
  check_single_fault(
    runs["clean"], runs["seeded"], "FP-S001", scope=("primary-navigation", "account-sections-navigation")
  )
