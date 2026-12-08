"""cp-sem-014 (widget-label-purpose-mismatch, graph): Sort menu item Newest first sorts courses by rating."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, capture_transition, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-014"
PROFILE = "course-portal-cp-sem-014"
ITEM = '[data-testid="sort-option-newest"]'
CARD_HEADINGS = ".course-card h3"


def test_cp_sem_014_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.catalog.sortNewest": {"sortKey": "rating"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/catalog"]}
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_candidate"]["destination_heading"] == "Statistics for Research"


def test_cp_sem_014_requires_observed_sort_result(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (
      ("clean", CLEAN, ["Español conversacional A1", "Visual Design Foundations", "Data Analysis Basics", "Statistics for Research"], 0),
      ("seeded", PROFILE, ["Statistics for Research", "Data Analysis Basics", "Español conversacional A1", "Visual Design Foundations"], 1),
    )
    for label, profile, order, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="catalog") as run:
        page = run.page
        assert await page.locator(CARD_HEADINGS).all_inner_texts() == [
          "Data Analysis Basics", "Español conversacional A1", "Statistics for Research", "Visual Design Foundations"]
        await page.locator('[data-testid="sort-menu-button"]').click()
        await page.locator(ITEM).wait_for(state="visible")
        assert await page.locator(ITEM).inner_text() == "Newest first"
        assert await page.locator(ITEM).get_attribute("role") == "menuitem"

        async def menu_closed():
          await page.locator("#sort-menu").wait_for(state="hidden")

        await capture_transition(
          page, tmp_path / label, source_name="catalog-sort-open", source_selectors=[ITEM],
          trigger_testid="sort-option-newest", action_text="activate Newest first",
          destination_name="catalog-sorted", wait_for=menu_closed,
        )
        assert await page.locator(CARD_HEADINGS).all_inner_texts() == order
        assert await page.locator(".sort-summary").inner_text() == "Sorted by: Newest first"

      candidates = build_candidates(tmp_path / label, "widget-label-purpose-mismatch")
      newest = [c for c in candidates if c["evidence"]["primary"]["widget"]["text"] == "Newest first"]
      assert len(newest) == 1
      destination = newest[0]["evidence"]["supporting"]["destination_state_context_v1"]["destinations"][0]
      assert destination["target_primary_headings"][4]["text"] == order[0]
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: without the observed destination the seeded source state alone is not recovered.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="catalog") as run:
      await run.page.locator('[data-testid="sort-menu-button"]').click()
      await capture(run.page, tmp_path / "source-only", state_name="catalog-sort-open", action_path=["open Sort courses"], selectors=[ITEM])
    build_candidates(tmp_path / "source-only", "widget-label-purpose-mismatch")
    score(tmp_path / "source-only", config_id=PROFILE, label="source-only", expected=0)

  run_async(course_browser, verify())
  # The source state is identical (label and wiring unchanged); only the observed result differs.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "catalog-sort-open")
