"""cp-sem-056 (aria-state-mismatch): open Sort menu button keeps aria-expanded false."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-056"
PROFILE = "course-portal-cp-sem-056"
BUTTON = '[data-testid="sort-menu-button"]'


def test_cp_sem_056_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.catalog.sortButton": {"ariaExpanded": False}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/catalog"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_056_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, "true", 0), ("seeded", PROFILE, "false", 1))
    for label, profile, expanded, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="catalog") as run:
        page = run.page
        assert await page.locator(BUTTON).get_attribute("aria-expanded") == "false"
        await capture(page, tmp_path / f"{label}-closed", state_name="catalog", action_path=["open Catalogue"], selectors=[BUTTON])
        await page.locator(BUTTON).click()
        await page.locator("#sort-menu").wait_for(state="visible")
        await page.wait_for_function("() => document.activeElement?.getAttribute('role') === 'menuitem'")
        assert await page.locator("#sort-menu [role=menuitem]").all_inner_texts() == ["Newest first", "Highest rated", "A–Z"]
        assert await page.locator(BUTTON).get_attribute("aria-expanded") == expanded
        await capture(page, tmp_path / label, state_name="sort-menu-open",
                      action_path=["open Catalogue", "activate Sort courses"], selectors=[BUTTON, "#sort-menu"])

      build_candidates(tmp_path / label, "aria-state-mismatch")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: with the menu closed, aria-expanded false is correct and not matched.
    build_candidates(tmp_path / "seeded-closed", "aria-state-mismatch")
    score(tmp_path / "seeded-closed", config_id=PROFILE, label="closed", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "sort-menu-open", scope_testids=("sort-menu-button",))
