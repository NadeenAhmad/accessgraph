"""cp-sem-012 (table-header-association-mismatch): Wednesday afternoon session cell is associated with Morning."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-012"
PROFILE = "course-portal-cp-sem-012"
CELL = '[data-testid="session-cell-wednesday-afternoon"]'


def test_cp_sem_012_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {
    "course.grades.sessions.wednesday.afternoon": {"headerIds": ["sessions-row-wednesday", "sessions-col-morning"]}
  }
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/grades"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_012_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (
      ("clean", CLEAN, "sessions-row-wednesday sessions-col-afternoon", 0),
      ("seeded", PROFILE, "sessions-row-wednesday sessions-col-morning", 1),
    )
    for label, profile, headers, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="grades") as run:
        page = run.page
        assert run.reached_route == "/grades"
        assert await page.locator(CELL).inner_text() == "Office hours, 14:00–15:00"
        assert await page.locator(CELL).get_attribute("headers") == headers
        assert await page.locator("#sessions-col-afternoon").inner_text() == "Afternoon (14:00)"
        assert await page.locator("#sessions-col-morning").inner_text() == "Morning (09:00)"
        morning = page.locator('[data-testid="session-cell-wednesday-morning"]')
        assert await morning.get_attribute("headers") == "sessions-row-wednesday sessions-col-morning"
        await capture(page, tmp_path / label, state_name="grades", action_path=["open Grades"], selectors=[CELL])

      candidates = build_candidates(tmp_path / label, "table-header-association-mismatch")
      assert len(candidates) == 2
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the gradebook variant (cp-sem-008) does not match the session-table fault.
    score(tmp_path / "seeded", config_id="course-portal-cp-sem-008", label="neighbour", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "grades", scope_testids=("session-cell-wednesday-afternoon",))
