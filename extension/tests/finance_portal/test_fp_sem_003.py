"""fp-sem-003: tutorial caption reverses the order of two steps (video-captions-inaccurate)."""
from __future__ import annotations

from extension.tests.finance_portal.helpers import (
  CLEAN,
  acquire,
  assert_registered,
  build_candidates,
  check_single_fault,
  profile_for,
  registry_variant,
  run_async,
  score,
)

CASE = "fp-sem-003"
CLEAN_CUE = "First choose the account you want to pay from, then enter the amount."
SEEDED_CUE = "First enter the amount, then choose the account you want to pay from."
CUES_JS = "() => Array.from(document.querySelector('video').textTracks[0].cues, (cue) => cue.text)"


def test_fp_sem_003_is_registered_as_initial_help_case():
  assert_registered(CASE, "finance.help.tutorialCaptions", "trackSrc")
  variant = registry_variant(CASE)
  assert variant["candidate_type"] == "video-captions-inaccurate"
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S008"], "routes": ["/help"]}


def test_fp_sem_003_only_seeded_caption_cue_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  cues = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    cues[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="help",
      focused_state_name="help", action_path=["open Help"],
      inspect=lambda page: page.evaluate(CUES_JS),
    ))

  assert cues["clean"][1] == CLEAN_CUE
  assert cues["seeded"][1] == SEEDED_CUE
  assert [cues["clean"][k] for k in (0, 2, 3)] == [cues["seeded"][k] for k in (0, 2, 3)]

  for label, expected in (("clean", CLEAN_CUE), ("seeded", SEEDED_CUE)):
    candidates = build_candidates(runs[label], "video-captions-inaccurate")
    assert len(candidates) == 1
    track = candidates[0]["evidence"]["primary"]["caption_track"]
    assert track["cues"][1]["text"] == expected
    assert (track["cues"][1]["start_time"], track["cues"][1]["end_time"]) == (2.772, 6.476)
    reference = candidates[0]["evidence"]["supporting"]["reference_evidence"]
    assert CLEAN_CUE in reference["reference_transcript"]

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the neighbouring cue's variant (fp-sem-001) does not match this fault.
  assert score(runs["seeded"], "fp-sem-001", "neighbour") == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S008", scope=("transfer-tutorial-video",))
