"""fp-sem-059: Reset filters clears only the search text (button-label-mismatch, graph context)."""
from __future__ import annotations

import json
from copy import deepcopy

from extension.tests.finance_portal.helpers import (
  CLEAN,
  REGISTRY,
  acquire_transition,
  assert_registered,
  build_candidates,
  check_single_fault,
  profile_for,
  registry_variant,
  run_async,
  score,
)
from src.analysis.evaluation.seeded_scorer import SeededScorerOptions, score_seeded_experiment

CASE = "fp-sem-059"


def _score_candidate_counterfactual(run_dir, scratch, label, candidate):
  candidates_path = scratch / f"{label}.jsonl"
  candidates_path.parent.mkdir(parents=True, exist_ok=True)
  candidates_path.write_text(f"{json.dumps(candidate)}\n", encoding="utf-8")
  result = score_seeded_experiment(
    SeededScorerOptions(
      run_dir=run_dir,
      config_id=profile_for(CASE),
      registry_path=REGISTRY,
      candidates_path=candidates_path,
      score_run_id=f"{CASE}-counterfactual-{label}",
    )
  )
  counts = result.summary["counts"]
  return counts["recovered_seeds"], counts["matched_candidates"]


def _reset_candidate(run_dir):
  candidates = build_candidates(run_dir, "button-label-mismatch")
  matches = [
    candidate
    for candidate in candidates
    if candidate["evidence"]["supporting"]["button_action_context_v1"]["action_evidence"].get(
      "data_testid"
    ) == "reset-filters"
    and "destination_state_context_v1" in candidate["evidence"]["supporting"]
  ]
  assert len(matches) == 1
  return matches[0]


def _transactions_table(elements):
  matches = [
    element
    for element in elements
    if element.get("bucket") == "tables"
    and element.get("data_testid") == "transactions-table"
  ]
  assert len(matches) == 1
  return matches[0]


def _category_cells(table):
  return [
    cell
    for cell in table["data_cells"]
    if any(header.get("id") == "col-category" for header in cell.get("associated_headers", []))
  ]


def _source_elements(candidate):
  return candidate["evidence"]["supporting"]["source_state_context_v1"]["source_elements"]


def _destination(candidate):
  destinations = candidate["evidence"]["supporting"]["destination_state_context_v1"][
    "destinations"
  ]
  assert len(destinations) == 1
  return destinations[0]


async def search_and_filter(page):
  await page.get_by_label("Search transactions").fill("coffee")
  await page.get_by_role("button", name="Search", exact=True).click()
  await page.get_by_test_id("search-results").wait_for()
  await page.get_by_role("button", name="Show filters").click()
  await page.get_by_label("Category").select_option("Groceries")
  await page.get_by_test_id("apply-filters").click()
  await page.get_by_test_id("filter-status").filter(has_text="Filters applied").wait_for()


async def settle(page):
  await page.get_by_test_id("filter-status").filter(has_text="Filters reset").wait_for()


async def inspect(page):
  return {
    "status": await page.get_by_test_id("filter-status").inner_text(),
    "category": await page.get_by_label("Category").input_value(),
    "search_results": await page.get_by_test_id("search-results").count(),
    "range": await page.get_by_test_id("transactions-range").inner_text(),
  }


def test_fp_sem_059_requires_the_observed_result_state():
  assert_registered(CASE, "finance.transactions.resetFilters", "keepsCategory")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S002"], "routes": ["/transactions"]}


def test_fp_sem_059_only_observed_partial_reset_is_recovered(finance_spa, finance_browser, tmp_path):
  seen = {}
  for label, profile, destination_state in (
    ("source-only", profile_for(CASE), None),
    ("clean", CLEAN, "transactions"),
    ("seeded", profile_for(CASE), "transactions"),
  ):
    manifest, seen[label] = run_async(finance_browser, acquire_transition(
      finance_browser, finance_spa.base_url, tmp_path / label, profile=profile, state="transactions",
      source_name="transactions-filtered", trigger_testid="reset-filters", transition_text="activate Reset filters",
      destination_state=destination_state, interact=search_and_filter, settle=settle, inspect=inspect,
    ))
    assert manifest["transition_count"] == (0 if destination_state is None else 1)

  assert seen["clean"] == {
    "status": "Filters reset. Showing 30 transactions.", "category": "", "search_results": 0,
    "range": "Showing transactions 1 to 10 of 30",
  }
  assert seen["seeded"] == {
    "status": "Filters reset. Showing 6 transactions.", "category": "Groceries", "search_results": 0,
    "range": "Showing transactions 1 to 6 of 6",
  }

  assert score(tmp_path / "clean", CASE, "clean") == (0, 0)
  assert score(tmp_path / "seeded", CASE, "seeded") == (1, 1)
  # Without the observed transition the filtered source state is not enough.
  assert score(tmp_path / "source-only", CASE, "source-only") == (0, 0)

  candidate = _reset_candidate(tmp_path / "seeded")
  supporting = candidate["evidence"]["supporting"]
  source_context = supporting["source_state_context_v1"]
  transition = supporting["button_action_context_v1"]["action_evidence"][
    "matched_outgoing_transition"
  ]
  assert source_context["state_id"] == transition["from_state"] == "state_0000"
  assert supporting["destination_state_context_v1"]["source_state_id"] == "state_0000"
  assert _destination(candidate)["target_state_id"] == transition["to_state"] == "state_0001"
  source_table = _transactions_table(_source_elements(candidate))
  destination_table = _transactions_table(_destination(candidate)["target_elements"])
  for table in (source_table, destination_table):
    assert table["caption"] == "Everyday account, completed transactions 1 to 6 of 6"
    assert table["data_cell_count"] == 24
    assert table["row_count"] == 6
    category_cells = _category_cells(table)
    assert [(cell["row_index"], cell["text"]) for cell in category_cells] == [
      (1, "Groceries"),
      (2, "Groceries"),
      (3, "Groceries"),
      (4, "Groceries"),
      (5, "Groceries"),
      (6, "Groceries"),
    ]
  assert len(_source_elements(candidate)) <= 40
  assert len(_destination(candidate)["target_elements"]) <= 40
  assert _score_candidate_counterfactual(
    tmp_path / "seeded", tmp_path / "counterfactuals", "intended", candidate
  ) == (1, 1)

  mixed_destination = deepcopy(candidate)
  _category_cells(_transactions_table(_destination(mixed_destination)["target_elements"]))[2][
    "text"
  ] = "Utilities"
  assert _score_candidate_counterfactual(
    tmp_path / "seeded", tmp_path / "counterfactuals", "mixed-destination", mixed_destination
  ) == (0, 0)

  unrelated_source = deepcopy(candidate)
  _category_cells(_transactions_table(_source_elements(unrelated_source)))[2]["text"] = "Utilities"
  assert _score_candidate_counterfactual(
    tmp_path / "seeded", tmp_path / "counterfactuals", "unrelated-source", unrelated_source
  ) == (0, 0)

  missing_source_table = deepcopy(candidate)
  source_elements = _source_elements(missing_source_table)
  source_elements[:] = [element for element in source_elements if element.get("bucket") != "tables"]
  assert _score_candidate_counterfactual(
    tmp_path / "seeded", tmp_path / "counterfactuals", "missing-source-table", missing_source_table
  ) == (0, 0)

  missing_destination_table = deepcopy(candidate)
  destination_elements = _destination(missing_destination_table)["target_elements"]
  destination_elements[:] = [
    element for element in destination_elements if element.get("bucket") != "tables"
  ]
  assert _score_candidate_counterfactual(
    tmp_path / "seeded",
    tmp_path / "counterfactuals",
    "missing-destination-table",
    missing_destination_table,
  ) == (0, 0)

  unrelated_groceries_text = deepcopy(candidate)
  destination_elements = _destination(unrelated_groceries_text)["target_elements"]
  destination_elements[:] = [
    element for element in destination_elements if element.get("bucket") != "tables"
  ]
  destination_elements.append(
    {
      "bucket": "visual_cues",
      "element_id": "e_unrelated_groceries_copy",
      "tag": "p",
      "text": "Groceries",
    }
  )
  assert _score_candidate_counterfactual(
    tmp_path / "seeded",
    tmp_path / "counterfactuals",
    "unrelated-groceries-text",
    unrelated_groceries_text,
  ) == (0, 0)

  wrong_trigger = deepcopy(candidate)
  action_evidence = wrong_trigger["evidence"]["supporting"]["button_action_context_v1"][
    "action_evidence"
  ]
  action_evidence["matched_outgoing_transition"]["trigger"]["data_testid"] = "show-filters"
  _destination(wrong_trigger)["trigger"]["data_testid"] = "show-filters"
  assert _score_candidate_counterfactual(
    tmp_path / "seeded", tmp_path / "counterfactuals", "wrong-trigger", wrong_trigger
  ) == (0, 0)

  # Source states (coffee search, Groceries filter) are identical before activation.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "state_0000")
