"""cp-sem-058 (table-header-association-mismatch): Final exam row cells are associated with the Midterm row header."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-058"
PROFILE = "course-portal-cp-sem-058"
ROW = '[data-testid="gradebook-row-final"]'


def test_cp_sem_058_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.grades.finalExamRow": {"rowHeaderId": "grade-row-midterm"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/grades"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_058_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, "grade-row-final", 0), ("seeded", PROFILE, "grade-row-midterm", 1))
    for label, profile, row_header, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="grades") as run:
        page = run.page
        assert await page.locator(f"{ROW} th").inner_text() == "Final exam"
        assert await page.locator(f"{ROW} td").all_inner_texts() == ["Not graded", "40%", "18 December 2026", "Not yet taken"]
        assert await page.locator(f"{ROW} td").evaluate_all("cells => cells.map((cell) => cell.getAttribute('headers'))") == [
          f"{row_header} grade-col-score", f"{row_header} grade-col-weight",
          f"{row_header} grade-col-due", f"{row_header} grade-col-status"]
        midterm = page.locator('[data-testid="gradebook-row-midterm"] td').first
        assert await midterm.get_attribute("headers") == "grade-row-midterm grade-col-score"
        await capture(page, tmp_path / label, state_name="grades", action_path=["open Grades"], selectors=[ROW])

      candidates = build_candidates(tmp_path / label, "table-header-association-mismatch")
      assert len(candidates) == 2
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the sibling gradebook variant (cp-sem-008) does not match this run.
    score(tmp_path / "seeded", config_id="course-portal-cp-sem-008", label="neighbour", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "grades", scope_testids=("gradebook-row-final",))
