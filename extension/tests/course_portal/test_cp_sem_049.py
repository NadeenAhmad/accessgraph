"""cp-sem-049 (error-message-mismatch): already-registered email gets a password-length error."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa, fill_enrollment,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-049"
PROFILE = "course-portal-cp-sem-049"
ERROR = '[data-testid="enroll-email-error"]'


def test_cp_sem_049_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.enroll.email": {"duplicateMessage": "Password must be at least 8 characters."}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/enroll"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_049_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (
      ("clean", CLEAN, "This email is already enrolled.", 0),
      ("seeded", PROFILE, "Password must be at least 8 characters.", 1),
    )
    for label, profile, message, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="enroll") as run:
        page = run.page
        await fill_enrollment(page, email="maya@halden.example")
        await page.locator('[data-testid="enroll-submit"]').click()
        await page.locator(ERROR).wait_for(state="visible")
        assert await page.locator(ERROR).inner_text() == message
        email = page.locator('[data-testid="enroll-email"]')
        assert await email.get_attribute("aria-invalid") == "true"
        assert await email.get_attribute("aria-describedby") == "email-hint email-error"
        assert await page.locator(".field-error").count() == 1
        assert await page.locator('input[type="password"]').count() == 0
        await capture(page, tmp_path / label, state_name="enroll-submitted",
                      action_path=["open Enroll", "fill valid details with maya@halden.example", "submit"], selectors=[ERROR])

      build_candidates(tmp_path / label, "error-message-mismatch")
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the matched control is Email, and the format-message variant (cp-sem-051) does not match.
    assert matched[0]["id"] == "email"
    score(tmp_path / "seeded", config_id="course-portal-cp-sem-051", label="neighbour", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "enroll-submitted", scope_testids=("enroll-email-error",))
