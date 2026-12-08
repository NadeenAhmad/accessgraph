"""cp-sem-034 (link-text-mismatch): Skip link to main content targets the footer."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-034"
PROFILE = "course-portal-cp-sem-034"
TARGET = '[data-testid="skip-link"]'


def test_cp_sem_034_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.shell.skipLink": {"href": "#site-footer"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/catalog"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_034_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, '#main-content', 0), ("seeded", PROFILE, '#site-footer', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="catalog") as run:
        page = run.page
        assert run.reached_route == "/catalog"
        assert await page.locator(TARGET).get_attribute("href") == value
        assert await page.locator(TARGET).inner_text() == "Skip to main content"
        assert await page.locator("#main-content").count() == 1 and await page.locator("footer#site-footer").count() == 1
        await capture(page, tmp_path / label, state_name="catalog", action_path=["open /catalog"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "link-text-mismatch")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: only the skip link is matched (no other link points to the footer).
    assert matched[0]["href"] == "#site-footer" and matched[0]["text"] == "Skip to main content"

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "catalog", scope_testids=('skip-link',))
