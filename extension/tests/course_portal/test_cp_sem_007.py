"""cp-sem-007 (video-captions-inaccurate): caption track stays on Lesson 1 after switching to Lesson 2."""
from __future__ import annotations

from extension.scripts.course_portal.runner import wait_for_caption_cues

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa, cue_texts,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-007"
PROFILE = "course-portal-cp-sem-007"
ROUTE = "/course/data-analysis/lesson-2"
TRACK = '[data-testid="lesson-caption-track"]'


def test_cp_sem_007_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.lesson.player": {"captionsFollowLesson": False}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": [ROUTE]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_007_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (
      ("clean", CLEAN, "/media/lesson-2.en.vtt", 4, "The median is the middle value when the data are sorted.", 0),
      ("seeded", PROFILE, "/media/lesson-1.en.vtt", 6, "This chart compares sales across four regions.", 1),
    )
    for label, profile, track_src, cue_count, cue_2, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-1") as run:
        page = run.page
        assert await page.locator(TRACK).get_attribute("src") == "/media/lesson-1.en.vtt"
        await page.get_by_role("link", name="Next lesson", exact=True).click()
        await page.wait_for_url(f"**{ROUTE}")
        await page.wait_for_function("() => document.querySelector('video').getAttribute('src') === '/media/lesson-2.mp4'")
        await wait_for_caption_cues(page)
        assert await page.locator("main h1").inner_text() == "Lesson 2: Mean and median"
        assert await page.locator(TRACK).get_attribute("src") == track_src
        assert await page.locator(TRACK).get_attribute("label") == "English"
        cues = await cue_texts(page)
        assert len(cues) == cue_count
        assert cues[1] == cue_2
        await capture(page, tmp_path / label, state_name="lesson-2", action_path=["open Lesson 1", "activate Next lesson"], selectors=["video"])

      candidates = build_candidates(tmp_path / label, "video-captions-inaccurate")
      assert len(candidates) == 1
      evidence = candidates[0]["evidence"]
      assert evidence["primary"]["video"]["source_src"] == "/media/lesson-2.mp4"
      assert evidence["primary"]["caption_track"]["src"] == track_src
      assert evidence["supporting"]["reference_evidence"]["media_src"] == "/media/lesson-2.mp4"
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: loading Lesson 2 directly with the seeded profile shows the correct track.
    async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=PROFILE, target_state="lesson-2") as run:
      assert await run.page.locator(TRACK).get_attribute("src") == "/media/lesson-2.en.vtt"
      await capture(run.page, tmp_path / "direct", state_name="lesson-2", action_path=["open Lesson 2"], selectors=["video"])
    build_candidates(tmp_path / "direct", "video-captions-inaccurate")
    score(tmp_path / "direct", config_id=PROFILE, label="direct", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "lesson-2", scope_testids=("lesson-caption-track",))
