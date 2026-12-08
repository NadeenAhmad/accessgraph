"""fp-sem-010: Show filters button reveals the export options (widget-label-purpose-mismatch)."""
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

CASE = "fp-sem-010"


async def show_filters(page):
  await page.get_by_role("button", name="Show filters").click()
  await page.locator('[data-testid="show-filters"][aria-expanded="true"]').wait_for()


async def inspect(page):
  button = page.get_by_test_id("show-filters")
  return {
    "label": await button.inner_text(),
    "controls": await button.get_attribute("aria-controls"),
    "filters_visible": await page.get_by_test_id("filters-panel").is_visible(),
    "export_visible": await page.get_by_test_id("export-panel").is_visible(),
  }


def test_fp_sem_010_is_registered_as_post_interaction_case():
  assert_registered(CASE, "finance.transactions.showFilters", "controlsPanel")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S002"], "routes": ["/transactions"]}


def test_fp_sem_010_only_seeded_revealed_content_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded", "seeded-closed")}
  seen = {}
  for label, profile, interact in (
    ("clean", CLEAN, show_filters),
    ("seeded", profile_for(CASE), show_filters),
    ("seeded-closed", profile_for(CASE), None),
  ):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="transactions",
      focused_state_name="transactions-filters-open" if interact else "transactions",
      action_path=["open Transactions", "activate Show filters"] if interact else ["open Transactions"],
      interact=interact, inspect=inspect,
    ))

  assert seen["clean"] == {"label": "Show filters", "controls": "filters-panel", "filters_visible": True, "export_visible": False}
  assert seen["seeded"] == {"label": "Show filters", "controls": "export-panel", "filters_visible": False, "export_visible": True}
  assert seen["seeded-closed"]["filters_visible"] is seen["seeded-closed"]["export_visible"] is False

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  assert score(runs["seeded-closed"], CASE, "closed") == (0, 0)
  # Counterfactual: the neighbouring Export options button (which legitimately controls the panel) does not match.
  def retarget(variant):
    variant["expected_evidence"].update(selector_hint='[data-testid="export-options"]', attributes={"accessible_name": "Export options"})
    variant["expected_evidence"]["candidate_evidence"]["primary"]["widget"]["accessible_name"] = "Export options"

  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, retarget) == (0, 0)
  check_single_fault(
    runs["clean"], runs["seeded"], "FP-S002", scope=("show-filters", "filters-panel", "export-panel")
  )
