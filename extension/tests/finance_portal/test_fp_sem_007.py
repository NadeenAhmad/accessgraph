"""fp-sem-007: Amount row-header associations go stale after sorting (table-header-association-mismatch)."""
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

CASE = "fp-sem-007"
ROWS = '[data-testid="transactions-table"] tbody tr'
AMOUNTS_JS = (
  "rows => rows.slice(0, 3).map(row => [row.querySelector('th').textContent,"
  " row.querySelector('td.amount').textContent, row.querySelector('td.amount').getAttribute('headers')])"
)


async def sort_by_amount(page):
  await page.get_by_role("button", name="Amount").click()
  await page.locator('[data-testid="column-amount"][aria-sort="ascending"]').wait_for()


def test_fp_sem_007_is_registered_as_post_sort_case():
  assert_registered(CASE, "finance.transactions.amountCells", "rowHeaderSource")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S002"], "routes": ["/transactions"]}


def test_fp_sem_007_only_seeded_stale_row_headers_are_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded", "seeded-unsorted")}
  seen = {}
  for label, profile, interact in (
    ("clean", CLEAN, sort_by_amount),
    ("seeded", profile_for(CASE), sort_by_amount),
    ("seeded-unsorted", profile_for(CASE), None),
  ):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="transactions",
      focused_state_name="transactions-sorted-by-amount" if interact else "transactions",
      action_path=["open Transactions", "sort by Amount"] if interact else ["open Transactions"],
      interact=interact, inspect=lambda page: page.locator(ROWS).evaluate_all(AMOUNTS_JS),
    ))

  assert seen["clean"] == [
    ["Rent Lindenhof", "-820.00", "row-e22 col-amount"],
    ["Electricity Stadtwerke", "-72.40", "row-e25 col-amount"],
    ["Supermarket Krone", "-61.10", "row-e18 col-amount"],
  ]
  assert seen["seeded"] == [
    ["Rent Lindenhof", "-820.00", "row-e29 col-amount"],
    ["Electricity Stadtwerke", "-72.40", "row-e27 col-amount"],
    ["Supermarket Krone", "-61.10", "row-e25 col-amount"],
  ]
  # Before sorting, the seeded table keeps correct associations (the fault needs the sort).
  assert seen["seeded-unsorted"][0] == ["Coffee at Bean There", "-3.80", "row-e30 col-amount"]

  candidates = build_candidates(runs["seeded"], "table-header-association-mismatch")
  cells = candidates[0]["evidence"]["supporting"]["table_header_association_context_v1"]["associated_data_cells"]
  assert {"text": "-820.00", "header_ids": ["row-e29", "col-amount"]}.items() <= cells[2].items()

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  assert score(runs["seeded-unsorted"], CASE, "unsorted") == (0, 0)
  # Counterfactual: the stale header expected on the neighbouring Category cell does not match.
  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, lambda v: v["expected_evidence"][
    "data_cell"].update(text="Housing", header_ids=["row-e29", "col-category"], column_index=2)) == (0, 0)
  check_single_fault(
    runs["clean"], runs["seeded"], "FP-S002", selectors=('[data-testid="transactions-table"] td.amount',)
  )
