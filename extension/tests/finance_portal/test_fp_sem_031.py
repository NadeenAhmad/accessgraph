"""fp-sem-031: Pay button shows a different amount than the transfer (button-label-mismatch)."""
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

CASE = "fp-sem-031"


async def inspect(page):
  return {
    "amount": await page.get_by_test_id("summary-amount").inner_text(),
    "total": await page.get_by_test_id("total-to-pay").inner_text(),
    "button": await page.get_by_test_id("pay-button").inner_text(),
  }


def test_fp_sem_031_is_registered_as_review_step_case():
  assert_registered(CASE, "finance.transfer.payButton", "text")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S004"], "routes": ["/transfer/review"]}


def test_fp_sem_031_only_seeded_pay_label_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="transfer-review",
      focused_state_name="transfer-review", inspect=inspect,
      action_path=["enter Jordan Weber, 12345678, amount 500", "Review transfer"],
    ))

  assert seen["clean"] == {"amount": "500.00 euros", "total": "Total to pay: 500.00 euros", "button": "Pay 500.00 euros"}
  assert seen["seeded"] == {"amount": "500.00 euros", "total": "Total to pay: 500.00 euros", "button": "Pay 50.00 euros"}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the seeded label expected on the neighbouring Change details button does not match.
  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, lambda v: v["expected_evidence"].update(
    selector_hint='[data-testid="change-transfer"]')) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S004", scope=("pay-button",))
