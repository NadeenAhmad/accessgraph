"""cp-sem-018 (image-alt-not-descriptive): Study-hours chart alt text reverses the trend."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-018"
PROFILE = "course-portal-cp-sem-018"
TARGET = '[data-testid="study-hours-chart"]'


def test_cp_sem_018_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.lesson.studyHoursChart": {"alt": "Weekly study hours fall from 8 to 2 over six weeks."}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis/lesson-1"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_018_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'Weekly study hours rise from 2 to 8 over six weeks.', 0), ("seeded", PROFILE, 'Weekly study hours fall from 8 to 2 over six weeks.', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-1") as run:
        page = run.page
        assert run.reached_route == "/course/data-analysis/lesson-1"
        assert await page.locator(TARGET).get_attribute("alt") == value
        assert await page.locator(TARGET).get_attribute("src") == "/images/study-hours-chart.svg"
        assert "rose steadily" in await page.locator("figure").first.inner_text()
        await capture(page, tmp_path / label, state_name="lesson-1", action_path=["open /course/data-analysis/lesson-1"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "image-alt-not-descriptive")
      assert len(candidates) == 2
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the neighbouring process-diagram variant (cp-sem-021) does not match this run.
    score(tmp_path / "seeded", config_id="course-portal-cp-sem-021", label="neighbour", expected=0)
    assert "study-hours-chart.svg" in matched[0]["src"]

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "lesson-1", scope_testids=('study-hours-chart',))
