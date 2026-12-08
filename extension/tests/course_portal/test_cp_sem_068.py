"""cp-sem-068 (button-label-mismatch, graph): Add Wednesday session to calendar confirms Friday."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, capture_transition, check_single_fault, course_browser, course_spa,
  fill_enrollment, open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-068"
PROFILE = "course-portal-cp-sem-068"
TRIGGER = '[data-testid="calendar-add-wednesday"]'


def test_cp_sem_068_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.grades.calendar.wednesday": {"addsSessionOf": "friday"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/grades"]}
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_candidate"]['destination_route'] == '/grades'


async def prepare(page):
  """Reach the source state through real UI actions."""
  pass


def test_cp_sem_068_requires_observed_result(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'Wednesday office hours added to your calendar.', 0), ("seeded", PROFILE, 'Friday session added to your calendar.', 1))
    for label, profile, dest, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="grades") as run:
        page = run.page
        await prepare(page)
        pass

        async def settled():
          await page.locator('[data-testid="calendar-status"]', has_text=dest).wait_for()

        await capture_transition(
          page, tmp_path / label, source_name="source", source_selectors=[TRIGGER],
          trigger_testid="calendar-add-wednesday", action_text="activate Add Wednesday session to calendar", destination_name="result", wait_for=settled,
        )
        assert await page.locator('[data-testid="calendar-status"]').inner_text() == dest

      build_candidates(tmp_path / label, "button-label-mismatch")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the seeded source state without the observed result is not recovered.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="grades") as run:
      await prepare(run.page)
      await capture(run.page, tmp_path / "source-only", state_name="source", action_path=["prepare source"], selectors=[TRIGGER])
    build_candidates(tmp_path / "source-only", "button-label-mismatch")
    score(tmp_path / "source-only", config_id=PROFILE, label="source-only", expected=0)

  run_async(course_browser, verify())
  # The source state is identical in clean and seeded runs; only the observed result differs.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "source")
