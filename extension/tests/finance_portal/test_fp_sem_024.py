"""fp-sem-024: the Deutsch picker option is declared French."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from extension.tests.finance_portal.helpers import (
  CLEAN,
  acquire,
  assert_dom_differs_only_by,
  assert_registered,
  build_candidates,
  check_single_fault,
  profile_for,
  registry_variant,
  run_async,
  score,
  score_counterfactual,
  tracker_row,
)
from extension.tools.artifact_isolation import contract_from_dict, validate_case
from extension.tools.validate_artifact_contracts import (
  load_expected_case_ids,
  validate_manifest,
)

CASE = "fp-sem-024"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/finance-review-pending/fp-sem-024.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/finance-fp-sem-024-review-pending.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/finance-fp-sem-024-manifest.json"
)


async def inspect(page):
  german = page.get_by_test_id("letters-language-de-label")
  picker = page.get_by_test_id("letters-language")
  inputs = picker.locator('input[name="letters-language"]')
  checked = picker.locator('input[name="letters-language"]:checked')
  initial_checked = await checked.get_attribute("value")
  await picker.locator('input[value="de"]').check()
  german_checked = await checked.get_attribute("value")
  await picker.locator('input[value="en"]').check()
  restored_checked = await checked.get_attribute("value")
  return {
    "lang": await german.get_attribute("lang"),
    "text": await german.inner_text(),
    "legend": await picker.locator("legend").inner_text(),
    "option_count": await inputs.count(),
    "option_values": await inputs.evaluate_all("nodes => nodes.map(node => node.value)"),
    "checked_sequence": [initial_checked, german_checked, restored_checked],
    "route": await page.evaluate("location.pathname"),
    "heading": await page.get_by_role(
      "heading", name="Profile and settings", exact=True
    ).inner_text(),
  }


async def remove_local_language(page):
  await page.get_by_test_id("letters-language-de-label").evaluate(
    "element => element.removeAttribute('lang')"
  )


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def _language_samples(run_dir: Path) -> list[dict]:
  path = run_dir / "states/state_0000/accessibility_context.json"
  return json.loads(path.read_text(encoding="utf-8"))["language_samples"]


def _candidate_for_testid(candidates: list[dict], testid: str) -> dict:
  marker = f'data-testid="{testid}"'
  matches = [
    candidate
    for candidate in candidates
    if any(
      marker in snippet.get("html", "")
      for snippet in candidate["evidence"]["dom_snippets"]
    )
  ]
  assert len(matches) == 1
  return matches[0]


def test_fp_sem_024_is_registered_as_profile_language_autonym_case():
  assert_registered(CASE, "finance.profile.languageDeutsch", "lang")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["FP-S007"],
    "routes": ["/profile"],
  }
  evidence = variant["expected_evidence"]
  assert evidence["attributes"] == {
    "tag": "span",
    "text": "Deutsch",
    "root_lang": "en",
    "local_lang": "fr",
    "effective_lang": "fr",
  }
  context = evidence["candidate_evidence"]["supporting"]
  assert context["context"] == {
    "parent_text": "Deutsch",
    "section_heading": "Language",
  }
  row = tracker_row(CASE)
  assert row["status"] == "implemented"
  assert row["violation_type"] == "language-of-parts-mismatch"
  contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
  assert contract["draft_review"]["status"] == "review-pending"


def test_fp_sem_024_only_seeded_local_language_is_recovered(
  finance_spa, finance_browser, tmp_path,
):
  artifact_root = tmp_path / CASE
  profiles = (
    ("clean", CLEAN, "profile", None),
    ("seeded", profile_for(CASE), "profile", None),
    ("clean-after-seeded", CLEAN, "profile", None),
    ("sibling-profile", profile_for("fp-sem-025"), "profile", None),
    ("missing-local-lang", profile_for(CASE), "profile", remove_local_language),
    ("representative-help", CLEAN, "help", None),
  )
  runs = {label: artifact_root / label for label, _, _, _ in profiles}
  seen = {}
  for label, profile, state, interact in profiles:
    seen[label] = run_async(finance_browser, acquire(
      finance_browser,
      finance_spa.base_url,
      runs[label],
      profile=profile,
      state=state,
      focused_state_name=state,
      action_path=[f"open {state.title()}"],
      interact=interact,
      inspect=(inspect if state == "profile" else None),
    ))

  clean = {
    "lang": "de",
    "text": "Deutsch",
    "legend": "Language for statements and letters",
    "option_count": 5,
    "option_values": ["en", "de", "fr", "es", "tr"],
    "checked_sequence": ["en", "de", "en"],
    "route": "/profile",
    "heading": "Profile and settings",
  }
  assert seen["clean"] == clean
  assert seen["seeded"] == {**clean, "lang": "fr"}
  assert seen["clean-after-seeded"] == clean
  assert seen["sibling-profile"] == clean
  assert seen["missing-local-lang"] == {**clean, "lang": None}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  assert score(runs["clean-after-seeded"], CASE, "clean-after-seeded") == (0, 0)
  assert score(runs["sibling-profile"], CASE, "sibling-profile") == (0, 0)
  assert score(runs["missing-local-lang"], CASE, "missing-local-lang") == (0, 0)

  candidates = build_candidates(runs["seeded"], "language-of-parts-mismatch")
  target = _candidate_for_testid(candidates, "letters-language-de-label")
  french_candidate = _candidate_for_testid(
    candidates, "letters-language-fr-label"
  )
  assert len(candidates) == 7
  french = french_candidate["evidence"]["primary"]["language_sample"]
  assert french["text"] == "Français"
  assert french["local_lang"] == "fr"

  profile_samples = _language_samples(runs["seeded"])
  help_samples = _language_samples(runs["representative-help"])
  previous_profile_candidates = sum(
    bool(item["local_lang"]) and item["word_count"] >= 2
    for item in profile_samples
  )
  previous_help_candidates = sum(
    bool(item["local_lang"]) and item["word_count"] >= 2
    for item in help_samples
  )
  help_candidates = build_candidates(
    runs["representative-help"], "language-of-parts-mismatch"
  )
  assert previous_profile_candidates == 0
  assert len(candidates) == previous_profile_candidates + 7
  assert len(help_candidates) == previous_help_candidates

  evidence = lambda variant: variant["expected_evidence"]
  supporting = lambda variant: evidence(variant)["candidate_evidence"]["supporting"]
  language_context = lambda variant: supporting(variant)["language_of_parts_context_v1"]
  counterfactuals = {
    "clean-language": lambda variant: evidence(variant)["attributes"].update(
      local_lang="de", effective_lang="de"),
    "wrong-target": lambda variant: evidence(variant).update(
      selector_hint='[data-testid="letters-language-fr-label"]'),
    "wrong-text": lambda variant: evidence(variant)["attributes"].update(
      text="Français"),
    "wrong-picker": lambda variant: supporting(variant)["context"].update(
      section_heading="Display language"),
    "wrong-parent-context": lambda variant: language_context(variant)[
      "local_context"
    ].update(parent_text="Français"),
    "wrong-route": lambda variant: variant["expected_state"].update(
      routes=["/help"]),
    "wrong-state": lambda variant: variant["expected_state"].update(
      benchmark_state_ids=["FP-S008"]),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      runs["seeded"], CASE, label, tmp_path, mutate
    ) == (0, 0)

  check_single_fault(
    runs["clean"], runs["seeded"], "FP-S007",
    scope=("letters-language-de-label",),
  )
  assert_dom_differs_only_by(
    runs["clean"],
    runs["seeded"],
    'lang="de" data-testid="letters-language-de-label"',
    'lang="fr" data-testid="letters-language-de-label"',
  )
  assert _sha256(
    runs["clean"] / "states/state_0000/screenshot.png"
  ) == _sha256(runs["seeded"] / "states/state_0000/screenshot.png")

  seeded_sample = target["evidence"]["primary"]["language_sample"]
  assert seeded_sample["text"] == "Deutsch"
  assert seeded_sample["local_lang"] == "fr"

  contract = contract_from_dict(
    json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
  )
  report = validate_case(runs["clean"], runs["seeded"], contract)
  assert report["overall_status"] == "PASS"
  assert report["capture_identity"]["status"] == "NOT_APPLICABLE"
  assert report["dom_isolation_result"]["status"] == "PASS"
  assert report["ax_isolation_result"]["status"] == "PASS"
  assert report["unexpected_differences"] == []

  expected = load_expected_case_ids(COHORT_PATH)
  batch = validate_manifest(MANIFEST_PATH, tmp_path, expected)
  assert batch["case_count"] == 1
  assert batch["cases"] == {CASE: "PASS"}
