"""fp-sem-057: external partner link stays inside the bank app (link-text-mismatch, graph context)."""
from __future__ import annotations

from pathlib import Path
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

CASE = "fp-sem-057"
PARTNER = "https://insurance.fennick-partner.example/"
PARTNER_PAGE = (
  Path(__file__).resolve().parents[2]
  / "artifact_validation" / "fixtures" / "finance-insurance-partner.html"
).read_text(encoding="utf-8")


async def stub_partner_site(page):
  # The external site is served by a local stub so the test makes no network calls.
  await page.route(f"{PARTNER}**", lambda route: route.fulfill(status=200, content_type="text/html", body=PARTNER_PAGE))


async def settle(page):
  await page.wait_for_url(lambda url: url.startswith(PARTNER) or urlsplit(url).path == "/accounts")
  await page.locator("h1").first.wait_for()


async def inspect(page):
  return {"url": page.url.split("?")[0], "h1": await page.locator("h1").first.inner_text()}


def test_fp_sem_057_requires_the_observed_destination():
  assert_registered(CASE, "finance.help.insurancePartnerLink", "activationTarget")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S008"], "routes": ["/help"]}


def test_fp_sem_057_only_observed_in_app_destination_is_recovered(finance_spa, finance_browser, tmp_path):
  seen = {}
  for label, profile, destination_state in (
    ("source-only", profile_for(CASE), None),
    ("clean", CLEAN, "external-partner"),
    ("seeded", profile_for(CASE), "accounts"),
  ):
    manifest, seen[label] = run_async(finance_browser, acquire_transition(
      finance_browser, finance_spa.base_url, tmp_path / label, profile=profile, state="help",
      source_name="help", trigger_testid="insurance-partner-link", transition_text="activate insurance partner link",
      destination_state=destination_state, interact=stub_partner_site, settle=settle, inspect=inspect,
    ))
    assert manifest["transition_count"] == (0 if destination_state is None else 1)

  assert seen["clean"] == {"url": PARTNER, "h1": "Insurance partner"}
  assert seen["seeded"] == {"url": f"{finance_spa.base_url}/accounts", "h1": "Accounts overview"}

  assert score(tmp_path / "clean", CASE, "clean") == (0, 0)
  assert score(tmp_path / "seeded", CASE, "seeded") == (1, 1)
  # Without the observed transition the unchanged external link is not enough.
  assert score(tmp_path / "source-only", CASE, "source-only") == (0, 0)
  # Source states are identical: link text and external href are unchanged.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "state_0000")
