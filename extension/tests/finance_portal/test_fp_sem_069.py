"""fp-sem-069: yearly spending chart alternative text says this month."""
from __future__ import annotations

import hashlib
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

CASE = "fp-sem-069"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/finance-review-pending/fp-sem-069.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/finance-fp-sem-069-review-pending.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/finance-fp-sem-069-manifest.json"
)

CLEAN_YEARLY_ALT = (
  "Spending by category this year; Groceries is the largest share at 35 percent."
)
SEEDED_YEARLY_ALT = (
  "Spending by category this month; Groceries is the largest share at 35 percent."
)
CLEAN_MONTHLY_ALT = (
  "Spending by category; Groceries is the largest share at 40 percent."
)
YEARLY_LEGEND = [
  "Groceries: 35 percent",
  "Transport: 20 percent",
  "Travel: 20 percent",
  "Utilities: 15 percent",
  "Eating out: 10 percent",
]
MONTHLY_LEGEND = [
  "Groceries: 40 percent",
  "Transport: 20 percent",
  "Eating out: 15 percent",
  "Utilities: 15 percent",
  "Travel: 10 percent",
]


async def select_yearly(page):
  await page.get_by_role("radio", name="Yearly", exact=True).click()
  await page.locator('[data-testid="view-yearly"][aria-checked="true"]').wait_for()
  await page.locator(
    '[data-testid="spending-chart-image"][src="/images/spending-year.svg"]'
  ).wait_for()


async def inspect(page):
  image = page.get_by_test_id("spending-chart-image")
  return {
    "alt": await image.get_attribute("alt"),
    "src": await image.get_attribute("src"),
    "caption": await page.get_by_test_id("spending-chart-caption").inner_text(),
    "legend": await page.get_by_test_id("spending-legend").locator("li").all_inner_texts(),
    "checked": await page.locator('[role="radio"][aria-checked="true"]').all_inner_texts(),
    "selected": await page.locator(".segmented .is-selected").all_inner_texts(),
    "heading": await page.get_by_test_id("spending-heading").inner_text(),
  }


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def test_fp_sem_069_is_registered_as_yearly_chart_alt_case():
  assert_registered(CASE, "finance.accounts.spendingChart", "yearlyAlt")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["FP-S001"],
    "routes": ["/accounts"],
  }
  expected = variant["expected_evidence"]
  assert expected["attribute_contains"] == {"src": "/images/spending-year.svg"}
  context = expected["candidate_evidence"]["supporting"]["image_alt_context_v1"]
  assert context["local_context"] == {
    "nearby_text": "This year",
    "parent_text": (
      "This yearGroceries: 35 percentTransport: 20 percentTravel: 20 percent"
      "Utilities: 15 percentEating out: 10 percent"
    ),
    "section_heading": "Spending by category",
  }
  assert context["state_context"] == {
    "route": "/accounts",
    "benchmark_state": "FP-S001",
  }
  row = tracker_row(CASE)
  assert row["status"] == "implemented"
  assert row["violation_type"] == "image-alt-not-descriptive"


def test_fp_sem_069_only_seeded_yearly_alt_is_recovered(
  finance_spa, finance_browser, tmp_path,
):
  artifact_root = tmp_path / CASE
  profiles = (
    ("clean", CLEAN, select_yearly),
    ("seeded", profile_for(CASE), select_yearly),
    ("clean-after-seeded", CLEAN, select_yearly),
    ("sibling-profile", profile_for("fp-sem-013"), select_yearly),
    ("genuine-monthly", profile_for(CASE), None),
  )
  runs = {label: artifact_root / label for label, _, _ in profiles}
  seen = {}
  for label, profile, interact in profiles:
    seen[label] = run_async(finance_browser, acquire(
      finance_browser,
      finance_spa.base_url,
      runs[label],
      profile=profile,
      state="accounts",
      focused_state_name=("accounts" if interact is None else "accounts-yearly-view"),
      action_path=(
        ["open Accounts"] if interact is None
        else ["open Accounts", "select Yearly view"]
      ),
      interact=interact,
      inspect=inspect,
    ))

  clean_yearly = {
    "alt": CLEAN_YEARLY_ALT,
    "src": "/images/spending-year.svg",
    "caption": "This year",
    "legend": YEARLY_LEGEND,
    "checked": ["Yearly"],
    "selected": ["Yearly"],
    "heading": "Spending by category",
  }
  assert seen["clean"] == clean_yearly
  assert seen["seeded"] == {**clean_yearly, "alt": SEEDED_YEARLY_ALT}
  assert seen["clean-after-seeded"] == clean_yearly
  assert seen["sibling-profile"] == clean_yearly
  assert seen["genuine-monthly"] == {
    "alt": CLEAN_MONTHLY_ALT,
    "src": "/images/spending-month.svg",
    "caption": "This month",
    "legend": MONTHLY_LEGEND,
    "checked": ["Monthly"],
    "selected": ["Monthly"],
    "heading": "Spending by category",
  }

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  assert score(runs["genuine-monthly"], CASE, "genuine-monthly") == (0, 0)
  assert score(runs["sibling-profile"], CASE, "sibling-profile") == (0, 0)

  evidence = lambda variant: variant["expected_evidence"]
  candidate = lambda variant: evidence(variant)["candidate_evidence"]
  image_context = lambda variant: candidate(variant)["supporting"][
    "image_alt_context_v1"
  ]
  counterfactuals = {
    "clean-alt": lambda variant: evidence(variant)["attributes"].update(
      alt=CLEAN_YEARLY_ALT),
    "wrong-image": lambda variant: evidence(variant).update(
      selector_hint='[data-testid="income-chart-image"]',
      attribute_contains={"src": "/images/income-by-month.svg"},
    ),
    "wrong-source": lambda variant: evidence(variant).update(
      attribute_contains={"src": "/images/spending-month.svg"}),
    "wrong-period-context": lambda variant: image_context(variant)[
      "local_context"
    ].update(nearby_text="This month"),
    "wrong-legend-context": lambda variant: image_context(variant)[
      "local_context"
    ].update(parent_text=(
      "This monthGroceries: 40 percentTransport: 20 percentEating out: 15 percent"
      "Utilities: 15 percentTravel: 10 percent"
    )),
    "wrong-heading": lambda variant: image_context(variant)[
      "local_context"
    ].update(section_heading="Income by month"),
    "wrong-route": lambda variant: variant["expected_state"].update(
      routes=["/transactions"]),
    "wrong-state": lambda variant: variant["expected_state"].update(
      benchmark_state_ids=["FP-S002"]),
    "missing-state-context": lambda variant: image_context(variant)[
      "state_context"
    ].update(benchmark_state=""),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      runs["seeded"], CASE, label, tmp_path, mutate
    ) == (0, 0)

  check_single_fault(
    runs["clean"], runs["seeded"], "FP-S001", scope=("spending-chart-image",)
  )
  assert_dom_differs_only_by(
    runs["clean"], runs["seeded"], CLEAN_YEARLY_ALT, SEEDED_YEARLY_ALT
  )
  assert _sha256(
    runs["clean"] / "states/state_0000/screenshot.png"
  ) == _sha256(runs["seeded"] / "states/state_0000/screenshot.png")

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
