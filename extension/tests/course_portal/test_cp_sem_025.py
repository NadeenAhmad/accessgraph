"""cp-sem-025 (page-title-not-descriptive): Grades title names Autumn term while Spring term is shown."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-025"
PROFILE = "course-portal-cp-sem-025"
SPRING_TAB = '[data-testid="term-tab-spring"]'


def test_cp_sem_025_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.grades.term.spring": {"title": "Grades - Autumn term | Halden Academy"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/grades"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_025_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (
      ("clean", CLEAN, "Grades - Spring term | Halden Academy", 0),
      ("seeded", PROFILE, "Grades - Autumn term | Halden Academy", 1),
    )
    for label, profile, title, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="grades") as run:
        page = run.page
        assert await page.title() == "Grades - Autumn term | Halden Academy"
        await page.locator(SPRING_TAB).click()
        await page.locator("#gradebook-panel h2", has_text="Spring term grades").wait_for()
        assert await page.locator(SPRING_TAB).get_attribute("aria-selected") == "true"
        assert await page.locator("caption").first.inner_text() == "Statistics for Research, Spring term 2027"
        assert await page.title() == title
        await capture(page, tmp_path / label, state_name="grades-spring", action_path=["open Grades", "select Spring term"], selectors=[SPRING_TAB])

      candidates = build_candidates(tmp_path / label, "page-title-not-descriptive")
      assert [c["evidence"]["primary"]["page"]["title"] for c in candidates] == [title]
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: with Autumn term selected the same title is correct and not matched.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="grades") as run:
      await capture(run.page, tmp_path / "autumn", state_name="grades", action_path=["open Grades"], selectors=["main h1"])
    build_candidates(tmp_path / "autumn", "page-title-not-descriptive")
    score(tmp_path / "autumn", config_id=PROFILE, label="autumn", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "grades-spring", allow=("title",))
