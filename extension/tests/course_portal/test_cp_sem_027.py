"""cp-sem-027 (landmark-purpose-mismatch): Course search landmark is named Newsletter sign-up."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-027"
PROFILE = "course-portal-cp-sem-027"
TARGET = '[data-testid="course-search"]'


def test_cp_sem_027_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.catalog.search": {"accessibleName": "Newsletter sign-up"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/catalog"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_027_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'Course search', 0), ("seeded", PROFILE, 'Newsletter sign-up', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="catalog") as run:
        page = run.page
        assert run.reached_route == "/catalog"
        assert await page.locator(TARGET).get_attribute("aria-label") == value
        assert await page.locator(TARGET).get_attribute("role") == "search"
        assert await page.locator(TARGET).inner_text() == "Search courses\nSearch"
        await capture(page, tmp_path / label, state_name="catalog", action_path=["open /catalog"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "landmark-purpose-mismatch")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the matched landmark is the search form; other landmarks on the page are not matched.
    assert matched[0]["role"] == "search" and matched[0]["tag"] == "form"

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "catalog", scope_testids=('course-search',))
