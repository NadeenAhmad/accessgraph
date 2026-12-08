"""cp-sem-013 (widget-label-purpose-mismatch): Module 2 accordion header expands the Module 3 panel."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture_transition, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-013"
PROFILE = "course-portal-cp-sem-013"
HEADER = '[data-testid="syllabus-header-2"]'


def test_cp_sem_013_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.lesson.syllabus.module2": {"controlsPanel": 3}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis/lesson-1"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_013_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (
      ("clean", CLEAN, "syllabus-panel-2", "syllabus-panel-2", 0),
      ("seeded", PROFILE, "syllabus-panel-3", "syllabus-panel-3", 1),
    )
    for label, profile, controls, visible_panel, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-1") as run:
        page = run.page
        assert await page.locator(HEADER).inner_text() == "Module 2: Mean and median"
        assert await page.locator(HEADER).get_attribute("aria-controls") == controls
        assert await page.locator(HEADER).get_attribute("aria-expanded") == "false"

        async def expanded():
          await page.locator(f"#{visible_panel}").wait_for(state="visible")

        await capture_transition(
          page, tmp_path / label, source_name="lesson-1", source_selectors=[HEADER],
          trigger_testid="syllabus-header-2", action_text="activate Module 2: Mean and median",
          destination_name="module-2-activated", wait_for=expanded,
        )
        assert await page.locator(HEADER).get_attribute("aria-expanded") == "true"
        assert await page.locator(f"#{visible_panel}").inner_text() == (
          "Measures of central tendency: how to calculate the mean and the median and when to use each. Includes Lesson 2."
          if label == "clean"
          else "Choosing a chart type and building bar and line charts from a table. Includes Lessons 3 and 4."
        )
        assert await page.locator("#syllabus-panel-1").is_hidden()

      candidates = build_candidates(tmp_path / label, "widget-label-purpose-mismatch")
      assert any(c["evidence"]["primary"]["widget"]["text"] == "Module 2: Mean and median" for c in candidates)
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the untouched Module 3 header controls its own panel and is not matched.
    module_3 = [c for c in build_candidates(tmp_path / "seeded", "widget-label-purpose-mismatch")
                if c["evidence"]["primary"]["widget"]["text"] == "Module 3: Building charts"]
    assert {c["evidence"]["primary"]["widget"]["aria_controls"] for c in module_3} == {"syllabus-panel-3"}

  run_async(course_browser, verify())
  # Before activation only the planted header wiring differs.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "lesson-1", scope_testids=("syllabus-header-2",))
  # After activation the differences are the header and the panels/header state it toggles.
  check_single_fault(
    tmp_path / "clean", tmp_path / "seeded", "module-2-activated",
    scope_testids=("syllabus-header-2", "syllabus-header-3", "syllabus-panel-2", "syllabus-panel-3"),
  )
