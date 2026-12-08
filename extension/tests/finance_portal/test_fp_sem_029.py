"""fp-sem-029: Freeze card button cancels the card (button-label-mismatch, graph context)."""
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

CASE = "fp-sem-029"


async def settle(page):
  await page.get_by_test_id("card-result").wait_for()


async def inspect(page):
  return {
    "status": await page.get_by_test_id("card-status").inner_text(),
    "result": " ".join((await page.get_by_test_id("card-result").inner_text()).split()),
    "unfreeze": await page.get_by_role("button", name="Unfreeze card").count(),
  }


def test_fp_sem_029_requires_the_observed_result_state():
  assert_registered(CASE, "finance.accounts.freezeCard", "activationResult")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S001"], "routes": ["/accounts"]}


def test_fp_sem_029_only_observed_cancellation_is_recovered(finance_spa, finance_browser, tmp_path):
  seen = {}
  for label, profile, destination_state in (
    ("source-only", profile_for(CASE), None),
    ("clean", CLEAN, "accounts"),
    ("seeded", profile_for(CASE), "accounts"),
  ):
    manifest, seen[label] = run_async(finance_browser, acquire_transition(
      finance_browser, finance_spa.base_url, tmp_path / label, profile=profile, state="accounts",
      source_name="accounts", trigger_testid="freeze-card", transition_text="activate Freeze card",
      destination_state=destination_state, settle=settle, inspect=inspect,
    ))
    assert manifest["transition_count"] == (0 if destination_state is None else 1)

  assert seen["clean"] == {
    "status": "Card frozen",
    "result": "Card frozen Payments with this card are paused. You can unfreeze it at any time. Unfreeze card",
    "unfreeze": 1,
  }
  assert seen["seeded"] == {
    "status": "Card cancelled",
    "result": "Card cancelled Card cancelled, a replacement card has been ordered.",
    "unfreeze": 0,
  }

  assert score(tmp_path / "clean", CASE, "clean") == (0, 0)
  assert score(tmp_path / "seeded", CASE, "seeded") == (1, 1)
  # Without the observed transition the unchanged Freeze card button is not enough.
  assert score(tmp_path / "source-only", CASE, "source-only") == (0, 0)
  # Source states are identical: the label and the card section are unchanged before activation.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "state_0000")
