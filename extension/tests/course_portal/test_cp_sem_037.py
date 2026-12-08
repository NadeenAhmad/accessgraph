"""cp-sem-037 (button-label-mismatch): Icon-only mute button is named Fullscreen."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-037"
PROFILE = "course-portal-cp-sem-037"
TARGET = '[data-testid="video-mute"]'


def test_cp_sem_037_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.lesson.muteButton": {"accessibleName": "Fullscreen"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": ["/course/data-analysis/lesson-1"]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_037_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (("clean", CLEAN, 'Mute', 0), ("seeded", PROFILE, 'Fullscreen', 1))
    for label, profile, value, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-1") as run:
        page = run.page
        assert run.reached_route == "/course/data-analysis/lesson-1"
        assert await page.locator(TARGET).get_attribute("aria-label") == value
        assert await page.locator('[data-testid="video-fullscreen"]').get_attribute("aria-label") == "Fullscreen"
        await capture(page, tmp_path / label, state_name="lesson-1", action_path=["open /course/data-analysis/lesson-1"], selectors=[TARGET])

      candidates = build_candidates(tmp_path / label, "button-label-mismatch")
      assert candidates
      matched = score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the real Fullscreen button (same name) is not the matched element; the matched button still mutes.
    target = [c for c in candidates if 'video-mute' in c['evidence']['dom_snippets'][0]['html']]
    assert len(target) == 1 and [m['candidate_id'] for m in matched] == [target[0]['candidate_id']]

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "lesson-1", scope_testids=('video-mute',))
