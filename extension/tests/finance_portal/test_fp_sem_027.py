"""fp-sem-027: breadcrumb Accounts link opens Statements (link-text-mismatch, graph context)."""
from __future__ import annotations

from urllib.parse import urlsplit

from extension.tests.finance_portal.helpers import (
  CLEAN,
  acquire_transition,
  assert_registered,
  build_candidates,
  check_single_fault,
  profile_for,
  registry_variant,
  run_async,
  score,
)

CASE = "fp-sem-027"


async def destination(page):
  await page.wait_for_url(lambda url: urlsplit(url).path in ("/accounts", "/statements"))
  return {"path": urlsplit(page.url).path, "h1": await page.locator("main h1").inner_text(), "title": await page.title()}


def test_fp_sem_027_requires_the_observed_destination():
  assert_registered(CASE, "finance.transactions.breadcrumbAccounts", "activationTarget")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S002"], "routes": ["/transactions"]}
  assert variant["expected_candidate"]["destination_route"] == "/statements"


def test_fp_sem_027_only_observed_wrong_destination_is_recovered(finance_spa, finance_browser, tmp_path):
  cases = (
    ("source-only", profile_for(CASE), None),
    ("clean", CLEAN, "accounts"),
    ("seeded", profile_for(CASE), "statements"),
  )
  seen = {}
  for label, profile, destination_state in cases:
    manifest, seen[label] = run_async(finance_browser, acquire_transition(
      finance_browser, finance_spa.base_url, tmp_path / label, profile=profile, state="transactions",
      source_name="transactions", trigger_testid="breadcrumb-accounts", transition_text="activate breadcrumb Accounts",
      destination_state=destination_state, settle=destination, inspect=destination,
    ))
    assert manifest["transition_count"] == (0 if destination_state is None else 1)

  assert seen["clean"] == {"path": "/accounts", "h1": "Accounts overview", "title": "Accounts overview | Fennick Bank"}
  assert seen["seeded"] == {"path": "/statements", "h1": "Statements", "title": "Statements | Fennick Bank"}

  link = [c for c in build_candidates(tmp_path / "seeded", "link-text-mismatch")
          if c["state_id"] == "state_0000" and c["evidence"]["primary"]["link"]["text"] == "Accounts"
          and "destination_state_context_v1" in c["evidence"]["supporting"]]
  assert len(link) == 1
  observed = link[0]["evidence"]["supporting"]["destination_state_context_v1"]["destinations"][0]
  assert (observed["target_route"], observed["trigger"]["href"]) == ("/statements", "/accounts")

  assert score(tmp_path / "clean", CASE, "clean") == (0, 0)
  assert score(tmp_path / "seeded", CASE, "seeded") == (1, 1)
  # Without the observed transition the same source state is not enough.
  assert score(tmp_path / "source-only", CASE, "source-only") == (0, 0)
  # Source states are identical: text and href of the link are unchanged.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "state_0000")
