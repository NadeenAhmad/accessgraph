"""fp-sem-008: all Amount cells are associated with the Category header (table-header-association-mismatch)."""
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

CASE = "fp-sem-008"
ROWS = '[data-testid="transactions-table"] tbody tr'
CELLS_JS = (
  "rows => rows.map(row => [row.querySelector('td.amount').textContent,"
  " row.querySelector('td.amount').getAttribute('headers'), row.querySelectorAll('td')[1].getAttribute('headers')])"
)


def test_fp_sem_008_is_registered_as_initial_transactions_case():
  assert_registered(CASE, "finance.transactions.amountCells", "columnHeaderId")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S002"], "routes": ["/transactions"]}


def test_fp_sem_008_only_seeded_amount_column_association_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="transactions",
      focused_state_name="transactions", action_path=["open Transactions"],
      inspect=lambda page: page.locator(ROWS).evaluate_all(CELLS_JS),
    ))

  assert len(seen["clean"]) == len(seen["seeded"]) == 10
  assert seen["clean"][0] == ["-3.80", "row-e30 col-amount", "row-e30 col-category"]
  assert seen["seeded"][0] == ["-3.80", "row-e30 col-category", "row-e30 col-category"]
  assert all(headers.endswith(" col-amount") for _, headers, _ in seen["clean"])
  assert all(headers.endswith(" col-category") for _, headers, _ in seen["seeded"])
  # Category cells and amount values are identical in both runs.
  assert [(text, category) for text, _, category in seen["clean"]] == [
    (text, category) for text, _, category in seen["seeded"]
  ]

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the same wrong column header expected on the row's Date cell does not match.
  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, lambda v: v["expected_evidence"][
    "data_cell"].update(text="30 March 2026", column_index=0)) == (0, 0)
  check_single_fault(
    runs["clean"], runs["seeded"], "FP-S002", selectors=('[data-testid="transactions-table"] td.amount',)
  )
