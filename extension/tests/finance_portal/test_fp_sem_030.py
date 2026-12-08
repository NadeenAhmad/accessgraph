"""fp-sem-030: Increase amount button decreases the amount (button-label-mismatch, graph context)."""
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

CASE = "fp-sem-030"


async def enter_fifty(page):
  await page.get_by_label("Amount", exact=True).fill("50")


async def settle(page):
  await page.locator('[data-testid="amount-status"]:not(:empty)').wait_for()


async def inspect(page):
  return {
    "amount": await page.get_by_label("Amount", exact=True).input_value(),
    "status": await page.get_by_test_id("amount-status").inner_text(),
  }


def test_fp_sem_030_requires_the_observed_result_state():
  assert_registered(CASE, "finance.transfer.increaseAmount", "stepDelta")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S003"], "routes": ["/transfer"]}


def test_fp_sem_030_only_observed_decrease_is_recovered(finance_spa, finance_browser, tmp_path):
  seen = {}
  for label, profile, destination_state in (
    ("source-only", profile_for(CASE), None),
    ("clean", CLEAN, "transfer"),
    ("seeded", profile_for(CASE), "transfer"),
  ):
    manifest, seen[label] = run_async(finance_browser, acquire_transition(
      finance_browser, finance_spa.base_url, tmp_path / label, profile=profile, state="transfer",
      source_name="transfer-amount-50", trigger_testid="increase-amount",
      transition_text="activate Increase amount by 10 euros", destination_state=destination_state,
      interact=enter_fifty, settle=settle, inspect=inspect,
    ))
    assert manifest["transition_count"] == (0 if destination_state is None else 1)

  assert seen["clean"] == {"amount": "60", "status": "Amount changed from 50.00 to 60.00 euros."}
  assert seen["seeded"] == {"amount": "40", "status": "Amount changed from 50.00 to 40.00 euros."}

  assert score(tmp_path / "clean", CASE, "clean") == (0, 0)
  assert score(tmp_path / "seeded", CASE, "seeded") == (1, 1)
  # Without the observed transition the unchanged button is not enough.
  assert score(tmp_path / "source-only", CASE, "source-only") == (0, 0)
  # Source states (amount 50, before activation) are identical.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "state_0000")
