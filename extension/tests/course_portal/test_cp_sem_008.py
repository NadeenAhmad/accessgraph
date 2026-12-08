"""cp-sem-008 (table-header-association-mismatch): Quiz 1 score cell is also associated with the Due date header."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-008"
PROFILE = "course-portal-cp-sem-008"
CELL = '[data-testid="grade-cell-quiz1-score"]'


def test_cp_sem_008_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {
    "course.grades.quiz1.score": {"headerIds": ["grade-row-quiz1", "grade-col-score", "grade-col-due"]}
  }
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/grades"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_008_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (
      ("clean", CLEAN, "grade-row-quiz1 grade-col-score", 0),
      ("seeded", PROFILE, "grade-row-quiz1 grade-col-score grade-col-due", 1),
    )
    for label, profile, headers, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="grades") as run:
        page = run.page
        assert run.reached_route == "/grades"
        assert await page.title() == "Grades - Autumn term | Halden Academy"
        assert await page.locator(CELL).inner_text() == "18/20"
        assert await page.locator(CELL).get_attribute("headers") == headers
        assert await page.locator('[data-testid="grade-cell-quiz1-due"]').get_attribute("headers") == "grade-row-quiz1 grade-col-due"
        assert await page.locator("#grade-col-due").inner_text() == "Due date"
        await capture(page, tmp_path / label, state_name="grades", action_path=["open Grades"], selectors=[CELL])

      candidates = build_candidates(tmp_path / label, "table-header-association-mismatch")
      assert len(candidates) == 2
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the sibling variant for the same gradebook (cp-sem-011) does not match this run.
    score(tmp_path / "seeded", config_id="course-portal-cp-sem-011", label="neighbour", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "grades", scope_testids=("grade-cell-quiz1-score",))
