"""cp-sem-038 (button-label-mismatch): carousel previous and next buttons have swapped names."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-038"
PROFILE = "course-portal-cp-sem-038"
LEFT = '[data-testid="carousel-previous"]'
RIGHT = '[data-testid="carousel-next"]'


def test_cp_sem_038_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {
    "course.catalog.carouselPrevious": {"accessibleName": "Next slide"},
    "course.catalog.carouselNext": {"accessibleName": "Previous slide"},
  }
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/catalog"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_038_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (
      ("clean", CLEAN, "Previous slide", "Next slide", 0, 0),
      ("seeded", PROFILE, "Next slide", "Previous slide", 1, 2),
    )
    for label, profile, left_name, right_name, expected, entries in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="catalog") as run:
        page = run.page
        assert await page.locator(LEFT).get_attribute("aria-label") == left_name
        assert await page.locator(RIGHT).get_attribute("aria-label") == right_name
        assert await page.locator(f"{LEFT} polyline").get_attribute("points") == "15,4 7,12 15,20"
        await capture(page, tmp_path / label, state_name="catalog", action_path=["open Catalogue"], selectors=[LEFT, RIGHT])
        # Behaviour is unchanged: the left arrow goes back (wraps to slide 3), the right arrow goes forward.
        await page.locator(LEFT).click()
        assert await page.locator('[data-testid="carousel-tab-3"]').get_attribute("aria-selected") == "true"
        await page.locator(RIGHT).click()
        assert await page.locator('[data-testid="carousel-tab-1"]').get_attribute("aria-selected") == "true"

      build_candidates(tmp_path / label, "button-label-mismatch")
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected, matched_entries=entries)

    # Negative counterfactual: only the two arrow buttons are matched, not the pager tabs.
    assert sorted(item["aria_label"] for item in matched) == ["Next slide", "Previous slide"]

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "catalog", scope_testids=("carousel-previous", "carousel-next"))
