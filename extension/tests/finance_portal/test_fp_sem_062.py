"""fp-sem-062: More actions item Rename account opens Close account (widget-label-purpose-mismatch, graph context)."""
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

CASE = "fp-sem-062"


async def open_more_actions(page):
  await page.get_by_role("button", name="More actions").click()
  await page.get_by_role("menuitem", name="Rename account").wait_for()


async def settle(page):
  await page.get_by_role("dialog").wait_for()


async def inspect(page):
  dialog = page.get_by_role("dialog")
  return {"title": await dialog.locator("h2").inner_text(), "buttons": await dialog.get_by_role("button").all_inner_texts()}


def test_fp_sem_062_requires_the_observed_result_state():
  assert_registered(CASE, "finance.accounts.renameAction", "opensDialog")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S001"], "routes": ["/accounts"]}


def test_fp_sem_062_only_observed_wrong_dialog_is_recovered(finance_spa, finance_browser, tmp_path):
  seen = {}
  for label, profile, destination_state in (
    ("source-only", profile_for(CASE), None),
    ("clean", CLEAN, "accounts"),
    ("seeded", profile_for(CASE), "accounts"),
  ):
    manifest, seen[label] = run_async(finance_browser, acquire_transition(
      finance_browser, finance_spa.base_url, tmp_path / label, profile=profile, state="accounts",
      source_name="accounts-more-actions-open", trigger_testid="action-rename",
      transition_text="activate Rename account", destination_state=destination_state,
      interact=open_more_actions, settle=settle, inspect=inspect,
    ))
    assert manifest["transition_count"] == (0 if destination_state is None else 1)

  assert seen["clean"] == {"title": "Rename account", "buttons": ["Save name", "Cancel"]}
  assert seen["seeded"] == {"title": "Close account?", "buttons": ["Close account", "Cancel"]}

  assert score(tmp_path / "clean", CASE, "clean") == (0, 0)
  assert score(tmp_path / "seeded", CASE, "seeded") == (1, 1)
  # Without the observed transition the unchanged menu item is not enough.
  assert score(tmp_path / "source-only", CASE, "source-only") == (0, 0)
  # Source states (menu open) are identical before activation.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "state_0000")
