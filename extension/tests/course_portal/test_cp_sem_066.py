"""cp-sem-066 (button-label-mismatch, graph): Save and continue only saves."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, capture_transition, check_single_fault, course_browser, course_spa,
  fill_enrollment, open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-066"
PROFILE = "course-portal-cp-sem-066"
TRIGGER = '[data-testid="enroll-submit"]'


def test_cp_sem_066_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.enroll.saveAndContinue": {"advances": False}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/enroll"]}
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_candidate"]['destination_route'] == '/enroll'
  assert variant["expected_candidate"]['destination_heading'] == 'Step 1 of 2: Your details'


async def prepare(page):
  """Reach the source state through real UI actions."""
  await fill_enrollment(page)


def test_cp_sem_066_requires_observed_result(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'Step 2 of 2: Course choice', 0), ("seeded", PROFILE, 'Step 1 of 2: Your details', 1))
    for label, profile, dest, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="enroll") as run:
        page = run.page
        await prepare(page)
        assert await page.locator("#enroll-step-heading").inner_text() == "Step 1 of 2: Your details"

        async def settled():
          await page.locator('[data-testid="enroll-status"]', has_text="Details saved.").wait_for()

        await capture_transition(
          page, tmp_path / label, source_name="source", source_selectors=[TRIGGER],
          trigger_testid="enroll-submit", action_text="activate Save and continue", destination_name="result", wait_for=settled,
        )
        assert await page.locator("#enroll-step-heading").inner_text() == dest

      build_candidates(tmp_path / label, "button-label-mismatch")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the seeded source state without the observed result is not recovered.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="enroll") as run:
      await prepare(run.page)
      await capture(run.page, tmp_path / "source-only", state_name="source", action_path=["prepare source"], selectors=[TRIGGER])
    build_candidates(tmp_path / "source-only", "button-label-mismatch")
    score(tmp_path / "source-only", config_id=PROFILE, label="source-only", expected=0)

  run_async(course_browser, verify())
  # The source state is identical in clean and seeded runs; only the observed result differs.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "source")
