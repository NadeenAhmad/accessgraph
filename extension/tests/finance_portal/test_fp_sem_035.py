"""fp-sem-035: saving English as display language switches the page to German (lang-mismatch)."""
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
)

CASE = "fp-sem-035"


def save_display_language(language: str):
  async def interact(page):
    await page.get_by_test_id(f"display-language-{language}").check()
    await page.get_by_test_id("save-display-language").click()
    await page.locator('[data-testid="display-language-status"]:not(:empty)').wait_for()

  return interact


async def inspect(page):
  return {
    "lang": await page.locator("html").get_attribute("lang"),
    "title": await page.title(),
    "h1": await page.locator("main h1").inner_text(),
    "status": await page.get_by_test_id("display-language-status").inner_text(),
  }


def test_fp_sem_035_is_registered_as_post_save_case():
  assert_registered(CASE, "finance.profile.displayLanguage", "appliedLang")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S007"], "routes": ["/profile"]}


def test_fp_sem_035_only_seeded_document_language_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded", "clean-german")}
  seen = {}
  for label, profile, language in (("clean", CLEAN, "en"), ("seeded", profile_for(CASE), "en"), ("clean-german", CLEAN, "de")):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="profile",
      focused_state_name="profile-display-language-saved", action_path=["open Profile", f"save display language {language}"],
      interact=save_display_language(language), inspect=inspect,
    ))

  english = {"title": "Profile and settings | Fennick Bank", "h1": "Profile and settings", "status": "Display language saved: English."}
  assert seen["clean"] == {"lang": "en", **english}
  assert seen["seeded"] == {"lang": "de", **english}
  # Saving Deutsch legitimately switches both content and language.
  assert seen["clean-german"] == {
    "lang": "de", "title": "Profil und Einstellungen | Fennick Bank", "h1": "Profil und Einstellungen",
    "status": "Anzeigesprache gespeichert: Deutsch.",
  }

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the legitimately German page does not match.
  assert score(runs["clean-german"], CASE, "clean-german") == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S007", allow=("lang",))
