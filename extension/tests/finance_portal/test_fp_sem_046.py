"""fp-sem-046: one-time code field declares telephone (autocomplete-purpose-mismatch)."""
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

CASE = "fp-sem-046"


async def inspect(page):
  field = page.get_by_label("One-time code")
  return {
    "autocomplete": await field.get_attribute("autocomplete"),
    "inputmode": await field.get_attribute("inputmode"),
    "hint": await page.locator("#one-time-code-hint").inner_text(),
  }


def test_fp_sem_046_is_registered_as_initial_profile_case():
  assert_registered(CASE, "finance.profile.oneTimeCode", "autocomplete")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S007"], "routes": ["/profile"]}


def test_fp_sem_046_only_seeded_code_autocomplete_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="profile",
      focused_state_name="profile", action_path=["open Profile"], inspect=inspect,
    ))

  code = {"inputmode": "numeric", "hint": "Enter the 6 digits from the SMS."}
  assert seen["clean"] == {"autocomplete": "one-time-code", **code}
  assert seen["seeded"] == {"autocomplete": "tel", **code}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the same wrong purpose expected on the neighbouring New password field does not match.
  def retarget(variant):
    evidence = variant["expected_evidence"]
    evidence.update(selector_hint="input#new-password", control={"id": "new-password"})
    evidence["attributes"].update(type="password", accessible_name="New password")

  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, retarget) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S007", scope=("one-time-code",))
