"""cp-sem-032 (language-of-parts-mismatch): Spanish term and English gloss have swapped language tags."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-032"
PROFILE = "course-portal-cp-sem-032"
TERM = '[data-testid="vocab-term-library"]'
GLOSS = '[data-testid="vocab-gloss-library"]'


def test_cp_sem_032_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {
    "course.spanish.vocab.library.term": {"lang": "en"},
    "course.spanish.vocab.library.gloss": {"lang": "es"},
  }
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/spanish"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_032_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, "es", None, 0, 0), ("seeded", PROFILE, "en", "es", 1, 2))
    for label, profile, term_lang, gloss_lang, expected, entries in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="spanish") as run:
        page = run.page
        assert await page.locator(TERM).inner_text() == "la biblioteca"
        assert await page.locator(TERM).get_attribute("lang") == term_lang
        assert await page.locator(GLOSS).inner_text() == "the library"
        assert await page.locator(GLOSS).get_attribute("lang") == gloss_lang
        assert await page.locator(".vocabulary li").nth(1).inner_text() == "el horario: the timetable"
        await capture(page, tmp_path / label, state_name="spanish", action_path=["open Conversational Spanish"], selectors=[TERM, GLOSS])

      build_candidates(tmp_path / label, "language-of-parts-mismatch")
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected, matched_entries=entries)

    # Negative counterfactual: the other vocabulary terms (correct lang es) are not matched; only the swapped pair is.
    assert sorted((item["text"], item["local_lang"]) for item in matched) == [("la biblioteca", "en"), ("the library", "es")]

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "spanish", scope_testids=("vocab-term-library", "vocab-gloss-library"))
