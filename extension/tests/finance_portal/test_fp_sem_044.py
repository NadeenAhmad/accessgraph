"""fp-sem-044: transfer amount declares payment-card expiration-year purpose."""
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
  score_counterfactual,
)

CASE = "fp-sem-044"


async def inspect(page):
  return {
    "amount": await page.get_by_label("Amount", exact=True).get_attribute("autocomplete"),
    "currency": await page.get_by_label("Currency").get_attribute("autocomplete"),
  }


def test_fp_sem_044_is_registered_as_initial_transfer_case():
  assert_registered(CASE, "finance.transfer.amount", "autocomplete")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S003"], "routes": ["/transfer"]}


def test_fp_sem_044_only_seeded_amount_autocomplete_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded")}
  seen = {}
  for label, profile in (("clean", CLEAN), ("seeded", profile_for(CASE))):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="transfer",
      focused_state_name="transfer", action_path=["open Transfer"], inspect=inspect,
    ))

  assert seen["clean"] == {"amount": "transaction-amount", "currency": "transaction-currency"}
  assert seen["seeded"] == {"amount": "cc-exp-year", "currency": "transaction-currency"}

  candidates = build_candidates(runs["seeded"], "autocomplete-purpose-mismatch")
  numeric_candidates = [
    candidate
    for candidate in candidates
    if candidate["evidence"]["primary"]["form_control"].get("type") == "number"
  ]
  assert [
    candidate["evidence"]["primary"]["form_control"].get("id")
    for candidate in numeric_candidates
  ] == ["amount"]

  candidate = numeric_candidates[0]
  control = candidate["evidence"]["primary"]["form_control"]
  context = candidate["evidence"]["supporting"]["autocomplete_purpose_context_v1"]
  assert control["selector"] == "input#amount"
  assert control["type"] == "number"
  assert control["autocomplete"] == "cc-exp-year"
  assert control["accessible_name"] == "Amount"
  assert context["field_purpose_evidence"]["nearby_instructions"] == (
    "Currency In euros, up to your available balance"
  )
  assert context["field_purpose_evidence"]["form_step_or_route_context"] == {
    "url": f"{finance_spa.base_url}/transfer",
    "route": "/transfer",
    "title": "Send a transfer | Fennick Bank",
    "section_heading": "Send a transfer",
  }
  assert context["autocomplete_evidence"] == {
    "raw_value": "cc-exp-year",
    "tokens": ["cc-exp-year"],
    "section_tokens": [],
    "context_tokens": [],
    "purpose_token": "cc-exp-year",
    "recognized_purpose": "payment card expiration year",
    "token_category": "payment",
    "is_known_token": True,
    "unknown_tokens": [],
  }

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the legitimate Currency selector cannot satisfy the Amount evidence.
  def retarget(variant):
    evidence = variant["expected_evidence"]
    evidence.update(selector_hint="select#currency", control={"id": "currency"})
    evidence["attributes"].update(tag="select", accessible_name="Currency")
    evidence["attributes"].pop("type")

  assert score_counterfactual(runs["seeded"], CASE, "currency-select", tmp_path, retarget) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S003", scope=("amount",))
