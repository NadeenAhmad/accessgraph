"""cp-sem-044 (lang-mismatch): document stays Spanish after leaving the Spanish introduction."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-044"
PROFILE = "course-portal-cp-sem-044"


def test_cp_sem_044_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.page.help": {"declaresLanguage": False}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/help"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_044_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, "en", 0), ("seeded", PROFILE, "es", 1))
    for label, profile, lang, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="spanish-intro") as run:
        page = run.page
        assert await page.locator("html").get_attribute("lang") == "es"
        await page.get_by_role("navigation", name="Main").get_by_role("link", name="Help").click()
        await page.wait_for_url("**/help")
        await page.locator("main h1", has_text="Help").wait_for()
        assert await page.title() == "Help | Halden Academy"
        assert await page.locator("html").get_attribute("lang") == lang
        assert await page.locator("header").get_attribute("lang") is None
        await capture(page, tmp_path / label, state_name="help", action_path=["open Spanish introduction", "activate Help"],
                      selectors=["main h1"])

      candidates = build_candidates(tmp_path / label, "lang-mismatch")
      assert [c["evidence"]["primary"]["page"]["html_lang"] for c in candidates] == [lang]
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: opening Help directly with the seeded profile keeps the correct English declaration.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="help") as run:
      assert await run.page.locator("html").get_attribute("lang") == "en"
      await capture(run.page, tmp_path / "direct", state_name="help", action_path=["open Help"], selectors=["main h1"])
    build_candidates(tmp_path / "direct", "lang-mismatch")
    score(tmp_path / "direct", config_id=PROFILE, label="direct", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "help", allow=("lang",))
