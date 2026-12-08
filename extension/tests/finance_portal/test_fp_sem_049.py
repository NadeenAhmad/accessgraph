"""fp-sem-049: statement cell associated with the corner Account header (table-header-association-mismatch)."""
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

CASE = "fp-sem-049"
TARGET = '[data-testid="summary-everyday-jan-in"]'
CLEAN_HEADERS = "h-everyday h-jan h-jan-in"
SEEDED_HEADERS = "h-everyday h-jan h-account"


async def inspect(page):
  return {
    "text": await page.locator(TARGET).inner_text(),
    "headers": await page.locator(TARGET).get_attribute("headers"),
    "corner": await page.locator("#h-account").inner_text(),
  }


def test_fp_sem_049_is_registered_as_initial_statements_case():
  assert_registered(CASE, "finance.statements.everydayJanuaryIn", "headerIds")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S006"], "routes": ["/statements"]}
  assert variant["expected_evidence"]["data_cell"]["header_ids"] == SEEDED_HEADERS.split()


def test_fp_sem_049_only_seeded_corner_header_association_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="statements",
      focused_state_name="statements", action_path=["open Statements"], inspect=inspect,
    ))

  assert seen["clean"] == {"text": "2,400.00", "headers": CLEAN_HEADERS, "corner": "Account"}
  assert seen["seeded"] == {"text": "2,400.00", "headers": SEEDED_HEADERS, "corner": "Account"}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the corner header expected on the neighbouring February Money in cell (also 2,400.00) does not match.
  def retarget(variant):
    variant["expected_evidence"]["data_cell"].update(header_ids=["h-everyday", "h-feb", "h-account"], column_index=3)

  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, retarget) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S006", scope=("summary-everyday-jan-in",))
