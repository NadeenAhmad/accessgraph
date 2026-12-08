"""cp-sem-062 (link-text-mismatch, graph): Previous lesson link on Lesson 2 opens Lesson 3."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, capture_transition, check_single_fault, course_browser, course_spa,
  fill_enrollment, open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-062"
PROFILE = "course-portal-cp-sem-062"
TRIGGER = '[data-testid="previous-lesson"]'


def test_cp_sem_062_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.lesson.previousLink": {"opens": "following"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis/lesson-2"]}
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_candidate"]['destination_route'] == '/course/data-analysis/lesson-3'
  assert variant["expected_candidate"]['destination_heading'] == 'Lesson 3: Building charts'


async def prepare(page):
  """Reach the source state through real UI actions."""
  pass


def test_cp_sem_062_requires_observed_result(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, '/course/data-analysis/lesson-1', 0), ("seeded", PROFILE, '/course/data-analysis/lesson-3', 1))
    for label, profile, dest, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-2") as run:
        page = run.page
        await prepare(page)
        assert await page.locator(TRIGGER).get_attribute("href") == "/course/data-analysis/lesson-1"

        async def settled():
          await page.wait_for_function("(d) => location.pathname + location.hash === d", arg=dest)
          await page.locator("main h1").wait_for()

        await capture_transition(
          page, tmp_path / label, source_name="source", source_selectors=[TRIGGER],
          trigger_testid="previous-lesson", action_text="activate Previous lesson", destination_name="result", wait_for=settled,
        )
        assert await page.evaluate("() => location.pathname + location.hash") == dest
        assert await page.locator("main h1").inner_text() == {'clean': 'Lesson 1: Reading bar charts', 'seeded': 'Lesson 3: Building charts'}[label]

      build_candidates(tmp_path / label, "link-text-mismatch")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the seeded source state without the observed result is not recovered.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="lesson-2") as run:
      await prepare(run.page)
      await capture(run.page, tmp_path / "source-only", state_name="source", action_path=["prepare source"], selectors=[TRIGGER])
    build_candidates(tmp_path / "source-only", "link-text-mismatch")
    score(tmp_path / "source-only", config_id=PROFILE, label="source-only", expected=0)

  run_async(course_browser, verify())
  # The source state is identical in clean and seeded runs; only the observed result differs.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "source")
