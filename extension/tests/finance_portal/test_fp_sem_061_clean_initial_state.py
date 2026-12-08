from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from extension.scripts.finance_portal.runner import (
  FINANCE_CLEAN_PROFILE,
  FinanceRunnerError,
  open_finance_run,
)
from extension.tests.finance_portal.helpers import acquire_transition, profile_for, run_async
from extension.tools.artifact_isolation import (
  DestinationReference,
  Status,
  contract_from_dict,
  validate_case,
)
from extension.tools.graph_references import (
  _capture_recipe,
  load_graph_reference_recipes,
  validate_graph_reference,
)
from extension.tools.transformed_references import tree_sha256


CASE = "fp-sem-061"
REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
PACKAGE = REPOSITORY_ROOT / "extension" / "artifact_validation"
RECIPES = PACKAGE / "fp-sem-061-initialized-reference-recipes-v2.json"
CONTRACT = PACKAGE / "contracts" / "batch-c-group-5-review-pending" / f"{CASE}.json"
V2_RECORD = PACKAGE / "fp-sem-061-frozen-source-reference-review-pending-v2.json"
V2_TECHNICAL = PACKAGE / "fp-sem-061-frozen-source-reference-technical-approval-v2.json"
V2_AUTHORIZATION = PACKAGE / "fp-sem-061-frozen-source-reference-human-approval-v2.json"
V2_ACTIVATION_RESULTS = (
  PACKAGE / "fp-sem-061-frozen-source-reference-activation-results-v2.json")
V2_ACTIVATION_RESULTS_SHA256 = "3c37d16ad6bc4ec61628ec8cdc1182208db786aabd546bdfe2fe166ce2312fe5"
INITIAL_STATE = {"route": "/statements", "statements": {"savingsView": "older-only"}}
OLDER_LINKS = [
  ("Download October 2025 savings statement (PDF)", "/statements/savings-2025-10.pdf"),
  ("Download November 2025 savings statement (PDF)", "/statements/savings-2025-11.pdf"),
  ("Download December 2025 savings statement (PDF)", "/statements/savings-2025-12.pdf"),
]


def _sha256(path: Path) -> str:
  return hashlib.sha256(path.read_bytes()).hexdigest()


def test_fp_sem_061_historical_review_packet_remains_pinned() -> None:
  packet_path = PACKAGE / "fp-sem-061-initialized-reference-review-pending.json"
  packet = json.loads(packet_path.read_text(encoding="utf-8"))
  assert packet["review_status"] == "pending-independent-review"
  assert packet["formal_authorization_established"] is False
  assert packet["production_activation"] is False
  assert packet["initializer"]["sha256"] == hashlib.sha256(json.dumps(
    packet["initializer"]["normalized"],
    sort_keys=True,
    separators=(",", ":"),
  ).encode("utf-8")).hexdigest()
  for item in packet["source_files"]:
    assert _sha256(REPOSITORY_ROOT / item["path"]) == item["sha256"]
  assert _sha256(REPOSITORY_ROOT / packet["recipe"]["path"]) == packet["recipe"]["sha256"]
  assert _sha256(
    REPOSITORY_ROOT / packet["mechanical_comparison"]["path"]
  ) == packet["mechanical_comparison"]["sha256"]
  for item in (
    packet["natural_clean_provenance"],
    packet["initialized_clean_reference"],
    packet["ordinary_observations"]["clean"],
    packet["ordinary_observations"]["seeded"],
  ):
    run = REPOSITORY_ROOT / item["path"]
    assert tree_sha256(run) == item["tree_sha256"]
    files = [path for path in run.rglob("*") if path.is_file()]
    assert len(files) == item["file_count"]
    assert sum(path.stat().st_size for path in files) == item["size_bytes"]


def test_fp_sem_061_v2_reference_has_completed_post_activation_validation() -> None:
  policy = json.loads((PACKAGE / "implemented-current-policy-status.json").read_text(
    encoding="utf-8"))
  activation = json.loads(V2_ACTIVATION_RESULTS.read_text(encoding="utf-8"))
  assert policy["implemented_case_count"] == 286
  assert policy["status_counts"] == {
    "PASS": 284,
    "FAIL": 0,
    "INSUFFICIENT_EVIDENCE": 2,
    "UNCONTRACTED": 0,
  }
  assert CASE not in policy["insufficient_evidence"]

  record = json.loads(V2_RECORD.read_text(encoding="utf-8"))
  technical = json.loads(V2_TECHNICAL.read_text(encoding="utf-8"))
  approval_path = V2_AUTHORIZATION
  approval = json.loads(approval_path.read_text(encoding="utf-8"))
  assert approval["review_status"] == "human-approved"
  assert approval["explicit_decision"] == "approve"
  assert approval["decision"]["case_id"] == CASE
  assert approval["decision"]["decision"] == "approved"
  assert technical["decision"] == "approved-with-documented-limitations"
  assert approval["technical_review"]["evidence_packet_sha256"] == _sha256(V2_TECHNICAL)
  assert approval["reference_set"]["id"] == record["proposed_reference_set_id"]
  assert {item["reference_id"]: item["tree_sha256"] for item in approval["references"]} == {
    item["reference_id"]: item["tree_sha256"] for item in record["references"]
  }
  assert _sha256(V2_ACTIVATION_RESULTS) == V2_ACTIVATION_RESULTS_SHA256
  assert activation["case_id"] == CASE
  assert activation["activation"]["commit"] == (
    "9f38a071c8ccfb5e8ce6f7db6274e012716ad7ef")
  assert activation["activation"]["tree"] == (
    "c28476dd66ce846cd7e53e2818fc3d350a67c6ad")
  assert activation["activated_case"]["status"] == "PASS"
  cohort = activation["post_activation_validation"]["cohort_result"]
  assert cohort["status_counts"] == {
    "PASS": 119, "FAIL": 0, "INSUFFICIENT_EVIDENCE": 2, "NOT_APPLICABLE": 0,
  }
  assert cohort["insufficient_evidence_cases"] == ["fp-sem-029", "fp-sem-063"]
  status = policy["initialized_reference_review"]
  assert status["review_status"] == (
    "v2-active-validation-complete-with-documented-limitations")
  assert status["last_validated_reference_version"] == "frozen-source-v2"
  assert status["active_reference_version"] == "frozen-source-v2"
  assert status["post_activation_validation_status"] == (
    "complete-with-documented-limitations")
  assert status["validated_active_cases"] == ["cp-sem-066", "fp-sem-061"]
  assert status["prospectively_validated_active_cases"] == []
  assert status["cases"][CASE]["activation_results"] == V2_ACTIVATION_RESULTS.name
  assert status["cases"][CASE]["expected_activation_results"] == V2_ACTIVATION_RESULTS.name


def test_finance_clean_initial_state_resolver_is_strict() -> None:
  module = (
    REPOSITORY_ROOT
    / "extension/apps/finance-portal/src/validation/cleanInitialState.js"
  ).resolve().as_uri()
  script = f"""
    import assert from 'node:assert/strict';
    import {{ resolveFinanceCleanInitialState }} from {json.dumps(module)};
    const clean = 'finance-portal-clean';
    const valid = {{route:'/statements', statements:{{savingsView:'older-only'}}}};
    assert.deepEqual(resolveFinanceCleanInitialState(clean, valid), valid);
    assert.equal(resolveFinanceCleanInitialState(clean, null), null);
    for (const value of [
      [],
      {{route:'/accounts', statements:{{savingsView:'older-only'}}}},
      {{route:'/statements', statements:{{savingsView:'recent-only'}}}},
      {{route:'/statements', statements:{{savingsView:'older-only', extra:true}}}},
      {{route:'/statements', statements:{{savingsView:'older-only'}}, html:'<p>unsafe</p>'}},
      {{route:'/statements', statements:['2025-10']}},
    ]) assert.throws(() => resolveFinanceCleanInitialState(clean, value));
    assert.throws(() => resolveFinanceCleanInitialState('finance-portal-fp-sem-061', valid));
  """

  completed = subprocess.run(
    ["node", "--input-type=module", "--eval", script],
    cwd=REPOSITORY_ROOT,
    check=False,
    capture_output=True,
    text=True,
  )

  assert completed.returncode == 0, completed.stderr


def test_finance_clean_initial_state_is_rendered_and_does_not_leak(
  finance_spa, finance_browser,
) -> None:
  async def exercise() -> None:
    _, browser = finance_browser
    async with open_finance_run(
      browser,
      base_url=finance_spa.base_url,
      profile=FINANCE_CLEAN_PROFILE,
      target_state="accounts",
      initial_state=INITIAL_STATE,
    ) as run:
      assert await run.page.get_by_role("heading", name="Accounts overview").count() == 1
      assert await run.page.get_by_test_id("savings-statements").count() == 0
      await run.page.get_by_test_id("nav-statements").click()
      await run.page.wait_for_url("**/statements")
      links = run.page.get_by_test_id("savings-statement-list").locator("a")
      assert list(zip(await links.all_inner_texts(), await links.evaluate_all(
        "nodes => nodes.map(node => node.getAttribute('href'))"))) == OLDER_LINKS
      assert await run.page.get_by_test_id("show-more-statements").count() == 0
      assert await run.page.get_by_test_id("savings-statements-status").inner_text() == (
        "Showing 3 savings statements, October 2025 to December 2025.")
      assert run.requested_initial_state == INITIAL_STATE
      assert run.normalized_initial_state == INITIAL_STATE

    async with open_finance_run(
      browser,
      base_url=finance_spa.base_url,
      profile=FINANCE_CLEAN_PROFILE,
      target_state="statements",
    ) as clean_run:
      assert await clean_run.page.get_by_test_id("savings-statement-list").locator("a").count() == 3
      assert await clean_run.page.get_by_test_id("show-more-statements").count() == 1
      assert await clean_run.page.get_by_test_id("savings-statements-status").inner_text() == ""
      assert clean_run.requested_initial_state is None
      assert clean_run.normalized_initial_state is None

    with pytest.raises(FinanceRunnerError, match="requires the finance-portal-clean profile"):
      async with open_finance_run(
        browser,
        base_url=finance_spa.base_url,
        profile=profile_for(CASE),
        target_state="accounts",
        initial_state=INITIAL_STATE,
      ):
        pass

  run_async(finance_browser, exercise())


async def _settle_statements(page) -> None:
  await page.locator('[data-testid="savings-statements-status"]:not(:empty)').wait_for()


def _replace_once(path: Path, old: str, new: str) -> None:
  content = path.read_text(encoding="utf-8")
  assert content.count(old) == 1
  path.write_text(content.replace(old, new), encoding="utf-8")


def test_fp_sem_061_initialized_reference_proves_exact_destination_isolation(
  finance_spa, finance_browser, tmp_path: Path,
) -> None:
  recipes = load_graph_reference_recipes(RECIPES)
  assert set(recipes) == {
    "finance-fp-sem-061-natural-six",
    "finance-fp-sem-061-initialized-older-only",
  }
  references_root = tmp_path / "references"
  observed_root = tmp_path / "observed"

  async def acquire_all() -> None:
    _, browser = finance_browser
    for recipe in recipes.values():
      await _capture_recipe(browser, finance_spa.base_url, references_root, recipe)
    for label, profile in (("clean", FINANCE_CLEAN_PROFILE), ("seeded", profile_for(CASE))):
      await acquire_transition(
        finance_browser,
        finance_spa.base_url,
        observed_root / label,
        profile=profile,
        state="statements",
        source_name="statements",
        trigger_testid="show-more-statements",
        transition_text="activate Show more statements",
        destination_state="statements",
        settle=_settle_statements,
      )

  run_async(finance_browser, acquire_all())

  contract_data = json.loads(CONTRACT.read_text(encoding="utf-8"))
  contract = contract_from_dict(contract_data)
  for reference_id in recipes:
    result = validate_graph_reference(
      recipes,
      reference_id,
      references_root,
      contract,
      contract_data,
      require_contract_declaration=False,
    )
    assert result["status"] == Status.PASS.value, result

  destination_references = {
    "clean": DestinationReference(
      references_root / "finance-fp-sem-061-natural-six", "statements-destination"),
    "seeded": DestinationReference(
      references_root / "finance-fp-sem-061-initialized-older-only",
      "statements-destination",
    ),
  }
  result = validate_case(
    observed_root / "clean",
    observed_root / "seeded",
    contract,
    destination_references,
  )
  assert result["overall_status"] == Status.PASS.value, result
  comparison = result["destination_isolation"]["reference_comparison"]
  assert comparison["clean"]["dom"]["status"] == Status.PASS.value
  assert comparison["clean"]["ax"]["status"] == Status.PASS.value
  assert comparison["seeded"]["dom"]["status"] == Status.PASS.value
  assert comparison["seeded"]["ax"]["status"] == Status.PASS.value

  initialized = references_root / "finance-fp-sem-061-initialized-older-only"
  adversarial = []
  for name in (
    "extra-statement", "wrong-status", "wrong-loaded-state", "ax-mismatch",
    "wrong-href", "wrong-order", "missing-statement",
  ):
    copied = tmp_path / name / "finance-fp-sem-061-initialized-older-only"
    shutil.copytree(initialized, copied)
    adversarial.append((name, copied))
  _replace_once(
    adversarial[0][1] / "states/state_0001/dom.html",
    '<ul class="savings-list" data-testid="savings-statement-list">',
    '<ul class="savings-list" data-testid="savings-statement-list"><li><a href="/extra.pdf">Extra</a></li>',
  )
  _replace_once(
    adversarial[1][1] / "states/state_0001/dom.html",
    "Showing 3 savings statements, October 2025 to December 2025.",
    "Showing older statements.",
  )
  _replace_once(
    adversarial[2][1] / "states/state_0001/dom.html",
    '<p role="status" data-testid="savings-statements-status">',
    '<button type="button" data-testid="show-more-statements">Show more statements</button><p role="status" data-testid="savings-statements-status">',
  )
  _replace_once(
    adversarial[3][1] / "states/state_0001/aria_snapshot.json",
    "Showing 3 savings statements, October 2025 to December 2025.",
    "Showing older statements.",
  )
  _replace_once(
    adversarial[4][1] / "states/state_0001/dom.html",
    'href="/statements/savings-2025-10.pdf"',
    'href="/statements/savings-2026-01.pdf"',
  )
  october = (
    '<li><a href="/statements/savings-2025-10.pdf">'
    'Download October 2025 savings statement (PDF)</a></li>')
  november = (
    '<li><a href="/statements/savings-2025-11.pdf">'
    'Download November 2025 savings statement (PDF)</a></li>')
  _replace_once(
    adversarial[5][1] / "states/state_0001/dom.html",
    october + november,
    november + october,
  )
  _replace_once(
    adversarial[6][1] / "states/state_0001/dom.html",
    '<li><a href="/statements/savings-2025-12.pdf">'
    'Download December 2025 savings statement (PDF)</a></li>',
    "",
  )

  for name, copied in adversarial:
    bad_references = dict(destination_references)
    bad_references["seeded"] = DestinationReference(copied, "statements-destination")
    rejected = validate_case(
      observed_root / "clean",
      observed_root / "seeded",
      contract,
      bad_references,
    )
    assert rejected["overall_status"] == Status.FAIL.value, (name, rejected)

  bad_provenance_root = tmp_path / "bad-provenance"
  copied = bad_provenance_root / "finance-fp-sem-061-initialized-older-only"
  shutil.copytree(initialized, copied)
  provenance_path = copied / "reference_capture.json"
  provenance = json.loads(provenance_path.read_text(encoding="utf-8"))
  provenance["clean_state_initialization"]["normalized"]["statements"]["savingsView"] = (
    "recent-only")
  provenance_path.write_text(json.dumps(provenance), encoding="utf-8")
  rejected_provenance = validate_graph_reference(
    recipes,
    "finance-fp-sem-061-initialized-older-only",
    bad_provenance_root,
    contract,
    contract_data,
    require_contract_declaration=False,
  )
  assert rejected_provenance["status"] == Status.FAIL.value
  assert rejected_provenance["provenance"]["status"] == Status.FAIL.value

  for name, change in (
    ("wrong-source", ("source", "route", "/statements")),
    ("wrong-trigger", ("trigger", "data_testid", "show-more-statements")),
  ):
    changed_root = tmp_path / name
    copied = changed_root / "finance-fp-sem-061-initialized-older-only"
    shutil.copytree(initialized, copied)
    capture_path = copied / "reference_capture.json"
    capture = json.loads(capture_path.read_text(encoding="utf-8"))
    section, field, value = change
    capture[section][field] = value
    capture_path.write_text(json.dumps(capture), encoding="utf-8")
    rejected = validate_graph_reference(
      recipes,
      "finance-fp-sem-061-initialized-older-only",
      changed_root,
      contract,
      contract_data,
      require_contract_declaration=False,
    )
    assert rejected["status"] == Status.FAIL.value, (name, rejected)

  fabricated_root = tmp_path / "fabricated-show-more"
  copied = fabricated_root / "finance-fp-sem-061-initialized-older-only"
  shutil.copytree(initialized, copied)
  capture_path = copied / "reference_capture.json"
  capture = json.loads(capture_path.read_text(encoding="utf-8"))
  capture["trigger"] = {
    "data_testid": "show-more-statements",
    "text": "Show more statements",
    "action_text": "activate Show more statements",
  }
  capture_path.write_text(json.dumps(capture), encoding="utf-8")
  graph_path = copied / "graph.json"
  graph = json.loads(graph_path.read_text(encoding="utf-8"))
  fabricated_action = {
    "type": "focused_script_step",
    "text": "activate Show more statements",
    "primary_trigger": {
      "type": "click",
      "selector": '[data-testid="show-more-statements"]',
      "data_testid": "show-more-statements",
      "text": "Show more statements",
      "accessible_name": "Show more statements",
      "tag_name": "button",
    },
  }
  graph["nodes"][1]["incoming_action"] = fabricated_action
  graph["edges"][0]["action"] = fabricated_action
  graph_path.write_text(json.dumps(graph), encoding="utf-8")
  rejected = validate_graph_reference(
    recipes,
    "finance-fp-sem-061-initialized-older-only",
    fabricated_root,
    contract,
    contract_data,
    require_contract_declaration=False,
  )
  assert rejected["status"] == Status.FAIL.value

  missing_disabled_root = tmp_path / "missing-mutation-disabled"
  copied = missing_disabled_root / "finance-fp-sem-061-initialized-older-only"
  shutil.copytree(initialized, copied)
  capture_path = copied / "reference_capture.json"
  capture = json.loads(capture_path.read_text(encoding="utf-8"))
  capture.pop("seeded_mutations_activated")
  capture_path.write_text(json.dumps(capture), encoding="utf-8")
  rejected = validate_graph_reference(
    recipes,
    "finance-fp-sem-061-initialized-older-only",
    missing_disabled_root,
    contract,
    contract_data,
    require_contract_declaration=False,
  )
  assert rejected["status"] == Status.INSUFFICIENT_EVIDENCE.value
