"""cp-sem-019 (image-alt-not-descriptive): Instructor portrait alt names another instructor."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-019"
PROFILE = "course-portal-cp-sem-019"
TARGET = '[data-testid="instructor-portrait"]'


def test_cp_sem_019_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.dataAnalysis.portrait": {"alt": "Portrait of Daniel Weber"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_019_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'Portrait of Maya Ortiz', 0), ("seeded", PROFILE, 'Portrait of Daniel Weber', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="course") as run:
        page = run.page
        assert run.reached_route == "/course/data-analysis"
        assert await page.locator(TARGET).get_attribute("alt") == value
        assert await page.locator("figure figcaption").inner_text() == "Maya Ortiz, Lead instructor"
        await capture(page, tmp_path / label, state_name="course", action_path=["open /course/data-analysis"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "image-alt-not-descriptive")
      assert len(candidates) == 1
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the matched element is the captioned portrait, and the alt Portrait of Maya Ortiz never matches.
    assert matched[0]["alt"] == "Portrait of Daniel Weber" and "instructor-maya-ortiz.svg" in matched[0]["src"]

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "course", scope_testids=('instructor-portrait',))
