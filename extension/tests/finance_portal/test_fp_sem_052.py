"""fp-sem-052: too-short new password gets a missing-number error (error-message-mismatch)."""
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
)

CASE = "fp-sem-052"


def change_password_to(value: str):
  async def interact(page):
    await page.get_by_label("New password").fill(value)
    await page.get_by_role("button", name="Change password").click()
    await page.get_by_test_id("new-password-error").wait_for()

  return interact


async def inspect(page):
  field = page.get_by_label("New password")
  return {
    "error": " ".join((await page.get_by_test_id("new-password-error").inner_text()).split()),
    "invalid": await field.get_attribute("aria-invalid"),
    "strength": await page.get_by_test_id("new-password-strength").inner_text(),
    "too_short": await field.evaluate("input => input.validity.tooShort"),
  }


def test_fp_sem_052_is_registered_as_validation_case():
  assert_registered(CASE, "finance.profile.newPassword", "validationMessage")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S007"], "routes": ["/profile"]}


def test_fp_sem_052_only_seeded_rule_message_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded", "clean-no-number")}
  seen = {}
  for label, profile, value in (
    ("clean", CLEAN, "abc1"), ("seeded", profile_for(CASE), "abc1"), ("clean-no-number", CLEAN, "abcdefghijkl"),
  ):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="profile",
      focused_state_name="profile-password-error", action_path=["open Profile", f"new password {value}", "Change password"],
      interact=change_password_to(value), inspect=inspect,
    ))

  weak = {"invalid": "true", "strength": "Password strength: weak", "too_short": True}
  assert seen["clean"] == {"error": "Error: Use at least 12 characters.", **weak}
  assert seen["seeded"] == {"error": "Error: Include at least one number.", **weak}
  # A 12-letter password without a number legitimately gets the missing-number message.
  assert seen["clean-no-number"] == {
    "error": "Error: Include at least one number.", "invalid": "true", "strength": "Password strength: strong", "too_short": False,
  }

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the legitimate missing-number error (pattern mismatch, strong length) does not match.
  assert score(runs["clean-no-number"], CASE, "no-number") == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S007", scope=("new-password-error",))
