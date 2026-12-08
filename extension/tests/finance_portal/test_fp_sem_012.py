"""fp-sem-012: Yearly view option shows the monthly chart (widget-label-purpose-mismatch)."""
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

CASE = "fp-sem-012"


async def select_yearly(page):
  await page.get_by_role("radio", name="Yearly").click()
  await page.locator('[data-testid="view-yearly"][aria-checked="true"]').wait_for()


async def inspect(page):
  return {
    "yearly_checked": await page.get_by_test_id("view-yearly").get_attribute("aria-checked"),
    "caption": await page.get_by_test_id("spending-chart-caption").inner_text(),
    "image": await page.get_by_test_id("spending-chart-image").get_attribute("src"),
  }


def test_fp_sem_012_is_registered_as_post_interaction_case():
  assert_registered(CASE, "finance.accounts.viewYearly", "resultView")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S001"], "routes": ["/accounts"]}


def test_fp_sem_012_only_seeded_view_result_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded", "clean-initial")}
  seen = {}
  for label, profile, interact in (
    ("clean", CLEAN, select_yearly),
    ("seeded", profile_for(CASE), select_yearly),
    ("clean-initial", CLEAN, None),
  ):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="accounts",
      focused_state_name="accounts-yearly-view" if interact else "accounts",
      action_path=["open Accounts", "select Yearly view"] if interact else ["open Accounts"],
      interact=interact, inspect=inspect,
    ))

  assert seen["clean"] == {"yearly_checked": "true", "caption": "This year", "image": "/images/spending-year.svg"}
  assert seen["seeded"] == {"yearly_checked": "true", "caption": "This month", "image": "/images/spending-month.svg"}
  # The clean initial state legitimately shows This month with Monthly checked.
  assert seen["clean-initial"] == {"yearly_checked": "false", "caption": "This month", "image": "/images/spending-month.svg"}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  assert score(runs["clean-initial"], CASE, "clean-initial") == (0, 0)
  # Counterfactual: the neighbouring Monthly option (unchecked after the switch) does not match.
  def retarget(variant):
    variant["expected_evidence"].update(selector_hint='[data-testid="view-monthly"]', attributes={"accessible_name": "Monthly"})
    variant["expected_evidence"]["candidate_evidence"]["primary"]["widget"]["accessible_name"] = "Monthly"

  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, retarget) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S001", scope=("spending-chart",))
