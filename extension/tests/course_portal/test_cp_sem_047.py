"""cp-sem-047 (form-label-mismatch): Student ID field is labelled by the email hint."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-047"
PROFILE = "course-portal-cp-sem-047"
TARGET = '[data-testid="enroll-student-id"]'


def test_cp_sem_047_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.enroll.studentId": {"labelledBy": "email-hint"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/enroll"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_047_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, None, 0), ("seeded", PROFILE, 'email-hint', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="enroll") as run:
        page = run.page
        assert run.reached_route == "/enroll"
        assert await page.locator(TARGET).get_attribute("aria-labelledby") == value
        assert await page.locator("#email-hint").inner_text() == "We will send your confirmation to this address."
        assert await page.locator('label[for="student-id"]').inner_text() == "Student ID"
        await capture(page, tmp_path / label, state_name="enroll", action_path=["open /enroll"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "form-label-mismatch")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the Email field, which is described by the same hint, is not matched.
    assert matched[0]["id"] == "student-id"

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "enroll", scope_testids=('enroll-student-id',))
