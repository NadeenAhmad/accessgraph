"""fp-sem-014: branch map alt gives the wrong address (image-alt-not-descriptive)."""
from __future__ import annotations

from extension.tests.finance_portal.helpers import (
  APP_DIR,
  CLEAN,
  acquire,
  assert_registered,
  check_single_fault,
  profile_for,
  registry_variant,
  run_async,
  score,
  score_counterfactual,
)

CASE = "fp-sem-014"
CLEAN_ALT = "Map showing the branch at Königstraße 10"
SEEDED_ALT = "Map showing the branch at Marktplatz 3"


async def inspect(page):
  return {
    "alt": await page.get_by_test_id("branch-map-image").get_attribute("alt"),
    "address": await page.get_by_test_id("branch-address").inner_text(),
  }


def test_fp_sem_014_is_registered_and_map_marker_shows_koenigstrasse():
  assert_registered(CASE, "finance.help.branchMap", "alt")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S008"], "routes": ["/help"]}
  map_svg = (APP_DIR / "public" / "images" / "branch-map.svg").read_text(encoding="utf-8")
  assert "Königstraße 10" in map_svg and "Marktplatz" not in map_svg


def test_fp_sem_014_only_seeded_map_alt_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="help",
      focused_state_name="help", action_path=["open Help"], inspect=inspect,
    ))

  assert seen["clean"] == {"alt": CLEAN_ALT, "address": "Fennick Bank Stuttgart\nKönigstraße 10\n70173 Stuttgart"}
  assert seen["seeded"] == {"alt": SEEDED_ALT, "address": "Fennick Bank Stuttgart\nKönigstraße 10\n70173 Stuttgart"}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the correct (clean) alt as expectation does not match the seeded image.
  def clean_alt(variant):
    variant["expected_evidence"]["attributes"]["alt"] = CLEAN_ALT
    variant["expected_evidence"]["candidate_evidence"]["primary"]["image"].update(alt=CLEAN_ALT, accessible_name=CLEAN_ALT)

  assert score_counterfactual(runs["seeded"], CASE, "clean-alt", tmp_path, clean_alt) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S008", scope=("branch-map-image",))
