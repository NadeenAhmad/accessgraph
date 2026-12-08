"""fp-sem-060: Repeat this transfer prefills a different transfer (button-label-mismatch, graph context)."""
from __future__ import annotations

from extension.tests.finance_portal.helpers import (
  CLEAN,
  acquire_transition,
  assert_registered,
  check_single_fault,
  profile_for,
  registry_variant,
  run_async,
  score,
)

CASE = "fp-sem-060"


async def settle(page):
  await page.wait_for_url("**/transfer")
  await page.get_by_test_id("transfer-notice").wait_for()


async def inspect(page):
  return {
    "notice": await page.get_by_test_id("transfer-notice").inner_text(),
    "recipient": await page.get_by_label("Recipient name").input_value(),
    "amount": await page.get_by_label("Amount", exact=True).input_value(),
  }


def test_fp_sem_060_requires_the_observed_result_state():
  assert_registered(CASE, "finance.transactions.repeatRent", "repeatedPayment")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S002"], "routes": ["/transactions"]}


def test_fp_sem_060_only_observed_wrong_prefill_is_recovered(finance_spa, finance_browser, tmp_path):
  seen = {}
  for label, profile, destination_state in (
    ("source-only", profile_for(CASE), None),
    ("clean", CLEAN, "transfer"),
    ("seeded", profile_for(CASE), "transfer"),
  ):
    manifest, seen[label] = run_async(finance_browser, acquire_transition(
      finance_browser, finance_spa.base_url, tmp_path / label, profile=profile, state="transactions",
      source_name="transactions", trigger_testid="repeat-rent", transition_text="activate Repeat this transfer (Rent)",
      destination_state=destination_state, settle=settle, inspect=inspect,
    ))
    assert manifest["transition_count"] == (0 if destination_state is None else 1)

  assert seen["clean"] == {
    "notice": "Repeating your transfer to Lindenhof (Rent): 820.00 euros.", "recipient": "Lindenhof", "amount": "820",
  }
  assert seen["seeded"] == {
    "notice": "Repeating your transfer to Kraftwerk (Gym membership): 29.00 euros.", "recipient": "Kraftwerk", "amount": "29",
  }

  assert score(tmp_path / "clean", CASE, "clean") == (0, 0)
  assert score(tmp_path / "seeded", CASE, "seeded") == (1, 1)
  # Without the observed transition the unchanged Rent row and button are not enough.
  assert score(tmp_path / "source-only", CASE, "source-only") == (0, 0)
  # Source states are identical before activation.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "state_0000")
