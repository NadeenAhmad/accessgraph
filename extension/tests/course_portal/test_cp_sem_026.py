"""cp-sem-026 (page-title-not-descriptive): Help page is titled Page not found."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-026"
PROFILE = "course-portal-cp-sem-026"


def test_cp_sem_026_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.page.help": {"title": "Page not found | Halden Academy"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/help"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_026_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, "Help | Halden Academy", 0), ("seeded", PROFILE, "Page not found | Halden Academy", 1))
    for label, profile, title, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="help") as run:
        page = run.page
        assert run.reached_route == "/help"
        assert await page.title() == title
        assert await page.locator("main h1").inner_text() == "Help"
        assert await page.locator('[data-testid="faq-deadline-answer"]').is_visible()
        await capture(page, tmp_path / label, state_name="help", action_path=["open Help"], selectors=["main h1"])

      candidates = build_candidates(tmp_path / label, "page-title-not-descriptive")
      assert [c["evidence"]["primary"]["page"]["title"] for c in candidates] == [title]
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: other routes keep their correct titles under the seeded profile and are not matched.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="enroll") as run:
      assert await run.page.title() == "Enroll | Halden Academy"
      await capture(run.page, tmp_path / "enroll", state_name="enroll", action_path=["open Enroll"], selectors=["main h1"])
    build_candidates(tmp_path / "enroll", "page-title-not-descriptive")
    score(tmp_path / "enroll", config_id=PROFILE, label="enroll", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "help", allow=("title",))
