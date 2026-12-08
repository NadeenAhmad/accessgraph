"""cp-sem-023 (page-title-not-descriptive): Statistics course page has the Data Analysis course title."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-023"
PROFILE = "course-portal-cp-sem-023"
ROUTE = "/course/statistics"


def test_cp_sem_023_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.page.statistics": {"title": "Data Analysis Basics | Halden Academy"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": [ROUTE]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_023_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (
      ("clean", CLEAN, "Statistics for Research | Halden Academy", 0),
      ("seeded", PROFILE, "Data Analysis Basics | Halden Academy", 1),
    )
    for label, profile, title, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="statistics") as run:
        page = run.page
        assert run.reached_route == ROUTE
        assert await page.title() == title
        assert await page.locator("main h1").inner_text() == "Statistics for Research"
        await capture(page, tmp_path / label, state_name="statistics", action_path=["open Statistics for Research"], selectors=["main h1"])

      candidates = build_candidates(tmp_path / label, "page-title-not-descriptive")
      assert [c["evidence"]["primary"]["page"]["title"] for c in candidates] == [title]
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the same title on the real Data Analysis Basics page is correct and not matched.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="course") as run:
      assert await run.page.title() == "Data Analysis Basics | Halden Academy"
      await capture(run.page, tmp_path / "other-course", state_name="course", action_path=["open Data Analysis Basics"], selectors=["main h1"])
    build_candidates(tmp_path / "other-course", "page-title-not-descriptive")
    score(tmp_path / "other-course", config_id=PROFILE, label="other-course", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "statistics", allow=("title",))
