"""cp-sem-024 (page-title-not-descriptive): title keeps Lesson 1 after moving to Lesson 2."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-024"
PROFILE = "course-portal-cp-sem-024"
ROUTE = "/course/data-analysis/lesson-2"


def test_cp_sem_024_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.page.lesson2": {"declaresTitle": False}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": [ROUTE]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_024_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (
      ("clean", CLEAN, "Lesson 2: Mean and median | Halden Academy", 0),
      ("seeded", PROFILE, "Lesson 1: Reading bar charts | Halden Academy", 1),
    )
    for label, profile, title, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-1") as run:
        page = run.page
        assert await page.title() == "Lesson 1: Reading bar charts | Halden Academy"
        await page.get_by_role("link", name="Next lesson", exact=True).click()
        await page.wait_for_url(f"**{ROUTE}")
        await page.locator("main h1", has_text="Lesson 2: Mean and median").wait_for()
        assert await page.title() == title
        await capture(page, tmp_path / label, state_name="lesson-2", action_path=["open Lesson 1", "activate Next lesson"], selectors=["main h1"])

      candidates = build_candidates(tmp_path / label, "page-title-not-descriptive")
      assert [c["evidence"]["primary"]["page"]["title"] for c in candidates] == [title]
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: loading Lesson 2 directly leaves the neutral document title, which is not matched.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="lesson-2") as run:
      assert await run.page.title() == "Halden Academy"
      await capture(run.page, tmp_path / "direct", state_name="lesson-2", action_path=["open Lesson 2"], selectors=["main h1"])
    build_candidates(tmp_path / "direct", "page-title-not-descriptive")
    score(tmp_path / "direct", config_id=PROFILE, label="direct", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "lesson-2", allow=("title",))
