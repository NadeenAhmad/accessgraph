"""cp-sem-060 (language-of-parts-mismatch): English saying on the Spanish introduction page is declared Spanish."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-060"
PROFILE = "course-portal-cp-sem-060"
TARGET = '[data-testid="english-saying"]'


def test_cp_sem_060_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.spanish.intro.englishSaying": {"lang": "es"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/spanish/intro"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_060_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'en', 0), ("seeded", PROFILE, 'es', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="spanish-intro") as run:
        page = run.page
        assert run.reached_route == "/course/spanish/intro"
        assert await page.locator(TARGET).get_attribute("lang") == value
        assert await page.locator(TARGET).inner_text() == "Practice makes perfect"
        assert await page.locator("html").get_attribute("lang") == "es"
        await capture(page, tmp_path / label, state_name="spanish-intro", action_path=["open /course/spanish/intro"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "language-of-parts-mismatch")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the site header and footer (lang en, English) on the same page are not matched.
    assert [(m['tag'], m['local_lang']) for m in matched] == [('q', 'es')]

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "spanish-intro", scope_testids=('english-saying',))
