"""cp-sem-022 (image-alt-not-descriptive): Help screenshot alt describes the gradebook instead of the enrollment form."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-022"
PROFILE = "course-portal-cp-sem-022"
TARGET = '[data-testid="enroll-screenshot"]'


def test_cp_sem_022_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.help.screenshot": {"alt": "Screenshot of the gradebook"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/help"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_022_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'Screenshot of the enrollment form', 0), ("seeded", PROFILE, 'Screenshot of the gradebook', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="help") as run:
        page = run.page
        assert run.reached_route == "/help"
        assert await page.locator(TARGET).get_attribute("alt") == value
        assert await page.locator("#how-to-enroll-heading").inner_text() == "How to enroll"
        await capture(page, tmp_path / label, state_name="help", action_path=["open /help"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "image-alt-not-descriptive")
      assert len(candidates) == 1
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the matched element is the How to enroll screenshot.
    assert "enrollment-form-screenshot.svg" in matched[0]["src"]

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "help", scope_testids=('enroll-screenshot',))
