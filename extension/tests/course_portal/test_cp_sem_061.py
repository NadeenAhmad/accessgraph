"""cp-sem-061 (link-text-mismatch, graph): View course link on the Statistics card opens Visual Design."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, capture_transition, check_single_fault, course_browser, course_spa,
  fill_enrollment, open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-061"
PROFILE = "course-portal-cp-sem-061"
TRIGGER = '[data-testid="course-link-statistics"]'


def test_cp_sem_061_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.catalog.card.statistics.link": {"activationTargetRoute": "/course/visual-design"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/catalog"]}
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_candidate"]['destination_route'] == '/course/visual-design'
  assert variant["expected_candidate"]['destination_heading'] == 'Visual Design Foundations'


async def prepare(page):
  """Reach the source state through real UI actions."""
  pass


def test_cp_sem_061_requires_observed_result(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, '/course/statistics', 0), ("seeded", PROFILE, '/course/visual-design', 1))
    for label, profile, dest, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="catalog") as run:
        page = run.page
        await prepare(page)
        assert await page.locator(TRIGGER).get_attribute("href") == "/course/statistics"

        async def settled():
          await page.wait_for_function("(d) => location.pathname + location.hash === d", arg=dest)
          await page.locator("main h1").wait_for()

        await capture_transition(
          page, tmp_path / label, source_name="source", source_selectors=[TRIGGER],
          trigger_testid="course-link-statistics", action_text="activate View Statistics for Research", destination_name="result", wait_for=settled,
        )
        assert await page.evaluate("() => location.pathname + location.hash") == dest
        assert await page.locator("main h1").inner_text() == {'clean': 'Statistics for Research', 'seeded': 'Visual Design Foundations'}[label]

      build_candidates(tmp_path / label, "link-text-mismatch")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the seeded source state without the observed result is not recovered.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="catalog") as run:
      await prepare(run.page)
      await capture(run.page, tmp_path / "source-only", state_name="source", action_path=["prepare source"], selectors=[TRIGGER])
    build_candidates(tmp_path / "source-only", "link-text-mismatch")
    score(tmp_path / "source-only", config_id=PROFILE, label="source-only", expected=0)

  run_async(course_browser, verify())
  # The source state is identical in clean and seeded runs; only the observed result differs.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "source")
