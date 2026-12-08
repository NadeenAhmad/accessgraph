"""cp-sem-048 (form-label-mismatch): Assignment upload field is labeled Upload profile photo."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-048"
PROFILE = "course-portal-cp-sem-048"
TARGET = '[data-testid="exercise-upload"]'


def test_cp_sem_048_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.lesson.exerciseUpload": {"labelText": "Upload profile photo"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis/lesson-1"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_048_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'Upload your exercise (PDF or DOCX)', 0), ("seeded", PROFILE, 'Upload profile photo', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-1") as run:
        page = run.page
        assert run.reached_route == "/course/data-analysis/lesson-1"
        assert await page.locator('[data-testid="exercise-upload-label"]').inner_text() == value
        assert await page.locator(TARGET).get_attribute("accept") == ".pdf,.docx"
        assert await page.locator("#exercise-heading").inner_text() == "Submit chart exercise"
        await capture(page, tmp_path / label, state_name="lesson-1", action_path=["open /course/data-analysis/lesson-1"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "form-label-mismatch")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the matched control is the exercise file input.
    assert matched[0]["id"] == "exercise-file" and matched[0]["type"] == "file"

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "lesson-1", scope_testids=('exercise-upload-label',))
