"""cp-sem-011 (table-header-association-mismatch): Score and Weight header ids are swapped."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-011"
PROFILE = "course-portal-cp-sem-011"
SCORE_HEADER = '[data-testid="grade-header-score"]'
WEIGHT_HEADER = '[data-testid="grade-header-weight"]'


def test_cp_sem_011_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {
    "course.grades.header.score": {"id": "grade-col-weight"},
    "course.grades.header.weight": {"id": "grade-col-score"},
  }
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/grades"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_011_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (
      ("clean", CLEAN, "grade-col-score", "grade-col-weight", 0),
      ("seeded", PROFILE, "grade-col-weight", "grade-col-score", 1),
    )
    for label, profile, score_id, weight_id, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="grades") as run:
        page = run.page
        assert run.reached_route == "/grades"
        assert await page.locator(SCORE_HEADER).inner_text() == "Score"
        assert await page.locator(SCORE_HEADER).get_attribute("id") == score_id
        assert await page.locator(WEIGHT_HEADER).inner_text() == "Weight"
        assert await page.locator(WEIGHT_HEADER).get_attribute("id") == weight_id
        quiz_score = page.locator('[data-testid="grade-cell-quiz1-score"]')
        assert await quiz_score.inner_text() == "18/20"
        assert await quiz_score.get_attribute("headers") == "grade-row-quiz1 grade-col-score"
        await capture(page, tmp_path / label, state_name="grades", action_path=["open Grades"], selectors=[SCORE_HEADER])

      candidates = build_candidates(tmp_path / label, "table-header-association-mismatch")
      assert len(candidates) == 2
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the sibling variant for the same gradebook cell (cp-sem-008) does not match this run.
    score(tmp_path / "seeded", config_id="course-portal-cp-sem-008", label="neighbour", expected=0)

  run_async(course_browser, verify())
  check_single_fault(
    tmp_path / "clean", tmp_path / "seeded", "grades", scope_testids=("grade-header-score", "grade-header-weight")
  )
