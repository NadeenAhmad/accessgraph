"""cp-sem-039 (button-label-mismatch, graph): Cancel in the Leave course dialog actually leaves the course."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, capture_transition, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-039"
PROFILE = "course-portal-cp-sem-039"
CANCEL = '[data-testid="leave-dialog-cancel"]'


def test_cp_sem_039_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.dataAnalysis.leaveDialog.cancel": {"activationAction": "leave"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis"]}
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_candidate"]["destination_route"] == "/my-courses"


async def open_dialog(page):
  await page.locator('[data-testid="leave-course"]').click()
  await page.locator('[data-testid="leave-dialog"]').wait_for(state="visible")
  assert await page.locator('[data-testid="leave-dialog-heading"]').inner_text() == "Leave this course?"
  assert await page.locator(CANCEL).inner_text() == "Cancel"


def test_cp_sem_039_requires_observed_cancel_result(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, "/course/data-analysis", 0), ("seeded", PROFILE, "/my-courses", 1))
    for label, profile, destination, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="course") as run:
        page = run.page
        await open_dialog(page)

        async def settled():
          await page.locator('[data-testid="leave-dialog"]').wait_for(state="detached")

        await capture_transition(
          page, tmp_path / label, source_name="leave-dialog-open", source_selectors=[CANCEL],
          trigger_testid="leave-dialog-cancel", action_text="activate Cancel", destination_name="after-cancel",
          wait_for=settled,
        )
        assert run.page.url.endswith(destination)
        if label == "seeded":
          assert await page.locator("main h1").inner_text() == "My courses"
          assert await page.locator('[data-testid="enrolled-course-data-analysis"]').count() == 0
          assert await page.locator('[data-testid="status-region"]').inner_text() == "You left Data Analysis Basics."
        else:
          assert await page.locator('[data-testid="leave-course"]').is_visible()

      build_candidates(tmp_path / label, "button-label-mismatch")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the dialog state alone (no observed result) is not recovered.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="course") as run:
      await open_dialog(run.page)
      await capture(run.page, tmp_path / "source-only", state_name="leave-dialog-open", action_path=["activate Leave course"], selectors=[CANCEL])
    build_candidates(tmp_path / "source-only", "button-label-mismatch")
    score(tmp_path / "source-only", config_id=PROFILE, label="source-only", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "leave-dialog-open")
