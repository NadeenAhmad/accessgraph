"""cp-sem-042 (heading-not-descriptive): progress heading count does not update after completing a lesson."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-042"
PROFILE = "course-portal-cp-sem-042"
HEADING = '[data-testid="progress-heading"]'


def test_cp_sem_042_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.lesson.progressHeading": {"tracksCompletion": False}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis/lesson-1"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_042_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, "2 lessons remaining", 0), ("seeded", PROFILE, "3 lessons remaining", 1))
    for label, profile, heading, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-1") as run:
        page = run.page
        assert await page.locator(HEADING).inner_text() == "3 lessons remaining"
        await capture(page, tmp_path / f"{label}-before", state_name="lesson-1", action_path=["open Lesson 1"], selectors=[HEADING])
        await page.get_by_role("button", name="Mark lesson complete").click()
        await page.get_by_role("button", name="Lesson completed").wait_for()
        assert await page.locator(HEADING).inner_text() == heading
        assert await page.locator('[data-testid="remaining-lessons"] li').all_inner_texts() == [
          "Lesson 2: Mean and median", "Lesson 3: Building charts"]
        await capture(page, tmp_path / label, state_name="lesson-1-completed",
                      action_path=["open Lesson 1", "activate Mark lesson complete"], selectors=[HEADING])

      build_candidates(tmp_path / label, "heading-not-descriptive")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: before completion the same heading text is correct (three lessons listed) and not matched.
    build_candidates(tmp_path / "seeded-before", "heading-not-descriptive")
    score(tmp_path / "seeded-before", config_id=PROFILE, label="before", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "lesson-1-completed", scope_testids=("progress-heading",))
