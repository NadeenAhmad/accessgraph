"""cp-sem-016 (widget-label-purpose-mismatch): course outline tree item for Lesson 2 is named Lesson 4."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-016"
PROFILE = "course-portal-cp-sem-016"
ITEM = '[data-testid="outline-item-2"]'


def test_cp_sem_016_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.lesson.outline.lesson2": {"accessibleName": "Lesson 4: Correlation"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis/lesson-1"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_016_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, None, 0), ("seeded", PROFILE, "Lesson 4: Correlation", 1))
    for label, profile, aria_label, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-1") as run:
        page = run.page
        assert await page.locator(ITEM).inner_text() == "Lesson 2: Mean and median"
        assert await page.locator(ITEM).get_attribute("role") == "treeitem"
        assert await page.locator(ITEM).get_attribute("aria-label") == aria_label
        assert await page.locator('[data-testid="outline-item-4"]').inner_text() == "Lesson 4: Correlation"
        assert await page.locator('[data-testid="outline-item-4"]').get_attribute("aria-label") is None
        await capture(page, tmp_path / label, state_name="lesson-1", action_path=["open Lesson 1"], selectors=[ITEM])

      build_candidates(tmp_path / label, "widget-label-purpose-mismatch")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the real Lesson 4 item (same accessible name) is not the matched element.
    matched = score(tmp_path / "seeded", config_id=PROFILE, label="target", expected=1)
    assert matched[0]["text"] == "Lesson 2: Mean and median"

    # The item still opens Lesson 2 in the seeded app.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="lesson-1") as run:
      await run.page.locator(ITEM).click()
      await run.page.wait_for_url("**/course/data-analysis/lesson-2")
      assert await run.page.locator("main h1").inner_text() == "Lesson 2: Mean and median"

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "lesson-1", scope_testids=("outline-item-2",))
