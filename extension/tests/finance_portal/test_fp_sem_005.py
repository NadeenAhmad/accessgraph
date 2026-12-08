"""fp-sem-005: Money in cell associated with the Money out sub-header (table-header-association-mismatch)."""
from __future__ import annotations

from extension.tests.finance_portal.helpers import (
  CLEAN,
  acquire,
  assert_registered,
  build_candidates,
  check_single_fault,
  profile_for,
  registry_variant,
  run_async,
  score,
  score_counterfactual,
)

CASE = "fp-sem-005"
TARGET = '[data-testid="summary-everyday-mar-in"]'
NEIGHBOUR = '[data-testid="summary-everyday-mar-out"]'
CLEAN_HEADERS = "h-everyday h-mar h-mar-in"
SEEDED_HEADERS = "h-everyday h-mar h-mar-out"


def test_fp_sem_005_is_registered_as_initial_statements_case():
  assert_registered(CASE, "finance.statements.everydayMarchIn", "headerIds")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S006"], "routes": ["/statements"]}
  assert variant["expected_evidence"]["data_cell"]["header_ids"] == SEEDED_HEADERS.split()


def test_fp_sem_005_only_seeded_header_association_is_recovered(finance_spa, finance_browser, tmp_path):
  async def inspect(page):
    return {
      "text": await page.locator(TARGET).inner_text(),
      "headers": await page.locator(TARGET).get_attribute("headers"),
      "neighbour": await page.locator(NEIGHBOUR).get_attribute("headers"),
    }

  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="statements",
      focused_state_name="statements", action_path=["open Statements"], inspect=inspect,
    ))

  assert seen["clean"] == {"text": "2,831.20", "headers": CLEAN_HEADERS, "neighbour": "h-everyday h-mar h-mar-out"}
  assert seen["seeded"] == {"text": "2,831.20", "headers": SEEDED_HEADERS, "neighbour": "h-everyday h-mar h-mar-out"}

  for label, expected in (("clean", CLEAN_HEADERS), ("seeded", SEEDED_HEADERS)):
    candidates = build_candidates(runs[label], "table-header-association-mismatch")
    assert len(candidates) == 1
    cells = candidates[0]["evidence"]["supporting"]["table_header_association_context_v1"]["associated_data_cells"]
    target = [cell for cell in cells if (cell["row_index"], cell["column_index"]) == (2, 5)]
    assert [cell["header_ids"] for cell in target] == [expected.split()]

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the same wrong sub-header expected on the Savings row's March cell does not match.
  def retarget(variant):
    variant["expected_evidence"]["data_cell"].update(
      text="254.10", header_ids=["h-savings", "h-mar", "h-mar-out"], row_index=3
    )

  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, retarget) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S006", scope=("summary-everyday-mar-in",))
