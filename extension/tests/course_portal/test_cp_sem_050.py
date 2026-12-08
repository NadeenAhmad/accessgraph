"""cp-sem-050 (error-message-mismatch): Student ID error contradicts the format hint."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa, fill_enrollment,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-050"
PROFILE = "course-portal-cp-sem-050"
ERROR = '[data-testid="enroll-student-id-error"]'


def test_cp_sem_050_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {
    "course.enroll.studentId.validationMessage": {
      "formatMessage": "Student ID must be 6 letters.",
    },
  }
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/enroll"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_050_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (
      ("clean", CLEAN, "Enter 8 digits, for example 20261234.", 0),
      ("seeded", PROFILE, "Student ID must be 6 letters.", 1),
    )
    for label, profile, message, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="enroll") as run:
        page = run.page
        await fill_enrollment(page, student_id="ABC")
        await page.locator('[data-testid="enroll-submit"]').click()
        await page.locator(ERROR).wait_for(state="visible")
        assert await page.locator(ERROR).inner_text() == message
        student_id = page.locator('[data-testid="enroll-student-id"]')
        assert await student_id.get_attribute("aria-invalid") == "true"
        assert await student_id.get_attribute("aria-describedby") == "student-id-hint student-id-error"
        assert await page.locator("#student-id-hint").inner_text() == "8 digits, e.g. 20261234"
        assert await page.locator(".field-error").count() == 1
        await capture(page, tmp_path / label, state_name="enroll-submitted",
                      action_path=["open Enroll", "fill details with Student ID ABC", "submit"], selectors=[ERROR])

      build_candidates(tmp_path / label, "error-message-mismatch")
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the matched control is Student ID (the only invalid field), not Email.
    assert matched[0]["id"] == "student-id"

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "enroll-submitted", scope_testids=("enroll-student-id-error",))
