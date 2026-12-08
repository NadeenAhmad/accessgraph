"""fp-sem-056: transaction detail link opens a different transaction (link-text-mismatch, graph context)."""
from __future__ import annotations

import json
import shutil
from urllib.parse import urlsplit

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
from src.analysis.evaluation.seeded_scorer import (
  SeededScorerOptions,
  score_seeded_experiment,
)

CASE = "fp-sem-056"


def _transaction_candidate(candidates):
  matches = [
    candidate
    for candidate in candidates
    if candidate["candidate_type"] == "link-text-mismatch"
    and candidate["evidence"]["primary"]["link"]["href"]
    == "/transaction-details?id=p02"
    and "destination_state_context_v1"
    in candidate["evidence"]["supporting"]
  ]
  assert len(matches) == 1
  return matches[0]


def _destination(candidate):
  destinations = candidate["evidence"]["supporting"][
    "destination_state_context_v1"
  ]["destinations"]
  assert len(destinations) == 1
  return destinations[0]


def _score_candidate_counterfactual(run_dir, scratch, label, mutate):
  counterfactual_run = scratch / label
  shutil.copytree(run_dir, counterfactual_run)
  candidate_path = counterfactual_run / "candidates" / "candidates.jsonl"
  candidates = [
    json.loads(line)
    for line in candidate_path.read_text(encoding="utf-8").splitlines()
    if line
  ]
  mutate(_transaction_candidate(candidates))
  candidate_path.write_text(
    "".join(f"{json.dumps(candidate)}\n" for candidate in candidates),
    encoding="utf-8",
  )
  result = score_seeded_experiment(
    SeededScorerOptions(
      run_dir=counterfactual_run,
      config_id=profile_for(CASE),
      registry_path=REGISTRY,
      score_run_id=f"{CASE}-{label}",
    )
  )
  counts = result.summary["counts"]
  assert counts["expected_seeds"] == 1
  return counts["recovered_seeds"], counts["matched_candidates"]


async def settle(page):
  await page.wait_for_url("**/transaction-details?id=*")
  await page.get_by_test_id("transaction-details").wait_for()


async def inspect(page):
  return {
    "query": urlsplit(page.url).query,
    "h1": await page.locator("main h1").inner_text(),
    "amount": await page.get_by_test_id("detail-amount").inner_text(),
    "date": await page.get_by_test_id("detail-date").inner_text(),
  }


def test_fp_sem_056_requires_the_observed_destination():
  assert_registered(CASE, "finance.transactions.coffeeCornerDetails", "activationTarget")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S002"], "routes": ["/transactions"]}
  assert variant["expected_candidate"]["destination_heading"] == "Bakery Lane"
  candidate_evidence = variant["expected_evidence"]["candidate_evidence"]
  assert candidate_evidence["primary"]["link"] == {
    "tag": "a",
    "text": "View details",
    "accessible_name": "View details",
    "aria_describedby": "pending-p02",
    "href": "/transaction-details?id=p02",
  }
  supporting = candidate_evidence["supporting"]
  assert supporting["context"] == {
    "nearby_text": "31 March 2026 Coffee Corner -4.50",
    "parent_text": "31 March 2026 Coffee Corner -4.50View details",
    "section_heading": "Pending transactions",
  }
  assert supporting["structure"] == {
    "parent_tag": "li",
    "nearest_landmark": {
      "tag": "section",
      "accessible_name": "Pending transactions",
    },
    "nearest_heading": {"tag": "h2", "text": "Pending transactions"},
  }
  destination = supporting["destination_state_context_v1"]["destinations"][0]
  assert destination["target_title"] == (
    "Bakery Lane, transaction details | Fennick Bank"
  )
  assert destination["target_primary_headings"][0]["text"] == "Bakery Lane"
  assert destination["target_landmarks"] == [
    {
      "tag": "main",
      "text": (
        "Bakery Lane Date 30 March 2026 Amount -6.20 euros Category Groceries "
        "Status Pending Back to transactions"
      ),
      "accessible_name": "Transactions",
    }
  ]


def test_fp_sem_056_only_observed_wrong_transaction_is_recovered(finance_spa, finance_browser, tmp_path):
  seen = {}
  manifests = {}
  for label, profile, destination_state in (
    ("source-only", profile_for(CASE), None),
    ("clean", CLEAN, "transaction-details"),
    ("seeded", profile_for(CASE), "transaction-details"),
  ):
    manifest, seen[label] = run_async(finance_browser, acquire_transition(
      finance_browser, finance_spa.base_url, tmp_path / label, profile=profile, state="transactions",
      source_name="transactions", trigger_testid="details-p02", transition_text="activate View details (Coffee Corner)",
      destination_state=destination_state, settle=settle, inspect=inspect,
    ))
    manifests[label] = manifest
    assert manifest["transition_count"] == (0 if destination_state is None else 1)

  assert seen["clean"] == {"query": "id=p02", "h1": "Coffee Corner", "amount": "-4.50 euros", "date": "31 March 2026"}
  assert seen["seeded"] == {"query": "id=p01", "h1": "Bakery Lane", "amount": "-6.20 euros", "date": "30 March 2026"}

  assert score(tmp_path / "clean", CASE, "clean") == (0, 0)
  assert score(tmp_path / "seeded", CASE, "seeded") == (1, 1)
  # Without the observed transition the unchanged row link is not enough.
  assert score(tmp_path / "source-only", CASE, "source-only") == (0, 0)

  seeded_states = manifests["seeded"]["states"]
  assert seeded_states[0]["benchmark_state_id"] == "FP-S002"
  assert seeded_states[1]["benchmark_state_id"] == "FP-S011"

  candidates = build_candidates(tmp_path / "seeded", "link-text-mismatch")
  candidate = _transaction_candidate(candidates)
  link = candidate["evidence"]["primary"]["link"]
  supporting = candidate["evidence"]["supporting"]
  assert link["aria_describedby"] == "pending-p02"
  assert supporting["context"] == {
    "nearby_text": "31 March 2026 Coffee Corner -4.50",
    "parent_text": "31 March 2026 Coffee Corner -4.50View details",
    "section_heading": "Pending transactions",
  }
  assert supporting["structure"]["parent_tag"] == "li"
  assert supporting["structure"]["nearest_landmark"]["accessible_name"] == (
    "Pending transactions"
  )
  destination = _destination(candidate)
  assert supporting["destination_state_context_v1"]["source_state_id"] == (
    "state_0000"
  )
  assert destination["target_state_id"] == "state_0001"
  assert destination["trigger"]["data_testid"] == "details-p02"
  assert destination["target_title"] == (
    "Bakery Lane, transaction details | Fennick Bank"
  )
  assert destination["target_primary_headings"][0]["text"] == "Bakery Lane"
  assert len(destination["target_elements"]) <= 40
  assert any(
    landmark.get("tag") == "main"
    and landmark.get("text")
    == (
      "Bakery Lane Date 30 March 2026 Amount -6.20 euros Category Groceries "
      "Status Pending Back to transactions"
    )
    for landmark in destination["target_landmarks"]
  )

  def wrong_source_row(counterfactual):
    counterfactual["evidence"]["primary"]["link"]["aria_describedby"] = (
      "pending-p01"
    )
    counterfactual["evidence"]["supporting"]["context"] = {
      "nearby_text": "30 March 2026 Bakery Lane -6.20",
      "parent_text": "30 March 2026 Bakery Lane -6.20View details",
      "section_heading": "Pending transactions",
    }

  def missing_source_row(counterfactual):
    counterfactual["evidence"]["primary"]["link"]["aria_describedby"] = None
    counterfactual["evidence"]["supporting"].pop("context")
    counterfactual["evidence"]["supporting"].pop("structure")

  def unrelated_coffee_text(counterfactual):
    wrong_source_row(counterfactual)
    counterfactual["evidence"]["supporting"]["unrelated_page_text"] = (
      "Coffee Corner"
    )

  def wrong_destination(counterfactual):
    target = _destination(counterfactual)
    target["target_title"] = "Coffee Corner, transaction details | Fennick Bank"
    target["target_primary_headings"][0]["text"] = "Coffee Corner"
    target["target_primary_headings"][0]["accessible_name"] = "Coffee Corner"

  def wrong_transition(counterfactual):
    trigger = _destination(counterfactual)["trigger"]
    trigger["data_testid"] = "details-p01"
    trigger["href"] = "/transaction-details?id=p01"

  for label, mutate in (
    ("wrong-source-row", wrong_source_row),
    ("missing-source-row", missing_source_row),
    ("unrelated-coffee-text", unrelated_coffee_text),
    ("wrong-destination", wrong_destination),
    ("wrong-transition", wrong_transition),
  ):
    assert _score_candidate_counterfactual(
      tmp_path / "seeded",
      tmp_path / "counterfactuals",
      label,
      mutate,
    ) == (0, 0)

  # Source states are identical: link text and href are unchanged.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "state_0000")
