"""cp-sem-055 (aria-state-mismatch): course outline marks Lesson 3 as selected on the Lesson 1 page."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-055"
PROFILE = "course-portal-cp-sem-055"
ITEM_1 = '[data-testid="outline-item-1"]'
ITEM_3 = '[data-testid="outline-item-3"]'


def test_cp_sem_055_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.lesson.outline": {"selectedLesson": 3}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis/lesson-1"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_055_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, "true", "false", 0), ("seeded", PROFILE, "false", "true", 1))
    for label, profile, item_1_selected, item_3_selected, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-1") as run:
        page = run.page
        assert await page.locator(ITEM_1).get_attribute("aria-selected") == item_1_selected
        assert await page.locator(ITEM_3).get_attribute("aria-selected") == item_3_selected
        assert await page.locator(ITEM_1).get_attribute("class") == "current-lesson"
        assert await page.locator(ITEM_1).get_attribute("tabindex") == "0"
        assert await page.locator(ITEM_3).get_attribute("class") is None
        assert await page.locator(".breadcrumb [aria-current=page]").inner_text() == "Lesson 1"
        await capture(page, tmp_path / label, state_name="lesson-1", action_path=["open Lesson 1"], selectors=[ITEM_3])

      build_candidates(tmp_path / label, "aria-state-mismatch")
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    assert matched[0]["text"] == "Lesson 3: Building charts"

    # Negative counterfactual: on the Lesson 3 page the clean outline legitimately selects Lesson 3 and is not matched.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=CLEAN, target_state="lesson-1") as run:
      await run.page.locator(ITEM_3).click()
      await run.page.wait_for_url("**/course/data-analysis/lesson-3")
      assert await run.page.locator(ITEM_3).get_attribute("aria-selected") == "true"
      await capture(
        run.page,
        tmp_path / "lesson-3",
        state_name="lesson-3",
        action_path=["open Lesson 3"],
        selectors=[ITEM_3],
        canonical_state_required=False,
      )
    build_candidates(tmp_path / "lesson-3", "aria-state-mismatch")
    score(tmp_path / "lesson-3", config_id=PROFILE, label="lesson-3", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "lesson-1", scope_testids=("outline-item-1", "outline-item-3"))
