"""cp-sem-040 (heading-not-descriptive): Leave course dialog heading says Course completed."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-040"
PROFILE = "course-portal-cp-sem-040"
HEADING = '[data-testid="leave-dialog-heading"]'


def test_cp_sem_040_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.dataAnalysis.leaveDialog.heading": {"text": "Course completed"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_040_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, "Leave this course?", 0), ("seeded", PROFILE, "Course completed", 1))
    for label, profile, heading, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="course") as run:
        page = run.page
        await page.locator('[data-testid="leave-course"]').click()
        dialog = page.locator('[data-testid="leave-dialog"]')
        await dialog.wait_for(state="visible")
        assert await page.locator(HEADING).inner_text() == heading
        assert await dialog.get_attribute("aria-labelledby") == "leave-dialog-heading"
        assert await dialog.locator("button").all_inner_texts() == ["Leave", "Cancel"]
        assert (await page.locator("#leave-dialog-description").inner_text()).startswith("You will lose access")
        await capture(page, tmp_path / label, state_name="leave-dialog-open",
                      action_path=["open Data Analysis Basics", "activate Leave course"], selectors=[HEADING])

      candidates = build_candidates(tmp_path / label, "heading-not-descriptive")
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the matched heading is the dialog heading, not another h2 on the course page.
    target = [c for c in candidates if "leave-dialog-heading" in c["evidence"]["dom_snippets"][0]["html"]]
    assert len(target) == 1 and [m["candidate_id"] for m in matched] == [target[0]["candidate_id"]]

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "leave-dialog-open", scope_testids=("leave-dialog-heading",))
