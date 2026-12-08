"""cp-sem-045 (lang-mismatch): English course page declared Spanish because of its Spanish course title."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-045"
PROFILE = "course-portal-cp-sem-045"


def test_cp_sem_045_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.page.spanish": {"lang": "es"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/spanish"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_045_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, "en", 0), ("seeded", PROFILE, "es", 1))
    for label, profile, lang, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="spanish") as run:
        page = run.page
        document = page.locator('html[data-testid="course-document"]')
        assert await document.count() == 1
        assert await document.get_attribute("lang") == lang
        assert await page.locator('[data-testid="route-course-spanish"]').count() == 1
        assert await page.locator('[data-testid="route-course-spanish"]').get_attribute("lang") is None
        assert await page.locator("main h1").get_attribute("lang") == "es"
        assert (await page.locator("main .lead").inner_text()).startswith("A conversational Spanish course for complete beginners.")
        await capture(page, tmp_path / label, state_name="spanish", action_path=["open Conversational Spanish"], selectors=["main h1"])

      candidates = build_candidates(tmp_path / label, "lang-mismatch")
      assert [c["evidence"]["primary"]["page"]["html_lang"] for c in candidates] == [lang]
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the genuinely Spanish introduction page (lang es) is not matched by this variant.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="spanish-intro") as run:
      await capture(run.page, tmp_path / "intro", state_name="spanish-intro", action_path=["open introduction"], selectors=["main h1"])
    build_candidates(tmp_path / "intro", "lang-mismatch")
    score(tmp_path / "intro", config_id=PROFILE, label="intro", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "spanish", allow=("lang",))
