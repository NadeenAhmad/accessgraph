"""fp-sem-018: not-found page is titled Accounts overview (page-title-not-descriptive)."""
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
)

CASE = "fp-sem-018"


async def inspect(page):
  return {
    "title": await page.title(),
    "h1": await page.locator("main h1").inner_text(),
    "home_link": await page.get_by_test_id("not-found-home").inner_text(),
  }


def test_fp_sem_018_is_registered_as_initial_not_found_case():
  assert_registered(CASE, "finance.page.notFound", "title")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S009"], "routes": ["/no-such-page"]}


def test_fp_sem_018_only_seeded_title_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded", "clean-accounts")}
  seen = {}
  for label, profile, state in (
    ("clean", CLEAN, "not-found"),
    ("seeded", profile_for(CASE), "not-found"),
    ("clean-accounts", CLEAN, "accounts"),
  ):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state=state,
      focused_state_name=state, action_path=[f"open {state}"],
      inspect=inspect if state == "not-found" else None,
    ))

  error_page = {"h1": "Page not found", "home_link": "Go to accounts overview"}
  assert seen["clean"] == {"title": "Page not found | Fennick Bank", **error_page}
  assert seen["seeded"] == {"title": "Accounts overview | Fennick Bank", **error_page}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the real accounts overview (same title, legitimately) does not match.
  assert score(runs["clean-accounts"], CASE, "clean-accounts") == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S009", allow=("title",))
