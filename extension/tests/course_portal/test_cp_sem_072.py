"""cp-sem-072 (widget-label-purpose-mismatch, graph): Share menu item Copy link emails the link."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, capture_transition, check_single_fault, course_browser, course_spa,
  fill_enrollment, open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-072"
PROFILE = "course-portal-cp-sem-072"
TRIGGER = '[data-testid="share-copy-link"]'


def test_cp_sem_072_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.dataAnalysis.share.copyLink": {"resultMessage": "Link emailed to you."}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis"]}
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_candidate"]['destination_route'] == '/course/data-analysis'


async def prepare(page):
  """Reach the source state through real UI actions."""
  await page.locator('[data-testid="share-button"]').click()
  await page.locator(TRIGGER).wait_for(state="visible")


def test_cp_sem_072_requires_observed_result(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'Link copied.', 0), ("seeded", PROFILE, 'Link emailed to you.', 1))
    for label, profile, dest, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="course") as run:
        page = run.page
        await prepare(page)
        pass

        async def settled():
          await page.locator('[data-testid="share-status"]', has_text=dest).wait_for()

        await capture_transition(
          page, tmp_path / label, source_name="source", source_selectors=[TRIGGER],
          trigger_testid="share-copy-link", action_text="activate Copy link", destination_name="result", wait_for=settled,
        )
        assert await page.locator('[data-testid="share-status"]').inner_text() == dest

      build_candidates(tmp_path / label, "widget-label-purpose-mismatch")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the seeded source state without the observed result is not recovered.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="course") as run:
      await prepare(run.page)
      await capture(run.page, tmp_path / "source-only", state_name="source", action_path=["prepare source"], selectors=[TRIGGER])
    build_candidates(tmp_path / "source-only", "widget-label-purpose-mismatch")
    score(tmp_path / "source-only", config_id=PROFILE, label="source-only", expected=0)

  run_async(course_browser, verify())
  # The source state is identical in clean and seeded runs; only the observed result differs.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "source")
