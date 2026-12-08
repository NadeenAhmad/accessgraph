"""fp-sem-033: completed transactions are headed Scheduled transactions."""
from __future__ import annotations

import json
from pathlib import Path

from extension.tests.finance_portal.helpers import (
  CLEAN,
  acquire,
  assert_dom_differs_only_by,
  assert_registered,
  check_single_fault,
  profile_for,
  registry_variant,
  run_async,
  score,
  score_counterfactual,
  tracker_row,
)
from extension.tools.artifact_isolation import contract_from_dict, validate_case
from extension.tools.validate_artifact_contracts import (
  load_expected_case_ids,
  validate_manifest,
)

CASE = "fp-sem-033"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/finance-review-pending/fp-sem-033.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/finance-fp-sem-033-review-pending.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/finance-fp-sem-033-manifest.json"
)


async def inspect(page):
  completed = page.get_by_test_id("transactions-region")
  return {
    "heading": await page.get_by_test_id("completed-heading").inner_text(),
    "region_name": await completed.get_attribute("aria-labelledby"),
    "completed_rows": await completed.locator("tbody tr").count(),
    "completed_statuses": await completed.locator("tbody td:last-child").all_inner_texts(),
    "caption": await completed.locator("caption").inner_text(),
    "pending_heading": await page.locator("#pending-heading").inner_text(),
    "pending_region_count": await page.get_by_role("region", name="Pending transactions").count(),
    "completed_region_count": await page.get_by_role(
      "region", name="Completed transactions", exact=True
    ).count(),
    "scheduled_region_count": await page.get_by_role(
      "region", name="Scheduled transactions", exact=True
    ).count(),
  }


def test_fp_sem_033_is_registered_as_revised_initial_transactions_case():
  assert_registered(CASE, "finance.transactions.completedHeading", "text")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["FP-S002"],
    "routes": ["/transactions"],
  }
  assert variant["expected_evidence"]["candidate_evidence"]["supporting"][
    "heading_scoped_content"
  ]["source"] == "labelledby_landmark_text_sample"
  row = tracker_row(CASE)
  assert row["status"] == "implemented"
  assert "Scheduled transactions" in row["short_description"]


def test_fp_sem_033_only_seeded_completed_heading_is_recovered(
  finance_spa, finance_browser, tmp_path,
):
  artifact_root = tmp_path / CASE
  profiles = (
    ("clean", CLEAN),
    ("seeded", profile_for(CASE)),
    ("clean-after-seeded", CLEAN),
    ("sibling-profile", profile_for("fp-sem-034")),
  )
  runs = {label: artifact_root / label for label, _ in profiles}
  seen = {}
  for label, profile in profiles:
    seen[label] = run_async(finance_browser, acquire(
      finance_browser,
      finance_spa.base_url,
      runs[label],
      profile=profile,
      state="transactions",
      focused_state_name="transactions",
      action_path=["open Transactions"],
      inspect=inspect,
    ))

  assert seen["clean"]["heading"] == "Completed transactions"
  assert seen["seeded"]["heading"] == "Scheduled transactions"
  assert seen["clean"]["completed_region_count"] == 1
  assert seen["clean"]["scheduled_region_count"] == 0
  assert seen["seeded"]["completed_region_count"] == 0
  assert seen["seeded"]["scheduled_region_count"] == 1
  assert seen["clean-after-seeded"] == seen["clean"]
  assert seen["sibling-profile"] == seen["clean"]
  for observed in seen.values():
    assert observed["region_name"] == "completed-heading"
    assert observed["completed_rows"] == 10
    assert observed["completed_statuses"] == ["Completed"] * 10
    assert observed["caption"] == "Everyday account, completed transactions 1 to 10 of 30"
    assert observed["pending_heading"] == "Pending transactions"
    assert observed["pending_region_count"] == 1

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)

  evidence = lambda variant: variant["expected_evidence"]
  candidate = lambda variant: evidence(variant)["candidate_evidence"]
  scoped = lambda variant: candidate(variant)["supporting"]["heading_scoped_content"]
  counterfactuals = {
    "clean-heading": lambda variant: evidence(variant)["attributes"].update(
      text="Completed transactions"),
    "scheduled-content": lambda variant: scoped(variant).update(
      text_excerpt=scoped(variant)["text_excerpt"].replace(
        "completed transactions", "scheduled transactions"
      ).replace("Completed", "Scheduled")
    ),
    "pending-heading": lambda variant: candidate(variant)["primary"]["heading"].update(
      selector="h2#pending-heading"),
    "wrong-level": lambda variant: evidence(variant)["attributes"].update(level=3),
    "missing-completed-rows": lambda variant: scoped(variant).update(
      text_excerpt="Scheduled transactions"
    ),
    "completed-outside-target": lambda variant: scoped(variant)["source_element_ref"].update(
      selector="section:nth-of-type(1)"
    ),
    "wrong-route": lambda variant: variant["expected_state"].update(routes=["/accounts"]),
    "wrong-state": lambda variant: variant["expected_state"].update(
      benchmark_state_ids=["FP-S001"]),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      runs["seeded"], CASE, label, tmp_path, mutate
    ) == (0, 0)

  check_single_fault(
    runs["clean"], runs["seeded"], "FP-S002", scope=("completed-heading",)
  )
  assert_dom_differs_only_by(
    runs["clean"],
    runs["seeded"],
    "Completed transactions",
    "Scheduled transactions",
  )

  contract = contract_from_dict(json.loads(CONTRACT_PATH.read_text(encoding="utf-8")))
  report = validate_case(runs["clean"], runs["seeded"], contract)
  assert report["overall_status"] == "PASS"
  assert report["capture_identity"]["status"] == "NOT_APPLICABLE"
  assert report["dom_isolation_result"]["status"] == "PASS"
  assert report["ax_isolation_result"]["status"] == "PASS"
  assert report["unexpected_differences"] == []

  expected = load_expected_case_ids(COHORT_PATH)
  batch = validate_manifest(MANIFEST_PATH, tmp_path, expected)
  assert batch["case_count"] == 1
  assert batch["cases"] == {CASE: "PASS"}
