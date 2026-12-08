"""cp-sem-033 (language-of-parts-mismatch): revealed English transcript is declared Spanish."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-033"
PROFILE = "course-portal-cp-sem-033"
TRANSCRIPT = '[data-testid="lesson-transcript"]'


def test_cp_sem_033_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.lesson.transcript": {"lang": "es"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis/lesson-1"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_033_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, None, 0), ("seeded", PROFILE, "es", 1))
    for label, profile, lang, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-1") as run:
        page = run.page
        assert await page.locator(TRANSCRIPT).is_hidden()
        await capture(page, tmp_path / f"{label}-closed", state_name="lesson-1", action_path=["open Lesson 1"], selectors=["video"])
        await page.get_by_role("button", name="Show transcript").click()
        await page.locator(TRANSCRIPT).wait_for(state="visible")
        assert await page.get_by_role("button", name="Hide transcript").get_attribute("aria-expanded") == "true"
        assert await page.locator(TRANSCRIPT).get_attribute("lang") == lang
        assert "This chart compares sales across four regions." in await page.locator(TRANSCRIPT).inner_text()
        assert await page.locator("html").get_attribute("lang") == "en"
        await capture(page, tmp_path / label, state_name="transcript-open",
                      action_path=["open Lesson 1", "activate Show transcript"], selectors=[TRANSCRIPT])

      build_candidates(tmp_path / label, "language-of-parts-mismatch")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: before Show transcript the hidden container is not exposed, so nothing is recovered.
    build_candidates(tmp_path / "seeded-closed", "language-of-parts-mismatch")
    score(tmp_path / "seeded-closed", config_id=PROFILE, label="closed", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "transcript-open", scope_testids=("lesson-transcript",))
