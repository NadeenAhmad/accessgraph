"""fp-sem-053: PDF item in the Download statement menu is named Print statement (widget-label-purpose-mismatch)."""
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

CASE = "fp-sem-053"
ITEMS_JS = "items => items.map(item => [item.textContent, item.getAttribute('aria-label')])"


async def open_menu(page):
  await page.get_by_role("button", name="Download statement").click()
  await page.get_by_role("menu").wait_for()


async def inspect(page):
  return await page.get_by_role("menuitem").evaluate_all(ITEMS_JS)


async def choose_pdf(page):
  await open_menu(page)
  async with page.expect_download() as download:
    await page.get_by_test_id("download-menu-pdf").click()
  return (await download.value).suggested_filename


def test_fp_sem_053_is_registered_as_post_interaction_case():
  assert_registered(CASE, "finance.statements.pdfMenuItem", "accessibleName")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S006"], "routes": ["/statements"]}


def test_fp_sem_053_only_seeded_menu_item_name_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="statements",
      focused_state_name="statements-download-menu-open", action_path=["open Statements", "open Download statement menu"],
      interact=open_menu, inspect=inspect,
    ))

  assert seen["clean"] == [["PDF", "Download as PDF"], ["CSV", "Download as CSV"]]
  assert seen["seeded"] == [["PDF", "Print statement"], ["CSV", "Download as CSV"]]
  # The seeded PDF item still downloads the PDF statement.
  downloaded = run_async(finance_browser, acquire(
    finance_browser, finance_spa.base_url, tmp_path / "seeded-download", profile=profile_for(CASE),
    state="statements", focused_state_name="statements", action_path=["download PDF"], inspect=choose_pdf,
  ))
  assert downloaded == "2026-04.pdf"

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the neighbouring CSV item does not match the expectation.
  def retarget(variant):
    variant["expected_evidence"].update(selector_hint='[data-testid="download-menu-csv"]')
    variant["expected_evidence"]["attributes"]["text"] = "CSV"

  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, retarget) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S006", scope=("download-menu-pdf",))
