"""fp-sem-039: recipient-name error-summary link targets the amount field."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from src.analysis.evaluation.seeded_scorer import (
  SeededScorerOptions,
  score_seeded_experiment,
)
from extension.scripts.finance_portal.runner import fill_canonical_transfer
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

CASE = "fp-sem-039"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
CONTRACT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/contracts/finance-review-pending/fp-sem-039.json"
)
COHORT_PATH = (
  REPOSITORY_ROOT
  / "extension/artifact_validation/cohorts/finance-fp-sem-039-review-pending.json"
)
MANIFEST_PATH = (
  REPOSITORY_ROOT / "extension/artifact_validation/finance-fp-sem-039-manifest.json"
)
REGISTRY_PATH = (
  REPOSITORY_ROOT / "extension/registry/finance-portal/benchmark-case-registry.json"
)


async def submit_empty_recipient_name(page):
  await page.get_by_test_id("recipient-account").fill("12345678")
  await page.get_by_test_id("amount").fill("500")
  await page.get_by_role("button", name="Review transfer").click()
  await page.get_by_test_id("error-summary-recipient-name").wait_for()


async def submit_genuine_amount_error(page):
  await fill_canonical_transfer(page, amount="900")
  await page.get_by_role("button", name="Review transfer").click()
  await page.get_by_test_id("error-summary-amount").wait_for()


async def inspect(page):
  link = page.get_by_test_id("error-summary-recipient-name")
  href = await link.get_attribute("href")
  await link.click()
  focused_id = await page.evaluate("document.activeElement && document.activeElement.id")
  await page.get_by_role("button", name="Review transfer").focus()
  return {
    "href": href,
    "text": await link.inner_text(),
    "focused_id": focused_id,
    "recipient_value": await page.get_by_test_id("recipient-name").input_value(),
    "recipient_invalid": await page.get_by_test_id("recipient-name").get_attribute(
      "aria-invalid"
    ),
    "recipient_describedby": await page.get_by_test_id(
      "recipient-name"
    ).get_attribute("aria-describedby"),
    "recipient_error": " ".join(
      (await page.get_by_test_id("recipient-name-error").inner_text()).split()
    ),
    "amount_value": await page.get_by_test_id("amount").input_value(),
    "amount_invalid": await page.get_by_test_id("amount").get_attribute(
      "aria-invalid"
    ),
    "summary_items": await page.get_by_test_id("error-summary").locator(
      "li"
    ).all_inner_texts(),
    "heading": await page.get_by_role(
      "heading", name="Send a transfer", exact=True
    ).inner_text(),
    "route": await page.evaluate("location.pathname"),
  }


async def inspect_genuine_amount_error(page):
  link = page.get_by_test_id("error-summary-amount")
  return {
    "href": await link.get_attribute("href"),
    "text": await link.inner_text(),
    "recipient_value": await page.get_by_test_id("recipient-name").input_value(),
    "recipient_invalid": await page.get_by_test_id("recipient-name").get_attribute(
      "aria-invalid"
    ),
    "amount_value": await page.get_by_test_id("amount").input_value(),
    "amount_invalid": await page.get_by_test_id("amount").get_attribute(
      "aria-invalid"
    ),
    "amount_error": " ".join(
      (await page.get_by_test_id("amount-error").inner_text()).split()
    ),
    "summary_items": await page.get_by_test_id("error-summary").locator(
      "li"
    ).all_inner_texts(),
    "route": await page.evaluate("location.pathname"),
  }


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def _ax_raw(run_dir: Path) -> str:
  return json.loads(
    (run_dir / "states/state_0000/aria_snapshot.json").read_text(encoding="utf-8")
  )["raw"]


def _summary_candidate(
  candidates: list[dict],
  message: str = "Enter the recipient name",
) -> dict:
  matches = [
    candidate
    for candidate in candidates
    if candidate["selection_reason"] == [
      "error_summary_link_with_resolved_form_control_evidence"
    ]
    and candidate["evidence"]["primary"]["link"]["text"] == message
  ]
  assert len(matches) == 1
  return matches[0]


def _summary_context(candidate: dict) -> dict:
  return candidate["evidence"]["supporting"]["error_summary_link_context_v1"]


def _score_candidate_counterfactual(
  run_dir: Path,
  label: str,
  mutate,
) -> tuple[int, int]:
  source = run_dir / "candidates/candidates.jsonl"
  records = [
    json.loads(line)
    for line in source.read_text(encoding="utf-8").splitlines()
    if line
  ]
  mutate(_summary_candidate(records))
  counterfactual_dir = run_dir / "candidates/identity-counterfactuals"
  counterfactual_dir.mkdir(parents=True, exist_ok=True)
  candidate_path = counterfactual_dir / f"{label}.jsonl"
  candidate_path.write_text(
    "".join(f"{json.dumps(record, separators=(',', ':'))}\n" for record in records),
    encoding="utf-8",
  )
  result = score_seeded_experiment(
    SeededScorerOptions(
      run_dir=run_dir,
      config_id=profile_for(CASE),
      registry_path=REGISTRY_PATH,
      candidates_path=candidate_path,
      output_dir=run_dir / "evaluation/identity-counterfactuals" / label,
      score_run_id=f"{CASE}-identity-{label}",
      overwrite=True,
    )
  )
  counts = result.summary["counts"]
  assert counts["expected_seeds"] == 1
  return counts["recovered_seeds"], counts["matched_candidates"]


def test_fp_sem_039_is_registered_as_error_summary_relationship_case():
  assert_registered(
    CASE,
    "finance.transfer.recipientNameSummaryLink",
    "href",
  )
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {
    "benchmark_state_ids": ["FP-S003"],
    "routes": ["/transfer"],
  }
  assert variant["expected_evidence"]["bucket"] == "links"
  assert variant["expected_evidence"]["primary_evidence_key"] == "link"
  row = tracker_row(CASE)
  assert row["status"] == "implemented"
  assert row["violation_type"] == "error-message-mismatch"


def test_fp_sem_039_only_seeded_summary_destination_is_recovered(
  finance_spa,
  finance_browser,
  tmp_path,
):
  artifact_root = tmp_path / CASE
  profiles = (
    ("clean", CLEAN, submit_empty_recipient_name, inspect),
    ("seeded", profile_for(CASE), submit_empty_recipient_name, inspect),
    ("clean-after-seeded", CLEAN, submit_empty_recipient_name, inspect),
    ("sibling-profile", profile_for("fp-sem-038"), submit_empty_recipient_name, inspect),
    ("genuine-amount-error", CLEAN, submit_genuine_amount_error, inspect_genuine_amount_error),
  )
  runs = {label: artifact_root / label for label, *_ in profiles}
  seen = {}
  for label, profile, interact, inspector in profiles:
    seen[label] = run_async(finance_browser, acquire(
      finance_browser,
      finance_spa.base_url,
      runs[label],
      profile=profile,
      state="transfer",
      focused_state_name=(
        "transfer-amount-error"
        if label == "genuine-amount-error"
        else "transfer-recipient-name-error"
      ),
      action_path=(
        ["open Transfer", "enter canonical details with amount 900", "Review transfer"]
        if label == "genuine-amount-error"
        else [
          "open Transfer",
          "enter valid account and amount with recipient name empty",
          "Review transfer",
        ]
      ),
      interact=interact,
      inspect=inspector,
    ))

  baseline = {
    "href": "#recipient-name",
    "text": "Enter the recipient name",
    "focused_id": "recipient-name",
    "recipient_value": "",
    "recipient_invalid": "true",
    "recipient_describedby": "recipient-name-error",
    "recipient_error": "Error: Enter the recipient name",
    "amount_value": "500",
    "amount_invalid": None,
    "summary_items": ["Enter the recipient name"],
    "heading": "Send a transfer",
    "route": "/transfer",
  }
  assert seen["clean"] == baseline
  assert seen["seeded"] == {
    **baseline,
    "href": "#amount",
    "focused_id": "amount",
  }
  assert seen["clean-after-seeded"] == baseline
  assert seen["sibling-profile"] == baseline
  amount_message = (
    "Amount cannot be more than your available balance (600.00 euros)."
  )
  assert seen["genuine-amount-error"] == {
    "href": "#amount",
    "text": amount_message,
    "recipient_value": "Jordan Weber",
    "recipient_invalid": None,
    "amount_value": "900",
    "amount_invalid": "true",
    "amount_error": f"Error: {amount_message}",
    "summary_items": [amount_message],
    "route": "/transfer",
  }

  clean_candidates = build_candidates(runs["clean"], "error-message-mismatch")
  seeded_candidates = build_candidates(runs["seeded"], "error-message-mismatch")
  clean_candidate = _summary_candidate(clean_candidates)
  seeded_candidate = _summary_candidate(seeded_candidates)
  assert len(clean_candidates) == 2
  assert len(seeded_candidates) == 2
  genuine_amount_candidates = build_candidates(
    runs["genuine-amount-error"], "error-message-mismatch"
  )
  assert len(genuine_amount_candidates) == 2
  genuine_amount_context = _summary_candidate(
    genuine_amount_candidates,
    amount_message,
  )["evidence"]["supporting"]["error_summary_link_context_v1"]
  assert genuine_amount_context["source"]["form_control"]["id"] == "amount"
  assert genuine_amount_context["destination"]["form_control"]["id"] == "amount"
  assert genuine_amount_context["relationship_observations"][
    "source_and_destination_differ"
  ] is False
  clean_context = clean_candidate["evidence"]["supporting"][
    "error_summary_link_context_v1"
  ]
  seeded_context = seeded_candidate["evidence"]["supporting"][
    "error_summary_link_context_v1"
  ]
  assert clean_context["source"]["form_control"]["id"] == "recipient-name"
  assert clean_context["destination"]["form_control"]["id"] == "recipient-name"
  assert clean_context["relationship_observations"][
    "source_and_destination_differ"
  ] is False
  assert seeded_context["source"]["form_control"]["id"] == "recipient-name"
  assert seeded_context["source"]["form_control"]["has_value"] is False
  assert seeded_context["source"]["associated_error_message"] == {
    "element_id": seeded_context["source"]["associated_error_message"][
      "element_id"
    ],
    "selector": "p#recipient-name-error",
    "text": "Error: Enter the recipient name",
    "relationship_type": "describes",
    "method": "aria-describedby",
  }
  assert seeded_context["destination"]["fragment_id"] == "amount"
  assert seeded_context["destination"]["fragment_resolution"] == {
    "schema_version": "fragment_resolution_v1",
    "status": "unique",
    "raw_href": "#amount",
    "fragment_id": "amount",
    "match_count": 1,
    "target": {
      "element_id": seeded_context["destination"]["form_control"]["element_id"],
      "selector": "input#amount",
      "xpath": seeded_context["destination"]["fragment_resolution"]["target"][
        "xpath"
      ],
      "tag": "input",
      "role": None,
      "id": "amount",
      "visible": True,
    },
  }
  assert seeded_context["destination"]["form_control"]["id"] == "amount"
  assert seeded_context["destination"]["form_control"]["has_value"] is True
  assert seeded_context["relationship_observations"] == {
    "summary_message_matches_associated_error": True,
    "summary_link_in_alert_context": True,
    "source_and_destination_share_form": True,
    "document_unique_fragment_target": True,
    "fragment_matches_destination_control_id": True,
    "resolved_target_matches_destination_control": True,
    "source_and_destination_differ": True,
  }
  destination_ref = next(
    ref
    for ref in seeded_candidate["element_refs"]
    if ref.get("relationship_role") == "destination_control"
  )
  assert destination_ref["element_id"] == seeded_context["destination"][
    "form_control"
  ]["element_id"]

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  assert score(runs["clean-after-seeded"], CASE, "clean-after-seeded") == (0, 0)
  assert score(runs["sibling-profile"], CASE, "sibling-profile") == (0, 0)
  assert score(runs["genuine-amount-error"], CASE, "genuine-amount-error") == (0, 0)

  assert _score_candidate_counterfactual(
    runs["seeded"], "consistent-amount-destination", lambda _candidate: None,
  ) == (1, 1)
  identity_counterfactuals = {
    "wrong-target-element-id": lambda candidate: _summary_context(candidate)[
      "destination"
    ]["fragment_resolution"]["target"].update(element_id="e_contradictory"),
    "wrong-destination-control-element-id": lambda candidate: _summary_context(
      candidate
    )["destination"]["form_control"].update(element_id="e_contradictory"),
    "missing-target-element-id": lambda candidate: _summary_context(candidate)[
      "destination"
    ]["fragment_resolution"]["target"].pop("element_id"),
    "missing-destination-control-element-id": lambda candidate: _summary_context(
      candidate
    )["destination"]["form_control"].pop("element_id"),
    "wrong-target-selector": lambda candidate: _summary_context(candidate)[
      "destination"
    ]["fragment_resolution"]["target"].update(selector="input#recipient-name"),
    "ambiguous-resolution": lambda candidate: _summary_context(candidate)[
      "destination"
    ]["fragment_resolution"].update(status="ambiguous", match_count=2, target=None),
    "missing-resolution": lambda candidate: _summary_context(candidate)[
      "destination"
    ].pop("fragment_resolution"),
    "target-identifies-source-control": lambda candidate: _summary_context(candidate)[
      "destination"
    ]["fragment_resolution"]["target"].update(
      element_id=_summary_context(candidate)["source"]["form_control"]["element_id"]
    ),
  }
  for label, mutate in identity_counterfactuals.items():
    assert _score_candidate_counterfactual(
      runs["seeded"], label, mutate,
    ) == (0, 0), label

  evidence = lambda variant: variant["expected_evidence"]
  candidate = lambda variant: evidence(variant)["candidate_evidence"]
  context = lambda variant: candidate(variant)["supporting"][
    "error_summary_link_context_v1"
  ]
  counterfactuals = {
    "clean-href": lambda variant: evidence(variant)["attributes"].update(
      href="#recipient-name"
    ),
    "wrong-summary-link": lambda variant: evidence(variant).update(
      selector_hint='[data-testid="error-summary-amount"]'
    ),
    "mismatched-summary-message": lambda variant: context(variant)["source"][
      "associated_error_message"
    ].update(text="Error: Enter an amount"),
    "missing-source-association": lambda variant: context(variant)["source"][
      "associated_error_message"
    ].update(relationship_type="labels"),
    "wrong-source-control": lambda variant: context(variant)["source"][
      "form_control"
    ].update(id="recipient-account"),
    "unrelated-same-form-destination": lambda variant: context(variant)[
      "destination"
    ]["form_control"].update(id="recipient-account"),
    "different-form-destination": lambda variant: context(variant)[
      "destination"
    ].update(parent_form={"selector": "form#unrelated"}),
    "ambiguous-fragment-resolution": lambda variant: context(variant)[
      "destination"
    ]["fragment_resolution"].update(
      status="ambiguous",
      match_count=2,
      target=None,
    ),
    "wrong-resolved-fragment-target": lambda variant: context(variant)[
      "destination"
    ]["fragment_resolution"]["target"].update(
      selector="input#recipient-name",
      id="recipient-name",
    ),
    "same-source-and-destination": lambda variant: context(variant)[
      "relationship_observations"
    ].update(source_and_destination_differ=False),
    "wrong-route": lambda variant: variant["expected_state"].update(
      routes=["/profile"]
    ),
    "wrong-state": lambda variant: variant["expected_state"].update(
      benchmark_state_ids=["FP-S007"]
    ),
  }
  for label, mutate in counterfactuals.items():
    assert score_counterfactual(
      runs["seeded"], CASE, label, tmp_path, mutate
    ) == (0, 0), label

  check_single_fault(
    runs["clean"],
    runs["seeded"],
    "FP-S003",
    scope=("error-summary-recipient-name",),
  )
  assert_dom_differs_only_by(
    runs["clean"],
    runs["seeded"],
    'href="#recipient-name"',
    'href="#amount"',
  )
  assert _ax_raw(runs["clean"]).replace(
    '          - /url: "#recipient-name"',
    '          - /url: "#amount"',
  ) == _ax_raw(runs["seeded"])
  assert _sha256(
    runs["clean"] / "states/state_0000/screenshot.png"
  ) == _sha256(runs["seeded"] / "states/state_0000/screenshot.png")

  contract = contract_from_dict(json.loads(CONTRACT_PATH.read_text(encoding="utf-8")))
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
