"""fp-sem-037: recipient label stays Account number after switching to IBAN (form-label-mismatch)."""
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

CASE = "fp-sem-037"
IBAN_HINT = "Starts with a 2-letter country code, for example DE89 3704 0044 0532 0130 00"


async def select_international(page):
  await page.get_by_label("International").check()
  await page.locator('[data-testid="recipient-account"][pattern^="[A-Z]"]').wait_for()


async def inspect(page):
  field = page.get_by_test_id("recipient-account")
  return {
    "label": await page.get_by_test_id("recipient-account-label").inner_text(),
    "hint": await page.get_by_test_id("recipient-account-hint").inner_text(),
    "pattern": await field.get_attribute("pattern"),
  }


def test_fp_sem_037_is_registered_as_post_switch_case():
  assert_registered(CASE, "finance.transfer.recipientAccount", "internationalLabel")
  variant = registry_variant(CASE)
  assert variant["graph_context_needed"] == "not_required"
  assert variant["expected_state"] == {"benchmark_state_ids": ["FP-S003"], "routes": ["/transfer"]}
  control = variant["expected_evidence"]["candidate_evidence"]["supporting"]["form_label_context_v1"]["control"]
  assert "html" not in control
  assert control == {
    "selector": "input#recipient-account",
    "tag": "input",
    "type": "text",
    "id": "recipient-account",
    "autocomplete": "off",
    "required": False,
    "disabled": False,
    "readonly": False,
    "value_state": "empty",
  }


def test_fp_sem_037_only_seeded_stale_label_is_recovered(finance_spa, finance_browser, tmp_path):
  runs = {label: tmp_path / label for label in ("clean", "seeded", "seeded-domestic")}
  seen = {}
  for label, profile, interact in (
    ("clean", CLEAN, select_international),
    ("seeded", profile_for(CASE), select_international),
    ("seeded-domestic", profile_for(CASE), None),
  ):
    seen[label] = run_async(finance_browser, acquire(
      finance_browser, finance_spa.base_url, runs[label], profile=profile, state="transfer",
      focused_state_name="transfer-international" if interact else "transfer",
      action_path=["open Transfer", "select International"] if interact else ["open Transfer"],
      interact=interact, inspect=inspect,
    ))

  iban = {"hint": IBAN_HINT, "pattern": "[A-Z]{2}[0-9]{2}[A-Z0-9 ]{11,30}"}
  assert seen["clean"] == {"label": "IBAN", **iban}
  assert seen["seeded"] == {"label": "Account number", **iban}
  # Before switching, the domestic Account number label is correct.
  assert seen["seeded-domestic"] == {"label": "Account number", "hint": "8 digits, for example 12345678", "pattern": "[0-9]{8}"}

  assert score(runs["clean"], CASE, "clean") == (0, 0)
  assert score(runs["seeded"], CASE, "seeded") == (1, 1)
  # Counterfactual: the legitimately labelled domestic field does not match.
  assert score(runs["seeded-domestic"], CASE, "domestic") == (0, 0)

  candidates = build_candidates(runs["seeded"], "form-label-mismatch")
  target = [
    candidate for candidate in candidates
    if candidate["evidence"]["primary"].get("form_control", {}).get("id") == "recipient-account"
  ]
  assert len(target) == 1
  context = target[0]["evidence"]["supporting"]["form_label_context_v1"]
  assert context["control"]["selector"] == "input#recipient-account"
  assert context["control"]["type"] == "text"
  assert 'pattern="[A-Z]{2}[0-9]{2}[A-Z0-9 ]{11,30}"' in context["control"]["html"]
  assert 'style=""' not in context["control"]["html"]
  assert context["labeling"]["computed_accessible_name"] == "Account number"

  def require_domestic_hint(variant):
    descriptions = variant["expected_evidence"]["candidate_evidence"]["supporting"]["descriptions"]
    descriptions[0]["text"] = "8 digits, for example 12345678"

  assert score_counterfactual(
    runs["seeded"], CASE, "wrong-hint", tmp_path, require_domestic_hint
  ) == (0, 0)

  def require_wrong_control_type(variant):
    control = variant["expected_evidence"]["candidate_evidence"]["supporting"]["form_label_context_v1"]["control"]
    control["type"] = "number"

  assert score_counterfactual(
    runs["seeded"], CASE, "wrong-control-type", tmp_path, require_wrong_control_type
  ) == (0, 0)
  check_single_fault(runs["clean"], runs["seeded"], "FP-S003", scope=("recipient-account-label",))
