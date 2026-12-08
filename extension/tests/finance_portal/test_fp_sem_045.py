"""fp-sem-045: new password field declares current-password (autocomplete-purpose-mismatch)."""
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

CASE = "fp-sem-045"


async def inspect(page):
  return {
    "current": await page.get_by_label("Current password").get_attribute("autocomplete"),
    "new": await page.get_by_label("New password").get_attribute("autocomplete"),
    "strength": await page.get_by_test_id("new-password-strength").inner_text(),
  }


def test_fp_sem_045_is_registered_as_initial_profile_case():
  assert_registered(CASE, "finance.profile.newPassword", "autocomplete")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S007"], "routes": ["/profile"]}


def test_fp_sem_045_only_seeded_new_password_autocomplete_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="profile",
      focused_state_name="profile", action_path=["open Profile"], inspect=inspect,
    ))

  assert seen["clean"] == {"current": "current-password", "new": "new-password", "strength": "Password strength: not entered"}
  assert seen["seeded"] == {"current": "current-password", "new": "current-password", "strength": "Password strength: not entered"}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the Current password field, which legitimately declares current-password, does not match.
  def retarget(variant):
    evidence = variant["expected_evidence"]
    evidence.update(selector_hint="input#current-password", control={"id": "current-password"})
    evidence["attributes"]["accessible_name"] = "Current password"

  assert score_counterfactual(runs["seeded"], CASE, "current-field", tmp_path, retarget) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S007", scope=("new-password",))
