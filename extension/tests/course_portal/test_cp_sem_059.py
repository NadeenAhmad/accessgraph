"""cp-sem-059 (heading-not-descriptive): Live sessions table section is headed Assignment deadlines."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-059"
PROFILE = "course-portal-cp-sem-059"
TARGET = '[data-testid="sessions-heading"]'


def test_cp_sem_059_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.grades.sessionsHeading": {"text": "Assignment deadlines"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/grades"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_059_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'Live sessions', 0), ("seeded", PROFILE, 'Assignment deadlines', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="grades") as run:
        page = run.page
        assert run.reached_route == "/grades"
        assert await page.locator(TARGET).inner_text() == value
        assert await page.locator('[data-testid="sessions-table"] caption').inner_text() == "Weekly live sessions for Data Analysis Basics"
        assert await page.locator('[data-testid="session-cell-wednesday-afternoon"]').inner_text() == "Office hours, 14:00–15:00"
        await capture(page, tmp_path / label, state_name="grades", action_path=["open /grades"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "heading-not-descriptive")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the gradebook term heading (Autumn term grades) on the same page is not the matched heading.
    target = [c for c in candidates if 'sessions-heading' in c['evidence']['dom_snippets'][0]['html']]
    assert len(target) == 1 and [m['candidate_id'] for m in matched] == [target[0]['candidate_id']]

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "grades", scope_testids=('sessions-heading',))
