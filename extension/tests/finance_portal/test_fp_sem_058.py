"""fp-sem-058: Send code by SMS sends the code by email (button-label-mismatch, graph context)."""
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

CASE = "fp-sem-058"


async def settle(page):
  await page.locator('[data-testid="code-status"]:not(:empty)').wait_for()


async def inspect(page):
  return {
    "label": await page.get_by_test_id("send-code-sms").inner_text(),
    "status": await page.get_by_test_id("code-status").inner_text(),
  }


def test_fp_sem_058_requires_the_observed_result_state():
  assert_registered(CASE, "finance.profile.sendCodeSms", "deliveryChannel")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S007"], "routes": ["/profile"]}


def test_fp_sem_058_only_observed_wrong_channel_is_recovered(finance_spa, finance_browser, tmp_path):
  seen = {}
  for label, profile, destination_state in (
    ("source-only", profile_for(CASE), None),
    ("clean", CLEAN, "profile"),
    ("seeded", profile_for(CASE), "profile"),
  ):
    manifest, seen[label] = run_async(finance_browser, acquire_transition(
      finance_browser, finance_spa.base_url, tmp_path / label, profile=profile, state="profile",
      source_name="profile", trigger_testid="send-code-sms", transition_text="activate Send code by SMS",
      destination_state=destination_state, settle=settle, inspect=inspect,
    ))
    assert manifest["transition_count"] == (0 if destination_state is None else 1)

  assert seen["clean"] == {"label": "Send code by SMS", "status": "Code sent by SMS to the phone ending 21."}
  assert seen["seeded"] == {"label": "Send code by SMS", "status": "Code sent to your email address."}

  assert score(tmp_path / "clean", CASE, "clean") == (0, 0)
  assert score(tmp_path / "seeded", CASE, "seeded") == (1, 1)
  # Without the observed transition the unchanged button is not enough.
  assert score(tmp_path / "source-only", CASE, "source-only") == (0, 0)
  # Source states are identical before activation.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "state_0000")
