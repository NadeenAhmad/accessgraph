"""fp-sem-015: failed-status icon is described as Completed (image-alt-not-descriptive)."""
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

CASE = "fp-sem-015"


async def inspect(page):
  row = page.get_by_test_id("failed-transaction")
  return {
    "alt": await page.get_by_test_id("failed-status-icon").get_attribute("alt"),
    "src": await page.get_by_test_id("failed-status-icon").get_attribute("src"),
    "row": " ".join((await row.inner_text()).split()),
    "pending_alts": await page.get_by_test_id("pending-section").locator("img").evaluate_all(
      "images => images.map(image => image.alt)"
    ),
  }


def test_fp_sem_015_is_registered_as_initial_transactions_case():
  assert_registered(CASE, "finance.transactions.failedIcon", "alt")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S002"], "routes": ["/transactions"]}


def test_fp_sem_015_only_seeded_status_icon_alt_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="transactions",
      focused_state_name="transactions", action_path=["open Transactions"], inspect=inspect,
    ))

  row = "29 March 2026 Transfer to L. Brandt -120.00 Payment failed. No money left your account."
  assert seen["clean"] == {"alt": "Failed", "src": "/images/status-failed.svg", "row": row, "pending_alts": ["Pending", "Pending"]}
  assert seen["seeded"] == {"alt": "Completed", "src": "/images/status-failed.svg", "row": row, "pending_alts": ["Pending", "Pending"]}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the expectation moved to a neighbouring pending-status icon does not match.
  def retarget(variant):
    variant["expected_evidence"].update(selector_hint="", attribute_contains={"src": "/images/status-pending.svg"})

  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, retarget) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S002", scope=("failed-status-icon",))
