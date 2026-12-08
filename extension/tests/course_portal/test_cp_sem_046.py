"""cp-sem-046 (form-label-mismatch): Code of conduct checkbox is labeled as newsletter subscription."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-046"
PROFILE = "course-portal-cp-sem-046"
TARGET = '[data-testid="enroll-code-of-conduct"]'


def test_cp_sem_046_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.enroll.codeOfConduct": {"labelText": "Subscribe to the newsletter"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/enroll"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_046_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'I agree to the course code of conduct', 0), ("seeded", PROFILE, 'Subscribe to the newsletter', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="enroll") as run:
        page = run.page
        assert run.reached_route == "/enroll"
        assert await page.locator('[data-testid="enroll-code-of-conduct-label"]').inner_text() == value
        assert await page.locator(TARGET).get_attribute("required") == ""
        assert await page.get_by_role("link", name="Read the code of conduct").count() == 1
        await capture(page, tmp_path / label, state_name="enroll", action_path=["open /enroll"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "form-label-mismatch")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the matched control is the required checkbox, not another enrollment field.
    assert matched[0]["id"] == "code-of-conduct" and matched[0]["type"] == "checkbox"

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "enroll", scope_testids=('enroll-code-of-conduct-label',))
