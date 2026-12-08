"""cp-sem-036 (link-text-mismatch): Table of contents link Assessment criteria jumps to the schedule section."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-036"
PROFILE = "course-portal-cp-sem-036"
TARGET = '[data-testid="toc-assessment"]'


def test_cp_sem_036_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.dataAnalysis.toc.assessment": {"href": "#schedule"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_036_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, '#assessment', 0), ("seeded", PROFILE, '#schedule', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="course") as run:
        page = run.page
        assert run.reached_route == "/course/data-analysis"
        assert await page.locator(TARGET).get_attribute("href") == value
        assert await page.locator(TARGET).inner_text() == "Assessment criteria"
        assert await page.locator("#schedule h2").inner_text() == "Course schedule"
        await capture(page, tmp_path / label, state_name="course", action_path=["open /course/data-analysis"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "link-text-mismatch")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the genuine Course schedule link with the same #schedule href is not matched.
    assert matched[0]["text"] == "Assessment criteria"

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "course", scope_testids=('toc-assessment',))
