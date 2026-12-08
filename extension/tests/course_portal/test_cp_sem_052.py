"""cp-sem-052 (aria-state-mismatch): Partially selected Select all checkbox reports checked."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-052"
PROFILE = "course-portal-cp-sem-052"
TARGET = '[data-testid="download-select-all"]'


def test_cp_sem_052_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.dataAnalysis.downloads.selectAll": {"ariaChecked": "true"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_052_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'mixed', 0), ("seeded", PROFILE, 'true', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="course") as run:
        page = run.page
        assert run.reached_route == "/course/data-analysis"
        assert await page.locator(TARGET).get_attribute("aria-checked") == value
        assert await page.locator(TARGET).get_attribute("class") == "tri-checkbox tri-mixed"
        assert await page.locator(".download-list input:checked").count() == 2
        assert await page.locator(".downloads-summary").inner_text() == "2 of 4 lessons selected for download."
        await capture(page, tmp_path / label, state_name="course", action_path=["open /course/data-analysis"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "aria-state-mismatch")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the native lesson checkboxes (checked or not) are not matched.
    assert matched[0]["text"] == "Select all lessons" and matched[0]["role"] == "checkbox"

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "course", scope_testids=('download-select-all',))
