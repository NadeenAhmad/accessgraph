"""cp-sem-021 (image-alt-not-descriptive): Process diagram alt lists the steps in reverse."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-021"
PROFILE = "course-portal-cp-sem-021"
TARGET = '[data-testid="process-diagram"]'


def test_cp_sem_021_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.lesson.processDiagram": {"alt": "Process: Analyze, then Clean, then Collect."}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis/lesson-1"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_021_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'Process: Collect, then Clean, then Analyze.', 0), ("seeded", PROFILE, 'Process: Analyze, then Clean, then Collect.', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-1") as run:
        page = run.page
        assert run.reached_route == "/course/data-analysis/lesson-1"
        assert await page.locator(TARGET).get_attribute("alt") == value
        assert "first collect the data, then clean it, then analyze it" in await page.locator("main").inner_text()
        await capture(page, tmp_path / label, state_name="lesson-1", action_path=["open /course/data-analysis/lesson-1"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "image-alt-not-descriptive")
      assert len(candidates) == 2
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the neighbouring chart variant (cp-sem-018) does not match this run.
    score(tmp_path / "seeded", config_id="course-portal-cp-sem-018", label="neighbour", expected=0)
    assert "process-diagram.svg" in matched[0]["src"]

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "lesson-1", scope_testids=('process-diagram',))
