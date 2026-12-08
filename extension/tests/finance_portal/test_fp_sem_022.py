"""fp-sem-022: Offers region is named Security notices (landmark-purpose-mismatch)."""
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

CASE = "fp-sem-022"


async def inspect(page):
  region = page.get_by_test_id("offers-region")
  return {
    "name": await region.get_attribute("aria-label"),
    "heading": await region.locator("h2").inner_text(),
    "offers": await region.locator("li").count(),
  }


def test_fp_sem_022_is_registered_as_initial_accounts_case():
  assert_registered(CASE, "finance.accounts.offersRegion", "accessibleName")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S001"], "routes": ["/accounts"]}


def test_fp_sem_022_only_seeded_region_name_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="accounts",
      focused_state_name="accounts", action_path=["open Accounts"], inspect=inspect,
    ))

  assert seen["clean"] == {"name": "Offers", "heading": "Cashback and savings offers", "offers": 2}
  assert seen["seeded"] == {"name": "Security notices", "heading": "Cashback and savings offers", "offers": 2}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the expectation moved to the neighbouring Your accounts region does not match.
  def retarget(variant):
    variant["expected_evidence"].update(selector_hint="", attribute_contains={"text": "Your accounts"})

  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, retarget) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S001", scope=("offers-region",))
  assert_dom_differs_only_by(runs["clean"], runs["seeded"], 'aria-label="Offers"', 'aria-label="Security notices"')
