"""cp-sem-015 (widget-label-purpose-mismatch): Spanish option in the course-language listbox is named Portuguese."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-015"
PROFILE = "course-portal-cp-sem-015"
OPTION = '[data-testid="language-option-es"]'


def test_cp_sem_015_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.enroll.language.spanish": {"accessibleName": "Portuguese"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/enroll"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_015_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, None, 0), ("seeded", PROFILE, "Portuguese", 1))
    for label, profile, aria_label, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="enroll") as run:
        page = run.page
        assert await page.locator(OPTION).is_hidden()
        await page.locator('[data-testid="course-language-button"]').click()
        await page.locator(OPTION).wait_for(state="visible")
        assert await page.locator(OPTION).inner_text() == "Spanish"
        assert await page.locator(OPTION).get_attribute("aria-label") == aria_label
        assert await page.locator('[data-testid="language-option-en"]').get_attribute("aria-label") is None
        assert await page.locator('[data-testid="language-option-de"]').get_attribute("aria-label") is None
        await capture(page, tmp_path / label, state_name="language-listbox-open",
                      action_path=["open Enroll", "open Preferred course language"], selectors=[OPTION])

      candidates = build_candidates(tmp_path / label, "widget-label-purpose-mismatch")
      options = [c for c in candidates if c["evidence"]["primary"]["widget"]["role"] == "option"]
      assert sorted(c["evidence"]["primary"]["widget"]["text"] for c in options) == ["English", "German", "Spanish"]
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: with the listbox closed the option is not exposed, so nothing is recovered.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="enroll") as run:
      await capture(run.page, tmp_path / "closed", state_name="enroll", action_path=["open Enroll"], selectors=["form"])
    build_candidates(tmp_path / "closed", "widget-label-purpose-mismatch")
    score(tmp_path / "closed", config_id=PROFILE, label="closed", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "language-listbox-open", scope_testids=("language-option-es",))
