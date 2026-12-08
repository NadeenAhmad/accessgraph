"""cp-sem-057 (aria-state-mismatch): course-language listbox keeps English selected after choosing German."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-057"
PROFILE = "course-portal-cp-sem-057"
BUTTON = '[data-testid="course-language-button"]'
ENGLISH = '[data-testid="language-option-en"]'
GERMAN = '[data-testid="language-option-de"]'


def test_cp_sem_057_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.enroll.languageListbox": {"selectionFollowsChoice": False}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/enroll"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_057_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, "false", "true", 0, 0), ("seeded", PROFILE, "true", "false", 1, 2))
    for label, profile, english_selected, german_selected, expected, entries in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="enroll") as run:
        page = run.page
        await page.locator(BUTTON).click()
        await page.locator(ENGLISH).wait_for(state="visible")
        assert await page.locator(ENGLISH).get_attribute("aria-selected") == "true"
        await capture(page, tmp_path / f"{label}-initial", state_name="listbox-open", action_path=["open listbox"], selectors=[ENGLISH])
        await page.locator(GERMAN).click()
        await page.locator(GERMAN).wait_for(state="hidden")
        assert await page.locator(BUTTON).inner_text() == "German"
        await page.locator(BUTTON).click()
        await page.locator(GERMAN).wait_for(state="visible")
        assert await page.locator(GERMAN).get_attribute("class") == "active-option chosen-option"
        assert await page.locator(ENGLISH).get_attribute("class") is None
        assert await page.locator(ENGLISH).get_attribute("aria-selected") == english_selected
        assert await page.locator(GERMAN).get_attribute("aria-selected") == german_selected
        await capture(page, tmp_path / label, state_name="german-chosen",
                      action_path=["open listbox", "choose German", "reopen listbox"], selectors=[ENGLISH, GERMAN])

      build_candidates(tmp_path / label, "aria-state-mismatch")
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected, matched_entries=entries)

    # Negative counterfactual: before any choice English is legitimately selected and the case is not recovered.
    build_candidates(tmp_path / "seeded-initial", "aria-state-mismatch")
    score(tmp_path / "seeded-initial", config_id=PROFILE, label="initial", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "german-chosen", scope_testids=("language-option-en", "language-option-de"))
