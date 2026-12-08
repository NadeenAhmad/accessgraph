"""cp-sem-054 (autocomplete-purpose-mismatch): Birth day field declares the birth month purpose."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-054"
PROFILE = "course-portal-cp-sem-054"
TARGET = '[data-testid="enroll-birth-day"]'


def test_cp_sem_054_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.enroll.birthDay": {"autocomplete": "bday-month"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/enroll"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_054_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'bday-day', 0), ("seeded", PROFILE, 'bday-month', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="enroll") as run:
        page = run.page
        assert run.reached_route == "/enroll"
        assert await page.locator(TARGET).get_attribute("autocomplete") == value
        assert await page.locator('label[for="birth-day"]').inner_text() == "Day"
        assert await page.locator('[data-testid="enroll-birth-month"]').get_attribute("autocomplete") == "bday-month"
        await capture(page, tmp_path / label, state_name="enroll", action_path=["open /enroll"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "autocomplete-purpose-mismatch")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the genuine Month field with bday-month is not matched.
    assert matched[0]["id"] == "birth-day" and matched[0]["autocomplete"] == "bday-month"

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "enroll", scope_testids=('enroll-birth-day',))
