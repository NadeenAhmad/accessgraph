"""cp-sem-071 (widget-label-purpose-mismatch, graph): Choosing German in the course-language list applies Spanish."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, capture_transition, check_single_fault, course_browser, course_spa,
  fill_enrollment, open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-071"
PROFILE = "course-portal-cp-sem-071"
TRIGGER = '[data-testid="language-option-de"]'


def test_cp_sem_071_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.enroll.language.german": {"appliesValue": "es"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/enroll"]}
  assert variant["graph_context_needed"] == "required"
  assert variant["expected_candidate"]['destination_route'] == '/enroll'
  assert variant["expected_candidate"]['destination_elements'] == [{'bucket': 'buttons', 'text': 'Spanish'}]


async def prepare(page):
  """Reach the source state through real UI actions."""
  await page.locator('[data-testid="course-language-button"]').click()
  await page.locator(TRIGGER).wait_for(state="visible")


def test_cp_sem_071_requires_observed_result(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'German', 0), ("seeded", PROFILE, 'Spanish', 1))
    for label, profile, dest, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="enroll") as run:
        page = run.page
        await prepare(page)
        assert await page.locator(TRIGGER).inner_text() == "German"

        async def settled():
          await page.locator(TRIGGER).wait_for(state="hidden")

        await capture_transition(
          page, tmp_path / label, source_name="source", source_selectors=[TRIGGER],
          trigger_testid="language-option-de", action_text="choose German", destination_name="result", wait_for=settled,
        )
        assert await page.locator('[data-testid="course-language-button"]').inner_text() == dest

      build_candidates(tmp_path / label, "widget-label-purpose-mismatch")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the seeded source state without the observed result is not recovered.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="enroll") as run:
      await prepare(run.page)
      await capture(run.page, tmp_path / "source-only", state_name="source", action_path=["prepare source"], selectors=[TRIGGER])
    build_candidates(tmp_path / "source-only", "widget-label-purpose-mismatch")
    score(tmp_path / "source-only", config_id=PROFILE, label="source-only", expected=0)

  run_async(course_browser, verify())
  # The source state is identical in clean and seeded runs; only the observed result differs.
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "source")
