"""cp-sem-028 (landmark-purpose-mismatch): Enrollment form landmark is named Payment details."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-028"
PROFILE = "course-portal-cp-sem-028"
TARGET = '[data-testid="enroll-form"]'


def test_cp_sem_028_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.enroll.form": {"accessibleName": "Payment details"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/enroll"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_028_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'Enrollment details', 0), ("seeded", PROFILE, 'Payment details', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="enroll") as run:
        page = run.page
        assert run.reached_route == "/enroll"
        assert await page.locator(TARGET).get_attribute("aria-label") == value
        assert await page.get_by_label("Student ID").count() == 1
        assert "card" not in (await page.locator(TARGET).inner_text()).lower()
        await capture(page, tmp_path / label, state_name="enroll", action_path=["open /enroll"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "landmark-purpose-mismatch")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the matched landmark is the enrollment form itself.
    assert matched[0]["tag"] == "form" and matched[0]["aria_label"] == "Payment details"

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "enroll", scope_testids=('enroll-form',))
