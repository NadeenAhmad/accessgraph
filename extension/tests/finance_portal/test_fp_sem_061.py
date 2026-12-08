"""fp-sem-061: Show more statements replaces the list instead of adding to it (button-label-mismatch, graph context)."""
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

CASE = "fp-sem-061"
SOURCE_LIST_TEXT = (
  "Savings account statements Download January 2026 savings statement (PDF) "
  "Download February 2026 savings statement (PDF) Download March 2026 savings statement (P"
)
DESTINATION_LIST_TEXT = (
  "Savings account statements Download October 2025 savings statement (PDF) "
  "Download November 2025 savings statement (PDF) Download December 2025 savings statement"
)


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


def _show_more_candidate(run_dir):
  candidates = build_candidates(run_dir, "button-label-mismatch")
  matches = [
    candidate
    for candidate in candidates
    if candidate["evidence"]["supporting"]["button_action_context_v1"]["action_evidence"].get(
      "data_testid"
    ) == "show-more-statements"
    and "destination_state_context_v1" in candidate["evidence"]["supporting"]
  ]
  assert len(matches) == 1
  return matches[0]


def _source_elements(candidate):
  return candidate["evidence"]["supporting"]["source_state_context_v1"]["source_elements"]


def _destination(candidate):
  destinations = candidate["evidence"]["supporting"]["destination_state_context_v1"][
    "destinations"
  ]
  assert len(destinations) == 1
  return destinations[0]


def _savings_landmark(elements):
  matches = [
    element
    for element in elements
    if element.get("bucket") == "landmarks"
    and element.get("accessible_name") == "Savings account statements"
  ]
  assert len(matches) == 1
  return matches[0]


def _savings_links(elements):
  return [
    element
    for element in elements
    if element.get("bucket") == "links"
    and "savings statement (PDF)" in element.get("text", "")
  ]


def _without_savings_list(elements):
  return [
    element
    for element in elements
    if not (
      element.get("bucket") == "landmarks"
      and element.get("accessible_name") == "Savings account statements"
    )
    and not (
      element.get("bucket") == "links"
      and "savings statement (PDF)" in element.get("text", "")
    )
  ]


async def settle(page):
  await page.locator('[data-testid="savings-statements-status"]:not(:empty)').wait_for()


async def inspect(page):
  return {
    "months": await page.get_by_test_id("savings-statement-list").locator("a").all_inner_texts(),
    "status": await page.get_by_test_id("savings-statements-status").inner_text(),
  }


def test_fp_sem_061_requires_the_observed_result_state():
  assert_registered(CASE, "finance.statements.showMoreStatements", "loadMode")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S006"], "routes": ["/statements"]}


def test_fp_sem_061_only_observed_replacement_is_recovered(finance_spa, finance_browser, tmp_path):
  seen = {}
  for label, profile, destination_state in (
    ("source-only", profile_for(CASE), None),
    ("clean", CLEAN, "statements"),
    ("seeded", profile_for(CASE), "statements"),
  ):
    manifest, seen[label] = run_async(finance_browser, acquire_transition(
      finance_browser, finance_spa.base_url, tmp_path / label, profile=profile, state="statements",
      source_name="statements", trigger_testid="show-more-statements", transition_text="activate Show more statements",
      destination_state=destination_state, settle=settle, inspect=inspect,
    ))
    assert manifest["transition_count"] == (0 if destination_state is None else 1)

  older = [f"Download {month} 2025 savings statement (PDF)" for month in ("October", "November", "December")]
  recent = [f"Download {month} 2026 savings statement (PDF)" for month in ("January", "February", "March")]
  assert seen["clean"] == {
    "months": recent + older, "status": "Showing 6 savings statements, October 2025 to March 2026.",
  }
  assert seen["seeded"] == {
    "months": older, "status": "Showing 3 savings statements, October 2025 to December 2025.",
  }

  assert score(tmp_path / "clean", CASE, "clean") == (0, 0)
  assert score(tmp_path / "seeded", CASE, "seeded") == (1, 1)
  # Without the observed transition the unchanged list and button are not enough.
  assert score(tmp_path / "source-only", CASE, "source-only") == (0, 0)

  candidate = _show_more_candidate(tmp_path / "seeded")
  clean_candidate = _show_more_candidate(tmp_path / "clean")
  supporting = candidate["evidence"]["supporting"]
  source_context = supporting["source_state_context_v1"]
  transition = supporting["button_action_context_v1"]["action_evidence"][
    "matched_outgoing_transition"
  ]
  assert source_context["state_id"] == transition["from_state"] == "state_0000"
  assert supporting["destination_state_context_v1"]["source_state_id"] == "state_0000"
  assert _destination(candidate)["target_state_id"] == transition["to_state"] == "state_0001"

  source_elements = _source_elements(candidate)
  destination_elements = _destination(candidate)["target_elements"]
  assert len(source_elements) <= 40
  assert len(destination_elements) <= 40
  assert _savings_landmark(source_elements)["text"] == SOURCE_LIST_TEXT
  assert _savings_landmark(destination_elements)["text"] == DESTINATION_LIST_TEXT
  assert [link["text"] for link in _savings_links(source_elements)] == recent
  assert [link["text"] for link in _savings_links(destination_elements)] == older
  assert _score_candidate_counterfactual(
    tmp_path / "seeded", tmp_path / "counterfactuals", "intended", candidate
  ) == (1, 1)

  unrelated_source = deepcopy(candidate)
  unrelated_elements = _without_savings_list(_source_elements(unrelated_source))
  unrelated_elements.extend(
    [
      {
        "bucket": "landmarks",
        "tag": "section",
        "text": "Rewards statements Quarterly rewards reports",
        "accessible_name": "Rewards statements",
      },
      {
        "bucket": "links",
        "tag": "a",
        "text": "Download quarterly rewards report (PDF)",
        "accessible_name": "Download quarterly rewards report (PDF)",
      },
    ]
  )
  _source_elements(unrelated_source)[:] = unrelated_elements
  assert _score_candidate_counterfactual(
    tmp_path / "seeded", tmp_path / "counterfactuals", "unrelated-source", unrelated_source
  ) == (0, 0)

  appended_destination = deepcopy(candidate)
  _destination(appended_destination)["target_elements"] = deepcopy(
    _destination(clean_candidate)["target_elements"]
  )
  assert _score_candidate_counterfactual(
    tmp_path / "seeded",
    tmp_path / "counterfactuals",
    "appended-destination",
    appended_destination,
  ) == (0, 0)

  missing_source_list = deepcopy(candidate)
  _source_elements(missing_source_list)[:] = _without_savings_list(
    _source_elements(missing_source_list)
  )
  assert _score_candidate_counterfactual(
    tmp_path / "seeded", tmp_path / "counterfactuals", "missing-source-list", missing_source_list
  ) == (0, 0)

  missing_destination_list = deepcopy(candidate)
  destination_elements = _destination(missing_destination_list)["target_elements"]
  destination_elements[:] = _without_savings_list(destination_elements)
  assert _score_candidate_counterfactual(
    tmp_path / "seeded",
    tmp_path / "counterfactuals",
    "missing-destination-list",
    missing_destination_list,
  ) == (0, 0)

  unrelated_month_text = deepcopy(candidate)
  source_elements = _source_elements(unrelated_month_text)
  source_elements[:] = _without_savings_list(source_elements)
  source_elements.append(
    {
      "bucket": "visual_cues",
      "element_id": "e_unrelated_month_copy",
      "tag": "p",
      "text": "January 2026 February 2026 March 2026",
    }
  )
  assert _score_candidate_counterfactual(
    tmp_path / "seeded",
    tmp_path / "counterfactuals",
    "unrelated-month-text",
    unrelated_month_text,
  ) == (0, 0)

  wrong_trigger = deepcopy(candidate)
  action_evidence = wrong_trigger["evidence"]["supporting"]["button_action_context_v1"][
    "action_evidence"
  ]
  action_evidence["matched_outgoing_transition"]["trigger"]["data_testid"] = (
    "download-statement-menu-button"
  )
  _destination(wrong_trigger)["trigger"]["data_testid"] = "download-statement-menu-button"
  assert _score_candidate_counterfactual(
    tmp_path / "seeded", tmp_path / "counterfactuals", "wrong-trigger", wrong_trigger
  ) == (0, 0)

  # Source states (January to March shown) are identical before activation.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "state_0000")
