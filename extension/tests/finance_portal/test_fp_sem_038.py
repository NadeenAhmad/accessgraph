"""fp-sem-038: amount above balance gets a minimum-amount error (error-message-mismatch)."""
from __future__ import annotations

from extension.scripts.finance_portal.runner import fill_canonical_transfer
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

CASE = "fp-sem-038"


def submit_amount(amount: str):
  async def interact(page):
    await fill_canonical_transfer(page, amount=amount)
    await page.get_by_role("button", name="Review transfer").click()
    await page.get_by_test_id("error-summary").wait_for()

  return interact


async def inspect(page):
  return {
    "value": await page.get_by_test_id("amount").input_value(),
    "invalid": await page.get_by_test_id("amount").get_attribute("aria-invalid"),
    "error": " ".join((await page.get_by_test_id("amount-error").inner_text()).split()),
    "summary": await page.get_by_test_id("error-summary").locator("li").all_inner_texts(),
  }


def test_fp_sem_038_is_registered_as_validation_case():
  assert_registered(CASE, "finance.transfer.amount", "validationMessage")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S003"], "routes": ["/transfer"]}


def test_fp_sem_038_only_seeded_constraint_message_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded", "clean-below-minimum")}
  seen = {}
  for label, profile, amount in (("clean", CLEAN, "900"), ("seeded", profile_for(CASE), "900"), ("clean-below-minimum", CLEAN, "0.50")):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="transfer",
      focused_state_name="transfer-amount-error", action_path=["enter transfer details", f"amount {amount}", "Review transfer"],
      interact=submit_amount(amount), inspect=inspect,
    ))

  clean_message = "Amount cannot be more than your available balance (600.00 euros)."
  assert seen["clean"] == {"value": "900", "invalid": "true", "error": f"Error: {clean_message}", "summary": [clean_message]}
  seeded_message = "Amount must be at least 1.00 euro."
  assert seen["seeded"] == {"value": "900", "invalid": "true", "error": f"Error: {seeded_message}", "summary": [seeded_message]}
  # The same minimum message is correct for an amount below 1.00 euro.
  assert seen["clean-below-minimum"]["error"] == f"Error: {seeded_message}"

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the legitimate below-minimum error (native range underflow) does not match.
  assert score(runs["clean-below-minimum"], CASE, "below-minimum") == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S003", scope=("amount-error", "error-summary-amount"))
