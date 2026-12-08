"""cp-sem-020 (image-alt-not-descriptive): Course banner alt names a different course than the text in the image."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-020"
PROFILE = "course-portal-cp-sem-020"
TARGET = '[data-testid="statistics-banner"]'


def test_cp_sem_020_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.statistics.banner": {"alt": "Data Analysis Basics course banner"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/statistics"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_020_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'Statistics for Research course banner', 0), ("seeded", PROFILE, 'Data Analysis Basics course banner', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="statistics") as run:
        page = run.page
        assert run.reached_route == "/course/statistics"
        assert await page.locator(TARGET).get_attribute("alt") == value
        assert await page.locator("main h1").inner_text() == "Statistics for Research"
        await capture(page, tmp_path / label, state_name="statistics", action_path=["open /course/statistics"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "image-alt-not-descriptive")
      assert len(candidates) == 1
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the Statistics banner is the matched element (the clean alt is covered by the clean run).
    assert "statistics-banner.svg" in matched[0]["src"]

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "statistics", scope_testids=('statistics-banner',))
