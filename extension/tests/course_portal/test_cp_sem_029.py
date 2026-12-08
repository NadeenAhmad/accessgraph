"""cp-sem-029 (landmark-purpose-mismatch): Video player region is named Course reviews."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-029"
PROFILE = "course-portal-cp-sem-029"
TARGET = '[data-testid="lesson-video-region"]'


def test_cp_sem_029_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.lesson.videoRegion": {"accessibleName": "Course reviews"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis/lesson-1"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_029_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'Lesson video', 0), ("seeded", PROFILE, 'Course reviews', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-1") as run:
        page = run.page
        assert run.reached_route == "/course/data-analysis/lesson-1"
        assert await page.locator(TARGET).get_attribute("aria-label") == value
        assert await page.locator(TARGET).locator("video").count() == 1
        assert await page.locator(TARGET).locator("button").all_inner_texts() == ["Play", "", "", "Show transcript"]
        await capture(page, tmp_path / label, state_name="lesson-1", action_path=["open /course/data-analysis/lesson-1"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "landmark-purpose-mismatch")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the matched region is the video region (it contains the video).
    assert matched[0]["tag"] == "section" and matched[0]["aria_label"] == "Course reviews"

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "lesson-1", scope_testids=('lesson-video-region',))
