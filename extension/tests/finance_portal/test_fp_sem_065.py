"""fp-sem-065: one rent result is headed 3 transactions found."""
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

CASE = "fp-sem-065"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/finance-review-pending/fp-sem-065.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/finance-fp-sem-065-review-pending.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/finance-fp-sem-065-manifest.json"
)


async def submit_search(page, query):
  await page.get_by_label("Search transactions").fill(query)
  await page.get_by_role("button", name="Search", exact=True).click()
  await page.get_by_test_id("search-results").wait_for()


async def search_coffee(page):
  await submit_search(page, "coffee")
  assert await page.get_by_test_id("search-results-heading").inner_text() == (
    "3 transactions found"
  )
  assert await page.locator('[data-testid="search-results-table"] tbody tr').count() == 3
  assert await page.locator('[data-testid="search-results-table"] caption').inner_text() == (
    "Transactions matching coffee"
  )


async def search_coffee_then_rent(page):
  await search_coffee(page)
  await submit_search(page, "rent")


async def inspect(page):
  region = page.get_by_test_id("search-results")
  table = page.get_by_test_id("search-results-table")
  return {
    "query": await page.get_by_label("Search transactions").input_value(),
    "heading": await page.get_by_test_id("search-results-heading").inner_text(),
    "region_labelledby": await region.get_attribute("aria-labelledby"),
    "caption": await table.locator("caption").inner_text(),
    "rows": await table.locator("tbody tr").count(),
    "cells": await table.locator("tbody td").all_inner_texts(),
    "one_result_region_count": await page.get_by_role(
      "region", name="1 transaction found", exact=True
    ).count(),
    "three_result_region_count": await page.get_by_role(
      "region", name="3 transactions found", exact=True
    ).count(),
  }


def test_fp_sem_065_is_registered_as_revised_state_local_search_count_case():
  assert_registered(CASE, "finance.transactions.searchResultsHeading", "text")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["FP-S002"],
    "routes": ["/transactions"],
  }
  scoped = variant["expected_evidence"]["candidate_evidence"]["supporting"][
    "heading_scoped_content"
  ]
  assert scoped["source"] == "labelledby_landmark_text_sample"
  assert "Transactions matching rent" in scoped["text_excerpt"]
  assert "Rent Lindenhof" in scoped["text_excerpt"]
  row = tracker_row(CASE)
  assert row["status"] == "implemented"
  assert "3 transactions found" in row["short_description"]


def test_fp_sem_065_only_seeded_one_result_state_is_recovered(
  finance_spa, finance_browser, tmp_path,
):
  artifact_root = tmp_path / CASE
  profiles = (
    ("clean", CLEAN, search_coffee_then_rent),
    ("seeded", profile_for(CASE), search_coffee_then_rent),
    ("clean-after-seeded", CLEAN, search_coffee_then_rent),
    ("sibling-profile", profile_for("fp-sem-033"), search_coffee_then_rent),
    ("seeded-coffee", profile_for(CASE), search_coffee),
  )
  runs = {label: artifact_root / label for label, _, _ in profiles}
  seen = {}
  for label, profile, interact in profiles:
    seen[label] = run_async(finance_browser, acquire(
      finance_browser,
      finance_spa.base_url,
      runs[label],
      profile=profile,
      state="transactions",
      focused_state_name=(
        "transactions-search-coffee" if label == "seeded-coffee"
        else "transactions-search-rent"
      ),
      action_path=(
        ["open Transactions", "search coffee"] if label == "seeded-coffee"
        else ["open Transactions", "search coffee", "search rent"]
      ),
      interact=interact,
      inspect=inspect,
    ))

  shared_rent = {
    "query": "rent",
    "region_labelledby": "search-results-heading",
    "caption": "Transactions matching rent",
    "rows": 1,
    "cells": ["22 March 2026", "Rent Lindenhof", "-820.00"],
  }
  assert seen["clean"] == {
    **shared_rent,
    "heading": "1 transaction found",
    "one_result_region_count": 1,
    "three_result_region_count": 0,
  }
  assert seen["seeded"] == {
    **shared_rent,
    "heading": "3 transactions found",
    "one_result_region_count": 0,
    "three_result_region_count": 1,
  }
  assert seen["clean-after-seeded"] == seen["clean"]
  assert seen["sibling-profile"] == seen["clean"]
  assert seen["seeded-coffee"] == {
    "query": "coffee",
    "heading": "3 transactions found",
    "region_labelledby": "search-results-heading",
    "caption": "Transactions matching coffee",
    "rows": 3,
    "cells": [
      "30 March 2026", "Coffee at Bean There", "-3.80",
      "26 March 2026", "Coffee at Bean There", "-4.10",
      "16 March 2026", "Coffee at Bean There", "-3.60",
    ],
    "one_result_region_count": 0,
    "three_result_region_count": 1,
  }

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  assert score(runs["seeded-coffee"], CASE, "matching-three-results") == (0, 0)

  evidence = lambda variant: variant["expected_evidence"]
  candidate = lambda variant: evidence(variant)["candidate_evidence"]
  scoped = lambda variant: candidate(variant)["supporting"]["heading_scoped_content"]
  counterfactuals = {
    "clean-heading": lambda variant: evidence(variant)["attributes"].update(
      text="1 transaction found"),
    "wrong-heading": lambda variant: candidate(variant)["primary"]["heading"].update(
      selector="h2#completed-heading"),
    "wrong-level": lambda variant: evidence(variant)["attributes"].update(level=3),
    "missing-result-row": lambda variant: scoped(variant).update(
      text_excerpt="3 transactions found Transactions matching rent Date Description Amount"
    ),
    "unrelated-table": lambda variant: scoped(variant)["source_element_ref"].update(
      selector="section:nth-of-type(4)"
    ),
    "wrong-route": lambda variant: variant["expected_state"].update(routes=["/accounts"]),
    "wrong-state": lambda variant: variant["expected_state"].update(
      benchmark_state_ids=["FP-S001"]),
    "missing-context": lambda variant: scoped(variant).update(
      text_excerpt="3 transactions found"
    ),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      runs["seeded"], CASE, label, tmp_path, mutate
    ) == (0, 0)

  check_single_fault(
    runs["clean"], runs["seeded"], "FP-S002", scope=("search-results-heading",)
  )
  assert_dom_differs_only_by(
    runs["clean"],
    runs["seeded"],
    "1 transaction found",
    "3 transactions found",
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
