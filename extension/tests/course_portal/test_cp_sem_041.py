"""cp-sem-041 (heading-not-descriptive): Course card heading names a different course."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-041"
PROFILE = "course-portal-cp-sem-041"
TARGET = '[data-testid="course-card-heading-statistics"]'


def test_cp_sem_041_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.catalog.card.statistics.heading": {"text": "Visual Design Foundations"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/catalog"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_041_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'Statistics for Research', 0), ("seeded", PROFILE, 'Visual Design Foundations', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="catalog") as run:
        page = run.page
        assert run.reached_route == "/catalog"
        assert await page.locator(TARGET).inner_text() == value
        assert await page.locator('[data-testid="course-link-statistics"]').inner_text() == "View Statistics for Research"
        assert await page.locator('[data-testid="course-card-heading-visual-design"]').inner_text() == "Visual Design Foundations"
        await capture(page, tmp_path / label, state_name="catalog", action_path=["open /catalog"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "heading-not-descriptive")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the genuine Visual Design Foundations card heading (same text) is not the matched element.
    target = [c for c in candidates if 'course-card-heading-statistics' in c['evidence']['dom_snippets'][0]['html']]
    assert len(target) == 1 and [m['candidate_id'] for m in matched] == [target[0]['candidate_id']]

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "catalog", scope_testids=('course-card-heading-statistics',))
