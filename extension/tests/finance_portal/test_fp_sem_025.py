"""fp-sem-025: bilingual notice paragraphs have swapped language tags (language-of-parts-mismatch)."""
from __future__ import annotations

from extension.tests.finance_portal.helpers import (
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

CASE = "fp-sem-025"
ENGLISH = "From 1 April 2026, our branches are open from 9:00 to 17:00 on weekdays and are closed on Saturdays."
FRENCH = "À partir du 1er avril 2026, nos agences sont ouvertes de 9 h à 17 h en semaine et sont fermées le samedi."


async def inspect(page):
  english, french = page.get_by_test_id("notice-en"), page.get_by_test_id("notice-fr")
  return [
    [await english.get_attribute("lang"), " ".join((await english.inner_text()).split())],
    [await french.get_attribute("lang"), " ".join((await french.inner_text()).split())],
  ]


def test_fp_sem_025_is_registered_as_paired_initial_help_case():
  assert_registered(CASE, "finance.help.frenchNotice", "lang")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S008"], "routes": ["/help"]}
  assert [item["attributes"]["local_lang"] for item in variant["expected_evidence"]["all_of"]] == ["fr", "en"]


def test_fp_sem_025_only_seeded_swapped_tags_are_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="help",
      focused_state_name="help", action_path=["open Help"], inspect=inspect,
    ))

  assert seen["clean"] == [["en", ENGLISH], ["fr", FRENCH]]
  assert seen["seeded"] == [["fr", ENGLISH], ["en", FRENCH]]

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  # One seed, two intentionally paired paragraph entries.
  assert score(runs["seeded"], CASE, "seeded") == (1, 2)
  # Counterfactual: requiring only the English paragraph swap plus a still-correct French tag does not match.
  def one_half(variant):
    variant["expected_evidence"]["all_of"][1]["attributes"].update(local_lang="fr", effective_lang="fr")

  assert score_counterfactual(runs["seeded"], CASE, "half", tmp_path, one_half) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S008", scope=("notice-en", "notice-fr"))
