"""fp-sem-063: Paperless statements switch turns on marketing emails (widget-label-purpose-mismatch, graph context)."""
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

CASE = "fp-sem-063"


async def settle(page):
  await page.locator('[data-testid="delivery-status"]:not(:empty)').wait_for()


async def inspect(page):
  return {
    "checked": await page.get_by_role("switch", name="Paperless statements").get_attribute("aria-checked"),
    "status": await page.get_by_test_id("delivery-status").inner_text(),
    "marketing": await page.get_by_test_id("marketing-setting").inner_text(),
  }


def test_fp_sem_063_requires_the_observed_result_state():
  assert_registered(CASE, "finance.profile.paperlessSwitch", "toggledSetting")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S007"], "routes": ["/profile"]}


def test_fp_sem_063_only_observed_wrong_setting_is_recovered(finance_spa, finance_browser, tmp_path):
  seen = {}
  for label, profile, destination_state in (
    ("source-only", profile_for(CASE), None),
    ("clean", CLEAN, "profile"),
    ("seeded", profile_for(CASE), "profile"),
  ):
    manifest, seen[label] = run_async(finance_browser, acquire_transition(
      finance_browser, finance_spa.base_url, tmp_path / label, profile=profile, state="profile",
      source_name="profile", trigger_testid="paperless-switch", transition_text="toggle Paperless statements",
      destination_state=destination_state, settle=settle, inspect=inspect,
    ))
    assert manifest["transition_count"] == (0 if destination_state is None else 1)

  assert seen["clean"] == {"checked": "true", "status": "Paperless statements on", "marketing": "Marketing emails off"}
  assert seen["seeded"] == {"checked": "false", "status": "Marketing emails on", "marketing": "Marketing emails on"}

  assert score(tmp_path / "clean", CASE, "clean") == (0, 0)
  assert score(tmp_path / "seeded", CASE, "seeded") == (1, 1)
  # Without the observed transition the unchanged switch is not enough.
  assert score(tmp_path / "source-only", CASE, "source-only") == (0, 0)
  # Source states are identical before activation.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "state_0000")
