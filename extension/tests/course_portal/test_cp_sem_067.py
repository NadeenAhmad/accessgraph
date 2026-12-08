"""cp-sem-067 (button-label-mismatch, graph): Expand all collapses all syllabus modules."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, capture_transition, check_single_fault, course_browser, course_spa,
  fill_enrollment, open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-067"
PROFILE = "course-portal-cp-sem-067"
TRIGGER = '[data-testid="syllabus-expand-all"]'


def test_cp_sem_067_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.lesson.syllabus.expandAll": {"action": "collapse"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis/lesson-1"]}
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_candidate"]['destination_route'] == '/course/data-analysis/lesson-1'


async def prepare(page):
  """Reach the source state through real UI actions."""
  await page.locator('[data-testid="syllabus-header-1"]').click()
  await page.locator("#syllabus-panel-1").wait_for(state="visible")


def test_cp_sem_067_requires_observed_result(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'All syllabus modules expanded.', 0), ("seeded", PROFILE, 'All syllabus modules collapsed.', 1))
    for label, profile, dest, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-1") as run:
        page = run.page
        await prepare(page)
        assert await page.locator("#syllabus-panel-2").is_hidden()

        async def settled():
          await page.locator('[data-testid="syllabus-status"]', has_text=dest).wait_for()

        await capture_transition(
          page, tmp_path / label, source_name="source", source_selectors=[TRIGGER],
          trigger_testid="syllabus-expand-all", action_text="activate Expand all", destination_name="result", wait_for=settled,
        )
        visible = [await page.locator(f"#syllabus-panel-{n}").is_visible() for n in (1, 2, 3)]
        assert visible == {"clean": [True, True, True], "seeded": [False, False, False]}[label]
        assert await page.locator(TRIGGER).inner_text() == "Expand all"

      build_candidates(tmp_path / label, "button-label-mismatch")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the seeded source state without the observed result is not recovered.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="lesson-1") as run:
      await prepare(run.page)
      await capture(run.page, tmp_path / "source-only", state_name="source", action_path=["prepare source"], selectors=[TRIGGER])
    build_candidates(tmp_path / "source-only", "button-label-mismatch")
    score(tmp_path / "source-only", config_id=PROFILE, label="source-only", expected=0)

  run_async(course_browser, verify())
  # The source state is identical in clean and seeded runs; only the observed result differs.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "source")
