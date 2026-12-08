"""fp-sem-011: Download statement menu button opens card actions (widget-label-purpose-mismatch)."""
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

CASE = "fp-sem-011"


async def open_menu(page):
  await page.get_by_role("button", name="Download statement").click()
  await page.get_by_role("menu").wait_for()


async def inspect(page):
  return {
    "label": await page.get_by_test_id("download-statement-menu-button").inner_text(),
    "expanded": await page.get_by_test_id("download-statement-menu-button").get_attribute("aria-expanded"),
    "items": await page.get_by_role("menuitem").all_inner_texts(),
  }


def test_fp_sem_011_is_registered_as_post_interaction_case():
  assert_registered(CASE, "finance.statements.downloadMenu", "menuItems")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S006"], "routes": ["/statements"]}


def test_fp_sem_011_only_seeded_menu_content_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded", "seeded-closed")}
  seen = {}
  for label, profile, interact in (
    ("clean", CLEAN, open_menu),
    ("seeded", profile_for(CASE), open_menu),
    ("seeded-closed", profile_for(CASE), None),
  ):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="statements",
      focused_state_name="statements-download-menu-open" if interact else "statements",
      action_path=["open Statements", "open Download statement menu"] if interact else ["open Statements"],
      interact=interact, inspect=inspect,
    ))

  assert seen["clean"] == {"label": "Download statement", "expanded": "true", "items": ["PDF", "CSV"]}
  assert seen["seeded"] == {
    "label": "Download statement", "expanded": "true",
    "items": ["Freeze card", "Report card lost", "Order new card"],
  }
  assert seen["seeded-closed"]["expanded"] == "false"

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  assert score(runs["seeded-closed"], CASE, "closed") == (0, 0)
  # Counterfactual: a clean-content expectation (PDF, CSV) does not match the seeded menu.
  assert score_counterfactual(runs["seeded"], CASE, "clean-content", tmp_path, lambda v: v["expected_evidence"][
    "candidate_evidence"]["supporting"]["widget_label_purpose_context_v1"]["controlled_or_revealed_content"][0].update(
      text_excerpt="PDF CSV")) == (0, 0)
  check_single_fault(
    runs["clean"], runs["seeded"], "FP-S006", scope=("download-statement-menu",)
  )
