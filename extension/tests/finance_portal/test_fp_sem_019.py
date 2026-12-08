"""fp-sem-019: transfer page title is only the bank name (page-title-not-descriptive)."""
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

CASE = "fp-sem-019"


async def inspect(page):
  return {
    "title": await page.title(),
    "h1": await page.locator("main h1").inner_text(),
    "submit": await page.get_by_test_id("review-transfer").inner_text(),
  }


def test_fp_sem_019_is_registered_as_initial_transfer_case():
  assert_registered(CASE, "finance.page.transfer", "title")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S003"], "routes": ["/transfer"]}


def test_fp_sem_019_only_seeded_title_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded", "seeded-statements")}
  seen = {}
  for label, profile, state in (
    ("clean", CLEAN, "transfer"),
    ("seeded", profile_for(CASE), "transfer"),
    ("seeded-statements", profile_for(CASE), "statements"),
  ):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state=state,
      focused_state_name=state, action_path=[f"open {state}"],
      inspect=inspect if state == "transfer" else None,
    ))

  form = {"h1": "Send a transfer", "submit": "Review transfer"}
  assert seen["clean"] == {"title": "Send a transfer | Fennick Bank", **form}
  assert seen["seeded"] == {"title": "Fennick Bank", **form}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Other routes of the seeded profile keep their specific titles.
  assert score(runs["seeded-statements"], CASE, "statements") == (0, 0)
  # Counterfactual: the clean page-specific title as expectation does not match.
  assert score_counterfactual(runs["seeded"], CASE, "clean-title", tmp_path, lambda v: v["expected_evidence"].update(
    attributes={"title": "Send a transfer | Fennick Bank"})) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S003", allow=("title",))
