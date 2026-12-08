"""cp-sem-017 (widget-label-purpose-mismatch): carousel pager tab names the course on a different slide."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-017"
PROFILE = "course-portal-cp-sem-017"
TAB = '[data-testid="carousel-tab-2"]'


def test_cp_sem_017_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.catalog.carouselTab2": {"accessibleName": "Slide 2 of 3: Statistics for Research"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/catalog"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_017_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (
      ("clean", CLEAN, "Slide 2 of 3: Visual Design Foundations", 0),
      ("seeded", PROFILE, "Slide 2 of 3: Statistics for Research", 1),
    )
    for label, profile, name, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="catalog") as run:
        page = run.page
        assert await page.locator(TAB).get_attribute("aria-label") == name
        assert await page.locator(TAB).get_attribute("aria-controls") == "featured-slide-2"
        assert await page.locator('[data-testid="carousel-tab-3"]').get_attribute("aria-label") == (
          "Slide 3 of 3: Statistics for Research")
        await capture(page, tmp_path / label, state_name="catalog", action_path=["open Catalogue"], selectors=[TAB])
        await page.locator(TAB).click()
        assert await page.locator("#featured-slide-2 h3").inner_text() == "Visual Design Foundations"

      build_candidates(tmp_path / label, "widget-label-purpose-mismatch")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the correctly named slide 3 tab (Statistics for Research) is not the matched element.
    matched = score(tmp_path / "seeded", config_id=PROFILE, label="target", expected=1)
    assert matched[0]["text"] == "2" and matched[0]["aria_controls"] == "featured-slide-2"

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "catalog", scope_testids=("carousel-tab-2",))
