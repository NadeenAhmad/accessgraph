"""fp-sem-055: Statements link in the account sections navigation opens Profile (link-text-mismatch, graph context)."""
from __future__ import annotations

from urllib.parse import urlsplit

from extension.tests.finance_portal.helpers import (
  CLEAN,
  acquire_transition,
  assert_registered,
  check_single_fault,
  profile_for,
  registry_variant,
  run_async,
  score,
)

CASE = "fp-sem-055"


async def settle(page):
  await page.wait_for_url(lambda url: urlsplit(url).path in ("/statements", "/profile"))
  await page.locator("main h1").wait_for()


async def inspect(page):
  return {"path": urlsplit(page.url).path, "h1": await page.locator("main h1").inner_text(), "title": await page.title()}


def test_fp_sem_055_requires_the_observed_destination():
  assert_registered(CASE, "finance.accounts.sectionsStatementsLink", "activationTarget")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S001"], "routes": ["/accounts"]}
  assert variant["expected_candidate"]["destination_route"] == "/profile"


def test_fp_sem_055_only_observed_wrong_destination_is_recovered(finance_spa, finance_browser, tmp_path):
  seen = {}
  for label, profile, destination_state in (
    ("source-only", profile_for(CASE), None),
    ("clean", CLEAN, "statements"),
    ("seeded", profile_for(CASE), "profile"),
  ):
    manifest, seen[label] = run_async(finance_browser, acquire_transition(
      finance_browser, finance_spa.base_url, tmp_path / label, profile=profile, state="accounts",
      source_name="accounts", trigger_testid="sections-statements",
      transition_text="activate Statements in Account sections", destination_state=destination_state,
      settle=settle, inspect=inspect,
    ))
    assert manifest["transition_count"] == (0 if destination_state is None else 1)

  assert seen["clean"] == {"path": "/statements", "h1": "Statements", "title": "Statements | Fennick Bank"}
  assert seen["seeded"] == {"path": "/profile", "h1": "Profile and settings", "title": "Profile and settings | Fennick Bank"}

  assert score(tmp_path / "clean", CASE, "clean") == (0, 0)
  assert score(tmp_path / "seeded", CASE, "seeded") == (1, 1)
  # Without the observed transition the unchanged link is not enough.
  assert score(tmp_path / "source-only", CASE, "source-only") == (0, 0)
  # Source states are identical: text and href are unchanged.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "state_0000")
