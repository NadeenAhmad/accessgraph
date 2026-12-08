"""cp-sem-051 (error-message-mismatch): invalid email field says Looks good."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa, fill_enrollment,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-051"
PROFILE = "course-portal-cp-sem-051"
ERROR = '[data-testid="enroll-email-error"]'


def test_cp_sem_051_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.enroll.email": {"formatMessage": "Looks good!"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/enroll"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_051_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (
      ("clean", CLEAN, "Enter an email address like name@example.com.", 0),
      ("seeded", PROFILE, "Looks good!", 1),
    )
    for label, profile, message, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="enroll") as run:
        page = run.page
        await fill_enrollment(page, email="maya@")
        await page.locator('[data-testid="enroll-submit"]').click()
        await page.locator(ERROR).wait_for(state="visible")
        assert await page.locator(ERROR).inner_text() == message
        email = page.locator('[data-testid="enroll-email"]')
        assert await email.get_attribute("aria-invalid") == "true"
        assert await email.evaluate("element => element.validity.typeMismatch") is True
        assert await page.locator('[data-testid="enroll-success"]').count() == 0
        await capture(page, tmp_path / label, state_name="enroll-submitted",
                      action_path=["open Enroll", "fill details with email maya@", "submit"], selectors=[ERROR])

      build_candidates(tmp_path / label, "error-message-mismatch")
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the duplicate-email variant (cp-sem-049) does not match this run.
    assert matched[0]["id"] == "email"
    score(tmp_path / "seeded", config_id="course-portal-cp-sem-049", label="neighbour", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "enroll-submitted", scope_testids=("enroll-email-error",))
