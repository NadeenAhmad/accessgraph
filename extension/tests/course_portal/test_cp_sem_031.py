"""cp-sem-031 (language-of-parts-mismatch): Spanish example sentence is declared Portuguese."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-031"
PROFILE = "course-portal-cp-sem-031"
TARGET = '[data-testid="example-sentence"]'


def test_cp_sem_031_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.spanish.exampleSentence": {"lang": "pt"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/spanish"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_031_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'es', 0), ("seeded", PROFILE, 'pt', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="spanish") as run:
        page = run.page
        assert run.reached_route == "/course/spanish"
        assert await page.locator(TARGET).get_attribute("lang") == value
        assert await page.locator(TARGET).inner_text() == "¿Dónde está la biblioteca?"
        assert await page.locator("html").get_attribute("lang") == "en"
        await capture(page, tmp_path / label, state_name="spanish", action_path=["open /course/spanish"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "language-of-parts-mismatch")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the Spanish vocabulary terms (lang es) on the same page are not matched.
    assert matched[0]["local_lang"] == "pt" and matched[0]["tag"] == "q"

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "spanish", scope_testids=('example-sentence',))
