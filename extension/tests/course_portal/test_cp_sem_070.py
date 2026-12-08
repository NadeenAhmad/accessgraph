"""cp-sem-070 (widget-label-purpose-mismatch, graph): Outline tree item Lesson 4 opens Lesson 2."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, capture_transition, check_single_fault, course_browser, course_spa,
  fill_enrollment, open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-070"
PROFILE = "course-portal-cp-sem-070"
TRIGGER = '[data-testid="outline-item-4"]'


def test_cp_sem_070_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.lesson.outline.lesson4": {"activationTargetRoute": "/course/data-analysis/lesson-2"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis/lesson-1"]}
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_candidate"]['destination_route'] == '/course/data-analysis/lesson-2'
  assert variant["expected_candidate"]['destination_heading'] == 'Lesson 2: Mean and median'


async def prepare(page):
  """Reach the source state through real UI actions."""
  pass


def test_cp_sem_070_requires_observed_result(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, '/course/data-analysis/lesson-4', 0), ("seeded", PROFILE, '/course/data-analysis/lesson-2', 1))
    for label, profile, dest, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-1") as run:
        page = run.page
        await prepare(page)
        pass

        async def settled():
          await page.wait_for_function("(d) => location.pathname + location.hash === d", arg=dest)
          await page.locator("main h1").wait_for()

        await capture_transition(
          page, tmp_path / label, source_name="source", source_selectors=[TRIGGER],
          trigger_testid="outline-item-4", action_text="activate outline item Lesson 4", destination_name="result", wait_for=settled,
        )
        assert await page.evaluate("() => location.pathname + location.hash") == dest
        assert await page.locator("main h1").inner_text() == {'clean': 'Lesson 4: Correlation', 'seeded': 'Lesson 2: Mean and median'}[label]

      build_candidates(tmp_path / label, "widget-label-purpose-mismatch")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the seeded source state without the observed result is not recovered.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="lesson-1") as run:
      await prepare(run.page)
      await capture(run.page, tmp_path / "source-only", state_name="source", action_path=["prepare source"], selectors=[TRIGGER])
    build_candidates(tmp_path / "source-only", "widget-label-purpose-mismatch")
    score(tmp_path / "source-only", config_id=PROFILE, label="source-only", expected=0)

  run_async(course_browser, verify())
  # The source state is identical in clean and seeded runs; only the observed result differs.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "source")
