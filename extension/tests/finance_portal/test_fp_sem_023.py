"""fp-sem-023: Arabic support notice is declared Persian (language-of-parts-mismatch)."""
from __future__ import annotations

from extension.tests.finance_portal.helpers import (
  CLEAN,
  acquire,
  assert_dom_differs_only_by,
  assert_registered,
  check_single_fault,
  profile_for,
  registry_variant,
  run_async,
  score,
  score_counterfactual,
)

CASE = "fp-sem-023"
ARABIC = "يمكنكم التحدث مع فريق خدمة العملاء باللغة العربية من الاثنين إلى الجمعة، من الساعة التاسعة صباحاً حتى الساعة الخامسة مساءً."


async def inspect(page):
  notice = page.get_by_test_id("arabic-support-notice")
  return {"lang": await notice.get_attribute("lang"), "dir": await notice.get_attribute("dir"), "text": await notice.inner_text()}


def test_fp_sem_023_is_registered_as_initial_help_case():
  assert_registered(CASE, "finance.help.arabicNotice", "lang")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S008"], "routes": ["/help"]}
  assert variant["expected_evidence"]["attributes"]["text"] == ARABIC


def test_fp_sem_023_only_seeded_language_declaration_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="help",
      focused_state_name="help", action_path=["open Help"], inspect=inspect,
    ))

  assert seen["clean"] == {"lang": "ar", "dir": "rtl", "text": ARABIC}
  assert seen["seeded"] == {"lang": "fa", "dir": "rtl", "text": ARABIC}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the same declaration expected on the neighbouring French paragraph does not match.
  def retarget(variant):
    variant["expected_evidence"].update(selector_hint='[data-testid="notice-fr"]')
    variant["expected_evidence"]["attributes"]["text"] = (
      "À partir du 1er avril 2026, nos agences sont ouvertes de 9 h à 17 h en semaine et sont fermées le samedi."
    )

  assert score_counterfactual(runs["seeded"], CASE, "neighbour", tmp_path, retarget) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S008", scope=("arabic-support-notice",))
  assert_dom_differs_only_by(runs["clean"], runs["seeded"], 'lang="ar" dir="rtl"', 'lang="fa" dir="rtl"')
