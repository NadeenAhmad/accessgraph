"""cp-sem-005 (video-captions-inaccurate): Lesson 2 caption substitutes mean for median."""
from __future__ import annotations

from .helpers import (  # noqa: F401
  CLEAN, build_candidates, capture, check_single_fault, course_browser, course_spa, cue_texts,
  open_course_portal_run, registry_variant, resolve_profile, run_async, score,
)

CASE = "cp-sem-005"
PROFILE = "course-portal-cp-sem-005"
ROUTE = "/course/data-analysis/lesson-2"
TRACK = '[data-testid="lesson-caption-track"]'


def test_cp_sem_005_registration():
  resolved = resolve_profile(PROFILE)
  assert resolved["seeds"] == [CASE]
  assert resolved["owners"] == [PROFILE]
  assert resolved["effects"] == {"course.lesson2.captionTrack": {"src": "/media/captions/lesson-2.en.r1.vtt"}}
  variant = registry_variant(CASE)
  assert variant["expected_state"] == {"routes": [ROUTE]}
  assert variant["graph_context_needed"] == "not_required"


def test_cp_sem_005_clean_and_seeded_recovery(course_spa, course_browser, tmp_path):
  async def verify():
    _, browser = course_browser
    cases = (
      ("clean", CLEAN, "/media/lesson-2.en.vtt", "The median is the middle value when the data are sorted.", 0),
      ("seeded", PROFILE, "/media/captions/lesson-2.en.r1.vtt", "The mean is the middle value when the data are sorted.", 1),
    )
    for label, profile, track_src, planted_cue, expected in cases:
      async with open_course_portal_run(browser, base_url=course_spa.base_url, profile=profile, target_state="lesson-2") as run:
        page = run.page
        assert run.reached_route == ROUTE
        assert await page.locator("video").get_attribute("src") == "/media/lesson-2.mp4"
        assert await page.locator(TRACK).get_attribute("src") == track_src
        assert await page.locator(TRACK).get_attribute("label") == "English"
        cues = await cue_texts(page)
        assert len(cues) == 4
        assert cues[1] == planted_cue
        assert cues[2] == "Use the median when the data contain extreme outliers."
        await capture(page, tmp_path / label, state_name="lesson-2", action_path=["open Lesson 2"], selectors=["video"])

      candidates = build_candidates(tmp_path / label, "video-captions-inaccurate")
      assert len(candidates) == 1
      track = candidates[0]["evidence"]["primary"]["caption_track"]
      assert track["cues"][1]["text"] == planted_cue
      assert candidates[0]["evidence"]["supporting"]["reference_evidence"]["media_src"] == "/media/lesson-2.mp4"
      score(tmp_path / label, config_id=PROFILE, label=label, expected=expected)

    # Negative counterfactual: the neighbouring Lesson 2 cue variant (cp-sem-006) does not match this run.
    score(tmp_path / "seeded", config_id="course-portal-cp-sem-006", label="neighbour", expected=0)

  run_async(course_browser, verify())
  check_single_fault(tmp_path / "clean", tmp_path / "seeded", "lesson-2", scope_testids=("lesson-caption-track",))
